//! Pluggable continuous facade/chunk importance model for SkyArc Dev (Arc07-261 A5 · R2).
//!
//! Pure `std` Rust (zero external crates, zero GPU, zero image/pixel inputs).
//!
//! R2 architecture (incorporates every AT R1 audit finding):
//! 1. Strictly read-only on source `verts`, `indices`, and parent `tiles` (`&Mesh`):
//!    NEVER mutates `m.vertices`, `m.indices`, `m.scenery`, parent `(center, radius)`,
//!    `MirrorFlags`, `pure35`, `m.casters`, or `vessels` in ANY mode.
//! 2. Baseline, near-field (`<= base_reach` on untouched parent spheres), map preview,
//!    economy mode, mirror, shadow, and `Mode::Null` submit the exact untouched parent
//!    ranges from `Geometry.i` in original Dev 259 order.
//! 3. `Mode::Facade` / `Mode::FacadeFramed` (and test `FaultInvert`) store extended
//!    facade-skin triangles in a separate sidecar index buffer (`ext_indices`), bound
//!    ONLY for parent tiles beyond `base_reach` accepted by the importance model.
//!    Non-qualifying tiles stay `TileLayer::Base` (never silently promoted to `WholeChunk`).
//! 4. Hard distance envelope (`max_cut`), hard weather visibility cutoff (`visibility*1.35`),
//!    and `common.wgsl` fog cutoff (`w_atm < 0.002`) are enforced BEFORE hysteresis/dwell
//!    and clear the tile slot immediately (never overridden by dwell).
//! 5. Discontinuity & frozen-clock refresh: preview, economy, invalid frame, scene-version
//!    change, period change, viewport resize, FOV/focal change (>5%), weather/visibility
//!    shift, OR frozen-clock (`dt == 0`) with any camera/lens change explicitly clears
//!    hysteresis and recomputes deterministically from `tau_mid`.
//! 6. Strict version gating (`page.scene_version == view.scene_version`) and complete
//!    non-finite input validation (all 16 `vp` entries, off-axis orthogonalization,
//!    aspect-invariant `ref_px2_per_sr`, invalid sun rejection, malformed vertex rejection).
//! 7. Explicit mutual exclusion with A1 (`SKY261_A` / `SKY261_A1` vs `SKY261_A5`).

use std::collections::{HashMap, HashSet};
use std::ops::Range;
use std::sync::OnceLock;

/// Architectural city surface part tag after `Mesh::cluster` restores detail tags.
pub const CITY_PART: f32 = 3.5;

/// Minimum clamping distance (metres) when the camera is inside a tile sphere.
const MIN_EFFECTIVE_DIST_M: f32 = 50.0;

/// Maximum base reach eligible for selective local extension (excludes 10 km shells & INF).
const MAX_ELIGIBLE_BASE_REACH_M: f32 = 8500.0;

/// Atmospheric transmittance hard visibility floor matching `common.wgsl:357`.
const MIN_ATM_TRANSMITTANCE: f32 = 0.002;

/// Runtime mode controlled by `SKY261_A5`.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Mode {
    /// Disabled (default): exact Dev 259 behavior, zero mesh or draw changes.
    Off,
    /// Whole-chunk continuous importance (zero sidecar buffer, draws parent tile from `page.i`).
    Chunk,
    /// Tighter-budget whole-chunk profile (fewer extended chunks, zero sidecar buffer).
    ChunkTight,
    /// Sidecar facade-skin selection (glass + exterior cladding beyond parent `base_reach`).
    Facade,
    /// Sidecar facade-skin + coupled frames/mullions/liners (`k ∈ {33, 34, 35}`).
    FacadeFramed,
    /// Mac test-only null control: evaluates full model & telemetry, emits exact base runs.
    #[cfg(all(test, target_os = "macos"))]
    Null,
    /// Mac test-only falsification fault: sidecar holds minor clutter, drops base finite tiles.
    #[cfg(all(test, target_os = "macos"))]
    FaultInvert,
}

impl Mode {
    pub fn is_active(self) -> bool {
        self != Self::Off
    }

    pub fn uses_sidecar(self) -> bool {
        match self {
            Self::Facade | Self::FacadeFramed => true,
            #[cfg(all(test, target_os = "macos"))]
            Self::FaultInvert => true,
            _ => false,
        }
    }

    pub fn include_frames_in_skin(self) -> bool {
        matches!(self, Self::FacadeFramed)
    }

    /// Parses an environment string. `None` or `"0"` -> `Off`. Invalid strings -> `None`.
    pub fn parse(value: Option<&str>) -> Option<Self> {
        match value.map(str::trim) {
            None | Some("") | Some("0") | Some("off") | Some("OFF") => Some(Self::Off),
            Some("1") | Some("chunk") | Some("CHUNK") => Some(Self::Chunk),
            Some("chunk_tight") | Some("CHUNK_TIGHT") => Some(Self::ChunkTight),
            Some("facade") | Some("FACADE") => Some(Self::Facade),
            Some("facade_framed") | Some("FACADE_FRAMED") => Some(Self::FacadeFramed),
            #[cfg(all(test, target_os = "macos"))]
            Some("null") | Some("NULL") => Some(Self::Null),
            #[cfg(all(test, target_os = "macos"))]
            Some("fault_invert") | Some("FAULT_INVERT") => Some(Self::FaultInvert),
            Some(_) => None,
        }
    }

    pub fn config(self) -> ModelConfig {
        match self {
            Self::Off => ModelConfig::chunk(),
            Self::Chunk => ModelConfig::chunk(),
            Self::ChunkTight => ModelConfig::chunk_tight(),
            Self::Facade => ModelConfig::facade(),
            Self::FacadeFramed => ModelConfig::facade_framed(),
            #[cfg(all(test, target_os = "macos"))]
            Self::Null => ModelConfig::chunk(),
            #[cfg(all(test, target_os = "macos"))]
            Self::FaultInvert => ModelConfig::facade(),
        }
    }
}

/// Returns true iff an A1 environment switch (`SKY261_A` or `SKY261_A1`) is active.
pub fn is_a1_env_active(sky261_a: Option<&str>, sky261_a1: Option<&str>) -> bool {
    let active = |v: Option<&str>| {
        !matches!(
            v.map(str::trim),
            None | Some("") | Some("0") | Some("off") | Some("OFF")
        )
    };
    active(sky261_a) || active(sky261_a1)
}

/// Resolves A5 mode from environment strings with explicit A1 mutual exclusion.
/// Returns `(mode, conflict_with_a1, invalid_a5_value)`.
pub fn resolve_mode_from_vars(
    sky261_a5: Option<&str>,
    sky261_a: Option<&str>,
    sky261_a1: Option<&str>,
) -> (Mode, bool, bool) {
    let Some(parsed) = Mode::parse(sky261_a5) else {
        return (Mode::Off, false, true);
    };
    if parsed.is_active() && is_a1_env_active(sky261_a, sky261_a1) {
        return (Mode::Off, true, false);
    }
    (parsed, false, false)
}

/// Reads `SKY261_A5` once per process; defaults to `Mode::Off` on unset, invalid, or A1 conflict.
pub fn mode_from_env() -> Mode {
    static MODE: OnceLock<Mode> = OnceLock::new();
    *MODE.get_or_init(|| {
        let a5 = std::env::var_os("SKY261_A5").map(|v| v.to_string_lossy().into_owned());
        let a = std::env::var_os("SKY261_A").map(|v| v.to_string_lossy().into_owned());
        let a1 = std::env::var_os("SKY261_A1").map(|v| v.to_string_lossy().into_owned());
        let (mode, conflict, invalid) =
            resolve_mode_from_vars(a5.as_deref(), a.as_deref(), a1.as_deref());
        if invalid {
            eprintln!("SKY261_A5={a5:?} is unrecognized; A5 facade importance stays Off");
        } else if conflict {
            eprintln!(
                "SKY261_A5={a5:?} is mutually exclusive with SKY261_A={a:?}/SKY261_A1={a1:?}; A5 stays Off"
            );
        }
        mode
    })
}

/// Material role for city triangles (`scene.wgsl` & `district.wgsl` exact material codes).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum MaterialClass {
    /// Glazing sheets, framed glass, soft-sky glazing, curtain-wall glazing.
    Glass,
    /// Exterior architectural cladding / masonry / brick / slate / fins / timber / metal seams.
    Cladding,
    /// Facade metal mullions, shadow-box liners, dark frames (`k = 33, 34, 35`).
    Frame,
    /// Procedural-window backing walls (`k = 1..=5`, including `.25`/`.375` flags, vertical faces).
    ProceduralBacking,
    /// Roads, paving, roofs, props, foliage, signs, plain `k = 0`, non-city parts.
    Other,
}

/// Exact material classification matching `scene.wgsl`, `district.wgsl`, and `fused.z` tags.
/// Requires exact `part == 3.5` and identical finite `paint_w` on all 3 vertices.
#[inline]
pub fn classify_triangle_material(v: [RawVertex; 3], normal_y_abs: f32) -> MaterialClass {
    if v[0].part != CITY_PART || v[1].part != CITY_PART || v[2].part != CITY_PART {
        return MaterialClass::Other;
    }
    let w = v[0].paint_w;
    if !w.is_finite() || w != v[1].paint_w || w != v[2].paint_w {
        return MaterialClass::Other;
    }
    if matches!(w, 32.0 | 32.25 | 37.0 | 37.25 | 49.0 | 59.0 | 63.0) {
        return MaterialClass::Glass;
    }
    if matches!(
        w,
        38.0 | 39.0 | 40.0 | 41.0 | 42.0 | 43.0 | 44.0 | 45.0 | 64.0
    ) {
        return MaterialClass::Cladding;
    }
    if matches!(w, 33.0 | 34.0 | 35.0) {
        return MaterialClass::Frame;
    }
    let k = w.round();
    if (1.0..=5.0).contains(&k) && (w - k).abs() <= 0.4 && normal_y_abs < 0.58 {
        return MaterialClass::ProceduralBacking;
    }
    MaterialClass::Other
}

/// Role of a parent tile within a city page.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum TileLayer {
    /// `reach == INF`, `reach >= 8500 m`, invalid, or non-qualifying sidecar tile: never extended.
    Base,
    /// Finite-reach detail tile evaluated by whole-chunk selection (`Mode::Chunk` / `ChunkTight`).
    WholeChunk,
    /// Finite-reach detail tile with a verified sidecar index range (`Mode::Facade` / `FacadeFramed`).
    SidecarFacade,
}

