//! C5 (r11): Partition-local 16-bit indexing with `base_vertex` for Dev Arc07,
//! adding full `C6/r7` + `C6/r8`, `C1/r8`, `C2/r7`, and `C4/r4` / future `C4/r5`
//! feature-level compatibility while preserving R9/R10 runtime partitioning, upload,
//! draw, and verification logic byte-for-byte intact:
//! - `C6/r7` & `C6/r8` parity: `apply.py` verifies matching `(order.rs, gate.rs)` pairs
//!   and exact `C6/{r4..r8}/patch.py::about(root, switch)` sync (`c6_{page,key}_here.rs`),
//!   rejecting mixed page/key gates, cross-version order/gate mismatches, stale `here.rs`,
//!   and comment tampering; runtime policy aligns with `C6/r8` `order::rival()` on
//!   `SKY261_A6R*` and `SKY261_C6_B6` plus the 6 unified off-words.
//! - `C1/r8` & `C2/r7` & `C4/r4..r5` parity: `apply.py` rejects both `B1/r6+ staged`
//!   (`CE-CN8-3`) and `B1/C4 daily` fixed hosts, preserves CN13 `CE-CN13-3` comment-stripped
//!   exact Rust range parsing (`FORMAT_VERSION = 11`, pointing to `jobs/C1/r8/` & `jobs/C2/r7/`),
//!   and detects `C4` hooks from comment-stripped sources without hardcoding `C4/r4` bytes.
//! - R9/R10 runtime logic (`build_partitions`, `emit_draws`, `should_skip_small_page`,
//!   `verify_plan` compact `TileOwner`, `try_upload`, `select`, `WiringFlags`, and
//!   single-line `C1` `DrawDomain` contract) preserved verbatim; `FORMAT_VERSION = 11`.
//!
//! Standalone CPU self-test (no cargo / no GPU):
//!   rustc --edition=2021 -O -D warnings -C codegen-units=1 --cfg c5_standalone --test c5_local_index.rs -o ./c5_r11_test && RUST_TEST_THREADS=1 ./c5_r11_test

#![forbid(unsafe_code)]
#![allow(dead_code)]

use std::collections::HashMap;
use std::ops::Range;

/// Metal reserves `0xFFFF` (65535) in 16-bit index buffers for primitive restart.
pub const PRIMITIVE_RESTART_U16: u16 = u16::MAX;
/// Highest valid local 16-bit vertex index (`0..=65534`).
pub const MAX_LOCAL_INDEX: u16 = u16::MAX - 1;
/// Maximum distinct vertices per `u16` partition (`65,535`, indices `0..=65534`).
pub const MAX_PART_VERTS: usize = PRIMITIVE_RESTART_U16 as usize;
/// Default local sharing window (in corners), aligned with D04 rigor20 (`NEAR = 96`).
pub const DEFAULT_WINDOW_CORNERS: usize = 96;
/// Format version included in cache/content stamps.
pub const FORMAT_VERSION: u32 = 11;

/// Raw 44-byte `Vertex` bit representation (11 x `u32`).
pub type RawVertexBits = [u32; 11];

/// One contiguous index sub-range sharing a single `base_vertex` in the vertex buffer.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct IndexPartition {
    pub indices: Range<u32>,
    pub base_vertex: i32,
    pub vertex_count: u32,
}

/// Vertex sharing policy applied while partitioning into local `u16` + `base_vertex`.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ShareMode {
    /// Pure index partitioner: never merges vertices that had distinct source IDs.
    /// Required for composing cleanly on top of C1, C4, or C4/lean.
    Reindex,
    /// D04-P compatible: exact 44 B vertex dedup strictly within each tile/group
    /// (zero cross-tile sharing), packed into shared `base_vertex` partitions.
    TileDedup,
    /// D04 partition-local: exact 44 B vertex dedup within each `<= 65,535`-vertex
    /// partition; reset at every partition boundary.
    PartDedup,
    /// C4-compatible bounded local-window exact dedup (within `window` corners,
    /// never crossing partition boundaries; original shared vertices always kept).
    WindowDedup { window: usize, isolate_tiles: bool },
}

/// Mesh scope enabled by `SKY261_C5`.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Scope {
    /// Kovik `FacadeVertex` district pages (`places[1..]`).
    Facades,
    /// Static/vehicle meshes (`places`, `land`, `aircraft`), excluding streamed
    /// near-terrain tree-tail meshes so streaming residency stays invariant.
    AllStatic,
}

/// Parsed runtime configuration for `SKY261_C5`.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Config {
    pub mode: ShareMode,
    pub scope: Scope,
    pub continuous_oversized: bool,
    /// Attribution control (`*_u32` arms): keep identical `plan.source`,
    /// `partitions`, and `base_vertex` draw sequence, but upload indices as
    /// `Uint32` instead of `Uint16` to isolate pure index-width GPU impact.
    pub force_u32_control: bool,
    pub verbose: bool,
}

impl Config {
    pub fn new(mode: ShareMode, scope: Scope) -> Self {
        Self {
            mode,
            scope,
            continuous_oversized: true,
            force_u32_control: false,
            verbose: false,
        }
    }
}

/// Complete partitioning parameters included in the dynamic-world cache stamp
/// (`DynamicWorldCache.md` §3: stamp must bind real inputs including glass boundary,
/// tile/partition configuration, and scene generation).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct PartitionSpec {
    pub mode: ShareMode,
    pub continuous_oversized: bool,
    pub max_part_verts: usize,
    pub tail_vertex_start: Option<u32>,
    pub orig_glass_start: u32,
    pub scene_generation: u64,
}

impl PartitionSpec {
    pub fn new(
        mode: ShareMode,
        continuous_oversized: bool,
        tail_vertex_start: Option<u32>,
        orig_glass_start: u32,
    ) -> Self {
        Self {
            mode,
            continuous_oversized,
            max_part_verts: MAX_PART_VERTS,
            tail_vertex_start,
            orig_glass_start,
            scene_generation: 0,
        }
    }
}

/// Compile/wire-time & per-page C1 domain flags passed into `c5_local_index::try_upload`
/// by `C5/r11/apply.py` so runtime checks prevent wrong-vertex reads or fake-on combinations.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct WiringFlags {
    /// True iff `gpu.rs` passes `c1_draw.as_deref()` into `c5_local_index::try_upload`.
    pub c1_wired: bool,
    /// True iff C1/r4 (`use city261::DrawDomain as _;`) marked `c1_draw.is_dense() == true`
    /// for this page; when true, C5 MUST unconditionally abandon `try_upload`.
    pub c1_dense: bool,
    /// True iff `gpu.rs` has `mod c4261;` (`jobs/C4`, `C4/r2`, or `C4/r3`).
    pub c4_gpu_wired: bool,
    /// True iff `world/kovik.rs` has `mod c4window;` (`jobs/C4/lean`, `C4/r2`, or `C4/r3`).
    pub c4_lean_wired: bool,
    /// True iff `world/kovik.rs` has `C4/r2` level 3/4 decode hooks (`decode_local`/`decode_tile`).
    pub c4_r2_wired: bool,
    /// True iff `world/kovik.rs` has `C4/r3` level 5 decode hook (`decode_plane`).
    pub c4_r3_wired: bool,
    /// True iff `D2` extra/supplementary draws in `gpu.rs` use `page.draw_indexed` (R1, compact, or R2).
    pub d2_wired: bool,
    /// True iff `D2/r2` main & mirror `cmd.ix` draws in `gpu.rs` use `page.draw_indexed`.
    pub d2_r2_wired: bool,
    /// True iff `A6`'s `a6_far` draw in `gpu.rs` uses `far.draw_indexed`.
    pub a6_wired: bool,
    /// True iff `A5` (`mod facade_importance_gpu;`) is wired into `gpu.rs`.
    pub a5_wired: bool,
}

/// Snapshot of sibling environment variables for deterministic compatibility checks.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct SiblingEnv {
    pub sky261_a: Option<String>,
    pub sky261_a1: Option<String>,
    pub sky261_a5: Option<String>,
    pub sky261_a6: Option<String>,
    pub sky261_a6r: Option<String>,
    pub sky261_a6r2: Option<String>,
    pub sky261_a6r3: Option<String>,
    pub sky261_a6r4: Option<String>,
    pub sky261_a6r5: Option<String>,
    pub sky261_a6r6: Option<String>,
    pub sky261_a6r7: Option<String>,
    pub sky261_a6r8: Option<String>,
    pub sky261_a6r9: Option<String>,
    /// Any additional `SKY261_A6R<digits>` switch (e.g. future `SKY261_A6R10+`),
    /// excluding non-switch trace/log suffixes like `SKY261_A6R*_TRACE`.
    pub sky261_a6r_extra: Vec<(String, String)>,
    pub sky261_b: Option<String>,
    pub sky261_b_base: Option<String>,
    pub sky261_b5: Option<String>,
    pub sky261_b6: Option<String>,
    pub sky261_c: Option<String>,
    pub sky261_c_survey: Option<String>,
    pub sky261_c1_io: Option<String>,
    pub sky261_c2: Option<String>,
    pub sky261_c4: Option<String>,
    pub sky261_c4_io: Option<String>,
    pub sky261_c6: Option<String>,
    pub sky261_c6_page: Option<String>,
    pub sky261_c6_key: Option<String>,
    pub sky261_c6_b6: Option<String>,
    pub sky261_d2: Option<String>,
    pub sky261_house: Option<String>,
    pub sky261_window: Option<String>,
}

impl SiblingEnv {
    pub fn from_process() -> Self {
        let get = |k: &str| std::env::var_os(k).map(|v| v.to_string_lossy().into_owned());
        Self {
            sky261_a: get("SKY261_A"),
            sky261_a1: get("SKY261_A1"),
            sky261_a5: get("SKY261_A5"),
            sky261_a6: get("SKY261_A6"),
            sky261_a6r: get("SKY261_A6R"),
            sky261_a6r2: get("SKY261_A6R2"),
            sky261_a6r3: get("SKY261_A6R3"),
            sky261_a6r4: get("SKY261_A6R4"),
            sky261_a6r5: get("SKY261_A6R5"),
            sky261_a6r6: get("SKY261_A6R6"),
            sky261_a6r7: get("SKY261_A6R7"),
            sky261_a6r8: get("SKY261_A6R8"),
            sky261_a6r9: get("SKY261_A6R9"),
            sky261_a6r_extra: {
                let mut extra: Vec<(String, String)> = std::env::vars_os()
                    .filter_map(|(k, v)| {
                        let ks = k.to_string_lossy();
                        let rest = ks.strip_prefix("SKY261_A6R")?;
                        if !rest.is_empty()
                            && rest.bytes().all(|b| b.is_ascii_digit())
                            && !matches!(
                                ks.as_ref(),
                                "SKY261_A6R2"
                                    | "SKY261_A6R3"
                                    | "SKY261_A6R4"
                                    | "SKY261_A6R5"
                                    | "SKY261_A6R6"
                                    | "SKY261_A6R7"
                                    | "SKY261_A6R8"
                                    | "SKY261_A6R9"
                            )
                        {
                            Some((ks.into_owned(), v.to_string_lossy().into_owned()))
                        } else {
                            None
                        }
                    })
                    .collect();
                extra.sort();
                extra
            },
            sky261_b: get("SKY261_B"),
            sky261_b_base: get("SKY261_B_BASE"),
            sky261_b5: get("SKY261_B5"),
            sky261_b6: get("SKY261_B6"),
            sky261_c: get("SKY261_C"),
            sky261_c_survey: get("SKY261_C_SURVEY"),
            sky261_c1_io: get("SKY261_C1_IO"),
            sky261_c2: get("SKY261_C2"),
            sky261_c4: get("SKY261_C4"),
            sky261_c4_io: get("SKY261_C4_IO"),
            sky261_c6: get("SKY261_C6"),
            sky261_c6_page: get("SKY261_C6_PAGE"),
            sky261_c6_key: get("SKY261_C6_KEY"),
            sky261_c6_b6: get("SKY261_C6_B6"),
            sky261_d2: get("SKY261_D2"),
            sky261_house: get("SKY261_HOUSE"),
            sky261_window: get("SKY261_WINDOW"),
        }
    }
}

/// Unified Arc07-261 R4 off-switch predicate: `trim()` + ASCII case-insensitive
/// match of `"" | "0" | "off" | "base" | "false" | "none"` (aligned with C1/C2/C4/C6 R4).
pub fn is_inactive(v: Option<&str>) -> bool {
    match v {
        None => true,
        Some(s) => matches!(
            s.trim().to_ascii_lowercase().as_str(),
            "" | "0" | "off" | "base" | "false" | "none"
        ),
    }
}

fn is_c1_mode(s: &str) -> bool {
    matches!(s, "d04" | "plane" | "near" | "plane_strict")
}

/// Per-page compatibility decision returned by `evaluate_page_policy`.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum PageDecision {
    /// Proceed using the mesh's own `&m.indices` (standalone C5, or C4/lean + C5 reindex).
    UseMeshIndices,
    /// Proceed using C1's remapped `c1_draw` indices (`C1 + C5 reindex`).
    UseC1Indices,
    /// Page is legitimately outside the configured `Scope` (silent skip, not an error).
    SkipOutOfScope,
}

/// Exact runtime predicate matching `try_upload`'s small-page bypass (CT6 #1):
/// returns `true` iff `try_upload` skips C5 re-upload on this page because:
/// - `mode == ShareMode::Reindex`,
/// - `decision != PageDecision::UseC1Indices` (C1+C5 still compacts active vertices on small
///   pages, so ALL 4 C1 modes hit C5 on small pages too!), and
/// - all referenced indices already fit in Metal's non-restart `u16` range (`0..=65534`),
///   i.e. `vertex_count < 65_536` or (`vertex_count == 65_536` and every index `< 65_535`).
#[inline]
pub fn should_skip_small_page(
    mode: ShareMode,
    decision: PageDecision,
    vertex_count: usize,
    ix_src: &[u32],
) -> bool {
    if mode != ShareMode::Reindex || decision == PageDecision::UseC1Indices {
        return false;
    }
    vertex_count < 65_536 || (vertex_count == 65_536 && ix_src.iter().all(|&i| i < 65_535))
}

