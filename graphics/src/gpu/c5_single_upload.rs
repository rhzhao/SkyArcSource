//! C5 (r13) joint single-create overlay for assembled `r17ti` / `r18ti` hosts
//! (`C5/r11`, `FORMAT_VERSION = 11` + `C1/r11` `city261::prepare_source` / `SourcePlan`).
//!
//! Eliminates ALL double buffer creations across ordinary page uploads:
//! - Standalone C5 (`reindex*`, `tile*`, `part*`, `window*`) — 2 creates,
//! - `C4 + C5` (`auto`, `local`, `corner`, `decode*` + `reindex*`) — 2 creates,
//! - Joint `C1 + C5` (`SKY261_C` on facade pages and `SKY261_C_SURVEY` on mixed page 00
//!   for `d04 | near | plane | plane_strict` + `reindex*`) — 2 creates, 1× C1 run,
//!   1× vertex encode (reusing `SourcePlan::vertices`),
//! - `C1`-hit / `C5`-fail fallback (`bad-range-C1`, `bad-range-00`) — 2 creates via
//!   `PrePlan::C1Only(SourcePlan)` -> `SourcePlan::upload`, 0 C1 recompute, 0 re-encode,
//! - Policy refusals / out-of-scope / `compact` / `compact_strict` / `decode` / off —
//!   rejected *before* calling `city261::prepare_source` -> `PrePlan::Bypass` (2 creates).
//!
//! Leaves `gpu/c5_local_index.rs` (`FORMAT_VERSION = 11`) byte-identical.

#![forbid(unsafe_code)]

use super::c5_local_index::{
    self, build_partitions, evaluate_page_policy, is_inactive, parse_config,
    should_skip_small_page, Config, IndexPartition, PageDecision, PartitionedPlan,
    RawVertexBits, SiblingEnv, WiringFlags,
};
use super::{city261, packed_buffer, w, FacadeVertex, Mesh, SurveyVertex};
use std::ops::Range;

// Compile-time guard: this overlay pairs strictly with C5/r11 (`FORMAT_VERSION = 11`).
const _: () = assert!(c5_local_index::FORMAT_VERSION == 11);

// Synchronized by `jobs/C5/r13/apply.py` from `gpu.rs`'s live `c5_local_index::try_upload`
// `WiringFlags` initializer (with `c1_dense: false`, because `city261::SourcePlan` is
// structurally restricted to `Draw::Source` and dense C1 modes are rejected in policy
// before `city261::prepare_source` is ever invoked).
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
    c1: Option<city261::SourcePlan>,
}