/// Symmetric 3x3 area-weighted second-moment normal tensor:
/// `M = sum_t A_t * (n_t * n_t^T)` stored as `[xx, yy, zz, xy, xz, yz]`.
///
/// For any parallel unit view direction `v`, Cauchy-Schwarz guarantees:
/// `sum_t A_t |n_t · v| <= sqrt(total_area * (v^T M v))`.
/// For a 4-sided equal-area vertical tower (area `a` per side), the estimate is
/// `2*sqrt(2)*a` vs exact two-sided `2*a*(|cos θ| + |sin θ|)`, ratio in `[1, sqrt(2)]`
/// (`1.41421` at `0°`, `1.00000` at `45°`).
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct NormalTensor {
    pub total_area: f32,
    pub m: [f32; 6], // [xx, yy, zz, xy, xz, yz]
}

impl NormalTensor {
    #[inline]
    pub fn add_face(&mut self, area: f32, unit_n: [f32; 3]) {
        if !(area > 0.0 && area.is_finite()) {
            return;
        }
        let [nx, ny, nz] = unit_n;
        if !(nx.is_finite() && ny.is_finite() && nz.is_finite()) {
            return;
        }
        self.total_area += area;
        self.m[0] += area * nx * nx;
        self.m[1] += area * ny * ny;
        self.m[2] += area * nz * nz;
        self.m[3] += area * nx * ny;
        self.m[4] += area * nx * nz;
        self.m[5] += area * ny * nz;
    }

    #[inline]
    pub fn quad_form(&self, dir: [f32; 3]) -> f32 {
        let [x, y, z] = dir;
        let q = self.m[0] * x * x
            + self.m[1] * y * y
            + self.m[2] * z * z
            + 2.0 * (self.m[3] * x * y + self.m[4] * x * z + self.m[5] * y * z);
        if q.is_finite() {
            q.max(0.0)
        } else {
            0.0
        }
    }

    #[inline]
    pub fn projected_area(&self, unit_dir: [f32; 3]) -> f32 {
        if self.total_area <= 0.0 {
            return 0.0;
        }
        (self.total_area * self.quad_form(unit_dir)).sqrt()
    }

    #[inline]
    pub fn rms_cos(&self, unit_dir: [f32; 3]) -> f32 {
        if self.total_area <= 1e-6 {
            return 0.0;
        }
        (self.quad_form(unit_dir) / self.total_area)
            .sqrt()
            .clamp(0.0, 1.0)
    }

    #[allow(dead_code)]
    #[inline]
    pub fn vertical_fraction(&self) -> f32 {
        if self.total_area <= 1e-6 {
            return 0.0;
        }
        (1.0 - self.m[1] / self.total_area).clamp(0.0, 1.0)
    }

    pub fn is_valid(&self) -> bool {
        self.total_area >= 0.0
            && self.total_area.is_finite()
            && self.m.iter().all(|v| v.is_finite())
    }
}

/// Static precomputed per-parent-tile geometric & material descriptor (built once at upload).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct ChunkDescriptor {
    pub layer: TileLayer,
    /// Exact untouched parent tile bounding sphere center & radius.
    pub center: [f32; 3],
    pub radius: f32,
    pub base_reach: f32,
    /// Triangle count submitted if extended beyond `base_reach`.
    pub ext_tri_count: u32,
    pub glass: NormalTensor,
    pub cladding: NormalTensor,
    pub frame: NormalTensor,
    /// Co-located higher-reach procedural-window (`k=1..5`) vertical backing risk ∈ [0, 1].
    pub backing_proc_risk: f32,
    /// Vertical facade area (glass + cladding) per submitted triangle (m²/tri).
    pub facade_m2_per_tri: f32,
    /// True iff all source vertices, indices, and bounds passed strict validation.
    pub valid: bool,
}

impl ChunkDescriptor {
    pub fn base_only(center: [f32; 3], radius: f32, base_reach: f32, tri_count: u32) -> Self {
        let valid = center.iter().all(|v| v.is_finite()) && radius >= 0.0 && radius.is_finite();
        Self {
            layer: TileLayer::Base,
            center,
            radius,
            base_reach,
            ext_tri_count: tri_count,
            glass: NormalTensor::default(),
            cladding: NormalTensor::default(),
            frame: NormalTensor::default(),
            backing_proc_risk: 0.0,
            facade_m2_per_tri: 0.0,
            valid,
        }
    }

    #[inline]
    pub fn is_extensible(&self) -> bool {
        self.valid
            && matches!(self.layer, TileLayer::WholeChunk | TileLayer::SidecarFacade)
            && self.ext_tri_count > 0
            && self.base_reach.is_finite()
            && self.base_reach > 0.0
            && self.base_reach < MAX_ELIGIBLE_BASE_REACH_M
            && (self.glass.total_area + self.cladding.total_area) > 1.0
    }
}

/// Camera & viewport state extracted analytically from `vp` and `dim` (zero image input).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct ViewState {
    pub eye_world: [f32; 3],
    pub forward: [f32; 3],
    /// Off-axis-orthogonalized focal lengths in pixels: `0.5 * W * ||row0_perp||`, `0.5 * H * ||row1_perp||`.
    pub focal_px_x: f32,
    pub focal_px_y: f32,
    pub viewport_px: [u32; 2],
    pub visibility_m: f32,
    pub detail_range: f32,
    pub preview: bool,
    pub economy: bool,
    pub sim_time_s: f32,
    pub scene_version: u64,
    /// False if any of the 16 `vp` entries was non-finite or projection axes were non-orthogonal.
    pub matrix_valid: bool,
}

impl ViewState {
    /// Extracts `forward` and orthogonalized `(focal_px_x, focal_px_y)` from column-major `vp = P * V`.
    /// Validates ALL 16 entries of `vp_cols` and projects out any off-axis shear along `row3`.
    #[allow(clippy::too_many_arguments)]
    pub fn from_vp(
        vp_cols: [f32; 16],
        eye_world: [f32; 3],
        viewport_px: [u32; 2],
        visibility_m: f32,
        detail_range: f32,
        preview: bool,
        economy: bool,
        sim_time_s: f32,
        scene_version: u64,
    ) -> Self {
        let all_finite = vp_cols.iter().all(|v| v.is_finite());
        let row0 = [vp_cols[0], vp_cols[4], vp_cols[8]];
        let row1 = [vp_cols[1], vp_cols[5], vp_cols[9]];
        let row3 = [vp_cols[3], vp_cols[7], vp_cols[11]];

        let (fwd, focal_px_x, focal_px_y, ortho_ok) = if all_finite {
            if let Some(f) = vec3_normalize(row3) {
                // Remove off-axis frustum shift component along `forward`:
                // `row0_xyz = sx * right - P02 * forward` -> `row0_perp = sx * right`.
                let r0_f = vec3_dot(row0, f);
                let r1_f = vec3_dot(row1, f);
                let r0_perp = [row0[0] - r0_f * f[0], row0[1] - r0_f * f[1], row0[2] - r0_f * f[2]];
                let r1_perp = [row1[0] - r1_f * f[0], row1[1] - r1_f * f[1], row1[2] - r1_f * f[2]];
                let r0_len = vec3_len(r0_perp);
                let r1_len = vec3_len(r1_perp);
                let axes_ortho = if r0_len > 1e-6 && r1_len > 1e-6 {
                    let cos_xy = vec3_dot(r0_perp, r1_perp) / (r0_len * r1_len);
                    cos_xy.is_finite() && cos_xy.abs() < 0.05
                } else {
                    false
                };
                (
                    f,
                    0.5 * viewport_px[0] as f32 * r0_len,
                    0.5 * viewport_px[1] as f32 * r1_len,
                    axes_ortho,
                )
            } else {
                ([0.0; 3], 0.0, 0.0, false)
            }
        } else {
            ([0.0; 3], 0.0, 0.0, false)
        };

        Self {
            eye_world,
            forward: fwd,
            focal_px_x,
            focal_px_y,
            viewport_px,
            visibility_m,
            detail_range,
            preview,
            economy,
            sim_time_s,
            scene_version,
            matrix_valid: all_finite && ortho_ok,
        }
    }

    pub fn is_valid(&self) -> bool {
        self.matrix_valid
            && self.eye_world.iter().all(|v| v.is_finite())
            && self.forward.iter().all(|v| v.is_finite())
            && vec3_len_sq(self.forward) > 0.5
            && self.focal_px_x.is_finite()
            && self.focal_px_y.is_finite()
            && self.focal_px_x > 1.0
            && self.focal_px_y > 1.0
            && self.viewport_px[0] > 0
            && self.viewport_px[1] > 0
            && self.visibility_m.is_finite()
            && self.visibility_m >= 0.0
            && self.detail_range.is_finite()
            && self.detail_range > 0.0
            && self.sim_time_s.is_finite()
    }

    /// Aspect-ratio-invariant angular focal scale (reference-1000p pixels² per steradian).
    /// Uses true pixel focal product `focal_px_x * focal_px_y` normalized by `(H_eff / H)^2`:
    /// doubling viewport width at fixed height and vertical FOV leaves `ref_px2_per_sr()`
    /// strictly unchanged (ratio = 1.0000), while FOV changes scale quadratically and
    /// height scaling stays sub-linear (`H^0.35`).
    #[inline]
    pub fn ref_px2_per_sr(&self) -> f32 {
        let h = (self.viewport_px[1] as f32).max(1.0);
        let h_clamped = h.clamp(480.0, 3000.0);
        let h_eff = 1000.0 * (h_clamped / 1000.0).powf(0.35);
        let scale = h_eff / h;
        (self.focal_px_x * scale) * (self.focal_px_y * scale)
    }
}

/// Analytical sky & period lighting state (derived from `TimeOfDay::look()` and weather).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct SkyLightingState {
    pub sun_dir: [f32; 3],
    pub sun_intensity: f32,
    pub purple_sky: f32,
    pub weather: f32,
    pub visibility_m: f32,
}

impl SkyLightingState {
    /// Normalizes `sun_dir` if valid; invalid/non-finite/zero `sun_dir` stays `[0,0,0]`
    /// so `is_valid()` strictly rejects it instead of silently substituting zenith.
    pub fn new(
        sun_dir: [f32; 3],
        sun_intensity: f32,
        purple_sky: f32,
        weather: f32,
        visibility_m: f32,
    ) -> Self {
        Self {
            sun_dir: vec3_normalize(sun_dir).unwrap_or([0.0, 0.0, 0.0]),
            sun_intensity,
            purple_sky,
            weather,
            visibility_m,
        }
    }

