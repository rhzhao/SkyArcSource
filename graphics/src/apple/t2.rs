//! Arc07 T2, a single primary raster and one MetalFX Temporal invocation.
//! Mac Dev and native A1. One immutable scene, target generation and serial queue.
use super::{
    frame::Uniforms,
    pipeline::DEPTH,
    render::{allocate_texture, View},
};
use glam::{Mat4, Vec3};
use metal::*;
use std::cell::Cell;
#[cfg(any(feature = "moire-dev", test))]
use std::{env, sync::OnceLock};

#[path = "t2_abi.rs"]
mod abi;
const COLOR16: MTLPixelFormat = MTLPixelFormat::RGBA16Float;
const MOTION: MTLPixelFormat = MTLPixelFormat::RG16Float;
const MASK: MTLPixelFormat = MTLPixelFormat::R8Unorm;

#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) enum Mode {
    Off,
    T2,
    Steady,
    Reverse,
    ReverseX,
    ReverseY,
    ReverseMotion,
}
#[cfg(any(feature = "moire-dev", test))]
const DEV_DEFAULT: bool = cfg!(all(
    feature = "moire-dev",
    target_os = "macos",
    not(feature = "a1-bake"),
    not(test)
));
#[cfg(any(feature = "moire-dev", test))]
fn output_mode(setting: Result<String, env::VarError>, dev_default: bool) -> Mode {
    match setting.as_deref() {
        Err(env::VarError::NotPresent) if dev_default => Mode::T2,
        Ok("t2") => Mode::T2,
        Ok("t2-steady") => Mode::Steady,
        Ok("t2-reverse") => Mode::Reverse,
        Ok("t2-reverse-x") => Mode::ReverseX,
        Ok("t2-reverse-y") => Mode::ReverseY,
        Ok("t2-reverse-motion") => Mode::ReverseMotion,
        // Explicit fx, off, unknown and non-Unicode settings all opt out.
        _ => Mode::Off,
    }
}
// Production never consults the developer's jitter/diagnostic overrides.
#[cfg(all(feature = "a1-flight", not(test)))]
pub(super) fn mode() -> Mode {
    Mode::T2
}
#[cfg(any(feature = "moire-dev", test))]
pub(super) fn mode() -> Mode {
    // One mode per process, fixed before any rendering pipeline is built.
    static MODE: OnceLock<Mode> = OnceLock::new();
    *MODE.get_or_init(|| output_mode(env::var("SKYARC_DEV_OUTPUT"), DEV_DEFAULT))
}
pub(super) fn requested() -> bool {
    mode() != Mode::Off
}
fn native_offset([x, y]: [f32; 2], mode: Mode) -> [f32; 2] {
    // `jitter` moves projected geometry by -offset in top-left input
    // coordinates. MetalFX receives that displacement. Reprojection adds
    // the opposite displacement to recover the centered sample position.
    // Diagnostic controls below never change rasterization or motion.
    match mode {
        Mode::Reverse => [x, y],
        Mode::ReverseX => [x, -y],
        Mode::ReverseY => [-x, y],
        _ => [-x, -y],
    }
}
#[cfg(all(feature = "a1-flight", not(test)))]
pub(super) fn configured() -> bool {
    requested()
}
#[cfg(any(feature = "moire-dev", test))]
pub(super) fn configured() -> bool {
    static ON: OnceLock<bool> = OnceLock::new();
    requested() && *ON.get_or_init(|| env::var_os("SKYARC_T2_FORCE_FALLBACK").is_none())
}
pub(super) fn supported(d: &DeviceRef) -> bool {
    configured() && abi::Native::available(d)
}
pub(super) fn libraries_ready(
    hardware: bool,
    day: Option<bool>,
    dusk: Option<bool>,
    (night, legacy): (Option<bool>, bool),
) -> bool {
    hardware && !legacy && [day, dusk, night].into_iter().flatten().all(|ready| ready)
}
pub(super) fn guard(vp: Mat4, dim: [u32; 2]) -> Mat4 {
    // Extra half input sample on all four sides, constant across phases.
    let [w, h] = dim.map(|n| n as f32);
    Mat4::from_scale(Vec3::new(w / (w + 1.), h / (h + 1.), 1.)) * vp
}
const WORDS: usize = crate::world::TILE_COUNT.div_ceil(32);
const _: () = assert!(WORDS == 72 && crate::world::SIDE == 48);
#[derive(Clone, Copy)]
pub(super) struct Terrain {
    visible: [u32; WORDS],
    detail: [u32; WORDS],
}
impl Terrain {
    pub(super) fn new() -> Self {
        Self {
            visible: [0; WORDS],
            detail: [0; WORDS],
        }
    }
    pub(super) fn mark(&mut self, id: usize, detailed: bool) {
        let b = 1u32 << (id % 32);
        self.visible[id / 32] |= b;
        if detailed {
            self.detail[id / 32] |= b;
        }
    }
    fn changes(self, old: Self) -> [u32; WORDS] {
        std::array::from_fn(|i| self.visible[i] & old.visible[i] & (self.detail[i] ^ old.detail[i]))
    }
}
// Identifies the scene shading contract, independently of PSO allocation.
// A replacement of the underlying scene or library also advances the epoch.
#[derive(Clone, Copy, PartialEq, Eq)]
pub(super) struct Program {
    pub library: u8,
    pub clear_contract: bool,
}

// Keep the 120 Hz frame and its substep separate. Subtracting absolute
// f32 seconds loses the distinction between 100 ms and a longer gap.
#[derive(Clone, Copy)]
struct HistoryTime {
    tick: u32,
    phase: f32,
}

impl HistoryTime {
    fn read(s: &crate::session::Session, pose_time: f32) -> Option<Self> {
        let mut frames = s.frames.iter().rev();
        let b = frames.next()?.tick;
        let a = match frames.next() {
            None => b,
            Some(f) if f.tick.checked_add(1) == Some(b) => f.tick,
            Some(_) => return None,
        };
        let phase = s.blend;
        // This is only a consistency check against Session::sample. The
        // rounded shader time is never used to measure the interval.
        let sec = (a as f32 + (b - a) as f32 * phase) / sky_sim::HZ as f32;
        if !(0.0..=1.0).contains(&phase) || sec != pose_time {
            return None;
        }
        // A single start frame and the right endpoint are exact ticks.
        if a == b || phase == 1. {
            Some(Self { tick: b, phase: 0. })
        } else {
            Some(Self { tick: a, phase })
        }
    }

    fn follows(self, old: Self) -> bool {
        const _: () = assert!(sky_sim::HZ % 10 == 0);
        const LIMIT: u32 = sky_sim::HZ / 10;
        match self.tick.checked_sub(old.tick) {
            Some(0) => self.phase > old.phase,
            Some(LIMIT) => self.phase <= old.phase,
            Some(n) => n < LIMIT,
            None => false,
        }
    }
}