/// Evaluate mutual exclusion and anti-fake-on rules for one `Geometry::page` call.
pub fn evaluate_page_policy(
    cfg: Config,
    env: &SiblingEnv,
    wiring: WiringFlags,
    facade: bool,
    is_city_base: bool,
    has_c1_override: bool,
) -> Result<PageDecision, String> {
    // -1. C1/r4 explicit dense domain (`c1_draw.is_dense()`): unconditionally refuse
    //     C5 upload so C5 can NEVER index `m.vertices` with C1's dense/compacted IDs
    //     or overwrite C1's dense vertex buffer!
    if wiring.c1_dense {
        return Err(
            "C1/r4 reported c1_draw.is_dense() == true (dense/compacted vertex domain; unconditionally abandoning C5 upload)"
                .into(),
        );
    }

    // 0. A5 (`SKY261_A5`): MUST fall back to original non-C5 path whenever A5 is active!
    //    `facade_importance_gpu.rs` builds its sidecar `ext_buffer` using original
    //    vertex IDs and original `small_indices` width (u32 on large pages), yet binds
    //    `page.index_format` (which C5 changes to u16) and submits both `ext_buffer`
    //    and `page.i` with hardcoded `base_vertex = 0`. Even `*_u32` control arms
    //    would read wrong vertices on partition > 0 under `base_vertex = 0`.
    if !is_inactive(env.sky261_a5.as_deref()) {
        return Err(format!(
            "incompatible with active SKY261_A5={} (A5 draws page.i and u32 sidecar with base_vertex=0 and page.index_format; C5 must fall back to original)",
            env.sky261_a5.as_deref().unwrap_or("")
        ));
    }

    // 0b. HOUSE & WINDOW (`SKY261_HOUSE`, `SKY261_WINDOW`, A1 R2/R3):
    //     `house261.rs` builds a Uint32 compact index buffer from original `m.indices`
    //     and draws with `base_vertex = 0`, AND `house261::conflicts()` disables itself
    //     whenever `SKY261_C5` is set. Explicitly refuse simultaneous activation to
    //     prevent both base=0 vertex corruption and silent HOUSE/WINDOW fake-on.
    if !is_inactive(env.sky261_house.as_deref()) {
        return Err(format!(
            "mutually exclusive with active SKY261_HOUSE={} (house261 uses original-ID u32 buffer with base_vertex=0 and yields to SKY261_C5)",
            env.sky261_house.as_deref().unwrap_or("")
        ));
    }
    if !is_inactive(env.sky261_window.as_deref()) {
        return Err(format!(
            "mutually exclusive with active SKY261_WINDOW={} (house261 window mode uses original-ID u32 buffer with base_vertex=0 and yields to SKY261_C5)",
            env.sky261_window.as_deref().unwrap_or("")
        ));
    }

    // 0c. C6 family (`SKY261_C6`, `SKY261_C6_PAGE`, `SKY261_C6_KEY`, `SKY261_C6_B6`):
    //     When `c6_{key,page}_here.rs` is synced (contains `"SKY261_C5"` in `YIELD`),
    //     C5 yields to C6 so `c6_page`/`c6_key` owns the page (`c6_key` swaps to a
    //     first-corner provoking-vertex shader), while `c6`/`c6_b6` operate on B1
    //     clusters. Explicitly refuse simultaneous activation to prevent fake-on or
    //     vertex/first-corner corruption.
    for (name, val) in [
        ("SKY261_C6", env.sky261_c6.as_deref()),
        ("SKY261_C6_PAGE", env.sky261_c6_page.as_deref()),
        ("SKY261_C6_KEY", env.sky261_c6_key.as_deref()),
        ("SKY261_C6_B6", env.sky261_c6_b6.as_deref()),
    ] {
        if !is_inactive(val) {
            return Err(format!(
                "mutually exclusive with active {name}={} (unset {name} to run C5, or unset SKY261_C5 to run C6)",
                val.unwrap_or("")
            ));
        }
    }

    // 1. B1 family (`SKY261_B`, `SKY261_B_BASE`, `SKY261_B5`, `SKY261_B6`):
    //    B1 replaces main-view `places` draws via cluster buffers, bypassing
    //    `Geometry::draw_indexed`, and B6 indexes per-vertex motion by original IDs.
    for (name, val) in [
        ("SKY261_B", env.sky261_b.as_deref()),
        ("SKY261_B_BASE", env.sky261_b_base.as_deref()),
        ("SKY261_B5", env.sky261_b5.as_deref()),
        ("SKY261_B6", env.sky261_b6.as_deref()),
    ] {
        if !is_inactive(val) {
            return Err(format!(
                "incompatible with active {name}={} (B1/B5/B6 cluster path bypasses Geometry::draw_indexed; disable {name} to run C5)",
                val.unwrap_or("")
            ));
        }
    }

    // 1b. C4_IO (`SKY261_C4_IO=pack|span`) & C1_IO (`SKY261_C1_IO=pack`):
    //     alternative single-upload u16 paths. Reject simultaneous activation
    //     explicitly so neither IO path is silently fake-on alongside `SKY261_C5`.
    if !is_inactive(env.sky261_c4_io.as_deref()) {
        return Err(format!(
            "mutually exclusive with active SKY261_C4_IO={} (unset SKY261_C4_IO to run C5, or unset SKY261_C5 to run C4_IO)",
            env.sky261_c4_io.as_deref().unwrap_or("")
        ));
    }
    if !is_inactive(env.sky261_c1_io.as_deref()) {
        return Err(format!(
            "mutually exclusive with active SKY261_C1_IO={} (unset SKY261_C1_IO to run C5, or unset SKY261_C5 to run C1_IO)",
            env.sky261_c1_io.as_deref().unwrap_or("")
        ));
    }

    // 1c. C2 (`SKY261_C2`): `cache261_store.rs` yields to `SKY261_C5`; explicitly
    //     refuse simultaneous activation so `SKY261_C2` is never silently fake-on.
    if !is_inactive(env.sky261_c2.as_deref()) {
        return Err(format!(
            "mutually exclusive with active SKY261_C2={} (C2 disk cache yields to SKY261_C5; unset SKY261_C2 to run C5)",
            env.sky261_c2.as_deref().unwrap_or("")
        ));
    }

    // 1d. A6 R2–R9+ (`SKY261_A6R`, `SKY261_A6R2`..`SKY261_A6R9`, plus any future
    //     `SKY261_A6R<digits>` in `sky261_a6r_extra`): `a6r*_gpu.rs` submits main-view
    //     draws on both `places[0]` and `a6r*.geo` with hardcoded `base_vertex = 0`
    //     (CN13 `CE-CN11-5` tightening).
    for (name, val) in [
        ("SKY261_A6R", env.sky261_a6r.as_deref()),
        ("SKY261_A6R2", env.sky261_a6r2.as_deref()),
        ("SKY261_A6R3", env.sky261_a6r3.as_deref()),
        ("SKY261_A6R4", env.sky261_a6r4.as_deref()),
        ("SKY261_A6R5", env.sky261_a6r5.as_deref()),
        ("SKY261_A6R6", env.sky261_a6r6.as_deref()),
        ("SKY261_A6R7", env.sky261_a6r7.as_deref()),
        ("SKY261_A6R8", env.sky261_a6r8.as_deref()),
        ("SKY261_A6R9", env.sky261_a6r9.as_deref()),
    ] {
        if !is_inactive(val) {
            return Err(format!(
                "incompatible with active {name}={} (a6r*_gpu.rs draws places[0] and a6r*.geo with base_vertex=0)",
                val.unwrap_or("")
            ));
        }
    }
    for (name, val) in &env.sky261_a6r_extra {
        if !is_inactive(Some(val.as_str())) {
            return Err(format!(
                "incompatible with active {name}={val} (a6r*_gpu.rs draws places[0] and a6r*.geo with base_vertex=0)"
            ));
        }
    }

    // 2. A1 (`SKY261_A` and alias `SKY261_A1`): off/base/full are compatible (`full`
    //    still draws via `page.draw_indexed`); selective modes (`glass`/`frame`/`skin`)
    //    bind a separate `Uint32` subset buffer indexing ORIGINAL vertex IDs with
    //    `base_vertex = 0`, which reads wrong vertices if C5 re-partitions `g.v`.
    //    CT5 P3 #4: `jobs/A1/sky261_a.rs:19` matches ONLY exact lowercase `"full"`.
    for (name, val) in [
        ("SKY261_A", env.sky261_a.as_deref()),
        ("SKY261_A1", env.sky261_a1.as_deref()),
    ] {
        if let Some(a) = val {
            if !is_inactive(Some(a)) && a != "full" {
                return Err(format!(
                    "incompatible with selective or non-canonical {name}={a:?} (A1 accepts only exact lowercase \"full\"; selective_draw indexes original vertex IDs with base_vertex=0)"
                ));
            }
        }
    }

    // 3. Scope check (`Scope::Facades` never touches `places[0]` or `a6_far`).
    if cfg.scope == Scope::Facades && !facade {
        return Ok(PageDecision::SkipOutOfScope);
    }

    // 4. Parse C1 & C4 sibling states.
    //    CRITICAL (CT4 §2 #2): ONLY the 6 unified off-words (`is_inactive`) trim + lowercase.
    //    Positive mode strings for `SKY261_C`, `SKY261_C_SURVEY`, and `SKY261_C4` MUST match
    //    the sibling parser's exact untrimmed values so e.g. `SKY261_C4=" decode_local "`
    //    (which `world/c4options.rs` treats as inactive level 0) can NEVER silently run C5 alone!
    let c1_facade_active = !is_inactive(env.sky261_c.as_deref());
    let c1_survey_active = !is_inactive(env.sky261_c_survey.as_deref());
    let c4_raw = env.sky261_c4.as_deref();
    let c4_active = !is_inactive(c4_raw);

    if c1_facade_active {
        let m = env.sky261_c.as_deref().unwrap_or("");
        if matches!(m, "compact" | "compact_strict") {
            return Err(format!(
                "SKY261_C={m} renumbers c1_draw against C1's internal source table (not m.vertices); use SKY261_C={} + SKY261_C5=reindex so C5 compacts vertices and converts indices to u16+base_vertex",
                if m == "compact" { "d04" } else { "plane_strict" }
            ));
        }
        if !is_c1_mode(m) {
            return Err(format!(
                "unrecognized SKY261_C={m:?} while SKY261_C5 is active (positive C1 modes require exact untrimmed match; refusing ambiguous/fake-on combination)"
            ));
        }
    }
    if c1_survey_active {
        let ms = env.sky261_c_survey.as_deref().unwrap_or("");
        if !is_c1_mode(ms) {
            return Err(format!(
                "unrecognized SKY261_C_SURVEY={ms:?} while SKY261_C5 is active (positive C1 modes require exact untrimmed match; refusing ambiguous/fake-on combination)"
            ));
        }
    }
    if c1_facade_active && c4_active {
        return Err(
            "ambiguous triple combination SKY261_C + SKY261_C4 + SKY261_C5 (unset SKY261_C4 or SKY261_C)"
                .into(),
        );
    }

    // 5. D2 (`SKY261_D2`) R1, compact, and R2:
    //    - D2 R1/compact adds 3 extra draws on `places[0]`.
    //    - D2 R2 adds supplementary main + mirror draws on BOTH `places[0]` AND
    //      district pages (`places[1..]`), each calling `draw_indexed(..., 0, 0..1)`.
    //    Require `wiring.d2_wired` on BOTH `is_city_base` AND `facade` whenever
    //    `SKY261_D2` is active so installing D2 R2 after C5 without re-running
    //    `C5/r11/apply.py` can NEVER read wrong vertices on district pages or page 00.
    if (is_city_base || facade) && !is_inactive(env.sky261_d2.as_deref()) && !wiring.d2_wired {
        return Err(
            "SKY261_D2 is active, but D2 draw sites still use base_vertex=0 (re-run C5/r11/apply.py after D2/apply.py or D2/r2/apply.py)"
                .into(),
        );
    }

    // 6. A6 (`SKY261_A6`) on `a6_far` (`Geometry::upload` with `!facade && !scenery.is_empty() && tiles.is_empty()`):
    //    `A6/apply.py` draws `a6_far` with `p.draw_indexed(ix, 0, 0..1)`. Under
    //    `Scope::AllStatic`, allow non-facade scenery pages ONLY when `apply.py`
    //    upgraded A6's draw to `far.draw_indexed(&mut p, ix, 0..1)`.
    if is_city_base && !is_inactive(env.sky261_a6.as_deref()) && !wiring.a6_wired {
        return Err(
            "SKY261_A6 is active on a6_far, but A6 draw still uses base_vertex=0 (re-run C5/r11/apply.py after A6/apply.py, or use non-_all scope)"
                .into(),
        );
    }

    // 7. C1 (`SKY261_C` on facade pages, `SKY261_C_SURVEY` on `places[0]`):
    //    C1 remaps indices into `c1_draw`. C5 must consume `c1_draw` strictly in
    //    `ShareMode::Reindex` so C1's sharing policy is preserved and never fake-on.
    if (facade && c1_facade_active) || (is_city_base && c1_survey_active) {
        if !wiring.c1_wired {
            return Err(
                "C1 switch is active but C1 c1_draw hook is not wired into C5 (re-run C5/r11/apply.py after C1/apply.py)"
                    .into(),
            );
        }
        if cfg.mode != ShareMode::Reindex {
            return Err(format!(
                "C1 + C5 requires SKY261_C5=reindex or reindex_all (got {:?}, which would override C1 sharing)",
                cfg.mode
            ));
        }
        if !has_c1_override {
            return Err(
                "C1 switch is active but C1 produced no remapped indices for this page (avoiding fake-on C1+C5; falling back to non-C5)"
                    .into(),
            );
        }
        return Ok(PageDecision::UseC1Indices);
    }

    // 8. C4 / C4 lean / C4 r2 (`SKY261_C4`): verify matching C4 hook is wired in this
    //    build (preventing fake-on) and require `ShareMode::Reindex` on facade pages.
    if c4_active {
        let mode_str = c4_raw.unwrap_or("");
        match mode_str {
            "auto" | "local" | "corner" => {
                if !wiring.c4_gpu_wired {
                    return Err(format!(
                        "SKY261_C4={mode_str} requested but C4 gpu.rs hook (c4261) is not wired in this build (preventing fake-on)"
                    ));
                }
            }
            "decode" | "decode_corner" => {
                if !wiring.c4_lean_wired {
                    return Err(format!(
                        "SKY261_C4={mode_str} requested but C4/lean kovik.rs hook (c4window) is not wired in this build (preventing fake-on)"
                    ));
                }
            }
            "decode_local" | "decode_tile" => {
                if !wiring.c4_r2_wired {
                    return Err(format!(
                        "SKY261_C4={mode_str} requested but C4/r2 kovik.rs level 3/4 hook is not wired in this build (preventing fake-on)"
                    ));
                }
            }
            "decode_plane" => {
                if !wiring.c4_r3_wired {
                    return Err(
                        "SKY261_C4=decode_plane requested but C4/r3 kovik.rs level 5 hook is not wired in this build (preventing fake-on)"
                            .into(),
                    );
                }
            }
            other => {
                return Err(format!(
                    "unrecognized SKY261_C4={other:?} while SKY261_C5 is active (positive C4 modes require exact untrimmed match; preventing fake-on)"
                ));
            }
        }
        if facade && cfg.mode != ShareMode::Reindex {
            return Err(format!(
                "C4/lean/r2 + C5 requires SKY261_C5=reindex or reindex_all (got {:?}, which would override C4 local-window sharing)",
                cfg.mode
            ));
        }
    }

    Ok(PageDecision::UseMeshIndices)
}

/// Parse `SKY261_C5` string into `Option<Config>`.
/// Uses the unified Arc07-261 R4 off-switch set (`trim()`, ASCII case-insensitive):
/// `""`, `"0"`, `"off"`, `"base"`, `"false"`, `"none"`.
pub fn parse_config(raw: Option<&str>) -> Result<Option<Config>, String> {
    let Some(s) = raw else {
        return Ok(None);
    };
    if is_inactive(Some(s)) {
        return Ok(None);
    }
    let lower = s.trim().to_ascii_lowercase();
    let (head, arg) = match lower.split_once(':') {
        Some((h, a)) => (h, Some(a)),
        None => (lower.as_str(), None),
    };
    let parse_window = |a: Option<&str>| -> Result<usize, String> {
        match a {
            None => Ok(DEFAULT_WINDOW_CORNERS),
            Some(v) => {
                let w: usize = v
                    .parse()
                    .map_err(|_| format!("invalid SKY261_C5 window size '{v}'"))?;
                if !(3..=65_535).contains(&w) {
                    return Err(format!("SKY261_C5 window {w} out of range 3..=65535"));
                }
                Ok(w)
            }
        }
    };
    let (mode, scope, force_u32_control) = match head {
        "reindex" if arg.is_none() => (ShareMode::Reindex, Scope::Facades, false),
        "reindex_u32" if arg.is_none() => (ShareMode::Reindex, Scope::Facades, true),
        "reindex_all" if arg.is_none() => (ShareMode::Reindex, Scope::AllStatic, false),
        "reindex_u32_all" if arg.is_none() => (ShareMode::Reindex, Scope::AllStatic, true),
        "tile" if arg.is_none() => (ShareMode::TileDedup, Scope::Facades, false),
        "tile_u32" if arg.is_none() => (ShareMode::TileDedup, Scope::Facades, true),
        "tile_all" if arg.is_none() => (ShareMode::TileDedup, Scope::AllStatic, false),
        "part" if arg.is_none() => (ShareMode::PartDedup, Scope::Facades, false),
        "part_all" if arg.is_none() => (ShareMode::PartDedup, Scope::AllStatic, false),
        "window" => (
            ShareMode::WindowDedup {
                window: parse_window(arg)?,
                isolate_tiles: false,
            },
            Scope::Facades,
            false,
        ),
        "window_tile" => (
            ShareMode::WindowDedup {
                window: parse_window(arg)?,
                isolate_tiles: true,
            },
            Scope::Facades,
            false,
        ),
        "window_all" => (
            ShareMode::WindowDedup {
                window: parse_window(arg)?,
                isolate_tiles: false,
            },
            Scope::AllStatic,
            false,
        ),
        "window_tile_all" => (
            ShareMode::WindowDedup {
                window: parse_window(arg)?,
                isolate_tiles: true,
            },
            Scope::AllStatic,
            false,
        ),
        _ => return Err(format!("unknown SKY261_C5 value '{}'", s.trim())),
    };
    let mut cfg = Config::new(mode, scope);
    cfg.force_u32_control = force_u32_control;
    Ok(Some(cfg))
}

/// Output of C5 partitioning, ready for upload with `IndexFormat::Uint16` and
/// `base_vertex` draws.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct PartitionedPlan {
    pub source: Vec<u32>,
    pub indices: Vec<u16>,
    pub partitions: Vec<IndexPartition>,
    pub glass_start: u32,
    pub mesh_vertex_count: u32,
    /// FNV-1a 64-bit cache stamp over format version, partition spec (mode, limit,
    /// glass boundary, tree tail), normalized tile boundaries, vertices, and indices.
    pub content_stamp: u64,
    /// Exact count of normalized tiles/groups that actually spanned `> 1` partition.
    pub split_tiles: usize,
    /// Count of normalized tiles/groups whose standalone vertex count exceeded `max_part_verts`.
    pub oversized_tiles: usize,
    pub atomic_quads: usize,
}

impl PartitionedPlan {
    pub fn is_single_zero_base(&self) -> bool {
        self.partitions.len() == 1
            && self.partitions[0].base_vertex == 0
            && self.partitions[0].indices == (0..self.indices.len() as u32)
    }

    pub fn runtime_partitions(&self) -> Vec<IndexPartition> {
        if self.is_single_zero_base() {
            Vec::new()
        } else {
            self.partitions.clone()
        }
    }
}

/// Verification error returned by `verify_plan`.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum VerifyError {
    EmptyOrLengthMismatch,
    NonTriangleCount,
    BadPartitionCoverage { part: usize, expected_start: u32, got: Range<u32> },
    NegativeBaseVertex { part: usize, base_vertex: i32 },
    BadPartitionVertices { part: usize, base_vertex: i32, vertex_count: u32, expected_base: usize },
    LocalIndexExceedsPartition { corner: usize, local: u16, vertex_count: u32 },
    PrimitiveRestartSentinel { corner: usize },
    VertexOutOfBounds { corner: usize, resolved: usize, len: usize },
    SourceOutOfBounds { vertex: usize, src: u32, orig_len: usize },
    CornerMismatch { triangle: usize, kind: CornerDiff },
    TailCorrupted,
    StampMismatch { expected: u64, got: u64 },
    SplitTilesMismatch { expected: usize, got: usize },
    /// Tile-isolated mode (`TileDedup` or `WindowDedup { isolate_tiles: true }`)
    /// resolved the same vertex ID across two distinct normalized tiles/groups (CT5 P2 #3).
    CrossTileVertexSharing {
        shared_vertices: usize,
        first_vertex: usize,
        tile_a: usize,
        tile_b: usize,
    },
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum CornerDiff {
    Winding,
    RotatedFirstCorner,
    VertexData,
}

/// FNV-1a 64-bit cache stamp binding a `PartitionedPlan` to ALL real inputs:
/// format version, partitioning mode/limit/policy, glass boundary (`orig_glass_start`),
/// tree-tail declaration, raw caller `tiles`, normalized tile/section boundaries,
/// source vertices, and source indices (`DynamicWorldCache.md` §3).
pub fn content_stamp_with_tiles(
    vertices: &[RawVertexBits],
    indices: &[u32],
    raw_tiles: &[Range<u32>],
    groups: &[Range<usize>],
    spec: PartitionSpec,
) -> u64 {
    let mut h = content_stamp(vertices, indices, groups, spec);
    let mix = |h: &mut u64, w: u32| {
        *h ^= u64::from(w);
        *h = h.wrapping_mul(0x0100_0000_01b3);
    };
    mix(&mut h, 0x5449_4c45); // "TILE" domain tag
    mix(&mut h, raw_tiles.len() as u32);
    for t in raw_tiles {
        mix(&mut h, t.start);
        mix(&mut h, t.end);
    }
    h
}

/// FNV-1a 64-bit cache stamp over normalized groups (preserved for compatibility;
/// `build_partitions_with_spec`, `verify_plan`, and `is_plan_valid_for` use
/// [`content_stamp_with_tiles`] so raw tile metadata and `split_tiles` stay consistent).
pub fn content_stamp(
    vertices: &[RawVertexBits],
    indices: &[u32],
    groups: &[Range<usize>],
    spec: PartitionSpec,
) -> u64 {
    let mut h: u64 = 0xcbf2_9ce4_8422_2325;
    let mix = |h: &mut u64, w: u32| {
        *h ^= u64::from(w);
        *h = h.wrapping_mul(0x0100_0000_01b3);
    };
    mix(&mut h, FORMAT_VERSION);
    match spec.mode {
        ShareMode::Reindex => {
            mix(&mut h, 1);
            mix(&mut h, 0);
            mix(&mut h, 0);
        }
        ShareMode::TileDedup => {
            mix(&mut h, 2);
            mix(&mut h, 0);
            mix(&mut h, 0);
        }
        ShareMode::PartDedup => {
            mix(&mut h, 3);
            mix(&mut h, 0);
            mix(&mut h, 0);
        }
        ShareMode::WindowDedup {
            window,
            isolate_tiles,
        } => {
            mix(&mut h, 4);
            mix(&mut h, window as u32);
            mix(&mut h, u32::from(isolate_tiles));
        }
    }
    mix(&mut h, u32::from(spec.continuous_oversized));
    mix(&mut h, spec.max_part_verts as u32);
    mix(&mut h, spec.orig_glass_start);
    mix(&mut h, spec.tail_vertex_start.unwrap_or(u32::MAX));
    mix(&mut h, spec.scene_generation as u32);
    mix(&mut h, (spec.scene_generation >> 32) as u32);
    mix(&mut h, groups.len() as u32);
    for g in groups {
        mix(&mut h, g.start as u32);
        mix(&mut h, g.end as u32);
    }
    mix(&mut h, vertices.len() as u32);
    mix(&mut h, indices.len() as u32);
    for v in vertices {
        for &w in v {
            mix(&mut h, w);
        }
    }
    for &i in indices {
        mix(&mut h, i);
    }
    h
}

/// Normalize caller tile/section ranges into sorted, disjoint, contiguous
/// triangle-aligned ranges covering `0..index_len`.
pub fn normalize_ranges(index_len: usize, tiles: &[Range<u32>]) -> Result<Vec<Range<usize>>, String> {
    if index_len % 3 != 0 {
        return Err(format!("index count {index_len} is not a multiple of 3"));
    }
    if index_len == 0 {
        return Ok(Vec::new());
    }
    let mut list: Vec<Range<usize>> = Vec::with_capacity(tiles.len());
    for r in tiles {
        if r.start > r.end {
            return Err(format!("reversed tile range {r:?}"));
        }
        if r.start < r.end {
            list.push(r.start as usize..r.end as usize);
        }
    }
    list.sort_unstable_by_key(|r| (r.start, r.end));
    let mut out = Vec::with_capacity(list.len() + 1);
    let mut at = 0usize;
    for r in list {
        if r.start < at || r.end > index_len || r.start % 3 != 0 || r.end % 3 != 0 {
            return Err(format!(
                "tile range {r:?} overlaps earlier range (at={at}) or is not triangle-aligned within 0..{index_len}"
            ));
        }
        if r.start > at {
            out.push(at..r.start);
        }
        at = r.end;
        out.push(r);
    }
    if at < index_len {
        out.push(at..index_len);
    }
    Ok(out)
}

/// Detect whether two consecutive triangles share an edge (>= 2 distinct original
/// vertex indices).
#[inline]
pub fn is_quad_pair(t1: [u32; 3], t2: [u32; 3]) -> bool {
    if t1[0] == t1[1] && t1[1] == t1[2] {
        return false;
    }
    let mut shared = 0u32;
    let mut seen = [u32::MAX; 3];
    let mut n_seen = 0usize;
    for &a in &t1 {
        if seen[..n_seen].contains(&a) {
            continue;
        }
        seen[n_seen] = a;
        n_seen += 1;
        if t2.contains(&a) {
            shared += 1;
        }
    }
    shared >= 2
}

struct GenMap {
    gen_arr: Vec<u32>,
    val_arr: Vec<u16>,
    cur_gen: u32,
}

impl GenMap {
    fn new(len: usize) -> Self {
        Self {
            gen_arr: vec![0; len],
            val_arr: vec![0; len],
            cur_gen: 1,
        }
    }