    pub fn is_valid(&self) -> bool {
        self.sun_dir.iter().all(|v| v.is_finite())
            && vec3_len_sq(self.sun_dir) > 0.5
            && self.sun_intensity.is_finite()
            && (0.0..=1.5).contains(&self.sun_intensity)
            && self.purple_sky.is_finite()
            && (0.0..=1.0).contains(&self.purple_sky)
            && self.weather.is_finite()
            && self.weather >= 0.0
            && self.visibility_m.is_finite()
            && self.visibility_m >= 0.0
    }

    pub fn regime_key(&self) -> u32 {
        let p = u32::from(self.purple_sky > 0.5);
        let s = (self.sun_intensity.clamp(0.0, 1.0) * 16.0).round() as u32;
        (p << 8) | s
    }
}

/// Tunable parameters of the continuous facade importance model.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct ModelConfig {
    pub kappa_max: f32,
    pub max_extra_reach_m: f32,
    pub tau_on: f32,
    pub tau_off: f32,
    pub dwell_s: f32,
    pub weight_glass: f32,
    pub weight_cladding: f32,
    pub weight_frame: f32,
    pub backing_boost: f32,
    pub min_sidecar_facade_area_m2: f32,
    pub max_continuous_jump_m: f32,
    pub min_continuous_fwd_dot: f32,
}

impl ModelConfig {
    pub const fn chunk() -> Self {
        Self {
            kappa_max: 1.65,
            max_extra_reach_m: 1650.0,
            tau_on: 5800.0,
            tau_off: 4150.0,
            dwell_s: 0.35,
            weight_glass: 1.25,
            weight_cladding: 1.05,
            weight_frame: 0.12,
            backing_boost: 0.45,
            min_sidecar_facade_area_m2: 500.0,
            max_continuous_jump_m: 80.0,
            min_continuous_fwd_dot: 0.90,
        }
    }

    pub const fn chunk_tight() -> Self {
        Self {
            kappa_max: 1.48,
            max_extra_reach_m: 1200.0,
            tau_on: 10_000.0,
            tau_off: 7200.0,
            ..Self::chunk()
        }
    }

    pub const fn facade() -> Self {
        Self {
            kappa_max: 1.70,
            max_extra_reach_m: 1750.0,
            tau_on: 5400.0,
            tau_off: 3850.0,
            weight_frame: 0.08,
            ..Self::chunk()
        }
    }

    pub const fn facade_framed() -> Self {
        Self {
            kappa_max: 1.65,
            max_extra_reach_m: 1650.0,
            tau_on: 5600.0,
            tau_off: 4000.0,
            weight_frame: 0.28,
            ..Self::chunk()
        }
    }

    #[inline]
    pub fn tau_mid(&self) -> f32 {
        (self.tau_on * self.tau_off).sqrt()
    }

    pub fn is_valid(&self) -> bool {
        self.kappa_max.is_finite()
            && self.kappa_max >= 1.0
            && self.max_extra_reach_m.is_finite()
            && self.max_extra_reach_m >= 0.0
            && self.tau_on.is_finite()
            && self.tau_off.is_finite()
            && self.tau_off > 0.0
            && self.tau_on >= self.tau_off
            && self.dwell_s.is_finite()
            && self.dwell_s >= 0.0
    }
}

/// Detailed factor breakdown returned by an `ImportanceScorer`.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct ScoreBreakdown {
    pub score: f32,
    pub dist_center_m: f32,
    pub base_cut_m: f32,
    pub max_cut_m: f32,
    pub proj_glass_px2: f32,
    pub proj_cladding_px2: f32,
    pub w_fov: f32,
    pub w_light: f32,
    pub w_atm: f32,
    pub w_back: f32,
    pub w_eff: f32,
    pub w_dist: f32,
    /// True iff all hard spatial & visibility caps are satisfied (checked BEFORE dwell).
    pub hard_eligible: bool,
}

/// Pluggable scoring trait so later rounds can swap or tune continuous models cleanly.
pub trait ImportanceScorer {
    fn score(
        &self,
        desc: &ChunkDescriptor,
        view: &ViewState,
        sky: &SkyLightingState,
    ) -> ScoreBreakdown;
}

/// Default physically-grounded continuous facade/chunk importance scorer.
#[derive(Clone, Copy, Debug)]
pub struct ContinuousFacadeModel {
    pub cfg: ModelConfig,
}

impl ContinuousFacadeModel {
    pub const fn new(cfg: ModelConfig) -> Self {
        Self { cfg }
    }
}

/// Analytical clear-air + weather fog transmittance mirroring `common.wgsl:fog()`.
/// Note: omits the moving coastal-bank noise perturbation (`common.wgsl:342-346`) and
/// evaluates at the tile center; returns `0.0` below `MIN_ATM_TRANSMITTANCE` (`0.002`).
pub fn atmospheric_transmittance(
    dist_m: f32,
    eye_h: f32,
    target_h: f32,
    weather: f32,
    visibility_m: f32,
) -> f32 {
    if !(dist_m.is_finite() && dist_m >= 0.0) {
        return 0.0;
    }
    let h0 = eye_h.max(0.0);
    let h1 = target_h.max(0.0);
    let h = 0.5 * (h0 + h1);
    let sea = weather.clamp(0.0, 1.0);
    let storm = (weather - 1.0).clamp(0.0, 1.0);
    let falloff = 1.0 / (435.0 - sea * 260.0 + storm * 170.0).max(50.0);
    let slope = (h1 - h0).abs() * falloff;
    let path = (-h0.min(h1) * falloff).exp()
        * if slope < 0.002 {
            1.0 - 0.5 * slope
        } else {
            (1.0 - (-slope).exp()) / slope
        };
    let extinction = 0.000051 + sea * 0.00033 + storm * 0.00047;
    let clear = (0.000032 + 0.000012 * sea + 0.000043 * storm) * (-h * 0.00015).exp();
    let reach = 1.0 - 0.26 * (1.0 - sea) * smoothstep(1500.0, 9200.0, dist_m);
    let ratio = if visibility_m > 0.0 {
        dist_m / visibility_m.max(1.0)
    } else {
        0.0
    };
    let attenuation = (dist_m * (clear + path * extinction) * reach).max(3.912 * ratio);
    let trans = (-attenuation).exp() * (1.0 - smoothstep(0.96, 1.32, ratio));
    if trans.is_finite() && trans >= MIN_ATM_TRANSMITTANCE {
        trans.clamp(0.0, 1.0)
    } else {
        0.0
    }
}

/// Smooth period & sky-contrast factor derived from `common.wgsl` / `radiance.wgsl`.
pub fn period_lighting_factor(sky: &SkyLightingState) -> f32 {
    let clear = 1.0 - 0.55 * sky.weather.clamp(0.0, 1.0);
    let twilight =
        sky.purple_sky.clamp(0.0, 1.0) * (1.0 - smoothstep(0.0, 0.25, sky.sun_intensity));
    let dusk = (1.0 - twilight)
        * smoothstep(0.0, 0.08, sky.sun_intensity)
        * (1.0 - smoothstep(0.30, 0.70, sky.sun_intensity));
    let night = (1.0 - sky.purple_sky.clamp(0.0, 1.0))
        * (1.0 - smoothstep(0.0, 0.15, sky.sun_intensity));
    1.0 + clear * (0.55 * twilight + 0.28 * dusk + 0.22 * night)
}

impl ImportanceScorer for ContinuousFacadeModel {
    fn score(
        &self,
        desc: &ChunkDescriptor,
        view: &ViewState,
        sky: &SkyLightingState,
    ) -> ScoreBreakdown {
        if !desc.is_extensible() || !view.is_valid() || !sky.is_valid() || !self.cfg.is_valid() {
            return ScoreBreakdown::default();
        }
        let delta = [
            desc.center[0] - view.eye_world[0],
            desc.center[1] - view.eye_world[1],
            desc.center[2] - view.eye_world[2],
        ];
        let dist_center = vec3_len(delta);
        if !dist_center.is_finite() || dist_center <= 1e-3 {
            return ScoreBreakdown::default();
        }
        let base_cut = desc.base_reach * view.detail_range + desc.radius;
        let max_reach = (desc.base_reach * self.cfg.kappa_max)
            .min(desc.base_reach + self.cfg.max_extra_reach_m);
        let max_cut = max_reach * view.detail_range + desc.radius;

        // Hard envelope cap: never eligible at or beyond `max_cut`.
        if dist_center >= max_cut {
            return ScoreBreakdown {
                dist_center_m: dist_center,
                base_cut_m: base_cut,
                max_cut_m: max_cut,
                hard_eligible: false,
                ..ScoreBreakdown::default()
            };
        }

        // Hard weather visibility cutoff mirroring `gpu.rs:1710` (`cutoff = visibility * 1.35`).
        let eff_vis = sky.visibility_m.max(view.visibility_m);
        if eff_vis > 0.0 && dist_center >= eff_vis * 1.35 + desc.radius {
            return ScoreBreakdown {
                dist_center_m: dist_center,
                base_cut_m: base_cut,
                max_cut_m: max_cut,
                hard_eligible: false,
                ..ScoreBreakdown::default()
            };
        }

        let inv_d = 1.0 / dist_center;
        let v_dir = [delta[0] * inv_d, delta[1] * inv_d, delta[2] * inv_d];
        let dot_fwd = vec3_dot(v_dir, view.forward);
        if dot_fwd <= 0.0 {
            return ScoreBreakdown {
                dist_center_m: dist_center,
                base_cut_m: base_cut,
                max_cut_m: max_cut,
                hard_eligible: false,
                ..ScoreBreakdown::default()
            };
        }

        let w_atm = atmospheric_transmittance(
            dist_center,
            view.eye_world[1],
            desc.center[1],
            sky.weather,
            eff_vis,
        );
        if w_atm < MIN_ATM_TRANSMITTANCE {
            return ScoreBreakdown {
                dist_center_m: dist_center,
                base_cut_m: base_cut,
                max_cut_m: max_cut,
                w_atm: 0.0,
                hard_eligible: false,
                ..ScoreBreakdown::default()
            };
        }

        let d_eff = (dist_center - desc.radius).max(MIN_EFFECTIVE_DIST_M);
        let px_per_m2 = view.ref_px2_per_sr() / (d_eff * d_eff);
        let ag_proj = desc.glass.projected_area(v_dir);
        let ac_proj = desc.cladding.projected_area(v_dir);
        let af_proj = desc.frame.projected_area(v_dir);
        let pg = ag_proj * px_per_m2;
        let pc = ac_proj * px_per_m2;
        let pf = af_proj * px_per_m2;

        let mu_g = desc.glass.rms_cos(v_dir);
        let fresnel = 0.055 + 0.945 * (1.0 - mu_g).powi(5);
        let frame_gate = ((pg + pc) / 400.0).clamp(0.0, 1.0);
        let p_facade = self.cfg.weight_glass * pg * (0.72 + 0.45 * fresnel)
            + self.cfg.weight_cladding * pc
            + self.cfg.weight_frame * pf * frame_gate;

        if p_facade <= 0.0 || !p_facade.is_finite() {
            return ScoreBreakdown {
                dist_center_m: dist_center,
                base_cut_m: base_cut,
                max_cut_m: max_cut,
                w_atm,
                hard_eligible: true,
                ..ScoreBreakdown::default()
            };
        }

        let w_fov = 0.55 + 0.45 * dot_fwd.clamp(0.0, 1.0).powf(1.5);
        let w_period = period_lighting_factor(sky);
        let total_gc = desc.glass.total_area + desc.cladding.total_area;
        let sun_align = if total_gc > 1e-3 {
            let q_sun =
                desc.glass.quad_form(sky.sun_dir) + desc.cladding.quad_form(sky.sun_dir);
            (q_sun / total_gc).sqrt().clamp(0.0, 1.0)
        } else {
            0.0
        };
        let sun_gain = if sky.purple_sky > 0.5 || sky.sun_intensity < 0.5 {
            0.18
        } else {
            0.10
        };
        let w_sky_dir = 1.0 + sun_gain * sun_align;
        let w_light = w_period * w_sky_dir * w_atm;

        let w_back = 1.0 + self.cfg.backing_boost * desc.backing_proc_risk.clamp(0.0, 1.0);
        let w_eff = 0.15 + 0.85 * smoothstep(0.05, 0.60, desc.facade_m2_per_tri);
        let w_dist = 1.0 - smoothstep(base_cut, max_cut, dist_center);

        let score = p_facade * w_fov * w_light * w_back * w_eff * w_dist;
        let valid_score = score.is_finite() && score > 0.0;
        ScoreBreakdown {
            score: if valid_score { score } else { 0.0 },
            dist_center_m: dist_center,
            base_cut_m: base_cut,
            max_cut_m: max_cut,
            proj_glass_px2: pg,
            proj_cladding_px2: pc,
            w_fov,
            w_light,
            w_atm,
            w_back,
            w_eff,
            w_dist,
            hard_eligible: valid_score,
        }
    }
}