#[derive(Clone, Copy)]
struct Camera {
    vp: Mat4,
    body: Mat4,
    origin: Vec3,
    eye: Vec3,
    stamp: Option<HistoryTime>,
    sec: f32,
    mode: [u8; 3],
    program: Program,
    epoch: u64,
    sky: [f32; 4],
    sun: [f32; 4],
    hinges: [[f32; 4]; 4],
}
// Sample::camera_at uses the same unjittered infinite reverse-Z projection
// for chase/orbit cameras and these exact replay stations. 7 is the cabin
// (near 0.025), 31 is a UI command, and future IDs must opt in explicitly.
pub(super) fn exterior_view(v: &View) -> bool {
    let near = v.vp.row(2);
    matches!(v.camera, 0..=6 | 8..=30 | 32..=84)
        && !v.map
        && !v.preview
        && !v.pose.arc49
        && v.rays
        && v.quality == 1
        && v.pose.p.is_finite()
        && v.pose.time.is_finite()
        && v.eye.is_finite()
        && v.vp.is_finite()
        && near.truncate() == Vec3::ZERO
        && near.w == 0.55
        && (v.vp.row(3).truncate().length_squared() - 1.).abs() < 0.001
}
impl Camera {
    fn eligible(v: &View, u: &Uniforms) -> bool {
        exterior_view(v)
            && u.size[3] == 0. // running
            && u.flap[3] == 0. // no quad
            && u.seat[3] == 0. // no cockpit mask
            && u.canopy_origin[2] == 0. // flight session present
            && u.optics[0] == 1. // hardware rays
    }
    fn read(v: &View, u: &Uniforms, program: Program, epoch: u64) -> Option<Self> {
        let body = Mat4::from_cols_array(&u.body);
        if !Self::eligible(v, u)
            || !v.vp.inverse().is_finite()
            || !body.is_finite()
            || (body.determinant() - 1.).abs() > 0.001
        {
            return None;
        }
        Some(Self {
            vp: v.vp,
            body,
            origin: v.pose.p,
            eye: v.eye,
            stamp: None,
            sec: v.pose.time,
            mode: [v.camera, v.period, v.quality],
            program,
            epoch,
            sky: [
                u.climate[0],
                u.atmosphere[0],
                u.atmosphere[1],
                u.canopy_origin[3],
            ],
            sun: u.sun,
            hinges: [u.controls, u.flap, u.tail, u.gear],
        })
    }
    fn prior(self, old: Self) -> Option<Projection> {
        let continuous = match (self.stamp, old.stamp) {
            (Some(now), Some(previous)) => now.follows(previous),
            // Other cameras retain their original seconds clock. Recorded
            // test paths can also override this clock for negative pre-roll.
            (None, None) if self.mode[0] != 0 || cfg!(test) => {
                let dt = self.sec - old.sec;
                dt > 0. && dt <= 0.10
            }
            _ => false,
        };
        let station = self.mode[0] >= 8;
        // A station's eye is relative to the moving aircraft. Its absolute
        // location must stay fixed even when the aircraft advances >32 m.
        let world_step = (self.origin - old.origin) + (self.eye - old.eye);
        let max_step = if station { 0.05 } else { 100. };
        if !continuous
            || self.mode != old.mode
            || self.program != old.program
            || self.epoch != old.epoch
            || self.body.x_axis.dot(old.body.x_axis) < 0.96
            || self.body.y_axis.dot(old.body.y_axis) < 0.96
            || self.body.z_axis.dot(old.body.z_axis) < 0.96
            || self.origin.distance_squared(old.origin) > 100. * 100.
            || (!station && self.eye.distance_squared(old.eye) > 32. * 32.)
            || self.sky != old.sky
            || self.sun != old.sun
            || self.vp.row(2).w != old.vp.row(2).w
            || world_step.length_squared() > max_step * max_step
            || self.vp.row(3).truncate().dot(old.vp.row(3).truncate()) < 0.96
        {
            return None;
        }
        for row in [0, 1] {
            let a = self.vp.row(row).truncate();
            let b = old.vp.row(row).truncate();
            if a.normalize().dot(b.normalize()) < 0.96
                || (a.length() / b.length() - 1.).abs() > 0.05
            {
                return None;
            }
        }
        let inv = self.vp.inverse();
        let world = if station {
            // A fixed eye needs only the change of basis and lens. Remove
            // the large aircraft-relative translations before inversion.
            let centered = |mut vp: Mat4| {
                vp.w_axis.x = 0.;
                vp.w_axis.y = 0.;
                vp.w_axis.w = 0.;
                vp
            };
            centered(old.vp) * centered(self.vp).inverse()
        } else {
            old.vp * Mat4::from_translation(self.origin - old.origin) * inv
        };
        // body rotates the articulated jet into the aircraft-relative world.
        // The aircraft itself is the floating origin in both camera frames.
        let aircraft = old.vp * old.body * self.body.transpose() * inv;
        let change = self
            .hinges
            .into_iter()
            .flatten()
            .zip(old.hinges.into_iter().flatten())
            .map(|(a, b)| (a - b).abs())
            .fold(0f32, f32::max);
        (world.is_finite() && aircraft.is_finite()).then_some(Projection {
            world,
            aircraft,
            articulation: (change * 20.).clamp(0., 1.),
        })
    }
}