    #[inline]
    fn clear(&mut self) {
        self.cur_gen = self.cur_gen.wrapping_add(1);
        if self.cur_gen == 0 {
            self.gen_arr.fill(0);
            self.cur_gen = 1;
        }
    }

    #[inline]
    fn get(&self, idx: usize) -> Option<u16> {
        if self.gen_arr[idx] == self.cur_gen {
            Some(self.val_arr[idx])
        } else {
            None
        }
    }

    #[inline]
    fn insert(&mut self, idx: usize, val: u16) {
        self.gen_arr[idx] = self.cur_gen;
        self.val_arr[idx] = val;
    }
}

/// Helper: update or insert `(key, corner)` in a tiny stack-allocated slice (len <= 6).
#[inline]
fn upsert_unit_key(
    buf: &mut [(RawVertexBits, usize); 6],
    len: &mut usize,
    key: RawVertexBits,
    corner: usize,
) {
    for entry in &mut buf[..*len] {
        if entry.0 == key {
            entry.1 = corner;
            return;
        }
    }
    buf[*len] = (key, corner);
    *len += 1;
}

#[inline]
fn find_unit_key(buf: &[(RawVertexBits, usize); 6], len: usize, key: &RawVertexBits) -> Option<usize> {
    buf[..len].iter().find(|e| &e.0 == key).map(|e| e.1)
}

/// Partition an indexed mesh into local `u16` indices (`0..=65534`, never `0xFFFF`)
/// and `base_vertex` segments while preserving exact triangle order, winding,
/// first corner, quad diagonals, and tile ranges.
pub fn build_partitions(
    vertices: &[RawVertexBits],
    indices: &[u32],
    tiles: &[Range<u32>],
    mode: ShareMode,
    continuous_oversized: bool,
    tail_vertex_start: Option<u32>,
    orig_glass_start: u32,
) -> Result<PartitionedPlan, String> {
    build_partitions_with_limit(
        vertices,
        indices,
        tiles,
        mode,
        continuous_oversized,
        tail_vertex_start,
        orig_glass_start,
        MAX_PART_VERTS,
    )
}

#[allow(clippy::too_many_arguments)]
pub fn build_partitions_with_limit(
    vertices: &[RawVertexBits],
    indices: &[u32],
    tiles: &[Range<u32>],
    mode: ShareMode,
    continuous_oversized: bool,
    tail_vertex_start: Option<u32>,
    orig_glass_start: u32,
    max_part_verts: usize,
) -> Result<PartitionedPlan, String> {
    if max_part_verts < 4 || max_part_verts > MAX_PART_VERTS {
        return Err(format!(
            "max_part_verts={max_part_verts} must be within 4..={MAX_PART_VERTS}"
        ));
    }
    if indices.is_empty() {
        return Err("empty index buffer".into());
    }
    let ground_limit = match tail_vertex_start {
        Some(t) => {
            if (t as usize) > vertices.len() {
                return Err(format!(
                    "tail_vertex_start {t} > vertices.len() {}",
                    vertices.len()
                ));
            }
            t as usize
        }
        None => vertices.len(),
    };
    for (k, &idx) in indices.iter().enumerate() {
        if (idx as usize) >= ground_limit {
            return Err(format!(
                "index[{k}]={idx} out of bounds (ground_limit={ground_limit})"
            ));
        }
    }

    let spec = PartitionSpec {
        mode,
        continuous_oversized,
        max_part_verts,
        tail_vertex_start,
        orig_glass_start,
        scene_generation: 0,
    };
    let groups = normalize_ranges(indices.len(), tiles)?;
    let stamp = content_stamp_with_tiles(vertices, indices, tiles, &groups, spec);

    let mut source: Vec<u32> = Vec::with_capacity(vertices.len().min(indices.len()));
    let mut out_indices: Vec<u16> = Vec::with_capacity(indices.len());
    let mut partitions: Vec<IndexPartition> = Vec::new();

    let mut part_index_start: u32 = 0;
    let mut part_base_vertex: usize = 0;
    let mut part_vert_count: usize = 0;

    let mut old_map = GenMap::new(ground_limit);
    let mut key_map: HashMap<RawVertexBits, (u16, usize)> = match mode {
        ShareMode::Reindex => HashMap::new(),
        _ => HashMap::with_capacity(max_part_verts.min(65_535).min(vertices.len())),
    };

    // Scratch buffers for exact tile-fit precheck.
    let mut probe_old_fresh = GenMap::new(ground_limit);
    let mut probe_old_cur = GenMap::new(ground_limit);
    let mut probe_keys_fresh: HashMap<RawVertexBits, usize> = HashMap::new();
    let mut probe_keys_cur: HashMap<RawVertexBits, usize> = HashMap::new();

    let mut oversized_tiles = 0usize;
    let mut atomic_quads = 0usize;

    let flush_partition = |part_index_start: &mut u32,
                           part_base_vertex: &mut usize,
                           part_vert_count: &mut usize,
                           out_indices: &Vec<u16>,
                           source: &Vec<u32>,
                           partitions: &mut Vec<IndexPartition>,
                           old_map: &mut GenMap,
                           key_map: &mut HashMap<RawVertexBits, (u16, usize)>|
     -> Result<(), String> {
        let end = out_indices.len() as u32;
        if end > *part_index_start {
            let bv = i32::try_from(*part_base_vertex)
                .map_err(|_| format!("base_vertex {} exceeds i32::MAX", *part_base_vertex))?;
            debug_assert!(*part_vert_count <= max_part_verts);
            partitions.push(IndexPartition {
                indices: *part_index_start..end,
                base_vertex: bv,
                vertex_count: *part_vert_count as u32,
            });
            *part_index_start = end;
            *part_base_vertex = source.len();
            *part_vert_count = 0;
        }
        old_map.clear();
        key_map.clear();
        Ok(())
    };

    // Exact simulation of how many new vertices `range` allocates in:
    //  1) the CURRENT partition (`needed_in_current`), and
    //  2) a FRESH empty partition (`needed_fresh`).
    // Mirrors the emission loop state transitions 1-for-1 (including WindowDedup
    // timestamp updates on repeated original vertices and cross-tile old_map hits!).
    let mut count_tile_verts = |range: Range<usize>,
                                old_map: &GenMap,
                                key_map: &HashMap<RawVertexBits, (u16, usize)>|
     -> (usize, usize) {
        probe_old_fresh.clear();
        probe_old_cur.clear();
        probe_keys_fresh.clear();
        probe_keys_cur.clear();
        let mut needed_in_current = 0usize;
        let mut needed_fresh = 0usize;
        let isolated = matches!(
            mode,
            ShareMode::TileDedup
                | ShareMode::WindowDedup {
                    isolate_tiles: true,
                    ..
                }
        );
        match mode {
            ShareMode::Reindex => {
                for &idx in &indices[range] {
                    let u = idx as usize;
                    if probe_old_fresh.get(u).is_none() {
                        probe_old_fresh.insert(u, 0);
                        needed_fresh += 1;
                        if old_map.get(u).is_none() {
                            needed_in_current += 1;
                        }
                    }
                }
            }
            ShareMode::TileDedup | ShareMode::PartDedup => {
                for &idx in &indices[range] {
                    let u = idx as usize;
                    let k = vertices[u];
                    if probe_old_fresh.get(u).is_none() {
                        probe_old_fresh.insert(u, 0);
                        if probe_keys_fresh.insert(k, 0).is_none() {
                            needed_fresh += 1;
                        }
                    }
                    if isolated {
                        // Identical to fresh!
                    } else if old_map.get(u).is_none() && probe_old_cur.get(u).is_none() {
                        probe_old_cur.insert(u, 0);
                        if !key_map.contains_key(&k) && probe_keys_cur.insert(k, 0).is_none() {
                            needed_in_current += 1;
                        }
                    }
                }
                if isolated {
                    needed_in_current = needed_fresh;
                }
            }
            ShareMode::WindowDedup { window, .. } => {
                for (pos, &idx) in indices[range.clone()].iter().enumerate() {
                    let corner = range.start + pos;
                    let u = idx as usize;
                    let k = vertices[u];

                    // Fresh partition simulation
                    if probe_old_fresh.get(u).is_none() {
                        probe_old_fresh.insert(u, 0);
                        let hit_f = probe_keys_fresh
                            .get(&k)
                            .is_some_and(|&prev| corner.saturating_sub(prev) <= window);
                        if !hit_f {
                            needed_fresh += 1;
                        }
                    }
                    probe_keys_fresh.insert(k, corner);

                    // Current partition simulation (when not tile-isolated)
                    if !isolated {
                        if old_map.get(u).is_none() && probe_old_cur.get(u).is_none() {
                            probe_old_cur.insert(u, 0);
                            let prev_c = probe_keys_cur
                                .get(&k)
                                .copied()
                                .or_else(|| key_map.get(&k).map(|&(_, c)| c));
                            let hit_c =
                                prev_c.is_some_and(|prev| corner.saturating_sub(prev) <= window);
                            if !hit_c {
                                needed_in_current += 1;
                            }
                        }
                        probe_keys_cur.insert(k, corner);
                    }
                }
                if isolated {
                    needed_in_current = needed_fresh;
                }
            }
        }
        (needed_in_current, needed_fresh)
    };

    for range in &groups {
        let (needed_cur, needed_fresh) = count_tile_verts(range.clone(), &old_map, &key_map);

        let tile_isolated = matches!(
            mode,
            ShareMode::TileDedup
                | ShareMode::WindowDedup {
                    isolate_tiles: true,
                    ..
                }
        );

        let is_oversized = needed_fresh > max_part_verts;
        if is_oversized {
            oversized_tiles += 1;
            if !continuous_oversized && part_vert_count > 0 {
                flush_partition(
                    &mut part_index_start,
                    &mut part_base_vertex,
                    &mut part_vert_count,
                    &out_indices,
                    &source,
                    &mut partitions,
                    &mut old_map,
                    &mut key_map,
                )?;
            } else if tile_isolated {
                old_map.clear();
                key_map.clear();
            }
        } else if part_vert_count + needed_cur > max_part_verts {
            flush_partition(
                &mut part_index_start,
                &mut part_base_vertex,
                &mut part_vert_count,
                &out_indices,
                &source,
                &mut partitions,
                &mut old_map,
                &mut key_map,
            )?;
        } else if tile_isolated {
            old_map.clear();
            key_map.clear();
        }

        let mut k = range.start;
        while k < range.end {
            let unit_len = if k + 6 <= range.end
                && is_quad_pair(
                    [indices[k], indices[k + 1], indices[k + 2]],
                    [indices[k + 3], indices[k + 4], indices[k + 5]],
                ) {
                atomic_quads += 1;
                6
            } else {
                3
            };
            let unit = &indices[k..k + unit_len];

            // Exact atomic-unit vertex allocation count (mirrors materialization
            // 1-for-1, including WindowDedup timestamps for BOTH existing old_map
            // corners and intra-unit corners -> zero overflow even for window=3!).
            let mut new_needed = 0usize;
            let mut unit_new_old = [u32::MAX; 6];
            let mut unit_new_old_len = 0usize;
            let mut unit_key_last: [(RawVertexBits, usize); 6] = [([0; 11], 0); 6];
            let mut unit_key_last_len = 0usize;

            for (offset, &idx) in unit.iter().enumerate() {
                let corner = k + offset;
                let u = idx as usize;
                let key = vertices[u];
                if old_map.get(u).is_some() || unit_new_old[..unit_new_old_len].contains(&idx) {
                    if let ShareMode::WindowDedup { .. } = mode {
                        upsert_unit_key(&mut unit_key_last, &mut unit_key_last_len, key, corner);
                    }
                    continue;
                }
                unit_new_old[unit_new_old_len] = idx;
                unit_new_old_len += 1;

                match mode {
                    ShareMode::Reindex => {
                        new_needed += 1;
                    }
                    ShareMode::TileDedup | ShareMode::PartDedup => {
                        if !key_map.contains_key(&key)
                            && find_unit_key(&unit_key_last, unit_key_last_len, &key).is_none()
                        {
                            new_needed += 1;
                        }
                        upsert_unit_key(&mut unit_key_last, &mut unit_key_last_len, key, corner);
                    }
                    ShareMode::WindowDedup { window, .. } => {
                        let prev = find_unit_key(&unit_key_last, unit_key_last_len, &key)
                            .or_else(|| key_map.get(&key).map(|&(_, c)| c));
                        let hit = prev.is_some_and(|p| corner.saturating_sub(p) <= window);
                        if !hit {
                            new_needed += 1;
                        }
                        upsert_unit_key(&mut unit_key_last, &mut unit_key_last_len, key, corner);
                    }
                }
            }

            if part_vert_count + new_needed > max_part_verts {
                flush_partition(
                    &mut part_index_start,
                    &mut part_base_vertex,
                    &mut part_vert_count,
                    &out_indices,
                    &source,
                    &mut partitions,
                    &mut old_map,
                    &mut key_map,
                )?;
            }

            // Materialize the atomic unit inside the active partition.
            for (offset, &idx) in unit.iter().enumerate() {
                let corner = k + offset;
                let u = idx as usize;
                let local = if let Some(existing) = old_map.get(u) {
                    if let ShareMode::WindowDedup { .. } = mode {
                        key_map.insert(vertices[u], (existing, corner));
                    }
                    existing
                } else {
                    let reused = match mode {
                        ShareMode::Reindex => None,
                        ShareMode::TileDedup | ShareMode::PartDedup => {
                            key_map.get(&vertices[u]).map(|&(l, _)| l)
                        }
                        ShareMode::WindowDedup { window, .. } => key_map
                            .get(&vertices[u])
                            .and_then(|&(l, prev)| {
                                (corner.saturating_sub(prev) <= window).then_some(l)
                            }),
                    };
                    let l = match reused {
                        Some(existing) => existing,
                        None => {
                            if part_vert_count >= max_part_verts {
                                return Err(format!(
                                    "internal error: partition vertex overflow ({part_vert_count} >= {max_part_verts})"
                                ));
                            }
                            let fresh = part_vert_count as u16;
                            debug_assert!(fresh < PRIMITIVE_RESTART_U16);
                            part_vert_count += 1;
                            source.push(idx);
                            fresh
                        }
                    };
                    old_map.insert(u, l);
                    if !matches!(mode, ShareMode::Reindex) {
                        key_map.insert(vertices[u], (l, corner));
                    }
                    l
                };
                out_indices.push(local);
            }

            k += unit_len;
        }
    }

    flush_partition(
        &mut part_index_start,
        &mut part_base_vertex,
        &mut part_vert_count,
        &out_indices,
        &source,
        &mut partitions,
        &mut old_map,
        &mut key_map,
    )?;

    // Compute `split_tiles` directly from the finalized partition table and input
    // tiles via `emit_draws`, guaranteeing 100% agreement with actual draw splits
    // even when a tile's first unit flushes the preceding full partition.
    let split_tiles = count_split_tiles(&partitions, tiles);

    let mesh_vertex_count = u32::try_from(source.len())
        .map_err(|_| format!("emitted vertex count {} exceeds u32::MAX", source.len()))?;

    let new_glass_start = match tail_vertex_start {
        Some(tail) => {
            for idx in (tail as usize)..vertices.len() {
                source.push(idx as u32);
            }
            mesh_vertex_count
        }
        None => orig_glass_start,
    };

    let plan = PartitionedPlan {
        source,
        indices: out_indices,
        partitions,
        glass_start: new_glass_start,
        mesh_vertex_count,
        content_stamp: stamp,
        split_tiles,
        oversized_tiles,
        atomic_quads,
    };

    verify_plan(vertices, indices, tiles, spec, &plan)
        .map_err(|e| format!("C5 verification failed: {e:?}"))?;

    Ok(plan)
}

/// Full CPU equivalence and safety verifier for a `PartitionedPlan`.
pub fn verify_plan(
    orig_vertices: &[RawVertexBits],
    orig_indices: &[u32],
    tiles: &[Range<u32>],
    spec: PartitionSpec,
    plan: &PartitionedPlan,
) -> Result<(), VerifyError> {
    if orig_indices.is_empty() || plan.indices.len() != orig_indices.len() {
        return Err(VerifyError::EmptyOrLengthMismatch);
    }
    if orig_indices.len() % 3 != 0 {
        return Err(VerifyError::NonTriangleCount);
    }
    let groups = normalize_ranges(orig_indices.len(), tiles)
        .map_err(|_| VerifyError::EmptyOrLengthMismatch)?;
    let expected_stamp =
        content_stamp_with_tiles(orig_vertices, orig_indices, tiles, &groups, spec);
    if plan.content_stamp != expected_stamp {
        return Err(VerifyError::StampMismatch {
            expected: expected_stamp,
            got: plan.content_stamp,
        });
    }

    for (vi, &src) in plan.source.iter().enumerate() {
        if (src as usize) >= orig_vertices.len() {
            return Err(VerifyError::SourceOutOfBounds {
                vertex: vi,
                src,
                orig_len: orig_vertices.len(),
            });
        }
    }

    if let Some(tail) = spec.tail_vertex_start {
        let orig_tail_len = orig_vertices.len().saturating_sub(tail as usize);
        let new_start = plan.glass_start as usize;
        if new_start != plan.mesh_vertex_count as usize
            || plan.source.len().saturating_sub(new_start) != orig_tail_len
        {
            return Err(VerifyError::TailCorrupted);
        }
        for k in 0..orig_tail_len {
            let src = plan.source[new_start + k] as usize;
            if orig_vertices[src] != orig_vertices[tail as usize + k] {
                return Err(VerifyError::TailCorrupted);
            }
        }
    } else if plan.glass_start != spec.orig_glass_start {
        return Err(VerifyError::TailCorrupted);
    }

    let mesh_verts = plan.mesh_vertex_count as usize;
    if mesh_verts > plan.source.len() {
        return Err(VerifyError::TailCorrupted);
    }

    // CT6 #2: single-pass streaming tile-isolation tracker using zero `resolved_ids`
    // (`0 B` vs `4 * indices.len()`) and zero `shared_flag` (`0 B` vs `mesh_verts`),
    // storing a single compact `u16` owner per mesh vertex (`2 B/vert`) when `< 65,534`
    // normalized groups exist (falling back to `u32` only for `>= 65,534` groups).
    enum TileOwner {
        None,
        U16(Vec<u16>),
        U32(Vec<u32>),
    }
    let check_tile_isolation = matches!(
        spec.mode,
        ShareMode::TileDedup | ShareMode::WindowDedup { isolate_tiles: true, .. }
    ) && groups.len() > 1;
    let mut tile_owner = if !check_tile_isolation {
        TileOwner::None
    } else if groups.len() < (u16::MAX as usize - 1) {
        TileOwner::U16(vec![u16::MAX; mesh_verts])
    } else {
        TileOwner::U32(vec![u32::MAX; mesh_verts])
    };
    let mut cur_group = 0usize;
    let mut cross_tile_shared_vertices = 0usize;
    let mut first_cross_tile: Option<(usize, usize, usize)> = None;

    let mut expected_start = 0u32;
    let mut expected_base = 0usize;
    for (pi, part) in plan.partitions.iter().enumerate() {
        if part.indices.start != expected_start
            || part.indices.is_empty()
            || part.indices.end as usize > plan.indices.len()
            || part.indices.start % 3 != 0
            || part.indices.end % 3 != 0
        {
            return Err(VerifyError::BadPartitionCoverage {
                part: pi,
                expected_start,
                got: part.indices.clone(),
            });
        }
        if part.base_vertex < 0 {
            return Err(VerifyError::NegativeBaseVertex {
                part: pi,
                base_vertex: part.base_vertex,
            });
        }
        let bv = part.base_vertex as usize;
        let vc = part.vertex_count as usize;
        if vc == 0 || vc > spec.max_part_verts || bv != expected_base || bv + vc > mesh_verts {
            return Err(VerifyError::BadPartitionVertices {
                part: pi,
                base_vertex: part.base_vertex,
                vertex_count: part.vertex_count,
                expected_base,
            });
        }
        let s = part.indices.start as usize;
        let e = part.indices.end as usize;

        for tri_start in (s..e).step_by(3) {
            let mut got_tri = [[0u32; 11]; 3];
            let mut exp_tri = [[0u32; 11]; 3];
            for c in 0..3 {
                let corner = tri_start + c;
                let local = plan.indices[corner];
                if local == PRIMITIVE_RESTART_U16 {
                    return Err(VerifyError::PrimitiveRestartSentinel { corner });
                }
                if u32::from(local) >= part.vertex_count {
                    return Err(VerifyError::LocalIndexExceedsPartition {
                        corner,
                        local,
                        vertex_count: part.vertex_count,
                    });
                }
                let resolved = bv.checked_add(local as usize).unwrap_or(usize::MAX);
                if resolved >= mesh_verts {
                    return Err(VerifyError::VertexOutOfBounds {
                        corner,
                        resolved,
                        len: mesh_verts,
                    });
                }
                if check_tile_isolation {
                    while cur_group + 1 < groups.len() && corner >= groups[cur_group].end {
                        cur_group += 1;
                    }
                    match &mut tile_owner {
                        TileOwner::U16(owner) => {
                            const UNSEEN: u16 = u16::MAX;
                            const CONFLICT: u16 = u16::MAX - 1;
                            let tid = cur_group as u16;
                            let slot = &mut owner[resolved];
                            if *slot == UNSEEN {
                                *slot = tid;
                            } else if *slot != tid && *slot != CONFLICT {
                                if first_cross_tile.is_none() {
                                    first_cross_tile = Some((resolved, *slot as usize, cur_group));
                                }
                                *slot = CONFLICT;
                                cross_tile_shared_vertices += 1;
                            }
                        }
                        TileOwner::U32(owner) => {
                            const UNSEEN: u32 = u32::MAX;
                            const CONFLICT: u32 = u32::MAX - 1;
                            let tid = cur_group as u32;
                            let slot = &mut owner[resolved];
                            if *slot == UNSEEN {
                                *slot = tid;
                            } else if *slot != tid && *slot != CONFLICT {
                                if first_cross_tile.is_none() {
                                    first_cross_tile = Some((resolved, *slot as usize, cur_group));
                                }
                                *slot = CONFLICT;
                                cross_tile_shared_vertices += 1;
                            }
                        }
                        TileOwner::None => {}
                    }
                }
                let src = plan.source[resolved] as usize;
                got_tri[c] = orig_vertices[src];
                exp_tri[c] = orig_vertices[orig_indices[corner] as usize];
            }
            if got_tri != exp_tri {
                let kind = if got_tri == [exp_tri[1], exp_tri[2], exp_tri[0]]
                    || got_tri == [exp_tri[2], exp_tri[0], exp_tri[1]]
                {
                    CornerDiff::RotatedFirstCorner
                } else if got_tri == [exp_tri[0], exp_tri[2], exp_tri[1]]
                    || got_tri == [exp_tri[2], exp_tri[1], exp_tri[0]]
                    || got_tri == [exp_tri[1], exp_tri[0], exp_tri[2]]
                {
                    CornerDiff::Winding
                } else {
                    CornerDiff::VertexData
                };
                return Err(VerifyError::CornerMismatch {
                    triangle: tri_start / 3,
                    kind,
                });
            }
        }
        expected_start = part.indices.end;
        expected_base += vc;
    }

    if expected_start as usize != plan.indices.len() {
        return Err(VerifyError::BadPartitionCoverage {
            part: plan.partitions.len(),
            expected_start,
            got: expected_start..plan.indices.len() as u32,
        });
    }
    if expected_base != mesh_verts {
        return Err(VerifyError::BadPartitionVertices {
            part: plan.partitions.len(),
            base_vertex: expected_base as i32,
            vertex_count: 0,
            expected_base: mesh_verts,
        });
    }

    let expected_split_tiles = count_split_tiles(&plan.partitions, tiles);
    if plan.split_tiles != expected_split_tiles {
        return Err(VerifyError::SplitTilesMismatch {
            expected: expected_split_tiles,
            got: plan.split_tiles,
        });
    }

    // CT5 P2 #3 & CT6 #2: tile-isolated modes (`TileDedup` and `WindowDedup { isolate_tiles: true }`)
    // MUST have zero cross-tile resolved vertex ID sharing across normalized tiles/groups.
    if let Some((first_vertex, tile_a, tile_b)) = first_cross_tile {
        return Err(VerifyError::CrossTileVertexSharing {
            shared_vertices: cross_tile_shared_vertices,
            first_vertex,
            tile_a,
            tile_b,
        });
    }

    Ok(())
}

