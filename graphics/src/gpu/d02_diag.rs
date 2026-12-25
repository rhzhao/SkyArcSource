//! SKY259_D02_DIAG4: what the sea hides on one frame, read back from the GPU.
//! Diagnosis only, never part of a timing. Off unless the variable is set.
//!
//! Nothing here is sampled or projected on the CPU:
//! - Submitted triangles come from the index ranges the coast pass really drew.
//!   Each index triangle has a class and a tile, so a lost, doubled or partial
//!   tile shows, whatever `d02` believes it did.
//! - Pixels come from extra passes with the vertex entries, buffers, uniforms
//!   and size of the frame. A blend constant writes class and tile per draw.
//!
//! Extra passes, one sample per pixel, without aircraft, city and trees:
//!   A  original terrain, then the sea. Who is in front before and after.
//!   B  the submitted ranges, then the sea. Its depth must equal A bit for bit.
//!   H  as A, but no near page is resident: the far mesh stands in everywhere.
//!      The guards near the eye have something to protect only here.
//! What is left out can only hide more. A hole found here may be behind a
//! house, a hole that is not found cannot be there at this sampling.
//!
//! One `draw_scene` per submission. The result is read at the next frame or
//! when the renderer is dropped.
use super::{attachment, d02, stream, view, w, Geometry, Mesh, DEPTH};
use crate::world::{SIDE, SPAN};
use glam::{Mat4, Vec3, Vec4};
use std::{
    cell::{Cell, RefCell},
    fmt::Write as _,
    fs,
    io::Write as _,
    ops::Range,
    path::{Path, PathBuf},
    sync::atomic::{AtomicU32, Ordering},
};
use wgpu::util::DeviceExt;

// Classes. The same three again, plus 3, for faces of 45 degrees and more.
const DEEP: usize = 0;
const TROUGH: usize = 1;
const SHORE: usize = 2;
const STEEP: usize = 3;
const DRY: usize = 6;
const CLASSES: usize = 7;
/// A triangle without area, as `SKY259_D02=flat` submits them.
const FLAT: u8 = 7;
const NAMES: [&str; CLASSES] =
    ["deep", "trough", "shore", "deep steep", "trough steep", "shore steep", "dry"];
const COS_STEEP: f32 = std::f32::consts::FRAC_1_SQRT_2;
// Other surfaces in the picture.
const PAGE: u8 = 16;
const SEA: u8 = 17;
const EMPTY: u8 = 255;

// Why a tile has its sea bed, or not.
const CUT: usize = 0;
const TRACKED: usize = 1;
const EYE: usize = 2;
const NEAR: usize = 3;
const GRID: usize = 4;
const FOG: usize = 5;
/// The filter ran and no guard applies: not worth a split, or a control form.
const SMALL: usize = 6;
/// No guard applies, but the filter did not run on this frame.
const OFF: usize = 7;
const BACKDROP: usize = 8;
const BROKEN: usize = 9;
const ROWS: usize = 10;
const REASONS: [&str; ROWS] =
    ["cut", "tracked", "eye", "near", "grid", "fog", "small", "off", "backdrop", "broken"];

// The bounds of d02.rs and of the waves, written out again on purpose. A slip
// there must not repeat itself here.
const TROUGH_Y: f32 = -2.68;
const CREST_Y: f32 = 3.34;
const EYE_Y: f32 = 12.;
const SEA_HALF: f32 = 35_915.;

type Table = [[u32; CLASSES]; ROWS];

fn class(p: [Vec3; 3], level: f32) -> usize {
    let y = p.map(|p| p.y);
    let wet = if y.iter().all(|&y| y < level) {
        DEEP
    } else if y.iter().all(|&y| y < 0.) {
        TROUGH
    } else if y.iter().any(|&y| y < 0.) {
        SHORE
    } else {
        return DRY;
    };
    let n = (p[1] - p[0]).cross(p[2] - p[0]);
    wet + if n.y.abs() <= COS_STEEP * n.length() { STEEP } else { 0 }
}

/// Class and tile of a pixel, as four exact bytes.
fn code(class: u8, slot: usize) -> [u8; 4] {
    [class, slot as u8, (slot >> 8) as u8, 255]
}
fn constant(code: [u8; 4]) -> w::Color {
    let [r, g, b, a] = code.map(|v| f64::from(v) / 255.);
    w::Color { r, g, b, a }
}

/// `8`, `8,20` or `8+9`: frame 8 and every ninth after it.
fn frames(text: &str) -> Option<Vec<(u32, u32)>> {
    text.split(',')
        .map(|part| match part.split_once('+') {
            Some((first, step)) => {
                Some((first.parse().ok()?, step.parse::<u32>().ok().filter(|&s| s > 0)?))
            }
            None => Some((part.parse().ok()?, 0)),
        })
        .collect()
}
fn selected(list: &[(u32, u32)], frame: u32) -> bool {
    list.iter().any(|&(first, step)| {
        frame == first || (step > 0 && frame > first && (frame - first) % step == 0)
    })
}

/// Deliberate errors. Each must turn a check to FAIL.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Fault {
    None,
    /// The sea is missing from the extra passes.
    Dry,
    /// The longest submitted land range is lost.
    Lost,
    /// Classes use a level 2 m too high, so filtered tiles look half filtered.
    Level,
}

struct Options {
    frames: Vec<(u32, u32)>,
    fault: Fault,
    cutoff: Option<f32>,
    out: PathBuf,
}
impl Options {
    fn from_env() -> Result<Option<Self>, String> {
        let Some(list) = std::env::var_os("SKY259_D02_DIAG4") else { return Ok(None) };
        let list = list.to_str().and_then(frames).ok_or("frames: use 8, 8,20 or 8+9")?;
        let fault = match std::env::var("SKY259_D02_DIAG4_FAULT").as_deref() {
            Err(_) => Fault::None,
            Ok("dry") => Fault::Dry,
            Ok("lost") => Fault::Lost,
            Ok("level") => Fault::Level,
            Ok(other) => return Err(format!("unknown fault {other}")),
        };
        let cutoff = match std::env::var("SKY259_D02_DIAG4_CUTOFF") {
            Err(_) => None,
            Ok(v) => Some(v.parse::<f32>().ok().filter(|v| *v > 0.).ok_or("cutoff in metres")?),
        };
        let out = std::env::var_os("SKY259_D02_DIAG4_OUT")
            .or_else(|| std::env::var_os("S259_OUT"))
            .ok_or("set SKY259_D02_DIAG4_OUT")?;
        Ok(Some(Self { frames: list, fault, cutoff, out: out.into() }))
    }
}

