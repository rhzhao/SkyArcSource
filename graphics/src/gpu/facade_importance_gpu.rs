//! Thin Dev renderer adapter wiring `facade_importance` into `graphics/src/gpu.rs`.
//!
//! Responsibilities:
//! - Reads `SKY261_A5` once via `mode_from_env()` (default `Mode::Off` = zero overhead).
//! - At `Geometry::page` upload time, builds a `PageImportance` (and optional in-place
//!   `[minor_detail | facade_skin]` partition for `Facade` / `FacadeFramed` modes) for
//!   static city pages (`m.tiles.is_empty() && !m.scenery.is_empty()`).
//! - At `Renderer::draw_scene` main-view city submission, constructs `ViewState` and
//!   `SkyLightingState` analytically from `vp`, `dim`, `TimeOfDay::look()`, and `weather`,
//!   and evaluates per-tile acceptance with Schmitt-trigger hysteresis.
//! - Leaves shadows, planar mirror, vessels, terrain, trees, water, traffic, RT reflection
//!   grid, map drag preview, and economy mode untouched.

use super::facade_importance::{
    mode_from_env, HysteresisEvaluator, Mode, PageIndex, RawTile, RawVertex, SkyLightingState,
    ViewState,
};
use crate::period::TimeOfDay;
use crate::world::{Mesh, Tile};
use glam::{Mat4, Vec3};
use std::sync::atomic::{AtomicU64, Ordering};

static NEXT_PAGE_ID: AtomicU64 = AtomicU64::new(1);

/// Attached 1:1 to each `Geometry` upload (same lifecycle as `Tile`, `MirrorFlags`, `pure35`).
/// Rebuilding or dynamically editing a city page produces a new `page_id` / `scene_version`,
/// automatically invalidating any cached temporal hysteresis state.
pub(super) struct PageImportance {
    index: Option<PageIndex>,
    expected_len: usize,
}

impl PageImportance {
    pub(super) fn disabled() -> Self {
        Self {
            index: None,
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

/// Builds `PageImportance` (and optionally partitions finite-reach pure-city detail tiles
/// in place before `MirrorFlags` / `mixsets::classify_scenery` / buffer packing).
///
/// Zero-cost no-op when `SKY261_A5` is off, or for terrain / aircraft meshes.
pub(super) fn prepare_page(m: &mut Mesh, scene_version: u64) -> PageImportance {
    let mode = mode_from_env();
    if !mode.is_active() || m.scenery.is_empty() || !m.tiles.is_empty() {
        return PageImportance::disabled();
    }
    // Fail closed if tile IDs are not sequential 0..len (protects O(1) lookup via `tile.id`).
    if !m.scenery.iter().enumerate().all(|(i, t)| t.id == i) {
        eprintln!("A5 facade importance: non-sequential Tile.id, falling back to base reach");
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
    let out = super::facade_importance::prepare_page(
        page_id,
        scene_version,
        mode,
        &raw_verts,
        &mut m.indices,
        &raw_tiles,
    );

    if mode.partitions_mesh() && out.partitioned_tile_count > 0 {
        m.scenery = out
            .tiles
            .into_iter()
            .enumerate()
            .map(|(id, rt)| Tile {
                center: Vec3::from_array(rt.center),
                radius: rt.radius,
                reach: rt.reach,
                id,
                far: rt.range,
            })
            .collect();
    }

    let expected_len = m.scenery.len();
    PageImportance {
        index: Some(out.index),
        expected_len,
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

    /// Call whenever dynamic city geometry is mutated/rebuilt to invalidate temporal state.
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

    /// Begins one main-view city pass and returns a short-lived frame context.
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

    /// Per-tile main-view predicate replacing `near_enough(t, detail_range)` only when active.
    #[inline]
    pub(super) fn accept_tile(
        &mut self,
        ctx: &FrameContext,
        page: &PageImportance,
        scenery_len: usize,
        tile: &Tile,
        base_near: bool,
    ) -> bool {
        let Some(index) = page.index.as_ref() else {
            return base_near;
        };
        if scenery_len != page.expected_len {
            return base_near;
        }
        self.inner
            .accept_tile(index, tile.id, base_near, &ctx.view, &ctx.sky)
    }
}

pub(super) struct FrameContext {
    view: ViewState,
    sky: SkyLightingState,
}