/// Exact count of caller tiles spanning `> 1` partition under `emit_draws`.
/// Computed directly from finalized `partitions` so it cannot disagree with
/// runtime draw emission (even when a tile's first unit closes the previous
/// full partition before starting its own partition).
pub fn count_split_tiles(partitions: &[IndexPartition], tiles: &[Range<u32>]) -> usize {
    let mut split = 0usize;
    for r in tiles {
        if r.is_empty() {
            continue;
        }
        let mut draws = 0usize;
        emit_draws(partitions, r.clone(), |_, _| draws += 1);
        if draws > 1 {
            split += 1;
        }
    }
    split
}

/// Emit partitioned draw commands for any index range `ix` (tile runs, D2 extra
/// draws, A6 far draws, moored vessels, aircraft sub-ranges, etc.).
#[inline]
pub fn emit_draws(
    partitions: &[IndexPartition],
    ix: Range<u32>,
    mut emit: impl FnMut(Range<u32>, i32),
) {
    if ix.is_empty() {
        return;
    }
    if partitions.is_empty() {
        emit(ix, 0);
        return;
    }
    let first = partitions.partition_point(|part| part.indices.end <= ix.start);
    for part in &partitions[first..] {
        if part.indices.start >= ix.end {
            break;
        }
        let s = ix.start.max(part.indices.start);
        let e = ix.end.min(part.indices.end);
        if s < e {
            emit(s..e, part.base_vertex);
        }
    }
}

/// Shared-edge and cross-tile vertex isolation audit metrics.
///
/// Metric scope definitions (explicitly non-circular):
/// - `affected_source_edges`: Count of **distinct** original shared undirected edges
///   that were split into >= 2 resolved vertex pairs (e.g., 1 source edge copied into
///   3 tiles has `affected_source_edges == 1`, `lost_edges == 2`).
/// - `lost_edges`: Total extra edge copies (`sum(classes - 1)`) across all split
///   original shared undirected edges in the mesh.
/// - `lost_quad_diagonals`: Independent, non-greedy sliding-window (`step = 3`) count
///   of adjacent triangle pairs `(t, t + 1)` within each tile/group that share an
///   original edge (`>= 2` distinct original vertices) whose shared edge was split
///   across partitions. Unlike R1/R2, this does NOT share the partitioner's greedy
///   `k += 6` pairing, so a preceding shared-edge triangle can never hide a real
///   split quad. **Scope**: Not every adjacent shared-edge pair in an arbitrary
///   triangle stream is a source quad (e.g., strips/fans can have overlapping
///   adjacent shared edges `T_a-T_b` and `T_b-T_c`). Thus `lost_quad_diagonals == 0`
///   is a sufficient guarantee that no consecutive source quad was split, while `> 0`
///   is an upper bound that may include non-quad adjacent shared edges; use
///   [`audit_source_quads`] when exact source-face boundaries (e.g., KOVIK005 `n==4`
///   quads) are available.
/// - `gained_edges`: Edges newly merged by vertex deduplication.
/// - `cross_tile_shared_vertices`: Resolved vertices referenced by > 1 tile/group.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct EdgeAudit {
    pub affected_source_edges: usize,
    pub lost_edges: usize,
    pub lost_quad_diagonals: usize,
    pub gained_edges: usize,
    pub cross_tile_shared_vertices: usize,
}

/// Exact ground-truth source-quad audit for caller-recorded 4-vertex source faces
/// (e.g., KOVIK005 `n == 4` quads), completely independent of `build_partitions`'s
/// greedy pairing.
///
/// Explicitly separates:
/// - `total_source_quads`: count of valid in-bounds, distinct-triangle source quad pairs
///   (excludes `invalid_pairs`).
/// - `invalid_pairs`: duplicate (`a == b`), out-of-bounds, unaligned, degenerate, or
///   non-shared-edge input pairs.
/// - `collapsed_diagonals`: quads where dedup merged the two original shared-diagonal
///   endpoints into one resolved vertex (including double-opposite-equal `[v0, v1, v0, v1]`
///   cases where `is_quad_pair` alone would miss the collapse).
/// - `same_part_unshared_diagonals`: quads whose two triangles remain in the SAME partition
///   with distinct diagonal endpoints, but do NOT share the same resolved diagonal edge
///   (e.g., `TileDedup` intentionally isolating two adjacent tiles `[0..3, 3..6]`).
/// - `split_source_quads`: genuine cross-partition splits where the two triangles land in
///   different partitions and no longer share the resolved diagonal edge.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct SourceQuadAudit {
    pub total_source_quads: usize,
    pub invalid_pairs: usize,
    pub collapsed_diagonals: usize,
    pub same_part_unshared_diagonals: usize,
    pub split_source_quads: usize,
}

/// Extract the exact two distinct shared original vertices `(u, v)` of a valid non-degenerate
/// source quad pair `(orig_a, orig_b)`, or `None` if either triangle is degenerate or they do
/// not share exactly two distinct vertices.
fn shared_quad_diagonal(orig_a: [u32; 3], orig_b: [u32; 3]) -> Option<(u32, u32)> {
    if orig_a[0] == orig_a[1]
        || orig_a[1] == orig_a[2]
        || orig_a[0] == orig_a[2]
        || orig_b[0] == orig_b[1]
        || orig_b[1] == orig_b[2]
        || orig_b[0] == orig_b[2]
    {
        return None;
    }
    let mut shared = [0u32; 3];
    let mut n = 0usize;
    for &v in &orig_a {
        if orig_b.contains(&v) {
            shared[n] = v;
            n += 1;
        }
    }
    if n == 2 && shared[0] != shared[1] {
        Some((shared[0], shared[1]))
    } else {
        None
    }
}

/// Audit exact source quads recorded as `(tri0_index_start, tri1_index_start)` pairs.
pub fn audit_source_quads(
    orig_indices: &[u32],
    quad_tri_pairs: &[(u32, u32)],
    plan: &PartitionedPlan,
) -> SourceQuadAudit {
    let mut resolved = vec![0u32; plan.indices.len()];
    let mut part_of = vec![0u32; plan.indices.len()];
    for (pi, part) in plan.partitions.iter().enumerate() {
        let bv = part.base_vertex as u32;
        for k in part.indices.start as usize..part.indices.end as usize {
            resolved[k] = bv + u32::from(plan.indices[k]);
            part_of[k] = pi as u32;
        }
    }
    let mut total_source_quads = 0usize;
    let mut invalid_pairs = 0usize;
    let mut collapsed_diagonals = 0usize;
    let mut same_part_unshared_diagonals = 0usize;
    let mut split_source_quads = 0usize;
    for &(a, b) in quad_tri_pairs {
        let a = a as usize;
        let b = b as usize;
        if a == b
            || a % 3 != 0
            || b % 3 != 0
            || a + 3 > orig_indices.len()
            || b + 3 > orig_indices.len()
            || a + 3 > resolved.len()
            || b + 3 > resolved.len()
        {
            invalid_pairs += 1;
            continue;
        }
        let orig_a = [orig_indices[a], orig_indices[a + 1], orig_indices[a + 2]];
        let orig_b = [orig_indices[b], orig_indices[b + 1], orig_indices[b + 2]];
        let Some((u, v)) = shared_quad_diagonal(orig_a, orig_b) else {
            invalid_pairs += 1;
            continue;
        };
        total_source_quads += 1;

        let res_a = [resolved[a], resolved[a + 1], resolved[a + 2]];
        let res_b = [resolved[b], resolved[b + 1], resolved[b + 2]];
        let ra_u = res_a[orig_a.iter().position(|&x| x == u).unwrap()];
        let ra_v = res_a[orig_a.iter().position(|&x| x == v).unwrap()];
        let rb_u = res_b[orig_b.iter().position(|&x| x == u).unwrap()];
        let rb_v = res_b[orig_b.iter().position(|&x| x == v).unwrap()];

        if ra_u == ra_v || rb_u == rb_v {
            collapsed_diagonals += 1;
            continue;
        }
        let edge_a = (ra_u.min(ra_v), ra_u.max(ra_v));
        let edge_b = (rb_u.min(rb_v), rb_u.max(rb_v));
        if edge_a != edge_b {
            if part_of[a] == part_of[b] {
                same_part_unshared_diagonals += 1;
            } else {
                split_source_quads += 1;
            }
        }
    }
    SourceQuadAudit {
        total_source_quads,
        invalid_pairs,
        collapsed_diagonals,
        same_part_unshared_diagonals,
        split_source_quads,
    }
}

/// Verify that a C1 index stream (`c1_indices`) references original vertices in
/// `0..vertex_count` with identical encoded vertex attributes at every corner.
/// Rejects dense/compacted C1 index streams (whose IDs index C1's internal
/// `result.source` rather than `m.vertices`) so C5 can NEVER read wrong vertices
/// even across same-process switch changes.
pub fn c1_indices_match_source<T: PartialEq>(
    orig_indices: &[u32],
    c1_indices: &[u32],
    vertex_count: usize,
    mut encode: impl FnMut(u32) -> T,
) -> bool {
    if orig_indices.len() != c1_indices.len() {
        return false;
    }
    for (&orig, &cand) in orig_indices.iter().zip(c1_indices.iter()) {
        if (orig as usize) >= vertex_count || (cand as usize) >= vertex_count {
            return false;
        }
        if orig != cand && encode(orig) != encode(cand) {
            return false;
        }
    }
    true
}

pub fn audit_edges(
    orig_indices: &[u32],
    tiles: &[Range<u32>],
    plan: &PartitionedPlan,
) -> EdgeAudit {
    let mut resolved = vec![0u32; plan.indices.len()];
    for part in &plan.partitions {
        let bv = part.base_vertex as u32;
        for k in part.indices.start as usize..part.indices.end as usize {
            resolved[k] = bv + u32::from(plan.indices[k]);
        }
    }

    let edge_key = |ix: &[u32], t: usize, e: usize| -> u64 {
        let a = ix[3 * t + e];
        let b = ix[3 * t + (e + 1) % 3];
        (u64::from(a.min(b)) << 32) | u64::from(a.max(b))
    };

    let n = orig_indices.len();
    let mut pairs: Vec<(u64, u64)> = Vec::with_capacity(n);
    for k in 0..n {
        let oe = edge_key(orig_indices, k / 3, k % 3);
        let ne = edge_key(&resolved, k / 3, k % 3);
        pairs.push((oe, ne));
    }

    pairs.sort_unstable_by_key(|&(oe, ne)| (oe, ne));
    let mut affected_source_edges = 0usize;
    let mut lost_edges = 0usize;
    let mut i = 0usize;
    while i < pairs.len() {
        let oe = pairs[i].0;
        let mut j = i + 1;
        while j < pairs.len() && pairs[j].0 == oe {
            j += 1;
        }
        if j - i > 1 && (oe >> 32) != (oe & 0xffff_ffff) {
            let mut classes = 1usize;
            for m in i + 1..j {
                if pairs[m].1 != pairs[m - 1].1 {
                    classes += 1;
                }
            }
            if classes > 1 {
                affected_source_edges += 1;
                lost_edges += classes - 1;
            }
        }
        i = j;
    }

    pairs.sort_unstable_by_key(|&(oe, ne)| (ne, oe));
    let mut gained_edges = 0usize;
    i = 0;
    while i < pairs.len() {
        let ne = pairs[i].1;
        let mut j = i + 1;
        while j < pairs.len() && pairs[j].1 == ne {
            j += 1;
        }
        if j - i > 1 && (ne >> 32) != (ne & 0xffff_ffff) {
            let mut classes = 1usize;
            for m in i + 1..j {
                if pairs[m].0 != pairs[m - 1].0 {
                    classes += 1;
                }
            }
            if classes > 1 {
                gained_edges += classes - 1;
            }
        }
        i = j;
    }

    // Independent non-greedy sliding-window (`step = 3`) audit over EVERY adjacent
    // triangle pair `(t, t + 1)` inside each tile/group — never shares the
    // partitioner's greedy `k += 6` pairing!
    let mut lost_quad_diagonals = 0usize;
    if let Ok(groups) = normalize_ranges(n, tiles) {
        for r in groups {
            let mut k = r.start;
            while k + 6 <= r.end {
                if is_quad_pair(
                    [orig_indices[k], orig_indices[k + 1], orig_indices[k + 2]],
                    [orig_indices[k + 3], orig_indices[k + 4], orig_indices[k + 5]],
                ) && !is_quad_pair(
                    [resolved[k], resolved[k + 1], resolved[k + 2]],
                    [resolved[k + 3], resolved[k + 4], resolved[k + 5]],
                ) {
                    lost_quad_diagonals += 1;
                }
                k += 3;
            }
        }
    }

    let mut owner = vec![u32::MAX; plan.mesh_vertex_count as usize];
    let mut shared_flag = vec![false; plan.mesh_vertex_count as usize];
    if let Ok(groups) = normalize_ranges(n, tiles) {
        for (tid, r) in groups.into_iter().enumerate() {
            let tid = tid as u32;
            for &rv in &resolved[r] {
                let slot = &mut owner[rv as usize];
                if *slot == u32::MAX {
                    *slot = tid;
                } else if *slot != tid {
                    shared_flag[rv as usize] = true;
                }
            }
        }
    }
    let cross_tile_shared_vertices = shared_flag.into_iter().filter(|&b| b).count();

    EdgeAudit {
        affected_source_edges,
        lost_edges,
        lost_quad_diagonals,
        gained_edges,
        cross_tile_shared_vertices,
    }
}

/// Dynamic-world cache guard: validates that a cached `PartitionedPlan` still matches
/// ALL real inputs (vertices, indices, raw caller tiles, normalized section boundaries,
/// glass boundary, tree-tail declaration, scene generation, and partition mode/limit).
pub fn is_plan_valid_for(
    plan: &PartitionedPlan,
    vertices: &[RawVertexBits],
    indices: &[u32],
    tiles: &[Range<u32>],
    spec: PartitionSpec,
) -> bool {
    let Ok(groups) = normalize_ranges(indices.len(), tiles) else {
        return false;
    };
    plan.content_stamp == content_stamp_with_tiles(vertices, indices, tiles, &groups, spec)
}

// -----------------------------------------------------------------------------
// Engine integration adapter (compiled inside `sky-graphics`, excluded in
// `--cfg c5_standalone` CPU unit tests).
// -----------------------------------------------------------------------------
#[cfg(not(c5_standalone))]
mod engine_adapter {
    use super::*;
    use crate::gpu::{packed_buffer, w, FacadeVertex, Mesh, SurveyVertex};

    pub(in crate::gpu) struct Uploaded {
        v: w::Buffer,
        i: w::Buffer,
        index_format: w::IndexFormat,
        partitions: Box<[IndexPartition]>,
        glass_start: u32,
    }

    fn log_failure(msg: &str) {
        #[cfg(all(test, target_os = "macos"))]
        {
            eprintln!("{msg}");
        }
        #[cfg(not(all(test, target_os = "macos")))]
        {
            use std::sync::atomic::{AtomicBool, Ordering};
            static WARNED: AtomicBool = AtomicBool::new(false);
            if !WARNED.swap(true, Ordering::Relaxed) {
                eprintln!("{msg}");
            }
        }
    }

    /// Evaluate `SKY261_C5` and sibling switches fresh per page upload (no stale
    /// `OnceLock` cache across same-process switch changes or scene rebuilds).
    fn runtime_state() -> Option<(Config, SiblingEnv)> {
        let raw = std::env::var_os("SKY261_C5").map(|v| v.to_string_lossy().into_owned());
        let mut cfg = match parse_config(raw.as_deref()) {
            Ok(Some(cfg)) => cfg,
            Ok(None) => return None,
            Err(why) => {
                log_failure(&format!(
                    "SKY261_C5 disabled (exiting C5; host path unchanged): {why}"
                ));
                return None;
            }
        };
        #[cfg(all(test, target_os = "macos"))]
        {
            let trace = std::env::var_os("SKY261_C5_TRACE")
                .map(|v| v.to_string_lossy().into_owned());
            let log = std::env::var_os("SKY261_C5_LOG")
                .map(|v| v.to_string_lossy().into_owned());
            cfg.verbose = !is_inactive(trace.as_deref()) || !is_inactive(log.as_deref());
        }
        #[cfg(not(all(test, target_os = "macos")))]
        {
            cfg.verbose = false;
        }
        Some((cfg, SiblingEnv::from_process()))
    }

