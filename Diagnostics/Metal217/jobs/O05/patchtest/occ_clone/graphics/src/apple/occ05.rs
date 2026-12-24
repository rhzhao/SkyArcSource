//! OCC05 · bench/render031. Main-view city batch rejection from data of the
//! frame being encoded only. Nothing here reads a previous frame, a camera id,
//! a period, a fixed location or a screen size.
//!
//! SKYARC_OCC05          off (default) | observe | skip
//! SKYARC_OCC05_TERRAIN  off (default) | observe | skip
//! SKYARC_OCC05_OUT      existing directory for CSV output (optional)
//!
//! off      Scene keeps the original loop; this module does no work per frame.
//! observe  Same triangles in the same order as the original loop. Each
//!          candidate tile is drawn as its own command with a Counting
//!          visibility query. Any sample from a frustum candidate is a
//!          misjudgement: the run is poisoned and a MISJUDGE file is written.
//! skip     Frustum candidates are omitted. Terrain candidates are omitted
//!          only when SKYARC_OCC05_TERRAIN=skip.
//!
//! Only the main-view city loop of "Survey and flight" consults this module.
//! District sunlight, planar reflection, RT acceleration structures, the city
//! initialisation pass, traffic, terrain and every other pass are untouched.
use super::geometry::Geometry;
use crate::world::{Tile, Vertex};
use glam::{Mat4, Vec2, Vec3, Vec4};
use metal::{
    Buffer, CommandBuffer, CommandBufferRef, DeviceRef, MTLCommandBufferStatus,
    MTLResourceOptions, MTLVisibilityResultMode, RenderCommandEncoderRef,
};
use std::{
    f32::consts::{PI, TAU},
    fs::{File, OpenOptions},
    io::{BufWriter, Write},
    ops::Range,
    path::PathBuf,
    sync::OnceLock,
    time::Duration,
};

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(super) enum Mode {
    Off,
    Observe,
    Skip,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(super) enum Tier {
    Off,
    Observe,
    Skip,
}

pub(super) struct Config {
    pub mode: Mode,
    pub terrain: Tier,
    pub out: Option<PathBuf>,
}

fn word(v: Option<&str>) -> Result<u8, String> {
    match v.map(str::trim) {
        None | Some("") | Some("off") | Some("0") => Ok(0),
        Some("observe") => Ok(1),
        Some("skip") => Ok(2),
        Some(other) => Err(format!("unrecognised value {other:?}")),
    }
}

impl Config {
    /// Every unknown value falls back to the original path.
    pub(super) fn from_env(get: impl Fn(&str) -> Option<String>) -> Self {
        let mode = match word(get("SKYARC_OCC05").as_deref()) {
            Ok(1) => Mode::Observe,
            Ok(2) => Mode::Skip,
            Ok(_) => Mode::Off,
            Err(e) => {
                eprintln!("OCC05 SKYARC_OCC05 {e}; using off");
                Mode::Off
            }
        };
        let terrain = if mode == Mode::Off {
            Tier::Off
        } else {
            match word(get("SKYARC_OCC05_TERRAIN").as_deref()) {
                Ok(1) => Tier::Observe,
                Ok(2) => Tier::Skip,
                Ok(_) => Tier::Off,
                Err(e) => {
                    eprintln!("OCC05 SKYARC_OCC05_TERRAIN {e}; using off");
                    Tier::Off
                }
            }
        };
        let out = (mode != Mode::Off)
            .then(|| get("SKYARC_OCC05_OUT"))
            .flatten()
            .filter(|s| !s.is_empty())
            .map(PathBuf::from);
        Self { mode, terrain, out }
    }
}

pub(super) fn config() -> &'static Config {
    static CONFIG: OnceLock<Config> = OnceLock::new();
    CONFIG.get_or_init(|| Config::from_env(|k| std::env::var(k).ok()))
}

// ---------------------------------------------------------------------------
// Per-tile bounds, computed from the page's own Mesh before packing. The
// Geometry that draws a tile owns its bounds, so any rebuilt page rebuilds
// them with the same vertices. City pages are immutable after Scene::build.

/// Unknown bounds: the tile keeps the original sphere test only.
pub(super) const UNKNOWN: [f32; 6] = [f32::NAN; 6];

/// The part value `place()` sees after SurveyVertex or FacadeVertex packing
/// (class byte 127 unpacks to 3.5; facade_vs always passes 127).
fn shader_part(v: &Vertex, facade: bool) -> f32 {
    if facade || v.part == 3.5 {
        return 3.5;
    }
    let class = v.part as i8;
    if class == 127 {
        3.5
    } else {
        f32::from(class)
    }
}

/// Parts whose position place() leaves at the stored vertex. Same list as
/// world::survey::static_dry. place() moves 4 (lamps), 6, 10..57 (parks),
/// 70..83 (boats), 87 and 88; patch.py verifies those branches in the WGSL
/// and check_msl() in every loaded MSL library.
fn static_part(p: f32) -> bool {
    matches!(p, 0. | 1. | 3. | 3.5 | 7. | 8. | 9. | 85. | 86. | 89. | 90.)
}

pub(crate) fn tile_boxes(
    vertices: &[Vertex],
    indices: &[u32],
    tiles: &[Tile],
    facade: bool,
) -> Vec<[f32; 6]> {
    if config().mode == Mode::Off || tiles.is_empty() {
        return Vec::new();
    }
    boxes_for(vertices, indices, tiles, facade)
}

pub(super) fn boxes_for(
    vertices: &[Vertex],
    indices: &[u32],
    tiles: &[Tile],
    facade: bool,
) -> Vec<[f32; 6]> {
    tiles
        .iter()
        .map(|t| {
            let (a, b) = (t.far.start as usize, t.far.end as usize);
            if a >= b || b > indices.len() {
                return UNKNOWN;
            }
            let mut lo = Vec3::splat(f32::INFINITY);
            let mut hi = Vec3::splat(f32::NEG_INFINITY);
            for &i in &indices[a..b] {
                let Some(v) = vertices.get(i as usize) else {
                    return UNKNOWN;
                };
                let p = Vec3::from_array(v.p);
                if !p.is_finite() || !static_part(shader_part(v, facade)) {
                    return UNKNOWN;
                }
                lo = lo.min(p);
                hi = hi.max(p);
            }
            [lo.x, lo.y, lo.z, hi.x, hi.y, hi.z]
        })
        .collect()
}