fn sample(phase: usize) -> [f32; 2] {
    // First 16 Halton(2,3) locations, recentered by their exact means.
    let mut p = [0f32; 2];
    for (axis, base) in [2, 3].into_iter().enumerate() {
        let mut k = 1 + phase % 16;
        let mut factor = 1f32;
        while k != 0 {
            factor /= base as f32;
            p[axis] += (k % base) as f32 * factor;
            k /= base;
        }
    }
    [p[0] - 241. / 512., p[1] - 25. / 54.]
}
fn jitter(vp: Mat4, [x, y]: [f32; 2], dim: [u32; 2]) -> Mat4 {
    Mat4::from_translation(Vec3::new(
        -2. * x / dim[0] as f32,
        2. * y / dim[1] as f32,
        0.,
    )) * vp
}
#[derive(Clone, Copy)]
struct Projection {
    world: Mat4,
    aircraft: Mat4,
    articulation: f32,
}
const SKY_CUTS: usize = 8;
const CUT_Z: usize = 60 + WORDS + 4 * SKY_CUTS;
const FRAME_WORDS: usize = CUT_Z + SKY_CUTS;
const _: () = assert!(FRAME_WORDS * size_of::<f32>() == 688); // T2Frame
#[derive(Default, Clone, Copy)]
struct SkyCuts {
    rects: [[f32; 4]; SKY_CUTS],
    max_z: [f32; SKY_CUTS],
    count: usize,
}
impl SkyCuts {
    // A dropped tile can uncover the sky OR a farther ridge. Its old
    // silhouette is in the previous unjittered view, just like oldUV.
    // In reverse Z, a larger depth than the nearest point of the bound
    // belongs to an unaffected foreground receiver.
    fn push(&mut self, vp: Mat4, center: Vec3, radius: f32) {
        let clip = vp * center.extend(1.);
        let rw = radius * vp.row(3).truncate().length();
        if clip.w + rw <= 0. {
            return;
        }
        let r = if clip.w <= rw {
            [0., 0., 1., 1.]
        } else {
            let axis = |row: usize, c: f32| {
                let p = c / clip.w;
                let reach =
                    (vp.row(row).truncate().length() * radius + p.abs() * rw) / (clip.w - rw);
                ((1. + p - reach) * 0.5, (1. + p + reach) * 0.5)
            };
            let (l, r) = axis(0, clip.x);
            let (t, b) = axis(1, -clip.y);
            if r <= 0. || b <= 0. || l >= 1. || t >= 1. {
                return;
            }
            [l.max(0.), t.max(0.), r.min(1.), b.min(1.)]
        };
        let near = vp.row(2).w;
        let max_z = near / (clip.w - rw).max(near);
        if self.count < SKY_CUTS {
            self.rects[self.count] = r;
            self.max_z[self.count] = max_z;
            self.count += 1;
        } else {
            // Merge overflow conservatively. Never discard a changed receiver.
            self.max_z[SKY_CUTS - 1] = self.max_z[SKY_CUTS - 1].max(max_z);
            let b = &mut self.rects[SKY_CUTS - 1];
            *b = [
                b[0].min(r[0]),
                b[1].min(r[1]),
                b[2].max(r[2]),
                b[3].max(r[3]),
            ];
        }
    }
    fn collect(
        &mut self,
        old: Terrain,
        changed: &[u32; WORDS],
        tiles: &[crate::world::Tile],
        camera: &Camera,
    ) {
        for (word, bits) in changed.iter().enumerate() {
            let mut lost = bits & old.detail[word];
            while lost != 0 {
                let id = word * 32 + lost.trailing_zeros() as usize;
                lost &= lost - 1;
                let tile = tiles
                    .get(id)
                    .filter(|t| t.id == id)
                    .or_else(|| tiles.iter().find(|t| t.id == id));
                if let Some(tile) = tile {
                    // The original bound includes terrain relief. Allow a
                    // further 48 m for trees on the visible cell's ground.
                    self.push(camera.vp, tile.center - camera.origin, tile.radius + 48.);
                } else {
                    self.count = 1;
                    self.rects[0] = [0., 0., 1., 1.];
                    self.max_z[0] = 1.;
                    return;
                }
            }
        }
    }
}
#[derive(Clone, Copy)]
struct Pending {
    leaves: u8,
    sky: SkyCuts,
    dirty: [u32; WORDS],
    camera: Camera,
    prior: Option<Projection>,
    offset: [f32; 2],
}
#[derive(Default, Clone, Copy)]
struct State {
    terrain: Option<Terrain>,
    resolved: bool,
    last_reset: bool,
    leaf_events: usize,
    terrain_events: usize,
    pending: Option<Pending>,
    last: Option<Camera>,
    phase: usize,
    encoded: usize,
    resets: usize,
    bypass: usize,
}