    pub(in crate::gpu) fn try_upload(
        d: &w::Device,
        m: &Mesh,
        facade: bool,
        c1_indices: Option<&[u32]>,
        wiring: WiringFlags,
    ) -> Option<Uploaded> {
        // C1/r4 `DrawDomain` contract: if `c1_draw.is_dense()` is true,
        // unconditionally abandon C5 upload before reading any config or buffers.
        if wiring.c1_dense {
            return None;
        }
        let (cfg, sib) = runtime_state()?;
        if m.indices.is_empty() || m.vertices.is_empty() {
            return None;
        }

        // Preserve streamed near-terrain tiles with instanced tree tails untouched.
        let has_tree_tail = m.cut as usize == m.indices.len()
            && m.glass_start > 0
            && m.tiles.is_empty()
            && m.scenery.is_empty();
        if has_tree_tail {
            return None;
        }

        let is_city_base = !facade && !m.scenery.is_empty() && m.tiles.is_empty();
        let decision = match evaluate_page_policy(
            cfg,
            &sib,
            wiring,
            facade,
            is_city_base,
            c1_indices.is_some(),
        ) {
            Ok(PageDecision::SkipOutOfScope) => return None,
            Ok(d) => d,
            Err(why) => {
                log_failure(&format!(
                    "SKY261_C5 fallback to non-C5 path (facade={facade} base={is_city_base}): {why}"
                ));
                return None;
            }
        };

        let ix_src: &[u32] = match decision {
            PageDecision::UseC1Indices => {
                let c1_ix = c1_indices?;
                // Defense-in-depth: prove `c1_draw` indexes original `m.vertices`
                // with matching encoded attributes (never dense/compacted `result.source` IDs).
                const _: () = assert!(
                    std::mem::size_of::<FacadeVertex>() == 24
                        && std::mem::size_of::<SurveyVertex>() == 28
                );
                let matches_source = if facade {
                    c1_indices_match_source(&m.indices, c1_ix, m.vertices.len(), |id| {
                        bytemuck::cast::<FacadeVertex, [u32; 6]>(FacadeVertex::encode(
                            &m.vertices[id as usize],
                        ))
                    })
                } else {
                    c1_indices_match_source(&m.indices, c1_ix, m.vertices.len(), |id| {
                        bytemuck::cast::<SurveyVertex, [u32; 7]>(SurveyVertex::quantize(
                            &m.vertices[id as usize],
                        ))
                    })
                };
                if !matches_source {
                    log_failure(
                        "SKY261_C5 fallback to C1 page buffers: c1_draw contains dense/non-source vertex IDs",
                    );
                    return None;
                }
                c1_ix
            }
            PageDecision::UseMeshIndices => &m.indices,
            PageDecision::SkipOutOfScope => return None,
        };

        if should_skip_small_page(cfg.mode, decision, m.vertices.len(), ix_src) {
            return None;
        }

        let mut ranges: Vec<Range<u32>> = Vec::with_capacity(m.tiles.len() + m.scenery.len() + 3);
        if !m.tiles.is_empty() || !m.scenery.is_empty() {
            ranges.extend(m.tiles.iter().map(|t| t.far.clone()));
            ranges.extend(m.scenery.iter().map(|t| t.far.clone()));
        } else {
            let len = ix_src.len() as u32;
            let mut cuts = [0u32, m.glass_start.min(len), m.cut.min(len), len];
            cuts.sort_unstable();
            for w in cuts.windows(2) {
                if w[0] < w[1] {
                    ranges.push(w[0]..w[1]);
                }
            }
        }

        let raw_verts: &[RawVertexBits] = bytemuck::cast_slice(&m.vertices);
        let plan = match build_partitions(
            raw_verts,
            ix_src,
            &ranges,
            cfg.mode,
            cfg.continuous_oversized,
            None,
            m.glass_start,
        ) {
            Ok(plan) => plan,
            Err(why) => {
                log_failure(&format!("SKY261_C5 fallback to non-C5 path: {why}"));
                return None;
            }
        };

        let v = if facade {
            packed_buffer(d, "Facade (C5)", w::BufferUsages::VERTEX, &plan.source, |&src| {
                FacadeVertex::encode(&m.vertices[src as usize])
            })
        } else if !m.tiles.is_empty() || !m.scenery.is_empty() {
            packed_buffer(
                d,
                "World survey (C5)",
                w::BufferUsages::VERTEX,
                &plan.source,
                |&src| SurveyVertex::quantize(&m.vertices[src as usize]),
            )
        } else {
            packed_buffer(d, "vertices (C5)", w::BufferUsages::VERTEX, &plan.source, |&src| {
                m.vertices[src as usize]
            })
        };
        let (i, index_format) = if cfg.force_u32_control {
            (
                packed_buffer(
                    d,
                    "local u32 control indices (C5)",
                    w::BufferUsages::INDEX,
                    &plan.indices,
                    |&idx| u32::from(idx),
                ),
                w::IndexFormat::Uint32,
            )
        } else {
            (
                packed_buffer(
                    d,
                    "local u16 indices (C5)",
                    w::BufferUsages::INDEX,
                    &plan.indices,
                    |&idx| idx,
                ),
                w::IndexFormat::Uint16,
            )
        };

        // CT5 P2 #1: C5 sees only the requested `SKY261_C4` env value, NOT whether C4's
        // decode/upload stage actually modified this page. Log `c4_requested` + `c4_hit=external`
        // so operators always cross-check `C4 decode active` or `C4 upload active` before certifying.
        #[cfg(all(test, target_os = "macos"))]
        if cfg.verbose {
            eprintln!(
                "SKY261_C5({:?}, {:?}, u32_ctrl={}): facade={} base={} c1_used={} c4_requested={:?} c4_hit=external d2_wired={} a6_wired={} verts {} -> {} indices={} parts={} splits={} ov={}",
                cfg.mode,
                cfg.scope,
                cfg.force_u32_control,
                facade,
                is_city_base,
                decision == PageDecision::UseC1Indices,
                sib.sky261_c4.as_deref().unwrap_or("off"),
                wiring.d2_wired,
                wiring.a6_wired,
                m.vertices.len(),
                plan.source.len(),
                plan.indices.len(),
                plan.partitions.len(),
                plan.split_tiles,
                plan.oversized_tiles
            );
        }

        Some(Uploaded {
            v,
            i,
            index_format,
            partitions: plan.runtime_partitions().into_boxed_slice(),
            glass_start: plan.glass_start,
        })
    }

    #[inline]
    pub(in crate::gpu) fn select(
        uploaded: Option<Uploaded>,
        v: w::Buffer,
        i: w::Buffer,
        index_format: w::IndexFormat,
        glass_start: u32,
    ) -> (w::Buffer, w::Buffer, w::IndexFormat, Box<[IndexPartition]>, u32) {
        match uploaded {
            Some(u) => (u.v, u.i, u.index_format, u.partitions, u.glass_start),
            None => (v, i, index_format, Box::new([]), glass_start),
        }
    }
}

#[cfg(not(c5_standalone))]
pub(super) use engine_adapter::{select, try_upload};

// -----------------------------------------------------------------------------
// Standalone CPU unit tests & CT counterexample regression suite
// -----------------------------------------------------------------------------
#[cfg(test)]
mod tests {
    use super::*;

    fn mk_vert(x: f32, y: f32, z: f32, mat: f32) -> RawVertexBits {
        [
            x.to_bits(),
            y.to_bits(),
            z.to_bits(),
            0.6f32.to_bits(),
            (-0.8f32).to_bits(),
            0.0f32.to_bits(),
            0.5f32.to_bits(),
            0.5f32.to_bits(),
            0.5f32.to_bits(),
            mat.to_bits(),
            3.5f32.to_bits(),
        ]
    }

    fn mk_unique_quad_mesh(
        num_quads: usize,
        quads_per_tile: usize,
    ) -> (Vec<RawVertexBits>, Vec<u32>, Vec<Range<u32>>) {
        let mut verts = Vec::with_capacity(num_quads * 4);
        let mut indices = Vec::with_capacity(num_quads * 6);
        let mut tiles = Vec::new();
        for q in 0..num_quads {
            if q % quads_per_tile == 0 {
                let s = (q * 6) as u32;
                let e = ((q + quads_per_tile).min(num_quads) * 6) as u32;
                tiles.push(s..e);
            }
            let base = verts.len() as u32;
            let fx = q as f32;
            verts.push(mk_vert(fx, 10.0, 0.0, 1.0));
            verts.push(mk_vert(fx + 1.0, 10.0, 0.0, 1.0));
            verts.push(mk_vert(fx + 1.0, 11.0, 0.0, 1.0));
            verts.push(mk_vert(fx, 11.0, 0.0, 1.0));
            indices.extend_from_slice(&[base, base + 1, base + 2, base, base + 2, base + 3]);
        }
        (verts, indices, tiles)
    }

    #[test]
    fn env_config_parser_handles_all_modes_and_safe_fallbacks() {
        assert_eq!(parse_config(None).unwrap(), None);
        assert_eq!(parse_config(Some("")).unwrap(), None);
        assert_eq!(parse_config(Some("0")).unwrap(), None);
        assert_eq!(parse_config(Some("off")).unwrap(), None);
        assert_eq!(parse_config(Some("OFF")).unwrap(), None);
        assert_eq!(parse_config(Some("Base")).unwrap(), None);
        assert_eq!(parse_config(Some(" off ")).unwrap(), None);
        assert_eq!(parse_config(Some("false")).unwrap(), None);
        assert_eq!(parse_config(Some("FALSE")).unwrap(), None);
        assert_eq!(parse_config(Some("none")).unwrap(), None);
        assert_eq!(parse_config(Some("  NONE \t")).unwrap(), None);
        for off in [
            None,
            Some(""),
            Some("0"),
            Some("off"),
            Some("OFF"),
            Some("Base"),
            Some(" off "),
            Some("false"),
            Some("FALSE"),
            Some("none"),
            Some("None"),
        ] {
            assert!(is_inactive(off), "expected inactive for {off:?}");
        }
        assert!(!is_inactive(Some("1")));
        assert!(!is_inactive(Some("reindex")));
        assert_eq!(
            parse_config(Some("window:3")).unwrap(),
            Some(Config::new(
                ShareMode::WindowDedup {
                    window: 3,
                    isolate_tiles: false
                },
                Scope::Facades
            ))
        );
        assert!(parse_config(Some("bogus")).is_err());
        assert!(parse_config(Some("window:2")).is_err());
        assert!(parse_config(Some("window:70000")).is_err());
    }

    #[test]
    fn ct_regression_window3_never_overflows_or_falls_back_on_quad_distance_4() {
        // CT counterexample: `window:3` with a 6-corner atomic quad `[v0, v1, v2, v0, v2, v3]`
        // where `v1 != v3` share identical 44-byte vertex bits (`distance = 5 - 1 = 4 > 3`)
        // right at the partition capacity cliff (`part_vert_count = limit - 3`)!
        // Previously `unit_new_keys` ignored the window distance inside a 6-corner unit,
        // under-counted `new_needed` by 1, and failed with `partition vertex overflow`!
        let mut verts = Vec::new();
        let mut indices = Vec::new();
        // 2 unique quads (8 verts) fill 8 of 11 slots; leaving 3 slots free.
        for q in 0..2 {
            let b = verts.len() as u32;
            let x = (q * 100) as f32;
            verts.push(mk_vert(x, 1.0, 0.0, 1.0));
            verts.push(mk_vert(x + 1.0, 1.0, 0.0, 1.0));
            verts.push(mk_vert(x + 1.0, 2.0, 0.0, 1.0));
            verts.push(mk_vert(x, 2.0, 0.0, 1.0));
            indices.extend_from_slice(&[b, b + 1, b + 2, b, b + 2, b + 3]);
        }
        // Quad 2: v1 and v3 have DISTINCT original IDs but IDENTICAL vertex data (offset 1 vs 5, dist=4 > 3).
        let b = verts.len() as u32;
        verts.push(mk_vert(500.0, 1.0, 0.0, 1.0)); // v0
        verts.push(mk_vert(501.0, 1.0, 0.0, 1.0)); // v1 (offset 1)
        verts.push(mk_vert(501.0, 2.0, 0.0, 1.0)); // v2
        verts.push(mk_vert(501.0, 1.0, 0.0, 1.0)); // v3 == v1 data, offset 5 (dist 4 > 3!)
        indices.extend_from_slice(&[b, b + 1, b + 2, b, b + 2, b + 3]);
        let tiles = vec![0..indices.len() as u32];

        let plan = build_partitions_with_limit(
            &verts,
            &indices,
            &tiles,
            ShareMode::WindowDedup {
                window: 3,
                isolate_tiles: false,
            },
            true,
            None,
            0,
            11,
        )
        .expect("window:3 must NEVER overflow or fall back!");
        assert_eq!(plan.partitions.len(), 2);
        assert_eq!(plan.split_tiles, 1);
        assert_eq!(audit_edges(&indices, &tiles, &plan).lost_quad_diagonals, 0);
    }

    #[test]
    fn ct_regression_window96_split_tiles_matches_actual_partition_span_and_no_spurious_split() {
        // CT counterexample: `window:96` where an earlier vertex `u` (key K) repeats at
        // offset 0 of a quad unit (`old_map` hit -> refreshes K's timestamp) and a fresh
        // vertex `u2 != u` with the SAME key K appears at offset 5 (within 5 <= 96 of
        // offset 0, but > 96 from `u`'s earlier appearance!).
        // Previously the atomic-unit pre-check skipped updating K's timestamp on the
        // `old_map` hit, over-counted `new_needed` by +1, flushed mid-tile, and left
        // `split_tiles == 0` while actually splitting the tile into 2 partitions!
        let mut verts = Vec::new();
        let mut indices = Vec::new();
        let key_k = mk_vert(999.0, 9.0, 9.0, 5.0);

        // Tile 0: 1 quad containing `u = 0` (key K) followed by 20 filler quads (120 corners > 96).
        let u = verts.len() as u32;
        verts.push(key_k);
        verts.push(mk_vert(1.0, 1.0, 0.0, 1.0));
        verts.push(mk_vert(2.0, 1.0, 0.0, 1.0));
        verts.push(mk_vert(3.0, 1.0, 0.0, 1.0));
        indices.extend_from_slice(&[u, u + 1, u + 2, u, u + 2, u + 3]);
        for q in 1..21 {
            let b = verts.len() as u32;
            let x = (q * 10) as f32;
            verts.push(mk_vert(x, 1.0, 0.0, 1.0));
            verts.push(mk_vert(x + 1.0, 1.0, 0.0, 1.0));
            verts.push(mk_vert(x + 1.0, 2.0, 0.0, 1.0));
            verts.push(mk_vert(x, 2.0, 0.0, 1.0));
            indices.extend_from_slice(&[b, b + 1, b + 2, b, b + 2, b + 3]);
        }
        let tile0_end = indices.len() as u32; // 126 corners (> 96!)

        // Tile 1: 1 quad `[u, v_b, v_c, u, v_c, u2]` where `u` is from Tile 0 (`old_map` hit)
        // and `u2 != u` has the same `key_k` (distance 5 <= 96 from `u` at offset 0!).
        // Tile 1 allocates ONLY 2 brand-new vertices (`v_b`, `v_c`).
        let vb = verts.len() as u32;
        verts.push(mk_vert(700.0, 1.0, 0.0, 1.0));
        let vc = verts.len() as u32;
        verts.push(mk_vert(701.0, 1.0, 0.0, 1.0));
        let u2 = verts.len() as u32;
        verts.push(key_k);
        indices.extend_from_slice(&[u, vb, vc, u, vc, u2]);
        let tiles = vec![0..tile0_end, tile0_end..indices.len() as u32];

        // Tile 0 uses 84 verts, Tile 1 needs EXACTLY 2 more verts -> total 86.
        // Set `max_part_verts = 86` (exact fit!).
        let plan = build_partitions_with_limit(
            &verts,
            &indices,
            &tiles,
            ShareMode::WindowDedup {
                window: 96,
                isolate_tiles: false,
            },
            true,
            None,
            0,
            86,
        )
        .unwrap();
        // Both tiles fit cleanly in 1 single partition (0 splits)!
        assert_eq!(plan.partitions.len(), 1);
        assert_eq!(plan.split_tiles, 0);

        // And with a smaller limit (50) where Tile 0 genuinely splits, `split_tiles` MUST
        // equal the exact count of tiles spanning > 1 partition!
        let plan_split = build_partitions_with_limit(
            &verts,
            &indices,
            &tiles,
            ShareMode::WindowDedup {
                window: 96,
                isolate_tiles: false,
            },
            true,
            None,
            0,
            50,
        )
        .unwrap();
        let actual_split_count = tiles
            .iter()
            .filter(|t| {
                let mut touched = 0usize;
                emit_draws(&plan_split.partitions, (*t).clone(), |_, _| touched += 1);
                touched > 1
            })
            .count();
        assert_eq!(plan_split.split_tiles, actual_split_count);
        assert!(actual_split_count >= 1);
    }

    #[test]
    fn ct_regression_cache_stamp_binds_glass_boundary_and_partition_boundaries() {
        let (verts, indices, tiles_a) = mk_unique_quad_mesh(12, 6);
        let tiles_b = vec![0..24, 24..72]; // Different tile/partition boundaries, same verts & indices!

        let spec_a = PartitionSpec::new(ShareMode::Reindex, true, None, 18);
        let plan_a = build_partitions(&verts, &indices, &tiles_a, spec_a.mode, true, None, 18).unwrap();
        assert!(is_plan_valid_for(&plan_a, &verts, &indices, &tiles_a, spec_a));

        // 1. Changing ONLY `orig_glass_start` (18 -> 24) MUST invalidate the cache!
        let spec_glass = PartitionSpec::new(ShareMode::Reindex, true, None, 24);
        assert!(!is_plan_valid_for(&plan_a, &verts, &indices, &tiles_a, spec_glass));
        assert!(matches!(
            verify_plan(&verts, &indices, &tiles_a, spec_glass, &plan_a),
            Err(VerifyError::StampMismatch { .. })
        ));

        // 2. Changing ONLY tile/partition boundaries MUST invalidate the cache!
        assert!(!is_plan_valid_for(&plan_a, &verts, &indices, &tiles_b, spec_a));
        assert!(matches!(
            verify_plan(&verts, &indices, &tiles_b, spec_a, &plan_a),
            Err(VerifyError::StampMismatch { .. })
        ));

        // 3. Changing ONLY share mode or max_part_verts MUST invalidate the cache!
        let spec_mode = PartitionSpec::new(ShareMode::TileDedup, true, None, 18);
        assert!(!is_plan_valid_for(&plan_a, &verts, &indices, &tiles_a, spec_mode));
        let mut spec_lim = spec_a;
        spec_lim.max_part_verts = 32_768;
        assert!(!is_plan_valid_for(&plan_a, &verts, &indices, &tiles_a, spec_lim));
    }

    #[test]
    fn ct_regression_a1_original_id_subset_and_a6_d2_base0_counterexamples() {
        // Build 2 partitions of 40 verts each (80 verts total, 20 quads across 2 tiles).
        let (verts, indices, tiles) = mk_unique_quad_mesh(20, 10);
        let plan = build_partitions_with_limit(
            &verts,
            &indices,
            &tiles,
            ShareMode::TileDedup,
            true,
            None,
            0,
            24,
        )
        .unwrap();
        assert!(plan.partitions.len() >= 2);

        // Counterexample A1: an A1 selective subset buffer stores ORIGINAL vertex IDs
        // from tile 1 (`orig_idx` in `verts`), and draws against C5's compacted `plan.source`
        // with `base_vertex = 0` -> either out-of-bounds or reads the WRONG vertex!
        let orig_corner = indices[tiles[1].start as usize] as usize;
        let orig_v = verts[orig_corner];
        let a1_wrong = plan.source.get(orig_corner).map(|&s| verts[s as usize]);
        assert_ne!(
            a1_wrong,
            Some(orig_v),
            "A1 original-ID subset must fail against C5 compacted vertex buffer"
        );

        // Counterexample A6 / D2: drawing tile 1 with `base_vertex = 0` reads partition 0's
        // vertices instead of partition 1's; drawing through `emit_draws` reads exact vertices!
        let p1_start = plan.partitions[1].indices.start as usize;
        let wrong_base0 = verts[plan.source[usize::from(plan.indices[p1_start])] as usize];
        let expected = verts[indices[p1_start] as usize];
        assert_ne!(wrong_base0, expected);

        let mut checked = 0usize;
        emit_draws(&plan.partitions, tiles[1].clone(), |sub, bv| {
            for corner in sub.start as usize..sub.end as usize {
                let got = verts[plan.source[bv as usize + usize::from(plan.indices[corner])] as usize];
                assert_eq!(got, verts[indices[corner] as usize]);
                checked += 1;
            }
        });
        assert_eq!(checked, (tiles[1].end - tiles[1].start) as usize);
    }