/// Static index of descriptors & optional sidecar extension ranges for one city page.
#[derive(Clone, Debug)]
pub struct PageIndex {
    pub page_id: u64,
    pub scene_version: u64,
    pub mode: Mode,
    pub descriptors: Box<[ChunkDescriptor]>,
    pub ext_ranges: Box<[Range<u32>]>,
}

/// Minimal read-only tile view for building descriptors & sidecar indices.
#[derive(Clone, Debug, PartialEq)]
pub struct RawTile {
    pub center: [f32; 3],
    pub radius: f32,
    pub reach: f32,
    pub range: Range<u32>,
}

/// Minimal read-only vertex view needed at mesh upload time.
#[derive(Clone, Copy, Debug)]
pub struct RawVertex {
    pub p: [f32; 3],
    pub paint_w: f32,
    pub part: f32,
}

impl RawVertex {
    #[inline]
    fn is_finite(self) -> bool {
        self.p[0].is_finite()
            && self.p[1].is_finite()
            && self.p[2].is_finite()
            && self.paint_w.is_finite()
            && self.part.is_finite()
    }
}

/// Output of `prepare_page`: strictly read-only on source `verts`, `indices`, and `tiles`.
#[derive(Clone, Debug)]
pub struct PagePlan {
    pub index: PageIndex,
    pub ext_indices: Vec<u32>,
    #[allow(dead_code)]
    pub sidecar_tile_count: usize,
}

/// Decision for a single visible parent tile in the main view.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum TileDecision {
    Skip,
    DrawBase,
    DrawExt,
}

/// Coalesced draw run emitted in exact `page.scenery` order.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct DrawRun {
    pub is_ext: bool,
    pub all_pure35: bool,
    pub range: Range<u32>,
}

#[inline]
fn tri_normal_area(p0: [f32; 3], p1: [f32; 3], p2: [f32; 3]) -> Option<([f32; 3], f32)> {
    let a = [p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]];
    let b = [p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]];
    let c = [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ];
    let len = vec3_len(c);
    if !(len > 1e-9 && len.is_finite()) {
        return None;
    }
    let inv = 1.0 / len;
    Some(([c[0] * inv, c[1] * inv, c[2] * inv], 0.5 * len))
}

#[inline]
fn cell_key(p: [f32; 3]) -> (i32, i32) {
    ((p[0] / 448.0).floor() as i32, (p[2] / 448.0).floor() as i32)
}

fn backing_area_by_cell(
    verts: &[RawVertex],
    indices: &[u32],
    tiles: &[RawTile],
) -> HashMap<(i32, i32), f32> {
    let mut map: HashMap<(i32, i32), f32> = HashMap::new();
    for t in tiles {
        if t.reach.is_finite() && t.reach < MAX_ELIGIBLE_BASE_REACH_M {
            continue;
        }
        let start = t.range.start as usize;
        let end = t.range.end as usize;
        if start >= end || end > indices.len() || (end - start) % 3 != 0 {
            continue;
        }
        for tri in indices[start..end].chunks_exact(3) {
            let (Some(&v0), Some(&v1), Some(&v2)) = (
                verts.get(tri[0] as usize),
                verts.get(tri[1] as usize),
                verts.get(tri[2] as usize),
            ) else {
                continue;
            };
            if !(v0.is_finite() && v1.is_finite() && v2.is_finite()) {
                continue;
            }
            let Some((n, area)) = tri_normal_area(v0.p, v1.p, v2.p) else {
                continue;
            };
            if classify_triangle_material([v0, v1, v2], n[1].abs())
                == MaterialClass::ProceduralBacking
            {
                *map.entry(cell_key(v0.p)).or_insert(0.0) += area;
            }
        }
    }
    map
}

/// Validates tile range monotonicity & non-overlap across a page before building descriptors.
fn validate_page_ranges(tiles: &[RawTile], indices_len: usize) -> bool {
    let mut last_end = 0u32;
    for t in tiles {
        if t.range.start < last_end
            || t.range.start > t.range.end
            || (t.range.end as usize) > indices_len
            || t.range.len() % 3 != 0
            || t.reach.is_nan()
            || t.reach <= 0.0
            || !t.radius.is_finite()
            || t.radius < 0.0
            || !t.center.iter().all(|v| v.is_finite())
        {
            return false;
        }
        last_end = t.range.end;
    }
    true
}

/// Builds immutable per-parent-tile descriptors and (for `Facade`/`FacadeFramed`/`FaultInvert`)
/// a separate sidecar index buffer without touching source `verts`, `indices`, or `tiles`.
pub fn prepare_page(
    page_id: u64,
    scene_version: u64,
    mode: Mode,
    verts: &[RawVertex],
    indices: &[u32],
    tiles: &[RawTile],
) -> PagePlan {
    if !mode.is_active() || tiles.is_empty() || !validate_page_ranges(tiles, indices.len()) {
        return PagePlan {
            index: PageIndex {
                page_id,
                scene_version,
                mode: if mode.is_active() && !tiles.is_empty() {
                    Mode::Off
                } else {
                    mode
                },
                descriptors: Box::new([]),
                ext_ranges: Box::new([]),
            },
            ext_indices: Vec::new(),
            sidecar_tile_count: 0,
        };
    }

    let cfg = mode.config();
    let backing = backing_area_by_cell(verts, indices, tiles);
    let include_frames = mode.include_frames_in_skin();
    let build_sidecar = mode.uses_sidecar();
    #[cfg(all(test, target_os = "macos"))]
    let fault_invert = mode == Mode::FaultInvert;
    #[cfg(not(all(test, target_os = "macos")))]
    let fault_invert = false;

    let mut descs = Vec::with_capacity(tiles.len());
    let mut ext_ranges = Vec::with_capacity(tiles.len());
    let mut ext_indices: Vec<u32> = Vec::new();
    let mut sidecar_tile_count = 0usize;
    let mut scratch_ext: Vec<u32> = Vec::new();
    let mut touched_cells: HashSet<(i32, i32)> = HashSet::new();

    for t in tiles {
        let start = t.range.start as usize;
        let end = t.range.end as usize;
        let is_finite_detail =
            t.reach.is_finite() && t.reach > 0.0 && t.reach < MAX_ELIGIBLE_BASE_REACH_M;

        if start == end || !is_finite_detail {
            descs.push(ChunkDescriptor::base_only(
                t.center,
                t.radius,
                t.reach,
                ((end - start) / 3) as u32,
            ));
            ext_ranges.push(0..0);
            continue;
        }

        let mut glass = NormalTensor::default();
        let mut cladding = NormalTensor::default();
        let mut frame = NormalTensor::default();
        let mut skin_total_area = 0.0f32;
        let mut all_valid = true;
        let total_tris = ((end - start) / 3) as u32;
        scratch_ext.clear();
        touched_cells.clear();

        for tri in indices[start..end].chunks_exact(3) {
            let (Some(&v0), Some(&v1), Some(&v2)) = (
                verts.get(tri[0] as usize),
                verts.get(tri[1] as usize),
                verts.get(tri[2] as usize),
            ) else {
                all_valid = false;
                break;
            };
            // Strictly distinguish malformed non-finite vertices from finite zero-area faces.
            if !(v0.is_finite() && v1.is_finite() && v2.is_finite()) {
                all_valid = false;
                break;
            }
            let (cls, normal_area) = if let Some((n, area)) = tri_normal_area(v0.p, v1.p, v2.p) {
                (
                    classify_triangle_material([v0, v1, v2], n[1].abs()),
                    Some((n, area)),
                )
            } else {
                (classify_triangle_material([v0, v1, v2], 0.0), None)
            };

            if let Some((n, area)) = normal_area {
                if matches!(cls, MaterialClass::Glass | MaterialClass::Cladding) {
                    skin_total_area += area;
                    touched_cells.insert(cell_key(v0.p));
                }
                if n[1].abs() < 0.58 {
                    match cls {
                        MaterialClass::Glass => glass.add_face(area, n),
                        MaterialClass::Cladding => cladding.add_face(area, n),
                        MaterialClass::Frame => frame.add_face(area, n),
                        MaterialClass::ProceduralBacking | MaterialClass::Other => {}
                    }
                }
            }

            if build_sidecar {
                let in_skin = match cls {
                    MaterialClass::Glass | MaterialClass::Cladding => true,
                    MaterialClass::Frame => include_frames,
                    MaterialClass::ProceduralBacking | MaterialClass::Other => false,
                };
                let pick = if fault_invert { !in_skin } else { in_skin };
                if pick {
                    scratch_ext.extend_from_slice(tri);
                }
            }
        }

        if !all_valid {
            let mut bad = ChunkDescriptor::base_only(t.center, t.radius, t.reach, 0);
            bad.valid = false;
            descs.push(bad);
            ext_ranges.push(0..0);
            continue;
        }

        // Lookup backing procedural wall risk across the exact 448 m cell(s) touched by this
        // tile's facade triangles (matching `Mesh::cluster` / `backing_area_by_cell` keys).
        let back_area = if touched_cells.is_empty() {
            backing.get(&cell_key(t.center)).copied().unwrap_or(0.0)
        } else {
            touched_cells
                .iter()
                .map(|c| backing.get(c).copied().unwrap_or(0.0))
                .fold(0.0f32, f32::max)
        };
        let backing_proc_risk = (back_area / 12_000.0).clamp(0.0, 1.0);

        let (layer, ext_range, ext_tri_count) = if build_sidecar {
            let qualifies = !scratch_ext.is_empty()
                && (fault_invert || skin_total_area >= cfg.min_sidecar_facade_area_m2);
            if qualifies {
                if let (Ok(ext_start), Ok(ext_end)) = (
                    u32::try_from(ext_indices.len()),
                    u32::try_from(ext_indices.len() + scratch_ext.len()),
                ) {
                    ext_indices.extend_from_slice(&scratch_ext);
                    sidecar_tile_count += 1;
                    (
                        TileLayer::SidecarFacade,
                        ext_start..ext_end,
                        (scratch_ext.len() / 3) as u32,
                    )
                } else {
                    (TileLayer::Base, 0..0, 0)
                }
            } else {
                (TileLayer::Base, 0..0, 0)
            }
        } else {
            (TileLayer::WholeChunk, 0..0, total_tris)
        };

        let facade_area = glass.total_area + cladding.total_area;
        let facade_m2_per_tri = facade_area / (ext_tri_count.max(1) as f32);

        descs.push(ChunkDescriptor {
            layer,
            center: t.center,
            radius: t.radius,
            base_reach: t.reach,
            ext_tri_count,
            glass,
            cladding,
            frame,
            backing_proc_risk,
            facade_m2_per_tri,
            valid: glass.is_valid() && cladding.is_valid() && frame.is_valid(),
        });
        ext_ranges.push(ext_range);
    }

    PagePlan {
        index: PageIndex {
            page_id,
            scene_version,
            mode,
            descriptors: descs.into_boxed_slice(),
            ext_ranges: ext_ranges.into_boxed_slice(),
        },
        ext_indices,
        sidecar_tile_count,
    }
}

