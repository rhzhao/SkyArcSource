//! C5 (r12) single-create overlay for assembled `r17ti` hosts (`C5/r11`, `FORMAT_VERSION = 11`).
//!
//! Eliminates C5's double buffer creation on every non-C1 page (standalone C5 and
//! `C4 + C5`, including `C4=decode_local` + `C5=reindex` / `reindex_u32`) by planning
//! partitions *before* `gpu.rs` creates host `v` and `i` buffers — mirroring `C4_IO`'s
//! host `prepare -> vertices -> drop(m.vertices) -> indices -> into_parts` flow while
//! preserving:
//! - Both `Uint16` (`reindex`, `tile`, `part`, `window*`) and `Uint32` (`*_u32` controls),
//! - `Scope::Facades` (24 B `FacadeVertex`) and `Scope::AllStatic` (28 B `SurveyVertex`, 44 B `Vertex`),
//! - Zero-overhead disabled path (`SKY261_C5` off), exact miss/fallback paths, and exact
//!   precedence with `C1`, `C2`, `C4`, `C4_IO`, `C1_IO`, `C6_PAGE`, `C6_KEY`,
//! - Byte-identical `gpu/c5_local_index.rs` (`C5/r11`, `FORMAT_VERSION = 11`) and `C1 + C5`
//!   `DrawDomain` (`Source` / `Dense`) fallback via `PrePlan::DeferToC1`.

#![forbid(unsafe_code)]

use super::c5_local_index::{
    self, build_partitions, evaluate_page_policy, is_inactive, parse_config,
    should_skip_small_page, Config, IndexPartition, PageDecision, PartitionedPlan,
    RawVertexBits, SiblingEnv, WiringFlags,
};
use super::{packed_buffer, w, FacadeVertex, Mesh, SurveyVertex};
use std::ops::Range;

// Compile-time guard: this overlay pairs strictly with C5/r11 (`FORMAT_VERSION = 11`).
const _: () = assert!(c5_local_index::FORMAT_VERSION == 11);

// Synchronized by `jobs/C5/r12/apply.py` from `gpu.rs`'s live `c5_local_index::try_upload`
// `WiringFlags` initializer (with `c1_dense: false`, because `prepare` only runs when C1
// is inactive on this page and always returns `PrePlan::DeferToC1` otherwise).
const WIRING: WiringFlags = WiringFlags {
    c1_wired: true,
    c1_dense: false,
    c4_gpu_wired: true,
    c4_lean_wired: true,
    c4_r2_wired: true,
    c4_r3_wired: true,
    d2_wired: false,
    d2_r2_wired: false,
    a6_wired: false,
    a5_wired: false,
};

pub(super) struct Prepared {
    plan: PartitionedPlan,
    force_u32_control: bool,
}

impl Prepared {
    pub(super) fn vertices(&self, d: &w::Device, m: &Mesh, facade: bool) -> w::Buffer {
        if facade {
            packed_buffer(d, "Facade (C5)", w::BufferUsages::VERTEX, &self.plan.source, |&src| {
                FacadeVertex::encode(&m.vertices[src as usize])
            })
        } else if !m.tiles.is_empty() || !m.scenery.is_empty() {
            packed_buffer(
                d,
                "World survey (C5)",
                w::BufferUsages::VERTEX,
                &self.plan.source,
                |&src| SurveyVertex::quantize(&m.vertices[src as usize]),
            )
        } else {
            packed_buffer(
                d,
                "vertices (C5)",
                w::BufferUsages::VERTEX,
                &self.plan.source,
                |&src| m.vertices[src as usize],
            )
        }
    }

    pub(super) fn indices(&self, d: &w::Device) -> (w::Buffer, w::IndexFormat) {
        if self.force_u32_control {
            (
                packed_buffer(
                    d,
                    "local u32 control indices (C5)",
                    w::BufferUsages::INDEX,
                    &self.plan.indices,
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
                    &self.plan.indices,
                    |&idx| idx,
                ),
                w::IndexFormat::Uint16,
            )
        }
    }
}

pub(super) enum PrePlan {
    /// C5 planned partitions before host `v`/`i` upload (single vertex create + single index create).
    Ready(Prepared),
    /// C1 (`SKY261_C` on facade or `SKY261_C_SURVEY` on base) is active alongside `SKY261_C5`;
    /// defer to `city261::facade`/`survey` and existing `c5_local_index::try_upload` with `DrawDomain`.
    DeferToC1,
    /// C5 is disabled, out of scope, small-page skipped, policy-refused, or failed to plan;
    /// host upload runs untouched without re-evaluating or double-logging C5.
    Bypass,
}

