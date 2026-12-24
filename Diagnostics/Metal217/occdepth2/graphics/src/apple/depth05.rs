//! DEPTH05 · same-frame GPU HiZ verdicts for main-view city batches
//! (render031 / Metal217). Measurement only: this module never removes a
//! city draw and never changes the main pass depth values or draw order.
//!
//! `SKYARC_DEPTH05` selects one arm. Unset, unknown, or any setup failure
//! means off, and off adds no pass, no descriptor change and no draw.
//!
//! | arm       | GPU work added                                                  | timing? |
//! |-----------|-----------------------------------------------------------------|---------|
//! | `off`     | none                                                            | A/A     |
//! | `depth`   | terrain depth prepass into a private target                     | yes     |
//! | `pyramid` | depth + min-depth pyramid (reverse Z: min = farthest)           | yes     |
//! | `cull`    | pyramid + per-batch verdict and indirect arguments, never drawn | yes     |
//! | `observe` | cull + per-batch error check after the main-pass terrain        | no      |
//! | `null`    | cull + main city drawn per batch from GPU-written *full* args   | yes     |
//! | `nullrun` | no prepass; original merged runs via CPU-written full args      | yes     |
//!
//! Options joined with `+`: `check` (observe only: store the main depth and
//! compare every pixel with the prepass), `all` (observe: probe every batch,
//! not only candidates), `rows` (one CSV row per batch instead of candidates
//! only). Example: `SKYARC_DEPTH05=observe+check+all`.
//!
//! Verdict of a batch (one city scenery tile, original order):
//! 0 unknown (GPU-displaced parts, missing box) · 1 near or behind the eye ·
//! 2 off screen · 3 tested, not occluded · 4 occluded candidate.
//! A candidate needs `zmax < hizmin - max(ABS, REL * hizmin)` where zmax is the
//! nearest reverse-Z depth of the batch box and hizmin the farthest prepass
//! depth over every pixel the box can touch. Equal depth is never a candidate.
use super::{
    geometry::Geometry,
    pipeline::DEPTH,
    render::{allocate_texture, shared, texture},
};
use crate::world::{Mesh, Tile};
use glam::{Mat4, Vec3};
use metal::*;
use std::{
    fs::File,
    io::{BufWriter, Write},
    path::PathBuf,
    sync::OnceLock,
    time::Instant,
};

type Encoder = RenderCommandEncoderRef;

/// In-flight snapshots that can hold DEPTH05 buffers. Larger than the
/// presentation depth so a reused slot has normally completed.
const SLOTS: usize = 6;
/// Visibility results per pass: 8 bytes each, 64 KiB.
const VIS_CAP: usize = 8192;
/// Relative and absolute reverse-Z margin of a candidate.
const REL: f32 = 1.0 / 65536.0;
const ABS: f32 = 1.0e-9;
/// A corner with clip w at or below this keeps the batch (near plane, behind).
const WMIN: f32 = 1.0e-3;
/// Probe depth bias toward the eye in units of the primitive's depth ulp.
/// Makes the error check count more samples, never fewer.
const PROBE_BIAS: f32 = 4.0;
/// Timestamp samples per slot: prepass v0 v1 f0 f1, pyramid 2, cull 2, check 2.
const SAMPLES: u64 = 12;
const ENTRY: u64 = 48;
const ARGS: u64 = 20;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(super) enum Mode {
    Off,
    Depth,
    Pyramid,
    Cull,
    Observe,
    Null,
    NullRun,
}
impl Mode {
    fn prepass(self) -> bool {
        matches!(self, Mode::Depth | Mode::Pyramid | Mode::Cull | Mode::Observe | Mode::Null)
    }
    fn pyramid(self) -> bool {
        matches!(self, Mode::Pyramid | Mode::Cull | Mode::Observe | Mode::Null)
    }
    fn cull(self) -> bool {
        matches!(self, Mode::Cull | Mode::Observe | Mode::Null)
    }
    fn name(self) -> &'static str {
        match self {
            Mode::Off => "off",
            Mode::Depth => "depth",
            Mode::Pyramid => "pyramid",
            Mode::Cull => "cull",
            Mode::Observe => "observe",
            Mode::Null => "null",
            Mode::NullRun => "nullrun",
        }
    }
}
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(super) struct Config {
    pub(super) mode: Mode,
    pub(super) check: bool,
    pub(super) all: bool,
    pub(super) rows: bool,
}
impl Config {
    pub(super) const OFF: Config = Config {
        mode: Mode::Off,
        check: false,
        all: false,
        rows: false,
    };
}
pub(super) fn parse(value: Option<&str>) -> Result<Config, String> {
    let Some(v) = value else {
        return Ok(Config::OFF);
    };
    let mut parts = v.trim().split('+');
    let mode = match parts.next().unwrap_or("") {
        "" | "off" => Mode::Off,
        "depth" => Mode::Depth,
        "pyramid" => Mode::Pyramid,
        "cull" => Mode::Cull,
        "observe" => Mode::Observe,
        "null" => Mode::Null,
        "nullrun" => Mode::NullRun,
        other => return Err(format!("unknown mode {other:?}")),
    };
    let mut c = Config { mode, ..Config::OFF };
    for o in parts {
        match o {
            "check" => c.check = true,
            "all" => c.all = true,
            "rows" => c.rows = true,
            other => return Err(format!("unknown option {other:?}")),
        }
    }
    if (c.check || c.all) && c.mode != Mode::Observe {
        return Err("check and all require observe".into());
    }
    if c.mode == Mode::Off && c.rows {
        return Err("rows requires a mode".into());
    }
    Ok(c)
}
fn config() -> Config {
    static CONFIG: OnceLock<Config> = OnceLock::new();
    *CONFIG.get_or_init(|| {
        let raw = std::env::var("SKYARC_DEPTH05").ok();
        match parse(raw.as_deref()) {
            Ok(c) => c,
            Err(e) => {
                eprintln!("DEPTH05 FALLBACK {e}: off");
                Config::OFF
            }
        }
    })
}
pub(super) fn wanted() -> bool {
    config().mode != Mode::Off
}

/// Parts that `place()` moves on the GPU: lamp heads (4), harbour swell (6),
/// park rides (10..58), boats (70..84), ferry (87), buoys (88). A batch with any
/// such vertex has no trusted box and keeps verdict 0. `patch.check_msl`
/// verifies this list against every library's `place()`.
pub(super) fn displaced(part: f32) -> bool {
    !part.is_finite()
        || part == 4.
        || part == 6.
        || (part > 9.5 && part < 58.)
        || (part >= 70. && part < 84.)
        || part == 87.
        || part == 88.
}
/// The part value the vertex shader sees after `SurveyVertex::quantize`
/// (class byte, 127 = 3.5). Facade pages only hold 3.5.
fn gpu_part(part: f32) -> f32 {
    let class = if part == 3.5 { 127 } else { part as i8 };
    if class == 127 {
        3.5
    } else {
        class as f32
    }
}
/// World box and unknown flag per scenery tile, from the exact vertices of
/// the page (the vertex shader position equals `p`). Empty when off.
pub(super) fn boxes(m: &Mesh) -> Vec<[f32; 7]> {
    if !wanted() {
        return Vec::new();
    }
    m.scenery
        .iter()
        .map(|t| {
            let mut lo = [f32::INFINITY; 3];
            let mut hi = [f32::NEG_INFINITY; 3];
            let range = m.indices.get(t.far.start as usize..t.far.end as usize);
            let mut unknown = t.far.is_empty() || range.is_none();
            for &i in range.unwrap_or(&[]) {
                let Some(v) = m.vertices.get(i as usize) else {
                    unknown = true;
                    continue;
                };
                if displaced(v.part) || displaced(gpu_part(v.part)) {
                    unknown = true;
                }
                for a in 0..3 {
                    let p = v.p[a];
                    if !p.is_finite() {
                        unknown = true;
                    }
                    lo[a] = lo[a].min(p);
                    hi[a] = hi[a].max(p);
                }
            }
            [lo[0], lo[1], lo[2], hi[0], hi[1], hi[2], if unknown { 1. } else { 0. }]
        })
        .collect()
}

/// Built per material library in `Programs::compile` (pipeline.rs).
pub(super) struct Pipes {
    pub(super) ridge: RenderPipelineState,
    pub(super) land: RenderPipelineState,
    pub(super) town_probe: RenderPipelineState,
    pub(super) facade_probe: RenderPipelineState,
    /// O05 witness: full-screen positive control for the probe results.
    pub(super) witness: RenderPipelineState,
}
pub(super) const PROBE_MSL: &str = r#"#include <metal_stdlib>
using namespace metal;
fragment void depth05_probe_fs() {}
// O05 witness: two full-screen triangles, both windings, at the nearest
// reverse-Z depth that is not on the clip boundary.
vertex float4 depth05_witness_vs(uint vid [[vertex_id]]) {
    uint k = vid % 6u;
    float x = (k == 1u || k == 5u) ? 3.0 : -1.0;
    float y = (k == 2u || k == 4u) ? 3.0 : -1.0;
    return float4(x, y, 0.9999999, 1.0);
}
"#;
pub(super) const KERNEL_MSL: &str = r#"#include <metal_stdlib>
using namespace metal;