/// Collected from the mesh before its upload, after `d02` added its lists.
/// Slots number the far tiles first, then the scenery of the land buffer.
struct Survey {
    /// The original triangles of each slot, sorted by class.
    indices: Vec<u32>,
    lists: Vec<[Range<u32>; CLASSES]>,
    /// For each triangle of the real index buffer.
    class: Vec<u8>,
    owner: Vec<u16>,
    shapes: Vec<(Vec3, f32)>,
    tiles: usize,
}
impl Survey {
    fn build(m: &Mesh, level: f32) -> Self {
        let slots = m.tiles.len() + m.scenery.len();
        assert!(slots < usize::from(u16::MAX));
        let mut s = Self {
            indices: Vec::with_capacity(m.indices.len()),
            lists: Vec::with_capacity(slots),
            class: vec![DRY as u8; m.indices.len() / 3],
            owner: vec![u16::MAX; m.indices.len() / 3],
            shapes: m.tiles.iter().chain(&m.scenery).map(|t| (t.center, t.radius)).collect(),
            tiles: m.tiles.len(),
        };
        let face = |i: usize| [m.indices[i], m.indices[i + 1], m.indices[i + 2]];
        let points = |f: [u32; 3]| f.map(|v| Vec3::from(m.vertices[v as usize].p));
        let flat = |f: [u32; 3]| f[0] == f[1] || f[1] == f[2] || f[2] == f[0];
        let mut end = 0;
        for (k, t) in m.tiles.iter().chain(&m.scenery).enumerate() {
            let far = t.far.start as usize..t.far.end as usize;
            assert!(far.start % 3 == 0 && far.end % 3 == 0, "tile {k} splits a triangle");
            end = end.max(far.end);
            let mut parts: [Vec<u32>; CLASSES] = Default::default();
            for i in far.step_by(3) {
                let f = face(i);
                s.owner[i / 3] = k as u16;
                if flat(f) {
                    s.class[i / 3] = FLAT;
                    continue;
                }
                let c = class(points(f), level);
                s.class[i / 3] = c as u8;
                parts[c].extend(f);
            }
            s.lists.push(parts.map(|part| {
                let start = s.indices.len() as u32;
                s.indices.extend(part);
                start..s.indices.len() as u32
            }));
        }
        // Lists added by d02. Neighbours share vertices, so the tile of a
        // triangle is the one that contains its centroid.
        let mut slot = vec![u16::MAX; SIDE * SIDE];
        for (k, t) in m.tiles.iter().enumerate() {
            slot[t.id] = k as u16;
        }
        for i in (end..m.indices.len() / 3 * 3).step_by(3) {
            let f = face(i);
            if flat(f) {
                s.class[i / 3] = FLAT;
                continue;
            }
            let p = points(f);
            s.class[i / 3] = class(p, level) as u8;
            s.owner[i / 3] = tile_id((p[0] + p[1] + p[2]) / 3.).map_or(u16::MAX, |id| slot[id]);
        }
        s
    }
    fn count(&self, k: usize) -> [u32; CLASSES] {
        self.lists[k].clone().map(|r| r.len() as u32 / 3)
    }
    fn ledger(&self, ranges: &[Range<u32>]) -> Ledger {
        let mut l = Ledger { sent: vec![[0; CLASSES]; self.lists.len()], flat: 0, stray: 0 };
        for r in ranges {
            if r.start % 3 != 0 || r.end % 3 != 0 || r.end as usize > self.class.len() * 3 {
                l.stray += 1;
                continue;
            }
            for i in r.start as usize / 3..r.end as usize / 3 {
                match (self.class[i], self.owner[i]) {
                    (FLAT, _) => l.flat += 1,
                    (_, u16::MAX) => l.stray += 1,
                    (c, k) => l.sent[usize::from(k)][usize::from(c)] += 1,
                }
            }
        }
        l
    }
}
fn tile_id(p: Vec3) -> Option<usize> {
    let (i, j) = (((p.x + SPAN) / 1024.).floor(), ((p.z + SPAN) / 1024.).floor());
    let inside = |v: f32| (0. ..SIDE as f32).contains(&v);
    (inside(i) && inside(j)).then_some(j as usize * SIDE + i as usize)
}