// ---------------------------------------------------------------------------
// Tier 1 · frustum. Metal clips to -w<=x<=w, -w<=y<=w, 0<=z<=w. The four
// side planes are Scene's `planes(vp)`; near and far are added here. A box
// entirely outside one plane has every vertex outside it, so no triangle of
// the tile can produce a fragment.

/// Metres. Covers f32 rounding of positions tens of kilometres from origin.
pub(super) const PLANE_MARGIN: f32 = 0.5;

/// Near (z <= w) and far (z >= 0) planes of `vp`, normalised like Scene's.
pub(super) fn depth_planes(vp: Mat4) -> [Vec4; 2] {
    let m = vp.transpose();
    [m.w_axis - m.z_axis, m.z_axis].map(|p| p / p.truncate().length().max(1e-5))
}

/// Index of a plane that has the whole box strictly outside, if any. `lo`
/// and `hi` are in the planes' frame (world minus pose origin).
pub(super) fn outside(planes: &[Vec4], lo: Vec3, hi: Vec3, margin: f32) -> Option<usize> {
    for (k, p) in planes.iter().enumerate() {
        if !p.is_finite() {
            continue;
        }
        let n = p.truncate();
        let far = Vec3::select(n.cmpge(Vec3::ZERO), hi, lo);
        if n.dot(far) + p.w < -margin {
            return Some(k);
        }
    }
    None
}

// ---------------------------------------------------------------------------
// Tier 2 · terrain horizon (opt-in). Same contract as SEA's profile: Relief
// lowest() is a lower bound of the rendered terrain over an x/z box, and
// eye_clear() proves the eye is above the rendered surface. If every eye-to-P
// segment of the box dips below that bound at a horizontal distance d that
// is closer than the box and within the drawn terrain range, it crosses the
// terrain surface strictly in front of P, so the city fragment loses the
// depth test whatever the submission order. No depth ties are involved.

pub(super) const BINS: usize = 360; // multiple of 4: quadrant edges are bin edges
const RING0: f32 = 24.;
const RATIO: f32 = 1.08;
const RISE: f32 = 0.5; // metres between the segment and the terrain bound
const SLOPE: f32 = 1e-4;

pub(super) struct Horizon<'a> {
    eye: Vec3,
    reach: f32,
    rings: Vec<f32>,
    lowest: &'a dyn Fn(Vec2, Vec2) -> f32,
    bins: Vec<Option<Box<[f32]>>>,
    pub built: u32,
}

impl<'a> Horizon<'a> {
    /// `eye`: world camera. `reach`: 3-D distance within which terrain tiles
    /// are drawn this frame (already reduced by a safety factor).
    pub(super) fn new(eye: Vec3, reach: f32, lowest: &'a dyn Fn(Vec2, Vec2) -> f32) -> Option<Self> {
        if !eye.is_finite() || !(reach > RING0 * RATIO) {
            return None;
        }
        let reach = reach.min(60_000.);
        let mut r = RING0;
        let mut rings = vec![r];
        while r * RATIO <= reach {
            r *= RATIO;
            rings.push(r);
        }
        (rings.len() >= 2).then(|| Self {
            eye,
            reach,
            rings,
            lowest,
            bins: vec![None; BINS],
            built: 0,
        })
    }

    /// Prefix maxima over rings of the largest slope a ray of bin `b` may
    /// have and still be proved below terrain within that ring.
    fn profile(&mut self, b: usize) -> &[f32] {
        if self.bins[b].is_none() {
            let w = TAU / BINS as f32;
            let (a0, a1) = (b as f32 * w, (b + 1) as f32 * w);
            let e = Vec2::new(self.eye.x, self.eye.z);
            let mut best = f32::NEG_INFINITY;
            let mut out = Vec::with_capacity(self.rings.len() - 1);
            for k in 0..self.rings.len() - 1 {
                let (r0, r1) = (self.rings[k], self.rings[k + 1]);
                // The sector lies in one quadrant, so its corners bound it.
                let mut lo = Vec2::splat(f32::INFINITY);
                let mut hi = Vec2::splat(f32::NEG_INFINITY);
                for a in [a0, a1] {
                    let u = Vec2::new(a.cos(), a.sin());
                    for r in [r0, r1] {
                        lo = lo.min(e + u * r);
                        hi = hi.max(e + u * r);
                    }
                }
                let low = (self.lowest)(lo - 1., hi + 1.);
                let t = if low.is_finite() {
                    let rise = low - RISE - self.eye.y;
                    rise / if rise < 0. { r1 } else { r0 }
                } else {
                    f32::NEG_INFINITY
                };
                best = best.max(t);
                out.push(best);
            }
            self.bins[b] = Some(out.into_boxed_slice());
            self.built += 1;
        }
        self.bins[b].as_deref().unwrap_or(&[])
    }