struct D05Entry { float4 lo; float4 hi; uint start; uint count; uint flags; uint pad; };
struct D05Params { float4x4 vp; float2 size; uint levels; uint n; float rel; float abs_eps; float wmin; uint flags; };
struct D05Args { uint index_count; uint instance_count; uint index_start; int base_vertex; uint base_instance; };

// Level 0 of the atlas: texel (x, y) covers depth pixels 2x..2x+1, 2y..2y+1
// (clamped at odd edges). Reverse Z, so the minimum is the farthest depth.
kernel void depth05_reduce0(depth2d<float, access::read> src [[texture(0)]],
                            texture2d<float, access::read_write> atlas [[texture(1)]],
                            constant uint4& dst [[buffer(0)]],
                            constant uint2& extent [[buffer(1)]],
                            uint2 gid [[thread_position_in_grid]])
{
    if (gid.x >= dst.z || gid.y >= dst.w) return;
    uint x0 = gid.x * 2u, y0 = gid.y * 2u;
    uint x1 = min(x0 + 1u, extent.x - 1u), y1 = min(y0 + 1u, extent.y - 1u);
    float m = min(min(src.read(uint2(x0, y0)), src.read(uint2(x1, y0))),
                  min(src.read(uint2(x0, y1)), src.read(uint2(x1, y1))));
    atlas.write(float4(m, 0.0, 0.0, 0.0), uint2(dst.x + gid.x, dst.y + gid.y));
}

kernel void depth05_reduce(texture2d<float, access::read_write> atlas [[texture(0)]],
                           constant uint4& src [[buffer(0)]],
                           constant uint4& dst [[buffer(1)]],
                           uint2 gid [[thread_position_in_grid]])
{
    if (gid.x >= dst.z || gid.y >= dst.w) return;
    uint x0 = gid.x * 2u, y0 = gid.y * 2u;
    uint x1 = min(x0 + 1u, src.z - 1u), y1 = min(y0 + 1u, src.w - 1u);
    float m = min(min(atlas.read(uint2(src.x + x0, src.y + y0)).r, atlas.read(uint2(src.x + x1, src.y + y0)).r),
                  min(atlas.read(uint2(src.x + x0, src.y + y1)).r, atlas.read(uint2(src.x + x1, src.y + y1)).r));
    atlas.write(float4(m, 0.0, 0.0, 0.0), uint2(dst.x + gid.x, dst.y + gid.y));
}

kernel void depth05_cull(device const D05Entry* ent [[buffer(0)]],
                         constant D05Params& p [[buffer(1)]],
                         constant uint4* lv [[buffer(2)]],
                         device uint* verdict [[buffer(3)]],
                         device float4* diag [[buffer(4)]],
                         device D05Args* probe [[buffer(5)]],
                         device D05Args* full [[buffer(6)]],
                         device D05Args* gen [[buffer(7)]],
                         texture2d<float, access::read> atlas [[texture(0)]],
                         uint i [[thread_position_in_grid]])
{
    if (i >= p.n) return;
    D05Entry e = ent[i];
    uint v = 3u;
    float zmax = -1.0, hz = -1.0, level = -1.0, samples = 0.0;
    if ((e.flags & 1u) != 0u) {
        v = 0u;
    } else {
        float2 lo = float2(1.0e30), hi = float2(-1.0e30);
        bool near = false;
        for (uint c = 0u; c < 8u; ++c) {
            float3 q = float3((c & 1u) != 0u ? e.hi.x : e.lo.x,
                              (c & 2u) != 0u ? e.hi.y : e.lo.y,
                              (c & 4u) != 0u ? e.hi.z : e.lo.z);
            float4 h = p.vp * float4(q, 1.0);
            if (!(h.w > p.wmin)) { near = true; break; }
            float3 n = h.xyz / h.w;
            if (!all(isfinite(n))) { near = true; break; }
            zmax = max(zmax, n.z);
            lo = min(lo, n.xy);
            hi = max(hi, n.xy);
        }
        if (near || !(zmax < 1.0)) {
            v = 1u;
        } else {
            float x0 = (lo.x * 0.5 + 0.5) * p.size.x - 1.0;
            float x1 = (hi.x * 0.5 + 0.5) * p.size.x + 1.0;
            float y0 = (0.5 - hi.y * 0.5) * p.size.y - 1.0;
            float y1 = (0.5 - lo.y * 0.5) * p.size.y + 1.0;
            if (x1 < 0.0 || y1 < 0.0 || x0 > p.size.x - 1.0 || y0 > p.size.y - 1.0) {
                v = 2u;
            } else {
                uint px0 = uint(max(floor(x0), 0.0)), px1 = uint(min(ceil(x1), p.size.x - 1.0));
                uint py0 = uint(max(floor(y0), 0.0)), py1 = uint(min(ceil(y1), p.size.y - 1.0));
                uint L = 0u;
                while (L + 1u < p.levels &&
                       (((px1 >> (L + 1u)) - (px0 >> (L + 1u))) > 3u ||
                        ((py1 >> (L + 1u)) - (py0 >> (L + 1u))) > 3u)) {
                    L += 1u;
                }
                uint4 r = lv[L];
                uint tx0 = px0 >> (L + 1u), tx1 = min(px1 >> (L + 1u), r.z - 1u);
                uint ty0 = py0 >> (L + 1u), ty1 = min(py1 >> (L + 1u), r.w - 1u);
                float m = 1.0e30;
                for (uint ty = ty0; ty <= ty1; ++ty) {
                    for (uint tx = tx0; tx <= tx1; ++tx) {
                        m = min(m, atlas.read(uint2(r.x + tx, r.y + ty)).r);
                        samples += 1.0;
                    }
                }
                hz = m;
                level = float(L);
                float eps = max(p.abs_eps, p.rel * m);
                v = (zmax < m - eps) ? 4u : 3u;
            }
        }
    }
    uint all_probe = p.flags & 1u;
    verdict[i] = v;
    diag[i] = float4(zmax, hz, level, samples);
    full[i] = D05Args{e.count, 1u, e.start, 0, 0u};
    gen[i] = D05Args{v == 4u ? 0u : e.count, 1u, e.start, 0, 0u};
    probe[i] = D05Args{(v == 4u || all_probe != 0u) ? e.count : 0u, 1u, e.start, 0, 0u};
}

// Prepass against the stored main depth: 0 prepass nearer than main,
// 1 nearer by more than the tolerance, 2 pixels with prepass terrain.
kernel void depth05_check(depth2d<float, access::read> main_depth [[texture(0)]],
                          depth2d<float, access::read> pre [[texture(1)]],
                          device atomic_uint* out [[buffer(0)]],
                          constant float2& tol [[buffer(1)]],
                          uint2 gid [[thread_position_in_grid]])
{
    uint w = main_depth.get_width(), h = main_depth.get_height();
    bool inside = gid.x < w && gid.y < h;
    uint2 c = min(gid, uint2(w - 1u, h - 1u));
    float a = main_depth.read(c);
    float b = pre.read(c);
    uint bad = (inside && b > a) ? 1u : 0u;
    uint drift = (inside && b > a + max(tol.y, tol.x * a)) ? 1u : 0u;
    uint terrain = (inside && b > 0.0) ? 1u : 0u;
    uint s0 = simd_sum(bad), s1 = simd_sum(drift), s2 = simd_sum(terrain);
    if (simd_is_first()) {
        if (s0 != 0u) atomic_fetch_add_explicit(&out[0], s0, memory_order_relaxed);
        if (s1 != 0u) atomic_fetch_add_explicit(&out[1], s1, memory_order_relaxed);
        if (s2 != 0u) atomic_fetch_add_explicit(&out[2], s2, memory_order_relaxed);
    }
}
"#;

#[repr(C)]
#[derive(Clone, Copy, Default, Debug, PartialEq)]
pub(super) struct Entry {
    pub(super) lo: [f32; 4],
    pub(super) hi: [f32; 4],
    pub(super) start: u32,
    pub(super) count: u32,
    pub(super) flags: u32,
    pub(super) pad: u32,
}
#[repr(C)]
#[derive(Clone, Copy)]
struct Params {
    vp: [f32; 16],
    size: [f32; 2],
    levels: u32,
    n: u32,
    rel: f32,
    abs: f32,
    wmin: f32,
    flags: u32,
}
#[repr(C)]
#[derive(Clone, Copy, Default, Debug, PartialEq)]
pub(super) struct Args {
    pub(super) index_count: u32,
    pub(super) instance_count: u32,
    pub(super) index_start: u32,
    pub(super) base_vertex: i32,
    pub(super) base_instance: u32,
}
const _: () = assert!(
    std::mem::size_of::<Entry>() == ENTRY as usize
        && std::mem::size_of::<Params>() == 96
        && std::mem::size_of::<Args>() == ARGS as usize
);

