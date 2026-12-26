//! Thin Dev renderer adapter wiring `facade_importance` (R3) into `graphics/src/gpu.rs`.
//!
//! R3 cross-group safety guarantees (fixes CT2 & AT2 findings):
//! 1. Strictly read-only on `Mesh` (`&Mesh`): never mutates `m.vertices`, `m.indices`,
//!    `m.scenery`, `MirrorFlags`, `pure35`, `m.casters`, or `vessels`.
//! 2. Explicit startup mutual exclusion in `mode_from_env()` against `SKY261_C5`,
//!    `SKY261_C4_IO`, `SKY261_C`, `SKY261_C_SURVEY`, `SKY261_C6*`, `SKY261_A*`,
//!    `SKY261_HOUSE`, `SKY261_WINDOW`, `SKY261_B*`.
//! 3. Defense-in-depth runtime draw-time guards in `draw_page`:
//!    - Stores its own `ext_index_format` (NEVER borrows `page.index_format` for `ext_buffer`),
//!    - Verifies `base_vertex_zero_ok` (wired to `page.partitions.is_empty()` when C5 is present),
//!    - Verifies `page.index_format == info.expected_base_index_format`,
//!    - Verifies `page.v.size() == info.expected_vertex_bytes`,
//!    failing closed (`return None`) on ANY mismatch so C5/C4_IO/C1/C6 draws are never
//!    corrupted by wrong index width or `base_vertex = 0`.

use super::facade_importance::{
    mode_from_env, HysteresisEvaluator, Mode, PageIndex, RawTile, RawVertex, SkyLightingState,
    ViewState,
};
use super::{array, packed_buffer, w, Geometry, FACADE_STRIDE, SURVEY_STRIDE};
use crate::period::TimeOfDay;
use crate::world::{Mesh, Tile};
use glam::{Mat4, Vec3};
use std::sync::atomic::{AtomicU64, Ordering};

static NEXT_PAGE_ID: AtomicU64 = AtomicU64::new(1);

/// Attached 1:1 to each `Geometry` upload (same lifecycle as `Tile`, `MirrorFlags`, `pure35`).
pub(super) struct PageImportance {
    index: Option<PageIndex>,
    ext_buffer: Option<w::Buffer>,
    ext_index_format: w::IndexFormat,
    expected_base_index_format: w::IndexFormat,
    expected_vertex_bytes: u64,
    expected_len: usize,
}

impl PageImportance {
    pub(super) fn disabled() -> Self {
        Self {
            index: None,
            ext_buffer: None,
            ext_index_format: w::IndexFormat::Uint32,
            expected_base_index_format: w::IndexFormat::Uint32,
            expected_vertex_bytes: 0,
            expected_len: 0,
        }
    }

    #[allow(dead_code)]
    pub(super) fn page_id(&self) -> Option<u64> {
        self.index.as_ref().map(|idx| idx.page_id)
    }

    #[allow(dead_code)]
    pub(super) fn index(&self) -> Option<&PageIndex> {
        self.index.as_ref()
    }
}

/// Builds immutable `PageImportance` + optional self-typed sidecar index buffer from `&Mesh`.
pub(super) fn prepare_page(
    d: &w::Device,
    m: &Mesh,
    facade: bool,
    small_indices: bool,
    indices_unmodified: bool,
    scene_version: u64,
) -> PageImportance {
    let mode = mode_from_env();
    if !mode.is_active() || !indices_unmodified || m.scenery.is_empty() || !m.tiles.is_empty() {
        return PageImportance::disabled();
    }

    let raw_verts: Vec<RawVertex> = m
        .vertices
        .iter()
        .map(|v| RawVertex {
            p: v.p,
            paint_w: v.paint[3],
            part: v.part,
        })
        .collect();
    let raw_tiles: Vec<RawTile> = m
        .scenery
        .iter()
        .map(|t| RawTile {
            center: t.center.to_array(),
            radius: t.radius,
            reach: t.reach,
            range: t.far.clone(),
        })
        .collect();

    let page_id = NEXT_PAGE_ID.fetch_add(1, Ordering::Relaxed);
    let plan = super::facade_importance::prepare_page(
        page_id,
        scene_version,
        mode,
        &raw_verts,
        &m.indices,
        &raw_tiles,
    );

    // Sidecar chooses its own exact index format from `ext_fits_u16` (independent of any later
    // base index buffer format changes).
    let use_ext_u16 = small_indices && plan.index.ext_fits_u16;
    let ext_index_format = if use_ext_u16 {
        w::IndexFormat::Uint16
    } else {
        w::IndexFormat::Uint32
    };
    let expected_base_index_format = if small_indices {
        w::IndexFormat::Uint16
    } else {
        w::IndexFormat::Uint32
    };
    let stride = if facade { FACADE_STRIDE } else { SURVEY_STRIDE };
    let align = w::COPY_BUFFER_ALIGNMENT.max(1);
    let raw_v_bytes = m.vertices.len() as u64 * stride;
    let expected_vertex_bytes = ((raw_v_bytes + align - 1) / align) * align;

    let ext_buffer = if !plan.ext_indices.is_empty() {
        let elem_bytes = if use_ext_u16 { 2usize } else { 4usize };
        let total_bytes = (plan.ext_indices.len() * elem_bytes) as u64;
        if total_bytes > d.limits().max_buffer_size {
            eprintln!("SKY261_A5 fallback max_buffer_size mode={mode:?} bytes={total_bytes}");
            return PageImportance::disabled();
        }
        Some(if use_ext_u16 {
            packed_buffer(
                d,
                "A5 facade sidecar u16",
                w::BufferUsages::INDEX,
                &plan.ext_indices,
                |&i| i as u16,
            )
        } else {
            array(
                d,
                "A5 facade sidecar u32",
                &plan.ext_indices,
                w::BufferUsages::INDEX,
            )
        })
    } else {
        None
    };

    PageImportance {
        index: Some(plan.index),
        ext_buffer,
        ext_index_format,
        expected_base_index_format,
        expected_vertex_bytes,
        expected_len: m.scenery.len(),
    }
}