    #[test]
    fn mutual_exclusion_matrix_covers_a1_a6_b1_c1_c4_d2() {
        let all_wired = WiringFlags {
            c1_wired: true,
            c1_dense: false,
            c4_gpu_wired: true,
            c4_lean_wired: true,
            c4_r2_wired: true,
            c4_r3_wired: true,
            d2_wired: true,
            d2_r2_wired: true,
            a6_wired: true,
            a5_wired: true,
        };
        let none_wired = WiringFlags::default();

        // A1 off + B1 off -> normal.
        assert_eq!(
            evaluate_page_policy(
                Config::new(ShareMode::TileDedup, Scope::Facades),
                &SiblingEnv::default(),
                none_wired,
                true,
                false,
                false
            ),
            Ok(PageDecision::UseMeshIndices)
        );
        // A1 selective -> rejected.
        for a in ["glass", "frame", "skin"] {
            let e = SiblingEnv {
                sky261_a: Some(a.into()),
                ..Default::default()
            };
            assert!(evaluate_page_policy(
                Config::new(ShareMode::Reindex, Scope::Facades),
                &e,
                all_wired,
                true,
                false,
                false
            )
            .is_err());
        }
        // B1 active -> rejected.
        for b in ["g1", "c1", "1"] {
            let e = SiblingEnv {
                sky261_b: Some(b.into()),
                ..Default::default()
            };
            assert!(evaluate_page_policy(
                Config::new(ShareMode::Reindex, Scope::Facades),
                &e,
                all_wired,
                true,
                false,
                false
            )
            .is_err());
        }
        // A6 active: Facades scope OK; AllStatic requires a6_wired!
        let a6_env = SiblingEnv {
            sky261_a6: Some("far".into()),
            ..Default::default()
        };
        assert_eq!(
            evaluate_page_policy(
                Config::new(ShareMode::TileDedup, Scope::Facades),
                &a6_env,
                none_wired,
                true,
                false,
                false
            ),
            Ok(PageDecision::UseMeshIndices)
        );
        assert!(evaluate_page_policy(
            Config::new(ShareMode::Reindex, Scope::AllStatic),
            &a6_env,
            none_wired,
            false,
            true,
            false
        )
        .is_err());
        assert_eq!(
            evaluate_page_policy(
                Config::new(ShareMode::Reindex, Scope::AllStatic),
                &a6_env,
                all_wired,
                false,
                true,
                false
            ),
            Ok(PageDecision::UseMeshIndices)
        );
        // D2 active: Facades scope OK; AllStatic requires d2_wired!
        let d2_env = SiblingEnv {
            sky261_d2: Some("1".into()),
            ..Default::default()
        };
        assert!(evaluate_page_policy(
            Config::new(ShareMode::Reindex, Scope::AllStatic),
            &d2_env,
            none_wired,
            false,
            true,
            false
        )
        .is_err());
        assert_eq!(
            evaluate_page_policy(
                Config::new(ShareMode::Reindex, Scope::AllStatic),
                &d2_env,
                all_wired,
                false,
                true,
                false
            ),
            Ok(PageDecision::UseMeshIndices)
        );
        // C1 + C5: requires c1_wired + Reindex + has_c1_override.
        let c1_env = SiblingEnv {
            sky261_c: Some("plane".into()),
            ..Default::default()
        };
        assert_eq!(
            evaluate_page_policy(
                Config::new(ShareMode::Reindex, Scope::Facades),
                &c1_env,
                all_wired,
                true,
                false,
                true
            ),
            Ok(PageDecision::UseC1Indices)
        );
        assert!(evaluate_page_policy(
            Config::new(ShareMode::TileDedup, Scope::Facades),
            &c1_env,
            all_wired,
            true,
            false,
            true
        )
        .is_err());
        assert!(evaluate_page_policy(
            Config::new(ShareMode::Reindex, Scope::Facades),
            &c1_env,
            none_wired,
            true,
            false,
            true
        )
        .is_err());
        assert!(evaluate_page_policy(
            Config::new(ShareMode::Reindex, Scope::Facades),
            &c1_env,
            all_wired,
            true,
            false,
            false
        )
        .is_err());
        // C4 / C4 lean: requires matching hook + Reindex.
        let c4_lean = SiblingEnv {
            sky261_c4: Some("decode".into()),
            ..Default::default()
        };
        assert_eq!(
            evaluate_page_policy(
                Config::new(ShareMode::Reindex, Scope::Facades),
                &c4_lean,
                all_wired,
                true,
                false,
                false
            ),
            Ok(PageDecision::UseMeshIndices)
        );
        assert!(evaluate_page_policy(
            Config::new(ShareMode::Reindex, Scope::Facades),
            &c4_lean,
            WiringFlags {
                c4_gpu_wired: true,
                ..Default::default()
            },
            true,
            false,
            false
        )
        .is_err());
        assert!(evaluate_page_policy(
            Config::new(ShareMode::TileDedup, Scope::Facades),
            &c4_lean,
            all_wired,
            true,
            false,
            false
        )
        .is_err());
        // C4/r2 (`decode_local`, `decode_tile`) + C5 reindex/reindex_all -> allowed iff c4_r2_wired!
        for c4_r2_mode in ["decode_local", "decode_tile"] {
            let e = SiblingEnv {
                sky261_c4: Some(c4_r2_mode.into()),
                ..Default::default()
            };
            assert_eq!(
                evaluate_page_policy(
                    Config::new(ShareMode::Reindex, Scope::Facades),
                    &e,
                    all_wired,
                    true,
                    false,
                    false
                ),
                Ok(PageDecision::UseMeshIndices)
            );
            assert_eq!(
                evaluate_page_policy(
                    Config::new(ShareMode::Reindex, Scope::AllStatic),
                    &e,
                    all_wired,
                    true,
                    false,
                    false
                ),
                Ok(PageDecision::UseMeshIndices)
            );
            // Older C4/lean without r2 level 3/4 -> MUST reject (no fake-on!).
            assert!(evaluate_page_policy(
                Config::new(ShareMode::Reindex, Scope::Facades),
                &e,
                WiringFlags {
                    c4_lean_wired: true,
                    c4_gpu_wired: true,
                    ..Default::default()
                },
                true,
                false,
                false
            )
            .is_err());
            // Non-reindex mode -> MUST reject!
            assert!(evaluate_page_policy(
                Config::new(ShareMode::TileDedup, Scope::Facades),
                &e,
                all_wired,
                true,
                false,
                false
            )
            .is_err());
        }
        // C1/r2 `compact` / `compact_strict` renumbers against internal source -> MUST reject!
        for c1_bad in ["compact", "compact_strict"] {
            let e = SiblingEnv {
                sky261_c: Some(c1_bad.into()),
                ..Default::default()
            };
            assert!(evaluate_page_policy(
                Config::new(ShareMode::Reindex, Scope::Facades),
                &e,
                all_wired,
                true,
                false,
                true
            )
            .is_err());
        }
    }

    #[test]
    fn metal_65535_boundary_and_quad_cliff_and_fault_injection() {
        for (n_verts, expect_parts) in [(65_535usize, 1usize), (65_536, 2)] {
            let mut verts = Vec::with_capacity(n_verts);
            for i in 0..n_verts {
                verts.push(mk_vert(i as f32, 2.0, (i % 97) as f32, 1.0));
            }
            let mut indices = Vec::new();
            let mut i = 0usize;
            while i + 3 <= n_verts {
                indices.extend_from_slice(&[i as u32, (i + 1) as u32, (i + 2) as u32]);
                i += 3;
            }
            if i < n_verts {
                indices.extend_from_slice(&[i as u32, (i + 1).min(n_verts - 1) as u32, 0]);
            }
            let tiles = vec![0..indices.len() as u32];
            let plan = build_partitions(&verts, &indices, &tiles, ShareMode::Reindex, true, None, 0)
                .unwrap();
            assert_eq!(plan.partitions.len(), expect_parts);
            assert!(plan.indices.iter().all(|&x| x < PRIMITIVE_RESTART_U16));
        }

        let (verts, indices, tiles) = mk_unique_quad_mesh(16_384, 16_384);
        let plan =
            build_partitions(&verts, &indices, &tiles, ShareMode::Reindex, true, None, 0).unwrap();
        assert_eq!(plan.partitions.len(), 2);
        assert_eq!(plan.split_tiles, 1);
        assert_eq!(audit_edges(&indices, &tiles, &plan).lost_quad_diagonals, 0);

        let spec = PartitionSpec::new(ShareMode::Reindex, true, None, 0);
        let mut bad = plan.clone();
        bad.indices[0] = PRIMITIVE_RESTART_U16;
        assert_eq!(
            verify_plan(&verts, &indices, &tiles, spec, &bad),
            Err(VerifyError::PrimitiveRestartSentinel { corner: 0 })
        );

        // CT r1.md §1: setting non-empty partition's vertex_count = 0 MUST be caught!
        let mut bad_vc = plan.clone();
        bad_vc.partitions[0].vertex_count = 0;
        assert!(matches!(
            verify_plan(&verts, &indices, &tiles, spec, &bad_vc),
            Err(VerifyError::BadPartitionVertices { part: 0, .. })
        ));

        // CT r1.md §1: reversed range 6..3 MUST be rejected (not silently treated as empty)!
        assert!(normalize_ranges(12, &[6..3]).is_err());

        // CT r1.md §1: scene_generation change invalidates cache stamp!
        let mut spec_gen = spec;
        spec_gen.scene_generation = 1;
        assert!(!is_plan_valid_for(&plan, &verts, &indices, &tiles, spec_gen));
    }

    #[test]
    fn ct_exact_real_limit_reproducers_window3_and_window96_and_reverse_65541() {
        // 1. CT r1.md §1 exact Case 1 (`window:3` at real MAX_PART_VERTS = 65_535):
        //    First 65,532 corners use unique IDs 0..65532, followed by
        //    [65532, 65533, 65534, 65533, 65534, 65535] where vertex 65535 == 65532.
        let mut v1: Vec<RawVertexBits> = (0..65_536usize)
            .map(|i| mk_vert(i as f32, 1.0, (i % 101) as f32, 1.0))
            .collect();
        v1[65_535] = v1[65_532];
        let mut ix1: Vec<u32> = (0..65_532u32).collect();
        ix1.extend_from_slice(&[65_532, 65_533, 65_534, 65_533, 65_534, 65_535]);
        let t1 = vec![0..ix1.len() as u32];
        let p1 = build_partitions(
            &v1,
            &ix1,
            &t1,
            ShareMode::WindowDedup {
                window: 3,
                isolate_tiles: false,
            },
            true,
            None,
            0,
        )
        .expect("CT window:3 real-limit case must succeed without overflow/fallback");
        assert_eq!(p1.partitions.len(), 2);
        assert_eq!(p1.split_tiles, 1);
        assert_eq!(p1.oversized_tiles, 1);

        // 2. CT r1.md §1 exact Case 2 (`window:96` at real MAX_PART_VERTS = 65_535):
        //    First 65,535 corners use unique IDs 0..65535, followed by [0, 65535, 1]
        //    where vertex 65535 == 0. Old ID 0 refreshes timestamp at corner 65535,
        //    so corner 65536 (vertex 65535) reuses 0 (distance 1 <= 96) -> fits in
        //    1 SINGLE partition with split_tiles == 0!
        let mut v2: Vec<RawVertexBits> = (0..65_536usize)
            .map(|i| mk_vert(i as f32, 2.0, (i % 97) as f32, 2.0))
            .collect();
        v2[65_535] = v2[0];
        let mut ix2: Vec<u32> = (0..65_535u32).collect();
        ix2.extend_from_slice(&[0, 65_535, 1]);
        let t2 = vec![0..ix2.len() as u32];
        let p2 = build_partitions(
            &v2,
            &ix2,
            &t2,
            ShareMode::WindowDedup {
                window: 96,
                isolate_tiles: false,
            },
            true,
            None,
            0,
        )
        .expect("CT window:96 real-limit case must succeed");
        assert_eq!(p2.partitions.len(), 1, "must NOT split into 2 segments");
        assert_eq!(p2.split_tiles, 0);
        assert_eq!(p2.oversized_tiles, 0);
        assert!(p2.is_single_zero_base());

        // 3. CT r1.md §1 reverse-order 65,541-vertex counterexample:
        //    Corner 65,535 has original ID 5, local index 0 in partition 1 (base_vertex=65535);
        //    hardcoded base=0 reads source ID 65,540 instead of 5!
        let v3: Vec<RawVertexBits> = (0..65_541usize)
            .map(|i| mk_vert(i as f32, 3.0, 0.0, 3.0))
            .collect();
        let ix3: Vec<u32> = (0..65_541u32).rev().collect();
        // Make multiple of 3: 65,541 -> trim to 65,541? Wait: 65541 % 3 == 0 (6+5+5+4+1=21)!
        assert_eq!(ix3.len() % 3, 0);
        let t3 = vec![0..ix3.len() as u32];
        let p3 = build_partitions(&v3, &ix3, &t3, ShareMode::Reindex, true, None, 0).unwrap();
        assert_eq!(p3.partitions.len(), 2);
        assert_eq!(p3.indices[65_535], 0);
        assert_eq!(p3.partitions[1].base_vertex, 65_535);
        // Wrong base=0 reads source ID 65,540; correct base_vertex=65,535 reads source ID 5!
        assert_eq!(p3.source[0], 65_540);
        assert_eq!(p3.source[65_535], 5);

        // 4. Verify `reindex_u32` attribution control parses cleanly.
        let ctrl = parse_config(Some("reindex_u32")).unwrap().unwrap();
        assert_eq!(ctrl.mode, ShareMode::Reindex);
        assert!(ctrl.force_u32_control);

        // 5. Verify SKY261_C4_IO + SKY261_C5 explicit mutual exclusion (no fake-on).
        let c4_io_env = SiblingEnv {
            sky261_c4: Some("decode_tile".into()),
            sky261_c4_io: Some("pack".into()),
            ..Default::default()
        };
        assert!(evaluate_page_policy(
            Config::new(ShareMode::Reindex, Scope::Facades),
            &c4_io_env,
            WiringFlags {
                c4_r2_wired: true,
                c4_lean_wired: true,
                c4_gpu_wired: true,
                ..Default::default()
            },
            true,
            false,
            false
        )
        .is_err());
    }

    #[test]
    fn ct_regression_e2_box3_culling_semantics_with_u16_partitions_and_page00() {
        // Verify geometric & culling semantics of E2/r2 (`Bounds::new` + `f.sector` / `f.land`)
        // combined with C5/r2 16-bit local indices + `partitions`:
        // 1. Build a 5-tile mesh where Tile 2 is oversized (split across 2 partitions) and
        //    tiles sit in disjoint world-X bands so E2's Box3 AABB cleanly discriminates them.
        let mut verts = Vec::new();
        let mut indices = Vec::new();
        let mut tiles = Vec::new();
        let tile_quads = [4usize, 4, 10, 4, 4]; // Tile 2 has 40 raw verts (> limit 24 -> split!)
        for (tid, &nq) in tile_quads.iter().enumerate() {
            let s = indices.len() as u32;
            let x_band = tid as f32 * 100.0;
            for q in 0..nq {
                let b = verts.len() as u32;
                let fx = x_band + q as f32 * 2.0;
                verts.push(mk_vert(fx, 10.0, 0.0, 1.0));
                verts.push(mk_vert(fx + 1.0, 10.0, 0.0, 1.0));
                verts.push(mk_vert(fx + 1.0, 11.0, 0.0, 1.0));
                verts.push(mk_vert(fx, 11.0, 0.0, 1.0));
                indices.extend_from_slice(&[b, b + 1, b + 2, b, b + 2, b + 3]);
            }
            tiles.push(s..indices.len() as u32);
        }

        // Compute E2-style per-tile world AABB (min_x, max_x) BEFORE C5 partitioning.
        let e2_tile_aabb: Vec<(f32, f32)> = tiles
            .iter()
            .map(|r| {
                let mut lo = f32::INFINITY;
                let mut hi = f32::NEG_INFINITY;
                for &i in &indices[r.start as usize..r.end as usize] {
                    let x = f32::from_bits(verts[i as usize][0]);
                    lo = lo.min(x);
                    hi = hi.max(x);
                }
                (lo, hi)
            })
            .collect();

        let plan = build_partitions_with_limit(
            &verts,
            &indices,
            &tiles,
            ShareMode::TileDedup,
            true,
            None,
            0,
            24,
        )
        .unwrap();
        // Tile 2 genuinely spans >= 2 partitions.
        let mut tile2_parts = 0usize;
        emit_draws(&plan.partitions, tiles[2].clone(), |_, _| tile2_parts += 1);
        assert!(tile2_parts >= 2);

        // Simulate E2 mirror_runs culling: keep Tiles 0, 2 (oversized!), and 4; cull Tiles 1 and 3.
        let keep_mask = [true, false, true, false, true];
        let mut submitted_corners = Vec::new();
        let mut run = 0u32..0u32;
        for (tid, t) in tiles.iter().enumerate() {
            if !keep_mask[tid] {
                continue;
            }
            if run.end != t.start {
                if !run.is_empty() {
                    emit_draws(&plan.partitions, run.clone(), |sub, bv| {
                        for k in sub.start as usize..sub.end as usize {
                            let rv = bv as usize + usize::from(plan.indices[k]);
                            submitted_corners.push((k, verts[plan.source[rv] as usize]));
                        }
                    });
                }
                run = t.clone();
            } else {
                run.end = t.end;
            }
        }
        if !run.is_empty() {
            emit_draws(&plan.partitions, run, |sub, bv| {
                for k in sub.start as usize..sub.end as usize {
                    let rv = bv as usize + usize::from(plan.indices[k]);
                    submitted_corners.push((k, verts[plan.source[rv] as usize]));
                }
            });
        }

        // Verify: (a) exact corner count of kept tiles (0, 2, 4), (b) 0 corners from culled
        // tiles (1, 3), (c) every kept corner lies inside its E2 Box3 AABB and matches source
        // vertex bits identically!
        let expected_corners: Vec<(usize, RawVertexBits)> = tiles
            .iter()
            .enumerate()
            .filter(|(tid, _)| keep_mask[*tid])
            .flat_map(|(_, r)| (r.start as usize..r.end as usize).map(|k| (k, verts[indices[k] as usize])))
            .collect();
        assert_eq!(submitted_corners, expected_corners);

        for (k, v) in &submitted_corners {
            let x = f32::from_bits(v[0]);
            let tid = tiles
                .iter()
                .position(|r| (*k as u32) >= r.start && (*k as u32) < r.end)
                .unwrap();
            assert!(keep_mask[tid]);
            assert!(x >= e2_tile_aabb[tid].0 && x <= e2_tile_aabb[tid].1);
        }
    }