/// Pyramid atlas: level 0 at the origin (ceil half of the target), every
/// further level ceil half of the previous, stacked in a column to its right.
/// Level L texel x covers target pixels x * 2^(L+1) .. (x + 1) * 2^(L+1) - 1.
pub(super) fn layout(size: [u32; 2]) -> (Vec<[u32; 4]>, [u32; 2]) {
    let mut w = size[0].max(1).div_ceil(2);
    let mut h = size[1].max(1).div_ceil(2);
    let mut levels = vec![[0, 0, w, h]];
    let (column, mut y) = (w, 0);
    let mut extent = [w, h];
    while w > 1 || h > 1 {
        w = w.div_ceil(2);
        h = h.div_ceil(2);
        levels.push([column, y, w, h]);
        y += h;
        extent = [extent[0].max(column + w), extent[1].max(y)];
    }
    (levels, extent)
}

/// Camera-relative box of one batch with a margin for the f32 subtraction
/// the vertex shader performs (`p - origin`).
pub(super) fn entry(b: &[f32; 7], t: &Tile, origin: Vec3) -> Entry {
    let lo = Vec3::new(b[0], b[1], b[2]);
    let hi = Vec3::new(b[3], b[4], b[5]);
    let scale = lo.abs().max(hi.abs()).max(origin.abs());
    let pad = Vec3::splat(0.02) + scale * (8. * f32::EPSILON);
    let (l, h) = (lo - origin - pad, hi - origin + pad);
    let finite = l.is_finite() && h.is_finite() && lo.cmple(hi).all();
    Entry {
        lo: [l.x, l.y, l.z, 0.],
        hi: [h.x, h.y, h.z, 0.],
        start: t.far.start,
        count: t.far.len() as u32,
        flags: u32::from(b[6] != 0. || !finite),
        pad: 0,
    }
}

/// CPU mirror of `depth05_cull` for tests (`hiz(level, x, y)` reads the atlas).
#[cfg_attr(not(test), allow(dead_code))]
pub(super) fn verdict(
    e: &Entry,
    vp: Mat4,
    size: [u32; 2],
    levels: &[[u32; 4]],
    hiz: impl Fn(usize, u32, u32) -> f32,
) -> (u32, f32, f32) {
    if e.flags & 1 != 0 {
        return (0, -1., -1.);
    }
    let (mut lo, mut hi, mut zmax) = ([1e30f32; 2], [-1e30f32; 2], -1f32);
    for c in 0..8u32 {
        let q = Vec3::new(
            if c & 1 != 0 { e.hi[0] } else { e.lo[0] },
            if c & 2 != 0 { e.hi[1] } else { e.lo[1] },
            if c & 4 != 0 { e.hi[2] } else { e.lo[2] },
        );
        let h = vp * q.extend(1.);
        if !(h.w > WMIN) {
            return (1, zmax, -1.);
        }
        let n = h.truncate() / h.w;
        if !n.is_finite() {
            return (1, zmax, -1.);
        }
        zmax = zmax.max(n.z);
        lo = [lo[0].min(n.x), lo[1].min(n.y)];
        hi = [hi[0].max(n.x), hi[1].max(n.y)];
    }
    if !(zmax < 1.) {
        return (1, zmax, -1.);
    }
    let (sx, sy) = (size[0] as f32, size[1] as f32);
    let x0 = (lo[0] * 0.5 + 0.5) * sx - 1.;
    let x1 = (hi[0] * 0.5 + 0.5) * sx + 1.;
    let y0 = (0.5 - hi[1] * 0.5) * sy - 1.;
    let y1 = (0.5 - lo[1] * 0.5) * sy + 1.;
    if x1 < 0. || y1 < 0. || x0 > sx - 1. || y0 > sy - 1. {
        return (2, zmax, -1.);
    }
    let (px0, px1) = (x0.floor().max(0.) as u32, x1.ceil().min(sx - 1.) as u32);
    let (py0, py1) = (y0.floor().max(0.) as u32, y1.ceil().min(sy - 1.) as u32);
    let mut l = 0usize;
    while l + 1 < levels.len()
        && ((px1 >> (l + 1)) - (px0 >> (l + 1)) > 3 || (py1 >> (l + 1)) - (py0 >> (l + 1)) > 3)
    {
        l += 1;
    }
    let r = levels[l];
    let s = l as u32 + 1;
    let mut m = 1e30f32;
    for ty in (py0 >> s)..=(py1 >> s).min(r[3] - 1) {
        for tx in (px0 >> s)..=(px1 >> s).min(r[2] - 1) {
            m = m.min(hiz(l, tx, ty));
        }
    }
    let eps = ABS.max(REL * m);
    (if zmax < m - eps { 4 } else { 3 }, zmax, m)
}

/// Same merge rule as `scene::subset`: consecutive index ranges share a draw.
fn merged(m: &Geometry, e: &Encoder, tiles: &[&Tile]) {
    let mut ix = 0..0;
    for t in tiles {
        if ix.end != t.far.start {
            m.draw(e, ix);
            ix = t.far.clone();
        } else {
            ix.end = t.far.end;
        }
    }
    m.draw(e, ix);
}