    /// True only when every point of the world box is proved hidden.
    pub(super) fn hides(&mut self, lo: Vec3, hi: Vec3) -> bool {
        let e = self.eye;
        if !lo.is_finite() || !hi.is_finite() || lo.cmpgt(hi).any() {
            return false;
        }
        let dx = (lo.x - e.x).max(e.x - hi.x).max(0.);
        let dz = (lo.z - e.z).max(e.z - hi.z).max(0.);
        let near = (dx * dx + dz * dz).sqrt();
        if !(near > 2.) {
            return false;
        }
        let o = Vec2::new(e.x, e.z);
        let corners = [
            Vec2::new(lo.x, lo.z) - o,
            Vec2::new(hi.x, lo.z) - o,
            Vec2::new(lo.x, hi.z) - o,
            Vec2::new(hi.x, hi.z) - o,
        ];
        let far = corners.iter().map(|c| c.length()).fold(0f32, f32::max);
        // Largest eye-to-P slope over the box.
        let s = if hi.y >= e.y {
            (hi.y - e.y) / near
        } else {
            (hi.y - e.y) / far
        };
        // Crossing points are within `limit` horizontally and between the
        // eye and P vertically, hence closer than `reach` in 3-D.
        let v = (e.y - lo.y).abs().max((e.y - hi.y).abs());
        let room = self.reach * self.reach - v * v;
        if !(room > 0.) || !s.is_finite() {
            return false;
        }
        let limit = (near - 1.).min(room.sqrt());
        let n = self.rings[1..].partition_point(|&r1| r1 < limit);
        if n == 0 {
            return false;
        }
        let k = n - 1;
        let mid = (corners[0] + corners[3]) * 0.5;
        let base = mid.y.atan2(mid.x);
        let (mut amin, mut amax) = (f32::INFINITY, f32::NEG_INFINITY);
        for c in corners {
            let d = (c.y.atan2(c.x) - base + PI).rem_euclid(TAU) - PI;
            amin = amin.min(d);
            amax = amax.max(d);
        }
        if !(amax - amin < 3.) {
            return false;
        }
        let w = TAU / BINS as f32;
        let first = ((base + amin - 1e-4) / w).floor() as i64;
        let last = ((base + amax + 1e-4) / w).floor() as i64;
        if last < first || last - first >= BINS as i64 {
            return false;
        }
        for b in first..=last {
            let b = b.rem_euclid(BINS as i64) as usize;
            if !(self.profile(b).get(k).copied().unwrap_or(f32::NEG_INFINITY) > s + SLOPE) {
                return false;
            }
        }
        true
    }
}