    #[test]
    fn ct2_regression_a5_blocks_c5_and_prevents_reverse_65541_and_u16_on_u32_corruption() {
        // 1. Reproduce CT2 exact 65,541 reverse-order vertex counterexample:
        //    Without the A5 guard, C5 splits 65,541 corners into 2 u16 partitions
        //    (base 0 and base 65535); corner 65,535 expects original vertex ID 5,
        //    but A5 draws page.i with base_vertex = 0 -> reads source[0] = 65,540!
        //    And A5's sidecar `ext_buffer` stores u32 original IDs [65540, 65539, ...],
        //    so binding `ext_buffer` with C5's `page.index_format = Uint16` reads
        //    corrupted u16 half-words `[4, 1, 3, 1, ...]` instead of `[65540, 65539, ...]`.
        let verts: Vec<RawVertexBits> = (0..65_541u32).map(|i| [i; 11]).collect();
        let inverse: Vec<u32> = (0..65_541u32).rev().collect();
        let plan = build_partitions(&verts, &inverse, &[0..65_541], ShareMode::Reindex, true, None, 0)
            .unwrap();
        let slot = plan.indices[65_535] as usize;
        assert_eq!(slot, 0);
        let wrong_base0 = plan.source[slot];
        let right_base = plan.source[slot + plan.partitions[1].base_vertex as usize];
        assert_eq!(wrong_base0, 65_540);
        assert_eq!(right_base, 5);

        // Demonstrate u16-reads-u32 sidecar corruption when page.index_format is Uint16:
        let sidecar_u32: [u32; 2] = [65_540, 65_539];
        let bytes: Vec<u8> = sidecar_u32.iter().flat_map(|x| x.to_le_bytes()).collect();
        let misread_u16: Vec<u16> = bytes
            .chunks_exact(2)
            .map(|c| u16::from_le_bytes([c[0], c[1]]))
            .collect();
        assert_eq!(misread_u16, vec![4u16, 1, 3, 1]);

        // 2. Verify C5 R3 explicitly refuses ALL active SKY261_A5 modes (forcing
        //    fallback to untouched original u32 + base=0 where corner 65,535 == 5!).
        for a5_mode in ["1", "chunk", "chunk_tight", "facade", "facade_framed", "null", "fault_invert"] {
            let env = SiblingEnv {
                sky261_a5: Some(a5_mode.into()),
                ..Default::default()
            };
            for c5_str in ["reindex", "reindex_u32", "reindex_all", "tile", "tile_all"] {
                let cfg = parse_config(Some(c5_str)).unwrap().unwrap();
                for facade in [true, false] {
                    let res = evaluate_page_policy(
                        cfg,
                        &env,
                        WiringFlags {
                            a5_wired: true,
                            ..Default::default()
                        },
                        facade,
                        !facade,
                        false,
                    );
                    assert!(
                        res.is_err(),
                        "C5={c5_str} MUST fall back when SKY261_A5={a5_mode} (facade={facade})"
                    );
                }
            }
        }

        // 3. When SKY261_A5 is off/0/base/unset, C5 proceeds normally.
        for a5_off in [None, Some(""), Some("0"), Some("off"), Some("OFF"), Some("base")] {
            let env = SiblingEnv {
                sky261_a5: a5_off.map(str::to_owned),
                ..Default::default()
            };
            let cfg = parse_config(Some("reindex")).unwrap().unwrap();
            assert_eq!(
                evaluate_page_policy(
                    cfg,
                    &env,
                    WiringFlags {
                        a5_wired: true,
                        ..Default::default()
                    },
                    true,
                    false,
                    false
                ),
                Ok(PageDecision::UseMeshIndices)
            );
        }
    }

    #[test]
    fn ct2_regression_split_tiles_exact_on_131073_two_tile_boundary_all_five_modes() {
        // Exact CT2 reproducer from review/CT2/probe.py:
        // 131,073 unique sequential vertices, 2 tiles [0..65535, 65535..131073].
        // Tile 0 fills partition 0 to exact capacity 65,535; Tile 1's first unit
        // flushes partition 0 and then Tile 1 spans partitions 1 and 2 -> actual=1!
        let many: Vec<u32> = (0u32..131_073).collect();
        let verts: Vec<RawVertexBits> = many.iter().map(|&i| [i; 11]).collect();
        let tiles = [0..65_535u32, 65_535..131_073u32];
        let modes = [
            ShareMode::Reindex,
            ShareMode::TileDedup,
            ShareMode::PartDedup,
            ShareMode::WindowDedup {
                window: 3,
                isolate_tiles: true,
            },
            ShareMode::WindowDedup {
                window: 96,
                isolate_tiles: false,
            },
        ];
        for mode in modes {
            let plan = build_partitions(&verts, &many, &tiles, mode, true, None, 0).unwrap();
            let mut actual = 0usize;
            for r in &tiles {
                let mut draws = 0usize;
                emit_draws(&plan.partitions, r.clone(), |sub, b| {
                    draws += 1;
                    for k in sub {
                        assert_eq!(plan.source[b as usize + plan.indices[k as usize] as usize], k);
                    }
                });
                actual += usize::from(draws > 1);
            }
            assert_eq!(actual, 1, "mode={mode:?} actual split tiles");
            assert_eq!(plan.split_tiles, 1, "mode={mode:?} reported split_tiles MUST be 1");
            assert_eq!(plan.partitions.len(), 3, "mode={mode:?} expected 3 partitions");

            // Also verify tampered split_tiles == 0 is caught by verify_plan!
            let mut tampered = plan.clone();
            tampered.split_tiles = 0;
            let spec = PartitionSpec::new(mode, true, None, 0);
            assert_eq!(
                verify_plan(&verts, &many, &tiles, spec, &tampered),
                Err(VerifyError::SplitTilesMismatch {
                    expected: 1,
                    got: 0
                })
            );
        }
    }

    #[test]
    fn ct2_regression_lost_quad_diagonals_catches_stolen_prefix_quad_split() {
        // Exact CT2 reproducer from review/CT2/r2.md:
        // 0..65531 followed by 0 (65,532 corners = 21,844 tris, 65,531 unique verts),
        // then T_a=[65531,65533,65532], T_b=[65532,65533,65534], T_c=[65532,65534,65535].
        // Because T_a shares edge {65532,65533} with T_b, greedy pairing pairs (T_a, T_b)
        // and splits the real standard quad (T_b, T_c) across partitions (diagonal {65532,65534}).
        // Non-circular sliding-window `audit_edges` MUST report lost_quad_diagonals == 1!
        let verts: Vec<RawVertexBits> = (0..65_536u32).map(|i| [i; 11]).collect();
        let mut ix: Vec<u32> = (0..65_531u32).collect();
        ix.push(0);
        let ta_start = ix.len() as u32; // 65532
        ix.extend_from_slice(&[65_531, 65_533, 65_532]);
        let tb_start = ix.len() as u32; // 65535
        ix.extend_from_slice(&[65_532, 65_533, 65_534]);
        let tc_start = ix.len() as u32; // 65538
        ix.extend_from_slice(&[65_532, 65_534, 65_535]);
        assert_eq!(ix.len(), 65_541);
        let tiles = [0..ix.len() as u32];

        let plan = build_partitions(&verts, &ix, &tiles, ShareMode::Reindex, true, None, 0).unwrap();
        assert_eq!(plan.partitions.len(), 2);
        assert_eq!(plan.split_tiles, 1);

        // Non-circular audit catches BOTH lost_edges == 1 and lost_quad_diagonals == 1!
        let audit = audit_edges(&ix, &tiles, &plan);
        assert_eq!(audit.lost_edges, 1);
        assert_eq!(audit.lost_quad_diagonals, 1);

        // Ground-truth source-quad audit distinguishes the true quad (T_b, T_c) from (T_a, T_b):
        let real_quad = audit_source_quads(&ix, &[(tb_start, tc_start)], &plan);
        assert_eq!(real_quad.total_source_quads, 1);
        assert_eq!(real_quad.split_source_quads, 1);
        let prefix_pair = audit_source_quads(&ix, &[(ta_start, tb_start)], &plan);
        assert_eq!(prefix_pair.total_source_quads, 1);
        assert_eq!(prefix_pair.split_source_quads, 0);
    }

    #[test]
    fn ct2_regression_cross_group_guards_house_window_c6_a6r2_d2r2_c2_b_base_and_a1() {
        let cfg_fac = Config::new(ShareMode::Reindex, Scope::Facades);
        let cfg_all = Config::new(ShareMode::Reindex, Scope::AllStatic);
        let full_w = WiringFlags {
            c1_wired: true,
            c1_dense: false,
            c4_gpu_wired: true,
            c4_lean_wired: true,
            c4_r2_wired: true,
            c4_r3_wired: true,
            d2_wired: true,
            d2_r2_wired: true,
            a6_wired: true,
            a5_wired: true,
        };

        // 1. HOUSE & WINDOW (A1 R2/R3)
        for env in [
            SiblingEnv { sky261_house: Some("blocks".into()), ..Default::default() },
            SiblingEnv { sky261_house: Some("marked".into()), ..Default::default() },
            SiblingEnv { sky261_window: Some("glass".into()), ..Default::default() },
            SiblingEnv { sky261_window: Some("coat".into()), ..Default::default() },
        ] {
            assert!(evaluate_page_policy(cfg_fac, &env, full_w, true, false, false).is_err());
            assert!(evaluate_page_policy(cfg_all, &env, full_w, false, true, false).is_err());
        }

        // 2. C6 family (`SKY261_C6`, `SKY261_C6_PAGE`, `SKY261_C6_KEY`, `SKY261_C6_B6`)
        for env in [
            SiblingEnv { sky261_c6: Some("share".into()), ..Default::default() },
            SiblingEnv { sky261_c6_page: Some("order".into()), ..Default::default() },
            SiblingEnv { sky261_c6_key: Some("first_pack".into()), ..Default::default() },
            SiblingEnv { sky261_c6_b6: Some("1".into()), ..Default::default() },
        ] {
            assert!(evaluate_page_policy(cfg_fac, &env, full_w, true, false, false).is_err());
            assert!(evaluate_page_policy(cfg_all, &env, full_w, false, true, false).is_err());
        }

        // 3. A6R2, C2, B_BASE, B5, B6, A1 selective
        for env in [
            SiblingEnv { sky261_a6r2: Some("1".into()), ..Default::default() },
            SiblingEnv { sky261_c2: Some("full".into()), ..Default::default() },
            SiblingEnv { sky261_c2: Some("index".into()), ..Default::default() },
            SiblingEnv { sky261_b_base: Some("1".into()), ..Default::default() },
            SiblingEnv { sky261_b5: Some("1".into()), ..Default::default() },
            SiblingEnv { sky261_b6: Some("1".into()), ..Default::default() },
            SiblingEnv { sky261_a1: Some("skin".into()), ..Default::default() },
        ] {
            assert!(evaluate_page_policy(cfg_fac, &env, full_w, true, false, false).is_err());
            assert!(evaluate_page_policy(cfg_all, &env, full_w, false, true, false).is_err());
        }
        // A1=full is compatible just like SKY261_A=full
        let a1_full = SiblingEnv {
            sky261_a1: Some("full".into()),
            ..Default::default()
        };
        assert_eq!(
            evaluate_page_policy(cfg_fac, &a1_full, full_w, true, false, false),
            Ok(PageDecision::UseMeshIndices)
        );

        // 4. D2 R2 guard: when d2_wired == false, BOTH places[0] AND district pages
        //    (facade == true) MUST refuse SKY261_D2 to prevent base=0 wrong-vertex reads!
        let d2_env = SiblingEnv {
            sky261_d2: Some("1".into()),
            ..Default::default()
        };
        let no_d2_w = WiringFlags {
            d2_wired: false,
            d2_r2_wired: false,
            ..full_w
        };
        assert!(evaluate_page_policy(cfg_fac, &d2_env, no_d2_w, true, false, false).is_err());
        assert!(evaluate_page_policy(cfg_all, &d2_env, no_d2_w, false, true, false).is_err());
        // Once wired (`d2_wired == true`), both succeed!
        assert_eq!(
            evaluate_page_policy(cfg_fac, &d2_env, full_w, true, false, false),
            Ok(PageDecision::UseMeshIndices)
        );
        assert_eq!(
            evaluate_page_policy(cfg_all, &d2_env, full_w, false, true, false),
            Ok(PageDecision::UseMeshIndices)
        );
    }

    #[test]
    fn ct3_regression_c1_r4_is_dense_and_source_equivalence_block_dense_indices() {
        let cfg = Config::new(ShareMode::Reindex, Scope::Facades);
        let c1_env = SiblingEnv {
            sky261_c: Some("d04".into()),
            ..Default::default()
        };
        let dense_w = WiringFlags {
            c1_wired: true,
            c1_dense: true,
            ..Default::default()
        };
        // Even if env looks like `d04` (or standalone `tile`), `c1_dense == true`
        // MUST unconditionally refuse C5 upload!
        assert!(evaluate_page_policy(cfg, &c1_env, dense_w, true, false, true).is_err());
        assert!(
            evaluate_page_policy(
                Config::new(ShareMode::TileDedup, Scope::Facades),
                &SiblingEnv::default(),
                dense_w,
                true,
                false,
                true,
            )
            .is_err()
        );

        // Defense-in-depth for pre-R4 C1 trees without `DrawDomain`:
        // 65,541 unique reverse-order vertices where C1 `compact` renumbered
        // `orig_indices = [65540, 65539, ..., 0]` into dense `[0, 1, ..., 65540]`.
        let verts: Vec<RawVertexBits> = (0..65_541u32).map(|i| [i; 11]).collect();
        let orig_ix: Vec<u32> = (0..65_541u32).rev().collect();
        let dense_ix: Vec<u32> = (0..65_541u32).collect();
        assert!(
            !c1_indices_match_source(&orig_ix, &dense_ix, verts.len(), |id| verts[id as usize]),
            "dense/compacted C1 index stream MUST fail source-vertex equivalence check!"
        );
        // Valid source-domain remap (identical vertices) MUST pass:
        let mut v_dup = verts.clone();
        v_dup[10] = v_dup[5];
        let mut valid_c1 = orig_ix.clone();
        let pos10 = valid_c1.iter().position(|&x| x == 10).unwrap();
        valid_c1[pos10] = 5;
        assert!(c1_indices_match_source(&orig_ix, &valid_c1, v_dup.len(), |id| v_dup[id as usize]));
    }

    #[test]
    fn ct3_regression_same_key_changed_tile_metadata_invalidates_plan() {
        // Exact CT3 `edges.rs:same_key_changed_tile_metadata` reproducer:
        // 6 unique vertices, max_part_verts = 4, `tiles = &[]` vs `&[0..6]`.
        // Both normalize to `[0..6]`, but `a.split_tiles == 0` while `b.split_tiles == 1`.
        // Cache stamp MUST bind raw caller `tiles` so `is_plan_valid_for` rejects `&[0..6]`
        // consistently with `verify_plan`!
        let v: Vec<RawVertexBits> = (0u32..6).map(|i| [i; 11]).collect();
        let ix = [0u32, 1, 2, 3, 4, 5];
        let mut spec = PartitionSpec::new(ShareMode::Reindex, true, None, 0);
        spec.max_part_verts = 4;
        let a = build_partitions_with_limit(&v, &ix, &[], ShareMode::Reindex, true, None, 0, 4)
            .unwrap();
        let b =
            build_partitions_with_limit(&v, &ix, &[0..6], ShareMode::Reindex, true, None, 0, 4)
                .unwrap();
        assert_eq!((a.split_tiles, b.split_tiles), (0, 1));
        assert_eq!(a.partitions, b.partitions);
        assert!(is_plan_valid_for(&a, &v, &ix, &[], spec));
        assert!(
            !is_plan_valid_for(&a, &v, &ix, &[0..6], spec),
            "raw tile metadata change MUST invalidate cache stamp"
        );
        assert!(verify_plan(&v, &ix, &[0..6], spec, &a).is_err());
        assert!(is_plan_valid_for(&b, &v, &ix, &[0..6], spec));
        assert!(verify_plan(&v, &ix, &[0..6], spec, &b).is_ok());
    }

    #[test]
    fn ct3_regression_topology_metadata_distinguishes_invalid_collapsed_and_extra_copies() {
        // Exact CT3 `edges.rs:topology_metadata` reproducer:
        // 1. One shared source edge copied across 3 tiles -> 1 affected edge, 2 extra copies.
        let v: Vec<RawVertexBits> = (0u32..5).map(|i| [i; 11]).collect();
        let ix = [0u32, 1, 2, 0, 1, 3, 0, 1, 4];
        let tiles = [0..3u32, 3..6, 6..9];
        let plan = build_partitions(&v, &ix, &tiles, ShareMode::TileDedup, true, None, 0).unwrap();
        let r = audit_edges(&ix, &tiles, &plan);
        assert_eq!(plan.partitions.len(), 1);
        assert_eq!(r.affected_source_edges, 1);
        assert_eq!(r.lost_edges, 2);

        // 2. Degenerate same-partition quad whose opposite diagonal vertices have identical bytes:
        //    dedup collapses the diagonal inside 1 partition -> collapsed_diagonals=1, split_source_quads=0!
        let v2 = [[0u32; 11], [1; 11], [0; 11], [2; 11]];
        let ix2 = [0u32, 1, 2, 0, 2, 3];
        let plan2 =
            build_partitions(&v2, &ix2, &[0..6], ShareMode::TileDedup, true, None, 0).unwrap();
        assert_eq!(plan2.partitions.len(), 1);
        let sq_collapsed = audit_source_quads(&ix2, &[(0, 3)], &plan2);
        assert_eq!(sq_collapsed.total_source_quads, 1);
        assert_eq!(sq_collapsed.invalid_pairs, 0);
        assert_eq!(sq_collapsed.collapsed_diagonals, 1);
        assert_eq!(sq_collapsed.split_source_quads, 0);

        // 3. Out-of-bounds pair `(0, 90)` is NOT counted in `total_source_quads` denominator!
        let sq_bad = audit_source_quads(&ix2, &[(0, 90)], &plan2);
        assert_eq!(sq_bad.total_source_quads, 0);
        assert_eq!(sq_bad.invalid_pairs, 1);
        assert_eq!(sq_bad.collapsed_diagonals, 0);
        assert_eq!(sq_bad.split_source_quads, 0);
    }

    #[test]
    fn ct3_regression_c4_r3_decode_plane_and_c1_io_guards() {
        let cfg = Config::new(ShareMode::Reindex, Scope::Facades);
        let plane_env = SiblingEnv {
            sky261_c4: Some("decode_plane".into()),
            ..Default::default()
        };
        let w_r2_only = WiringFlags {
            c4_gpu_wired: true,
            c4_lean_wired: true,
            c4_r2_wired: true,
            c4_r3_wired: false,
            ..Default::default()
        };
        let w_r3 = WiringFlags {
            c4_r3_wired: true,
            ..w_r2_only
        };
        assert!(evaluate_page_policy(cfg, &plane_env, w_r2_only, true, false, false).is_err());
        assert_eq!(
            evaluate_page_policy(cfg, &plane_env, w_r3, true, false, false),
            Ok(PageDecision::UseMeshIndices)
        );
        // decode_plane + tile must still be refused:
        assert!(
            evaluate_page_policy(
                Config::new(ShareMode::TileDedup, Scope::Facades),
                &plane_env,
                w_r3,
                true,
                false,
                false,
            )
            .is_err()
        );
        // SKY261_C1_IO=pack must be refused:
        let c1_io_env = SiblingEnv {
            sky261_c: Some("d04".into()),
            sky261_c1_io: Some("pack".into()),
            ..Default::default()
        };
        assert!(evaluate_page_policy(cfg, &c1_io_env, w_r3, true, false, true).is_err());
    }

    #[test]
    fn cn7_regression_a6r_r2_r3_r4_r5_switches_block_c5_across_all_scopes() {
        let cfg_fac = Config::new(ShareMode::Reindex, Scope::Facades);
        let cfg_all = Config::new(ShareMode::Reindex, Scope::AllStatic);
        let w = WiringFlags {
            a6_wired: true,
            ..Default::default()
        };
        for env in [
            SiblingEnv { sky261_a6r: Some("1".into()), ..Default::default() },
            SiblingEnv { sky261_a6r2: Some("1".into()), ..Default::default() },
            SiblingEnv { sky261_a6r3: Some("1".into()), ..Default::default() },
            SiblingEnv { sky261_a6r4: Some("1".into()), ..Default::default() },
            SiblingEnv { sky261_a6r5: Some("soft".into()), ..Default::default() },
        ] {
            assert!(evaluate_page_policy(cfg_fac, &env, w, true, false, false).is_err());
            assert!(evaluate_page_policy(cfg_all, &env, w, false, true, false).is_err());
        }
        // Unified R4/R5 off-words on A6R3/R4/R5 allow C5 normally:
        let off_env = SiblingEnv {
            sky261_a6r: Some("off".into()),
            sky261_a6r3: Some("OFF".into()),
            sky261_a6r4: Some("none".into()),
            sky261_a6r5: Some("false".into()),
            ..Default::default()
        };
        assert_eq!(
            evaluate_page_policy(cfg_fac, &off_env, w, true, false, false),
            Ok(PageDecision::UseMeshIndices)
        );
    }