struct Kernels {
    reduce0: ComputePipelineState,
    reduce: ComputePipelineState,
    cull: ComputePipelineState,
    check: ComputePipelineState,
}
impl Kernels {
    fn new(d: &DeviceRef) -> Result<Self, String> {
        let lib = d.new_library_with_source(KERNEL_MSL, &CompileOptions::new())?;
        let k = |name: &str| -> Result<ComputePipelineState, String> {
            let f = lib.get_function(name, None)?;
            d.new_compute_pipeline_state_with_function(&f)
                .map_err(|e| format!("{name}: {e}"))
        };
        Ok(Self {
            reduce0: k("depth05_reduce0")?,
            reduce: k("depth05_reduce")?,
            cull: k("depth05_cull")?,
            check: k("depth05_check")?,
        })
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum State {
    Idle,
    Encoding,
    Submitted,
}
#[derive(Clone, Copy, Default)]
struct Ran {
    prepass: bool,
    pyramid: bool,
    cull: bool,
    probe: bool,
    check: bool,
    witness: bool,
}
#[derive(Clone, Copy)]
struct Meta {
    page: u32,
    tile: u32,
    start: u32,
    end: u32,
    run: u32,
}
struct Slot {
    state: State,
    cmd: Option<CommandBuffer>,
    seq: u64,
    frame: i64,
    measured: bool,
    size: [u32; 2],
    ran: Ran,
    meta: Vec<Meta>,
    runs: u32,
    last: Option<(u32, u32)>,
    overflow: bool,
    cursor: usize,
    run_cursor: usize,
    mismatch: bool,
    drawn_indirect: u32,
    entries: Buffer,
    verdict: Buffer,
    diag: Buffer,
    probe_args: Buffer,
    full_args: Buffer,
    gen_args: Buffer,
    run_args: Buffer,
    vis: Buffer,
    check: Buffer,
    counters: Option<CounterSampleBuffer>,
    started: Option<Instant>,
    pre_us: f64,
    post_us: f64,
    stall_us: f64,
    fallback: Option<String>,
}
impl Slot {
    fn new(d: &DeviceRef, cap: usize, timestamp: Option<&CounterSetRef>) -> Result<Self, String> {
        let b = |bytes: u64| shared(d, bytes.max(16));
        let n = cap as u64;
        let counters = timestamp.and_then(|set| {
            let desc = CounterSampleBufferDescriptor::new();
            desc.set_counter_set(set);
            desc.set_sample_count(SAMPLES);
            desc.set_storage_mode(MTLStorageMode::Shared);
            d.new_counter_sample_buffer_with_descriptor(&desc).ok()
        });
        Ok(Self {
            state: State::Idle,
            cmd: None,
            seq: 0,
            frame: -1,
            measured: false,
            size: [0; 2],
            ran: Ran::default(),
            meta: Vec::with_capacity(cap),
            runs: 0,
            last: None,
            overflow: false,
            cursor: 0,
            run_cursor: 0,
            mismatch: false,
            drawn_indirect: 0,
            entries: b(n * ENTRY)?,
            verdict: b(n * 4)?,
            diag: b(n * 16)?,
            probe_args: b(n * ARGS)?,
            full_args: b(n * ARGS)?,
            gen_args: b(n * ARGS)?,
            run_args: b(n * ARGS)?,
            // O05 witness: one extra slot after every batch probe slot.
            vis: b((cap.min(VIS_CAP) as u64 + 1) * 8)?,
            check: b(16)?,
            counters,
            started: None,
            pre_us: 0.,
            post_us: 0.,
            stall_us: 0.,
            fallback: None,
        })
    }
    fn cap(&self) -> usize {
        (self.entries.length() / ENTRY) as usize
    }
    fn n(&self) -> usize {
        self.meta.len()
    }
    fn note(&mut self, why: &str) {
        if self.fallback.is_none() {
            self.fallback = Some(why.to_owned());
        }
    }
}

struct Out {
    frames: BufWriter<File>,
    batches: BufWriter<File>,
    summary: PathBuf,
    misjudge: PathBuf,
    rows: u64,
}
impl Out {
    const FRAMES: &'static str = "seq,frame,measured,mode,width,height,entries,tris,unknown,near,offscreen,tested,cand,tris_cand,\
runs_orig,runs_cand_whole,draws_remerge,probes,misjudged,hidden_probed,tris_hidden_probed,unverified,\
check_bad,check_drift,check_terrain_px,indirect_draws,gpu_pre_v_ms,gpu_pre_f_ms,gpu_pyramid_ms,gpu_cull_ms,gpu_check_ms,\
cpu_pre_us,cpu_post_us,stall_us,fallback,poisoned,witness_samples,args_bad\n";
    const BATCHES: &'static str =
        "seq,frame,entry,page,tile,run,tris,verdict,zmax,hizmin,level,samples,probe_samples,misjudge\n";
    fn open() -> Option<Self> {
        let dir = PathBuf::from(std::env::var_os("SKYARC_DEPTH05_OUT").filter(|p| !p.is_empty())?);
        if !dir.is_dir() {
            eprintln!("DEPTH05 output {dir:?} is not a directory: no files");
            return None;
        }
        let tag = format!(
            "{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .map_or(0, |d| d.as_millis())
        );
        let create = |name: &str, head: &str| -> std::io::Result<BufWriter<File>> {
            let f = File::options().write(true).create_new(true).open(dir.join(name))?;
            let mut w = BufWriter::new(f);
            w.write_all(head.as_bytes())?;
            Ok(w)
        };
        let opened = create(&format!("depth05-frames-{tag}.csv"), Self::FRAMES).and_then(|frames| {
            Ok((frames, create(&format!("depth05-batches-{tag}.csv"), Self::BATCHES)?))
        });
        match opened {
            Ok((frames, batches)) => Some(Self {
                frames,
                batches,
                summary: dir.join(format!("depth05-summary-{tag}.txt")),
                misjudge: dir.join(format!("depth05-MISJUDGE-{tag}.txt")),
                rows: 0,
            }),
            Err(e) => {
                eprintln!("DEPTH05 output {dir:?}: {e}");
                None
            }
        }
    }
}

#[derive(Default)]
struct Summary {
    snapshots: u64,
    harvested: u64,
    entries: u64,
    cand: u64,
    tris: u64,
    tris_cand: u64,
    runs: u64,
    runs_cand_whole: u64,
    probes: u64,
    misjudged: u64,
    unverified: u64,
    check_bad: u64,
    check_drift: u64,
    fallbacks: u64,
    abandoned: u64,
    errors: u64,
    unsubmitted: u64,
    stalls: u64,
    witnessed: u64,
    witness_fail: u64,
    args_bad: u64,
    gpu: [f64; 5],
    gpu_n: [u64; 5],
}

pub(super) struct Depth05 {
    cfg: Config,
    disabled: Option<String>,
    device: Option<Device>,
    kernels: Option<Kernels>,
    timestamp: Option<CounterSet>,
    slots: Vec<Slot>,
    cur: Option<usize>,
    next: usize,
    size: [u32; 2],
    depth: Option<Texture>,
    atlas: Option<Texture>,
    levels: Vec<[u32; 4]>,
    seq: u64,
    frame: i64,
    out: Option<Out>,
    out_tried: bool,
    sum: Summary,
    clock: Option<(Instant, u64)>,
    poisoned: bool,
    warned: Vec<String>,
}
impl Depth05 {
    fn inert(cfg: Config) -> Self {
        Self {
            cfg,
            disabled: None,
            device: None,
            kernels: None,
            timestamp: None,
            slots: Vec::new(),
            cur: None,
            next: 0,
            size: [0; 2],
            depth: None,
            atlas: None,
            levels: Vec::new(),
            seq: 0,
            frame: -1,
            out: None,
            out_tried: false,
            sum: Summary::default(),
            clock: None,
            poisoned: false,
            warned: Vec::new(),
        }
    }
    pub(super) fn new(d: &DeviceRef) -> Self {
        let cfg = config();
        let mut s = Self::inert(cfg);
        if cfg.mode == Mode::Off {
            return s;
        }
        s.device = Some(d.to_owned());
        if cfg.mode.pyramid() {
            match objc::rc::autoreleasepool(|| Kernels::new(d)) {
                Ok(k) => s.kernels = Some(k),
                Err(e) => {
                    s.disable(format!("kernels: {e}"));
                    return s;
                }
            }
        }
        if d.supports_counter_sampling(MTLCounterSamplingPoint::AtStageBoundary) {
            s.timestamp = d
                .counter_sets()
                .into_iter()
                .find(|c| c.name().eq_ignore_ascii_case("timestamp"));
        }
        let (mut cpu, mut gpu) = (0u64, 0u64);
        d.sample_timestamps(&mut cpu, &mut gpu);
        s.clock = Some((Instant::now(), gpu));
        eprintln!(
            "DEPTH05 mode {} check {} all {} rows {} timestamps {} out {:?}",
            cfg.mode.name(),
            cfg.check,
            cfg.all,
            cfg.rows,
            s.timestamp.is_some(),
            std::env::var_os("SKYARC_DEPTH05_OUT")
        );
        s
    }
    fn disable(&mut self, why: String) {
        eprintln!("DEPTH05 FALLBACK {why}: off for this process");
        self.sum.fallbacks += 1;
        self.disabled = Some(why);
        self.cur = None;
    }
    fn warn(&mut self, why: &str) {
        self.sum.fallbacks += 1;
        if !self.warned.iter().any(|w| w == why) {
            eprintln!("DEPTH05 FALLBACK {why}: original path this frame");
            self.warned.push(why.to_owned());
        }
    }
    pub(super) fn active(&self) -> bool {
        self.cfg.mode != Mode::Off && self.disabled.is_none()
    }
    fn slot(&self) -> Option<&Slot> {
        self.cur.map(|i| &self.slots[i])
    }

    /// Start one snapshot. Harvests the slot it reuses (waits only if that
    /// command buffer is still in flight). False: nothing is added this frame.
    pub(super) fn begin(&mut self, d: &DeviceRef, city: &[Geometry], size: [u32; 2], measured: bool) -> bool {
        if !self.active() {
            return false;
        }
        if let Some(i) = self.cur.take() {
            self.slots[i].state = State::Idle;
            self.sum.abandoned += 1;
        }
        if self.slots.is_empty() {
            let cap = city.iter().map(|m| m.scenery.len()).sum::<usize>().max(1);
            let built = (0..SLOTS)
                .map(|_| Slot::new(d, cap, self.timestamp.as_deref()))
                .collect::<Result<Vec<_>, _>>();
            match built {
                Ok(s) => self.slots = s,
                Err(e) => {
                    self.disable(format!("buffers: {e}"));
                    return false;
                }
            }
        }
        if size != self.size {
            if let Err(e) = self.resize(d, size) {
                self.disable(e);
                return false;
            }
        }
        let i = self.next;
        self.next = (i + 1) % SLOTS;
        self.harvest(i);
        self.seq += 1;
        if measured {
            self.frame += 1;
        }
        self.sum.snapshots += 1;
        let (seq, frame) = (self.seq, if measured { self.frame } else { -1 });
        let s = &mut self.slots[i];
        s.state = State::Encoding;
        s.seq = seq;
        s.frame = frame;
        s.measured = measured;
        s.size = size;
        s.ran = Ran::default();
        s.meta.clear();
        s.runs = 0;
        s.last = None;
        s.overflow = false;
        s.cursor = 0;
        s.run_cursor = 0;
        s.mismatch = false;
        s.drawn_indirect = 0;
        s.pre_us = 0.;
        s.post_us = 0.;
        s.stall_us = 0.;
        s.fallback = None;
        // SAFETY: the slot's previous command buffer has completed (harvest).
        unsafe {
            std::ptr::write_bytes(s.vis.contents().cast::<u8>(), 0, s.vis.length() as usize);
            std::ptr::write_bytes(s.check.contents().cast::<u8>(), 0, s.check.length() as usize);
        }
        s.started = Some(Instant::now());
        self.cur = Some(i);
        true
    }
    fn resize(&mut self, d: &DeviceRef, size: [u32; 2]) -> Result<(), String> {
        let depth = if self.cfg.mode.prepass() {
            Some(texture(d, size, DEPTH, false).ok_or("prepass depth allocation failed")?)
        } else {
            None
        };
        let (levels, extent) = layout(size);
        let atlas = if self.cfg.mode.pyramid() {
            let td = TextureDescriptor::new();
            td.set_pixel_format(MTLPixelFormat::R32Float);
            td.set_width(extent[0].into());
            td.set_height(extent[1].into());
            td.set_storage_mode(MTLStorageMode::Private);
            td.set_usage(MTLTextureUsage::ShaderRead | MTLTextureUsage::ShaderWrite);
            Some(allocate_texture(d, &td).ok_or("pyramid allocation failed")?)
        } else {
            None
        };
        eprintln!(
            "DEPTH05 targets {}x{}: prepass {} B, pyramid {}x{} ({} levels) {} B",
            size[0],
            size[1],
            if depth.is_some() { size[0] as u64 * size[1] as u64 * 4 } else { 0 },
            extent[0],
            extent[1],
            levels.len(),
            if atlas.is_some() { extent[0] as u64 * extent[1] as u64 * 4 } else { 0 }
        );
        self.depth = depth;
        self.atlas = atlas;
        self.levels = levels;
        self.size = size;
        Ok(())
    }

    /// One visible city batch, in the main pass order (`page`, then scenery order).
    pub(super) fn push(&mut self, page: usize, m: &Geometry, t: &Tile, origin: Vec3) {
        let Some(i) = self.cur else { return };
        let s = &mut self.slots[i];
        let k = s.n();
        if k >= s.cap() {
            s.overflow = true;
            return;
        }
        let own = m.scenery.get(t.id).is_some_and(|x| std::ptr::eq(x, t));
        let b = m.d05.get(t.id).filter(|_| own).copied().unwrap_or([0., 0., 0., 0., 0., 0., 1.]);
        let e = entry(&b, t, origin);
        let (page, start, end) = (page as u32, t.far.start, t.far.end);
        if !t.far.is_empty() {
            if s.last.map_or(true, |(p, last_end)| p != page || last_end != start) {
                s.runs += 1;
            }
            s.last = Some((page, end));
        }
        // SAFETY: k < cap entries; the slot is not referenced by the GPU.
        unsafe { s.entries.contents().cast::<Entry>().add(k).write(e) };
        s.meta.push(Meta {
            page,
            tile: t.id as u32,
            start,
            end,
            run: s.runs,
        });
    }
    pub(super) fn fallback(&mut self, why: &str) {
        if let Some(i) = self.cur {
            self.slots[i].note(why);
        }
        self.warn(why);
    }

    /// Terrain depth prepass encoder (private target, reverse Z, cleared to 0).
    /// The caller binds, draws exactly the main-pass terrain and ends it.
    pub(super) fn prepass<'a>(&mut self, cmd: &'a CommandBufferRef) -> Option<&'a Encoder> {
        let i = self.cur?;
        if !self.cfg.mode.prepass() {
            return None;
        }
        let depth = self.depth.as_ref()?;
        let s = &mut self.slots[i];
        let pass = RenderPassDescriptor::new();
        let z = pass.depth_attachment()?;
        z.set_texture(Some(depth));
        z.set_clear_depth(0.);
        z.set_load_action(MTLLoadAction::Clear);
        z.set_store_action(MTLStoreAction::Store);
        if let (Some(c), Some(a)) = (s.counters.as_ref(), pass.sample_buffer_attachments().object_at(0)) {
            a.set_sample_buffer(c);
            a.set_start_of_vertex_sample_index(0);
            a.set_end_of_vertex_sample_index(1);
            a.set_start_of_fragment_sample_index(2);
            a.set_end_of_fragment_sample_index(3);
        }
        let e = cmd.new_render_command_encoder(pass);
        e.set_label("DEPTH05 terrain depth");
        s.ran.prepass = true;
        Some(e)
    }