#[derive(Default, PartialEq, Clone, Copy)]
enum Warmup {
    #[default]
    Fresh,
    Priming,
    Done,
    Failed,
}
pub(super) struct Trial {
    native: abi::Native,
    input: [u32; 2],
    prep: RenderPipelineState,
    compose: RenderPipelineState,
    #[cfg(test)]
    clock: Cell<Option<f32>>,
    color: Texture,
    motion: Texture,
    reactive: Texture,
    upscaled: Texture,
    state: Cell<State>,
    warmup: Cell<Warmup>,
}
fn tex(
    d: &DeviceRef,
    size: [u32; 2],
    fmt: MTLPixelFormat,
    usage: MTLTextureUsage,
    name: &str,
) -> Result<Texture, String> {
    let t = TextureDescriptor::new();
    t.set_texture_type(MTLTextureType::D2);
    t.set_pixel_format(fmt);
    t.set_width(size[0].into());
    t.set_height(size[1].into());
    t.set_storage_mode(MTLStorageMode::Private);
    t.set_usage(usage);
    let result = allocate_texture(d, &t).ok_or_else(|| format!("{name} allocation failed"))?;
    result.set_label(name);
    Ok(result)
}
fn pipe(
    d: &DeviceRef,
    lib: &LibraryRef,
    name: &str,
    formats: &[MTLPixelFormat],
) -> Result<RenderPipelineState, String> {
    let p = RenderPipelineDescriptor::new();
    p.set_label(name);
    p.set_vertex_function(Some(&*lib.get_function(
        if name == "t2b_compose" {
            "compose_vs"
        } else {
            "vs"
        },
        None,
    )?));
    p.set_fragment_function(Some(&*lib.get_function(name, None)?));
    for (i, &fmt) in formats.iter().enumerate() {
        p.color_attachments()
            .object_at(i as u64)
            .ok_or("T2 attachment")?
            .set_pixel_format(fmt);
    }
    d.new_render_pipeline_state(&p)
}
fn quad(
    cmd: &CommandBufferRef,
    label: &str,
    pipe: &RenderPipelineStateRef,
    out: &[&TextureRef],
    src: &[&TextureRef],
    params: &[f32],
) {
    let pass = RenderPassDescriptor::new();
    for (n, t) in out.iter().enumerate() {
        let a = pass.color_attachments().object_at(n as u64).unwrap();
        a.set_texture(Some(t));
        a.set_load_action(MTLLoadAction::DontCare);
        a.set_store_action(MTLStoreAction::Store);
    }
    #[cfg(any(feature = "jitter-lab", skyarc_dusk_stages))]
    super::j_stages::attach(cmd, pass, "T2 prep");
    let e = cmd.new_render_command_encoder(pass);
    e.set_label(label);
    e.set_render_pipeline_state(pipe);
    for (n, t) in src.iter().enumerate() {
        e.set_fragment_texture(n as u64, Some(t));
    }
    if !params.is_empty() {
        e.set_fragment_bytes(
            0,
            std::mem::size_of_val(params) as u64,
            params.as_ptr().cast(),
        );
    }
    e.draw_primitives(MTLPrimitiveType::Triangle, 0, 3);
    e.end_encoding();
}
impl Trial {
    pub(super) fn install(
        d: &DeviceRef,
        input: [u32; 2],
        output: [u32; 2],
        depth: &TextureRef,
    ) -> Option<Self> {
        if !requested() {
            return None;
        }
        let trial = if !configured() {
            Err("T2b forced fallback".into())
        } else {
            Self::new(d, input, output, depth)
        };
        trial
            .map_err(|why| eprintln!("Arc07 T2 unavailable, using unjittered Spatial ({why})"))
            .ok()
    }
    fn new(
        d: &DeviceRef,
        input: [u32; 2],
        output: [u32; 2],
        depth: &TextureRef,
    ) -> Result<Self, String> {
        let native = abi::Native::new(d, input, output)?;
        if depth.pixel_format() != DEPTH
            || depth.sample_count() != 1
            || depth.width() != input[0] as u64
            || depth.height() != input[1] as u64
            || !depth
                .usage()
                .contains(native.depth | MTLTextureUsage::ShaderRead)
        {
            return Err("center depth format, extent or usage unsupported".into());
        }
        let lib =
            d.new_library_with_data(include_bytes!(concat!(env!("OUT_DIR"), "/t2b.metallib")))?;
        #[cfg(all(feature = "a1-flight", not(test)))]
        let car_aa = true;
        #[cfg(any(feature = "moire-dev", test))]
        let car_aa = match env::var("SKYARC_T2_CAR_AA").as_deref() {
            Ok("1") => true,
            Err(env::VarError::NotPresent) => DEV_DEFAULT,
            _ => false,
        };
        let prep_name = if car_aa { "t2_post_car" } else { "t2_post" };
        let prep = pipe(d, &lib, prep_name, &[COLOR16, MOTION, MASK])?;
        eprintln!("Arc07 T2 input={prep_name}");
        let compose = pipe(d, &lib, "t2b_compose", &[super::pipeline::COLOR])?;
        let rt = MTLTextureUsage::RenderTarget | MTLTextureUsage::ShaderRead;
        Ok(Self {
            color: tex(d, input, COLOR16, rt | native.color, "T2b linear frame")?,
            motion: tex(d, input, MOTION, rt | native.motion, "T2 motion")?,
            reactive: tex(d, input, MASK, rt | native.reactive, "T2 reactive")?,
            upscaled: tex(
                d,
                output,
                COLOR16,
                MTLTextureUsage::ShaderRead | native.output,
                "T2 pre-HUD output",
            )?,
            native,
            input,
            prep,
            compose,
            #[cfg(test)]
            clock: Cell::default(),
            state: Cell::default(),
            warmup: Cell::default(),
        })
    }
    pub(super) fn start_warmup(&self) -> bool {
        let state = self.state.get();
        if self.warmup.get() != Warmup::Fresh || state.pending.is_some() || state.encoded != 0 {
            return false;
        }
        self.warmup.set(Warmup::Priming);
        true
    }
    pub(super) fn warming(&self) -> bool {
        self.warmup.get() == Warmup::Priming
    }
    // During menu stabilization there is no eligible flight. Use freshly
    // cleared color and reverse depth, never menu contents or discarded
    // depth. Force reset here AND on the first real exterior frame.
    pub(super) fn prime_centered(
        &self,
        cmd: &CommandBufferRef,
        scene: &TextureRef,
        depth: &TextureRef,
    ) {
        debug_assert!(self.warming());
        let mut constants = [0f32; FRAME_WORDS];
        constants[52] = 1.;
        self.encode_scaler(cmd, scene, depth, &constants, [0.; 2], true);
        self.state.set(State {
            encoded: 1,
            resets: 1,
            ..State::default()
        });
    }
    pub(super) fn failed(&self) -> bool {
        self.warmup.get() == Warmup::Failed
    }
    pub(super) fn finish_warmup(&self, ok: bool) {
        let ran = self.state.get().encoded != 0;
        eprintln!("T2c stabilization temporal={ran} completed={ok}");
        self.state.set(State::default());
        self.warmup
            .set(if ok { Warmup::Done } else { Warmup::Failed });
    }
    pub(super) fn restart(&self) {
        self.state.set(State::default());
        #[cfg(test)]
        self.clock.set(None);
    }
    #[cfg(test)]
    pub(super) fn report(&self, label: &str) {
        let s = self.state.get();
        eprintln!("Arc07 T2 {label} temporal={} reset={} history_eligible={} spatial_bypass={} mode={:?} (including pre-roll)",
          s.encoded,s.resets,s.encoded-s.resets,s.bypass,mode());
        eprintln!(
            "Arc07 T2b foliage_rebuilds={} terrain_changes={}",
            s.leaf_events, s.terrain_events
        );
        #[cfg(test)]
        assert!(
            s.encoded > s.resets,
            "T2b never received a continuous frame"
        );
    }
    pub(super) fn accepts(&self, v: &View, u: &Uniforms) -> bool {
        self.warmup.get() != Warmup::Failed && Camera::eligible(v, u)
    }
    #[cfg(test)]
    pub(super) fn pre_roll(&self, seconds: f32) {
        self.clock.set(Some(seconds));
    }
    pub(super) fn world(&self, leaves: u8, terrain: Terrain, tiles: &[crate::world::Tile]) {
        let mut s = self.state.get();
        if let Some(p) = &mut s.pending {
            p.leaves = leaves;
            if let Some(old) = s.terrain {
                p.dirty = terrain.changes(old);
                if p.prior.is_some() && p.dirty.iter().any(|&w| w != 0) {
                    if let Some(previous) = &s.last {
                        p.sky.collect(old, &p.dirty, tiles, previous);
                    }
                }
            }
            if leaves != 0 {
                s.leaf_events += 1;
            }
            if p.dirty.iter().any(|&x| x != 0) {
                s.terrain_events += 1;
            }
            s.terrain = Some(terrain);
            self.state.set(s);
        }
    }
    pub(super) fn composite<'a>(
        &'a self,
        base: &TextureRef,
        original: &'a RenderPipelineStateRef,
    ) -> &'a RenderPipelineStateRef {
        if std::ptr::eq(base, &*self.upscaled) {
            &self.compose
        } else {
            original
        }
    }
    // Read only immediately after a successful resolve. Even the first
    // non-jittered frame of a new history counts as a reset.
    pub(super) fn resolved_phase(&self) -> u8 {
        let s = self.state.get();
        if s.last_reset { 16 } else { ((s.phase + 15) % 16) as u8 }
    }
    pub(super) fn resolved_with_reset(&self) -> bool {
        let s = self.state.get();
        debug_assert!(s.resolved);
        s.last_reset
    }
    #[cfg(test)]
    pub(super) fn ordinary_color_valid(&self) -> bool {
        let s = self.state.get();
        !s.resolved && s.pending.is_none()
    }
    pub(super) fn begin(
        &self,
        v: &View,
        u: &Uniforms,
        size: [u32; 2],
        eligible: bool,
        program: Program,
        epoch: u64,
        session: Option<&crate::session::Session>,
    ) -> Option<Uniforms> {
        let mut s = self.state.get();
        s.resolved = false;
        if s.pending.take().is_some() {
            s.last = None;
        }
        let Some(mut camera) =
            Camera::read(v, u, program, epoch).filter(|_| eligible && size == self.input)
        else {
            s.last = None;
            s.bypass += 1;
            s.terrain = None;
            self.state.set(s);
            return None;
        };
        if v.camera == 0 {
            camera.stamp = session.and_then(|s| HistoryTime::read(s, v.pose.time));
        }
        #[cfg(test)]
        if !self.warming() {
            if let Some(seconds) = self.clock.take() {
                camera.sec = seconds;
                camera.stamp = None;
            }
        }
        let prior = s.last.and_then(|old| camera.prior(old));
        if prior.is_none() {
            s.phase = 0;
        }
        let offset = if prior.is_some() && mode() != Mode::Steady {
            sample(s.phase)
        } else {
            [0.; 2]
        };
        let mut j = *u;
        let vp = jitter(camera.vp, offset, size);
        j.vp = vp.to_cols_array();
        j.inv = vp.inverse().to_cols_array();
        s.pending = Some(Pending {
            leaves: 0,
            sky: SkyCuts::default(),
            dirty: [0; WORDS],
            camera,
            prior,
            offset,
        });
        self.state.set(s);
        Some(j)
    }
    fn encode_scaler(
        &self,
        cmd: &CommandBufferRef,
        scene: &TextureRef,
        depth: &TextureRef,
        data: &[f32; FRAME_WORDS],
        jitter: [f32; 2],
        reset: bool,
    ) {
        quad(
            cmd,
            "T2b linear input, motion and reactive mask",
            &self.prep,
            &[&self.color, &self.motion, &self.reactive],
            &[scene, depth],
            data,
        );
        self.native.encode(
            cmd,
            [
                &self.color,
                depth,
                &self.motion,
                &self.reactive,
                &self.upscaled,
            ],
            jitter,
            reset,
        );
    }
    pub(super) fn resolve(
        &self,
        cmd: &CommandBufferRef,
        scene: &TextureRef,
        depth: &TextureRef,
        _linear: &SamplerStateRef,
    ) -> Option<&TextureRef> {
        let mut s = self.state.get();
        if s.resolved {
            return Some(&self.upscaled);
        }
        let p = s.pending.take()?;
        let reset = p.prior.is_none();
        let projection = p.prior.unwrap_or(Projection {
            world: Mat4::IDENTITY,
            aircraft: Mat4::IDENTITY,
            articulation: 0.,
        });
        let mut data = [0f32; FRAME_WORDS];
        data[0..16].copy_from_slice(&projection.world.to_cols_array());
        data[16..32].copy_from_slice(&projection.aircraft.to_cols_array());
        data[32..48].copy_from_slice(&p.camera.vp.inverse().to_cols_array());
        data[48] = p.camera.vp.row(2).w;
        data[49] = super::geometry::DETAIL;
        data[50..52].copy_from_slice(&p.offset);
        data[52] = u8::from(reset) as f32;
        data[53] = projection.articulation;
        data[54] = if mode() == Mode::ReverseMotion {
            -1.
        } else {
            1.
        };
        data[55] = (p.leaves as usize
            | (2 * usize::from(p.dirty.iter().any(|&w| w != 0)))
            | (p.sky.count << 3)) as f32;
        data[CUT_Z..].copy_from_slice(&p.sky.max_z);
        for (dst, rect) in data[60 + WORDS..CUT_Z]
            .chunks_exact_mut(4)
            .zip(p.sky.rects.iter().take(p.sky.count))
        {
            dst.copy_from_slice(rect);
        }
        data[56] = p.camera.origin.x;
        data[57] = p.camera.origin.z;
        data[58] = crate::world::SPAN;
        data[59] = crate::world::SIDE as f32;
        for (dst, bits) in data[60..60 + WORDS].iter_mut().zip(p.dirty) {
            *dst = f32::from_bits(bits);
        }
        self.encode_scaler(
            cmd,
            scene,
            depth,
            &data,
            native_offset(p.offset, mode()),
            reset,
        );
        s.last = Some(p.camera);
        s.resolved = true;
        s.last_reset = reset;
        if !reset {
            s.phase = (s.phase + 1) % 16;
        }
        s.encoded += 1;
        s.resets += usize::from(reset);
        self.state.set(s);
        Some(&self.upscaled)
    }
}