impl PrePlan {
    #[inline]
    pub(super) fn ready(&self) -> Option<&Prepared> {
        match self {
            Self::Ready(p) => Some(p),
            Self::DeferToC1 | Self::Bypass => None,
        }
    }

    #[inline]
    pub(super) fn defer_to_c1(&self) -> bool {
        matches!(self, Self::DeferToC1)
    }

    #[inline]
    pub(super) fn apply_parts(
        self,
        partitions: Box<[IndexPartition]>,
        glass_start: u32,
    ) -> (Box<[IndexPartition]>, u32) {
        match self {
            Self::Ready(p) => (p.plan.runtime_partitions().into_boxed_slice(), p.plan.glass_start),
            Self::DeferToC1 | Self::Bypass => (partitions, glass_start),
        }
    }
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
        let trace = std::env::var_os("SKY261_C5_TRACE").map(|v| v.to_string_lossy().into_owned());
        let log = std::env::var_os("SKY261_C5_LOG").map(|v| v.to_string_lossy().into_owned());
        cfg.verbose = !is_inactive(trace.as_deref()) || !is_inactive(log.as_deref());
    }
    #[cfg(not(all(test, target_os = "macos")))]
    {
        cfg.verbose = false;
    }
    Some((cfg, SiblingEnv::from_process()))
}

pub(super) fn prepare(m: &Mesh, facade: bool) -> PrePlan {
    let Some((cfg, sib)) = runtime_state() else {
        return PrePlan::Bypass;
    };
    if m.indices.is_empty() || m.vertices.is_empty() {
        return PrePlan::Bypass;
    }

    // Preserve streamed near-terrain tiles with instanced tree tails untouched.
    let has_tree_tail = m.cut as usize == m.indices.len()
        && m.glass_start > 0
        && m.tiles.is_empty()
        && m.scenery.is_empty();
    if has_tree_tail {
        return PrePlan::Bypass;
    }

    let is_city_base = !facade && !m.scenery.is_empty() && m.tiles.is_empty();
    let c1_active_here = (facade && !is_inactive(sib.sky261_c.as_deref()))
        || (is_city_base && !is_inactive(sib.sky261_c_survey.as_deref()));
    if c1_active_here {
        // C1 produces `c1_draw` (with `Source`/`Dense` domain) inside `city261::facade`/`survey`;
        // defer to the existing post-C1 `c5_local_index::try_upload` path with zero C1 edits.
        return PrePlan::DeferToC1;
    }

    let decision = match evaluate_page_policy(cfg, &sib, WIRING, facade, is_city_base, false) {
        Ok(PageDecision::SkipOutOfScope) => return PrePlan::Bypass,
        Ok(PageDecision::UseMeshIndices) => PageDecision::UseMeshIndices,
        Ok(PageDecision::UseC1Indices) => return PrePlan::DeferToC1,
        Err(why) => {
            log_failure(&format!(
                "SKY261_C5 fallback to non-C5 path (facade={facade} base={is_city_base}): {why}"
            ));
            return PrePlan::Bypass;
        }
    };

    if should_skip_small_page(cfg.mode, decision, m.vertices.len(), &m.indices) {
        return PrePlan::Bypass;
    }

    let mut ranges: Vec<Range<u32>> = Vec::with_capacity(m.tiles.len() + m.scenery.len() + 3);
    if !m.tiles.is_empty() || !m.scenery.is_empty() {
        ranges.extend(m.tiles.iter().map(|t| t.far.clone()));
        ranges.extend(m.scenery.iter().map(|t| t.far.clone()));
    } else {
        let len = m.indices.len() as u32;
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
        &m.indices,
        &ranges,
        cfg.mode,
        cfg.continuous_oversized,
        None,
        m.glass_start,
    ) {
        Ok(plan) => plan,
        Err(why) => {
            log_failure(&format!("SKY261_C5 fallback to non-C5 path: {why}"));
            return PrePlan::Bypass;
        }
    };

    #[cfg(all(test, target_os = "macos"))]
    if cfg.verbose {
        eprintln!(
            "SKY261_C5({:?}, {:?}, u32_ctrl={}): facade={} base={} c1_used=false c4_requested={:?} c4_hit=external d2_wired={} a6_wired={} verts {} -> {} indices={} parts={} splits={} ov={} single_upload=true",
            cfg.mode,
            cfg.scope,
            cfg.force_u32_control,
            facade,
            is_city_base,
            sib.sky261_c4.as_deref().unwrap_or("off"),
            WIRING.d2_wired,
            WIRING.a6_wired,
            m.vertices.len(),
            plan.source.len(),
            plan.indices.len(),
            plan.partitions.len(),
            plan.split_tiles,
            plan.oversized_tiles
        );
    }

    PrePlan::Ready(Prepared {
        plan,
        force_u32_control: cfg.force_u32_control,
    })
}