/// Per-`Renderer` stateful evaluator stored behind `RefCell` (frame loop is single-threaded).
pub(super) struct Evaluator {
    inner: HysteresisEvaluator,
    scene_version: u64,
}

impl Default for Evaluator {
    fn default() -> Self {
        Self::new(mode_from_env())
    }
}

impl Evaluator {
    pub(super) fn new(mode: Mode) -> Self {
        Self {
            inner: HysteresisEvaluator::new(mode),
            scene_version: 1,
        }
    }

    #[inline]
    pub(super) fn is_active(&self) -> bool {
        self.inner.mode().is_active()
    }

    #[allow(dead_code)]
    pub(super) fn bump_scene_version(&mut self) -> u64 {
        self.scene_version = self.scene_version.wrapping_add(1);
        self.scene_version
    }

    #[allow(dead_code)]
    pub(super) fn invalidate_page(&mut self, page: &PageImportance) {
        if let Some(id) = page.page_id() {
            self.inner.invalidate_page(id);
        }
    }

    #[allow(clippy::too_many_arguments)]
    pub(super) fn begin_frame(
        &mut self,
        vp: Mat4,
        eye_world: Vec3,
        dim: [u32; 2],
        time_of_day: TimeOfDay,
        weather: f32,
        visibility_m: f32,
        detail_range: f32,
        preview: bool,
        economy: bool,
        sim_time_s: f32,
    ) -> FrameContext {
        let look = time_of_day.look();
        let sun = time_of_day.sun();
        let view = ViewState::from_vp(
            vp.to_cols_array(),
            eye_world.to_array(),
            dim,
            visibility_m,
            detail_range,
            preview,
            economy,
            sim_time_s,
            self.scene_version,
        );
        let sky = SkyLightingState::new(
            sun.to_array(),
            look.intensity,
            look.purple_sky,
            weather,
            visibility_m,
        );
        self.inner.begin_frame(&view, &sky);
        FrameContext { view, sky }
    }

    /// Draws one city page using untouched `page.i` for all base/within-reach tiles and
    /// self-typed `ext_buffer` ONLY for extended sidecar facade-skin runs.
    ///
    /// Defense-in-depth fail-closed checks (`return None` -> caller runs baseline/C5 draw path):
    /// - `!base_vertex_zero_ok` (e.g. C5/C4_IO `partitions` non-empty -> `base_vertex != 0`),
    /// - `page.index_format != info.expected_base_index_format` (e.g. `u32 -> u16` swap),
    /// - `page.v.size() != info.expected_vertex_bytes` (e.g. C1 compact / C5 / C4_IO / C6 vertex compaction),
    /// - `preview`, `economy`, `Off`, or descriptor/range length mismatch.
    #[allow(clippy::too_many_arguments)]
    pub(super) fn draw_page(
        &mut self,
        ctx: &FrameContext,
        page: &Geometry,
        base_vertex_zero_ok: bool,
        main_pipe: &w::RenderPipeline,
        pure35_pipe: Option<&w::RenderPipeline>,
        pass: &mut w::RenderPass,
        in_view: impl FnMut(&Tile) -> bool,
        near_enough: impl FnMut(&Tile) -> bool,
    ) -> Option<u64> {
        if !self.is_active() || !base_vertex_zero_ok || ctx.view.preview || ctx.view.economy {
            return None;
        }
        let info = &page.a5_importance;
        let index = info.index.as_ref()?;
        if page.scenery.len() != info.expected_len
            || page.scenery.len() != index.descriptors.len()
            || page.index_format != info.expected_base_index_format
            || page.v.size() != info.expected_vertex_bytes
        {
            return None;
        }
        if index.mode.uses_sidecar() && info.ext_buffer.is_none() {
            return None;
        }

        let mut submitted = 0u64;
        let mut bound_pure = false;
        let mut using_ext = false;
        let pure_flags: &[bool] = if pure35_pipe.is_some() {
            &page.pure35
        } else {
            &[]
        };

        self.inner.emit_page_runs(
            index,
            &page.scenery,
            pure_flags,
            &ctx.view,
            &ctx.sky,
            |t| t.far.clone(),
            in_view,
            near_enough,
            |run| {
                let want_ext = run.is_ext && info.ext_buffer.is_some();
                if want_ext != using_ext {
                    if want_ext {
                        let buf = info.ext_buffer.as_ref().unwrap();
                        // Always bind sidecar with its OWN format, never `page.index_format`.
                        pass.set_index_buffer(buf.slice(..), info.ext_index_format);
                    } else {
                        pass.set_index_buffer(page.i.slice(..), page.index_format);
                    }
                    using_ext = want_ext;
                }
                if let Some(pure_pipe) = pure35_pipe {
                    if run.all_pure35 != bound_pure {
                        pass.set_pipeline(if run.all_pure35 { pure_pipe } else { main_pipe });
                        bound_pure = run.all_pure35;
                    }
                }
                submitted += run.range.len() as u64;
                pass.draw_indexed(run.range, 0, 0..1);
            },
        );
        Some(submitted)
    }
}

pub(super) struct FrameContext {
    view: ViewState,
    sky: SkyLightingState,
}