// All tests below are CPU-only, including when run inside the native client.
#[cfg(test)]
mod tests {
    use super::*;
    use glam::Vec4;
    const BASE: Program = Program {
        library: 1,
        clear_contract: false,
    };
    fn camera() -> Camera {
        Camera {
            vp: Mat4::perspective_infinite_reverse_rh(39f32.to_radians(), 2853. / 2007., 0.55),
            body: Mat4::IDENTITY,
            origin: Vec3::ZERO,
            eye: Vec3::ZERO,
            stamp: None,
            sec: 1.,
            mode: [0, 0, 1],
            program: BASE,
            epoch: 4,
            sky: [0.; 4],
            sun: [1.; 4],
            hinges: [[0.; 4]; 4],
        }
    }
    #[test]
    fn only_compatible_shading_contracts_share_history() {
        let old = camera();
        let same = Camera { sec: 1.02, ..old };
        assert!(same.prior(old).is_some());
        let clear = Camera {
            program: Program {
                clear_contract: true,
                ..BASE
            },
            ..same
        };
        assert!(clear.prior(old).is_none());
        assert!(same
            .prior(Camera {
                program: clear.program,
                ..old
            })
            .is_none());
        assert!(clear
            .prior(Camera {
                program: clear.program,
                ..old
            })
            .is_some());
    }
    fn close(a: Vec4, b: Vec4) -> bool {
        (a - b).abs().max_element() < 4e-5 * b.abs().max_element().max(1.)
    }
    #[test]
    fn only_an_unset_dev_output_defaults_to_temporal() {
        use env::VarError::{NotPresent, NotUnicode};
        assert_eq!(output_mode(Err(NotPresent), DEV_DEFAULT), Mode::Off);
        assert_eq!(output_mode(Err(NotPresent), true), Mode::T2);
        assert_eq!(
            output_mode(Err(NotUnicode("invalid".into())), true),
            Mode::Off
        );
        for value in ["fx", "off", "original", "", "typo"] {
            assert_eq!(output_mode(Ok(value.into()), true), Mode::Off);
        }
        assert_eq!(output_mode(Ok("t2".into()), false), Mode::T2);
        assert_eq!(output_mode(Ok("t2-steady".into()), true), Mode::Steady);
        assert_eq!(native_offset([0.1, -0.2], Mode::T2), [-0.1, 0.2]);
    }
    fn flight_view(id: u8, sec: f32) -> View {
        let origin = Vec3::new(1200. + sec * 200., 1600., -890.);
        let pose = crate::session::Sample::map(origin, sec);
        let (eye, vp) =
            super::super::camera::flight(&pose, id, glam::Vec2::new(0.24, 0.1), 2853. / 2007.);
        View {
            pose,
            vp,
            eye,
            camera: id,
            period: 0,
            quality: 1,
            preview: false,
            map: false,
            rays: true,
        }
    }
    fn flight_uniforms() -> Uniforms {
        let mut u: Uniforms = bytemuck::Zeroable::zeroed();
        u.body = Mat4::IDENTITY.to_cols_array();
        u.optics[0] = 1.;
        u
    }
    #[test]
    fn all_exterior_cameras_continue_and_switches_reset() {
        let u = flight_uniforms();
        for id in (0..=6).chain(8..=30).chain(32..=84) {
            let view = flight_view(id, 1.);
            assert!(Camera::eligible(&view, &u), "view {id}");
            let old = Camera::read(&view, &u, BASE, 4).unwrap();
            let new = Camera::read(&flight_view(id, 1.02), &u, BASE, 4).unwrap();
            assert!(new.prior(old).is_some(), "view {id}");
            // Keep pose and lens identical so only the camera ID can reset.
            let mut switched = new;
            switched.mode[0] = if id == 0 { 1 } else { 0 };
            assert!(switched.prior(old).is_none(), "view {id}");
            if id >= 8 {
                assert!((new.origin + new.eye).distance(old.origin + old.eye) < 0.01);
            }
        }
    }
    #[test]
    fn station_rebase_preserves_world_but_rejects_a_moved_lookout() {
        let old = Camera::read(&flight_view(20, 1.), &flight_uniforms(), BASE, 4).unwrap();
        let offset = Vec3::new(40., 1., -3.);
        let new = Camera {
            origin: old.origin + offset,
            eye: old.eye - offset,
            vp: old.vp * Mat4::from_translation(offset),
            sec: 1.08,
            ..old
        };
        let projection = new.prior(old).unwrap();
        for z in [0., 0.55 / 12000., 0.55 / 4.] {
            let q = Vec4::new(0.26, -0.37, z, 1.);
            assert!(close(projection.world * q, q));
        }
        let moved = Camera {
            eye: new.eye + Vec3::X,
            vp: new.vp * Mat4::from_translation(-Vec3::X),
            ..new
        };
        assert!(moved.prior(old).is_none());
    }
    #[test]
    fn reject_cabin_unknown_cameras_wrong_projection_and_nonflight_masks() {
        let u = flight_uniforms();
        let reject = |v: &View, u: &Uniforms| {
            assert!(!Camera::eligible(v, u));
            assert!(Camera::read(v, u, BASE, 4).is_none());
        };
        let cabin = flight_view(7, 1.);
        assert_eq!(cabin.vp.row(2).w, 0.025);
        reject(&cabin, &u);
        let mut v = flight_view(1, 1.);
        for id in [7, 31, 85, u8::MAX] {
            v.camera = id;
            reject(&v, &u);
        }
        v.camera = 1;
        for vp in [cabin.vp, Mat4::IDENTITY, Mat4::ZERO] {
            v.vp = vp;
            reject(&v, &u);
        }
        for case in 0..11 {
            let mut v = flight_view(1, 1.);
            let mut u = u;
            match case {
                0 => v.map = true,
                1 => v.preview = true,
                2 => v.pose.arc49 = true,
                3 => v.rays = false,
                4 => v.quality = 0,
                5 => v.quality = 2,
                6 => u.flap[3] = 1.,
                7 => u.seat[3] = 1.,
                8 => u.canopy_origin[2] = 1.,
                9 => u.size[3] = 1.,
                _ => u.optics[0] = 0.,
            }
            reject(&v, &u);
        }
    }
    #[test]
    fn halton_is_centered_and_aperiodic_within_a_cycle() {
        let mut sum = [0.; 2];
        for i in 0..16 {
            let p = sample(i);
            assert_eq!(p, sample(i + 16));
            assert!(p.iter().all(|x| x.abs() < 0.5));
            for j in 0..i {
                assert_ne!(p, sample(j));
            }
            for j in 0..2 {
                sum[j] += p[j];
            }
        }
        assert!(sum.iter().all(|x| x.abs() < 1e-5));
        assert_ne!(sample(15), sample(16));
    }
    #[test]
    fn guard_contains_every_phase_in_both_frusta() {
        let vp = camera().vp;
        for [w, h] in [[1536, 1081], [2048, 1441], [2853, 2007], [1081, 1536]] {
            for dims in [[w, h], [(w + 1) / 2, (h + 1) / 2]] {
                for i in 0..16 {
                    let [x, y] = sample(i);
                    for side in [-1., 1.] {
                        let edge =
                            Vec4::new(side + 2. * x / w as f32, side - 2. * y / h as f32, 0.2, 1.);
                        let object = vp.inverse() * edge;
                        let expanded = guard(vp, dims) * object;
                        assert!(expanded.x.abs() < expanded.w && expanded.y.abs() < expanded.w);
                    }
                }
            }
        }
    }
    #[test]
    fn jitter_and_shader_uv_are_inverse_with_axis_controls() {
        let dim = [1536, 1081];
        let vp = camera().vp;
        let mut rejected = [false; 2];
        for i in 0..16 {
            let p = sample(i);
            for q in [Vec4::new(1., 2., -30., 1.), Vec4::new(-22., 3., -100., 0.)] {
                let a = vp * q;
                let b = jitter(vp, p, dim) * q;
                assert_eq!(a.z, b.z);
                assert_eq!(a.w, b.w);
                for j in 0..2 {
                    let sign = if j == 0 { 1. } else { -1. };
                    let normalized = |c: Vec4| 0.5 + 0.5 * sign * c[j] / c.w;
                    let step = p[j] / dim[j] as f32;
                    assert!((normalized(b) + step - normalized(a)).abs() < 2e-7);
                    rejected[j] |= (normalized(b) - step - normalized(a)).abs() > 1e-4;
                }
            }
            assert_eq!(native_offset(p, Mode::T2), [-p[0], -p[1]]);
            assert_eq!(
                native_offset(p, Mode::ReverseMotion),
                native_offset(p, Mode::T2)
            );
            assert_eq!(native_offset(p, Mode::Reverse), p);
            assert_eq!(native_offset(p, Mode::ReverseX), [p[0], -p[1]]);
            assert_eq!(native_offset(p, Mode::ReverseY), [-p[0], p[1]]);
        }
        assert_eq!(rejected, [true, true]);
        let post = include_str!("msl/t2.metal");
        assert!(post.contains("(position.xy + f.lens.zw) / size"));
        assert!(post.contains("(oldUV - uv) * size * f.state.z"));
    }
    #[test]
    fn exact_history_time_keeps_the_inclusive_cap_and_all_camera_guards() {
        let base = camera();
        let at = |tick, phase| Camera {
            stamp: Some(HistoryTime { tick, phase }),
            ..base
        };
        let other = Camera { mode: [1, 0, 1], sec: 0., ..base };
        assert!(Camera { sec: 0.1, ..other }.prior(other).is_some());
        assert!(Camera { sec: 0.101, ..other }.prior(other).is_none());
        let start = u32::MAX - 100;
        let old = at(start, 0.5);
        let above = f32::from_bits(0.5f32.to_bits() + 1);
        let below = f32::from_bits(0.5f32.to_bits() - 1);
        for (step, phase, valid) in [
            (0, below, false), (0, 0.5, false), (0, above, true),
            (1, 0., true), (11, 0.99, true), (12, below, true),
            (12, 0.5, true), (12, above, false), (13, 0., false),
        ] {
            assert_eq!(at(start + step, phase).prior(old).is_some(), valid);
        }
        assert!(at(start - 1, 0.99).prior(old).is_none());
        assert!(at(0, 0.).prior(old).is_none());
        let now = at(start + 12, 0.5);
        for cut in [
            Camera { epoch: old.epoch + 1, ..now },
            Camera { program: Program { library: 2, ..BASE }, ..now },
            Camera { origin: Vec3::X * 101., ..now },
            Camera { eye: Vec3::X * 33., ..now },
            Camera { body: Mat4::from_rotation_y(0.32), ..now },
            Camera { vp: now.vp * Mat4::from_rotation_y(0.32), ..now },
            Camera { stamp: None, ..now },
        ] {
            assert!(cut.prior(old).is_none());
        }
    }