/// Triangles that reached the coast pass.
struct Ledger {
    sent: Vec<[u32; CLASSES]>,
    flat: u32,
    /// Triangles that belong to no tile, and ranges that split one.
    stray: u32,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum State {
    Whole,
    Cut,
    Broken,
}
/// A tile may lose its whole sea bed and nothing else.
fn state(original: [u32; CLASSES], sent: [u32; CLASSES], drawn: bool) -> State {
    if !drawn {
        return if sent == [0; CLASSES] { State::Whole } else { State::Broken };
    }
    let mut dry = original;
    dry[DEEP] = 0;
    dry[DEEP + STEEP] = 0;
    if sent == original {
        State::Whole
    } else if sent == dry {
        State::Cut
    } else {
        State::Broken
    }
}

/// The frame as `draw_scene` saw it.
pub(super) struct Scene<'a> {
    pub(super) groups: [&'a w::BindGroup; 2],
    pub(super) land: &'a Geometry,
    pub(super) grid: &'a w::Buffer,
    /// Near pages of this frame with their tile id.
    pub(super) near: Vec<(usize, &'a Geometry)>,
    /// Far tiles in the frustum, and those whose far mesh was accepted.
    pub(super) seen: Vec<bool>,
    pub(super) drawn: Vec<bool>,
    pub(super) backdrop: Vec<bool>,
    /// Eye relative to `origin`, as in `vp`.
    pub(super) local: Vec3,
    pub(super) origin: Vec3,
    pub(super) focus: Vec3,
    pub(super) vp: Mat4,
    pub(super) cutoff: f32,
    pub(super) tracked: bool,
    pub(super) filter: bool,
}

fn guard(eye: Vec3, focus: Vec3, cutoff: f32, tracked: bool, (center, radius): (Vec3, f32)) -> Option<usize> {
    let d = (center - eye).abs();
    if tracked {
        Some(TRACKED)
    } else if !eye.is_finite() || !focus.is_finite() || eye.y < EYE_Y {
        Some(EYE)
    } else if !((center - focus).length_squared() >= stream::DETAIL * stream::DETAIL) {
        Some(NEAR)
    } else if !(d.x.max(d.z) + 512. <= SEA_HALF - 16.) {
        Some(GRID)
    } else if !(d.length() + radius <= cutoff) {
        Some(FOG)
    } else {
        None
    }
}

struct Lens {
    inv: Mat4,
    eye: Vec3,
    origin: Vec3,
    near: f32,
    cutoff: f32,
    size: [u32; 2],
}
impl Lens {
    fn point(&self, i: usize, depth: f32) -> Vec3 {
        let [width, height] = self.size.map(|v| v as f32);
        let (x, y) = ((i as u32 % self.size[0]) as f32, (i as u32 / self.size[0]) as f32);
        let ndc = Vec4::new((x + 0.5) / width * 2. - 1., 1. - (y + 0.5) / height * 2., depth, 1.);
        let p = self.inv * ndc;
        p.truncate() / p.w + self.origin
    }
}

const CAUSES: [&str; 6] = ["under water", "in the swell", "near plane", "grid end", "fog", "unexplained"];
const UNEXPLAINED: usize = 5;
/// A label for a visible deep pixel, from the flat bounds of the waves. It
/// never decides a check. `along` is the distance along the view axis.
fn cause(eye: Vec3, p: Vec3, along: f32, near: f32, cutoff: f32) -> usize {
    if eye.y <= TROUGH_Y {
        return 0;
    }
    if eye.y <= CREST_Y {
        return 1;
    }
    let fall = eye.y - p.y;
    let (first, last) = ((eye.y - CREST_Y) / fall, (eye.y - TROUGH_Y) / fall);
    let d = p - eye;
    if along * first <= near {
        2
    } else if d.x.abs().max(d.z.abs()) * last >= SEA_HALF {
        3
    } else if d.x.hypot(d.z) * last >= cutoff {
        4
    } else {
        UNEXPLAINED
    }
}

struct Layer {
    before: Vec<[u8; 4]>,
    bed: Vec<f32>,
    after: Vec<[u8; 4]>,
    depth: Vec<f32>,
}
struct Picture {
    /// Pixels where the triangle is in front before the sea is drawn.
    front: Table,
    /// Of these, still in front afterwards.
    open: Table,
    /// Pixels whose depth changes with the submitted ranges.
    holes: Table,
    hole_total: u32,
    causes: [u32; CAUSES.len()],
    /// Smallest depth advantage of the sea over a deep triangle, relative.
    gap: f32,
    sea: u32,
    /// Pixels that no pass wrote, or that changed owner without the sea.
    invalid: u32,
    /// First few open deep pixels and holes: x, y, slot, class.
    samples: Vec<[u32; 4]>,
}
fn picture(a: &Layer, submitted: Option<&[f32]>, rows: &[u8], lens: &Lens) -> Picture {
    let mut o = Picture {
        front: [[0; CLASSES]; ROWS],
        open: [[0; CLASSES]; ROWS],
        holes: [[0; CLASSES]; ROWS],
        hole_total: 0,
        causes: [0; CAUSES.len()],
        gap: f32::INFINITY,
        sea: 0,
        invalid: 0,
        samples: vec![],
    };
    for (i, (&was, &is)) in a.before.iter().zip(&a.after).enumerate() {
        let covered = is[0] == SEA;
        o.sea += u32::from(covered);
        if was[3] != 255 || is[3] != 255 || (!covered && is != was) {
            o.invalid += 1;
            continue;
        }
        let hole = submitted.is_some_and(|b| b[i].to_bits() != a.depth[i].to_bits());
        o.hole_total += u32::from(hole);
        let c = usize::from(was[0]);
        let slot = usize::from(was[1]) | usize::from(was[2]) << 8;
        let mut show = hole;
        if c < CLASSES {
            let Some(&row) = rows.get(slot) else {
                o.invalid += 1;
                continue;
            };
            let row = usize::from(row);
            o.front[row][c] += 1;
            o.open[row][c] += u32::from(!covered);
            o.holes[row][c] += u32::from(hole);
            if c == DEEP || c == DEEP + STEEP {
                if covered {
                    o.gap = o.gap.min(a.depth[i] / a.bed[i] - 1.);
                } else {
                    let p = lens.point(i, a.bed[i]);
                    o.causes[cause(lens.eye, p, lens.near / a.bed[i], lens.near, lens.cutoff)] += 1;
                    show = true;
                }
            }
        }
        if show && o.samples.len() < 8 {
            let x = lens.size[0];
            o.samples.push([i as u32 % x, i as u32 / x, slot as u32, c as u32]);
        }
    }
    o
}
fn deep(t: &Table, rows: &[usize]) -> u32 {
    rows.iter().map(|&r| t[r][DEEP] + t[r][DEEP + STEEP]).sum()
}

struct Report {
    ledger: Ledger,
    /// Row of each slot in A and in H.
    rows: Vec<u8>,
    reasons: Vec<u8>,
    whole: Table,
    sent: Table,
    /// Drawn tiles per row that have a sea bed.
    tiles: [u32; ROWS],
    /// Filtered although a guard applies.
    unsafe_cuts: u32,
    broken: Vec<usize>,
}
impl Report {
    fn new(s: &Survey, scene: &Scene, ranges: &[Range<u32>]) -> Self {
        let mut r = Self {
            ledger: s.ledger(ranges),
            rows: vec![],
            reasons: vec![],
            whole: [[0; CLASSES]; ROWS],
            sent: [[0; CLASSES]; ROWS],
            tiles: [0; ROWS],
            unsafe_cuts: 0,
            broken: vec![],
        };
        let eye = scene.origin + scene.local;
        for (k, &drawn) in scene.drawn.iter().chain(&scene.backdrop).enumerate() {
            let applies = if k < s.tiles {
                guard(eye, scene.focus, scene.cutoff, scene.tracked, s.shapes[k])
            } else {
                Some(BACKDROP)
            };
            let reason = applies.unwrap_or(if scene.filter { SMALL } else { OFF });
            let (whole, sent) = (s.count(k), r.ledger.sent[k]);
            let row = match state(whole, sent, drawn) {
                State::Whole => reason,
                State::Cut => {
                    r.unsafe_cuts += u32::from(applies.is_some());
                    CUT
                }
                State::Broken => {
                    r.broken.push(k);
                    BROKEN
                }
            };
            r.rows.push(row as u8);
            r.reasons.push(reason as u8);
            if drawn || row == BROKEN {
                r.tiles[row] += u32::from(whole[DEEP] + whole[DEEP + STEEP] > 0);
                for c in 0..CLASSES {
                    r.whole[row][c] += whole[c];
                    r.sent[row][c] += sent[c];
                }
            }
        }
        r
    }
}

/// PASS, FAIL, or VOID when the frame had nothing to test.
fn verdict(good: bool, tested: bool) -> &'static str {
    match (good, tested) {
        (false, _) => "FAIL",
        (true, true) => "PASS",
        (true, false) => "VOID",
    }
}
fn checks(r: &Report, a: &Picture, h: &Picture) -> [(&'static str, &'static str); 7] {
    let cut = deep(&a.front, &[CUT]);
    let safe = [CUT, SMALL, OFF];
    let all: [usize; ROWS] = std::array::from_fn(|k| k);
    [
        // Every pixel was written, so the passes ran and were submitted.
        ("readback", verdict(a.invalid + h.invalid == 0, true)),
        ("sea", verdict(true, a.sea > 0)),
        // Every tile was sent whole, or whole without its sea bed.
        ("ledger", verdict(r.broken.is_empty() && r.ledger.stray == 0, true)),
        ("guards", verdict(r.unsafe_cuts == 0, r.tiles[CUT] > 0)),
        // No removed triangle would be visible.
        ("open", verdict(deep(&a.open, &[CUT]) == 0, cut > 0)),
        // Same depth with the original and with the submitted ranges.
        ("image", verdict(a.hole_total == 0, deep(&a.front, &all) > 0)),
        // No deep triangle is visible where no guard applies, filtered or not.
        ("proof", verdict(deep(&h.open, &safe) == 0, deep(&h.front, &safe) > 0)),
    ]
}

fn json(table: &mut String, rows: [(&str, &Table); 3]) {
    table.push('[');
    let mut comma = "";
    for row in 0..ROWS {
        for c in 0..CLASSES {
            let v = rows.map(|(_, t)| t[row][c]);
            if v != [0; 3] {
                write!(table, "{comma}{{\"row\":\"{}\",\"class\":\"{}\"", REASONS[row], NAMES[c]).unwrap();
                for ((name, _), v) in rows.iter().zip(v) {
                    write!(table, ",\"{name}\":{v}").unwrap();
                }
                table.push('}');
                comma = ",";
            }
        }
    }
    table.push(']');
}

/// Colours of A. Bright: in front after the sea. Dark: under the sea.
fn colour(was: [u8; 4], covered: bool, hole: bool, rows: &[u8]) -> [u8; 3] {
    if hole {
        return [255, 0, 0];
    }
    let c = usize::from(was[0]);
    let full = if c < CLASSES {
        let row = rows.get(usize::from(was[1]) | usize::from(was[2]) << 8).map_or(BROKEN, |&r| r.into());
        match c % STEEP {
            _ if row == BROKEN => [255, 128, 0],
            _ if c == DRY => [120, 110, 100],
            DEEP if row == CUT => [255, 0, 255],
            DEEP => [0, 255, 255],
            TROUGH => [255, 255, 0],
            _ => [0, 255, 0],
        }
    } else if was[0] == PAGE {
        [90, 90, 90]
    } else {
        [if was[0] == EMPTY { 40 } else { 255 }, 60, 110]
    };
    if covered { full.map(|v: u8| v / 3) } else { full }
}

pub(super) struct Probe {
    options: Options,
    survey: Survey,
}
impl Probe {
    /// Call after `SeaCut::from_env`, before the mesh is uploaded.
    pub(super) fn from_env(m: &Mesh) -> Option<Self> {
        if !cfg!(target_os = "macos") {
            return None;
        }
        let options = match Options::from_env() {
            Ok(options) => options?,
            Err(why) => {
                eprintln!("SKY259_D02_DIAG4 off: {why}");
                return None;
            }
        };
        let level = d02::LEVEL + if options.fault == Fault::Level { 2. } else { 0. };
        eprintln!("SKY259_D02_DIAG4 fault={:?} into {}: do not time", options.fault, options.out.display());
        Some(Self { survey: Survey::build(m, level), options })
    }
    #[allow(clippy::too_many_arguments)]
    pub(super) fn finish(
        self,
        d: &w::Device,
        scene: &w::ShaderModule,
        layout: &w::PipelineLayout,
        survey: &[w::VertexBufferLayout],
        packed: &[w::VertexBufferLayout],
        size: [u32; 2],
    ) -> Diag {
        static RUN: AtomicU32 = AtomicU32::new(0);
        let white = d.create_shader_module(w::ShaderModuleDescriptor {
            label: Some("D02 owner"),
            source: w::ShaderSource::Wgsl(FRAGMENT.into()),
        });
        let put = w::BlendComponent {
            src_factor: w::BlendFactor::Constant,
            dst_factor: w::BlendFactor::Zero,
            operation: w::BlendOperation::Add,
        };
        let pipe = |entry: &str, buffers: &[w::VertexBufferLayout]| {
            d.create_render_pipeline(&w::RenderPipelineDescriptor {
                label: Some("D02 owner"),
                layout: Some(layout),
                vertex: w::VertexState {
                    module: scene,
                    entry_point: Some(entry),
                    buffers,
                    compilation_options: Default::default(),
                },
                fragment: Some(w::FragmentState {
                    module: &white,
                    entry_point: Some("owner"),
                    targets: &[Some(w::ColorTargetState {
                        format: w::TextureFormat::Rgba8Unorm,
                        blend: Some(w::BlendState { color: put, alpha: put }),
                        write_mask: w::ColorWrites::ALL,
                    })],
                    compilation_options: Default::default(),
                }),
                primitive: Default::default(),
                // As `pipe` in gpu.rs for opaque surfaces.
                depth_stencil: Some(w::DepthStencilState {
                    format: DEPTH,
                    depth_write_enabled: true,
                    depth_compare: w::CompareFunction::GreaterEqual,
                    stencil: Default::default(),
                    bias: Default::default(),
                }),
                multisample: Default::default(),
                multiview: None,
                cache: None,
            })
        };
        Diag {
            ridge: pipe("ridge_vs", survey),
            page: pipe("land_vs", packed),
            sea: pipe("sea_vs", &[]),
            sorted: d.create_buffer_init(&w::util::BufferInitDescriptor {
                label: Some("D02 classes"),
                contents: bytemuck::cast_slice(&self.survey.indices),
                usage: w::BufferUsages::INDEX,
            }),
            device: d.clone(),
            survey: self.survey,
            options: self.options,
            size,
            run: RUN.fetch_add(1, Ordering::Relaxed),
            frame: Cell::new(0),
            pending: RefCell::new(None),
        }
    }
}

const FRAGMENT: &str = "@fragment fn owner()->@location(0) vec4f{return vec4f(1.);}";

/// What the coast pass drew on a selected frame.
pub(super) struct Shot {
    frame: u32,
    land: Vec<Range<u32>>,
    sea: Vec<Range<u32>>,
}
impl Shot {
    pub(super) fn land(&mut self, r: &Range<u32>) {
        self.land.push(r.clone());
    }
    pub(super) fn sea(&mut self, r: &Range<u32>) {
        self.sea.push(r.clone());
    }
}

struct Pending {
    frame: u32,
    /// A: owner, depth, owner, depth. H: the same. B: depth.
    buffers: Vec<w::Buffer>,
    stride: u32,
    lens: Lens,
    report: Report,
    filter: bool,
    ranges: usize,
    patches: u32,
    pages: (usize, u32),
}

pub(super) struct Diag {
    device: w::Device,
    survey: Survey,
    options: Options,
    sorted: w::Buffer,
    ridge: w::RenderPipeline,
    page: w::RenderPipeline,
    sea: w::RenderPipeline,
    size: [u32; 2],
    run: u32,
    frame: Cell<u32>,
    pending: RefCell<Option<Pending>>,
}
impl Diag {
    /// Once per `draw_scene`, first. Reads the previous result.
    pub(super) fn begin(&self) -> Option<Shot> {
        self.collect();
        let frame = self.frame.replace(self.frame.get() + 1);
        selected(&self.options.frames, frame).then(|| Shot { frame, land: vec![], sea: vec![] })
    }
    /// Fog distance of the whole frame. The colour of the fog stays.
    pub(super) fn cutoff(&self, cutoff: f32) -> f32 {
        self.options.cutoff.map_or(cutoff, |c| c.min(cutoff))
    }

