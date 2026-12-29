//! A1 reuses Dev's world generator, including its native camera-relative
//! coordinate system. No second map, substitute facades or baked screen image.
use super::{
    effects::Effects,
    frame::{self, Uniforms},
    geometry::{self, Geometry, Stream},
    inputs::Inputs,
    mixsets,
    pipeline::{Programs, CLOUD, COLOR, DEPTH},
    ray,
    render::{buffer, texture, Gate, View},
    trace::Trace,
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

// In the city mesh 3.52 encodes the actual low-rise shells on page zero.
// There is no lower LOD behind them. Keep this band in the normal Arc07
// view, including the direct fallback when the district cut is unavailable.
// Frustum and weather culling are always independent of the range test.
fn city_range(page: usize, reach: f32, flight07: bool, in_range: bool) -> bool {
    in_range || (page == 0 && flight07 && reach == world::RESIDENTIAL_REACH)
}

// Some page-zero glazing is backed only by the 3.53 band. Keep its
// source triangles under the same main-view policy as the extended Rim.
// Other pages and mirrored views have independent range policies.
fn page0_backing(page: usize, reach: f32, continuous_rim: bool) -> bool {
    page == 0 && continuous_rim && reach == 10000.
}

#[test]
fn page_zero_backing_follows_the_main_rim_switch_only() {
    for page in [0, 1, 4, 12, 19, 22] {
        for reach in [2500., 5000., 10000., f32::INFINITY] {
            assert!(!page0_backing(page, reach, false));
            assert_eq!(page0_backing(page, reach, true), page == 0 && reach == 10000.);
        }
    }
}

#[test]
fn flight_keeps_only_the_residential_shell_band_beyond_its_old_edge() {
    for reach in [2500., 5000., 10000., f32::INFINITY] {
        for flight in [true, false] {
            for page in 0..=22 {
                assert!(city_range(page, reach, flight, true));
                assert_eq!(city_range(page, reach, flight, false), page == 0 && reach == 5000. && flight);
            }
        }
    }
}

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

// Keep in step with graphics/clear305.rs. The daylight eclipse term,
// wind, weather animation, lights and all receiver coordinates stay live.
#[cfg(skyarc_t2)]
fn clear_frame(time: TimeOfDay, daylight: bool, dusk: bool, u: &Uniforms) -> bool {
    let (intensity, bits, purple) = match time {
        TimeOfDay::Day if daylight && !dusk => (1., 0., 0.),
        TimeOfDay::Dusk if daylight && dusk => (0.24, 0., 0.),
        TimeOfDay::Sunset if !daylight && !dusk && u.atmosphere[2] == 0. => (0., 23., 1.),
        _ => return false,
    };
    u.origin[3] == 0. && u.optics[0] == 1. && u.canopy_origin[1..] == [0., 0., bits]
        && u.climate[0] == 0. && u.atmosphere[..2] == [0., purple]
        && u.sun == time.sun().extend(intensity).to_array()
}

#[cfg(all(test, skyarc_t2))]
#[test]
fn clear_pair_requires_every_folded_input() {
    use bytemuck::Zeroable;
    for time in [TimeOfDay::Day, TimeOfDay::Dusk, TimeOfDay::Sunset, TimeOfDay::Night] {
        let daylight = time.direct_sun();
        let dusk = time == TimeOfDay::Dusk;
        let mut u = Uniforms::zeroed();
        u.optics[0] = 1.;
        u.sun = time.sun().extend(time.look().intensity).to_array();
        u.canopy_origin[3] = time.look().bits() as f32;
        u.atmosphere[1] = time.look().purple_sky;
        let allowed = |u: &Uniforms| clear_frame(time, daylight, dusk, u);
        if time == TimeOfDay::Night {
            assert!(!allowed(&u));
            continue;
        }
        assert!(allowed(&u));
        assert!(!allowed(&u.mirror()));
        assert!(!clear_frame(time, !daylight, dusk, &u));
        assert!(!clear_frame(time, daylight, !dusk, &u));
        let mut eclipse = u;
        eclipse.atmosphere[2] = 0.45;
        assert_eq!(allowed(&eclipse), daylight);
        // Dynamic wind, water reflection mix and live city input stay live.
        let mut wind = u;
        wind.climate[1..].copy_from_slice(&[1., -2., 3.]);
        wind.atmosphere[3] = 0.72;
        wind.canopy_origin[0] = 40.;
        assert!(allowed(&wind));
        for i in 0..12 {
            let mut bad = u;
            let field = match i {
                0..=3 => &mut bad.sun[i],
                4 => &mut bad.origin[3],
                5 => &mut bad.optics[0],
                6..=8 => &mut bad.canopy_origin[i - 5],
                9 => &mut bad.climate[0],
                _ => &mut bad.atmosphere[i - 10],
            };
            *field += 1.;
            assert!(!allowed(&bad), "{time:?} field={i}");
        }
        u.atmosphere[0] = f32::NAN;
        assert!(!allowed(&u));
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
// GA4 receipts are local to one attempted flight frame. No readback,
// extra geometry traversal, or assumption that each indirect draw is nonempty.
#[cfg(all(skyarc_t2, feature = "jitter-lab"))]
#[derive(Default)]
pub(super) struct TownLeafFrame {
    foam: bool,
    wet: bool,
    eligible: bool,
    owners: u8,
    mixed: bool,
    pre: u64,
    shaded: u64,
    mask_tiles: usize,
    shade_tiles: usize,
}

#[cfg(all(skyarc_t2, feature = "jitter-lab"))]
#[derive(Default)]
pub(super) struct TownLeafRun {
    foam: u64,
    wet: u64,
    submitted: u64,
    complete: u64,
    owners: u64,
    mixed: u64,
    mask: u64,
    shade: u64,
    tiles: u64,
}
#[cfg(all(skyarc_t2, feature = "jitter-lab"))]
impl TownLeafRun {
    pub(super) fn submit(&mut self, frame: Option<TownLeafFrame>, temporal: bool) {
        self.submitted += 1;
        // Count every committed flight frame, including fallback. Only the
        // actual Town + Leaf primary and a temporal resolve can prove work.
        let Some(f) = frame.filter(|f| temporal && f.eligible) else { return };
        self.foam += u64::from(f.foam);
        self.wet += u64::from(f.wet);
        self.owners += u64::from(f.owners == 3);
        self.mixed += u64::from(f.mixed);
        self.mask += u64::from(f.pre > 0);
        self.shade += u64::from(f.shaded > 0);
        self.tiles += f.shade_tiles as u64;
        // A view without a mixed run is legal. The route must still
        // independently prove at least one real mixed dispatch.
        self.complete += u64::from(f.owners == 3
            && f.pre > 0 && f.pre == f.shaded && f.mask_tiles == f.shade_tiles);
    }
    pub(super) fn finish(self, reason: &str) {
        eprintln!("Arc07 townleaf305 encoded end={reason} submitted={} complete={} owners={} mixed={} pre={} shade={} fine_tiles={}",
                  self.submitted, self.complete, self.owners, self.mixed, self.mask, self.shade, self.tiles);
        if Programs::foam_trial().is_some() {
            eprintln!("Arc07 foam305 encoded end={reason} submitted={} bound={} drawn={}",
                      self.submitted, self.foam, self.wet);
        }
    }
}

#[cfg(all(test, skyarc_t2, feature = "jitter-lab"))]
#[test]
fn townleaf_counts_submissions_without_crediting_fallback_draws() {
    let mut run = TownLeafRun::default();
    let frame = || TownLeafFrame { eligible: true, owners: 3, mixed: true, pre: 9, shaded: 9,
                                  mask_tiles: 7, shade_tiles: 7, ..Default::default() };
    run.submit(None, true);
    run.submit(Some(TownLeafFrame { eligible: false, ..frame() }), true);
    run.submit(Some(frame()), false);
    assert_eq!((run.submitted, run.complete, run.owners, run.mixed, run.mask, run.shade, run.tiles),
               (3, 0, 0, 0, 0, 0, 0));
    run.submit(Some(TownLeafFrame { mixed: false, ..frame() }), true);
    assert_eq!((run.complete, run.mixed), (1, 0));
    run.submit(Some(frame()), true);
    assert_eq!((run.submitted, run.complete, run.owners, run.mixed, run.mask, run.shade, run.tiles),
               (5, 2, 2, 1, 2, 2, 14));
}

// A07. CPU receipts for the committed A05 photo trajectory only. No image readback.
#[cfg(skyarc_dusk_study)]
#[derive(Default)]
pub(super) struct VisualPages {
    pub want: Vec<usize>,
    pub shade: Vec<[u64; 2]>,
    pub mask: Vec<[u64; 2]>,
    pub avenue: u64,
    // [page, resident, available shadow instances, selected by the retained leaf key].
    pub shadow: Vec<[u64; 4]>,
    pub plan: Vec<usize>,
    pub active: Vec<usize>,
    pub settled: u8,
    pub limit: u64,
}

pub(super) struct Scene {
    #[cfg(skyarc_dusk_study)]
    pub(super) visual: Option<VisualPages>,
    #[cfg(skyarc_t2)]
    t2_epoch: u64,
    pub(super) mist_test: MistTest,
    pub(super) full_mirror: bool,
    #[cfg(skyarc_day_proof)]
    pub(super) day_view: super::lab218::DayView,
    proof218: Option<sea_proof::Relief>,
    pub(super) experiment218: super::lab218::Stats,
    pub(super) planar_encoded: bool,
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    pub(super) ga3: Option<super::ga3::Frame>,
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    pub(super) townleaf: Option<TownLeafFrame>,
    #[cfg(all(test, skyarc_t2))]
    pub(super) clear_pair: bool,
    // Count page-zero residential sectors at the real visibility callback.
    // No GPU readback, extra traversal or branch in a shipped build.
    #[cfg(all(test, skyarc_t2))]
    pub(super) housing: [usize; 5],
    #[cfg(all(test, skyarc_t2))]
    pub(super) force_standard: bool,
    #[cfg(all(test, skyarc_t2))]
    pub(super) invalid_rim_extent: bool,
    cover: super::mirror_crop::Cover,
    rects: Vec<[f32; 4]>,
    leaves: Option<LeafKey>,
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    leaf_lab: Option<super::j_leaf::Cache<{ world::TILE_COUNT.div_ceil(64) }>>,
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    still: Option<super::j_still_pass::Still>,
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    al7: Option<super::j_al7::Tracker>,
    #[cfg(all(feature = "jitter-lab", skyarc_t2))]
    pub(super) leaf_snap: Option<super::j_leaf_snap::Run>,
    #[cfg(test)]
    pub(super) rebuilt_foliage: bool,
    #[cfg(test)]
    pub(super) selected_city: bool,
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
    pub(super) flight294: Option<super::city294::City>,
    land: Geometry,
    stream: Stream,
    settle_at: Option<(Vec3, Vec3)>,
    avenues: Option<Buffer>,
    trees294:super::trees294::Trees,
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
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    settled: DepthStencilState,
    alpha: DepthStencilState,
    shade: DepthStencilState,
    #[cfg(feature = "facade-history")]
    pub(super) windows: super::windows::History,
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
    #[cfg(skyarc_t2)]
    pub(super) t2: Option<super::t2::Trial>,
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
    #[cfg(skyarc_t2)]
    pub(super) fn t2_composite<'a>(&'a self,base:&TextureRef,original:&'a RenderPipelineStateRef)->&'a RenderPipelineStateRef {
        self.t2.as_ref().map_or(original,|t| t.composite(base,original))
    }
    #[cfg(skyarc_t2)]
    pub(super) fn install_t2(&mut self, d: &DeviceRef, output: [u32;2]) {
        self.t2 = super::t2::Trial::install(d,self.size,output,&self.depth);
    }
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
            #[cfg(skyarc_t2)]
            t2: None,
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
    begin_with_depth(cmd, name, color, depth, measured, false)
}
fn begin_with_depth<'a>(
    cmd: &'a CommandBufferRef,
    name: &str,
    color: Option<&TextureRef>,
    depth: Option<&TextureRef>,
    measured: bool,
    keep_depth: bool,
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
        z.set_store_action(if color.is_some() && !keep_depth {
            MTLStoreAction::DontCare
        } else {
            MTLStoreAction::Store
        });
    }
    if measured {
        #[cfg(all(test, target_os = "macos"))]
        super::review::observe(pass, name);
        super::stages::attach(pass, name);
        #[cfg(any(feature = "jitter-lab", skyarc_dusk_stages))]
        super::j_stages::attach(cmd, pass, name);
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
pub(super) fn runs<'a>(
    tiles: &'a [Tile],
    mut accept: impl FnMut(&'a Tile) -> bool,
    mut draw: impl FnMut(Range<u32>),
) {
    let mut ix: Range<u32> = 0..0;
    for t in tiles.iter().filter(|t| accept(t)) {
        if ix.end != t.far.start {
            if !ix.is_empty() {
                draw(ix);
            }
            ix = t.far.clone()
        } else {
            ix.end = t.far.end;
        }
    }
    if !ix.is_empty() {
        draw(ix);
    }
}
fn subset<'a>(
    m: &Geometry,
    e: &Encoder,
    tiles: &'a [Tile],
    visible: impl FnMut(&'a Tile) -> bool,
) {
    runs(tiles, visible, |ix| m.draw(e, ix));
}
// The ranges and order of `subset` on a mixed city page. A run takes the
// fixed 3.5 pipeline only if every tile already merged into it qualifies.
fn mixed_subset<'a>(
    m: &'a Geometry,
    e: &Encoder,
    town: &RenderPipelineStateRef,
    fixed: &RenderPipelineStateRef,
    visible: impl FnMut(&'a Tile) -> bool,
    #[cfg(any(skyarc_day_proof, all(skyarc_t2, feature = "jitter-lab")))]
    mut mixed: Option<&mut bool>,
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))] pure_draws: &mut u32,
) {
    e.set_render_pipeline_state(town);
    let mut bound = false;
    mixsets::runs(&m.scenery, &m.pure35, visible, |pure, ix| {
        if pure != bound {
            e.set_render_pipeline_state(if pure { fixed } else { town });
            bound = pure;
        }
        #[cfg(all(test, target_os = "macos"))]
        FIXED_RUNS[0].fetch_add(u32::from(pure), std::sync::atomic::Ordering::Relaxed);
        #[cfg(any(skyarc_day_proof, all(skyarc_t2, feature = "jitter-lab")))]
        if bound && !ix.is_empty() {
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            { *pure_draws += 1; }
            if let Some(m) = mixed.as_deref_mut() { *m = true; }
        }
        m.draw(e, ix);
    });
}
// Same uniforms, material functions, depth state and triangle order as
// the clipped pass. Only use the no-discard entry when every primitive
// in the run has been proved to survive both mirror clip conditions.
// `fixed` holds the same two entries for part 3.5, on mixed city pages only.
fn reflected_runs(
    m: &Geometry,
    e: &Encoder,
    tiles: &[Tile],
    flags: &[bool],
    opaque: &RenderPipelineStateRef,
    clipped: &RenderPipelineStateRef,
    fixed: Option<[&RenderPipelineStateRef; 2]>,
    #[cfg(skyarc_day_proof)] mut mixed: Option<&mut bool>,
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    mut ga3: Option<&mut super::ga3::Filter>,
    visible: impl FnMut(&Tile) -> bool,
) {
    let mut mode = None;
    // Without a pair this is exactly `survey::mirror_runs`.
    let pure35: &[bool] = if fixed.is_some() { &m.pure35 } else { &[] };
    mixsets::mirror_runs(tiles, flags, pure35, visible, |dry, pure, ix| {
        // Trim after grouping, never split or merge a draw or change its PSO.
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        let ix = if let Some(filter) = ga3.as_deref_mut() {
            let kept = filter.trim(m.ga3.as_ref().map_or(&[], |p| p.blocks.as_slice()), ix);
            if kept.is_empty() { return; }
            kept
        } else { ix };
        if mode != Some((dry, pure)) {
            let [opaque, clipped] = fixed.filter(|_| pure).unwrap_or([opaque, clipped]);
            e.set_render_pipeline_state(if dry { opaque } else { clipped });
            mode = Some((dry, pure));
        }
        #[cfg(all(test, target_os = "macos"))]
        FIXED_RUNS[1].fetch_add(u32::from(pure), std::sync::atomic::Ordering::Relaxed);
        #[cfg(skyarc_day_proof)]
        if pure && fixed.is_some() && !ix.is_empty() {
            if let Some(m) = mixed.as_deref_mut() { *m = true; }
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
        self.bind(e, &u, t, false);
        e.set_fragment_texture(8, Some(&t.mirror));
        for m in &self.city {
            let which = if m.facade && self.flight294.is_some() { &pipes.k14 } else if m.facade { &pipes.facade } else { &pipes.town };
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
        #[cfg(skyarc_t2)]
        if let Some((p, _)) = self.rt.as_mut() { p.clear = None; }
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
    // Legacy non-temporal diagnostic. Never use it for a temporal comparison.
    // Take the fixed 3.5 pairs out, or put them back. Shadows do not use them.
    #[cfg(all(test, target_os = "macos"))]
    pub(super) fn swap_pure35(&mut self, held: &mut [Option<super::pipeline::Pure35>; 2]) {
        #[cfg(skyarc_t2)]
        assert!(!super::t2::requested(), "use the dedicated temporal replay");
        for (set, held) in [&mut self.daylight, &mut self.clear_dusk].into_iter().zip(held) {
            if let Some(p) = set {
                std::mem::swap(&mut p.pure35, held);
            }
        }
    }
    #[cfg(all(test, target_os = "macos"))]
    pub(super) fn swap_experiment(&mut self, programs: &mut Programs) {
        std::mem::swap(&mut self.rt.as_mut().expect("hardware RT").0, programs);
        self.invalidate_shadows();
    }

    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    pub(super) fn ga3_pages(&self) -> impl Iterator<Item=&super::ga3::Page> {
        self.city.iter().filter_map(|m| m.ga3.as_ref())
    }
    #[cfg(test)]
    pub fn build(d: &DeviceRef, q: &CommandQueueRef, gate: Gate) -> Result<Self, String> {
        Self::build_for_renderer(d, q, gate, #[cfg(all(skyarc_t2, feature = "jitter-lab"))] false)
    }
    pub(super) fn build_for_renderer(
        d: &DeviceRef, q: &CommandQueueRef, gate: Gate,
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        capture: bool,
    ) -> Result<Self, String> {
        let start = Instant::now();
        let bake = Bake::Survey;
        let can_trace = ray::supported(d);
        let super::city294::Prepared{flight:flight294,base:mut city,mut pages,mut builder,terrain,heights} =
            super::city294::Prepared::load(
                d, can_trace,
                #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
                (capture && can_trace),
            )?;
        let beacons = buffer(d, bytemuck::cast_slice(&city.lights));
        let avenues = buffer(d, bytemuck::cast_slice(&city.street_trees));
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        let leaf_lab = if super::j_leaf::enabled() {
            super::j_leaf::Cache::create(super::j_leaf::Bounds::scan(
                city.street_trees.iter().map(|v| (v.p, v.n, v.paint[0], v.part))
            ))
        } else { None };
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        let still = super::j_still_pass::Still::create(
            d, TimeOfDay::Day.sun().into(), &city.street_trees);
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        if still.is_none() && super::j_still::enabled() {
            eprintln!("SkyArc j-still invalid run reason=allocation_or_pipeline");
            super::j_still::stop();
        }
        let mut blocks = city.reflection_grid();
        let block_count = blocks.len();
        let vessels = std::mem::take(&mut city.vessels);
        let vessel_side = world::vessels::side(vessels.len());
        pages.insert(0, Geometry::city_base(d, city)?);
        #[cfg(skyarc_dusk_grid)]
        let mut dusk_grid = Vec::new();
        if let Some(b) = builder.as_mut() {
            b.add(&terrain, true);
            b.sun_bounds(&mut blocks);
            #[cfg(skyarc_dusk_grid)]
            { dusk_grid = b.dusk_grid(); }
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
        let inputs = Inputs::new(d, heights, &ridge, &blocks,
            #[cfg(skyarc_dusk_grid)]
            if trace.is_some() { &dusk_grid } else { &[] },
        )?;
        #[cfg(skyarc_dusk_grid)]
        drop(dusk_grid);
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
        #[cfg(feature = "moire-dev")]
        let super::pipeline::DevPrograms { raster, hardware, daylight, clear_dusk } =
            super::pipeline::DevPrograms::load(d, trace.is_some())?;
        #[cfg(feature = "moire-dev")]
        let rt = hardware.zip(trace);
        #[cfg(not(feature = "moire-dev"))]
        let raster = Programs::new(d, false)?;
        #[cfg(not(feature = "moire-dev"))]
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
        #[cfg(not(feature = "moire-dev"))]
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
        #[cfg(not(feature = "moire-dev"))]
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
        #[allow(unused_mut)]
        let mut scene = Self {
            mist_test: MistTest::Normal,
            full_mirror: false,
            #[cfg(skyarc_day_proof)]
            day_view: Default::default(),
            proof218: super::lab218::arm().sea().then(||sea_proof::Relief::new(heights)),
            experiment218: Default::default(),
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            ga3: None,
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            townleaf: None,
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            al7: super::j_al7::arm().map(|_| super::j_al7::Tracker::new(world::TILE_COUNT)),
            planar_encoded: false,
            #[cfg(all(test, skyarc_t2))]
            clear_pair: false,
            #[cfg(all(test, skyarc_t2))]
            housing: [0; 5],
            #[cfg(all(test, skyarc_t2))]
            force_standard: false,
            #[cfg(all(test, skyarc_t2))]
            invalid_rim_extent: false,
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
            trees294:super::trees294::Trees::new(d)?,
            city: pages,
            flight294,
            land,
            stream: geometry::stream(d, bake),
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
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            settled: {
                let z = DepthStencilDescriptor::new();
                z.set_depth_compare_function(MTLCompareFunction::Equal);
                z.set_depth_write_enabled(false);
                d.new_depth_stencil_state(&z)
            },
            alpha: depth(d, false, true),
            shade: depth(d, true, false),
            #[cfg(feature = "facade-history")]
            windows: super::windows::History::new(d),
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
            #[cfg(skyarc_dusk_study)]
            visual: None,
            leaves: None,
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            leaf_lab,
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            still,
            #[cfg(all(feature = "jitter-lab", skyarc_t2))]
            leaf_snap: None,
            #[cfg(test)]
            rebuilt_foliage: false,
            #[cfg(test)]
            selected_city: false,
            #[cfg(skyarc_t2)]
            t2_epoch: 0,
            first_city: Some(q.to_owned()),
        };
        #[cfg(skyarc_day_proof)]
        if scene.flight294.is_none() { Programs::day_log(0, "no_city", false, false); }
        #[cfg(skyarc_t2)]
        if scene.flight294.is_some() {
            #[cfg(test)]
            if std::env::var_os("SKYARC_HOLD_CLEAR").is_some() {
                assert!(std::env::var_os("SKYARC_ASYNC_PIPES").is_some());
                gate.set_active(false);
            }
            #[cfg(skyarc_dusk_study)]
            if let Some(prog)=scene.clear_dusk.as_mut() {
                prog.dusk_index=scene.inputs.dusk_bytes>scene.block_count as u32*16;
            }
            Programs::prepare_clear(d, gate, [
                (TimeOfDay::Day, scene.daylight.as_mut()),
                (TimeOfDay::Dusk, scene.clear_dusk.as_mut()),
                (TimeOfDay::Sunset, scene.rt.as_mut().map(|p| &mut p.0)),
            ]);
        }
        Ok(scene)
    }
    #[cfg(all(test, skyarc_t2))]
    pub(super) fn clear_probes(&self) -> impl Fn() -> bool {
        let jobs: Vec<_> = [
            (TimeOfDay::Day, self.daylight.as_ref()),
            (TimeOfDay::Dusk, self.clear_dusk.as_ref()),
            (TimeOfDay::Sunset, self.rt.as_ref().map(|p| &p.0)),
        ].into_iter().filter_map(|(t,p)| p.map(|p| (t,p.clone()))).collect();
        assert_eq!(jobs.len(), 3);
        move || jobs.iter().all(|(time, p)| p.optimized(*time).is_some())
    }

    pub fn cancel_uploads(&mut self, cmd: &CommandBufferRef) {
        self.car_upload.cancel(cmd);
        self.effects.cancel_uploads(cmd);
    }
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    pub(super) fn submit_leaf_lab(&mut self, marker: Option<u8>, temporal: bool) {
        if let Some(lab) = self.leaf_lab.as_mut() { lab.submit(marker, temporal); }
        if let Some(run) = self.leaf_snap.as_mut() { run.submit(); }
        if let Some(still) = self.still.as_mut() { still.planner.submit(marker, temporal); }
    }
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    pub(super) fn finish_leaf_lab(&mut self) {
        if let Some(lab) = self.leaf_lab.take() {
            lab.report();
            self.leaves = None;
        }
    }
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    pub(super) fn finish_still(&mut self) {
        if let Some(still) = self.still.take() {
            still.planner.report();
            self.leaves = None;
            self.t2_epoch = self.t2_epoch.wrapping_add(1);
        }
    }
    pub fn invalidate_shadows(&mut self) {
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        if let Some(run) = &mut self.leaf_snap { run.invalidate(); }
        self.clear_shadow_keys();
    }
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    pub(super) fn missed_drawable(&mut self) {
        if let Some(run) = &mut self.leaf_snap { run.dropped(); }
        self.clear_shadow_keys();
    }
    #[inline]
    fn clear_shadow_keys(&mut self) {
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        if let Some(still) = &mut self.still { still.planner.invalidate(); }
        #[cfg(skyarc_t2)]
        { self.t2_epoch = self.t2_epoch.wrapping_add(1); }
        #[cfg(feature = "facade-history")]
        self.windows.clear();
        self.cell = None;
        self.leaves = None;
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        if let Some(lab) = self.leaf_lab.as_mut() { lab.invalidate(); }
    }
    pub fn supports_rt(&self) -> bool {
        self.rt.is_some()
    }
    // The first fill is optional. On resume any remaining meshes are
    // transferred by the render thread under its normal per-frame budget.
    pub(super) fn stop_early_uploads(&self) {
        self.stream.close_early();
    }
    // Admissions and their pre-compaction charge, including worker uploads.
    pub(super) fn uploaded(&self) -> (u32, u64) { self.stream.uploaded }
    pub fn streaming(&self) -> bool {
        self.stream.pending()
    }
    // While the camera is stationary, accept completed uploads without
    // submitting frames. Present once when the new terrain set has settled.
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
    fn bind(&self, e: &Encoder, u: &Uniforms, targets: &Targets, allow_index: bool) -> u32 {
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
        self.bind_rays(e, u, allow_index)
    }
    fn bind_rays(&self, e: &Encoder, u: &Uniforms, _allow_index: bool) -> u32 {
        let mut sizes = [self.block_count as u32 * 16, 0, 0];
        if let Some((_, accel)) = self.rt.as_ref().filter(|_| u.optics[0] > 0.5) {
            let quad = u.flap[3] > 0.5;
            let arc49 = false;
            accel.bind_for(e, quad, arc49);
            sizes = accel.sizes_for(self.block_count, quad, arc49);
            // Publish the optional suffix only for the exact, checked solar
            // direction of this frame, including the history-enabled primary.
            #[cfg(skyarc_dusk_grid)]
            if _allow_index && self.inputs.dusk_bytes > sizes[0] && u.optics[0] == 1.
                && !quad && !arc49 && u.origin[3] == 0. && u.canopy_origin[2] == 0.
                && u.canopy_origin[0] == self.block_count as f32
                && u.climate[0] == 0. && u.atmosphere[..2] == [0., 0.]
                && u.sun == TimeOfDay::Dusk.sun().extend(0.24).to_array()
            {
                sizes[0] = self.inputs.dusk_bytes;
            }
        }
        // Naga's buffer size table follows the original runtime array declarations.
        e.set_fragment_bytes(20, 12, sizes.as_ptr().cast());
        e.set_vertex_bytes(20, 12, sizes.as_ptr().cast());
        sizes[0]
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
        let limit = cut.min(1350.).powi(2);
        for (model, geo) in f.models.iter().zip(cars) {
            let start = poses.len();
            for car in &model.cars {
                let Some((pos, q)) = f.visible_pose(car, time, Some(127), eye, limit, clip) else {
                    continue;
                };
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
    #[cfg(skyarc_t2)]
    pub(super) fn t2_ready(&self)->bool {
        // A non-test Mac has no night-only fields. In the mobile-budget
        // test the old town fallback lacks a temporal alpha contract.
        #[cfg(any(target_os = "ios", test))]
        let night = (self.nocturnal.as_ref().map(|p| p.t2b.is_some()), self.night_town.is_some());
        #[cfg(not(any(target_os = "ios", test)))]
        let night = (None, false);
        super::t2::libraries_ready(
            self.rt.as_ref().is_some_and(|(p,_)| p.t2b.is_some()),
            self.daylight.as_ref().map(|p| p.t2b.is_some()),
            self.clear_dusk.as_ref().map(|p| p.t2b.is_some()),
            night,
        )
    }
    #[cfg(skyarc_t2)]
    pub(super) fn t2_output<'a>(
        &self, cmd: &CommandBufferRef, t: &'a Targets, spatial: Option<&'a super::fx::Scaler>,
    ) -> &'a TextureRef {
        if let Some(trial) = &t.t2 {
            if let Some(rgb) = trial.resolve(cmd,&t.image,&t.depth,&self.linear) {
                return rgb;
            }
        }
        spatial.map_or(&*t.color, |scaler| scaler.encode(cmd,&t.color))
    }
    // Reuse one existing initialization submission. A menu has no flight
    // projection, so prime the scaler only with explicitly initialized inputs.
    #[cfg(skyarc_t2)]
    fn prime_temporal(&self, cmd: &CommandBufferRef, t: &Targets, trial: &super::t2::Trial) {
        if trial.resolve(cmd, &t.image, &t.depth, &self.linear).is_none() {
            begin_with_depth(cmd, "Prime Temporal on reset", Some(&t.image),
                Some(&t.depth), false, true).end_encoding();
            trial.prime_centered(cmd, &t.image, &t.depth);
        }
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
            #[cfg(all(skyarc_t2, target_os = "ios"))]
            let warm = t.t2.as_ref().filter(|tr| tr.start_warmup());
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
            #[cfg(all(skyarc_t2, target_os = "ios"))]
            if let Some(trial) = warm {
                self.prime_temporal(before, t, trial);
            }
            before.commit();
            before.wait_until_completed();
            let status = before.status();
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            if status == MTLCommandBufferStatus::Completed {
                if let Some(run) = &mut self.leaf_snap { run.warm_completed(); }
            }
            #[cfg(all(skyarc_t2, target_os = "ios"))]
            if let Some(trial) = warm {
                trial.finish_warmup(status == MTLCommandBufferStatus::Completed);
            }
            #[cfg(target_os = "macos")]
            let status = if status == MTLCommandBufferStatus::Completed {
                // On M5 Pro a single pass can shift the transient to the
                // second sample. Finish the second submission before using
                // its uploads and shadow keys on the presentation queue.
                self.invalidate_shadows();
                let settle = queue.new_command_buffer();
                settle.set_label("Stabilize first Mac scene");
                // Reuse the existing synchronous stabilization submission.
                // No new scene draw, tick, history phase or command buffer.
                #[cfg(skyarc_t2)]
                let warm = t.t2.as_ref().filter(|tr| tr.start_warmup());
                self.encode_snapshot(d, settle, t, v, session, false);
                #[cfg(skyarc_t2)]
                if let Some(trial) = warm {
                    self.prime_temporal(settle, t, trial);
                }
                settle.commit();
                settle.wait_until_completed();
                #[cfg(skyarc_t2)]
                if let Some(trial) = warm {
                    trial.finish_warmup(settle.status() == MTLCommandBufferStatus::Completed);
                }
                #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
                if settle.status() == MTLCommandBufferStatus::Completed {
                    if let Some(run) = &mut self.leaf_snap { run.warm_completed(); }
                }
                settle.status()
            } else {
                status
            };
            eprintln!("Scene initialization {status:?} {:?}", started.elapsed());
            if status != MTLCommandBufferStatus::Completed {
                self.invalidate_shadows();
                #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
                if self.still.is_some() {
                    eprintln!("SkyArc j-still invalid run reason=warmup_error");
                    super::j_still::stop();
                    self.finish_still();
                }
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
        if clear {
            // Still 1 m per texel. Even on the snap boundary all receivers
            // plus a filter margin fit in the light plane (60+1240+2 < 1536).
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
        let flight07 = !map && !v.map && !v.preview && !quad && !arc49 && !v.pose.arc49 && v.quality != 0;
        #[cfg(any(test, all(feature = "moire-dev", target_os = "macos")))]
        let flight07 = flight07 && !super::reference_304() && !super::reference_houses();
        let flight = self.flight294.as_ref().filter(|_| {
            !map && !v.map && !v.preview && !quad && !arc49 && v.quality != 0
        });
        #[cfg(all(test, skyarc_t2))]
        let flight = flight.filter(|_| std::env::var_os("SKYARC_CITY_FALLBACK").is_none());
        let prepare_city = |sides| flight.filter(|c| c.prepare(cmd, v.vp, t.size, sides, s.p, absolute, cutoff));
        // Validate the center K14 cut before any jittered raster. None is
        // a real fallback, never a request to re-dispatch this frame.
        #[cfg(skyarc_t2)]
        let t2 = t.t2.as_ref().filter(|tr| measured || tr.warming());
        #[cfg(skyarc_t2)]
        let ready = t2.is_some_and(|tr|tr.accepts(v,&u)) && pipes.t2b.is_some()
            && hardware.is_some() && flight.is_some() && !cabin;
        #[cfg(skyarc_t2)]
        #[cfg(any(target_os="ios",test))]
        let ready = ready && !(eligible_night && self.night_town.is_some());
        #[cfg(skyarc_t2)]
        let padded = if ready { super::t2::guard(v.vp,t.size) } else { v.vp };
        #[cfg(skyarc_t2)]
        let early = ready.then(|| prepare_city(planes(padded)));
        let library = if hardware.is_none() { 0 } else if clear { 3 }
            else if specialized { 2 } else { 1 };
        #[cfg(any(target_os = "ios", test))]
        let library = if eligible_night && self.nocturnal.is_some() { 4 } else { library };
        // The two programs are compiled from this exact library with the
        // same material, motion, jitter, exposure and reactive-mask contract.
        // Only the *decision* to use that contract enters temporal history.
        // A late compiler publication is not a change to the scene or lighting.
        #[cfg(skyarc_t2)]
        let clear_contract = !self.full_mirror && clear_frame(time, specialized, clear, &u);
        #[cfg(skyarc_t2)]
        let t2_uniforms = t2.and_then(|trial| {
            let enabled = early.flatten().is_some() && hardware.is_some()
                && !cabin && !v.pose.arc49 && !quad && !arc49 && !map;
            let program = super::t2::Program { library, clear_contract };
            trial.begin(v, &u, t.size, enabled, program, self.t2_epoch, session)
        });
        // Sample the pair once for both passes, after validating eligibility.
        #[cfg(skyarc_t2)]
        let pair = if t2_uniforms.is_some() && clear_contract { pipes.optimized(time) } else { None };
        // LS uses both halves of this precise snapshot or neither. Do not
        // reread a PSO slot after a late publication on the loader thread.
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        let al7_arm = super::j_al7::arm();
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        let joint = al7_arm == Some(super::j_al7::Arm::LS);
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        let pair = pair.filter(|p| !joint || {
            self.townleaf.is_some() && super::j_still::enabled() && flight07
                && session.is_some() && library == 2 && specialized && time == TimeOfDay::Day
                && v.camera == 0 && v.quality == 1 && hardware.is_some()
                && u.climate[0] == 0. && u.atmosphere[0] == 0.
                && self.foliage.width() == 3072 && self.foliage.height() == 3072
                && super::j_still::window(u.leaf_center).is_some()
                && self.still.as_ref().is_some_and(|s| u.sun[..3] == s.sun())
                && p.t2b.as_deref().is_some_and(|q| q.town_twin && q.pure35.is_some()
                    && matches!(q.leaf305.as_ref(), Some((_, true))))
        });
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        let mut al7 = super::j_al7::Receipt::default();
        // A Day job identifies this scene even while a frame uses raster or
        // another RT library. Observe that exit without enabling its program.
        // Read immutable job IDs only, never poll the ready slot a second time.
        #[cfg(skyarc_day_proof)]
        let day_job = if time == TimeOfDay::Day {
            self.daylight.as_ref().map_or(0, Programs::day_job)
        } else { 0 };
        #[cfg(skyarc_day_proof)]
        let day_bound = day_job != 0 && pipes.day_job() == day_job;
        #[cfg(skyarc_t2)]
        let t2_active = t2_uniforms.is_some();
        // T2 has confirmed this frame. Publish one center to the depth pass,
        // temporal receiver copy and mirror before any encoder reads either.
        #[cfg(all(feature = "jitter-lab", skyarc_t2))]
        let (leaf_plan, t2_uniforms, leaf_scope) = {
            let mut temporal = t2_uniforms;
            // Keep caster membership canonical on a transient T2, camera or
            // program bypass. Outside the opted-in Day profile use the stock key.
            let scope = self.leaf_snap.is_some() && flight07 && v.quality == 1
                && time == TimeOfDay::Day && hardware.is_some()
                && super::t2::mode() == super::t2::Mode::T2;
            let plan = self.leaf_snap.as_mut().and_then(|run| {
                let eligible = scope && v.camera == 0 && clear_contract && t2_active;
                let plan = run.plan(eligible, time.sun(), absolute, u.leaf_center);
                if measured && plan.is_none() {
                    run.bypass_reason(scope, v.camera == 0, clear_contract, t2_active);
                }
                plan
            });
            if let (Some(plan), Some(jittered)) = (&plan, &mut temporal) {
                u.leaf_center = plan.center;
                jittered.leaf_center = plan.center;
            }
            (plan, temporal, scope)
        };
        #[cfg(all(test, skyarc_t2))]
        { self.clear_pair = t2_active && pair.is_some(); }
        #[cfg(skyarc_t2)]
        let clip = if t2_active { planes(padded) } else { clip };
        let rim_view = v.vp;
        #[cfg(skyarc_t2)]
        let rim_view = if t2_active { padded } else { rim_view };
        #[cfg(skyarc_t2)]
        let mut leaf_event = 0u8;
        #[cfg(skyarc_t2)]
        let mut terrain = super::t2::Terrain::new();
        let screen = &u;
        #[cfg(skyarc_t2)]
        let screen = t2_uniforms.as_ref().unwrap_or(screen);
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
                Mat4::from_cols_array(&screen.vp) * Mat4::from_quat(s.q),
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
            send(e, screen);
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
        send(e, screen);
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
                self.bind_rays(e, &u, false);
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
        #[cfg(test)]
        { self.rebuilt_foliage = false; }
        if direct && quality >= 0 {
            let mut key = LeafKey {
                center: u.leaf_center,
                specialized,
                clear,
                time,
                tiles: [0; world::TILE_COUNT.div_ceil(64)],
            };
            let trees_only = clear;
            #[cfg(all(feature = "jitter-lab", skyarc_t2))]
            let trees_only = trees_only || leaf_scope;
            let original = |key: &mut LeafKey| {
                for tile in &self.land.tiles {
                    if tile.center.distance_squared(absolute) <= (tile.radius + 2060.).powi(2)
                        && self.stream.active.get(&tile.id).is_some_and(|g| !trees_only || g.has_trees())
                    {
                        key.mark(tile.id);
                    }
                }
            };
            #[cfg(not(all(feature = "jitter-lab", skyarc_t2)))]
            original(&mut key);
            #[cfg(all(feature = "jitter-lab", skyarc_t2))]
            let audit = if let Some(plan) = leaf_plan {
                let selection = plan.select(&self.land.tiles, |id|
                    self.stream.active.get(&id).map(|g| g.has_trees()));
                key.tiles = selection.tiles;
                Some(selection)
            } else {
                original(&mut key);
                None
            };
            let raw_changed = self.leaves.as_ref() != Some(&key);
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            let plan = self.leaf_lab.as_mut().map(|lab| {
                let same = self.leaves.as_ref().is_some_and(|old| old.center == key.center
                    && old.specialized == specialized && old.clear == clear && old.time == time);
                // Use the same published primary as the color pass. Never
                // scissor a joint frame on a missing, late or fallback pair.
                let ready = !Programs::townleaf_requested() || (self.townleaf.is_some()
                    && pair.and_then(|p| p.t2b.as_deref()).is_some_and(|p|
                        p.town_twin && p.pure35.is_some() && matches!(p.leaf305.as_ref(), Some((_, true)))));
                let view = (ready && measured && super::j_leaf::enabled() && flight07 && v.camera == 0 && v.quality == 1 && hardware.is_some()
                    && t2_active && time == TimeOfDay::Day && specialized && clear_contract
                    && Vec3::from_slice(&u.sun) == Vec3::new(0.63, 0.92, 0.42).normalize()
                    && self.foliage.width() == 3072 && self.foliage.height() == 3072)
                    .then(|| super::j_leaf::View {
                        eye: eye.to_array(), absolute: absolute.to_array(), center: key.center,
                        sun: Vec3::from_slice(&u.sun).to_array(), sides: clip.map(|p| p.to_array()),
                    });
                // Receivers include visible groves outside the caster scheduler.
                let verified = self.stream.active.values().all(|g| g.leaf_bounds.known());
                lab.plan(measured, u.sun, view, verified, same, &key.tiles, |id|
                    self.stream.active.get(&id).map(|g| g.leaf_bounds).unwrap_or_default())
            });
            let draw_foliage = raw_changed;
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            let draw_foliage = plan.as_ref().map_or(draw_foliage, |p| p.redraw);
            // Publish only the actual caster set. A skipped raw transition changes
            // neither the depth attachment nor the leaf confidence of this frame.
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            if let Some(p) = &plan { key.tiles = p.pages; }
            // A same-ID upload may change the depth attachment without changing
            // the raw mask. Check it before publishing a hit or a T2 event.
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            let still_decision = self.still.as_mut().map(|still| {
                let eligible = measured && super::j_still::enabled() && t2_active && flight07
                    && (!joint || pair.is_some())
                    && v.camera == 0 && v.quality == 1 && time == TimeOfDay::Day
                    && specialized && clear_contract && hardware.is_some() && u.sun[..3] == still.sun()
                    && self.foliage.width() == 3072 && self.foliage.height() == 3072;
                let stream = &self.stream.active;
                let tiles = self.land.tiles.iter().filter(|t| key.contains(t.id))
                    .map(|t| (t.id, stream[&t.id].still));
                still.begin(measured, eligible, draw_foliage, u.sun, key.center, tiles)
            });
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            let draw_foliage = still_decision.as_ref().map_or(draw_foliage, |d| d.redraw);
            if draw_foliage {
                #[cfg(skyarc_t2)]
                {
                    // A snapped center changes filtering. A caster-set change
                    // can reveal a new full-strength shadow within the reach.
                    // Keep 2060 m scheduling churn from discarding all nearby
                    // history. Include a 120 m center snap and a conservative
                    // 48 m tree shadow along the current directional light.
                    let reach = (1240. + 120. + 48. / u.sun[1].max(0.01)).min(2060.);
                    let changed = self.leaves.as_ref().is_none_or(|old| {
                        old.tiles != key.tiles && self.land.tiles.iter().any(|tile|
                            old.contains(tile.id) != key.contains(tile.id)
                            && tile.center.distance_squared(absolute) <= (reach + tile.radius).powi(2))
                    });
                    leaf_event = if changed { 4 } else { 1 };
                    #[cfg(feature = "jitter-lab")]
                    if plan.as_ref().is_some_and(|p| p.strong)
                        || still_decision.as_ref().is_some_and(|d| d.strong) { leaf_event = 4; }
                }
            }
            #[cfg(all(feature = "jitter-lab", skyarc_t2))]
            if let Some(run) = self.leaf_snap.as_mut().filter(|_| measured) {
                let delta = self.leaves.as_ref().map(|old|
                    (old.center != key.center, old.tiles != key.tiles));
                run.decision(audit.is_some(), t2_active, leaf_event, delta);
            }
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            let still = still_decision.and_then(|d| d.work);
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            let original = still.is_none();
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            if let (Some(work), Some(still)) = (still, &mut self.still) {
                let stream = &self.stream.active;
                still.strips(cmd, measured, &work, &self.inputs, |id| &stream[&id]);
                #[cfg(test)]
                { self.rebuilt_foliage = true; }
                let e = still.resolve_pass(cmd, &self.foliage, measured);
                still.resolve(e, &work, key.center);
                // Shrubs still thin from the moving hub, exactly as before.
                e.set_depth_stencil_state(&self.shade);
                send(e, &u);
                self.inputs.bind(e);
                e.set_render_pipeline_state(&pipes.foliage);
                still.direct_streets(e, &work);
                for tile in self.land.tiles.iter().filter(|t| key.contains(t.id)) {
                    let page = &self.stream.active[&tile.id];
                    if work.direct.binary_search(&tile.id).is_ok() {
                        page.shadow_grove(e);
                    } else {
                        page.shadow_stems(e, false);
                    }
                }
                e.end_encoding();
                still.planner.recycle(work);
            }
            #[cfg(not(all(skyarc_t2, feature = "jitter-lab")))]
            let original = true;
            // draw_foliage itself also decides whether the key is recorded.
            if draw_foliage && original {
                #[cfg(test)]
                { self.rebuilt_foliage = true; }
                let e = pass("Foliage sunlight", None, Some(&self.foliage));
                #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
                if let Some([x, y, w, h]) = plan.as_ref().and_then(|p| p.scissor) {
                    e.set_scissor_rect(MTLScissorRect {
                        x: x.into(), y: y.into(), width: w.into(), height: h.into(),
                    });
                }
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
                #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
                if !measured && self.foliage.width() == 3072 && self.foliage.height() == 3072 {
                    if let Some(still) = self.still.as_ref() {
                        still.prime(cmd, &self.inputs, &self.foliage);
                    }
                }
            }
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            if let (Some(tracker), Some(arm)) = (self.al7.as_mut(), al7_arm) {
                // Include the synchronous warm-up generation. Only measured
                // submissions get a row in cadence.
                al7.arm = arm as u8;
                let stream = &self.stream.active;
                tracker.observe(&mut al7, self.leaves.as_ref().map(|k| k.tiles.as_slice()),
                    &key.tiles, key.center, u.sun, raw_changed, draw_foliage, leaf_event, self.t2_epoch,
                    |id| stream[&id].still.serial());
                if measured {
                    if let Some(still) = &self.still { still.planner.receipt(&mut al7); }
                    al7.valid &= arm.still() == self.still.is_some()
                        && key.center == screen.leaf_center && u.sun == screen.sun;
                }
            }
            // Either path has filled the map for exactly this key.
            if draw_foliage {
                self.leaves = Some(key);
            }
            #[cfg(all(feature = "jitter-lab", skyarc_t2))]
            if let (Some(run), Some(selection)) = (&mut self.leaf_snap, audit) {
                run.record(selection, leaf_event, measured);
            }
        }
        #[cfg(skyarc_dusk_study)]
        let mut visual = if measured { self.visual.take() } else { None };
        #[cfg(skyarc_dusk_study)]
        if let Some(p) = &mut visual {
            (p.plan, p.active, p.settled, p.limit) = self.stream.capture_residency();
            p.avenue = self.avenues.as_ref().map_or(0, |a| a.length() / 44);
            // Off-camera trees can cast into the view. Account for the whole light footprint.
            if direct && quality >= 0 {
                for tile in &self.land.tiles {
                    if tile.center.distance_squared(absolute) <= (tile.radius + 2060.).powi(2) {
                        let page = self.stream.active.get(&tile.id);
                        let selected = self.leaves.as_ref().is_some_and(|k| k.contains(tile.id));
                        p.shadow.push([tile.id as u64, page.is_some() as u64,
                            page.map_or(0, |m| u64::from(m.caster_instances())), selected as u64]);
                    }
                }
            }
        }
        let mut sea =
            world::water::visible(&self.water, Vec3::new(eye.x, -s.p.y, eye.z), &clip, cutoff)
                .peekable();
        // Match the tested 217 SEA guard. Never infer lake visibility from the planar pass.
        self.experiment218 = super::lab218::Stats::default();
        #[cfg(skyarc_t2)]
        { self.experiment218.clear_pair = pair.is_some(); }
        self.experiment218.library = library;
        self.experiment218.hidden_sea = self.proof218.is_some()
            && !self.full_mirror
            && !map && !v.map && !v.preview && !quad && !cabin && v.camera == 0
            && matches!(t.size,[2853,2007] | [1536,1081] | [2048,1440])
            && u.atmosphere[3] > 0.
            && sea.peek().is_some()
            && self.proof218.as_ref().is_some_and(|r|r.hidden(v.vp, eye, absolute, cutoff));
        self.planar_encoded = u.atmosphere[3] > 0. && sea.peek().is_some() && !self.experiment218.hidden_sea;
        #[cfg(skyarc_day_proof)]
        let (mut day_mirror, mut day_reflected) = (false, false);
        if self.planar_encoded {
            let rev = screen.mirror();
            #[cfg(skyarc_t2)]
            let pipes = if t2_active && rev.origin[3] == 1. && rev.canopy_origin[1] == 0. {
                pair.unwrap_or(pipes)
            } else { pipes };
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            if measured && al7_arm.is_some() {
                al7.mirror = pair.is_some_and(|p| std::ptr::eq(p, pipes));
                al7.valid &= rev.leaf_center == screen.leaf_center && rev.sun == screen.sun;
            }
            #[cfg(skyarc_day_proof)]
            {
                day_mirror = measured && day_bound && pipes.pure35.is_some()
                    && pair.is_some_and(|p| std::ptr::eq(p, pipes));
            }
            let sides = planes(Mat4::from_cols_array(&rev.vp));
            #[cfg(skyarc_t2)]
            let sides = if t2_active {
                // Mirrored jitter is defined in primary-input units. Pad by
                // at least half a sample in both primary and mirror units.
                let mirror = mirror_size(t.size);
                let dim = [mirror[0].min(t.size[0]), mirror[1].min(t.size[1])];
                planes(super::t2::guard(Mat4::from_cols_array(&u.mirror().vp),dim))
            } else { sides };
            let e = pass(
                "Planar reflection",
                Some(&t.mirror),
                Some(&t.mirror_depth),
            );
            self.bind(e, &rev, t, false);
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

            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            let mut ga3 = if measured && self.ga3.is_some() {
                let eligible = t2_active && flight07 && flight.is_some() && hardware.is_some()
                    && v.quality == 1 && v.camera == 0 && !self.full_mirror;
                if let Some(f) = &mut self.ga3 { f.planar = true; f.eligible = eligible; }
                if eligible && v.vp.is_finite() && screen.inv.iter().chain(&rev.inv).all(|x| x.is_finite()) {
                    super::ga3::Filter::new(&rev.vp, rev.origin)
                } else { None }
            } else { None };
            for m in &self.city {
                let (opaque, clipped) = if m.facade && self.flight294.is_some() {
                    (&pipes.k14, &pipes.k14_clip)
                } else if m.facade {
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
                    pipes
                        .pure35
                        .as_ref()
                        .filter(|_| !m.facade)
                        .map(|p| [&*p.main, &*p.mirror]),
                    #[cfg(skyarc_day_proof)]
                    day_mirror.then_some(&mut day_reflected),
                    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
                    if m.facade { ga3.as_mut() } else { None },
                    |t| visible(&sides, t) && range(t, 0.18),
                );
            }

            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            if let (Some(f), Some(filter)) = (&mut self.ga3, ga3) { f.stats = Some(filter.stats); }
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
                    None,
                    #[cfg(skyarc_day_proof)] None,
                    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
                    None,
                    |t| visible(&sides, t),
                );
            }
            e.set_depth_stencil_state(&self.alpha);
            triangle(e, &pipes.sky, 3);
            e.end_encoding();
        }
        #[cfg(skyarc_t2)]
        let selected = early.unwrap_or_else(||prepare_city(clip));
        #[cfg(not(skyarc_t2))]
        let selected = prepare_city(clip);
        #[cfg(skyarc_t2)]
        if let Some(j) = t2_uniforms {
            u.vp = j.vp;
            u.inv = j.inv;
        }
        #[cfg(test)]
        { self.selected_city = selected.is_some(); }
        let window = flight.filter(|_| matches!(time, TimeOfDay::Dusk | TimeOfDay::Sunset)).map(|c|&c.glass);
        // Primary flight view only. xyzw = block count, opaque facade mask,
        // survey flag, lighting switches. The mirror has already been encoded.
        #[cfg(feature = "facade-history")]
        let history = selected.is_some() && !cabin && hardware.is_some()
            && v.quality == 1 && self.windows.active() && u.size[3] == 0.;
        #[cfg(skyarc_t2)]
        let history = if t2_active {
            // A temporal frame cannot feed the centered W4 history. Keep its
            // storage and PSO ready for the next ineligible or fallback frame.
            self.windows.clear();
            false
        } else {
            history
        };
        #[cfg(feature = "facade-history")]
        if history { u.canopy_origin[1] = 1.; }
        #[cfg(not(feature = "facade-history"))]
        let history = false;
        let keep_depth = history;
        #[cfg(skyarc_t2)]
        let keep_depth = keep_depth || t2_active;
        #[cfg(skyarc_t2)]
        let pipes = if t2_active { pair.unwrap_or(pipes).t2b.as_deref().expect("validated T2b primary") } else { pipes };
        let e = begin_with_depth(cmd, "Survey and flight", Some(&t.image), Some(&t.depth),
                                 measured, keep_depth);
        #[cfg(skyarc_dusk_study)]
        let index_ok=t2_active && flight07 && library==3 && v.camera==0 && v.quality==1
            && time==TimeOfDay::Dusk && clear_contract && pipes.dusk_index
            && pair.and_then(|p| p.t2b.as_deref()).is_some_and(|p| std::ptr::eq(p, pipes));
        #[cfg(not(skyarc_dusk_study))]
        let index_ok=false;
        let _bound_bytes=self.bind(e, &u, t, index_ok);
        #[cfg(skyarc_dusk_study)]
        if measured {
            self.experiment218.dusk_grid_id=(index_ok && _bound_bytes>self.block_count as u32 * 16) as u8;
        }
        e.set_fragment_texture(8, Some(&t.mirror));
        e.set_depth_stencil_state(&self.opaque);
        #[cfg(skyarc_t2)]
        if t2_active {
            // Read only by translucent PSOs. Opaque output never blends.
            e.set_blend_color(0.,0.,0.,128./255.);
        }
        #[cfg(any(skyarc_day_townleaf, skyarc_dusk_leaf, all(skyarc_t2, feature = "jitter-lab")))]
        let trees294 = flight.map(|_| &self.trees294);
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        let leaf = pipes.leaf305.as_ref(); // only ever set on the T2 primary
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        let foam_trial = Programs::foam_trial().filter(|_| self.townleaf.is_some());
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        let mut receipt = self.townleaf.as_mut().filter(|_| measured);
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        let mut mask_ids = (measured && al7_arm.is_some_and(|a| a.town()))
            .then(|| [0u64; world::TILE_COUNT.div_ceil(64)]);
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        if measured && al7_arm.is_some() {
            al7.primary = pair.and_then(|p| p.t2b.as_deref()).is_some_and(|p| std::ptr::eq(p, pipes));
            al7.crowns = matches!(leaf, Some((_, true)));
            al7.same = true;
        }
        #[cfg(skyarc_day_proof)]
        let day_scope = self.day_view.enabled() && day_bound && flight07 && selected.is_some()
            && session.is_some() && t2_active && clear_contract && library == 2 && v.camera == 0
            && v.quality == 1 && hardware.is_some() && window.is_none();
        #[cfg(skyarc_day_proof)]
        let mut day_mixed = false;
        #[cfg(skyarc_day_proof)]
        let day_primary = day_scope && measured && pipes.pure35.is_some()
            && pair.and_then(|p| p.t2b.as_deref()).is_some_and(|p| std::ptr::eq(p, pipes));
        #[cfg(any(skyarc_day_townleaf, skyarc_dusk_leaf))]
        let crowns = pipes.primary_crowns.as_ref().filter(|_| {
            #[cfg(skyarc_day_townleaf)]
            if time == TimeOfDay::Day { return day_scope && pair.is_some(); }
            // Clear Dusk always keeps the A3T window overlay. Its explicit
            // presence is required here, unlike the Day-only receipt above.
            #[cfg(skyarc_dusk_leaf)]
            if time == TimeOfDay::Dusk {
                return flight07 && selected.is_some() && window.is_some() && v.camera == 0
                    && v.quality == 1 && hardware.is_some() && t2_active && clear_contract
                    && library == 3 && pipes.pure35.is_some() && Programs::dusk_leaf_enabled()
                    && pair.and_then(|p| p.t2b.as_deref()).is_some_and(|p| std::ptr::eq(p, pipes));
            }
            false
        });
        #[cfg(any(skyarc_day_townleaf, skyarc_dusk_leaf))]
        let leaf = crowns.map(|p| {
            #[cfg(skyarc_dusk_study)]
            let first = time != TimeOfDay::Dusk || !Programs::dusk_late();
            #[cfg(not(skyarc_dusk_study))]
            let first = true;
            (&p.mask, first)
        });
        #[cfg(any(skyarc_day_townleaf, skyarc_dusk_leaf))]
        let mut crown_draws = super::lab218::CrownDraws::default();
        #[cfg(any(skyarc_day_townleaf, skyarc_dusk_leaf))]
        let mut receipt = (measured && crowns.is_some()).then_some(&mut crown_draws);
        #[cfg(any(skyarc_day_townleaf, skyarc_dusk_leaf, all(skyarc_t2, feature = "jitter-lab")))]
        let street_mask = |mask: &RenderPipelineStateRef| {
            e.set_render_pipeline_state(mask);
            if let Some(a) = &self.avenues {
                e.set_vertex_buffer(0, Some(a), 0);
                if let Some(trees)=trees294 {trees.draw(e,0..24,a.length()/44)}
                else {e.draw_primitives_instanced(TRI, 0, 24, a.length() / 44)}
            }
        };
        // Mask first: crowns settle depth before anything opaque is shaded.
        // Same tiles, buffers and order as the shading draw further down.
        #[cfg(any(skyarc_day_townleaf, skyarc_dusk_leaf, all(skyarc_t2, feature = "jitter-lab")))]
        if let Some((mask, true)) = leaf {
            street_mask(mask);
            if let Some(f) = receipt.as_deref_mut() {
                f.pre = self.avenues.as_ref().map_or(0, |a| a.length() / 44);
            }
            for t in &self.land.tiles {
                if visible(&clip, t) && t.center.distance_squared(focus) < geometry::DETAIL.powi(2) {
                    if let Some(m) = self.stream.active.get(&t.id) {
                        let _instances = m.grove(e, t, absolute, trees294);
                        #[cfg(skyarc_dusk_study)]
                        if let Some(p) = &mut visual { p.mask.push([t.id as u64, _instances]); }
                        #[cfg(any(skyarc_day_townleaf, skyarc_dusk_leaf))]
                        if let Some(f) = receipt.as_deref_mut() {
                            f.mask_tiles += usize::from(_instances != 0);
                            f.mask_instances += _instances;
                        }
                        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
                        if let Some(f) = receipt.as_deref_mut() { f.mask_tiles += 1; }
                        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
                        if let Some(ids) = mask_ids.as_mut() {
                            let bit = 1u64 << (t.id % 64);
                            al7.same &= ids[t.id / 64] & bit == 0;
                            ids[t.id / 64] |= bit;
                        }
                    }
                }
            }
        }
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
        #[cfg(all(test, skyarc_t2))]
        let counts = std::cell::Cell::new([0usize; 5]);
        let continuous_rim = flight07 && cutoff > world::RESIDENTIAL_REACH
            && flight.is_some_and(|city| city.rim.has_pairs());
        // Only the validated Rim draw has far windows that need the long
        // wall band. A declined encoder falls through to the regular list.
        let primary = |page, t: &Tile, paired: bool| {
            let near = range(t, detail);
            let keep = city_range(page, t.reach, flight07, near)
                || page0_backing(page, t.reach, paired);
            #[cfg(all(test, skyarc_t2))]
            if page == 0 {
                let mut stats = counts.get();
                if t.reach == world::RESIDENTIAL_REACH {
                    stats[0] += 1;
                    stats[1] += usize::from(near);
                    stats[2] += usize::from(keep);
                    if keep && !near { stats[3] += t.far.len() / 3; }
                } else if keep && !near && t.reach == 10000. {
                    stats[4] += 1;
                }
                counts.set(stats);
            }
            keep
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
            for (id, m) in self.city.iter().enumerate() {
                for (i,tile) in m.scenery.iter().enumerate() {
                    if !visible(&clip,tile) || !primary(id, tile, continuous_rim) { continue; }
                    stats.batches+=1;
                    stats.selected+=tile.far.len() as u64 / 3;
                    if m.occ.len()==m.scenery.len() && super::lab218::reject(&m.occ[i],s.p,&p6) {
                        stats.rejected+=1;
                        stats.triangles+=tile.far.len() as u64 / 3;
                    }
                }
            }
        }
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        let mut audit = super::lab218::Town::default();
        #[cfg(skyarc_day_proof)]
        let mut day_owners = 0u8;
        for (id,m) in self.city.iter().enumerate() {
            if id==0 {
                #[cfg(all(test, skyarc_t2))]
                let use_rim = !self.force_standard;
                #[cfg(not(all(test, skyarc_t2)))]
                let use_rim = true;
                #[cfg(all(test, skyarc_t2))]
                counts.set([0; 5]); // exclude optional lab counters
                let rim_size = t.size;
                #[cfg(all(test, skyarc_t2))]
                let rim_size = if self.invalid_rim_extent { [0, rim_size[1]] } else { rim_size };
                if use_rim && flight.is_some_and(|c| c.rim.draw(
                    e,m,town,pipes.pure35.as_ref().map(|p| &*p.main),rim_view,rim_size,s.p,eye,continuous_rim,
                    |t| visible(&clip,t),|t| primary(id, t, continuous_rim),
                    #[cfg(skyarc_day_proof)] day_primary.then_some(&mut day_mixed),
                    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
                    receipt.as_deref_mut().map(|f| &mut f.mixed),
                    #[cfg(all(skyarc_t2, feature = "jitter-lab"))] &mut audit.pure,
                )) {continue}
            } else if let Some(selected)=selected {
                if matches!(id,1|12) {
                    e.set_render_pipeline_state(&pipes.k14);
                    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
                    let mut masked = false;
                    if let Some(window) = window {
                        window.district(e, &pipes.a3t, id,
                            #[cfg(all(skyarc_t2, feature = "jitter-lab"))] &mut masked,
                        );
                    }
                    selected.draw(e,id);
                    #[cfg(skyarc_day_proof)]
                    { day_owners |= if id == 1 { 1 } else { 2 }; }
                    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
                    {
                        let bit = if id == 1 { 1 } else { 2 };
                        audit.owners |= bit;
                        if masked { audit.masked |= bit; }
                    }
                    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
                    if let Some(f) = receipt.as_deref_mut() {
                        f.owners |= if id == 1 { 1 } else { 2 };
                    }
                }
                continue
            }
            let shown = |t: &Tile| visible(&clip, t) && primary(id, t, false);
            if let Some(p) = pipes.pure35.as_ref().filter(|_| !m.facade) {
                mixed_subset(m, e, town, &p.main, shown,
                    #[cfg(skyarc_day_proof)] day_primary.then_some(&mut day_mixed),
                    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
                    receipt.as_deref_mut().map(|f| &mut f.mixed),
                    #[cfg(all(skyarc_t2, feature = "jitter-lab"))] &mut audit.pure,
                );
                continue;
            }
            e.set_render_pipeline_state(if m.facade && self.flight294.is_some() { &pipes.k14 }
                else if m.facade { &pipes.facade } else { town });
            subset(m, e, &m.scenery, shown);
        }
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        if measured && session.is_some() && (Programs::town_columns() || al7_arm.is_some()) {
            audit.eligible = t2_active && flight07 && selected.is_some() && clear_contract
                && v.camera == 0 && v.quality == 1 && hardware.is_some() && !self.full_mirror;
            audit.library = library;
            audit.twin = pipes.town_twin;
            audit.mixed = pipes.pure35.is_some();
            self.experiment218.town = audit;
        }
        #[cfg(all(test, skyarc_t2))]
        { self.housing = counts.get(); }
        if let Some(window) = window {
            window.draw(e,&pipes.a3t,&pipes.facade,&self.opaque,selected.is_some(),|t| visible(&clip,t),range);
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
                #[cfg(skyarc_dusk_study)]
                if let Some(p) = &mut visual { p.want.push(t.id); }
                if let Some(m) = self.stream.active.get(&t.id) {
                    #[cfg(skyarc_t2)]
                    if t2_active { terrain.mark(t.id,true); }
                    fine.push((t, m));
                    return false;
                }
            }
            #[cfg(skyarc_t2)]
            if t2_active { terrain.mark(t.id,false); }
            true
        });
        e.set_render_pipeline_state(&pipes.land);
        for (_, m) in &fine {
            m.draw(e, 0..m.cut);
        }
        // One immutable clear-pair snapshot for primary and reflection.
        // Use the same guarded path for a matching warm encoder.
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        let sea_pipe = pipes.foam305.as_ref().filter(|_| {
            al7_arm == Some(super::j_al7::Arm::L) && foam_trial == Some(true)
                && time == TimeOfDay::Day && library == 2 && clear_contract && t2_active
                && hardware.is_some() && flight07 && selected.is_some() && window.is_none()
                && v.camera == 0 && v.quality == 1 && pipes.town_twin && pipes.pure35.is_some()
                && matches!(leaf, Some((_, true))) && u.climate[0] == 0. && u.atmosphere[0] == 0.
                && pair.and_then(|p| p.t2b.as_deref()).is_some_and(|p| std::ptr::eq(p, pipes))
        });
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        let bound_sea = sea_pipe.unwrap_or(&pipes.sea);
        #[cfg(not(all(skyarc_t2, feature = "jitter-lab")))]
        let bound_sea = &pipes.sea;
        e.set_render_pipeline_state(bound_sea);
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        let first_range = foam_trial.is_some() && sea.peek().is_some_and(|i| !i.is_empty());
        for i in sea {
            e.draw_indexed_primitives(
                TRI,
                i.len() as u64,
                MTLIndexType::UInt32,
                &self.grid,
                i.start as u64 * 4,
            );
        }
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        if let Some(f) = receipt.as_deref_mut() {
            f.foam = sea_pipe.is_some();
            f.wet = first_range;
        }
        if let Some((batch, n)) = traffic.filter(|_| night) {
            e.set_render_pipeline_state(&pipes.headlights);
            e.set_depth_stencil_state(&self.alpha);
            e.set_vertex_buffer(0, Some(&batch), 0);
            e.draw_primitives_instanced(TRI, 0, 30, n);
            e.set_depth_stencil_state(&self.opaque);
        }
        #[cfg(not(any(skyarc_day_townleaf, skyarc_dusk_leaf, all(skyarc_t2, feature = "jitter-lab"))))]
        let trees294=flight.map(|_|&self.trees294);
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        if let Some((mask, first)) = leaf {
            if !first {
                street_mask(mask);
                for (tile, m) in &fine {
                    m.grove(e, tile, absolute, trees294);
                }
            }
            e.set_depth_stencil_state(&self.settled);
            if measured {
                // Exclude warm-up. This proves encoder selection, not RT hit count.
                static FIRST_MASK: std::sync::Once = std::sync::Once::new();
                FIRST_MASK.call_once(|| {
                    let name = if *first && pipes.town_twin { "townleaf305" }
                        else if *first { "leafpre305" } else { "leaf305" };
                    let avenues = self.avenues.as_ref().map_or(0, |a| a.length() / 44);
                    eprintln!("Arc07 {name} mask_encoded avenues={avenues} fine_tiles={}", fine.len());
                });
            }
        }
        #[cfg(skyarc_dusk_study)]
        if let Some((mask, false)) = leaf {
            e.set_depth_stencil_state(&self.opaque);
            street_mask(mask);
            if let Some(f) = receipt.as_deref_mut() {
                f.pre = self.avenues.as_ref().map_or(0, |a| a.length() / 44);
            }
            for (tile,m) in &fine {
                let n=m.grove(e,tile,absolute,trees294);
                if let Some(p) = &mut visual { p.mask.push([tile.id as u64, n]); }
                if let Some(f) = receipt.as_deref_mut() {
                    f.mask_tiles += usize::from(n!=0);
                    f.mask_instances += n;
                }
            }
        }
        #[cfg(any(skyarc_day_townleaf, skyarc_dusk_leaf))]
        if let Some(p) = crowns {
            e.set_depth_stencil_state(&p.settled);
            e.set_render_pipeline_state(&p.shade);
        } else {
            e.set_render_pipeline_state(&pipes.grove);
        }
        #[cfg(not(any(skyarc_day_townleaf, skyarc_dusk_leaf)))]
        e.set_render_pipeline_state(&pipes.grove);
        if let Some(a) = &self.avenues {
            e.set_vertex_buffer(0, Some(a), 0);
            if let Some(trees)=trees294 {trees.draw(e,0..24,a.length()/44)}
            else {e.draw_primitives_instanced(TRI, 0, 24, a.length() / 44)}
        }
        #[cfg(any(skyarc_day_townleaf, skyarc_dusk_leaf, all(skyarc_t2, feature = "jitter-lab")))]
        if let Some(f) = receipt.as_deref_mut() {
            f.shaded = self.avenues.as_ref().map_or(0, |a| a.length() / 44);
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            { f.shade_tiles = fine.len(); }
        }
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        if measured && al7_arm.is_some() {
            al7.shaded = self.avenues.as_ref().map_or(0, |a| a.length() / 44);
            al7.shade_tiles = fine.len();
        }
        for (tile, m) in fine {
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            if let Some(ids) = mask_ids.as_mut() {
                let bit = 1u64 << (tile.id % 64);
                al7.same &= ids[tile.id / 64] & bit != 0;
                ids[tile.id / 64] &= !bit;
            }
            let _instances = m.grove(e, tile, absolute,trees294);
            #[cfg(skyarc_dusk_study)]
            if let Some(p) = &mut visual { p.shade.push([tile.id as u64, _instances]); }
            #[cfg(any(skyarc_day_townleaf, skyarc_dusk_leaf))]
            if let Some(f) = receipt.as_deref_mut() {
                f.shade_tiles += usize::from(_instances != 0);
                f.shade_instances += _instances;
            }
        }
        #[cfg(skyarc_dusk_study)]
        if measured { self.visual = visual; }
        #[cfg(skyarc_dusk_leaf)]
        if measured && time == TimeOfDay::Dusk && crowns.is_some() {
            self.experiment218.dusk_crowns = Some(crown_draws);
            #[cfg(skyarc_dusk_study)]
            if let Some(p)=crowns { self.experiment218.dusk_shade_id=p.shade_id; }
            static FIRST: std::sync::Once = std::sync::Once::new();
            FIRST.call_once(|| eprintln!("SkyArc A1 DuskLeaf encoded {crown_draws:?}"));
        }
        #[cfg(skyarc_day_proof)]
        if measured && day_job != 0 && session.is_some() {
            self.experiment218.day = super::lab218::DayReceipt {
                job: day_job,
                view: if day_scope || !self.day_view.enabled() { self.day_view }
                    else { super::lab218::DayView::Outside },
                owners: day_owners, main: day_primary, mirror: day_mirror,
                pair: pair.is_some(), resolved: false, planar: self.planar_encoded,
                mixed: day_mixed, reflected: day_reflected,
                #[cfg(skyarc_day_townleaf)]
                crowns: crown_draws,
            };
        }
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        if let Some(f) = receipt {
            f.eligible = time == TimeOfDay::Day && library == 2 && clear_contract
                && pair.is_some() && t2_active && hardware.is_some() && flight07
                && selected.is_some() && window.is_none() && v.camera == 0 && v.quality == 1
                && pipes.town_twin && pipes.pure35.is_some() && matches!(leaf, Some((_, true)))
                && u.climate[0] == 0. && u.atmosphere[0] == 0.;
            f.eligible &= f.foam == (foam_trial == Some(true));
            // Both arms must use the captured primary. Planar implies a nonempty
            // range on this same water iterator, but not conversely.
            if foam_trial.is_some() {
                f.eligible &= al7.primary && (!self.planar_encoded || f.wet);
                #[cfg(target_os = "ios")]
                {
                    al7.foam_bound = f.eligible && f.foam;
                    al7.foam_drawn = f.eligible && f.wet;
                }
            }
            al7.pre = f.pre;
            al7.mask_tiles = f.mask_tiles;
            al7.mixed_draw = f.mixed;
            al7.valid &= f.eligible && f.owners == audit.owners && f.shaded == al7.shaded
                && f.shade_tiles == al7.shade_tiles;
        }
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        if measured && session.is_some() {
            if let Some(arm) = al7_arm {
                al7.same &= mask_ids.is_none_or(|ids| ids.iter().all(|v| *v == 0));
                al7.valid &= audit.eligible && library == 2 && window.is_none()
                    && u.climate[0] == 0. && u.atmosphere[0] == 0.
                    && arm.town() == audit.twin && arm.town() == al7.crowns
                    && arm.still() == al7.ready && al7.primary
                    && (!self.planar_encoded || al7.mirror)
                    && audit.owners == 3 && audit.masked == 0 && al7.shaded > 0
                    && al7.same && (!arm.town() || al7.pre == al7.shaded
                        && al7.mask_tiles == al7.shade_tiles);
                self.experiment218.town.al7 = al7;
            }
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
        // The paired t2_output prepares Temporal. Composition applies the grade.
        // Ineligible frames stay centered and use the unmodified post pass.
        #[cfg(skyarc_t2)]
        if t2_active {
            t2.unwrap().world(leaf_event,terrain,&self.land.tiles);
            return;
        }
        #[cfg(feature = "facade-history")]
        {
            if history && self.windows.resolve(d, cmd, v, &u, t.size, &t.image, &t.depth,
                                                &t.color, &self.linear, measured) {
                return;
            }
            self.windows.clear();
        }
        let e = pass("Edge AA and grade", Some(&t.color), None);
        e.set_fragment_texture(0, Some(&t.image));
        e.set_fragment_sampler_state(0, Some(&self.linear));
        triangle(e, &pipes.post, 3);
        e.end_encoding();
    }
}
// Whole runs drawn with the fixed 3.5 pair: main image, planar reflection.
#[cfg(all(test, target_os = "macos"))]
static FIXED_RUNS: [std::sync::atomic::AtomicU32; 2] =
    [const { std::sync::atomic::AtomicU32::new(0) }; 2];

// Raw main image and reflection, before edge AA. Off, off again, on. Needs
// entries that keep the interpolated part for position and normal. Compact
// facade pages are the same on both sides and are not judged here.
#[cfg(all(test, target_os = "macos"))]
#[test]
#[ignore = "requires a Metal device with hardware RT"]
fn mixed_city_runs_keep_the_picture() {
    use super::route;
    use std::sync::atomic::Ordering::Relaxed;
    // Alarm for these fixed shots at 1536 x 1081 only, per image. The clear
    // groups measured at most 2 pixels, all one step apart, on 2026-12-24.
    // It is no general picture rule: look at the frame before raising it.
    const MAX_PIXELS: usize = 16;
    const MAX_STEP: u8 = 1;
    fn copy(d: &DeviceRef, cmd: &CommandBufferRef, tex: &TextureRef) -> Buffer {
        let (w, h) = (tex.width(), tex.height());
        let out = super::render::shared(d, w * h * 4).unwrap();
        let blit = cmd.new_blit_command_encoder();
        blit.copy_from_texture_to_buffer(
            tex,
            0,
            0,
            MTLOrigin { x: 0, y: 0, z: 0 },
            MTLSize { width: w, height: h, depth: 1 },
            &out,
            0,
            w * 4,
            w * h * 4,
            MTLBlitOption::None,
        );
        blit.end_encoding();
        out
    }
    fn bytes(b: &Buffer) -> &[u8] {
        // SAFETY: shared storage, and its command buffer has completed.
        unsafe { std::slice::from_raw_parts(b.contents().cast::<u8>(), b.length() as usize) }
    }
    // Differing pixels and the largest channel difference.
    fn compare(a: &Buffer, b: &Buffer) -> (usize, u8) {
        let mut result = (0, 0);
        for (a, b) in bytes(a).chunks_exact(4).zip(bytes(b).chunks_exact(4)) {
            let peak = a.iter().zip(b).map(|(a, b)| a.abs_diff(*b)).max().unwrap();
            result.0 += usize::from(peak > 0);
            result.1 = result.1.max(peak);
        }
        result
    }
    objc::rc::autoreleasepool(|| {
        let d = Device::system_default().unwrap();
        let q = d.new_command_queue();
        let mut scene = Scene::build(&d, &q, Default::default()).unwrap();
        for p in [&scene.daylight, &scene.clear_dusk] {
            assert!(p.as_ref().unwrap().pure35.is_some());
        }
        let t = Targets::new(&d, [1536, 1081]).unwrap();
        let mut failed = Vec::new();
        // Weather, visibility and whether the clear dusk library is loaded.
        // Real sea fog and haze must leave it by themselves. The last group
        // stands for a clear dusk whose library failed to load.
        for (group, period, library, weather, visibility, loaded) in [
            ("day", 0, 2, 0, 0, true),
            ("clear dusk", 1, 3, 0, 0, true),
            ("foggy dusk", 1, 2, 1, 2, true),
            ("dusk fallback", 1, 2, 0, 0, false),
        ] {
            if !loaded {
                scene.clear_dusk = None;
            }
            assert_eq!(scene.clear_dusk.is_some(), loaded);
            let mut drawn = [0; 2];
            for leg in [1, 2, 3, 4, 5, 6, 11, 12] {
                let local = route::LEGS[leg].photo;
                let mut flight = Session::new(10, true);
                flight.set_weather(weather);
                flight.visibility = visibility;
                route::fly(&mut flight, leg, local);
                let (eye, vp) = route::at(leg, local).camera(1536. / 1081.);
                let v = View {
                    eye,
                    vp,
                    pose: flight.sample(),
                    camera: 0,
                    period,
                    quality: 1,
                    preview: false,
                    map: false,
                    rays: true,
                };
                let frame = |scene: &mut Scene| {
                    objc::rc::autoreleasepool(|| {
                        let cmd = q.new_command_buffer();
                        scene.encode(&d, cmd, &t, &v, Some(&flight), true);
                        let read = [&t.image, &t.mirror].map(|tex| copy(&d, cmd, tex));
                        cmd.commit();
                        cmd.wait_until_completed();
                        assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
                        assert_eq!(scene.experiment218.library, library);
                        read
                    })
                };
                let count = || [0, 1].map(|i| FIXED_RUNS[i].swap(0, Relaxed));
                let mut held = [None, None];
                scene.swap_pure35(&mut held);
                frame(&mut scene);
                let off = frame(&mut scene);
                let again = frame(&mut scene);
                assert_eq!(count(), [0; 2]);
                scene.swap_pure35(&mut held);
                let on = frame(&mut scene);
                let runs = count();
                for (i, name) in ["main", "mirror"].into_iter().enumerate() {
                    // Without the pass the target still holds an older shot.
                    if i == 1 && !scene.planar_encoded {
                        assert_eq!(runs[1], 0);
                        eprintln!("{group} leg={leg} mirror not encoded, not counted");
                        continue;
                    }
                    let noise = compare(&off[i], &again[i]);
                    let change = compare(&off[i], &on[i]);
                    eprintln!(
                        "{group} library={library} leg={leg} {name} runs={} repeat={noise:?} change={change:?}",
                        runs[i]
                    );
                    assert_eq!(noise.0, 0, "the reference itself is not repeatable");
                    drawn[i] += runs[i];
                    if change.0 > MAX_PIXELS || change.1 > MAX_STEP {
                        failed.push(format!("{group} leg={leg} {name} {change:?}"));
                    }
                }
            }
            eprintln!("{group} fixed runs main={} mirror={}", drawn[0], drawn[1]);
            if drawn.contains(&0) {
                failed.push(format!("{group} compared nothing: {drawn:?}"));
            }
        }
        assert!(failed.is_empty(), "{failed:#?}");
    });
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

#[cfg(all(test, target_os = "macos"))]
#[test]
#[ignore = "requires a Mac with hardware ray tracing"]
fn stationary_map_requests_one_final_draw_after_the_last_cut() {
    use std::time::Duration;
    objc::rc::autoreleasepool(|| {
        let d = Device::system_default().unwrap();
        let q = d.new_command_queue();
        let mut scene = Scene::build(&d, &q, Gate::default()).unwrap();
        assert!(scene.supports_rt());
        let targets = Targets::new(&d, [1024, 640]).unwrap();
        let mut view = View {
            pose: crate::session::Sample::map(Vec3::new(2830., 151., -2930.), 1.),
            vp: Mat4::perspective_infinite_reverse_rh(60_f32.to_radians(), 1.6, 0.15)
                * Mat4::from_rotation_x(18_f32.to_radians())
                * Mat4::from_rotation_y(10_f32.to_radians()),
            eye: Vec3::ZERO, camera: 0, map: true, preview: false,
            quality: 1, period: 0, rays: true,
        };
        let draw = |scene: &mut Scene, v: &View| {
            let cmd = q.new_command_buffer();
            scene.encode(&d, cmd, &targets, v, None, false);
            cmd.commit();
            cmd.wait_until_completed();
            assert_eq!(cmd.status(), MTLCommandBufferStatus::Completed);
        };
        draw(&mut scene, &view);
        assert!(scene.streaming());
        scene.stop_early_uploads();
        view.pose.p = Vec3::new(1160., 67., 5477.);
        view.period = 1;
        draw(&mut scene, &view);
        assert!(scene.streaming());
        let start = Instant::now();
        while !scene.pump(&d) {
            assert!(scene.streaming() && start.elapsed() < Duration::from_secs(30));
            std::thread::sleep(Duration::from_millis(2));
        }
        assert!(!scene.streaming() && !scene.stream.active.is_empty());
        let (charge, accounted, limit, stopped) = scene.stream.accounting();
        assert!(!stopped && charge == accounted && charge <= limit);
        draw(&mut scene, &view);
        assert_eq!(scene.uploaded(), (0, 0));
        for _ in 0..16 {
            assert!(!scene.pump(&d) && !scene.streaming());
        }
    });
}