    #[test]
    fn history_time_uses_session_phase_through_wrap_and_variable_steps() {
        let mut s = crate::session::Session::new(0, true);
        let read = |s: &crate::session::Session| HistoryTime::read(s, s.sample().time).unwrap();
        let initial = read(&s);
        s.tick(Default::default());
        s.blend = 0.;
        assert!(!read(&s).follows(initial));
        s.blend = 1.;
        let end = read(&s);
        s.tick(Default::default());
        s.blend = 0.;
        assert!(!read(&s).follows(end));
        let mut previous = read(&s);
        for ns in [8_333_334, 100_000_000, 99_999_999, 100_000_001, 25_000_000] {
            s.update(std::time::Duration::from_nanos(ns), Default::default());
            let current = read(&s);
            assert_eq!(current.follows(previous), ns <= 100_000_000);
            previous = current;
        }
        assert!(HistoryTime::read(&s, -1.).is_none());
        s.blend = f32::NAN;
        assert!(HistoryTime::read(&s, 0.).is_none());
    }

    #[test]
    fn prior_rejects_timing_transitions_and_light_changes() {
        let old = camera();
        let current = Camera { sec: 1.02, ..old };
        assert!(current.prior(old).is_some());
        for sec in [0.85, 1., 1.101, f32::NAN] {
            assert!(Camera { sec, ..current }.prior(old).is_none());
        }
        for i in 0..3 {
            let mut x = current;
            x.mode[i] += 1;
            assert!(x.prior(old).is_none());
        }
        for i in 0..4 {
            let mut x = current;
            x.sky[i] += 1.;
            assert!(x.prior(old).is_none());
            let mut x = current;
            x.sun[i] += 1.;
            assert!(x.prior(old).is_none());
        }
        assert!(Camera {
            program: Program { library: 2, ..BASE },
            ..current
        }
        .prior(old)
        .is_none());
        assert!(Camera {
            epoch: 9,
            ..current
        }
        .prior(old)
        .is_none());
        let mut altered = current;
        altered.vp.w_axis.z += 0.1;
        assert!(altered.prior(old).is_none());
    }
    #[test]
    fn prior_separates_eye_origin_pose_and_lens() {
        let old = camera();
        let cur = Camera { sec: 1.02, ..old };
        for (a, b) in [(101., -10.), (-30., 33.), (85., 20.)] {
            let cut = Camera {
                origin: Vec3::X * a,
                eye: Vec3::X * b,
                ..cur
            };
            assert!(cut.prior(old).is_none());
        }
        for axis in [Vec3::X, Vec3::Y, Vec3::Z] {
            let body = Mat4::from_axis_angle(axis, 0.32);
            assert!(Camera { body, ..cur }.prior(old).is_none());
            assert!(Camera {
                vp: old.vp * body,
                ..cur
            }
            .prior(old)
            .is_none());
        }
        let lens = |x, y| Camera {
            vp: Mat4::from_scale(Vec3::new(x, y, 1.)) * old.vp,
            ..cur
        };
        assert!(lens(1.02, 0.98).prior(old).is_some());
        for (x, y) in [(1.06, 1.), (1., 0.94)] {
            assert!(lens(x, y).prior(old).is_none());
        }
        let bad = Camera {
            vp: Mat4::ZERO,
            ..cur
        };
        assert!(bad.prior(old).is_none());
    }
    #[test]
    fn static_world_rigid_aircraft_sky_and_articulation_follow_distinct_models() {
        let old = Camera {
            origin: Vec3::new(4., 0., 5.),
            body: Mat4::from_rotation_z(0.05),
            ..camera()
        };
        let mut cur = Camera {
            sec: 1.02,
            origin: Vec3::new(7., 0., 2.),
            body: Mat4::from_rotation_z(-0.08),
            vp: old.vp * Mat4::from_rotation_y(0.08) * Mat4::from_translation(-Vec3::Y),
            eye: Vec3::Y,
            ..old
        };
        let p = cur.prior(old).unwrap();
        let object = Vec4::new(1., 2., -10., 1.);
        let world = old.vp * (object + (cur.origin - old.origin).extend(0.));
        assert!(close(p.world * (cur.vp * object), world));
        assert!(!close(p.aircraft * (cur.vp * object), world));
        let direction = Vec4::new(0.02, 0.2, -1., 0.);
        assert!(close(p.world * (cur.vp * direction), old.vp * direction));
        let local = cur.body * object;
        assert!(close(
            p.aircraft * (cur.vp * local),
            old.vp * old.body * object
        ));
        assert_eq!(p.articulation, 0.);
        cur.hinges[2][1] = 0.08;
        assert_eq!(cur.prior(old).unwrap().articulation, 1.);
    }
    #[test]
    fn terrain_mask_covers_all_cells_and_rejects_visibility_only_changes() {
        for id in 0..crate::world::TILE_COUNT {
            let mut a = Terrain::new();
            let mut b = Terrain::new();
            a.mark(id, true);
            assert_eq!(a.changes(b), [0; WORDS]);
            b.mark(id, false);
            let mask = a.changes(b);
            assert_eq!(mask[id / 32], 1 << (id % 32));
            assert_eq!(mask.iter().map(|w| w.count_ones()).sum::<u32>(), 1);
            assert_eq!(b.changes(a), mask);
            assert_eq!(a.changes(a), [0; WORDS]);
        }
    }
    #[test]
    fn only_lost_detail_marks_sky_and_bounds_are_conservative() {
        let vp = camera().vp;
        let tile = crate::world::Tile {
            center: Vec3::new(20., 65., -6400.),
            radius: 800.,
            id: 0,
            reach: f32::INFINITY,
            far: 0..1,
        };
        let mut old = Terrain::new();
        old.mark(0, true);
        let mut new = Terrain::new();
        new.mark(0, false);
        let change = new.changes(old);
        let mut cuts = SkyCuts::default();
        cuts.collect(new, &change, std::slice::from_ref(&tile), &camera());
        assert_eq!(cuts.count, 0);
        cuts.collect(old, &change, std::slice::from_ref(&tile), &camera());
        assert_eq!(cuts.count, 1);
        let r = cuts.rects[0];
        for axis in [Vec3::X, Vec3::Y, Vec3::Z] {
            for sign in [-1., 1.] {
                let p = vp * (tile.center + axis * sign * tile.radius).extend(1.);
                let u = 0.5 + 0.5 * p.x / p.w;
                let v = 0.5 - 0.5 * p.y / p.w;
                assert!(u >= r[0] && u <= r[2] && v >= r[1] && v <= r[3]);
            }
        }
        cuts.push(vp, Vec3::Z * 10., 1.);
        assert_eq!(cuts.count, 1);
        for _ in 0..SKY_CUTS {
            cuts.push(vp, tile.center, tile.radius);
        }
        cuts.push(vp, Vec3::ZERO, 5.);
        assert_eq!(cuts.count, SKY_CUTS);
        assert_eq!(cuts.rects[SKY_CUTS - 1], [0., 0., 1., 1.]);
        assert_eq!(cuts.max_z[SKY_CUTS - 1], 1.);
        cuts.collect(old, &change, &[], &camera());
        assert_eq!(cuts.count, 1);
        assert_eq!(cuts.max_z[0], 1.);
    }
    #[test]
    fn dropped_detail_rejects_exposed_ridge_and_sky_but_keeps_foreground() {
        let old = camera();
        let mut cuts = SkyCuts::default();
        cuts.push(old.vp, Vec3::new(0., 0., -6400.), 848.);
        assert_eq!(cuts.count, 1);
        assert_eq!(cuts.max_z[0], 0.55 / (6400. - 848.));
        let blocked = |p: Vec4| {
            let uv = [0.5 + 0.5 * p.x / p.w, 0.5 - 0.5 * p.y / p.w];
            let r = cuts.rects[0];
            p.z <= cuts.max_z[0] * p.w
                && (r[0]..=r[2]).contains(&uv[0])
                && (r[1]..=r[3]).contains(&uv[1])
        };
        assert!(blocked(old.vp * Vec3::NEG_Z.extend(0.)));
        assert!(blocked(old.vp * Vec4::new(0., 0., -12000., 1.)));
        assert!(!blocked(old.vp * Vec4::new(0., 0., -5000., 1.)));
        assert!(!blocked(old.vp * Vec4::new(3200., 0., -12000., 1.)));
        // Pan so a point leaves the old tile's bounds in the *new* view.
        // History validity still follows its previous location and depth.
        let new = Camera {
            vp: old.vp * Mat4::from_rotation_y(0.20),
            sec: 1.02,
            ..old
        };
        let p = new.vp * Vec4::new(0., 0., -12000., 1.);
        assert!(!blocked(p));
        assert!(blocked(new.prior(old).unwrap().world * (p / p.w)));
        let post = include_str!("msl/t2.metal");
        assert!(post.contains("old.z <= f.maxZ[i] * old.w"));
        assert!(post.contains("all(oldUV >= r.xy) && all(oldUV <= r.zw)"));
        assert!(post.contains("if (!jet && z > 0.0f && f.state.w != 0.0f)"));
    }
    #[test]
    fn fallback_covers_mobile_night_legacy_and_desktop_profiles() {
        assert!(libraries_ready(true, None, None, (None, false)));
        assert!(libraries_ready(
            true,
            Some(true),
            Some(true),
            (Some(true), false)
        ));
        assert!(!libraries_ready(false, None, None, (None, false)));
        assert!(!libraries_ready(true, Some(false), None, (None, false)));
        assert!(!libraries_ready(
            true,
            Some(true),
            Some(false),
            (None, false)
        ));
        assert!(!libraries_ready(
            true,
            Some(true),
            Some(true),
            (Some(false), false)
        ));
        assert!(!libraries_ready(true, Some(true), None, (None, true)));
    }
    #[test]
    fn dual_source_contract_preserves_color_and_contracts_confidence() {
        // Abstract UNORM code alphabet. No scene data, render or readback.
        for byte in 0..=255i32 {
            for a in 0..=255i32 {
                let opacity = a as f64 / 255.;
                let t = 1. - opacity;
                let strength = 1. - (t * t) * (t * t);
                let out = (128. * strength + byte as f64 * (1. - strength)).round() as i32;
                assert!((out - 128) * (byte - 128) >= 0);
                assert!((out - 128).abs() <= (byte - 128).abs());
                if a == 0 {
                    assert_eq!(out, byte);
                }
                if a == 255 {
                    assert_eq!(out, 128);
                }
                assert!(strength + 1e-12 >= opacity);
            }
        }
        let pipeline = include_str!("pipeline.rs");
        assert!(pipeline.contains("OneMinusSource1Alpha"));
        assert!(pipeline.contains("if t2b { BlendAlpha } else { One }"));
        let source = include_str!("../../t2b_shader.rs");
        assert!(source.contains("canopy && a > 0.0f ? 1.0f"));
        assert!(source.contains("float4(0.0f,0.0f,0.0f,a)"));
        assert!(source.contains("float4(c.rgb,response)"));
        for fs in [
            "canopy_fs",
            "headlights_fs",
            "mist_fs",
            "eddy_fs",
            "obstruction_fs",
        ] {
            assert!(pipeline.contains(fs) && source.contains(fs));
        }
    }
}