    /// After the coast pass, into the same command encoder.
    pub(super) fn encode(&self, encoder: &mut w::CommandEncoder, mut shot: Shot, scene: Scene) {
        if self.options.fault == Fault::Lost {
            if let Some(k) = (0..shot.land.len()).max_by_key(|&k| shot.land[k].len()) {
                shot.land.remove(k);
            }
        }
        let owner = attachment(&self.device, self.size, w::TextureFormat::Rgba8Unorm, 1, w::TextureUsages::COPY_SRC);
        let depth = attachment(&self.device, self.size, DEPTH, 1, w::TextureUsages::COPY_SRC);
        let views = [view(&owner), view(&depth)];
        let stride = (self.size[0] * 4).next_multiple_of(w::COPY_BYTES_PER_ROW_ALIGNMENT);
        let mut buffers = Vec::with_capacity(9);
        let mut keep = |encoder: &mut w::CommandEncoder, t: &w::Texture| {
            let buffer = self.device.create_buffer(&w::BufferDescriptor {
                label: Some("D02 readback"),
                size: u64::from(stride) * u64::from(self.size[1]),
                usage: w::BufferUsages::MAP_READ | w::BufferUsages::COPY_DST,
                mapped_at_creation: false,
            });
            encoder.copy_texture_to_buffer(
                t.as_image_copy(),
                w::TexelCopyBufferInfo {
                    buffer: &buffer,
                    layout: w::TexelCopyBufferLayout {
                        offset: 0,
                        bytes_per_row: Some(stride),
                        rows_per_image: None,
                    },
                },
                t.size(),
            );
            buffers.push(buffer);
        };
        for (tiles, pages) in [(&scene.drawn, true), (&scene.seen, false)] {
            {
                let mut p = pass(encoder, &views, true, scene.groups);
                p.set_pipeline(&self.ridge);
                p.set_vertex_buffer(0, scene.land.v.slice(..));
                p.set_index_buffer(self.sorted.slice(..), w::IndexFormat::Uint32);
                // On equal depth the later triangle wins. Deep ones come last,
                // so that a tie counts against the filter.
                for c in [DRY, SHORE + STEEP, SHORE, TROUGH + STEEP, TROUGH, DEEP + STEEP, DEEP] {
                    for (k, _) in tiles.iter().chain(&scene.backdrop).enumerate().filter(|(_, on)| **on) {
                        let ix = self.survey.lists[k][c].clone();
                        if !ix.is_empty() {
                            p.set_blend_constant(constant(code(c as u8, k)));
                            p.draw_indexed(ix, 0, 0..1);
                        }
                    }
                }
                if pages {
                    self.pages(&mut p, &scene);
                }
            }
            keep(encoder, &owner);
            keep(encoder, &depth);
            {
                let mut p = pass(encoder, &views, false, scene.groups);
                self.water(&mut p, &scene, &shot);
            }
            keep(encoder, &owner);
            keep(encoder, &depth);
        }
        {
            let mut p = pass(encoder, &views, true, scene.groups);
            p.set_pipeline(&self.ridge);
            p.set_blend_constant(constant(code(DRY as u8, 0)));
            scene.land.bind(&mut p);
            for ix in &shot.land {
                p.draw_indexed(ix.clone(), 0, 0..1);
            }
            self.pages(&mut p, &scene);
            self.water(&mut p, &scene, &shot);
        }
        keep(encoder, &depth);
        let old = self.pending.replace(Some(Pending {
            frame: shot.frame,
            buffers,
            stride,
            lens: Lens {
                inv: scene.vp.inverse(),
                eye: scene.origin + scene.local,
                origin: scene.origin,
                // Clip z of an infinite reversed projection is the near plane.
                near: (scene.vp * scene.local.extend(1.)).z,
                cutoff: scene.cutoff,
                size: self.size,
            },
            report: Report::new(&self.survey, &scene, &shot.land),
            filter: scene.filter,
            ranges: shot.land.len(),
            patches: shot.sea.iter().map(|r| r.len() as u32 / (24 * 24 * 6)).sum(),
            pages: (scene.near.len(), scene.near.iter().map(|(_, m)| m.cut / 3).sum()),
        }));
        debug_assert!(old.is_none());
    }
    fn pages(&self, p: &mut w::RenderPass, scene: &Scene) {
        p.set_pipeline(&self.page);
        for &(id, m) in &scene.near {
            p.set_blend_constant(constant(code(PAGE, id)));
            m.draw(p, 0..m.cut);
        }
    }
    fn water(&self, p: &mut w::RenderPass, scene: &Scene, shot: &Shot) {
        if self.options.fault == Fault::Dry {
            return;
        }
        p.set_pipeline(&self.sea);
        p.set_blend_constant(constant(code(SEA, 0)));
        p.set_index_buffer(scene.grid.slice(..), w::IndexFormat::Uint32);
        for ix in &shot.sea {
            p.draw_indexed(ix.clone(), 0, 0..1);
        }
    }