/// Branch-trigger telemetry for verifying live activation and falsification controls.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct FrameTelemetry {
    pub total_checked: u64,
    pub accepted_base: u64,
    pub extended_by_importance: u64,
    pub extended_tris: u64,
    pub hysteresis_holds: u64,
    pub hard_cap_rejects: u64,
    pub rejected_beyond_base: u64,
    pub fallback_to_base: u64,
    pub state_switches: u64,
    pub discontinuity_resets: u64,
}

#[derive(Clone, Copy, Debug)]
struct TileState {
    retained: bool,
    last_switch_time_s: f32,
    last_seen_seq: u64,
}

#[derive(Clone, Copy, Debug)]
struct PrevFrame {
    eye_world: [f32; 3],
    forward: [f32; 3],
    focal_px_x: f32,
    focal_px_y: f32,
    viewport_px: [u32; 2],
    weather: f32,
    visibility_m: f32,
    sim_time_s: f32,
    regime_key: u32,
    scene_version: u64,
}

/// Per-renderer temporal Schmitt-trigger hysteresis tracker and policy evaluator.
pub struct HysteresisEvaluator<S: ImportanceScorer = ContinuousFacadeModel> {
    mode: Mode,
    cfg: ModelConfig,
    scorer: S,
    frame_seq: u64,
    prev: Option<PrevFrame>,
    continuous_frame: bool,
    pages: HashMap<u64, (u64, Vec<Option<TileState>>)>,
    telemetry: FrameTelemetry,
}

impl HysteresisEvaluator<ContinuousFacadeModel> {
    pub fn new(mode: Mode) -> Self {
        let cfg = mode.config();
        Self::with_scorer(mode, cfg, ContinuousFacadeModel::new(cfg))
    }
}

impl<S: ImportanceScorer> HysteresisEvaluator<S> {
    pub fn with_scorer(mode: Mode, cfg: ModelConfig, scorer: S) -> Self {
        Self {
            mode,
            cfg,
            scorer,
            frame_seq: 0,
            prev: None,
            continuous_frame: false,
            pages: HashMap::new(),
            telemetry: FrameTelemetry::default(),
        }
    }

    pub fn mode(&self) -> Mode {
        self.mode
    }

    #[allow(dead_code)]
    pub fn telemetry(&self) -> FrameTelemetry {
        self.telemetry
    }

    #[allow(dead_code)]
    pub fn reset_telemetry(&mut self) {
        self.telemetry = FrameTelemetry::default();
    }

    /// Explicitly drops cached temporal state for a dynamically edited/unloaded page.
    pub fn invalidate_page(&mut self, page_id: u64) {
        self.pages.remove(&page_id);
    }

    /// Starts a new main-view frame, classifying camera, lens, weather, and clock continuity.
    ///
    /// Preview, economy, and invalid frames ALWAYS clear history so returning to a settled
    /// view never inherits stale pre-preview state. Frozen-clock (`dt == 0`) frames only stay
    /// continuous if camera, lens, viewport, and sky inputs are unchanged; any FOV/zoom/pose
    /// edit while paused or on a static map immediately refreshes cleanly.
    pub fn begin_frame(&mut self, view: &ViewState, sky: &SkyLightingState) {
        self.frame_seq = self.frame_seq.wrapping_add(1);
        if !self.mode.is_active()
            || view.preview
            || view.economy
            || !view.is_valid()
            || !sky.is_valid()
        {
            if self.prev.is_some() || !self.pages.is_empty() {
                self.pages.clear();
                self.prev = None;
                self.telemetry.discontinuity_resets += 1;
            }
            self.continuous_frame = false;
            return;
        }

        let regime_key = sky.regime_key();
        let eff_vis = sky.visibility_m.max(view.visibility_m);
        let is_continuous = self.prev.is_some_and(|p| {
            let jump = vec3_len([
                view.eye_world[0] - p.eye_world[0],
                view.eye_world[1] - p.eye_world[1],
                view.eye_world[2] - p.eye_world[2],
            ]);
            let fwd_dot = vec3_dot(view.forward, p.forward);
            let dt = view.sim_time_s - p.sim_time_s;
            let fx_ratio = (view.focal_px_x / p.focal_px_x - 1.0).abs();
            let fy_ratio = (view.focal_px_y / p.focal_px_y - 1.0).abs();
            let weather_diff = (sky.weather - p.weather).abs();
            let vis_diff = (eff_vis - p.visibility_m).abs();
            let same_meta = p.regime_key == regime_key
                && p.scene_version == view.scene_version
                && p.viewport_px == view.viewport_px;
            if !same_meta {
                return false;
            }
            if dt == 0.0 {
                // Frozen clock: continuous ONLY if pose, lens, and weather are identical
                // (preserves pause/stereo stability; immediately refreshes on static zoom/pan).
                jump <= 1e-3
                    && fwd_dot >= 0.99995
                    && fx_ratio <= 1e-3
                    && fy_ratio <= 1e-3
                    && weather_diff <= 1e-3
                    && vis_diff <= 1e-2
            } else {
                dt > 0.0
                    && dt <= 0.5
                    && jump <= self.cfg.max_continuous_jump_m
                    && fwd_dot >= self.cfg.min_continuous_fwd_dot
                    && fx_ratio <= 0.05
                    && fy_ratio <= 0.05
                    && weather_diff <= 0.10
                    && vis_diff <= 200.0
            }
        });

        if !is_continuous && self.prev.is_some() {
            self.pages.clear();
            self.telemetry.discontinuity_resets += 1;
        }
        self.continuous_frame = is_continuous;
        self.prev = Some(PrevFrame {
            eye_world: view.eye_world,
            forward: view.forward,
            focal_px_x: view.focal_px_x,
            focal_px_y: view.focal_px_y,
            viewport_px: view.viewport_px,
            weather: sky.weather,
            visibility_m: eff_vis,
            sim_time_s: view.sim_time_s,
            regime_key,
            scene_version: view.scene_version,
        });
    }