    #[test]
    fn ct4_regression_whitespace_positive_sibling_modes_refused_while_off_words_allowed() {
        let cfg = Config::new(ShareMode::Reindex, Scope::Facades);
        let cfg_all = Config::new(ShareMode::Reindex, Scope::AllStatic);
        let w = WiringFlags {
            c1_wired: true,
            c4_gpu_wired: true,
            c4_lean_wired: true,
            c4_r2_wired: true,
            c4_r3_wired: true,
            ..Default::default()
        };

        // Exact CT4 §2 #2 reproducer: leading/trailing spaces on positive sibling mode
        // values MUST be refused (sibling parsers use exact untrimmed match and stay off).
        for bad_c4 in [
            " decode_local ",
            " decode_local",
            "decode_local ",
            " decode_tile ",
            " decode_plane ",
            " auto ",
        ] {
            let env = SiblingEnv {
                sky261_c4: Some(bad_c4.into()),
                ..Default::default()
            };
            assert!(
                evaluate_page_policy(cfg, &env, w, true, false, false).is_err(),
                "whitespace-padded SKY261_C4={bad_c4:?} must be refused to avoid fake-on"
            );
        }
        for bad_c1 in [" d04 ", " plane ", " near ", " plane_strict "] {
            let env = SiblingEnv {
                sky261_c: Some(bad_c1.into()),
                ..Default::default()
            };
            assert!(
                evaluate_page_policy(cfg, &env, w, true, false, true).is_err(),
                "whitespace-padded SKY261_C={bad_c1:?} must be refused"
            );
            let env_s = SiblingEnv {
                sky261_c_survey: Some(bad_c1.into()),
                ..Default::default()
            };
            assert!(
                evaluate_page_policy(cfg_all, &env_s, w, false, true, true).is_err(),
                "whitespace-padded SKY261_C_SURVEY={bad_c1:?} must be refused"
            );
        }
        let bad_a1 = SiblingEnv {
            sky261_a1: Some(" full ".into()),
            ..Default::default()
        };
        assert!(evaluate_page_policy(cfg, &bad_a1, w, true, false, false).is_err());

        // Exact canonical positive values succeed:
        assert_eq!(
            evaluate_page_policy(
                cfg,
                &SiblingEnv {
                    sky261_c4: Some("decode_local".into()),
                    ..Default::default()
                },
                w,
                true,
                false,
                false,
            ),
            Ok(PageDecision::UseMeshIndices)
        );
        assert_eq!(
            evaluate_page_policy(
                cfg,
                &SiblingEnv {
                    sky261_c: Some("d04".into()),
                    ..Default::default()
                },
                w,
                true,
                false,
                true,
            ),
            Ok(PageDecision::UseC1Indices)
        );

        // Unified 6 off-words WITH leading/trailing spaces & mixed case still disable siblings cleanly:
        for off in ["", "   ", " 0 ", " off ", " OFF ", " Base ", " false ", "  NONE "] {
            let off_env = SiblingEnv {
                sky261_c4: Some(off.into()),
                sky261_c: Some(off.into()),
                sky261_c_survey: Some(off.into()),
                sky261_a1: Some(off.into()),
                ..Default::default()
            };
            assert_eq!(
                evaluate_page_policy(cfg, &off_env, w, true, false, false),
                Ok(PageDecision::UseMeshIndices),
                "padded off-word {off:?} must be treated as inactive"
            );
        }
    }

    #[test]
    fn ct4_regression_source_quad_audit_handles_dup_tile_isolated_and_double_collapse() {
        // Exact CT4 `edges.rs::check_quad_diagnostic` cases:
        // 1. Tile-isolated `[0..3, 3..6]` inside 1 partition -> same_part_unshared_diagonals=1
        //    (NOT misclassified as `collapsed_diagonals`!), and duplicate `(0, 0)` -> `invalid_pairs=1`.
        let v_iso: Vec<RawVertexBits> = (0u32..4).map(|i| [i; 11]).collect();
        let ix = [0u32, 1, 2, 0, 2, 3];
        let plan_iso =
            build_partitions(&v_iso, &ix, &[0..3, 3..6], ShareMode::TileDedup, true, None, 0)
                .unwrap();
        assert_eq!(plan_iso.partitions.len(), 1);
        let q_iso = audit_source_quads(&ix, &[(0, 3)], &plan_iso);
        assert_eq!(
            q_iso,
            SourceQuadAudit {
                total_source_quads: 1,
                invalid_pairs: 0,
                collapsed_diagonals: 0,
                same_part_unshared_diagonals: 1,
                split_source_quads: 0,
            }
        );
        let q_dup = audit_source_quads(&ix, &[(0, 0)], &plan_iso);
        assert_eq!(
            q_dup,
            SourceQuadAudit {
                total_source_quads: 0,
                invalid_pairs: 1,
                collapsed_diagonals: 0,
                same_part_unshared_diagonals: 0,
                split_source_quads: 0,
            }
        );

        // 2. Double-opposite-equal `[v0, v1, v0, v1]` under `TileDedup`:
        //    `dedup.indices` is `[0, 1, 0, 0, 0, 1]`. Original diagonal `{0, 2}` collapsed to `(0, 0)`!
        let v_dbl = [[0u32; 11], [1; 11], [0; 11], [1; 11]];
        let plan_dbl =
            build_partitions(&v_dbl, &ix, &[0..6], ShareMode::TileDedup, true, None, 0).unwrap();
        assert_eq!(plan_dbl.partitions.len(), 1);
        let q_dbl = audit_source_quads(&ix, &[(0, 3)], &plan_dbl);
        assert_eq!(
            q_dbl,
            SourceQuadAudit {
                total_source_quads: 1,
                invalid_pairs: 0,
                collapsed_diagonals: 1,
                same_part_unshared_diagonals: 0,
                split_source_quads: 0,
            }
        );
    }

    #[test]
    fn ct4_regression_65535_cap_width_and_quads_cross_partition_synthetic() {
        // Exact CT4 `edges.rs::width_and_quads` 65,535-cap synthetic counterexample:
        // Without caller-provided source-face boundaries, greedy pairing pairs
        // `t_prev = [n-3, n-2, n-4]` with `t_q0 = [n-3, n-2, n-1]` (all fitting in 65,535 verts),
        // leaving `t_q1 = [n-3, n-1, n]` to open partition 1.
        // Verifies:
        //   (a) 100% exact per-corner vertex fidelity & zero 0xFFFF primitive-restart indices,
        //   (b) `audit_source_quads` accurately detects `split_source_quads == 1`, and
        //   (c) `audit_edges` accurately detects `lost_quad_diagonals == 1` (`lost_edges == 1`).
        let n = MAX_PART_VERTS as u32; // 65_535
        let verts: Vec<RawVertexBits> = (0..=n).map(|i| [i; 11]).collect();
        let mut ix: Vec<u32> = (0..n - 3).collect();
        assert_eq!(ix.len() % 3, 0);
        let t_prev = ix.len() as u32;
        ix.extend_from_slice(&[n - 3, n - 2, n - 4]);
        let t_q0 = ix.len() as u32;
        ix.extend_from_slice(&[n - 3, n - 2, n - 1]);
        let t_q1 = ix.len() as u32;
        ix.extend_from_slice(&[n - 3, n - 1, n]);

        let spec = PartitionSpec::new(ShareMode::Reindex, true, None, 0);
        let plan = build_partitions(&verts, &ix, &[], ShareMode::Reindex, true, None, 0).unwrap();
        verify_plan(&verts, &ix, &[], spec, &plan).expect("100% per-corner vertex fidelity");
        assert_eq!(plan.partitions.len(), 2);
        assert!(plan.indices.iter().all(|&i| i != PRIMITIVE_RESTART_U16));

        // Exact source quad `(t_q0, t_q1)` split across partition 0 -> partition 1:
        let sq = audit_source_quads(&ix, &[(t_q0, t_q1)], &plan);
        assert_eq!(
            sq,
            SourceQuadAudit {
                total_source_quads: 1,
                invalid_pairs: 0,
                collapsed_diagonals: 0,
                same_part_unshared_diagonals: 0,
                split_source_quads: 1,
            }
        );
        // Greedy pair `(t_prev, t_q0)` stayed inside partition 0:
        let sq_prev = audit_source_quads(&ix, &[(t_prev, t_q0)], &plan);
        assert_eq!(sq_prev.split_source_quads, 0);
        assert_eq!(sq_prev.total_source_quads, 1);

        let edge_audit = audit_edges(&ix, &[], &plan);
        assert_eq!(edge_audit.lost_quad_diagonals, 1);
        assert_eq!(edge_audit.lost_edges, 1);
    }

    #[test]
    fn ct5_regression_verify_plan_rejects_cross_tile_vertex_sharing_in_tile_and_window_tile() {
        // Exact CT5 P2 #3 (`review/CT5/probe.rs`) counterexample:
        // Take `[0, 1, 2, 0, 2, 3]` over `[0..3, 3..6]` and tamper tile 1's two shared-value
        // corners to point into tile 0's resolved vertex slots. Even though content_stamp and
        // per-corner byte equality still hold, `verify_plan` MUST reject cross-tile sharing
        // in both `TileDedup` and `WindowDedup { isolate_tiles: true }`!
        let v: Vec<RawVertexBits> = (0u32..4).map(|x| [x; 11]).collect();
        let ix = [0u32, 1, 2, 0, 2, 3];
        let tiles = [0..3u32, 3..6];

        for mode in [
            ShareMode::TileDedup,
            ShareMode::WindowDedup {
                window: 96,
                isolate_tiles: true,
            },
        ] {
            let spec = PartitionSpec::new(mode, true, None, 0);
            let good = build_partitions(&v, &ix, &tiles, mode, true, None, 0).unwrap();
            assert!(verify_plan(&v, &ix, &tiles, spec, &good).is_ok());
            assert_eq!(audit_edges(&ix, &tiles, &good).cross_tile_shared_vertices, 0);

            let mut wrong = good.clone();
            wrong.indices[3] = wrong.indices[0];
            wrong.indices[4] = wrong.indices[2];
            assert_eq!(
                verify_plan(&v, &ix, &tiles, spec, &wrong),
                Err(VerifyError::CrossTileVertexSharing {
                    shared_vertices: 2,
                    first_vertex: 0,
                    tile_a: 0,
                    tile_b: 1,
                }),
                "mode {mode:?} MUST reject tampered cross-tile vertex sharing"
            );
            assert_eq!(audit_edges(&ix, &tiles, &wrong).cross_tile_shared_vertices, 2);
        }

        // Non-isolated modes (`Reindex`, `PartDedup`, `WindowDedup { isolate_tiles: false }`)
        // legitimately share vertices across tiles and continue to pass `verify_plan`:
        for mode in [
            ShareMode::Reindex,
            ShareMode::PartDedup,
            ShareMode::WindowDedup {
                window: 96,
                isolate_tiles: false,
            },
        ] {
            let spec = PartitionSpec::new(mode, true, None, 0);
            let p = build_partitions(&v, &ix, &tiles, mode, true, None, 0).unwrap();
            assert!(verify_plan(&v, &ix, &tiles, spec, &p).is_ok());
        }
    }

    #[test]
    fn ct5_regression_a1_positive_full_requires_exact_lowercase() {
        // CT5 P3 #4: `jobs/A1/sky261_a.rs:19` matches ONLY exact lowercase `"full"`.
        let cfg = Config::new(ShareMode::Reindex, Scope::Facades);
        let w = WiringFlags::default();

        for bad in ["FULL", "Full", " full ", "full ", " full", "glass", "frame", "skin"] {
            let e_a = SiblingEnv {
                sky261_a: Some(bad.into()),
                ..Default::default()
            };
            let e_a1 = SiblingEnv {
                sky261_a1: Some(bad.into()),
                ..Default::default()
            };
            assert!(
                evaluate_page_policy(cfg, &e_a, w, true, false, false).is_err(),
                "SKY261_A={bad:?} must be refused"
            );
            assert!(
                evaluate_page_policy(cfg, &e_a1, w, true, false, false).is_err(),
                "SKY261_A1={bad:?} must be refused"
            );
        }
        for ok_env in [
            SiblingEnv {
                sky261_a: Some("full".into()),
                ..Default::default()
            },
            SiblingEnv {
                sky261_a1: Some("full".into()),
                ..Default::default()
            },
            SiblingEnv {
                sky261_a: Some(" OFF ".into()),
                sky261_a1: Some(" Base ".into()),
                ..Default::default()
            },
        ] {
            assert_eq!(
                evaluate_page_policy(cfg, &ok_env, w, true, false, false),
                Ok(PageDecision::UseMeshIndices)
            );
        }
    }

    #[test]
    fn ct6_regression_should_skip_small_page_c1_always_hits_and_65535_65536_boundary() {
        // Exact CT6 `review/CT6/probe.py` small-page matrix:
        let ix_small = [0u32, 1, 2, 3, 4, 5];
        // 1. C1 + C5(reindex) NEVER skips small pages (all 4 C1 modes hit C5 to compact active verts):
        assert!(!should_skip_small_page(
            ShareMode::Reindex,
            PageDecision::UseC1Indices,
            6,
            &ix_small,
        ));
        assert!(!should_skip_small_page(
            ShareMode::Reindex,
            PageDecision::UseC1Indices,
            65_535,
            &ix_small,
        ));
        // 2. Standalone / C4 + C5(reindex) skips small pages (< 65_536, or == 65_536 with all ix < 65_535):
        assert!(should_skip_small_page(
            ShareMode::Reindex,
            PageDecision::UseMeshIndices,
            6,
            &ix_small,
        ));
        assert!(should_skip_small_page(
            ShareMode::Reindex,
            PageDecision::UseMeshIndices,
            65_535,
            &ix_small,
        ));
        assert!(should_skip_small_page(
            ShareMode::Reindex,
            PageDecision::UseMeshIndices,
            65_536,
            &ix_small,
        ));
        // 3. `vertex_count == 65_536` WITH index `65_535` (0xFFFF Metal primitive restart) MUST hit C5:
        let ix_restart = [0u32, 1, 2, 3, 4, 65_535];
        assert!(!should_skip_small_page(
            ShareMode::Reindex,
            PageDecision::UseMeshIndices,
            65_536,
            &ix_restart,
        ));
        // 4. `tile` and `window*` NEVER skip small pages:
        for mode in [
            ShareMode::TileDedup,
            ShareMode::PartDedup,
            ShareMode::WindowDedup { window: 96, isolate_tiles: false },
            ShareMode::WindowDedup { window: 96, isolate_tiles: true },
        ] {
            assert!(!should_skip_small_page(
                mode,
                PageDecision::UseMeshIndices,
                6,
                &ix_small,
            ));
        }
    }

    #[test]
    fn cn13_regression_a6r6_to_a6r10_and_c6_b6_block_c5_while_trace_and_off_words_allowed() {
        let cfg_fac = Config::new(ShareMode::Reindex, Scope::Facades);
        let cfg_all = Config::new(ShareMode::Reindex, Scope::AllStatic);
        let w = WiringFlags {
            a6_wired: true,
            ..Default::default()
        };
        for env in [
            SiblingEnv { sky261_a6r6: Some("group".into()), ..Default::default() },
            SiblingEnv { sky261_a6r7: Some("group".into()), ..Default::default() },
            SiblingEnv { sky261_a6r8: Some("group+far".into()), ..Default::default() },
            SiblingEnv { sky261_a6r9: Some("soft".into()), ..Default::default() },
            SiblingEnv {
                sky261_a6r_extra: vec![("SKY261_A6R10".into(), "group".into())],
                ..Default::default()
            },
            SiblingEnv { sky261_c6_b6: Some("weld".into()), ..Default::default() },
            SiblingEnv { sky261_c6_b6: Some("order".into()), ..Default::default() },
        ] {
            assert!(
                evaluate_page_policy(cfg_fac, &env, w, true, false, false).is_err(),
                "facade scope must block {env:?}"
            );
            assert!(
                evaluate_page_policy(cfg_all, &env, w, false, true, false).is_err(),
                "all-static scope must block {env:?}"
            );
        }
        // Unified off-words on A6R6..A6R10 and C6_B6 still allow C5 cleanly:
        let off_env = SiblingEnv {
            sky261_a6r6: Some(" off ".into()),
            sky261_a6r7: Some("0".into()),
            sky261_a6r8: Some("none".into()),
            sky261_a6r9: Some("false".into()),
            sky261_a6r_extra: vec![("SKY261_A6R10".into(), "Base".into())],
            sky261_c6_b6: Some(" OFF ".into()),
            ..Default::default()
        };
        assert_eq!(
            evaluate_page_policy(cfg_fac, &off_env, w, true, false, false),
            Ok(PageDecision::UseMeshIndices)
        );
    }

    #[test]
    fn r11_c6r7_c6r8_c1r8_c2r7_c4r4_r5_compat_policy_matrix() {
        assert_eq!(FORMAT_VERSION, 11);
        let cfg_fac = Config::new(ShareMode::Reindex, Scope::Facades);
        let full_w = WiringFlags {
            c1_wired: true,
            c1_dense: false,
            c4_gpu_wired: true,
            c4_lean_wired: true,
            c4_r2_wired: true,
            c4_r3_wired: true,
            d2_wired: true,
            d2_r2_wired: true,
            a6_wired: true,
            a5_wired: false,
        };
        // 1. C6/r7 & C6/r8 mutual exclusion: active or padded-positive modes block C5;
        //    all 6 unified off-words allow C5 cleanly.
        for bad in ["order", " order ", "keep", "first-pack", "weld", "typo"] {
            for env in [
                SiblingEnv { sky261_c6_page: Some(bad.into()), ..Default::default() },
                SiblingEnv { sky261_c6_key: Some(bad.into()), ..Default::default() },
                SiblingEnv { sky261_c6: Some(bad.into()), ..Default::default() },
                SiblingEnv { sky261_c6_b6: Some(bad.into()), ..Default::default() },
            ] {
                assert!(evaluate_page_policy(cfg_fac, &env, full_w, true, false, false).is_err());
            }
        }
        for off in ["", "0", " off ", "BASE", "false", " NONE "] {
            let env = SiblingEnv {
                sky261_c6_page: Some(off.into()),
                sky261_c6_key: Some(off.into()),
                sky261_c6: Some(off.into()),
                sky261_c6_b6: Some(off.into()),
                sky261_c2: Some(off.into()),
                sky261_c4_io: Some(off.into()),
                sky261_c1_io: Some(off.into()),
                ..Default::default()
            };
            assert_eq!(
                evaluate_page_policy(cfg_fac, &env, full_w, true, false, false),
                Ok(PageDecision::UseMeshIndices)
            );
        }
        // 2. C1/r8 + C4/r4..r5: valid modes with C5=reindex succeed, while foreign owners
        //    (A6R*, B6, C6_B6) and dense C1 unconditionally block C5.
        for c4m in [
            "auto",
            "local",
            "corner",
            "decode",
            "decode_corner",
            "decode_local",
            "decode_tile",
            "decode_plane",
        ] {
            let ok_env = SiblingEnv {
                sky261_c4: Some(c4m.into()),
                ..Default::default()
            };
            assert_eq!(
                evaluate_page_policy(cfg_fac, &ok_env, full_w, true, false, false),
                Ok(PageDecision::UseMeshIndices)
            );
            let blocked_a6r8 = SiblingEnv {
                sky261_c4: Some(c4m.into()),
                sky261_a6r8: Some("group+join".into()),
                ..Default::default()
            };
            assert!(evaluate_page_policy(cfg_fac, &blocked_a6r8, full_w, true, false, false).is_err());
            let blocked_c4io = SiblingEnv {
                sky261_c4: Some(c4m.into()),
                sky261_c4_io: Some("pack".into()),
                ..Default::default()
            };
            assert!(evaluate_page_policy(cfg_fac, &blocked_c4io, full_w, true, false, false).is_err());
        }
        for c1m in ["d04", "near", "plane", "plane_strict"] {
            let ok_env = SiblingEnv {
                sky261_c: Some(c1m.into()),
                ..Default::default()
            };
            assert_eq!(
                evaluate_page_policy(cfg_fac, &ok_env, full_w, true, false, true),
                Ok(PageDecision::UseC1Indices)
            );
            let dense_w = WiringFlags { c1_dense: true, ..full_w };
            assert!(evaluate_page_policy(cfg_fac, &ok_env, dense_w, true, false, true).is_err());
        }
        // 3. C2/r7 mutual exclusion: active `index` / `full` blocked while C5 is active.
        for c2m in ["index", "full"] {
            let env = SiblingEnv {
                sky261_c2: Some(c2m.into()),
                ..Default::default()
            };
            assert!(evaluate_page_policy(cfg_fac, &env, full_w, true, false, false).is_err());
        }
    }
}