// ---------------------------------------------------------------------------
// Decisions and command planning (pure, no Metal).

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(super) enum Reason {
    /// 0..3 Scene side planes, 4 near, 5 far.
    Plane(u8),
    Terrain,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(super) enum Verdict {
    Keep,
    Unknown,
    Reject(Reason),
}

pub(super) fn classify(
    b: &[f32; 6],
    origin: Vec3,
    planes: &[Vec4; 6],
    horizon: Option<&mut Horizon<'_>>,
) -> Verdict {
    let lo = Vec3::new(b[0], b[1], b[2]);
    let hi = Vec3::new(b[3], b[4], b[5]);
    if !lo.is_finite() || !hi.is_finite() || lo.cmpgt(hi).any() || !origin.is_finite() {
        return Verdict::Unknown;
    }
    if let Some(k) = outside(planes, lo - origin, hi - origin, PLANE_MARGIN) {
        return Verdict::Reject(Reason::Plane(k as u8));
    }
    if let Some(h) = horizon {
        if h.hides(lo, hi) {
            return Verdict::Reject(Reason::Terrain);
        }
    }
    Verdict::Keep
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(super) struct Policy {
    pub mode: Mode,
    pub terrain: Tier,
    pub poisoned: bool,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum Act {
    Draw,
    Skip,
    Probe(Reason),
}

fn act(v: Verdict, p: Policy) -> Act {
    let Verdict::Reject(r) = v else {
        return Act::Draw;
    };
    let skip = p.mode == Mode::Skip
        && !p.poisoned
        && match r {
            Reason::Plane(_) => true,
            Reason::Terrain => p.terrain == Tier::Skip,
        };
    if skip {
        Act::Skip
    } else if p.mode == Mode::Observe {
        Act::Probe(r)
    } else {
        Act::Draw
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub(super) enum Cmd {
    Draw(Range<u32>),
    Probe { range: Range<u32>, tile: u32, reason: Reason },
}

#[derive(Clone, Copy, Default, Debug)]
pub(super) struct Stats {
    pub tiles_orig: u64,
    pub unknown: u64,
    pub cand_frustum: u64,
    pub cand_terrain: u64,
    pub skipped: u64,
    pub tris_orig: u64,
    pub tris_frustum: u64,
    pub tris_terrain: u64,
    pub tris_drawn: u64,
    pub draws_orig: u64,
    pub draws_issued: u64,
    pub planes: [u64; 6],
    pub probes: u64,
    pub unverified_probes: u64,
}

/// Mirrors scene::subset for the tiles accepted by `original`, then drops
/// skipped tiles and isolates probed ones. The relative order of all drawn
/// triangles equals the original loop's.
pub(super) fn plan_page(
    tiles: &[Tile],
    mut original: impl FnMut(&Tile) -> bool,
    mut verdict: impl FnMut(usize, &Tile) -> Verdict,
    policy: Policy,
    cmds: &mut Vec<Cmd>,
    st: &mut Stats,
) {
    let mut ix: Range<u32> = 0..0;
    let mut ox: Range<u32> = 0..0;
    for (i, t) in tiles.iter().enumerate() {
        if !original(t) {
            continue;
        }
        if ox.end != t.far.start {
            st.draws_orig += u64::from(!ox.is_empty());
            ox = t.far.clone();
        } else {
            ox.end = t.far.end;
        }
        let tris = t.far.len() as u64 / 3;
        st.tiles_orig += 1;
        st.tris_orig += tris;
        let v = verdict(i, t);
        match v {
            Verdict::Unknown => st.unknown += 1,
            Verdict::Reject(Reason::Plane(k)) => {
                st.cand_frustum += 1;
                st.tris_frustum += tris;
                st.planes[usize::from(k).min(5)] += 1;
            }
            Verdict::Reject(Reason::Terrain) => {
                st.cand_terrain += 1;
                st.tris_terrain += tris;
            }
            Verdict::Keep => {}
        }
        match act(v, policy) {
            Act::Draw => {
                st.tris_drawn += tris;
                if ix.end != t.far.start {
                    if !ix.is_empty() {
                        cmds.push(Cmd::Draw(ix.clone()));
                    }
                    ix = t.far.clone();
                } else {
                    ix.end = t.far.end;
                }
            }
            Act::Skip => st.skipped += 1,
            Act::Probe(reason) => {
                st.tris_drawn += tris;
                if !ix.is_empty() {
                    cmds.push(Cmd::Draw(ix.clone()));
                }
                ix = 0..0;
                cmds.push(Cmd::Probe { range: t.far.clone(), tile: i as u32, reason });
            }
        }
    }
    st.draws_orig += u64::from(!ox.is_empty());
    if !ix.is_empty() {
        cmds.push(Cmd::Draw(ix));
    }
}

// ---------------------------------------------------------------------------
// Metal side: one Frame per measured snapshot, verification ring in State.

#[derive(Clone, Copy, Debug)]
struct Probe {
    page: u32,
    tile: u32,
    reason: Reason,
    tris: u64,
}

pub(super) struct Frame {
    policy: Policy,
    vis: Option<Buffer>,
    probes: Vec<Probe>,
    cmds: Vec<Cmd>,
    stats: Stats,
}

impl Frame {
    #[allow(clippy::too_many_arguments)]
    pub(super) fn page(
        &mut self,
        e: &RenderCommandEncoderRef,
        page: usize,
        m: &Geometry,
        origin: Vec3,
        planes: &[Vec4; 6],
        mut horizon: Option<&mut Horizon<'_>>,
        original: impl FnMut(&Tile) -> bool,
    ) {
        let boxes = (m.occ.len() == m.scenery.len()).then_some(&m.occ[..]);
        let mut cmds = std::mem::take(&mut self.cmds);
        cmds.clear();
        plan_page(
            &m.scenery,
            original,
            |i, _| match boxes.and_then(|b| b.get(i)) {
                Some(b) => classify(b, origin, planes, horizon.as_deref_mut()),
                None => Verdict::Unknown,
            },
            self.policy,
            &mut cmds,
            &mut self.stats,
        );
        for c in &cmds {
            match c {
                Cmd::Draw(r) => {
                    self.stats.draws_issued += 1;
                    m.draw(e, r.clone());
                }
                Cmd::Probe { range, tile, reason } => {
                    self.stats.draws_issued += 1;
                    let tris = range.len() as u64 / 3;
                    match self.slot(page as u32, *tile, *reason, tris) {
                        Some(offset) => {
                            e.set_visibility_result_mode(MTLVisibilityResultMode::Counting, offset);
                            m.draw(e, range.clone());
                            e.set_visibility_result_mode(MTLVisibilityResultMode::Disabled, 0);
                        }
                        None => m.draw(e, range.clone()),
                    }
                }
            }
        }
        self.cmds = cmds;
    }

    fn slot(&mut self, page: u32, tile: u32, reason: Reason, tris: u64) -> Option<u64> {
        let offset = self.probes.len() as u64 * 8;
        match &self.vis {
            Some(b) if offset + 8 <= b.length() => {
                self.probes.push(Probe { page, tile, reason, tris });
                self.stats.probes += 1;
                Some(offset)
            }
            _ => {
                self.stats.unverified_probes += 1;
                None
            }
        }
    }
}

struct Pending {
    cmd: CommandBuffer,
    buf: Buffer,
    probes: Vec<Probe>,
    frame: u64,
}

struct Output {
    dir: PathBuf,
    tag: String,
    frames: BufWriter<File>,
    probes: BufWriter<File>,
    ledger: BufWriter<File>,
}

#[derive(Default)]
struct Totals {
    frames: u64,
    verified_frames: u64,
    unverified_frames: u64,
    probes_checked: u64,
    misjudged: u64,
    terrain_samples: u64,
    skipped: u64,
    tris_skipped: u64,
    // O05 tail: every probe command of every measured frame is registered
    // and ends either checked or unverified.
    registered: u64,
    probes_unverified: u64,
    frames_probed: u64,
    overflow_frames: u64,
    tail_pending: u64,
    tail_verified: u64,
    write_errors: u64,
}

pub(super) struct State {
    mode: Mode,
    terrain: Tier,
    poisoned: bool,
    frame: u64,
    pending: Vec<Pending>,
    free: Vec<Buffer>,
    totals: Totals,
    out: Option<Output>,
    out_dir: Option<PathBuf>,
}

const MAX_PENDING: usize = 8;
const MAX_AGE: u64 = 240;
/// O05 tail: longest wait for committed command buffers when the State drops.
const TAIL_WAIT: Duration = Duration::from_secs(5);

impl State {
    pub(super) fn new() -> Self {
        let c = config();
        if c.mode != Mode::Off {
            eprintln!("OCC05 mode {:?} terrain {:?} out {:?}", c.mode, c.terrain, c.out);
        }
        Self {
            mode: c.mode,
            terrain: c.terrain,
            poisoned: false,
            frame: 0,
            pending: Vec::new(),
            free: Vec::new(),
            totals: Totals::default(),
            out: None,
            out_dir: c.out.clone(),
        }
    }
    pub(super) fn mode(&self) -> Mode {
        self.mode
    }
    pub(super) fn terrain(&self) -> Tier {
        self.terrain
    }

    /// Reads finished counters, then returns a zeroed visibility buffer for
    /// this frame in observe mode. `slots`: city tiles of all pages.
    pub(super) fn prepare(&mut self, d: &DeviceRef, slots: usize) -> Option<Buffer> {
        self.collect();
        if self.mode != Mode::Observe {
            return None;
        }
        if self.pending.len() >= MAX_PENDING {
            self.totals.unverified_frames += 1;
            self.totals.overflow_frames += 1;
            return None;
        }
        let bytes = (slots.max(1) * 8) as u64;
        let buf = match self.free.pop() {
            Some(b) if b.length() >= bytes => b,
            _ => d.new_buffer(bytes, MTLResourceOptions::StorageModeShared),
        };
        // SAFETY: shared storage, not referenced by any in-flight command buffer.
        unsafe { std::ptr::write_bytes(buf.contents().cast::<u8>(), 0, buf.length() as usize) };
        Some(buf)
    }

    pub(super) fn frame(&self, vis: Option<Buffer>) -> Frame {
        Frame {
            policy: Policy { mode: self.mode, terrain: self.terrain, poisoned: self.poisoned },
            vis,
            probes: Vec::new(),
            cmds: Vec::new(),
            stats: Stats::default(),
        }
    }

    pub(super) fn finish(&mut self, cmd: &CommandBufferRef, mut f: Frame, cull: Duration, bins: u32) {
        if let Some(buf) = f.vis.take() {
            if f.probes.is_empty() {
                self.free.push(buf);
            } else {
                self.totals.frames_probed += 1;
                self.pending.push(Pending {
                    cmd: cmd.to_owned(),
                    buf,
                    probes: std::mem::take(&mut f.probes),
                    frame: self.frame,
                });
            }
        }
        // O05 tail: probes drawn without a counter slot are unverified now.
        self.totals.registered += f.stats.probes + f.stats.unverified_probes;
        if f.stats.unverified_probes > 0 {
            self.totals.probes_unverified += f.stats.unverified_probes;
            let frame = self.frame;
            self.ledger(frame, f.stats.unverified_probes, "uncounted", 0);
        }
        self.totals.frames += 1;
        self.totals.skipped += f.stats.skipped;
        self.totals.tris_skipped += f.stats.tris_orig.saturating_sub(f.stats.tris_drawn);
        let s = f.stats;
        let row = format!(
            "{},{:?},{:?},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{}",
            self.frame,
            self.mode,
            self.terrain,
            u8::from(self.poisoned),
            s.tiles_orig,
            s.unknown,
            s.cand_frustum,
            s.cand_terrain,
            s.skipped,
            s.tris_orig,
            s.tris_frustum,
            s.tris_terrain,
            s.tris_drawn,
            s.draws_orig,
            s.draws_issued,
            s.planes[0],
            s.planes[1],
            s.planes[2],
            s.planes[3],
            s.planes[4],
            s.planes[5],
            s.probes,
            s.unverified_probes,
            cull.as_micros(),
            bins,
        );
        if let Some(o) = self.output() {
            let _ = writeln!(o.frames, "{row}");
        }
        self.frame += 1;
    }

    fn collect(&mut self) {
        let mut i = 0;
        while i < self.pending.len() {
            let status = self.pending[i].cmd.status();
            let age = self.frame.saturating_sub(self.pending[i].frame);
            if status == MTLCommandBufferStatus::Completed {
                let p = self.pending.swap_remove(i);
                self.verify(&p);
                self.free.push(p.buf);
            } else if status == MTLCommandBufferStatus::Error || age > MAX_AGE {
                // Never reuse a buffer whose command buffer did not complete.
                let p = self.pending.swap_remove(i);
                self.totals.unverified_frames += 1;
                self.totals.probes_unverified += p.probes.len() as u64;
                let why = if status == MTLCommandBufferStatus::Error { "error" } else { "timeout" };
                self.ledger(p.frame, p.probes.len() as u64, why, 0);
            } else {
                i += 1;
            }
        }
    }

    fn verify(&mut self, p: &Pending) {
        let n = p.probes.len().min(p.buf.length() as usize / 8);
        // SAFETY: the command buffer completed; shared storage, 8-byte counters.
        let counts = unsafe { std::slice::from_raw_parts(p.buf.contents().cast::<u64>(), n) };
        let mut rows = String::new();
        let mut bad = Vec::new();
        for (probe, &samples) in p.probes.iter().zip(counts) {
            self.totals.probes_checked += 1;
            let reason = match probe.reason {
                Reason::Plane(k) => format!("plane{k}"),
                Reason::Terrain => "terrain".into(),
            };
            match probe.reason {
                // Terrain is drawn after the city: draw-time samples are
                // expected and only recorded. Pixel comparison decides.
                Reason::Terrain => self.totals.terrain_samples += samples,
                Reason::Plane(_) if samples > 0 => bad.push((*probe, samples)),
                Reason::Plane(_) => {}
            }
            rows.push_str(&format!(
                "{},{},{},{},{},{}\n",
                p.frame, probe.page, probe.tile, reason, probe.tris, samples
            ));
        }
        self.totals.verified_frames += 1;
        let read = p.probes.len().min(counts.len()) as u64;
        self.totals.probes_unverified += p.probes.len() as u64 - read;
        let failed = match self.output() {
            Some(o) => o.probes.write_all(rows.as_bytes()).is_err(),
            None => false,
        };
        if failed {
            self.totals.write_errors += 1;
        }
        self.ledger(p.frame, p.probes.len() as u64, "verified", read);
        for (probe, samples) in bad {
            self.totals.misjudged += 1;
            self.poisoned = true;
            let line = format!(
                "OCC05 MISJUDGE frame {} page {} tile {} {:?} tris {} samples {}",
                p.frame, probe.page, probe.tile, probe.reason, probe.tris, samples
            );
            eprintln!("{line}");
            if let Some(o) = self.output() {
                let path = o.dir.join(format!("occ05-MISJUDGE-{}.txt", o.tag));
                if let Ok(mut f) = OpenOptions::new().create(true).append(true).open(path) {
                    let _ = writeln!(f, "{line}");
                }
            }
        }
    }

    /// O05 tail: one ledger row per frame part.
    fn ledger(&mut self, frame: u64, probes: u64, status: &str, rows: u64) {
        let line = format!("{frame},{probes},{status},{rows}\n");
        let failed = match self.output() {
            Some(o) => o.ledger.write_all(line.as_bytes()).is_err(),
            None => false,
        };
        if failed {
            self.totals.write_errors += 1;
        }
    }

    /// O05 tail: close every pending frame before the summary. Completed
    /// buffers are verified in frame order; committed or scheduled ones get a
    /// bounded wait; anything else is unverified with its reason.
    fn drain(&mut self) {
        self.pending.sort_by_key(|p| p.frame);
        self.totals.tail_pending = self.pending.len() as u64;
        let deadline = std::time::Instant::now() + TAIL_WAIT;
        while !self.pending.is_empty() {
            let mut i = 0;
            while i < self.pending.len() {
                let status = self.pending[i].cmd.status();
                let running = matches!(
                    status,
                    MTLCommandBufferStatus::Committed | MTLCommandBufferStatus::Scheduled
                );
                if status == MTLCommandBufferStatus::Completed {
                    let p = self.pending.remove(i);
                    self.verify(&p);
                    self.totals.tail_verified += 1;
                } else if running && std::time::Instant::now() < deadline {
                    i += 1;
                } else {
                    let p = self.pending.remove(i);
                    self.totals.unverified_frames += 1;
                    self.totals.probes_unverified += p.probes.len() as u64;
                    let why = match status {
                        MTLCommandBufferStatus::Error => "error",
                        MTLCommandBufferStatus::NotEnqueued | MTLCommandBufferStatus::Enqueued => "unsubmitted",
                        _ => "tail_timeout",
                    };
                    self.ledger(p.frame, p.probes.len() as u64, why, 0);
                }
            }
            if !self.pending.is_empty() {
                std::thread::sleep(Duration::from_millis(1));
            }
        }
    }

    fn output(&mut self) -> Option<&mut Output> {
        if self.out.is_none() {
            let dir = self.out_dir.take()?;
            let tag = format!(
                "{}-{}",
                std::process::id(),
                std::time::SystemTime::now()
                    .duration_since(std::time::UNIX_EPOCH)
                    .map_or(0, |d| d.as_millis())
            );
            let open = |name: &str, header: &str| -> Option<BufWriter<File>> {
                let path = dir.join(format!("occ05-{name}-{tag}.csv"));
                match OpenOptions::new().write(true).create_new(true).open(&path) {
                    Ok(f) => {
                        let mut w = BufWriter::with_capacity(1 << 16, f);
                        let _ = writeln!(w, "{header}");
                        Some(w)
                    }
                    Err(e) => {
                        eprintln!("OCC05 cannot create {path:?}: {e}; output disabled");
                        None
                    }
                }
            };
            let frames = open(
                "frames",
                "frame,mode,terrain,poisoned,tiles_orig,unknown,cand_frustum,cand_terrain,skipped,\
                 tris_orig,tris_frustum,tris_terrain,tris_drawn,draws_orig,draws_issued,\
                 plane_left,plane_right,plane_bottom,plane_top,plane_near,plane_far,\
                 probes,unverified_probes,cull_us,horizon_bins",
            )?;
            let probes = open("probes", "frame,page,tile,reason,tris,samples")?;
            let ledger = open("ledger", "frame,probes,status,rows")?;
            self.out = Some(Output { dir, tag, frames, probes, ledger });
        }
        self.out.as_mut()
    }
}

impl Drop for State {
    fn drop(&mut self) {
        if self.mode == Mode::Off {
            return;
        }
        // O05 tail: no frame leaves the process unaccounted.
        self.drain();
        let mut flush_errors = 0u64;
        if let Some(o) = self.out.as_mut() {
            for w in [&mut o.frames, &mut o.probes, &mut o.ledger] {
                flush_errors += u64::from(w.flush().is_err());
            }
        }
        self.totals.write_errors += flush_errors;
        let t = &self.totals;
        let closed = t.probes_checked + t.probes_unverified == t.registered
            && t.verified_frames + t.unverified_frames == t.frames_probed + t.overflow_frames;
        let line = format!(
            "OCC05 summary mode {:?} terrain {:?} frames {} verified {} unverified {} probes {} \
             misjudged {} terrain_samples {} skipped_tiles {} skipped_tris {} poisoned {} \
             registered {} checked_probes {} unverified_probes {} frames_probed {} overflow_frames {} \
             tail_pending {} tail_verified {} write_errors {} ledger {}",
            self.mode,
            self.terrain,
            t.frames,
            t.verified_frames,
            t.unverified_frames,
            t.probes_checked,
            t.misjudged,
            t.terrain_samples,
            t.skipped,
            t.tris_skipped,
            self.poisoned,
            t.registered,
            t.probes_checked,
            t.probes_unverified,
            t.frames_probed,
            t.overflow_frames,
            t.tail_pending,
            t.tail_verified,
            t.write_errors,
            if closed { "closed" } else { "OPEN" }
        );
        eprintln!("{line}");
        if let Some(o) = self.out.as_mut() {
            let _ = std::fs::write(o.dir.join(format!("occ05-summary-{}.txt", o.tag)), line + "\n");
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tile(id: usize, center: Vec3, radius: f32, far: Range<u32>) -> Tile {
        Tile { center, radius, reach: f32::INFINITY, id, far }
    }
    fn vertex(p: [f32; 3], part: f32) -> Vertex {
        Vertex { p, n: [0., 1., 0.], paint: [0.; 4], part }
    }
    fn cube(lo: Vec3, hi: Vec3, part: f32) -> (Vec<Vertex>, Vec<u32>) {
        let v = (0..8)
            .map(|k| {
                let p = Vec3::new(
                    if k & 1 == 0 { lo.x } else { hi.x },
                    if k & 2 == 0 { lo.y } else { hi.y },
                    if k & 4 == 0 { lo.z } else { hi.z },
                );
                vertex(p.to_array(), part)
            })
            .collect();
        (v, vec![0, 1, 2, 1, 3, 2, 4, 5, 6, 5, 7, 6])
    }
    fn camera() -> (Mat4, [Vec4; 6]) {
        // Eye 300 m above the pose origin looking along -z, horizontal.
        let view = Mat4::look_at_rh(Vec3::new(0., 300., 0.), Vec3::new(0., 300., -1.), Vec3::Y);
        let vp = Mat4::perspective_infinite_reverse_rh(54f32.to_radians(), 1.42, 0.5) * view;
        let m = vp.transpose();
        let w = m.w_axis;
        let sides = [w + m.x_axis, w - m.x_axis, w + m.y_axis, w - m.y_axis]
            .map(|p| p / p.truncate().length().max(1e-5));
        let [n, f] = depth_planes(vp);
        (vp, [sides[0], sides[1], sides[2], sides[3], n, f])
    }
    fn clip_inside(vp: Mat4, p: Vec3) -> bool {
        let c = vp * p.extend(1.);
        c.w > 0. && c.x.abs() <= c.w && c.y.abs() <= c.w && c.z >= 0. && c.z <= c.w
    }

    #[test]
    fn config_unknown_values_fall_back_to_off() {
        let c = Config::from_env(|k| (k == "SKYARC_OCC05").then(|| "maybe".into()));
        assert_eq!(c.mode, Mode::Off);
        let c = Config::from_env(|k| match k {
            "SKYARC_OCC05" => Some("skip".into()),
            "SKYARC_OCC05_TERRAIN" => Some("bogus".into()),
            _ => None,
        });
        assert_eq!((c.mode, c.terrain), (Mode::Skip, Tier::Off));
        let c = Config::from_env(|k| (k == "SKYARC_OCC05_TERRAIN").then(|| "skip".into()));
        assert_eq!((c.mode, c.terrain), (Mode::Off, Tier::Off), "terrain needs a mode");
    }

    #[test]
    fn displaced_or_broken_tiles_have_unknown_bounds() {
        let (v, i) = cube(Vec3::ZERO, Vec3::ONE, 3.);
        let t = [tile(0, Vec3::ZERO, 2., 0..12)];
        assert!(boxes_for(&v, &i, &t, false)[0][0] == 0.);
        for part in [4., 6., 10., 57., 70., 83., 87., 88., 2., 91.] {
            let (v, i) = cube(Vec3::ZERO, Vec3::ONE, part);
            assert!(boxes_for(&v, &i, &t, false)[0][0].is_nan(), "part {part}");
        }
        // A facade page always unpacks to 3.5, whatever the stored part.
        let (v, i) = cube(Vec3::ZERO, Vec3::ONE, 3.5);
        assert!(!boxes_for(&v, &i, &t, true)[0][0].is_nan());
        // Out-of-range index or range, empty range, NaN position.
        assert!(boxes_for(&v, &[0, 1, 99], &[tile(0, Vec3::ZERO, 2., 0..3)], false)[0][0].is_nan());
        assert!(boxes_for(&v, &i, &[tile(0, Vec3::ZERO, 2., 0..13)], false)[0][0].is_nan());
        assert!(boxes_for(&v, &i, &[tile(0, Vec3::ZERO, 2., 3..3)], false)[0][0].is_nan());
        let mut w = v.clone();
        w[0].p[1] = f32::NAN;
        assert!(boxes_for(&w, &i, &t, false)[0][0].is_nan());
        // Class byte 127 unpacks to 3.5 in the shader.
        assert_eq!(shader_part(&vertex([0.; 3], 127.), false), 3.5);
        assert_eq!(shader_part(&vertex([0.; 3], 88.7), false), 88.);
    }

    #[test]
    fn sphere_passes_but_box_is_outside() {
        let (vp, planes) = camera();
        // A wide, flat block 400 m ahead, 220 m below the bottom frustum
        // edge. Its 1 km bounding sphere still touches the frustum.
        let lo = Vec3::new(-50., -400., -450.);
        let hi = Vec3::new(50., -380., -350.);
        let center = (lo + hi) * 0.5;
        let r = 1000.;
        assert!(planes[..4].iter().all(|p| p.dot(center.extend(1.)) >= -r));
        let b = [lo.x, lo.y, lo.z, hi.x, hi.y, hi.z];
        let v = classify(&b, Vec3::ZERO, &planes, None);
        assert!(matches!(v, Verdict::Reject(Reason::Plane(_))), "{v:?}");
        for k in 0..8 {
            let p = Vec3::new(
                if k & 1 == 0 { lo.x } else { hi.x },
                if k & 2 == 0 { lo.y } else { hi.y },
                if k & 4 == 0 { lo.z } else { hi.z },
            );
            assert!(!clip_inside(vp, p));
        }
    }

    #[test]
    fn counterexamples_are_kept() {
        let (_, planes) = camera();
        // Straddles the bottom plane by 1 m.
        let b = [-50., -10., -450., 50., 300. - 450. * (27f32.to_radians().tan()) + 1., -350.];
        assert_eq!(classify(&b, Vec3::ZERO, &planes, None), Verdict::Keep);
        // Behind the camera but huge: every side plane passes, only near rejects.
        let b = [-5000., -100., 10., 5000., 900., 2000.];
        assert_eq!(classify(&b, Vec3::ZERO, &planes, None), Verdict::Reject(Reason::Plane(4)));
        // Contains the eye.
        let b = [-10., 290., -10., 10., 310., 10.];
        assert_eq!(classify(&b, Vec3::ZERO, &planes, None), Verdict::Keep);
        // Inside the margin is kept.
        let mut p = planes;
        p[0] = Vec4::new(1., 0., 0., 0.);
        let b = [-0.4, 0., 0., -0.1, 1., 1.];
        assert_ne!(classify(&b, Vec3::ZERO, &p, None), Verdict::Reject(Reason::Plane(0)));
        // Non-finite planes never reject; non-finite bounds are unknown.
        p = [Vec4::splat(f32::NAN); 6];
        assert_eq!(classify(&[0., 0., 0., 1., 1., 1.], Vec3::ZERO, &p, None), Verdict::Keep);
        assert_eq!(classify(&UNKNOWN, Vec3::ZERO, &planes, None), Verdict::Unknown);
    }

    #[test]
    fn origin_shift_matches_scene_frame() {
        // Scene compares tile.center - s.p with planes(v.vp).
        let (_, planes) = camera();
        let origin = Vec3::new(24_000., 0., -17_000.);
        let b = [-50. + origin.x, -400., -450. + origin.z, 50. + origin.x, -380., -350. + origin.z];
        assert!(matches!(classify(&b, origin, &planes, None), Verdict::Reject(_)));
        let b = [-50. + origin.x, 250., -450. + origin.z, 50. + origin.x, 350., -350. + origin.z];
        assert_eq!(classify(&b, origin, &planes, None), Verdict::Keep);
    }

    fn ridge(lo: Vec2, hi: Vec2) -> f32 {
        // Terrain bound: 200 m high ridge for 900 <= x <= 1100, else unknown.
        if lo.x >= 900. && hi.x <= 1100. {
            200.
        } else {
            f32::NEG_INFINITY
        }
    }

    #[test]
    fn terrain_hides_only_with_proof() {
        let low = |a: Vec2, b: Vec2| ridge(a, b);
        let eye = Vec3::new(0., 100., 0.);
        let mut h = Horizon::new(eye, 20_000., &low).unwrap();
        // City block behind the ridge, below the sightline over it.
        assert!(h.hides(Vec3::new(1500., 0., -20.), Vec3::new(1600., 120., 20.)));
        // Taller than the sightline over the ridge: kept.
        assert!(!h.hides(Vec3::new(1500., 0., -20.), Vec3::new(1600., 400., 20.)));
        // In front of the ridge: kept.
        assert!(!h.hides(Vec3::new(500., 0., -20.), Vec3::new(600., 50., 20.)));
        // Wider than the proved azimuths: kept.
        assert!(!h.hides(Vec3::new(1500., 0., -2000.), Vec3::new(1600., 50., 2000.)));
        // Eye above the ridge: kept.
        let eye = Vec3::new(0., 400., 0.);
        let mut h = Horizon::new(eye, 20_000., &low).unwrap();
        assert!(!h.hides(Vec3::new(1500., 0., -20.), Vec3::new(1600., 120., 20.)));
        // Ridge beyond the drawn terrain range: kept.
        let eye = Vec3::new(0., 100., 0.);
        let mut h = Horizon::new(eye, 800., &low).unwrap();
        assert!(!h.hides(Vec3::new(1500., 0., -20.), Vec3::new(1600., 120., 20.)));
        // Eye inside the footprint, or unknown terrain: kept.
        let unknown = |_: Vec2, _: Vec2| f32::NEG_INFINITY;
        let mut h = Horizon::new(eye, 20_000., &unknown).unwrap();
        assert!(!h.hides(Vec3::new(1500., 0., -20.), Vec3::new(1600., 120., 20.)));
        let mut h = Horizon::new(eye, 20_000., &low).unwrap();
        assert!(!h.hides(Vec3::new(-10., 0., -10.), Vec3::new(10., 10., 10.)));
    }

    #[test]
    fn terrain_proof_holds_on_sampled_segments() {
        // Brute force: for each box the profile accepts, every sampled
        // eye-to-P segment dips below the bound before P.
        let low = |a: Vec2, b: Vec2| ridge(a, b);
        let eye = Vec3::new(0., 100., 0.);
        let mut h = Horizon::new(eye, 20_000., &low).unwrap();
        let mut proved = 0;
        for x in [1150., 1400., 2500.] {
            for top in [60., 120., 160., 190.] {
                for z in [-60., 0., 60.] {
                    let lo = Vec3::new(x, 0., z - 20.);
                    let hi = Vec3::new(x + 80., top, z + 20.);
                    if !h.hides(lo, hi) {
                        continue;
                    }
                    proved += 1;
                    for k in 0..27 {
                        let f = |j: usize, a: f32, b: f32| a + (b - a) * (j as f32 / 2.);
                        let p = Vec3::new(f(k % 3, lo.x, hi.x), f(k / 3 % 3, lo.y, hi.y), f(k / 9, lo.z, hi.z));
                        let blocked = (1..2000).any(|i| {
                            let q = eye + (p - eye) * (i as f32 / 2000.);
                            q.x >= 900. && q.x <= 1100. && q.y < 200. - RISE
                        });
                        assert!(blocked, "box {lo} {hi} point {p}");
                    }
                }
            }
        }
        assert!(proved > 0);
    }

    fn run(tiles: &[Tile], keep: impl Fn(&Tile) -> bool, verdicts: &[Verdict], p: Policy) -> (Vec<Cmd>, Stats) {
        let mut cmds = Vec::new();
        let mut st = Stats::default();
        plan_page(tiles, keep, |i, _| verdicts[i], p, &mut cmds, &mut st);
        (cmds, st)
    }
    fn reference_subset(tiles: &[Tile], keep: impl Fn(&Tile) -> bool) -> Vec<Range<u32>> {
        // Verbatim logic of scene::subset, recording instead of drawing.
        let mut out = Vec::new();
        let mut ix: Range<u32> = 0..0;
        for t in tiles.iter().filter(|t| keep(t)) {
            if ix.end != t.far.start {
                if !ix.is_empty() {
                    out.push(ix.clone());
                }
                ix = t.far.clone()
            } else {
                ix.end = t.far.end;
            }
        }
        if !ix.is_empty() {
            out.push(ix);
        }
        out
    }
    fn triangles(cmds: &[Cmd]) -> Vec<u32> {
        cmds.iter()
            .flat_map(|c| match c {
                Cmd::Draw(r) | Cmd::Probe { range: r, .. } => r.clone().step_by(3),
            })
            .collect()
    }

    #[test]
    fn planning_preserves_order_and_counts_commands() {
        let tiles: Vec<Tile> = (0..8u32).map(|k| tile(k as usize, Vec3::ZERO, 1., k * 30..k * 30 + 30)).collect();
        let keep = |t: &Tile| t.id != 5;
        let off = Policy { mode: Mode::Skip, terrain: Tier::Off, poisoned: true };
        let all_keep = vec![Verdict::Keep; 8];
        let (cmds, st) = run(&tiles, keep, &all_keep, off);
        let want: Vec<Cmd> = reference_subset(&tiles, keep).into_iter().map(Cmd::Draw).collect();
        assert_eq!(cmds, want);
        assert_eq!(st.draws_orig, want.len() as u64);

        let mut v = all_keep.clone();
        v[2] = Verdict::Reject(Reason::Plane(3));
        v[6] = Verdict::Reject(Reason::Terrain);
        v[7] = Verdict::Unknown;
        // Observe: identical triangle sequence, candidates isolated.
        let obs = Policy { mode: Mode::Observe, terrain: Tier::Observe, poisoned: false };
        let (cmds, st) = run(&tiles, keep, &v, obs);
        assert_eq!(triangles(&cmds), triangles(&want));
        assert_eq!(st.cand_frustum, 1);
        assert_eq!(st.cand_terrain, 1);
        assert_eq!(st.unknown, 1);
        assert_eq!(cmds.iter().filter(|c| matches!(c, Cmd::Probe { .. })).count(), 2);
        // Skip without terrain skip: tile 2 omitted, 6 drawn.
        let skip = Policy { mode: Mode::Skip, terrain: Tier::Observe, poisoned: false };
        let (cmds, st) = run(&tiles, keep, &v, skip);
        let expect: Vec<u32> = triangles(&want).into_iter().filter(|&i| !(60..90).contains(&i)).collect();
        assert_eq!(triangles(&cmds), expect);
        assert_eq!(st.skipped, 1);
        assert_eq!(st.tris_drawn, st.tris_orig - 10);
        // Terrain skip omits 6 as well; poisoned skips nothing.
        let (cmds, _) = run(&tiles, keep, &v, Policy { terrain: Tier::Skip, ..skip });
        assert!(triangles(&cmds).iter().all(|&i| !(60..90).contains(&i) && !(180..210).contains(&i)));
        let (cmds, _) = run(&tiles, keep, &v, Policy { poisoned: true, ..skip });
        assert_eq!(triangles(&cmds), triangles(&want));
    }
}