    /// Decides how parent tile `tile_idx` on `page` should be submitted in the main view.
    /// `base_near` MUST be computed on the untouched parent `Tile` (`near_enough(parent, detail_range)`).
    pub fn decide_tile(
        &mut self,
        page: &PageIndex,
        tile_idx: usize,
        base_near: bool,
        view: &ViewState,
        sky: &SkyLightingState,
    ) -> TileDecision {
        self.telemetry.total_checked += 1;

        let base_decision = if base_near {
            TileDecision::DrawBase
        } else {
            TileDecision::Skip
        };

        // 1. Preserve Off, map drag preview, economy mode, strict version match, and fail-closed validation.
        if !self.mode.is_active()
            || view.preview
            || view.economy
            || !view.is_valid()
            || !sky.is_valid()
            || !self.cfg.is_valid()
            || page.mode != self.mode
            || page.scene_version != view.scene_version
            || tile_idx >= page.descriptors.len()
            || page.descriptors.len() != page.ext_ranges.len()
        {
            self.telemetry.fallback_to_base += 1;
            if base_near {
                self.telemetry.accepted_base += 1;
            }
            return base_decision;
        }

        let desc = &page.descriptors[tile_idx];
        if !desc.valid {
            self.telemetry.fallback_to_base += 1;
            if base_near {
                self.telemetry.accepted_base += 1;
            }
            return base_decision;
        }

        // Mac test-only falsification control: drop finite-reach tiles within base reach and
        // emit minor clutter sidecar beyond base reach (zero mutation of parent indices).
        #[cfg(all(test, target_os = "macos"))]
        if self.mode == Mode::FaultInvert {
            return if desc.layer == TileLayer::SidecarFacade {
                if base_near {
                    TileDecision::Skip
                } else if !page.ext_ranges[tile_idx].is_empty() {
                    TileDecision::DrawExt
                } else {
                    TileDecision::Skip
                }
            } else {
                base_decision
            };
        }

        // 2. Base shells, roads, roofs, and every tile within original parent `base_reach` ALWAYS
        //    draw their untouched parent range from original `page.i` in exact Dev 259 order.
        if base_near {
            self.telemetry.accepted_base += 1;
            self.record_within_base(
                page.page_id,
                page.scene_version,
                page.descriptors.len(),
                tile_idx,
                view.sim_time_s,
            );
            return TileDecision::DrawBase;
        }

        // 3. Non-extensible tiles stay strictly at base reach.
        if !desc.is_extensible() {
            self.telemetry.rejected_beyond_base += 1;
            return TileDecision::Skip;
        }

        // 4. Score using the pluggable continuous model.
        let breakdown = self.scorer.score(desc, view, sky);

        // 5. HARD CAP GATE BEFORE DWELL: if outside distance envelope, weather visibility cap,
        //    fog cutoff, or behind camera, immediately clear slot and reject (dwell NEVER overrides).
        if !breakdown.hard_eligible || breakdown.score <= 0.0 {
            if let Some((_, slots)) = self.pages.get_mut(&page.page_id) {
                if let Some(slot) = slots.get_mut(tile_idx) {
                    if slot.is_some_and(|s| s.retained) {
                        self.telemetry.state_switches += 1;
                    }
                    *slot = None;
                }
            }
            self.telemetry.hard_cap_rejects += 1;
            self.telemetry.rejected_beyond_base += 1;
            return TileDecision::Skip;
        }

        // 6. Schmitt-trigger hysteresis with offscreen-excursion & scene-version reset.
        let entry = self
            .pages
            .entry(page.page_id)
            .or_insert_with(|| (page.scene_version, vec![None; page.descriptors.len()]));
        if entry.0 != page.scene_version || entry.1.len() != page.descriptors.len() {
            entry.0 = page.scene_version;
            entry.1.clear();
            entry.1.resize(page.descriptors.len(), None);
        }

        let slot = &mut entry.1[tile_idx];
        let tau_mid = self.cfg.tau_mid();
        let next_retained = match *slot {
            Some(prev)
                if self.continuous_frame
                    && self.frame_seq.saturating_sub(prev.last_seen_seq) <= 2 =>
            {
                let dt_since_switch = view.sim_time_s - prev.last_switch_time_s;
                let can_flip = dt_since_switch >= self.cfg.dwell_s;
                if prev.retained {
                    if breakdown.score <= self.cfg.tau_off && can_flip {
                        self.telemetry.state_switches += 1;
                        *slot = Some(TileState {
                            retained: false,
                            last_switch_time_s: view.sim_time_s,
                            last_seen_seq: self.frame_seq,
                        });
                        false
                    } else {
                        if breakdown.score < self.cfg.tau_on {
                            self.telemetry.hysteresis_holds += 1;
                        }
                        *slot = Some(TileState {
                            retained: true,
                            last_switch_time_s: prev.last_switch_time_s,
                            last_seen_seq: self.frame_seq,
                        });
                        true
                    }
                } else if breakdown.score >= self.cfg.tau_on && can_flip {
                    self.telemetry.state_switches += 1;
                    *slot = Some(TileState {
                        retained: true,
                        last_switch_time_s: view.sim_time_s,
                        last_seen_seq: self.frame_seq,
                    });
                    true
                } else {
                    *slot = Some(TileState {
                        retained: false,
                        last_switch_time_s: prev.last_switch_time_s,
                        last_seen_seq: self.frame_seq,
                    });
                    false
                }
            }
            _ => {
                let init = breakdown.score >= tau_mid;
                *slot = Some(TileState {
                    retained: init,
                    last_switch_time_s: view.sim_time_s,
                    last_seen_seq: self.frame_seq,
                });
                init
            }
        };

        // Mac test-only null control: compute full score & hysteresis, then force exact base Skip.
        #[cfg(all(test, target_os = "macos"))]
        if self.mode == Mode::Null {
            self.telemetry.fallback_to_base += 1;
            return TileDecision::Skip;
        }

        if !next_retained {
            self.telemetry.rejected_beyond_base += 1;
            return TileDecision::Skip;
        }

        match desc.layer {
            TileLayer::WholeChunk => {
                self.telemetry.extended_by_importance += 1;
                self.telemetry.extended_tris += u64::from(desc.ext_tri_count);
                TileDecision::DrawBase
            }
            TileLayer::SidecarFacade => {
                if !page.ext_ranges[tile_idx].is_empty() {
                    self.telemetry.extended_by_importance += 1;
                    self.telemetry.extended_tris += u64::from(desc.ext_tri_count);
                    TileDecision::DrawExt
                } else {
                    self.telemetry.rejected_beyond_base += 1;
                    TileDecision::Skip
                }
            }
            TileLayer::Base => TileDecision::Skip,
        }
    }

    /// Emits coalesced draw runs in exact `page.scenery` order, preserving exact Dev 259
    /// `mixsets::runs` / `runs` coalescing for base tiles and interleaving sidecar runs
    /// only where extended tiles are accepted.
    #[allow(clippy::too_many_arguments)]
    pub fn emit_page_runs<T>(
        &mut self,
        page: &PageIndex,
        tiles: &[T],
        pure35: &[bool],
        view: &ViewState,
        sky: &SkyLightingState,
        mut tile_range: impl FnMut(&T) -> Range<u32>,
        mut in_view: impl FnMut(&T) -> bool,
        mut near_enough: impl FnMut(&T) -> bool,
        mut emit: impl FnMut(DrawRun),
    ) {
        let mut pending: Option<DrawRun> = None;
        for (idx, tile) in tiles.iter().enumerate() {
            if !in_view(tile) {
                continue;
            }
            let base_near = near_enough(tile);
            let decision = self.decide_tile(page, idx, base_near, view, sky);
            let (is_ext, range) = match decision {
                TileDecision::Skip => continue,
                TileDecision::DrawBase => (false, tile_range(tile)),
                TileDecision::DrawExt => (true, page.ext_ranges[idx].clone()),
            };
            if range.is_empty() {
                continue;
            }
            let tile_pure = pure35.get(idx).copied().unwrap_or(false);
            if let Some(prev) = &mut pending {
                if prev.is_ext == is_ext && prev.range.end == range.start {
                    prev.range.end = range.end;
                    prev.all_pure35 &= tile_pure;
                    continue;
                }
            }
            if let Some(done) = pending.replace(DrawRun {
                is_ext,
                all_pure35: tile_pure,
                range,
            }) {
                emit(done);
            }
        }
        if let Some(done) = pending {
            emit(done);
        }
    }

    fn record_within_base(
        &mut self,
        page_id: u64,
        scene_version: u64,
        len: usize,
        tile_idx: usize,
        sim_time_s: f32,
    ) {
        let entry = self
            .pages
            .entry(page_id)
            .or_insert_with(|| (scene_version, vec![None; len]));
        if entry.0 != scene_version || entry.1.len() != len {
            entry.0 = scene_version;
            entry.1.clear();
            entry.1.resize(len, None);
        }
        let prev_time = entry.1[tile_idx]
            .filter(|s| s.retained)
            .map_or(sim_time_s, |s| s.last_switch_time_s);
        entry.1[tile_idx] = Some(TileState {
            retained: true,
            last_switch_time_s: prev_time,
            last_seen_seq: self.frame_seq,
        });
    }
}