impl Prepared {
    pub(super) fn vertices(&mut self, d: &w::Device, m: &Mesh, facade: bool) -> w::Buffer {
        // Move out both `plan.source` and any C1 `SourcePlan` (owning packed rows +
        // remapped indices) so both temporary allocations drop immediately after creating
        // the single vertex buffer — before `drop(m.vertices)` and `indices(d)`.
        let source = std::mem::take(&mut self.plan.source);
        if let Some(c1) = self.c1.take() {
            return c1.vertices(d, &source);
        }
        if facade {
            packed_buffer(d, "Facade (C5)", w::BufferUsages::VERTEX, &source, |&src| {
                FacadeVertex::encode(&m.vertices[src as usize])
            })
        } else if !m.tiles.is_empty() || !m.scenery.is_empty() {
            packed_buffer(
                d,
                "World survey (C5)",
                w::BufferUsages::VERTEX,
                &source,
                |&src| SurveyVertex::quantize(&m.vertices[src as usize]),
            )
        } else {
            packed_buffer(
                d,
                "vertices (C5)",
                w::BufferUsages::VERTEX,
                &source,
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
    /// C5 planned partitions before host `v`/`i` upload (single vertex + single index create),
    /// covering standalone C5, `C4 + C5`, and joint `C1 + C5`.
    Ready(Prepared),
    /// C1 `prepare_source` succeeded, then C5 declined/failed; upload C1's already-encoded
    /// rows and `Draw::Source` indices directly with zero C1 recompute and zero re-encode.
    C1Only(city261::SourcePlan),
    /// C5 is off, out of scope, small-page skipped, policy-refused before calling C1,
    /// or C1 `prepare_source` returned `None`; host upload runs untouched without calling
    /// legacy `c5_local_index::try_upload`.
    Bypass,
}

impl PrePlan {
    #[inline]
    pub(super) fn ready(&self) -> Option<&Prepared> {
        match self {
            Self::Ready(p) => Some(p),
            Self::C1Only(_) | Self::Bypass => None,
        }
    }

    #[inline]
    pub(super) fn ready_mut(&mut self) -> Option<&mut Prepared> {
        match self {
            Self::Ready(p) => Some(p),
            Self::C1Only(_) | Self::Bypass => None,
        }
    }

    #[inline]
    pub(super) fn take_c1_only(&mut self) -> Option<city261::SourcePlan> {
        if matches!(self, Self::C1Only(_)) {
            match std::mem::replace(self, Self::Bypass) {
                Self::C1Only(plan) => Some(plan),
                Self::Ready(_) | Self::Bypass => None,
            }
        } else {
            None
        }
    }

    /// Always `false` in R13: joint `C1 + C5` is handled directly in `prepare` -> `Ready` /
    /// `C1Only`, keeping the legacy single-line `c5_local_index::try_upload` anchor intact
    /// in `gpu.rs` without ever creating a second buffer pair.
    #[inline]
    pub(super) fn defer_to_c1(&self) -> bool {
        false
    }

    #[inline]
    pub(super) fn apply_parts(
        self,
        partitions: Box<[IndexPartition]>,
        glass_start: u32,
    ) -> (Box<[IndexPartition]>, u32) {
        match self {
            Self::Ready(p) => (p.plan.runtime_partitions().into_boxed_slice(), p.plan.glass_start),
            Self::C1Only(_) | Self::Bypass => (partitions, glass_start),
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

    // Evaluate full C5 page policy BEFORE calling `city261::prepare_source`:
    // - `SkipOutOfScope` or any policy refusal (`compact`, `compact_strict`, `decode`,
    //   `C1 + tile`, `D2`/`C2`/`A1`/`A5`/`A6`/`C4`/`B1`/`C6_*`/`A6R*`, etc.) returns
    //   `PrePlan::Bypass` immediately so host `city261::facade`/`survey` runs at most once.
    // - `Ok(PageDecision::UseC1Indices)` guarantees `WIRING.c1_wired`, `ShareMode::Reindex`,
    //   and an exact source-ID mode (`d04 | near | plane | plane_strict`).
    let decision = match evaluate_page_policy(
        cfg,
        &sib,
        WIRING,
        facade,
        is_city_base,
        c1_active_here,
    ) {
        Ok(PageDecision::SkipOutOfScope) => return PrePlan::Bypass,
        Ok(d) => d,
        Err(why) => {
            log_failure(&format!(
                "SKY261_C5 fallback to non-C5 path (facade={facade} base={is_city_base}): {why}"
            ));
            return PrePlan::Bypass;
        }
    };

    let c1_plan = match decision {
        PageDecision::UseC1Indices => {
            let Some(plan) = city261::prepare_source(m, facade) else {
                log_failure(&format!(
                    "SKY261_C5 fallback to non-C5 path (facade={facade} base={is_city_base}): C1 switch is active but C1 produced no remapped indices for this page (avoiding fake-on C1+C5; falling back to non-C5)"
                ));
                return PrePlan::Bypass;
            };
            // Defense-in-depth bounds check without re-encoding vertices (packed-row
            // equivalence is already enforced by `city261::prepare_source` on its single
            // encoded table).
            let c1_ix = plan.indices();
            if c1_ix.len() != m.indices.len()
                || c1_ix.iter().any(|&id| (id as usize) >= m.vertices.len())
            {
                log_failure(
                    "SKY261_C5 fallback to C1 page buffers: SourcePlan indices out of source mesh bounds",
                );
                return PrePlan::C1Only(plan);
            }
            Some(plan)
        }
        PageDecision::UseMeshIndices => None,
        PageDecision::SkipOutOfScope => return PrePlan::Bypass,
    };

    let ix_src: &[u32] = c1_plan
        .as_ref()
        .map_or(&m.indices, city261::SourcePlan::indices);

    if should_skip_small_page(cfg.mode, decision, m.vertices.len(), ix_src) {
        return match c1_plan {
            Some(plan) => PrePlan::C1Only(plan),
            None => PrePlan::Bypass,
        };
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
            return match c1_plan {
                Some(c1) => PrePlan::C1Only(c1),
                None => PrePlan::Bypass,
            };
        }
    };

    #[cfg(all(test, target_os = "macos"))]
    if cfg.verbose {
        eprintln!(
            "SKY261_C5({:?}, {:?}, u32_ctrl={}): facade={} base={} c1_used={} c4_requested={:?} c4_hit=external d2_wired={} a6_wired={} verts {} -> {} indices={} parts={} splits={} ov={} single_upload=true",
            cfg.mode,
            cfg.scope,
            cfg.force_u32_control,
            facade,
            is_city_base,
            c1_plan.is_some(),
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
        c1: c1_plan,
    })
}