    fn compute<'a>(cmd: &'a CommandBufferRef, counters: Option<&CounterSampleBufferRef>, first: u64) -> &'a ComputeCommandEncoderRef {
        let desc = ComputePassDescriptor::new();
        desc.set_dispatch_type(MTLDispatchType::Serial);
        if let (Some(c), Some(a)) = (counters, desc.sample_buffer_attachments().object_at(0)) {
            a.set_sample_buffer(c);
            a.set_start_of_encoder_sample_index(first);
            a.set_end_of_encoder_sample_index(first + 1);
        }
        cmd.compute_command_encoder_with_descriptor(desc)
    }

    /// Pyramid and verdicts after the prepass. `vp` is the frame's `Uniforms::vp`.
    pub(super) fn after_prepass(&mut self, cmd: &CommandBufferRef, vp: Mat4) {
        let Some(i) = self.cur else { return };
        let (Some(depth), Some(atlas), Some(k)) = (self.depth.as_ref(), self.atlas.as_ref(), self.kernels.as_ref()) else {
            let s = &mut self.slots[i];
            s.pre_us = s.started.map_or(0., |t| t.elapsed().as_secs_f64() * 1e6);
            return;
        };
        let size = self.size;
        let levels = self.levels.clone();
        let (mode, all) = (self.cfg.mode, self.cfg.all);
        let s = &mut self.slots[i];
        if mode.pyramid() && s.ran.prepass {
            let c = Self::compute(cmd, s.counters.as_deref(), 4);
            c.set_label("DEPTH05 pyramid");
            let group = MTLSize::new(8, 8, 1);
            let groups = |l: &[u32; 4]| MTLSize::new(l[2].div_ceil(8).into(), l[3].div_ceil(8).into(), 1);
            c.set_compute_pipeline_state(&k.reduce0);
            c.set_texture(0, Some(depth));
            c.set_texture(1, Some(atlas));
            c.set_bytes(0, 16, levels[0].as_ptr().cast());
            c.set_bytes(1, 8, size.as_ptr().cast());
            c.dispatch_thread_groups(groups(&levels[0]), group);
            c.set_compute_pipeline_state(&k.reduce);
            c.set_texture(0, Some(atlas));
            for l in 1..levels.len() {
                c.set_bytes(0, 16, levels[l - 1].as_ptr().cast());
                c.set_bytes(1, 16, levels[l].as_ptr().cast());
                c.dispatch_thread_groups(groups(&levels[l]), group);
            }
            c.end_encoding();
            s.ran.pyramid = true;
        }
        if s.overflow {
            s.note("entry overflow");
        }
        let n = s.n();
        if mode.cull() && s.ran.pyramid && n > 0 && !s.overflow {
            let params = Params {
                vp: vp.to_cols_array(),
                size: [size[0] as f32, size[1] as f32],
                levels: levels.len() as u32,
                n: n as u32,
                rel: REL,
                abs: ABS,
                wmin: WMIN,
                flags: u32::from(all),
            };
            let c = Self::compute(cmd, s.counters.as_deref(), 6);
            c.set_label("DEPTH05 cull");
            c.set_compute_pipeline_state(&k.cull);
            c.set_buffer(0, Some(&s.entries), 0);
            c.set_bytes(1, std::mem::size_of::<Params>() as u64, (&params as *const Params).cast());
            c.set_bytes(2, levels.len() as u64 * 16, levels.as_ptr().cast());
            c.set_buffer(3, Some(&s.verdict), 0);
            c.set_buffer(4, Some(&s.diag), 0);
            c.set_buffer(5, Some(&s.probe_args), 0);
            c.set_buffer(6, Some(&s.full_args), 0);
            c.set_buffer(7, Some(&s.gen_args), 0);
            c.set_texture(0, Some(atlas));
            c.dispatch_thread_groups(MTLSize::new((n as u64).div_ceil(64), 1, 1), MTLSize::new(64, 1, 1));
            c.end_encoding();
            s.ran.cull = true;
        }
        s.pre_us = s.started.map_or(0., |t| t.elapsed().as_secs_f64() * 1e6);
    }

    fn check_on(&self) -> bool {
        self.cfg.check && self.cfg.mode == Mode::Observe && self.slot().is_some_and(|s| s.ran.prepass)
    }
    fn probe_on(&self) -> bool {
        self.cfg.mode == Mode::Observe && self.slot().is_some_and(|s| s.ran.cull)
    }
    pub(super) fn decorates_main(&self) -> bool {
        self.active() && (self.probe_on() || self.check_on())
    }
    /// Observe only: visibility results for the probes and, with `check`, a
    /// stored (not altered) main depth. Values and order stay the same.
    pub(super) fn decorate_main(&self, pass: &RenderPassDescriptorRef) {
        let Some(s) = self.slot() else { return };
        if self.probe_on() {
            pass.set_visibility_result_buffer(Some(&s.vis));
        }
        if self.check_on() {
            if let Some(z) = pass.depth_attachment() {
                z.set_store_action(MTLStoreAction::Store);
            }
        }
    }
    pub(super) fn replaces_city(&self) -> bool {
        self.active() && self.slot().is_some() && matches!(self.cfg.mode, Mode::Null | Mode::NullRun)
    }
    /// Null controls: the same triangles in the same order through indirect
    /// arguments with full counts. Any mismatch draws that page directly.
    pub(super) fn draw_city(&mut self, e: &Encoder, page: usize, m: &Geometry, mut visible: impl FnMut(&Tile) -> bool) {
        let tiles: Vec<&Tile> = m.scenery.iter().filter(|&t| visible(t)).collect();
        let Some(i) = self.cur else {
            merged(m, e, &tiles);
            return;
        };
        let mode = self.cfg.mode;
        let s = &mut self.slots[i];
        match mode {
            Mode::Null if s.ran.cull && !s.mismatch => {
                let k0 = s.cursor;
                let same = k0 + tiles.len() <= s.n()
                    && tiles.iter().enumerate().all(|(j, t)| {
                        let q = &s.meta[k0 + j];
                        q.page == page as u32 && q.tile == t.id as u32 && q.start == t.far.start && q.end == t.far.end
                    });
                if same {
                    for j in 0..tiles.len() {
                        m.draw_indirect05(e, &s.full_args, (k0 + j) as u64 * ARGS);
                    }
                    s.cursor += tiles.len();
                    s.drawn_indirect += tiles.len() as u32;
                } else {
                    s.mismatch = true;
                    s.note("null batch list differs from main pass");
                    merged(m, e, &tiles);
                }
            }
            Mode::NullRun => {
                let mut runs: Vec<std::ops::Range<u32>> = Vec::new();
                let mut ix = 0..0;
                for t in &tiles {
                    if ix.end != t.far.start {
                        if !ix.is_empty() {
                            runs.push(ix.clone());
                        }
                        ix = t.far.clone();
                    } else {
                        ix.end = t.far.end;
                    }
                }
                if !ix.is_empty() {
                    runs.push(ix);
                }
                if s.run_cursor + runs.len() > s.cap() {
                    s.note("nullrun argument overflow");
                    merged(m, e, &tiles);
                    return;
                }
                let base = s.run_args.contents().cast::<Args>();
                for r in runs {
                    let a = Args {
                        index_count: r.len() as u32,
                        instance_count: 1,
                        index_start: r.start,
                        base_vertex: 0,
                        base_instance: 0,
                    };
                    // SAFETY: run_cursor < cap; the slot is not referenced by the GPU.
                    unsafe { base.add(s.run_cursor).write(a) };
                    m.draw_indirect05(e, &s.run_args, s.run_cursor as u64 * ARGS);
                    s.run_cursor += 1;
                    s.drawn_indirect += 1;
                }
            }
            _ => {
                if mode == Mode::Null {
                    s.note("null without verdicts: direct draws");
                }
                merged(m, e, &tiles);
            }
        }
    }
    pub(super) fn probes(&self) -> bool {
        self.active() && self.probe_on()
    }
    /// Observe: after the main-pass terrain, redraw each probed batch with
    /// colour and depth writes off (`alpha` = GreaterEqual, no write) and a
    /// counting visibility query. A sample on a candidate is a misjudgement.
    pub(super) fn probe(
        &mut self,
        e: &Encoder,
        city: &[Geometry],
        town: &RenderPipelineStateRef,
        facade: &RenderPipelineStateRef,
        alpha: &DepthStencilStateRef,
    ) {
        let Some(i) = self.cur else { return };
        let s = &mut self.slots[i];
        e.set_depth_stencil_state(alpha);
        e.set_depth_bias(PROBE_BIAS, 0., 0.);
        let mut current = None;
        for k in 0..s.n().min(VIS_CAP) {
            let q = s.meta[k];
            let Some(m) = city.get(q.page as usize) else { continue };
            if current != Some(m.facade) {
                e.set_render_pipeline_state(if m.facade { facade } else { town });
                current = Some(m.facade);
            }
            e.set_visibility_result_mode(MTLVisibilityResultMode::Counting, k as u64 * 8);
            m.draw_indirect05(e, &s.probe_args, k as u64 * ARGS);
        }
        e.set_visibility_result_mode(MTLVisibilityResultMode::Disabled, 0);
        e.set_depth_bias(0., 0., 0.);
        s.ran.probe = true;
    }
    /// O05 witness: after `probe`, with its depth state still bound
    /// (GreaterEqual, no depth write). Colour writes are off in `pipe`. Every
    /// covered pixel passes, so zero means this frame's results were not
    /// attached, counted or read back.
    pub(super) fn witness(&mut self, e: &Encoder, pipe: &RenderPipelineStateRef) {
        let Some(i) = self.cur else { return };
        let s = &mut self.slots[i];
        if !s.ran.probe {
            return;
        }
        let at = (s.vis.length() / 8).saturating_sub(1);
        e.set_render_pipeline_state(pipe);
        e.set_visibility_result_mode(MTLVisibilityResultMode::Counting, at * 8);
        e.draw_primitives(MTLPrimitiveType::Triangle, 0, 6);
        e.set_visibility_result_mode(MTLVisibilityResultMode::Disabled, 0);
        s.ran.witness = true;
    }
    /// After the main pass: optional depth comparison, then retain the
    /// command buffer for the harvest of this slot.
    pub(super) fn after_main(&mut self, cmd: &CommandBufferRef, main_depth: &TextureRef) {
        let Some(i) = self.cur else { return };
        let started = Instant::now();
        let check = self.check_on();
        let (Some(depth), k) = (self.depth.as_ref(), self.kernels.as_ref()) else {
            let s = &mut self.slots[i];
            s.cmd = Some(cmd.to_owned());
            s.state = State::Submitted;
            self.cur = None;
            return;
        };
        let s = &mut self.slots[i];
        if let (true, Some(k)) = (check, k) {
            let c = Self::compute(cmd, s.counters.as_deref(), 8);
            c.set_label("DEPTH05 check");
            c.set_compute_pipeline_state(&k.check);
            c.set_texture(0, Some(main_depth));
            c.set_texture(1, Some(depth));
            c.set_buffer(0, Some(&s.check), 0);
            let tol = [REL * 0.5, ABS * 0.5];
            c.set_bytes(1, 8, tol.as_ptr().cast());
            let size = s.size;
            c.dispatch_thread_groups(
                MTLSize::new(size[0].div_ceil(16).into(), size[1].div_ceil(16).into(), 1),
                MTLSize::new(16, 16, 1),
            );
            c.end_encoding();
            s.ran.check = true;
        }
        s.post_us = started.elapsed().as_secs_f64() * 1e6;
        s.cmd = Some(cmd.to_owned());
        s.state = State::Submitted;
        self.cur = None;
    }

    fn tick_ms(&self) -> f64 {
        let (Some(d), Some((t0, g0))) = (self.device.as_ref(), self.clock) else {
            return f64::NAN;
        };
        let (mut cpu, mut gpu) = (0u64, 0u64);
        d.sample_timestamps(&mut cpu, &mut gpu);
        let ticks = gpu.saturating_sub(g0);
        if ticks == 0 {
            return f64::NAN;
        }
        t0.elapsed().as_secs_f64() * 1e3 / ticks as f64
    }

    /// Read back one submitted slot and write its rows.
    fn harvest(&mut self, i: usize) {
        if self.slots[i].state != State::Submitted {
            self.slots[i].state = State::Idle;
            return;
        }
        let Some(cmd) = self.slots[i].cmd.take() else {
            self.slots[i].state = State::Idle;
            return;
        };
        self.slots[i].state = State::Idle;
        match cmd.status() {
            MTLCommandBufferStatus::Completed => {}
            MTLCommandBufferStatus::Error => {
                self.sum.errors += 1;
                return;
            }
            MTLCommandBufferStatus::NotEnqueued | MTLCommandBufferStatus::Enqueued => {
                self.sum.unsubmitted += 1;
                return;
            }
            _ => {
                let t = Instant::now();
                cmd.wait_until_completed();
                self.slots[i].stall_us = t.elapsed().as_secs_f64() * 1e6;
                self.sum.stalls += 1;
                if cmd.status() != MTLCommandBufferStatus::Completed {
                    self.sum.errors += 1;
                    return;
                }
            }
        }
        if !self.out_tried {
            self.out_tried = true;
            self.out = Out::open();
        }
        let tick = self.tick_ms();
        let mode = self.cfg.mode;
        let (rows_all, probe_all) = (self.cfg.rows, self.cfg.all);
        let s = &self.slots[i];
        let n = s.n();
        let times = s.counters.as_ref().map(|c| {
            c.resolve_counter_range(NSRange {
                location: 0,
                length: SAMPLES,
            })
        });
        let span = |a: usize, ran: bool| -> f64 {
            match &times {
                Some(t) if ran && t[a] != 0 && t[a + 1] != 0 && t[a] != u64::MAX && t[a + 1] != u64::MAX => {
                    t[a + 1].saturating_sub(t[a]) as f64 * tick
                }
                _ => f64::NAN,
            }
        };
        let gpu = [
            span(0, s.ran.prepass),
            span(2, s.ran.prepass),
            span(4, s.ran.pyramid),
            span(6, s.ran.cull),
            span(8, s.ran.check),
        ];
        let culled = s.ran.cull;
        // SAFETY: the command buffer completed; n <= cap for every array.
        let (verdict, diag, vis, check) = unsafe {
            (
                std::slice::from_raw_parts(s.verdict.contents().cast::<u32>(), if culled { n } else { 0 }),
                std::slice::from_raw_parts(s.diag.contents().cast::<[f32; 4]>(), if culled { n } else { 0 }),
                std::slice::from_raw_parts(
                    s.vis.contents().cast::<u64>(),
                    if s.ran.probe { n.min(VIS_CAP) } else { 0 },
                ),
                std::slice::from_raw_parts(s.check.contents().cast::<u32>(), 4),
            )
        };
        let mut class = [0u64; 5];
        let (mut tris, mut tris_cand, mut misjudged, mut hidden, mut tris_hidden, mut unverified) =
            (0u64, 0u64, 0u64, 0u64, 0u64, 0u64);
        let mut bad = Vec::new();
        let mut rows = Vec::new();
        for k in 0..n {
            let q = s.meta[k];
            let t = u64::from((q.end - q.start) / 3);
            tris += t;
            let Some(&v) = verdict.get(k) else { continue };
            class[v.min(4) as usize] += 1;
            let cand = v == 4;
            if cand {
                tris_cand += t;
            }
            let probed = k < vis.len() && (cand || probe_all);
            let samples = vis.get(k).copied().filter(|_| probed);
            if cand && s.ran.probe && !probed {
                unverified += 1;
            }
            let wrong = cand && samples.is_some_and(|c| c > 0);
            if wrong {
                misjudged += 1;
                bad.push(k);
            }
            if samples == Some(0) {
                hidden += 1;
                tris_hidden += t;
            }
            if cand || rows_all || wrong {
                let dg = diag[k];
                rows.push(format!(
                    "{},{},{k},{},{},{},{t},{v},{:e},{:e},{},{},{},{}",
                    s.seq,
                    s.frame,
                    q.page,
                    q.tile,
                    q.run,
                    dg[0],
                    dg[1],
                    dg[2],
                    dg[3],
                    samples.map_or("".into(), |c| c.to_string()),
                    u8::from(wrong)
                ));
            }
        }
        // O05 witness: this frame's positive control and the GPU-written
        // probe arguments. Without both, no zero in this frame proves anything.
        let probed_frame = s.ran.probe;
        let witness = if s.ran.witness {
            let at = (s.vis.length() / 8).saturating_sub(1) as usize;
            // SAFETY: the command buffer completed; `at` is inside the buffer.
            Some(unsafe { *s.vis.contents().cast::<u64>().add(at) })
        } else {
            None
        };
        let args_bad = if culled && probed_frame {
            // SAFETY: the command buffer completed; n <= cap entries.
            let args = unsafe { std::slice::from_raw_parts(s.probe_args.contents().cast::<Args>(), n) };
            (0..vis.len())
                .filter(|&k| {
                    let q = s.meta[k];
                    let want = if verdict[k] == 4 || probe_all { q.end - q.start } else { 0 };
                    let a = args[k];
                    a.index_count != want
                        || a.instance_count != 1
                        || a.index_start != q.start
                        || a.base_vertex != 0
                        || a.base_instance != 0
                })
                .count() as u64
        } else {
            0
        };
        let witness_bad = probed_frame && (witness.map_or(true, |c| c == 0) || args_bad > 0);
        if witness_bad {
            unverified = class[4];
        }
        // Original merged batches entirely made of candidates, and the draw
        // count left if candidates were removed and the rest re-merged.
        let (mut whole, mut remerge) = (0u64, 0u64);
        if culled {
            let mut k = 0;
            while k < n {
                let run = s.meta[k].run;
                let mut all_cand = true;
                let mut j = k;
                while j < n && s.meta[j].run == run {
                    all_cand &= verdict[j] == 4;
                    j += 1;
                }
                whole += u64::from(all_cand && s.meta[k].end > s.meta[k].start);
                k = j;
            }
            let mut last: Option<(u32, u32)> = None;
            for k in 0..n {
                let q = s.meta[k];
                if verdict[k] == 4 || q.end == q.start {
                    continue;
                }
                if last.map_or(true, |(p, end)| p != q.page || end != q.start) {
                    remerge += 1;
                }
                last = Some((q.page, q.end));
            }
        }
        let checked = s.ran.check;
        let row = format!(
            "{},{},{},{},{},{},{n},{tris},{},{},{},{},{},{tris_cand},{},{},{},{},{},{},{},{},{},{},{},{},{:.5},{:.5},{:.5},{:.5},{:.5},{:.1},{:.1},{:.1},{},{},{},{}\n",
            s.seq,
            s.frame,
            u8::from(s.measured),
            mode.name(),
            s.size[0],
            s.size[1],
            class[0],
            class[1],
            class[2],
            class[3],
            class[4],
            s.runs,
            if culled { whole.to_string() } else { "".into() },
            if culled { remerge.to_string() } else { "".into() },
            vis.len(),
            if s.ran.probe { misjudged.to_string() } else { "".into() },
            if s.ran.probe { hidden.to_string() } else { "".into() },
            if s.ran.probe { tris_hidden.to_string() } else { "".into() },
            if s.ran.probe { unverified.to_string() } else { "".into() },
            if checked { check[0].to_string() } else { "".into() },
            if checked { check[1].to_string() } else { "".into() },
            if checked { check[2].to_string() } else { "".into() },
            s.drawn_indirect,
            gpu[0],
            gpu[1],
            gpu[2],
            gpu[3],
            gpu[4],
            s.pre_us,
            s.post_us,
            s.stall_us,
            s.fallback.as_deref().unwrap_or("").replace(',', ";"),
            u8::from(self.poisoned || misjudged > 0),
            witness.map_or(String::new(), |c| c.to_string()),
            if culled && probed_frame { args_bad.to_string() } else { String::new() }
        );
        let (seq, frame) = (s.seq, s.frame);
        let details: Vec<String> = bad
            .iter()
            .map(|&k| {
                let q = s.meta[k];
                format!(
                    "seq {seq} frame {frame} entry {k} page {} tile {} tris {} samples {} zmax {:e} hizmin {:e} level {}",
                    q.page,
                    q.tile,
                    (q.end - q.start) / 3,
                    vis[k],
                    diag[k][0],
                    diag[k][1],
                    diag[k][2]
                )
            })
            .collect();
        let drift = checked && check[1] > 0;
        let check_line = drift.then(|| format!("DEPTH05 PREPASS DRIFT seq {seq} frame {frame}: {} px nearer than main beyond tolerance, {} px nearer at all", check[1], check[0]));
        // Totals.
        self.sum.harvested += 1;
        self.sum.entries += n as u64;
        self.sum.tris += tris;
        self.sum.cand += class[4];
        self.sum.tris_cand += tris_cand;
        self.sum.runs += u64::from(self.slots[i].runs);
        self.sum.runs_cand_whole += whole;
        self.sum.probes += vis.len() as u64;
        self.sum.misjudged += misjudged;
        self.sum.unverified += unverified;
        self.sum.args_bad += args_bad;
        if probed_frame {
            if witness_bad {
                self.sum.witness_fail += 1;
                if self.sum.witness_fail <= 8 {
                    eprintln!("DEPTH05 WITNESS seq {seq} frame {frame}: witness {witness:?} args_bad {args_bad}; candidates unverified");
                }
            } else {
                self.sum.witnessed += 1;
            }
        }
        if checked {
            self.sum.check_bad += u64::from(check[0]);
            self.sum.check_drift += u64::from(check[1]);
        }
        for (j, g) in gpu.iter().enumerate() {
            if g.is_finite() {
                self.sum.gpu[j] += g;
                self.sum.gpu_n[j] += 1;
            }
        }
        if let Some(line) = &check_line {
            eprintln!("{line}");
        }
        if misjudged > 0 {
            self.poisoned = true;
        }
        for d in &details {
            eprintln!("DEPTH05 MISJUDGE {d}");
        }
        if let Some(out) = self.out.as_mut() {
            let _ = out.frames.write_all(row.as_bytes());
            for r in &rows {
                let _ = writeln!(out.batches, "{r}");
            }
            if !details.is_empty() {
                if let Ok(mut f) = File::options().append(true).create(true).open(&out.misjudge) {
                    for d in &details {
                        let _ = writeln!(f, "{d}");
                    }
                }
            }
            out.rows += 1;
            if out.rows % 30 == 0 {
                let _ = out.frames.flush();
                let _ = out.batches.flush();
            }
        }
    }
}
impl Drop for Depth05 {
    fn drop(&mut self) {
        if self.cfg.mode == Mode::Off {
            return;
        }
        if let Some(i) = self.cur.take() {
            self.slots[i].state = State::Idle;
            self.sum.abandoned += 1;
        }
        let mut order: Vec<usize> = (0..self.slots.len()).collect();
        order.sort_by_key(|&i| self.slots[i].seq);
        for i in order {
            self.harvest(i);
        }
        let s = &self.sum;
        let mean = |j: usize| if s.gpu_n[j] > 0 { s.gpu[j] / s.gpu_n[j] as f64 } else { f64::NAN };
        let text = format!(
            "DEPTH05 summary mode {} check {} all {} snapshots {} harvested {} entries {} tris {} cand {} tris_cand {} runs {} runs_cand_whole {} probes {} misjudged {} unverified {} check_bad {} check_drift {} fallbacks {} abandoned {} errors {} unsubmitted {} stalls {} mean_gpu_ms pre_v {:.5} pre_f {:.5} pyramid {:.5} cull {:.5} check {:.5} poisoned {} disabled {:?} witnessed {} witness_fail {} args_bad {}",
            self.cfg.mode.name(),
            self.cfg.check,
            self.cfg.all,
            s.snapshots,
            s.harvested,
            s.entries,
            s.tris,
            s.cand,
            s.tris_cand,
            s.runs,
            s.runs_cand_whole,
            s.probes,
            s.misjudged,
            s.unverified,
            s.check_bad,
            s.check_drift,
            s.fallbacks,
            s.abandoned,
            s.errors,
            s.unsubmitted,
            s.stalls,
            mean(0),
            mean(1),
            mean(2),
            mean(3),
            mean(4),
            self.poisoned,
            self.disabled,
            s.witnessed,
            s.witness_fail,
            s.args_bad
        );
        eprintln!("{text}");
        if let Some(out) = self.out.as_mut() {
            let _ = out.frames.flush();
            let _ = out.batches.flush();
            if let Ok(mut f) = File::options().write(true).create_new(true).open(&out.summary) {
                let _ = writeln!(f, "{text}");
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tile(center: Vec3, far: std::ops::Range<u32>) -> Tile {
        Tile {
            center,
            radius: 1.,
            reach: f32::INFINITY,
            id: 0,
            far,
        }
    }
    /// Reverse-Z perspective like the renderer: near 0.5 m maps to 1, infinity to 0.
    fn camera(eye: Vec3, at: Vec3, w: u32, h: u32) -> Mat4 {
        let proj = Mat4::perspective_infinite_reverse_rh(1.0, w as f32 / h as f32, 0.5);
        proj * Mat4::look_at_rh(eye, at, Vec3::Y)
    }
    fn pyramid(depth: &[f32], size: [u32; 2]) -> (Vec<[u32; 4]>, Vec<Vec<f32>>) {
        let (levels, _) = layout(size);
        let mut out: Vec<Vec<f32>> = Vec::new();
        for (l, r) in levels.iter().enumerate() {
            let (sw, sh) = if l == 0 { (size[0], size[1]) } else { (levels[l - 1][2], levels[l - 1][3]) };
            let src = |x: u32, y: u32| if l == 0 { depth[(y * size[0] + x) as usize] } else { out[l - 1][(y * sw + x) as usize] };
            let mut v = vec![0f32; (r[2] * r[3]) as usize];
            for y in 0..r[3] {
                for x in 0..r[2] {
                    let (x0, y0) = (2 * x, 2 * y);
                    let (x1, y1) = ((x0 + 1).min(sw - 1), (y0 + 1).min(sh - 1));
                    v[(y * r[2] + x) as usize] = src(x0, y0).min(src(x1, y0)).min(src(x0, y1)).min(src(x1, y1));
                }
            }
            out.push(v);
        }
        (levels, out)
    }

    #[test]
    fn config_is_strict_and_defaults_off() {
        assert_eq!(parse(None).unwrap(), Config::OFF);
        assert_eq!(parse(Some("off")).unwrap(), Config::OFF);
        assert_eq!(parse(Some("observe+check+all")).unwrap().mode, Mode::Observe);
        assert!(parse(Some("skip")).is_err());
        assert!(parse(Some("depth+check")).is_err());
        assert!(parse(Some("observe+fast")).is_err());
        assert!(Mode::Null.cull() && !Mode::NullRun.prepass() && !Mode::Depth.pyramid());
    }
    #[test]
    fn displaced_parts_match_place() {
        for p in [4., 6., 10., 57., 70., 83., 87., 88., f32::NAN] {
            assert!(displaced(p), "{p}");
        }
        for p in [0., 1., 3., 3.5, 7., 8., 9., 58., 69., 84., 85., 86., 89., 90., 91.] {
            assert!(!displaced(p), "{p}");
        }
        assert_eq!(gpu_part(3.5), 3.5);
        assert_eq!(gpu_part(200.), 3.5);
        assert_eq!(gpu_part(4.7), 4.);
    }
    #[test]
    fn atlas_levels_cover_every_pixel_without_overlap() {
        for size in [[1536, 1081], [2853, 2007], [2048, 1440], [1, 1], [3, 7]] {
            let (levels, extent) = layout(size);
            let (mut w, mut h) = (size[0], size[1]);
            for (l, r) in levels.iter().enumerate() {
                assert_eq!([r[2], r[3]], [w.div_ceil(2), h.div_ceil(2)]);
                assert!(r[0] + r[2] <= extent[0] && r[1] + r[3] <= extent[1]);
                // Last texel reaches the last pixel of the target.
                assert!(((size[0] - 1) >> (l + 1)) < r[2] && ((size[1] - 1) >> (l + 1)) < r[3]);
                for q in &levels[..l] {
                    let apart = r[0] >= q[0] + q[2] || q[0] >= r[0] + r[2] || r[1] >= q[1] + q[3] || q[1] >= r[1] + r[3];
                    assert!(apart, "{size:?} level {l}");
                }
                (w, h) = (r[2], r[3]);
            }
            let top = levels.last().unwrap();
            assert_eq!([top[2], top[3]], [1, 1]);
        }
    }
    #[test]
    fn entry_is_padded_relative_and_flags_unknown() {
        let t = tile(Vec3::ZERO, 30..60);
        let e = entry(&[10., 0., 10., 20., 40., 30., 0.], &t, Vec3::new(10., 0., 10.));
        assert!(e.lo[0] < 0. && e.hi[1] > 40. && e.flags == 0 && e.start == 30 && e.count == 30);
        assert_eq!(entry(&[0., 0., 0., 1., 1., 1., 1.], &t, Vec3::ZERO).flags, 1);
        assert_eq!(entry(&[1., 0., 0., 0., 1., 1., 0.], &t, Vec3::ZERO).flags, 1);
        assert_eq!(entry(&[f32::NAN, 0., 0., 1., 1., 1., 0.], &t, Vec3::ZERO).flags, 1);
    }
    /// A wall at 200 m (top 60 m, eye 20 m) hides a box at 400 m; a box at
    /// 150 m, a box rising above the wall's sight line, a box behind the eye,
    /// an unknown box and a box reaching the wall depth do not.
    #[test]
    fn verdicts_are_conservative_against_brute_force() {
        let size = [96u32, 64u32];
        let eye = Vec3::new(0., 20., 0.);
        let vp = camera(eye, Vec3::new(0., 20., -1.), size[0], size[1]);
        // Wall z = -200 from y = -50 to y = 60 (relative to the origin at 0).
        let wall_top = 60.;
        let mut depth = vec![0f32; (size[0] * size[1]) as usize];
        let inv = vp.inverse();
        for y in 0..size[1] {
            for x in 0..size[0] {
                let ndc = [(x as f32 + 0.5) / size[0] as f32 * 2. - 1., 1. - (y as f32 + 0.5) / size[1] as f32 * 2.];
                let near = inv.project_point3(Vec3::new(ndc[0], ndc[1], 1.));
                let far = inv.project_point3(Vec3::new(ndc[0], ndc[1], 0.001));
                let dir = (far - near).normalize();
                if dir.z < 0. {
                    let t = (-200. - near.z) / dir.z;
                    let p = near + dir * t;
                    if p.y <= wall_top {
                        let c = vp * p.extend(1.);
                        depth[(y * size[0] + x) as usize] = c.z / c.w;
                    }
                }
            }
        }
        let (levels, pyr) = pyramid(&depth, size);
        let hiz = |l: usize, x: u32, y: u32| pyr[l][(y * levels[l][2] + x) as usize];
        let t = tile(Vec3::ZERO, 0..3);
        let cases = [
            ([-10., 0., -420., 10., 30., -400., 0.], 4),
            ([-10., 0., -160., 10., 30., -150., 0.], 3),
            ([-10., 50., -420., 10., 200., -400., 0.], 3),
            ([-10., 0., 10., 10., 30., 30., 0.], 1),
            ([-10., 0., -420., 10., 30., -400., 1.], 0),
            ([-10., 0., -200.01, 10., 30., -199.99, 0.], 3),
        ];
        for (b, want) in cases {
            let e = entry(&b, &t, Vec3::ZERO);
            let (v, zmax, m) = verdict(&e, vp, size, &levels, hiz);
            assert_eq!(v, want, "{b:?} zmax {zmax} hiz {m}");
            if v == 4 {
                // Every sampled point of the box is strictly behind the wall depth.
                for i in 0..2000 {
                    let f = |k: u32| ((i * 7919 + k * 104729) % 1000) as f32 / 999.;
                    let p = Vec3::new(b[0] + (b[3] - b[0]) * f(1), b[1] + (b[4] - b[1]) * f(2), b[2] + (b[5] - b[2]) * f(3));
                    let c = vp * p.extend(1.);
                    let n = c.truncate() / c.w;
                    let px = (((n.x * 0.5 + 0.5) * size[0] as f32) as u32).min(size[0] - 1);
                    let py = (((0.5 - n.y * 0.5) * size[1] as f32) as u32).min(size[1] - 1);
                    assert!(n.z < depth[(py * size[0] + px) as usize]);
                }
            }
        }
    }
}