#[inline]
fn smoothstep(edge0: f32, edge1: f32, x: f32) -> f32 {
    if !(edge1 > edge0) {
        return if x >= edge1 { 1.0 } else { 0.0 };
    }
    let t = ((x - edge0) / (edge1 - edge0)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

#[inline]
fn vec3_dot(a: [f32; 3], b: [f32; 3]) -> f32 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

#[inline]
fn vec3_len_sq(a: [f32; 3]) -> f32 {
    vec3_dot(a, a)
}

#[inline]
fn vec3_len(a: [f32; 3]) -> f32 {
    vec3_len_sq(a).sqrt()
}

#[inline]
fn vec3_normalize(a: [f32; 3]) -> Option<[f32; 3]> {
    let l = vec3_len(a);
    if l.is_finite() && l > 1e-6 {
        Some([a[0] / l, a[1] / l, a[2] / l])
    } else {
        None
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn perspective_look_at_rh(
        vfov_deg: f32,
        aspect: f32,
        eye: [f32; 3],
        target: [f32; 3],
    ) -> [f32; 16] {
        let f =
            vec3_normalize([target[0] - eye[0], target[1] - eye[1], target[2] - eye[2]]).unwrap();
        let up = [0.0, 1.0, 0.0];
        let s = vec3_normalize([
            f[1] * up[2] - f[2] * up[1],
            f[2] * up[0] - f[0] * up[2],
            f[0] * up[1] - f[1] * up[0],
        ])
        .unwrap();
        let u = [
            s[1] * f[2] - s[2] * f[1],
            s[2] * f[0] - s[0] * f[2],
            s[0] * f[1] - s[1] * f[0],
        ];
        let cot = 1.0 / (0.5 * vfov_deg.to_radians()).tan();
        let sx = cot / aspect;
        let sy = cot;
        let r0 = [sx * s[0], sx * s[1], sx * s[2], -sx * vec3_dot(s, eye)];
        let r1 = [sy * u[0], sy * u[1], sy * u[2], -sy * vec3_dot(u, eye)];
        let r2 = [0.0, 0.0, 0.0, 0.55];
        let r3 = [f[0], f[1], f[2], -vec3_dot(f, eye)];
        [
            r0[0], r1[0], r2[0], r3[0],
            r0[1], r1[1], r2[1], r3[1],
            r0[2], r1[2], r2[2], r3[2],
            r0[3], r1[3], r2[3], r3[3],
        ]
    }

    fn make_facade_quad(
        verts: &mut Vec<RawVertex>,
        indices: &mut Vec<u32>,
        center: [f32; 3],
        w: f32,
        h: f32,
        facing_x: bool,
        paint_w: f32,
    ) {
        let base = verts.len() as u32;
        let hw = 0.5 * w;
        let hh = 0.5 * h;
        let pts = if facing_x {
            [
                [center[0], center[1] - hh, center[2] - hw],
                [center[0], center[1] - hh, center[2] + hw],
                [center[0], center[1] + hh, center[2] + hw],
                [center[0], center[1] + hh, center[2] - hw],
            ]
        } else {
            [
                [center[0] - hw, center[1] - hh, center[2]],
                [center[0] + hw, center[1] - hh, center[2]],
                [center[0] + hw, center[1] + hh, center[2]],
                [center[0] - hw, center[1] + hh, center[2]],
            ]
        };
        for p in pts {
            verts.push(RawVertex {
                p,
                paint_w,
                part: CITY_PART,
            });
        }
        indices.extend_from_slice(&[base, base + 1, base + 2, base, base + 2, base + 3]);
    }

    fn sunset_sky() -> SkyLightingState {
        SkyLightingState::new([-0.285, -0.038128457, -1.0], 0.0, 1.0, 0.0, 0.0)
    }
    fn day_sky() -> SkyLightingState {
        SkyLightingState::new([0.63, 0.92, 0.42], 1.0, 0.0, 0.0, 0.0)
    }
    fn dusk_sky() -> SkyLightingState {
        SkyLightingState::new([-0.46, 0.162, -1.0], 0.24, 0.0, 0.0, 0.0)
    }
    fn night_sky() -> SkyLightingState {
        SkyLightingState::new([-0.46, 0.162, -1.0], 0.0, 0.0, 0.0, 0.0)
    }

    #[test]
    fn mutual_exclusion_disables_a5_when_a1_is_active() {
        assert_eq!(resolve_mode_from_vars(Some("facade"), None, None), (Mode::Facade, false, false));
        assert_eq!(resolve_mode_from_vars(Some("facade"), Some("0"), Some("off")), (Mode::Facade, false, false));
        assert_eq!(resolve_mode_from_vars(Some("facade"), Some("glass"), None), (Mode::Off, true, false));
        assert_eq!(resolve_mode_from_vars(Some("chunk"), Some("base"), None), (Mode::Off, true, false));
        assert_eq!(resolve_mode_from_vars(Some("chunk"), None, Some("1")), (Mode::Off, true, false));
        assert_eq!(resolve_mode_from_vars(Some("bogus"), None, None), (Mode::Off, false, true));
        assert_eq!(resolve_mode_from_vars(None, Some("glass"), None), (Mode::Off, false, false));
    }

    #[test]
    fn at_probe_regressions_frozen_fov_preview_return_hard_cap_version_and_invalid_inputs() {
        let sun = sunset_sky();
        let dim = [1426, 1004];
        let asp = dim[0] as f32 / dim[1] as f32;
        let mut glass = NormalTensor::default();
        glass.add_face(14_400.0, [1.0, 0.0, 0.0]);
        let mut d = ChunkDescriptor::base_only([3000.0, 80.0, 0.0], 85.0, 2500.0, 2);
        d.layer = TileLayer::WholeChunk;
        d.glass = glass;
        d.facade_m2_per_tri = 7200.0;
        let idx = PageIndex {
            mode: Mode::Chunk,
            scene_version: 1,
            page_id: 1,
            descriptors: vec![d].into_boxed_slice(),
            ext_ranges: vec![0..0].into_boxed_slice(),
        };
        let camera = |x: f32, deg: f32, t: f32, ver: u64| {
            let eye = [x, 80.0, 0.0];
            let vp = perspective_look_at_rh(deg, asp, eye, d.center);
            ViewState::from_vp(vp, eye, dim, 0.0, 1.0, false, false, t, ver)
        };
        let single = |v: &ViewState, sky: &SkyLightingState, page: &PageIndex| {
            let mut eval = HysteresisEvaluator::new(Mode::Chunk);
            eval.begin_frame(v, sky);
            eval.decide_tile(page, 0, false, v, sky)
        };

        // 1. AT probe: Frozen t=1.0, FOV 21 -> 60 MUST immediately refresh & drop (0/100 retained)!
        let va = camera(0.0, 21.0, 1.0, 1);
        let vb = camera(0.0, 60.0, 1.0, 1);
        assert_eq!(single(&va, &sun, &idx), TileDecision::DrawBase);
        assert_eq!(single(&vb, &sun, &idx), TileDecision::Skip);
        let mut e = HysteresisEvaluator::new(Mode::Chunk);
        e.begin_frame(&va, &sun);
        assert_eq!(e.decide_tile(&idx, 0, false, &va, &sun), TileDecision::DrawBase);
        let mut open = 0u32;
        for _ in 0..100 {
            e.begin_frame(&vb, &sun);
            if e.decide_tile(&idx, 0, false, &vb, &sun) != TileDecision::Skip {
                open += 1;
            }
        }
        assert_eq!(open, 0, "frozen-t FOV 21->60 must refresh immediately");

        // 2. AT probe: Frozen t=1.0, one preview frame then settled wide FOV MUST NOT retain old 21 deg!
        let mut ep = HysteresisEvaluator::new(Mode::Chunk);
        ep.begin_frame(&va, &sun);
        assert_eq!(ep.decide_tile(&idx, 0, false, &va, &sun), TileDecision::DrawBase);
        let mut drag = vb;
        drag.preview = true;
        ep.begin_frame(&drag, &sun);
        assert_eq!(ep.decide_tile(&idx, 0, false, &drag, &sun), TileDecision::Skip);
        ep.begin_frame(&vb, &sun);
        assert_eq!(
            ep.decide_tile(&idx, 0, false, &vb, &sun),
            TileDecision::Skip,
            "preview->settled transition must drop stale pre-preview history"
        );

        // 3. AT probe: Stale page v1 under view v2 MUST NOT be extended!
        let mut v2 = va;
        v2.scene_version = 2;
        assert_eq!(single(&v2, &sun, &idx), TileDecision::Skip, "stale page v1 must fail closed under v2");

        // 4. AT probe: NaN sun & NaN VP translation MUST fail validation & reject!
        let nan_sun = SkyLightingState::new([f32::NAN, 0.0, 0.0], 0.0, 1.0, 0.0, 0.0);
        assert!(!nan_sun.is_valid());
        assert_eq!(single(&va, &nan_sun, &idx), TileDecision::Skip);
        let mut bad_vp = perspective_look_at_rh(21.0, asp, va.eye_world, d.center);
        bad_vp[12] = f32::NAN;
        let bad_v = ViewState::from_vp(bad_vp, va.eye_world, dim, 0.0, 1.0, false, false, 1.0, 1);
        assert!(!bad_v.is_valid());
        assert_eq!(single(&bad_v, &sun, &idx), TileDecision::Skip);

        // 5. AT probe: Hard envelope cap (4410 m) MUST NOT be crossed even within 0.35s dwell!
        let mut big_idx = idx.clone();
        big_idx.descriptors[0].glass = NormalTensor::default();
        big_idx.descriptors[0].glass.add_face(450_000.0, [1.0, 0.0, 0.0]);
        big_idx.descriptors[0].ext_tri_count = 1000;
        big_idx.descriptors[0].facade_m2_per_tri = 450.0;
        big_idx.descriptors[0].radius = 285.0; // cap = 2500*1.65 + 285 = 4410.0 m
        let mut e_cap = HysteresisEvaluator::new(Mode::Chunk);
        for j in 0..6 {
            let dist = 4335.0 + 16.0 * j as f32;
            let v = camera(3000.0 - dist, 10.0, j as f32 * 0.065, 1);
            e_cap.begin_frame(&v, &sun);
            let dec = e_cap.decide_tile(&big_idx, 0, false, &v, &sun);
            if dist >= 4410.0 {
                assert_eq!(dec, TileDecision::Skip, "hard cap 4410 m breached at d={dist}");
            }
        }

        // 6. AT probe: Aspect-ratio invariance & off-axis shear invariance!
        let eye = [0.0, 80.0, 0.0];
        let vp0 = perspective_look_at_rh(60.0, asp, eye, d.center);
        let mut offset = vp0;
        for c in 0..4 {
            offset[c * 4] += 0.50 * vp0[c * 4 + 3];
        }
        let shifted = ViewState::from_vp(offset, eye, dim, 0.0, 1.0, false, false, 1.0, 1);
        assert!((shifted.focal_px_x / vb.focal_px_x - 1.0).abs() < 1e-4, "off-axis shear leaked into focal_px_x");

        let wide_dim = [dim[0] * 2, dim[1]];
        let vpw = perspective_look_at_rh(60.0, 2.0 * asp, eye, d.center);
        let wide = ViewState::from_vp(vpw, eye, wide_dim, 0.0, 1.0, false, false, 1.0, 1);
        assert!(
            (wide.ref_px2_per_sr() / vb.ref_px2_per_sr() - 1.0).abs() < 1e-4,
            "doubling width at fixed height+vfov changed ref_px2_per_sr"
        );

        // 7. AT probe: Malformed NaN vertex MUST invalidate tile & produce zero sidecar!
        let mixed = vec![
            RawVertex { p: [3000., 20., -60.], paint_w: 32., part: 3.5 },
            RawVertex { p: [3000., 140., -60.], paint_w: 32., part: 3.5 },
            RawVertex { p: [3000., 140., 60.], paint_w: 32., part: 3.5 },
            RawVertex { p: [3000., 20., 60.], paint_w: 32., part: 3.5 },
            RawVertex { p: [3000., 20., f32::NAN], paint_w: 0., part: 3.5 },
        ];
        let ix = vec![0, 1, 2, 0, 2, 3, 4, 1, 0];
        let tile = RawTile { center: d.center, radius: 85., reach: 2500., range: 0..9 };
        let bad_chunk = prepare_page(2, 1, Mode::Chunk, &mixed, &ix, std::slice::from_ref(&tile));
        assert!(!bad_chunk.index.descriptors[0].valid);
        assert_eq!(single(&va, &sun, &bad_chunk.index), TileDecision::Skip);
        let bad_facade = prepare_page(2, 1, Mode::Facade, &mixed, &ix, std::slice::from_ref(&tile));
        assert!(!bad_facade.index.descriptors[0].valid);
        assert_eq!(bad_facade.sidecar_tile_count, 0);
        assert!(bad_facade.ext_indices.is_empty());
    }

    #[test]
    fn normal_tensor_is_rotation_invariant_and_bounds_projected_area() {
        let mut t = NormalTensor::default();
        t.add_face(100.0, [1.0, 0.0, 0.0]);
        assert!((t.projected_area([1.0, 0.0, 0.0]) - 100.0).abs() < 1e-4);
        assert!((t.projected_area([-1.0, 0.0, 0.0]) - 100.0).abs() < 1e-4);
        assert!(t.projected_area([0.0, 1.0, 0.0]) < 1e-5);
        assert!((t.projected_area([0.6, 0.0, 0.8]) - 60.0).abs() < 1e-4);

        let mut box_t = NormalTensor::default();
        for n in [[1., 0., 0.], [-1., 0., 0.], [0., 0., 1.], [0., 0., -1.]] {
            box_t.add_face(100.0, n);
        }
        let ref_a = box_t.projected_area([1.0, 0.0, 0.0]);
        for deg in (0..360).step_by(15) {
            let rad = (deg as f32).to_radians();
            let dir = [rad.cos(), 0.0, rad.sin()];
            let a = box_t.projected_area(dir);
            assert!((a - ref_a).abs() < 1e-3);
            let exact = 200.0 * rad.cos().abs() + 200.0 * rad.sin().abs();
            let ratio = a / exact;
            assert!((0.999..=1.415).contains(&ratio), "azimuth {deg}: ratio={ratio}");
        }
    }

    #[test]
    fn sidecar_leaves_parent_indices_and_tiles_untouched_and_matches_base_fallback() {
        let mut verts = Vec::new();
        let mut indices = Vec::new();
        make_facade_quad(&mut verts, &mut indices, [100.0, 30.0, 0.0], 50.0, 40.0, true, 32.25);
        make_facade_quad(&mut verts, &mut indices, [100.0, 20.0, 0.0], 50.0, 40.0, true, 0.0);
        let t0 = RawTile { center: [100.0, 25.0, 0.0], radius: 60.0, reach: f32::INFINITY, range: 0..12 };

        let s1 = indices.len() as u32;
        make_facade_quad(&mut verts, &mut indices, [3000.0, 50.0, 0.0], 160.0, 80.0, true, 32.25);
        make_facade_quad(&mut verts, &mut indices, [3000.0, 50.0, 50.0], 160.0, 80.0, true, 39.0);
        make_facade_quad(&mut verts, &mut indices, [3000.0, 50.0, 25.0], 8.0, 80.0, true, 33.0);
        for i in 0..8 {
            make_facade_quad(&mut verts, &mut indices, [3000.0, 22.0, i as f32 * 5.0], 1.0, 1.0, true, 0.0);
        }
        let t1 = RawTile { center: [3000.0, 40.0, 25.0], radius: 90.0, reach: 2500.0, range: s1..indices.len() as u32 };

        let s2 = indices.len() as u32;
        make_facade_quad(&mut verts, &mut indices, [200.0, 20.0, 0.0], 20.0, 20.0, true, 0.0);
        let t2 = RawTile { center: [200.0, 20.0, 0.0], radius: 30.0, reach: f32::INFINITY, range: s2..indices.len() as u32 };

        let tiles = [t0, t1, t2];
        let pure35 = [false, true, true];
        let plan_f = prepare_page(1, 1, Mode::Facade, &verts, &indices, &tiles);
        assert_eq!(plan_f.sidecar_tile_count, 1);
        assert_eq!(plan_f.index.ext_ranges[1], 0..12);

        let plan_fr = prepare_page(2, 1, Mode::FacadeFramed, &verts, &indices, &tiles);
        assert_eq!(plan_fr.index.ext_ranges[1], 0..18);

        let vp = perspective_look_at_rh(39.0, 1.42, [0.0, 150.0, 0.0], [3000.0, 50.0, 0.0]);
        let sky = sunset_sky();

        let mut eval = HysteresisEvaluator::new(Mode::Facade);
        let v_ok = ViewState::from_vp(vp, [0.0, 150.0, 0.0], [1426, 1004], 0.0, 1.0, false, false, 1.0, 1);
        eval.begin_frame(&v_ok, &sky);
        let mut runs_near = Vec::new();
        eval.emit_page_runs(
            &plan_f.index, &tiles, &pure35, &v_ok, &sky,
            |t| t.range.clone(), |_| true, |_| true,
            |r| runs_near.push(r),
        );
        assert_eq!(runs_near, vec![DrawRun { is_ext: false, all_pure35: false, range: 0..indices.len() as u32 }]);

        let mut runs_mixed = Vec::new();
        eval.emit_page_runs(
            &plan_f.index, &tiles, &pure35, &v_ok, &sky,
            |t| t.range.clone(), |_| true, |t| t.reach.is_infinite(),
            |r| runs_mixed.push(r),
        );
        assert_eq!(
            runs_mixed,
            vec![
                DrawRun { is_ext: false, all_pure35: false, range: tiles[0].range.clone() },
                DrawRun { is_ext: true, all_pure35: true, range: 0..12 },
                DrawRun { is_ext: false, all_pure35: true, range: tiles[2].range.clone() },
            ]
        );
    }

    #[test]
    fn schmitt_trigger_prevents_chatter_and_no_hysteresis_control_is_detectable() {
        struct OscScorer;
        impl ImportanceScorer for OscScorer {
            fn score(&self, _d: &ChunkDescriptor, v: &ViewState, _s: &SkyLightingState) -> ScoreBreakdown {
                let mid = Mode::Chunk.config().tau_mid();
                let sc = mid + 0.12 * mid * (v.sim_time_s * 6.28318).sin();
                ScoreBreakdown { score: sc, hard_eligible: true, ..Default::default() }
            }
        }
        let mut verts = Vec::new();
        let mut indices = Vec::new();
        make_facade_quad(&mut verts, &mut indices, [3000.0, 50.0, 0.0], 100.0, 60.0, true, 32.0);
        let tile = RawTile { center: [3000.0, 50.0, 0.0], radius: 80.0, reach: 2500.0, range: 0..6 };
        let plan = prepare_page(1, 1, Mode::Chunk, &verts, &indices, std::slice::from_ref(&tile));
        let sky = sunset_sky();

        let count_bool_flips = |cfg: ModelConfig| -> u32 {
            let mut eval = HysteresisEvaluator::with_scorer(Mode::Chunk, cfg, OscScorer);
            let mut last: Option<bool> = None;
            let mut flips = 0u32;
            for step in 0..100 {
                let t = step as f32 * 0.05;
                let vp = perspective_look_at_rh(39.0, 1.42, [0.0, 150.0, 0.0], [3000.0, 50.0, 0.0]);
                let v = ViewState::from_vp(vp, [0.0, 150.0, 0.0], [1426, 1004], 0.0, 1.0, false, false, t, 1);
                eval.begin_frame(&v, &sky);
                let cur = eval.decide_tile(&plan.index, 0, false, &v, &sky) != TileDecision::Skip;
                if let Some(prev) = last {
                    if cur != prev { flips += 1; }
                }
                last = Some(cur);
            }
            flips
        };

        assert_eq!(count_bool_flips(Mode::Chunk.config()), 0, "with hysteresis: zero chatter");
        // Falsification: disabling deadband + dwell MUST be caught by the same boolean-stream audit!
        let mut no_hyst = Mode::Chunk.config();
        let mid = no_hyst.tau_mid();
        no_hyst.tau_on = mid;
        no_hyst.tau_off = mid;
        no_hyst.dwell_s = 0.0;
        assert!(count_bool_flips(no_hyst) >= 8, "disabling hysteresis must trigger observable chatter");
    }

    #[test]
    fn period_lighting_peaks_in_twilight_and_attenuates_in_fog() {
        let w_day = period_lighting_factor(&day_sky());
        let w_dusk = period_lighting_factor(&dusk_sky());
        let w_sunset = period_lighting_factor(&sunset_sky());
        let w_night = period_lighting_factor(&night_sky());
        assert!(w_sunset > w_dusk && w_dusk > w_day);
        assert!(w_sunset > w_night && w_night > w_day);

        let clear = atmospheric_transmittance(3000.0, 300.0, 60.0, 0.0, 0.0);
        let misty = atmospheric_transmittance(3000.0, 300.0, 60.0, 1.2, 0.0);
        let fogged = atmospheric_transmittance(3000.0, 300.0, 60.0, 1.5, 1200.0);
        assert!(clear > 0.7 && misty < clear * 0.6 && fogged == 0.0);
    }

    #[cfg(target_os = "macos")]
    #[test]
    fn null_and_fault_invert_controls_are_detectable_without_mutating_base() {
        let mut verts = Vec::new();
        let mut indices = Vec::new();
        make_facade_quad(&mut verts, &mut indices, [3000.0, 50.0, 0.0], 100.0, 60.0, true, 32.0);
        for i in 0..8 {
            make_facade_quad(&mut verts, &mut indices, [3000.0, 22.0, i as f32 * 4.0], 1.0, 1.0, true, 0.0);
        }
        let tile = RawTile { center: [3000.0, 40.0, 10.0], radius: 90.0, reach: 2500.0, range: 0..indices.len() as u32 };
        let vp = perspective_look_at_rh(39.0, 1.42, [0.0, 150.0, 0.0], [3000.0, 50.0, 0.0]);
        let v = ViewState::from_vp(vp, [0.0, 150.0, 0.0], [1426, 1004], 0.0, 1.0, false, false, 1.0, 1);
        let sky = sunset_sky();

        let plan_n = prepare_page(1, 1, Mode::Null, &verts, &indices, std::slice::from_ref(&tile));
        assert!(plan_n.ext_indices.is_empty());
        let mut ev_n = HysteresisEvaluator::new(Mode::Null);
        ev_n.begin_frame(&v, &sky);
        assert_eq!(ev_n.decide_tile(&plan_n.index, 0, false, &v, &sky), TileDecision::Skip);
        assert_eq!(ev_n.decide_tile(&plan_n.index, 0, true, &v, &sky), TileDecision::DrawBase);

        let plan_f = prepare_page(2, 1, Mode::FaultInvert, &verts, &indices, std::slice::from_ref(&tile));
        assert_eq!(plan_f.ext_indices.len(), 8 * 6);
        let mut ev_f = HysteresisEvaluator::new(Mode::FaultInvert);
        ev_f.begin_frame(&v, &sky);
        assert_eq!(ev_f.decide_tile(&plan_f.index, 0, true, &v, &sky), TileDecision::Skip);
        assert_eq!(ev_f.decide_tile(&plan_f.index, 0, false, &v, &sky), TileDecision::DrawExt);
    }
}