    fn collect(&self) {
        let Some(shot) = self.pending.borrow_mut().take() else { return };
        for b in &shot.buffers {
            b.slice(..).map_async(w::MapMode::Read, |r| r.expect("D02 readback"));
        }
        self.device.poll(w::Maintain::Wait);
        let bytes = |i: usize| texels(&shot.buffers[i].slice(..).get_mapped_range(), shot.stride, self.size);
        let floats = |i: usize| bytes(i).into_iter().map(f32::from_ne_bytes).collect::<Vec<_>>();
        let layer = |i: usize| Layer {
            before: bytes(i),
            bed: floats(i + 1),
            after: bytes(i + 2),
            depth: floats(i + 3),
        };
        let (a, h, submitted) = (layer(0), layer(4), floats(8));
        let r = &shot.report;
        let real = picture(&a, Some(&submitted), &r.rows, &shot.lens);
        let bare = picture(&h, None, &r.reasons, &shot.lens);
        let checks = checks(r, &real, &bare);

        let name = format!("d02-diag4-r{}-f{:05}", self.run, shot.frame);
        let mut s = String::new();
        let e = shot.lens.eye;
        let cutoff = if shot.lens.cutoff.is_finite() { shot.lens.cutoff.to_string() } else { "null".into() };
        let gap = |p: &Picture| if p.gap.is_finite() { format!("{:e}", p.gap) } else { "null".into() };
        write!(
            s,
            "{{\"run\":{},\"frame\":{},\"filter\":{},\"fault\":\"{:?}\",\"size\":{:?},\"eye\":[{},{},{}],\"near\":{},\"cutoff\":{cutoff},\
             \"land_ranges\":{},\"sea_patches\":{},\"pages\":{},\"page_triangles\":{},\"flat\":{},\"stray\":{},\"unsafe_cuts\":{},\"invalid\":[{},{}],\
             \"sea_pixels\":{},\"hole_pixels\":{},\"gap\":[{},{}],\"tiles\":{{",
            self.run, shot.frame, shot.filter, self.options.fault, self.size, e.x, e.y, e.z, shot.lens.near,
            shot.ranges, shot.patches, shot.pages.0, shot.pages.1, r.ledger.flat, r.ledger.stray, r.unsafe_cuts,
            real.invalid, bare.invalid, real.sea, real.hole_total, gap(&real), gap(&bare),
        )
        .unwrap();
        for (k, (name, n)) in REASONS.iter().zip(r.tiles).enumerate() {
            write!(s, "{}\"{name}\":{n}", if k > 0 { "," } else { "" }).unwrap();
        }
        s.push_str("},\"triangles\":");
        json(&mut s, [("original", &r.whole), ("submitted", &r.sent), ("holes", &real.holes)]);
        s.push_str(",\"pixels\":");
        json(&mut s, [("front", &real.front), ("open", &real.open), ("holes", &real.holes)]);
        s.push_str(",\"without_pages\":");
        json(&mut s, [("front", &bare.front), ("open", &bare.open), ("holes", &bare.holes)]);
        for (key, p) in [("causes", &real), ("causes_without_pages", &bare)] {
            write!(s, ",\"{key}\":{{").unwrap();
            for (k, (name, n)) in CAUSES.iter().zip(p.causes).enumerate() {
                write!(s, "{}\"{name}\":{n}", if k > 0 { "," } else { "" }).unwrap();
            }
            s.push('}');
        }
        let first = &r.broken[..r.broken.len().min(8)];
        write!(s, ",\"broken\":{},\"broken_slots\":{first:?},\"samples\":{:?},\"samples_without_pages\":{:?},\"checks\":{{",
            r.broken.len(), real.samples, bare.samples).unwrap();
        for (k, (name, v)) in checks.iter().enumerate() {
            write!(s, "{}\"{name}\":\"{v}\"", if k > 0 { "," } else { "" }).unwrap();
        }
        s.push_str("}}\n");
        eprintln!("SKY259_D02_DIAG4 {name} eye {e} {}", checks.map(|(n, v)| format!("{n}={v}")).join(" "));

        fs::create_dir_all(&self.options.out).unwrap();
        fs::OpenOptions::new()
            .create(true)
            .append(true)
            .open(self.options.out.join("d02-diag4.jsonl"))
            .and_then(|mut f| f.write_all(s.as_bytes()))
            .unwrap();
        let rgb: Vec<u8> = (0..a.before.len())
            .flat_map(|i| {
                let hole = submitted[i].to_bits() != a.depth[i].to_bits();
                colour(a.before[i], a.after[i][0] == SEA, hole, &r.rows)
            })
            .collect();
        save(&self.options.out.join(name + ".png"), self.size, &rgb);
    }
}
impl Drop for Diag {
    fn drop(&mut self) {
        if !std::thread::panicking() {
            self.collect();
        }
    }
}

fn pass<'e>(
    encoder: &'e mut w::CommandEncoder,
    [owner, depth]: &[w::TextureView; 2],
    clear: bool,
    groups: [&w::BindGroup; 2],
) -> w::RenderPass<'e> {
    let mut p = encoder.begin_render_pass(&w::RenderPassDescriptor {
        label: Some("D02 owner"),
        color_attachments: &[Some(w::RenderPassColorAttachment {
            view: owner,
            resolve_target: None,
            ops: w::Operations {
                // All ones is EMPTY. Zeros mean the pass never ran.
                load: if clear { w::LoadOp::Clear(w::Color::WHITE) } else { w::LoadOp::Load },
                store: w::StoreOp::Store,
            },
        })],
        depth_stencil_attachment: Some(w::RenderPassDepthStencilAttachment {
            view: depth,
            depth_ops: Some(w::Operations {
                load: if clear { w::LoadOp::Clear(0.) } else { w::LoadOp::Load },
                store: w::StoreOp::Store,
            }),
            stencil_ops: None,
        }),
        timestamp_writes: None,
        occlusion_query_set: None,
    });
    for (i, group) in groups.into_iter().enumerate() {
        p.set_bind_group(i as u32, group, &[]);
    }
    p
}
fn texels(bytes: &[u8], stride: u32, [width, height]: [u32; 2]) -> Vec<[u8; 4]> {
    let mut out = Vec::with_capacity((width * height) as usize);
    for row in bytes.chunks_exact(stride as usize).take(height as usize) {
        out.extend(row[..width as usize * 4].chunks_exact(4).map(|c| [c[0], c[1], c[2], c[3]]));
    }
    out
}
fn save(path: &Path, [width, height]: [u32; 2], rgb: &[u8]) {
    let mut png = png::Encoder::new(fs::File::create(path).unwrap(), width, height);
    png.set_color(png::ColorType::Rgb);
    png.set_depth(png::BitDepth::Eight);
    png.write_header().unwrap().write_image_data(rgb).unwrap();
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::world::{self, Tile, Vertex, NODES};

    const LEVEL: f32 = d02::LEVEL;

    fn tri(y: [f32; 3]) -> [Vec3; 3] {
        [Vec3::new(0., y[0], 0.), Vec3::new(0., y[1], 32.), Vec3::new(32., y[2], 0.)]
    }

    #[test]
    fn classes_split_at_the_level_the_sea_and_45_degrees() {
        for (y, want) in [
            ([-9., -4.01, -5.], DEEP),
            ([-5., -4., -5.], TROUGH),
            ([-1., -0.1, -2.], TROUGH),
            ([0., -2., -3.], SHORE),
            ([0., 0., 0.], DRY),
            ([-90., -20., -90.], DEEP + STEEP),
            ([-40., -1., -1.], TROUGH + STEEP),
            ([-40., 300., -1.], SHORE + STEEP),
            ([5., 300., 1.], DRY),
            ([f32::NAN, -9., -9.], SHORE),
        ] {
            assert_eq!(class(tri(y), LEVEL), want, "{y:?}");
        }
    }

    #[test]
    fn owner_codes_survive_an_8_bit_target() {
        for slot in [0, 1, 255, 256, 1754, 2303] {
            for c in [0, 6, PAGE, SEA] {
                let id = code(c, slot);
                let v = constant(id);
                let stored = [v.r, v.g, v.b, v.a].map(|v| (v as f32 * 255.).round() as u8);
                assert_eq!(stored, id);
                assert_ne!(id, [EMPTY; 4]);
                assert_eq!(usize::from(id[1]) | usize::from(id[2]) << 8, slot);
            }
        }
    }

    #[test]
    fn frame_lists() {
        let hits = |s| (0..30).filter(|&f| selected(&frames(s).unwrap(), f)).collect::<Vec<_>>();
        assert_eq!(hits("8"), [8]);
        assert_eq!(hits("8,3"), [3, 8]);
        assert_eq!(hits("8+9"), [8, 17, 26]);
        for bad in ["", "x", "8+0", "8+", "-1"] {
            assert_eq!(frames(bad), None, "{bad}");
        }
    }

    /// Two neighbouring real tile squares, each with one triangle per height.
    fn mesh() -> Mesh {
        let mut m = Mesh::default();
        for id in 0..2 {
            let x = id as f32 * 1024. - SPAN;
            let start = m.indices.len() as u32;
            for y in [-9., 5., -2., -30.] {
                for p in tri([y, y, y]) {
                    m.indices.push(m.vertices.len() as u32);
                    let p = p + Vec3::new(x + 100., 0., 100. - SPAN);
                    m.vertices.push(Vertex { p: p.into(), n: [0.; 3], paint: [0.; 4], part: 0. });
                }
            }
            let center = Vec3::new(x + 512., 0., 512. - SPAN);
            m.tiles.push(Tile { id, center, radius: 800., reach: 1., far: start..m.indices.len() as u32 });
        }
        m
    }

    #[test]
    fn the_ledger_sees_every_kind_of_wrong_submission() {
        let mut m = mesh();
        // As d02 does for tile 1: the dry and the trough triangle, appended.
        let short: Vec<u32> = m.indices[15..21].to_vec();
        m.indices.extend(short);
        // And one collapsed triangle.
        m.indices.extend([12; 3]);
        let s = Survey::build(&m, LEVEL);
        assert_eq!(s.count(1), [2, 1, 0, 0, 0, 0, 1]);
        let states = |ranges: &[Range<u32>], drawn: bool| {
            let l = s.ledger(ranges);
            ([0, 1].map(|k| state(s.count(k), l.sent[k], drawn)), l.stray, l.flat)
        };
        use State::*;
        assert_eq!(states(&[0..24], true), ([Whole, Whole], 0, 0));
        assert_eq!(states(&[0..12, 24..30], true), ([Whole, Cut], 0, 0));
        assert_eq!(states(&[0..12, 24..33], true), ([Whole, Cut], 0, 1));
        // Lost tile, lost kept triangle, half a sea bed, a tile twice.
        assert_eq!(states(&[0..12], true).0, [Whole, Broken]);
        assert_eq!(states(&[0..12, 24..27], true).0, [Whole, Broken]);
        assert_eq!(states(&[0..12, 24..30, 12..15], true).0, [Whole, Broken]);
        assert_eq!(states(&[0..24, 24..30], true).0, [Whole, Broken]);
        // Drawn although culled, a split triangle, past the buffer.
        assert_eq!(states(&[0..12], false).0, [Broken, Whole]);
        assert_eq!(states(&[0..11, 12..24], true).1, 1);
        assert_eq!(states(&[0..24, 33..36], true).1, 1);
        // The Level fault: the trough triangle now counts as sea bed.
        let high = Survey::build(&m, LEVEL + 2.5);
        let l = high.ledger(&[0..12, 24..30]);
        assert_eq!(state(high.count(1), l.sent[1], true), Broken);
    }

    fn lens() -> Lens {
        let vp = Mat4::perspective_infinite_reverse_rh(1., 1., 0.55);
        Lens {
            inv: vp.inverse(),
            eye: Vec3::Y * 100.,
            origin: Vec3::Y * 100.,
            near: (vp * Vec3::ZERO.extend(1.)).z,
            cutoff: f32::INFINITY,
            size: [3, 2],
        }
    }

    #[test]
    fn pixels_are_covered_open_or_holes() {
        let (bed, dry, sea) = (code(DEEP as u8, 0), code(DRY as u8, 0), code(SEA, 0));
        let mut a = Layer {
            before: vec![bed, bed, dry, [EMPTY; 4], bed, dry],
            bed: vec![1e-4, 1e-4, 2e-4, 0., 1e-4, 1e-4],
            after: vec![sea, sea, dry, sea, sea, sea],
            depth: vec![2e-4, 1.5e-4, 2e-4, 1e-4, 2e-4, 2e-4],
        };
        let same = a.depth.clone();
        let p = picture(&a, Some(&same), &[CUT as u8], &lens());
        assert_eq!((p.invalid, p.sea, p.hole_total), (0, 5, 0));
        assert_eq!((deep(&p.front, &[CUT]), deep(&p.open, &[CUT])), (3, 0));
        assert_eq!((p.front[CUT][DRY], p.open[CUT][DRY]), (2, 1));
        assert!((p.gap - 0.5).abs() < 1e-5);
        // The bed shows at pixel 1, and the submitted ranges leave a hole there.
        a.after[1] = bed;
        a.depth[1] = a.bed[1];
        let mut less = a.depth.clone();
        less[1] = 0.;
        let p = picture(&a, Some(&less), &[CUT as u8], &lens());
        assert_eq!((deep(&p.open, &[CUT]), p.hole_total, p.holes[CUT][DEEP]), (1, 1, 1));
        assert_eq!(p.samples, [[1, 0, 0, 0]]);
        // One bit of depth is a hole. A kept tile gets its own row.
        less[1] = f32::from_bits(a.depth[1].to_bits() + 1);
        assert_eq!(picture(&a, Some(&less), &[EYE as u8], &lens()).holes[EYE][DEEP], 1);
        // Buffers of a frame that was never submitted are zero.
        a.before.fill([0; 4]);
        assert_eq!(picture(&a, None, &[0], &lens()).invalid, 6);
    }

    #[test]
    fn a_visible_bed_gets_a_cause() {
        let far = Vec3::new(0., -50., -9000.);
        let name = |eye_y: f32, p: Vec3, cutoff| CAUSES[cause(Vec3::Y * eye_y, p, -p.z, 0.55, cutoff)];
        let inf = f32::INFINITY;
        assert_eq!(name(-20., far, inf), "under water");
        assert_eq!(name(2., far, inf), "in the swell");
        assert_eq!(name(3.4, Vec3::new(0., -9., -1.), inf), "near plane");
        assert_eq!(name(3000., Vec3::new(0., -50., -40000.), inf), "grid end");
        assert_eq!(name(100., far, 3000.), "fog");
        assert_eq!(name(100., far, inf), "unexplained");
    }

    #[test]
    fn guards_apply_in_the_order_of_the_filter() {
        let tile = |x: f32| (Vec3::new(x, 0., 0.), 800.);
        let high = Vec3::Y * 100.;
        let inf = f32::INFINITY;
        let g = |eye, cutoff, tracked, x| guard(eye, eye, cutoff, tracked, tile(x));
        assert_eq!(g(high, inf, false, 8000.), None);
        assert_eq!(g(high, inf, true, 8000.), Some(TRACKED));
        assert_eq!(g(Vec3::Y * 11.9, inf, false, 8000.), Some(EYE));
        assert_eq!(g(Vec3::NAN, inf, false, 8000.), Some(EYE));
        assert_eq!(g(high, inf, false, 6300.), Some(NEAR));
        assert_eq!(g(high, inf, false, 35_400.), Some(GRID));
        assert_eq!(g(high, 8500., false, 8000.), Some(FOG));
        assert_eq!(g(high, f32::NAN, false, 8000.), Some(FOG));
    }

    #[test]
    fn owner_shader_is_valid() {
        let module = naga::front::wgsl::parse_str(FRAGMENT).unwrap();
        naga::valid::Validator::new(naga::valid::ValidationFlags::all(), naga::valid::Capabilities::empty())
            .validate(&module)
            .unwrap();
    }

    #[test]
    fn real_survey_is_complete_and_each_triangle_finds_its_tile() {
        let (m, _) = world::terrain_for(world::lighting::Bake::Night);
        let s = Survey::build(&m, LEVEL);
        let whole: Vec<_> = m.tiles.iter().chain(&m.scenery).map(|t| t.far.clone()).collect();
        let l = s.ledger(&whole);
        assert_eq!((l.stray, l.flat), (0, 0));
        assert!((0..s.lists.len()).all(|k| state(s.count(k), l.sent[k], true) == State::Whole));
        assert_eq!(s.indices.len(), whole.iter().map(|r| r.len()).sum::<usize>());
        for t in &m.tiles {
            for f in m.indices[t.far.start as usize..t.far.end as usize].chunks_exact(3) {
                let p: Vec3 = f.iter().map(|&i| Vec3::from(m.vertices[i as usize].p)).sum();
                assert_eq!(tile_id(p / 3.), Some(t.id));
            }
        }
    }

    /// Fixed views for the harness, chosen on the shipped heights: the three
    /// steepest coasts with open water in front, seen from both sides of every
    /// guard, and two map corners. CPU only.
    #[test]
    #[ignore = "Writes views.txt, views.csv and ids.txt to SKY259_D02_DIAG4_VIEWS"]
    fn views() {
        let out = PathBuf::from(std::env::var_os("SKY259_D02_DIAG4_VIEWS").unwrap());
        fs::create_dir_all(&out).unwrap();
        let h = world::lighting::heights();
        let ground = |x: f32, z: f32| {
            let q = |v: f32| (((v + SPAN) / 16.).round().max(0.) as usize).min(NODES - 1);
            h[q(z) * NODES + q(x)]
        };
        let mut coasts = vec![];
        for id in 0..SIDE * SIDE {
            let (i, j) = (id % SIDE, id / SIDE);
            let mut steep = 0;
            for k in 0..64 * 64 {
                let q = (j * 64 + k / 64) * NODES + i * 64 + k % 64;
                let c = [h[q], h[q + 1], h[q + NODES], h[q + NODES + 1]];
                let (lo, hi) = c.iter().fold((f32::MAX, f32::MIN), |(l, u), &v| (l.min(v), u.max(v)));
                steep += u32::from(lo < LEVEL && hi - lo >= 16.);
            }
            let at = |i: usize| i as f32 * 1024. - SPAN + 512.;
            coasts.push((steep, at(i), at(j)));
        }
        coasts.sort_by_key(|c| std::cmp::Reverse(c.0));
        let eye_for = |x: f32, z: f32| {
            for reach in [7200f32, 9000., 12000.] {
                for k in 0..32 {
                    let (s, c) = (k as f32 * std::f32::consts::TAU / 32.).sin_cos();
                    let (ex, ez) = (x + reach * s, z + reach * c);
                    let water = |d: f32| ground(ex - d * s, ez - d * c) < -1.;
                    if ex.abs().max(ez.abs()) < 23_500.
                        && ground(ex, ez) < -30.
                        && (0..((reach - 900.) / 32.) as u32).all(|i| water(i as f32 * 32.))
                    {
                        // Look along (-s, -c). Heading 0 is -z, 90 is +x.
                        return Some((ex, ez, (-s).atan2(c).to_degrees()));
                    }
                }
            }
            None
        };
        // Height, pitch down, vertical field of view, what the view is for.
        let steps = [
            (400., 3., 39., "steep coast, filtered"),
            (60., 0., 39., "steep coast, filtered"),
            (60., 60., 39., "looking down, filtered"),
            (12.5, 0., 39., "just above the eye guard"),
            (11.5, 0., 39., "just below the eye guard"),
            (3.6, 10., 75., "above the crests"),
            (2., 10., 75., "in the swell"),
            (1., 10., 75., "in the swell"),
            (0., 10., 75., "in the swell"),
            (-1., 10., 75., "in the swell"),
            (-3., 0., 75., "under water"),
            (-20., 0., 75., "under water"),
        ];
        let (mut rows, mut notes, mut used) = (String::new(), String::from("id,for,x,y,z,steep_cells\n"), vec![]);
        let mut id = 101;
        let mut add = |x: f32, y: f32, z: f32, head: f32, pitch: f32, fov: f32, what: &str, steep: u32| {
            // The last six columns are those of view 07.
            writeln!(rows, "{id} {x} {y} {z} {head} {pitch} {fov} 0 262 0 1 30.5 500 .21").unwrap();
            writeln!(notes, "{id},\"{what}\",{x},{y},{z},{steep}").unwrap();
            id += 1;
        };
        for &(steep, x, z) in &coasts {
            if used.len() == 3 || steep == 0 {
                break;
            }
            if used.iter().any(|&(a, b): &(f32, f32)| (a - x).hypot(b - z) < 4000.) {
                continue;
            }
            let Some((ex, ez, head)) = eye_for(x, z) else { continue };
            used.push((x, z));
            for (y, pitch, fov, what) in steps {
                add(ex, y, ez, head, pitch, fov, what, steep);
            }
        }
        add(-23_500., 3000., -23_500., 135., 3., 39., "past the wave grid", 0);
        add(23_500., 3000., 23_500., 315., 3., 39., "past the wave grid", 0);
        assert!(!used.is_empty(), "no steep coast has open water in front");
        fs::write(out.join("views.txt"), rows).unwrap();
        fs::write(out.join("views.csv"), notes).unwrap();
        let ids: Vec<String> = (101..id).map(|v| v.to_string()).collect();
        fs::write(out.join("ids.txt"), ids.join(",")).unwrap();
        eprintln!("{} coasts, {} views", used.len(), ids.len());
    }
}
