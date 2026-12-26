//! Pluggable continuous facade/chunk importance model for SkyArc Dev (Arc07-261 A5 · R9).
//!
//! Pure `std` Rust (zero external crates, zero GPU, zero image/pixel inputs).
//!
//! R9 upgrades (preserving R1–R8 frozen; closes AT8 collinear T-junction counterexample):
//! 1. Collinear sub-segment seam verification (`build_seam_components` Pass 2): after Pass 1's
//!    exact 1 mm undirected edge union, runs a pair-local 3D AABB sweep-line exclusively across
//!    same-reach overlapping tile-seam slivers and verifies exact `f64` collinearity
//!    (`|u_a × u_b| <= 1e-3`, all 4 endpoint-to-line distances `<= 0.5 mm`) and positive 1D
//!    segment overlap (`>= 1 cm`). Restores T-junction / subdivided shared edges (AT8 60 m edge
//!    split at midpoint y=30 m -> B's 3 tris fully preserved) and real frozen Arc07 collinear
//!    T-junctions while strictly rejecting `>= 1 mm` / `10 cm` gaps, single-corner grazes,
//!    and foreign-reach shadowing.
//! 2. Preserves all R8–R1 fixes (1 mm exact shared edges, live same-process reload without
//!    `OnceLock`, 35 explicit sibling conflicts + dynamic `SKY261_*` guard, AT6 near-cap
//!    cancellation-free `smoothstep`, `<500 m²` shared-edge wing retention, AT5 zero dwell lock).

use std::collections::{HashMap, HashSet};
use std::ops::Range;
use std::sync::Mutex;

/// Architectural city surface part tag after `Mesh::cluster` restores detail tags.
pub const CITY_PART: f32 = 3.5;

/// Minimum clamping distance (metres) when the camera is inside a tile sphere.
const MIN_EFFECTIVE_DIST_M: f32 = 50.0;

/// Maximum base reach eligible for selective local extension (excludes 10 km shells & INF).
const MAX_ELIGIBLE_BASE_REACH_M: f32 = 8500.0;

/// Atmospheric transmittance hard visibility floor matching `common.wgsl:357`.
const MIN_ATM_TRANSMITTANCE: f32 = 0.002;

/// Sibling experiment switches that cannot safely or cleanly stack with A5 in single-variable runs
/// (vertex/index renumbering, `base_vertex` partitioning, format width change, or competing main-view
/// facade/backing paths).
pub const CONFLICTING_ENV_VARS: &[&str] = &[
    "SKY261_A",
    "SKY261_A1",
    "SKY261_A2",
    "SKY261_A3",
    "SKY261_A3T",
    "SKY261_A4",
    "SKY261_A6",
    "SKY261_A6R2",
    "SKY261_A6R3",
    "SKY261_A6R4",
    "SKY261_A6R5",
    "SKY261_A6R6",
    "SKY261_A6R7",
    "SKY261_A6R8",
    "SKY261_HOUSE",
    "SKY261_WINDOW",
    "SKY261_B",
    "SKY261_B_BASE",
    "SKY261_B_WINDOW",
    "SKY261_B5",
    "SKY261_B6",
    "SKY261_C",
    "SKY261_C1_IO",
    "SKY261_C_SURVEY",
    "SKY261_C2",
    "SKY261_C4",
    "SKY261_C4_IO",
    "SKY261_C5",
    "SKY261_C6",
    "SKY261_C6_PAGE",
    "SKY261_C6_KEY",
    "SKY261_C6_B6",
    "SKY261_D",
    "SKY261_D2",
    "SKY261_D3",
];

/// Runtime mode controlled by `SKY261_A5`.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Mode {
    /// Disabled (default): exact Dev 259 behavior, zero mesh or draw changes.
    Off,
    /// Whole-chunk continuous importance (zero sidecar buffer, draws parent tile from `page.i`).
    Chunk,
    /// Balanced whole-chunk profile: leaner than `Chunk`, covers AT2's cross-cell strip `1714092` (5,-10).
    ChunkBalanced,
    /// Tighter-budget whole-chunk control (kept unchanged from R1/R2 for comparison).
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

    /// True iff this mode extracts atomic cross-seam `SeamComponent` slices so straddling
    /// buildings synchronize without whole-tile relay or exceeding destination hard caps.
    /// `ChunkTight` stays `0 MiB` per-tile control.
    pub fn uses_seam_components(self) -> bool {
        matches!(
            self,
            Self::Chunk | Self::ChunkBalanced | Self::Facade | Self::FacadeFramed
        )
    }

    /// Parses an environment string. `None` or `"0"` -> `Off`. Invalid strings -> `None`.
    pub fn parse(value: Option<&str>) -> Option<Self> {
        match value.map(str::trim) {
            None | Some("") | Some("0") | Some("off") | Some("OFF") => Some(Self::Off),
            Some("1") | Some("chunk") | Some("CHUNK") => Some(Self::Chunk),
            Some("chunk_balanced") | Some("CHUNK_BALANCED") => Some(Self::ChunkBalanced),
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
            Self::ChunkBalanced => ModelConfig::chunk_balanced(),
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

/// Returns true iff an environment value represents an active (non-disabled) switch.
#[inline]
pub fn is_switch_active(value: Option<&str>) -> bool {
    !matches!(
        value.map(str::trim),
        None | Some(
            "" | "0"
                | "off"
                | "OFF"
                | "false"
                | "FALSE"
                | "none"
                | "NONE"
                | "disabled"
                | "DISABLED"
                | "base"
                | "BASE"
        )
    )
}

/// Resolves A5 mode from an arbitrary environment lookup with full cross-group mutual exclusion.
/// Returns `(resolved_mode, conflicting_var_name, invalid_a5_value)`.
pub fn resolve_mode_from_lookup<'a>(
    mut get: impl FnMut(&str) -> Option<String>,
) -> (Mode, Option<&'static str>, bool) {
    let raw_a5 = get("SKY261_A5");
    let Some(parsed) = Mode::parse(raw_a5.as_deref()) else {
        return (Mode::Off, None, true);
    };
    if !parsed.is_active() {
        return (Mode::Off, None, false);
    }
    for &var in CONFLICTING_ENV_VARS {
        let val = get(var);
        if is_switch_active(val.as_deref()) {
            return (Mode::Off, Some(var), false);
        }
    }
    (parsed, None, false)
}

/// Diagnostic record for live `SKY261_A5` resolution (re-evaluated on setup/reload).
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ModeResolution {
    pub requested: Option<String>,
    pub resolved: Mode,
    pub conflict_var: Option<&'static str>,
    pub conflict_val: Option<String>,
    pub invalid: bool,
}

/// Reads `SKY261_A5` live from the current process environment (safe across in-process reload);
/// defaults to `Mode::Off` on unset, invalid, or ANY active sibling `SKY261_*` switch (both the
/// explicit `CONFLICTING_ENV_VARS` list and any future numbered sibling such as `SKY261_A6R*`),
/// deduplicating diagnostic logs.
pub fn mode_resolution() -> ModeResolution {
    static LAST_LOGGED: Mutex<Option<ModeResolution>> = Mutex::new(None);
    let requested = std::env::var_os("SKY261_A5").map(|v| v.to_string_lossy().into_owned());
    let (mut resolved, mut conflict_var, invalid) = resolve_mode_from_lookup(|k| {
        std::env::var_os(k).map(|v| v.to_string_lossy().into_owned())
    });
    let mut conflict_val = conflict_var
        .and_then(|k| std::env::var_os(k).map(|v| v.to_string_lossy().into_owned()));
    // Catch any active future numbered/bridge sibling `SKY261_*` env var not yet in the static list.
    if resolved.is_active() {
        for (k_os, v_os) in std::env::vars_os() {
            let k = k_os.to_string_lossy();
            if k.starts_with("SKY261_") && k != "SKY261_A5" {
                let v = v_os.to_string_lossy();
                if is_switch_active(Some(v.as_ref())) {
                    resolved = Mode::Off;
                    conflict_var = Some("SKY261_*");
                    conflict_val = Some(format!("{k}={v}"));
                    break;
                }
            }
        }
    }
    let res = ModeResolution {
        requested,
        resolved,
        conflict_var,
        conflict_val,
        invalid,
    };
    let should_log = match LAST_LOGGED.lock() {
        Ok(mut slot) => {
            if slot.as_ref() != Some(&res) {
                *slot = Some(res.clone());
                true
            } else {
                false
            }
        }
        Err(_) => false,
    };
    if should_log {
        if res.invalid {
            eprintln!("SKY261_A5={:?} is unrecognized; A5 facade importance stays Off", res.requested);
        } else if let Some(var) = res.conflict_var {
            eprintln!(
                "SKY261_A5={:?} disabled: mutually exclusive with active {var}={:?} (single-variable / index-space guard)",
                res.requested, res.conflict_val
            );
        } else if res.resolved.is_active() {
            eprintln!(
                "SKY261_A5={:?} resolved={:?} seam_components={} (live env reload; Arc07 non-map non-tracked flight only)",
                res.requested,
                res.resolved,
                res.resolved.uses_seam_components()
            );
        }
    }
    res
}

/// Reads `SKY261_A5` live from the current process environment; defaults to `Mode::Off` on unset,
/// invalid, or sibling conflict (supports same-process env reload without stale cache).
pub fn mode_from_env() -> Mode {
    mode_resolution().resolved
}

/// Material role for city triangles (`scene.wgsl` & `district.wgsl` exact material codes).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum MaterialClass {
    Glass,
    Cladding,
    Frame,
    ProceduralBacking,
    Other,
}

/// Exact material classification matching `scene.wgsl`, `district.wgsl`, and `fused.z` tags.
#[inline]
pub fn classify_triangle_material(v: [RawVertex; 3], normal_y_abs: f32) -> MaterialClass {
    if v[0].part != CITY_PART || v[1].part != CITY_PART || v[2].part != CITY_PART {
        return MaterialClass::Other;
    }
    let w = v[0].paint_w;
    if !w.is_finite() || w != v[1].paint_w || w != v[2].paint_w {
        return MaterialClass::Other;
    }
    if w == 32.0 || w == 32.25 || w == 37.0 || w == 37.25 || w == 49.0 || w == 59.0 || w == 63.0 {
        return MaterialClass::Glass;
    }
    if w == 38.0
        || w == 39.0
        || w == 40.0
        || w == 41.0
        || w == 42.0
        || w == 43.0
        || w == 44.0
        || w == 45.0
        || w == 64.0
    {
        return MaterialClass::Cladding;
    }
    if w == 33.0 || w == 34.0 || w == 35.0 {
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
    Base,
    WholeChunk,
    SidecarFacade,
}

/// Symmetric 3x3 area-weighted second-moment normal tensor `M = sum_t A_t * (n_t n_t^T)`.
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
    pub center: [f32; 3],
    pub radius: f32,
    pub base_reach: f32,
    pub ext_tri_count: u32,
    pub glass: NormalTensor,
    pub cladding: NormalTensor,
    pub frame: NormalTensor,
    pub backing_proc_risk: f32,
    pub facade_m2_per_tri: f32,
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
    pub focal_px_x: f32,
    pub focal_px_y: f32,
    pub viewport_px: [u32; 2],
    pub visibility_m: f32,
    pub detail_range: f32,
    pub preview: bool,
    pub economy: bool,
    /// True iff the frame is an eligible Arc07 non-map, non-tracked, non-economy flight view.
    pub eligible_view: bool,
    pub sim_time_s: f32,
    pub scene_version: u64,
    pub matrix_valid: bool,
}

impl ViewState {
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
            eligible_view: !preview && !economy,
            sim_time_s,
            scene_version,
            matrix_valid: all_finite && ortho_ok,
        }
    }

    /// Applies an explicit renderer view-eligibility gate (e.g. `!map && Arc07 && !tracked && !economy && !preview`).
    #[inline]
    pub fn with_eligible_view(mut self, eligible: bool) -> Self {
        self.eligible_view = eligible && !self.preview && !self.economy;
        self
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

    /// Independent profile between `Chunk` and `ChunkTight`: leaner than `Chunk` while covering
    /// AT2's cross-cell same-building strip `1714092` (`cell(5,-10)`) continuously at 2.8–4.5 s
    /// across all 4 periods. `ChunkTight` stays unchanged as the tighter control.
    pub const fn chunk_balanced() -> Self {
        Self {
            kappa_max: 1.56,
            max_extra_reach_m: 1400.0,
            tau_on: 6400.0,
            tau_off: 4600.0,
            ..Self::chunk()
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
    pub hard_eligible: bool,
}

pub trait ImportanceScorer {
    fn score(
        &self,
        desc: &ChunkDescriptor,
        view: &ViewState,
        sky: &SkyLightingState,
    ) -> ScoreBreakdown;
}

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
    let tail_u = ((1.32 - ratio) / (1.32 - 0.96)).clamp(0.0, 1.0);
    let tail = tail_u * tail_u * (3.0 - 2.0 * tail_u);
    let trans = (-attenuation).exp() * tail;
    if trans.is_finite() && trans >= MIN_ATM_TRANSMITTANCE {
        trans.clamp(0.0, 1.0)
    } else {
        0.0
    }
}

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

        if dist_center >= max_cut {
            return ScoreBreakdown {
                dist_center_m: dist_center,
                base_cut_m: base_cut,
                max_cut_m: max_cut,
                hard_eligible: false,
                ..ScoreBreakdown::default()
            };
        }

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
        // Cancellation-free exact identity: 1 - smoothstep(base_cut, max_cut, d) == u^2*(3 - 2*u)
        // for u = (max_cut - d) / (max_cut - base_cut). Avoids f32 rounding to 0 within 0.01..0.25 m
        // inside `max_cut` (AT6 291/310).
        let span = (max_cut - base_cut).max(1e-3);
        let u_dist = ((max_cut - dist_center) / span).clamp(0.0, 1.0);
        let w_dist = u_dist * u_dist * (3.0 - 2.0 * u_dist);

        let score = p_facade * w_fov * w_light * w_back * w_eff * w_dist;
        let finite_score = score.is_finite();
        ScoreBreakdown {
            score: if finite_score && score > 0.0 { score } else { 0.0 },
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
            hard_eligible: finite_score,
        }
    }
}

/// One tile's slice of an atomic cross-seam building component inside `ext_indices`.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct SeamSlice {
    pub tile_idx: u32,
    pub range: Range<u32>,
}

/// Atomic 3D connected architectural component straddling >=2 finite-reach tiles of the same
/// `base_reach` on the same page. Evaluated as a single unit under strict own-cap intersection
/// (`all(member_in_own_cap)`), eliminating both cross-building tile relay (`309/310`) and
/// over-own-cap leaks (`A5-2`).
#[derive(Clone, Debug, PartialEq)]
pub struct SeamComponent {
    pub slices: Box<[SeamSlice]>,
    pub seam_center: [f32; 3],
    pub seam_radius: f32,
    pub base_reach: f32,
}

/// Static index of descriptors, intra-tile sidecar ranges, and atomic cross-seam building
/// components for one city page.
#[derive(Clone, Debug)]
pub struct PageIndex {
    pub page_id: u64,
    pub scene_version: u64,
    pub mode: Mode,
    pub descriptors: Box<[ChunkDescriptor]>,
    pub ext_ranges: Box<[Range<u32>]>,
    /// Source vertex count against which both `base` and `ext` indices were validated.
    pub expected_vertex_count: usize,
    /// True iff `ext_indices` fits in `u16` (`max_index < 65535`, avoiding Metal `0xFFFF` restart).
    pub ext_fits_u16: bool,
    /// True iff `ext_indices` was non-empty (sidecar buffer is required at draw time).
    pub has_ext_indices: bool,
    /// Atomic cross-seam building components (empty for `ChunkTight` / `Off` / none detected).
    pub seam_components: Box<[SeamComponent]>,
}

#[derive(Clone, Debug, PartialEq)]
pub struct RawTile {
    pub center: [f32; 3],
    pub radius: f32,
    pub reach: f32,
    pub range: Range<u32>,
}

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

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum TileDecision {
    Skip,
    DrawBase,
    DrawExt,
}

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
                expected_vertex_count: verts.len(),
                ext_fits_u16: true,
                has_ext_indices: false,
                seam_components: Box::new([]),
            },
            ext_indices: Vec::new(),
            sidecar_tile_count: 0,
        };
    }

    let cfg = mode.config();
    let backing = backing_area_by_cell(verts, indices, tiles);
    let include_frames = mode.include_frames_in_skin();
    let build_sidecar = mode.uses_sidecar();
    let build_seams = mode.uses_seam_components();
    #[cfg(all(test, target_os = "macos"))]
    let fault_invert = mode == Mode::FaultInvert;
    #[cfg(not(all(test, target_os = "macos")))]
    let fault_invert = false;

    // Step 1: Compute per-tile descriptors and candidate skin triangle indices (before sidecar emit).
    let mut descs = Vec::with_capacity(tiles.len());
    let mut tile_skin_tris: Vec<Vec<(usize, [u32; 3])>> = if build_sidecar {
        Vec::with_capacity(tiles.len())
    } else {
        Vec::new()
    };
    let mut tile_skin_qualifies: Vec<bool> = vec![false; tiles.len()];
    let mut touched_cells: HashSet<(i32, i32)> = HashSet::new();

    for (ti, t) in tiles.iter().enumerate() {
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
            if build_sidecar {
                tile_skin_tris.push(Vec::new());
            }
            continue;
        }

        let mut glass = NormalTensor::default();
        let mut cladding = NormalTensor::default();
        let mut frame = NormalTensor::default();
        let mut skin_total_area = 0.0f32;
        let mut all_valid = true;
        let total_tris = ((end - start) / 3) as u32;
        let mut local_skin: Vec<(usize, [u32; 3])> = Vec::new();
        touched_cells.clear();

        for (local_tri_idx, tri) in indices[start..end].chunks_exact(3).enumerate() {
            let (Some(&v0), Some(&v1), Some(&v2)) = (
                verts.get(tri[0] as usize),
                verts.get(tri[1] as usize),
                verts.get(tri[2] as usize),
            ) else {
                all_valid = false;
                break;
            };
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
                    local_skin.push((local_tri_idx, [tri[0], tri[1], tri[2]]));
                }
            }
        }

        if !all_valid {
            let mut bad = ChunkDescriptor::base_only(t.center, t.radius, t.reach, 0);
            bad.valid = false;
            descs.push(bad);
            if build_sidecar {
                tile_skin_tris.push(Vec::new());
            }
            continue;
        }

        let back_area = if touched_cells.is_empty() {
            backing.get(&cell_key(t.center)).copied().unwrap_or(0.0)
        } else {
            touched_cells
                .iter()
                .map(|c| backing.get(c).copied().unwrap_or(0.0))
                .fold(0.0f32, f32::max)
        };
        let backing_proc_risk = (back_area / 12_000.0).clamp(0.0, 1.0);

        let (layer, ext_tri_count) = if build_sidecar {
            let qualifies = !local_skin.is_empty()
                && (fault_invert || skin_total_area >= cfg.min_sidecar_facade_area_m2);
            tile_skin_qualifies[ti] = qualifies;
            if qualifies {
                (TileLayer::SidecarFacade, local_skin.len() as u32)
            } else {
                (TileLayer::Base, 0)
            }
        } else {
            (TileLayer::WholeChunk, total_tris)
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
        if build_sidecar {
            tile_skin_tris.push(local_skin);
        }
    }

    // Step 2: Detect atomic cross-seam connected building components (zero tile-to-tile relay).
    let (seam_components, seam_tri_set, seam_ext_indices) = if build_seams {
        build_seam_components(mode, verts, indices, tiles, &descs)
    } else {
        (Vec::new(), HashSet::new(), Vec::new())
    };

    // Step 3: Emit intra-tile sidecars (excluding seam-component triangles so zero double-draw!),
    // then append atomic seam-component slices with offset adjustment.
    let mut ext_indices: Vec<u32> = Vec::new();
    let mut ext_ranges: Vec<Range<u32>> = Vec::with_capacity(tiles.len());
    let mut sidecar_tile_count = 0usize;

    for ti in 0..tiles.len() {
        if build_sidecar && tile_skin_qualifies[ti] {
            let ext_start = ext_indices.len();
            let mut ok = true;
            for &(local_tri_idx, tri) in &tile_skin_tris[ti] {
                if seam_tri_set.contains(&(ti as u32, local_tri_idx as u32)) {
                    continue;
                }
                if ext_indices.len().checked_add(3).is_none_or(|n| n > u32::MAX as usize) {
                    ok = false;
                    break;
                }
                ext_indices.extend_from_slice(&tri);
            }
            if ok {
                let ext_end = ext_indices.len();
                if ext_end > ext_start {
                    sidecar_tile_count += 1;
                    ext_ranges.push(ext_start as u32..ext_end as u32);
                } else {
                    // All skin tris of this tile live inside atomic SeamComponents; layer stays SidecarFacade.
                    ext_ranges.push(0..0);
                }
            } else {
                ext_indices.truncate(ext_start);
                descs[ti].layer = TileLayer::Base;
                ext_ranges.push(0..0);
            }
        } else {
            ext_ranges.push(0..0);
        }
    }

    let seam_base = ext_indices.len();
    let mut final_seam_components = Vec::new();
    if !seam_ext_indices.is_empty()
        && seam_base.checked_add(seam_ext_indices.len()).is_some_and(|n| n <= u32::MAX as usize)
    {
        let shift = seam_base as u32;
        ext_indices.extend_from_slice(&seam_ext_indices);
        for mut comp in seam_components {
            for sl in comp.slices.iter_mut() {
                sl.range = (sl.range.start + shift)..(sl.range.end + shift);
            }
            final_seam_components.push(comp);
        }
    }

    // Check strict u16 eligibility for the sidecar itself (< 65535 avoids Metal 0xFFFF restart).
    let ext_fits_u16 = ext_indices.iter().all(|&ix| ix < u32::from(u16::MAX));
    let has_ext_indices = !ext_indices.is_empty();

    PagePlan {
        index: PageIndex {
            page_id,
            scene_version,
            mode,
            descriptors: descs.into_boxed_slice(),
            ext_ranges: ext_ranges.into_boxed_slice(),
            expected_vertex_count: verts.len(),
            ext_fits_u16,
            has_ext_indices,
            seam_components: final_seam_components.into_boxed_slice(),
        },
        ext_indices,
        sidecar_tile_count,
    }
}

/// Minimum total cross-seam glass+cladding area (m²) for a connected component to qualify.
const MIN_SEAM_COMP_AREA_M2: f32 = 20.0;

/// Maximum perpendicular distance (m) for exact collinear sub-segment seam confirmation (0.5 mm,
/// matching the 1 mm quantization half-width and `f32` ULP at ±4 km; strictly rejects >=1 mm/10 cm gaps).
const COLLINEAR_PERP_EPS_M: f64 = 0.0005;
/// Minimum positive 1D overlap length (m) along a shared collinear edge (rejects 0-length corner grazes).
const COLLINEAR_MIN_OVERLAP_M: f64 = 0.01;
/// Maximum `|u_a × u_b|` sine for collinear edge direction agreement (~0.057°).
const COLLINEAR_MAX_CROSS: f64 = 1e-3;

#[inline]
fn collinear_edges_overlap(a0: [f64; 3], a1: [f64; 3], b0: [f64; 3], b1: [f64; 3]) -> bool {
    let da = [a1[0] - a0[0], a1[1] - a0[1], a1[2] - a0[2]];
    let db = [b1[0] - b0[0], b1[1] - b0[1], b1[2] - b0[2]];
    let la = (da[0] * da[0] + da[1] * da[1] + da[2] * da[2]).sqrt();
    let lb = (db[0] * db[0] + db[1] * db[1] + db[2] * db[2]).sqrt();
    if la < COLLINEAR_MIN_OVERLAP_M || lb < COLLINEAR_MIN_OVERLAP_M {
        return false;
    }
    let ua = [da[0] / la, da[1] / la, da[2] / la];
    let ub = [db[0] / lb, db[1] / lb, db[2] / lb];
    let cx = ua[1] * ub[2] - ua[2] * ub[1];
    let cy = ua[2] * ub[0] - ua[0] * ub[2];
    let cz = ua[0] * ub[1] - ua[1] * ub[0];
    if cx * cx + cy * cy + cz * cz > COLLINEAR_MAX_CROSS * COLLINEAR_MAX_CROSS {
        return false;
    }
    let line_dist_sq = |p: [f64; 3], o: [f64; 3], u: [f64; 3]| -> f64 {
        let w = [p[0] - o[0], p[1] - o[1], p[2] - o[2]];
        let proj = w[0] * u[0] + w[1] * u[1] + w[2] * u[2];
        let rx = w[0] - proj * u[0];
        let ry = w[1] - proj * u[1];
        let rz = w[2] - proj * u[2];
        rx * rx + ry * ry + rz * rz
    };
    let eps2 = COLLINEAR_PERP_EPS_M * COLLINEAR_PERP_EPS_M;
    if line_dist_sq(b0, a0, ua) > eps2
        || line_dist_sq(b1, a0, ua) > eps2
        || line_dist_sq(a0, b0, ub) > eps2
        || line_dist_sq(a1, b0, ub) > eps2
    {
        return false;
    }
    let s0 = (b0[0] - a0[0]) * ua[0] + (b0[1] - a0[1]) * ua[1] + (b0[2] - a0[2]) * ua[2];
    let s1 = (b1[0] - a0[0]) * ua[0] + (b1[1] - a0[1]) * ua[1] + (b1[2] - a0[2]) * ua[2];
    let ov = s0.max(s1).min(la) - s0.min(s1).max(0.0);
    ov >= COLLINEAR_MIN_OVERLAP_M
}

fn build_seam_components(
    mode: Mode,
    verts: &[RawVertex],
    indices: &[u32],
    tiles: &[RawTile],
    descs: &[ChunkDescriptor],
) -> (Vec<SeamComponent>, HashSet<(u32, u32)>, Vec<u32>) {
    let mut parent: Vec<usize> = Vec::new();
    let find = |p: &mut Vec<usize>, mut x: usize| -> usize {
        while p[x] != x {
            p[x] = p[p[x]];
            x = p[x];
        }
        x
    };

    struct TriRec {
        tile_idx: u32,
        local_tri_idx: u32,
        tri: [u32; 3],
        skin_area: f32,
        emit_for_mode: bool,
        lo: [f32; 3],
        hi: [f32; 3],
    }

    let include_frames = mode.include_frames_in_skin();
    let whole_chunk = !mode.uses_sidecar();
    // Pass 1: Key by `(reach_key, edge_lo_mm, edge_hi_mm)` at 1 mm resolution (1e-3 m):
    // Only triangles sharing an actual 2-vertex geometric edge (`q_a != q_b`) on the same
    // detail reach merge into a `SeamComponent`. Eliminates 0.25 m single-point quantization
    // false links across 10 cm gaps & corner grazes (AT7) while preserving cross-reach
    // isolation (AT5) and all genuine exact-edge building seams.
    let mut edge_first: HashMap<(i32, [i32; 3], [i32; 3]), usize> = HashMap::new();
    let mut tri_recs: Vec<TriRec> = Vec::new();
    let mut tile_aabbs: Vec<Option<([f32; 3], [f32; 3], i32)>> = vec![None; tiles.len()];
    let mut tile_rec_ranges: Vec<Range<usize>> = vec![0..0; tiles.len()];

    for (ti, (t, desc)) in tiles.iter().zip(descs.iter()).enumerate() {
        // Include every valid finite-reach detail tile (even if standalone `< 500 m²` in
        // `Facade`/`FacadeFramed`) so a shared-edge adjacent wing (AT6 480 m²) stays attached
        // to its building's `SeamComponent` without promoting unconnected small tiles.
        let is_finite_detail = desc.valid
            && desc.base_reach.is_finite()
            && desc.base_reach > 0.0
            && desc.base_reach < MAX_ELIGIBLE_BASE_REACH_M;
        if !is_finite_detail {
            continue;
        }
        let s = t.range.start as usize;
        let e = t.range.end as usize;
        if s > e || e > indices.len() || (e - s) % 3 != 0 {
            continue;
        }
        let rec_start = tri_recs.len();
        let mut t_lo = [f32::MAX; 3];
        let mut t_hi = [f32::MIN; 3];
        let reach_key = descs[ti].base_reach.round() as i32;
        for (local_tri_idx, tri) in indices[s..e].chunks_exact(3).enumerate() {
            let (i0, i1, i2) = (tri[0] as usize, tri[1] as usize, tri[2] as usize);
            if i0 >= verts.len() || i1 >= verts.len() || i2 >= verts.len() {
                continue;
            }
            let vs = [verts[i0], verts[i1], verts[i2]];
            if !(vs[0].is_finite() && vs[1].is_finite() && vs[2].is_finite()) {
                continue;
            }
            if vs[0].part != CITY_PART || vs[1].part != CITY_PART || vs[2].part != CITY_PART {
                continue;
            }
            let (cls, area) = if let Some((n, a)) = tri_normal_area(vs[0].p, vs[1].p, vs[2].p) {
                (classify_triangle_material(vs, n[1].abs()), a)
            } else {
                continue;
            };
            let skin_area = if matches!(cls, MaterialClass::Glass | MaterialClass::Cladding) {
                area
            } else {
                0.0
            };
            let emit_for_mode = if whole_chunk {
                true
            } else {
                matches!(cls, MaterialClass::Glass | MaterialClass::Cladding)
                    || (include_frames && cls == MaterialClass::Frame)
            };

            let mut lo = vs[0].p;
            let mut hi = vs[0].p;
            for v in &vs[1..] {
                for k in 0..3 {
                    lo[k] = lo[k].min(v.p[k]);
                    hi[k] = hi[k].max(v.p[k]);
                }
            }
            for k in 0..3 {
                t_lo[k] = t_lo[k].min(lo[k]);
                t_hi[k] = t_hi[k].max(hi[k]);
            }
            let tid = tri_recs.len();
            parent.push(tid);
            tri_recs.push(TriRec {
                tile_idx: ti as u32,
                local_tri_idx: local_tri_idx as u32,
                tri: [tri[0], tri[1], tri[2]],
                skin_area,
                emit_for_mode,
                lo,
                hi,
            });

            // Partition exact 1 mm undirected edge lookup by `reach_key` so neither 10 cm gaps
            // nor foreign-reach tiles can falsely link or shadow same-reach seams (AT5 + AT7).
            let q_mm = |p: [f32; 3]| -> [i32; 3] {
                [
                    (p[0] * 1000.0).round().clamp(-1_000_000_000.0, 1_000_000_000.0) as i32,
                    (p[1] * 1000.0).round().clamp(-1_000_000_000.0, 1_000_000_000.0) as i32,
                    (p[2] * 1000.0).round().clamp(-1_000_000_000.0, 1_000_000_000.0) as i32,
                ]
            };
            let qs = [q_mm(vs[0].p), q_mm(vs[1].p), q_mm(vs[2].p)];
            for &(a, b) in &[(0usize, 1usize), (1, 2), (2, 0)] {
                if qs[a] == qs[b] {
                    continue;
                }
                let key = if qs[a] < qs[b] {
                    (reach_key, qs[a], qs[b])
                } else {
                    (reach_key, qs[b], qs[a])
                };
                if let Some(&other) = edge_first.get(&key) {
                    let ra = find(&mut parent, tid);
                    let rb = find(&mut parent, other);
                    if ra != rb {
                        parent[rb] = ra;
                    }
                } else {
                    edge_first.insert(key, tid);
                }
            }
        }
        let rec_end = tri_recs.len();
        if rec_end > rec_start {
            tile_rec_ranges[ti] = rec_start..rec_end;
            tile_aabbs[ti] = Some((t_lo, t_hi, reach_key));
        }
    }

    if tri_recs.is_empty() {
        return (Vec::new(), HashSet::new(), Vec::new());
    }

    // Pass 2 (AT8): Exact collinear sub-segment overlap verification across overlapping same-reach
    // tile-seam slivers. Handles T-junctions (e.g. a 60 m shared edge split at midpoint on one
    // side) with zero world-origin lever-arm drift and zero near-neighbor (>=1 mm / 10 cm) merges.
    struct SeamEdge {
        tid: usize,
        lo: [f32; 3],
        hi: [f32; 3],
        a: [f64; 3],
        b: [f64; 3],
    }
    let eps32 = COLLINEAR_PERP_EPS_M as f32;
    let q_mm = |p: [f32; 3]| -> [i32; 3] {
        [
            (p[0] * 1000.0).round().clamp(-1_000_000_000.0, 1_000_000_000.0) as i32,
            (p[1] * 1000.0).round().clamp(-1_000_000_000.0, 1_000_000_000.0) as i32,
            (p[2] * 1000.0).round().clamp(-1_000_000_000.0, 1_000_000_000.0) as i32,
        ]
    };
    let collect_sliver_edges = |ti: usize,
                                inter_lo: [f32; 3],
                                inter_hi: [f32; 3],
                                seen: &mut HashSet<([i32; 3], [i32; 3])>,
                                out: &mut Vec<SeamEdge>| {
        seen.clear();
        out.clear();
        let rr = tile_rec_ranges[ti].clone();
        for tid in rr {
            let rec = &tri_recs[tid];
            if rec.hi[0] < inter_lo[0] || rec.lo[0] > inter_hi[0]
                || rec.hi[1] < inter_lo[1] || rec.lo[1] > inter_hi[1]
                || rec.hi[2] < inter_lo[2] || rec.lo[2] > inter_hi[2]
            {
                continue;
            }
            let ps = [
                verts[rec.tri[0] as usize].p,
                verts[rec.tri[1] as usize].p,
                verts[rec.tri[2] as usize].p,
            ];
            let qs = [q_mm(ps[0]), q_mm(ps[1]), q_mm(ps[2])];
            for &(ia, ib) in &[(0usize, 1usize), (1, 2), (2, 0)] {
                if qs[ia] == qs[ib] {
                    continue;
                }
                let pa = ps[ia];
                let pb = ps[ib];
                let elo = [pa[0].min(pb[0]), pa[1].min(pb[1]), pa[2].min(pb[2])];
                let ehi = [pa[0].max(pb[0]), pa[1].max(pb[1]), pa[2].max(pb[2])];
                if ehi[0] < inter_lo[0] || elo[0] > inter_hi[0]
                    || ehi[1] < inter_lo[1] || elo[1] > inter_hi[1]
                    || ehi[2] < inter_lo[2] || elo[2] > inter_hi[2]
                {
                    continue;
                }
                let ek = if qs[ia] < qs[ib] { (qs[ia], qs[ib]) } else { (qs[ib], qs[ia]) };
                if !seen.insert(ek) {
                    continue;
                }
                out.push(SeamEdge {
                    tid,
                    lo: elo,
                    hi: ehi,
                    a: [pa[0] as f64, pa[1] as f64, pa[2] as f64],
                    b: [pb[0] as f64, pb[1] as f64, pb[2] as f64],
                });
            }
        }
    };

    let mut seen_buf: HashSet<([i32; 3], [i32; 3])> = HashSet::new();
    let mut edges_a: Vec<SeamEdge> = Vec::new();
    let mut edges_b: Vec<SeamEdge> = Vec::new();
    let mut active_b: Vec<usize> = Vec::new();

    for ta in 0..tiles.len() {
        let Some((la, ha, ra)) = tile_aabbs[ta] else {
            continue;
        };
        for tb in (ta + 1)..tiles.len() {
            let Some((lb, hb, rb)) = tile_aabbs[tb] else {
                continue;
            };
            if ra != rb {
                continue;
            }
            if la[0] > hb[0] + eps32 || ha[0] + eps32 < lb[0]
                || la[1] > hb[1] + eps32 || ha[1] + eps32 < lb[1]
                || la[2] > hb[2] + eps32 || ha[2] + eps32 < lb[2]
            {
                continue;
            }
            let inter_lo = [
                la[0].max(lb[0]) - eps32,
                la[1].max(lb[1]) - eps32,
                la[2].max(lb[2]) - eps32,
            ];
            let inter_hi = [
                ha[0].min(hb[0]) + eps32,
                ha[1].min(hb[1]) + eps32,
                ha[2].min(hb[2]) + eps32,
            ];
            collect_sliver_edges(ta, inter_lo, inter_hi, &mut seen_buf, &mut edges_a);
            if edges_a.is_empty() {
                continue;
            }
            collect_sliver_edges(tb, inter_lo, inter_hi, &mut seen_buf, &mut edges_b);
            if edges_b.is_empty() {
                continue;
            }
            let ex = [
                inter_hi[0] - inter_lo[0],
                inter_hi[1] - inter_lo[1],
                inter_hi[2] - inter_lo[2],
            ];
            let ax = if ex[0] >= ex[1] && ex[0] >= ex[2] {
                0usize
            } else if ex[1] >= ex[2] {
                1usize
            } else {
                2usize
            };
            edges_a.sort_unstable_by(|x, y| x.lo[ax].total_cmp(&y.lo[ax]));
            edges_b.sort_unstable_by(|x, y| x.lo[ax].total_cmp(&y.lo[ax]));

            let mut b_next = 0usize;
            active_b.clear();
            for ea in &edges_a {
                while b_next < edges_b.len() && edges_b[b_next].lo[ax] <= ea.hi[ax] + eps32 {
                    if edges_b[b_next].hi[ax] >= ea.lo[ax] - eps32 {
                        active_b.push(b_next);
                    }
                    b_next += 1;
                }
                active_b.retain(|&bi| edges_b[bi].hi[ax] >= ea.lo[ax] - eps32);
                for &bi in &active_b {
                    let eb = &edges_b[bi];
                    if ea.lo[0] > eb.hi[0] + eps32 || eb.lo[0] > ea.hi[0] + eps32
                        || ea.lo[1] > eb.hi[1] + eps32 || eb.lo[1] > ea.hi[1] + eps32
                        || ea.lo[2] > eb.hi[2] + eps32 || eb.lo[2] > ea.hi[2] + eps32
                    {
                        continue;
                    }
                    let root_a = find(&mut parent, ea.tid);
                    let root_b = find(&mut parent, eb.tid);
                    if root_a == root_b {
                        continue;
                    }
                    if collinear_edges_overlap(ea.a, ea.b, eb.a, eb.b) {
                        parent[root_b] = root_a;
                    }
                }
            }
        }
    }

    // Pass 3 (AT8 real-city backing-anchored corner bridge):
    // In SkyArc city assets (`base.raw`), a building's `2500 m` facade skin panels sit ~5–16 cm
    // outward along their face normals from the permanent `ProceduralBacking` structural shell
    // (`reach >= MAX_ELIGIBLE_BASE_REACH_M`, i.e. `INF` / `10 km`), leaving a 5–9 cm miter gap
    // between two facades of the SAME building at a convex corner straddling a 448 m tile seam
    // (e.g. `289/308` at Nora F241 5.13 cm, `309/310` 7.62 cm, `312/313` 9.19 cm).
    // Only when TWO permanent backing walls share an exact 1 mm vertical corner edge `E_corner`,
    // finite-reach skin triangles physically projected onto those two backing faces (same wall
    // tangent, strictly inside each backing face's horizontal span, within 0.20 m perpendicular)
    // are bridged across that exact corner. Never links unrelated buildings across open air (AT7).
    {
        struct BackWall {
            cx: f64,
            cz: f64,
            y_lo: f64,
            y_hi: f64,
            tx: f64,
            tz: f64,
            len: f64,
            nx: f64,
            nz: f64,
        }
        let mut back_corners: HashMap<([i32; 3], [i32; 3]), Vec<BackWall>> = HashMap::new();
        for (ti, (t, desc)) in tiles.iter().zip(descs.iter()).enumerate() {
            let is_permanent = !desc.base_reach.is_finite()
                || desc.base_reach >= MAX_ELIGIBLE_BASE_REACH_M;
            if !is_permanent {
                continue;
            }
            let _ = ti;
            let s = t.range.start as usize;
            let e = t.range.end as usize;
            if s > e || e > indices.len() || (e - s) % 3 != 0 {
                continue;
            }
            for tri in indices[s..e].chunks_exact(3) {
                let (i0, i1, i2) = (tri[0] as usize, tri[1] as usize, tri[2] as usize);
                if i0 >= verts.len() || i1 >= verts.len() || i2 >= verts.len() {
                    continue;
                }
                let vs = [verts[i0], verts[i1], verts[i2]];
                if !(vs[0].is_finite() && vs[1].is_finite() && vs[2].is_finite()) {
                    continue;
                }
                let Some((n, _area)) = tri_normal_area(vs[0].p, vs[1].p, vs[2].p) else {
                    continue;
                };
                if n[1].abs() >= 0.25 {
                    continue;
                }
                if classify_triangle_material(vs, n[1].abs()) != MaterialClass::ProceduralBacking {
                    continue;
                }
                let qs = [q_mm(vs[0].p), q_mm(vs[1].p), q_mm(vs[2].p)];
                for &(ia, ib, ic) in &[(0usize, 1usize, 2usize), (1, 2, 0), (2, 0, 1)] {
                    // Vertical backing edge: same XZ within 1 mm, vertical span >= 0.5 m.
                    if (qs[ia][0] - qs[ib][0]).abs() > 1
                        || (qs[ia][2] - qs[ib][2]).abs() > 1
                        || (qs[ia][1] - qs[ib][1]).abs() < 500
                    {
                        continue;
                    }
                    let pa = vs[ia].p;
                    let pb = vs[ib].p;
                    let pc = vs[ic].p;
                    let cx = 0.5 * (pa[0] as f64 + pb[0] as f64);
                    let cz = 0.5 * (pa[2] as f64 + pb[2] as f64);
                    let dx = pc[0] as f64 - cx;
                    let dz = pc[2] as f64 - cz;
                    let len = (dx * dx + dz * dz).sqrt();
                    if len < 0.5 {
                        continue;
                    }
                    let tx = dx / len;
                    let tz = dz / len;
                    let nl = ((n[0] as f64).hypot(n[2] as f64)).max(1e-9);
                    let nx = n[0] as f64 / nl;
                    let nz = n[2] as f64 / nl;
                    let key = if qs[ia] < qs[ib] { (qs[ia], qs[ib]) } else { (qs[ib], qs[ia]) };
                    let list = back_corners.entry(key).or_default();
                    // Keep at most 4 distinct wall orientations per corner edge; merge collinear
                    // triangles on the same wall side by retaining the max horizontal span.
                    if let Some(existing) = list.iter_mut().find(|w| (w.tx * tx + w.tz * tz) > 0.995) {
                        existing.len = existing.len.max(len);
                        existing.y_lo = existing.y_lo.min(pa[1].min(pb[1]) as f64);
                        existing.y_hi = existing.y_hi.max(pa[1].max(pb[1]) as f64);
                    } else if list.len() < 4 {
                        list.push(BackWall {
                            cx,
                            cz,
                            y_lo: (pa[1].min(pb[1])) as f64,
                            y_hi: (pa[1].max(pb[1])) as f64,
                            tx,
                            tz,
                            len,
                            nx,
                            nz,
                        });
                    }
                }
            }
        }

        // Retain only true shared backing corners (>= 2 distinct wall directions meeting at an
        // exact 1 mm vertical edge).
        let shared_corners: Vec<Vec<BackWall>> = back_corners
            .into_values()
            .filter(|ws| ws.len() >= 2)
            .collect();

        if !shared_corners.is_empty() {
            // Find finite-reach tile pairs whose AABBs come within 0.40 m of each other,
            // and only test shared backing corners falling inside that pair's sliver.
            const CORNER_PAD: f32 = 0.40;
            let mut pair_corners: Vec<usize> = Vec::new();
            let mut hits_a: Vec<usize> = Vec::new();
            let mut hits_b: Vec<usize> = Vec::new();
            for ta in 0..tiles.len() {
                let Some((la, ha, ra)) = tile_aabbs[ta] else {
                    continue;
                };
                for tb in (ta + 1)..tiles.len() {
                    let Some((lb, hb, rb)) = tile_aabbs[tb] else {
                        continue;
                    };
                    if ra != rb {
                        continue;
                    }
                    if la[0] > hb[0] + CORNER_PAD || ha[0] + CORNER_PAD < lb[0]
                        || la[1] > hb[1] + CORNER_PAD || ha[1] + CORNER_PAD < lb[1]
                        || la[2] > hb[2] + CORNER_PAD || ha[2] + CORNER_PAD < lb[2]
                    {
                        continue;
                    }
                    let sl_lo = [
                        la[0].max(lb[0]) - CORNER_PAD,
                        la[1].max(lb[1]) - CORNER_PAD,
                        la[2].max(lb[2]) - CORNER_PAD,
                    ];
                    let sl_hi = [
                        ha[0].min(hb[0]) + CORNER_PAD,
                        ha[1].min(hb[1]) + CORNER_PAD,
                        ha[2].min(hb[2]) + CORNER_PAD,
                    ];
                    pair_corners.clear();
                    for (ci, walls) in shared_corners.iter().enumerate() {
                        let w0 = &walls[0];
                        let cx32 = w0.cx as f32;
                        let cz32 = w0.cz as f32;
                        if cx32 >= sl_lo[0] && cx32 <= sl_hi[0]
                            && cz32 >= sl_lo[2] && cz32 <= sl_hi[2]
                            && (w0.y_hi as f32) >= sl_lo[1] && (w0.y_lo as f32) <= sl_hi[1]
                        {
                            pair_corners.push(ci);
                        }
                    }
                    if pair_corners.is_empty() {
                        continue;
                    }
                    // Pre-filter triangles in `ta` and `tb` that lie inside the pair sliver once.
                    let mut cand_a: Vec<usize> = Vec::new();
                    let mut cand_b: Vec<usize> = Vec::new();
                    for tid in tile_rec_ranges[ta].clone() {
                        let rec = &tri_recs[tid];
                        if rec.hi[0] >= sl_lo[0] && rec.lo[0] <= sl_hi[0]
                            && rec.hi[1] >= sl_lo[1] && rec.lo[1] <= sl_hi[1]
                            && rec.hi[2] >= sl_lo[2] && rec.lo[2] <= sl_hi[2]
                        {
                            cand_a.push(tid);
                        }
                    }
                    if cand_a.is_empty() {
                        continue;
                    }
                    for tid in tile_rec_ranges[tb].clone() {
                        let rec = &tri_recs[tid];
                        if rec.hi[0] >= sl_lo[0] && rec.lo[0] <= sl_hi[0]
                            && rec.hi[1] >= sl_lo[1] && rec.lo[1] <= sl_hi[1]
                            && rec.hi[2] >= sl_lo[2] && rec.lo[2] <= sl_hi[2]
                        {
                            cand_b.push(tid);
                        }
                    }
                    if cand_b.is_empty() {
                        continue;
                    }
                    for &ci in &pair_corners {
                        let walls = &shared_corners[ci];
                        let w0 = &walls[0];
                        // Collect finite-reach triangles in `ta` and `tb` physically anchored to
                        // this exact permanent building corner (on the outward side of one of its
                        // backing walls, strictly within that backing wall's span and same outward
                        // normal). Rejects opposite-facing or side-by-side buildings across any gap.
                        let anchored_to_corner = |tid: usize| -> bool {
                            let rec = &tri_recs[tid];
                            if (rec.hi[1] as f64) < w0.y_lo - 0.10
                                || (rec.lo[1] as f64) > w0.y_hi + 0.10
                                || (rec.hi[0] as f64) < w0.cx - 0.18
                                || (rec.lo[0] as f64) > w0.cx + 0.18
                                || (rec.hi[2] as f64) < w0.cz - 0.18
                                || (rec.lo[2] as f64) > w0.cz + 0.18
                            {
                                return false;
                            }
                            let p0 = verts[rec.tri[0] as usize].p;
                            let p1 = verts[rec.tri[1] as usize].p;
                            let p2 = verts[rec.tri[2] as usize].p;
                            let near_corner = [p0, p1, p2].iter().any(|p| {
                                (p[0] as f64 - w0.cx).hypot(p[2] as f64 - w0.cz) <= 0.18
                            });
                            if !near_corner {
                                return false;
                            }
                            let mx = (p0[0] as f64 + p1[0] as f64 + p2[0] as f64) / 3.0;
                            let mz = (p0[2] as f64 + p1[2] as f64 + p2[2] as f64) / 3.0;
                            let Some((tn, _)) = tri_normal_area(p0, p1, p2) else {
                                return false;
                            };
                            walls.iter().any(|w| {
                                let rx = mx - w.cx;
                                let rz = mz - w.cz;
                                let along = rx * w.tx + rz * w.tz;
                                let signed_perp = rx * w.nx + rz * w.nz;
                                // Centroid strictly inside this backing wall's span `[0, len+0.10]`
                                // and on its outward face `[-0.02, 0.18] m`.
                                if along < 0.0
                                    || along > w.len + 0.10
                                    || signed_perp < -0.02
                                    || signed_perp > 0.18
                                {
                                    return false;
                                }
                                if tn[1].abs() < 0.25 {
                                    let tnl = ((tn[0] as f64).hypot(tn[2] as f64)).max(1e-9);
                                    // Signed outward normal agreement: rejects opposite-facing
                                    // neighbor buildings across a narrow alley.
                                    let signed_dot = (tn[0] as f64 * w.nx + tn[2] as f64 * w.nz) / tnl;
                                    signed_dot >= 0.98
                                } else {
                                    // Horizontal sill/frame trim running parallel to backing wall tangent.
                                    [(p0, p1), (p1, p2), (p2, p0)].iter().any(|&(a, b)| {
                                        let ex = b[0] as f64 - a[0] as f64;
                                        let ez = b[2] as f64 - a[2] as f64;
                                        let el = ex.hypot(ez);
                                        el >= 0.2 && ((ex * w.tx + ez * w.tz).abs() / el) >= 0.98
                                    })
                                }
                            })
                        };

                        hits_a.clear();
                        for &tid in &cand_a {
                            if anchored_to_corner(tid) {
                                hits_a.push(tid);
                            }
                        }
                        if hits_a.is_empty() {
                            continue;
                        }
                        hits_b.clear();
                        for &tid in &cand_b {
                            if anchored_to_corner(tid) {
                                hits_b.push(tid);
                            }
                        }
                        if hits_b.is_empty() {
                            continue;
                        }
                        let anchor = hits_a[0];
                        for &tid in hits_a[1..].iter().chain(hits_b.iter()) {
                            let r1 = find(&mut parent, anchor);
                            let r2 = find(&mut parent, tid);
                            if r1 != r2 {
                                parent[r2] = r1;
                            }
                        }
                    }
                }
            }
        }
    }

    struct CompAcc {
        by_tile: HashMap<u32, Vec<usize>>,
        total_skin_area: f32,
        lo: [f32; 3],
        hi: [f32; 3],
        base_reach: f32,
    }
    let mut comps: HashMap<usize, CompAcc> = HashMap::new();
    for (tid, rec) in tri_recs.iter().enumerate() {
        let root = find(&mut parent, tid);
        let acc = comps.entry(root).or_insert_with(|| CompAcc {
            by_tile: HashMap::new(),
            total_skin_area: 0.0,
            lo: rec.lo,
            hi: rec.hi,
            base_reach: descs[rec.tile_idx as usize].base_reach,
        });
        acc.by_tile.entry(rec.tile_idx).or_default().push(tid);
        acc.total_skin_area += rec.skin_area;
        for k in 0..3 {
            acc.lo[k] = acc.lo[k].min(rec.lo[k]);
            acc.hi[k] = acc.hi[k].max(rec.hi[k]);
        }
    }

    // Deterministic order by sorted member tiles + lo corner.
    let mut qualifying: Vec<(Vec<u32>, CompAcc)> = comps
        .into_values()
        .filter_map(|acc| {
            if acc.by_tile.len() < 2 || acc.total_skin_area < MIN_SEAM_COMP_AREA_M2 {
                return None;
            }
            let mut tile_ids: Vec<u32> = acc.by_tile.keys().copied().collect();
            tile_ids.sort_unstable();
            Some((tile_ids, acc))
        })
        .collect();
    qualifying.sort_by(|(ta, a), (tb, b)| {
        ta.cmp(tb)
            .then_with(|| a.lo[0].total_cmp(&b.lo[0]))
            .then_with(|| a.lo[2].total_cmp(&b.lo[2]))
    });

    let mut out_comps = Vec::with_capacity(qualifying.len());
    let mut seam_tri_set: HashSet<(u32, u32)> = HashSet::new();
    let mut seam_ext_indices: Vec<u32> = Vec::new();

    for (tile_ids, acc) in qualifying {
        let comp_ext_start = seam_ext_indices.len();
        let mut slices = Vec::with_capacity(tile_ids.len());
        let mut comp_tri_keys: Vec<(u32, u32)> = Vec::new();
        let mut non_empty_tiles = 0usize;
        for ti in tile_ids {
            let start = seam_ext_indices.len() as u32;
            if let Some(tids) = acc.by_tile.get(&ti) {
                for &tid in tids {
                    let rec = &tri_recs[tid];
                    if rec.emit_for_mode {
                        comp_tri_keys.push((rec.tile_idx, rec.local_tri_idx));
                        seam_ext_indices.extend_from_slice(&rec.tri);
                    }
                }
            }
            let end = seam_ext_indices.len() as u32;
            if end > start {
                non_empty_tiles += 1;
                slices.push(SeamSlice {
                    tile_idx: ti,
                    range: start..end,
                });
            }
        }
        // Only promote to an atomic cross-seam component when >=2 tiles have mode-eligible triangles.
        if non_empty_tiles < 2 {
            seam_ext_indices.truncate(comp_ext_start);
            continue;
        }
        for key in comp_tri_keys {
            seam_tri_set.insert(key);
        }
        let center = [
            0.5 * (acc.lo[0] + acc.hi[0]),
            0.5 * (acc.lo[1] + acc.hi[1]),
            0.5 * (acc.lo[2] + acc.hi[2]),
        ];
        let radius = 0.5
            * vec3_len([
                acc.hi[0] - acc.lo[0],
                acc.hi[1] - acc.lo[1],
                acc.hi[2] - acc.lo[2],
            ])
            + 0.05;
        out_comps.push(SeamComponent {
            slices: slices.into_boxed_slice(),
            seam_center: center,
            seam_radius: radius,
            base_reach: acc.base_reach,
        });
    }

    (out_comps, seam_tri_set, seam_ext_indices)
}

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
struct FrameSnapshot {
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
    prev: Option<FrameSnapshot>,
    /// Immutable anchor for the current frozen-clock epoch (`dt == 0.0`).
    /// Never advances while `dt == 0.0`, preventing incremental boiling-frog zoom/pan drift
    /// (e.g. AT2's 0.01°/frame zoom from 21° -> 60°).
    frozen_anchor: Option<FrameSnapshot>,
    continuous_frame: bool,
    pages: HashMap<u64, (u64, Vec<Option<TileState>>)>,
    /// Shared per-bridge hysteresis state keyed by `(page_id, bridge_idx)` so bridged
    /// cross-seam tiles always transition on the exact same frame in any call order.
    bridge_states: HashMap<u64, (u64, Vec<Option<TileState>>)>,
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
            frozen_anchor: None,
            continuous_frame: false,
            pages: HashMap::new(),
            bridge_states: HashMap::new(),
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

    pub fn invalidate_page(&mut self, page_id: u64) {
        self.pages.remove(&page_id);
        self.bridge_states.remove(&page_id);
    }

    /// Starts a new main-view frame, classifying camera, lens, weather, view-eligibility, and clock continuity.
    pub fn begin_frame(&mut self, view: &ViewState, sky: &SkyLightingState) {
        self.frame_seq = self.frame_seq.wrapping_add(1);
        if !self.mode.is_active()
            || !view.eligible_view
            || view.preview
            || view.economy
            || !view.is_valid()
            || !sky.is_valid()
        {
            if self.prev.is_some() || !self.pages.is_empty() || !self.bridge_states.is_empty() {
                self.pages.clear();
                self.bridge_states.clear();
                self.prev = None;
                self.frozen_anchor = None;
                self.telemetry.discontinuity_resets += 1;
            }
            self.continuous_frame = false;
            return;
        }

        let regime_key = sky.regime_key();
        let eff_vis = sky.visibility_m.max(view.visibility_m);
        let cur = FrameSnapshot {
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
        };

        let is_continuous = match self.prev {
            None => false,
            Some(p) => {
                let dt = cur.sim_time_s - p.sim_time_s;
                let same_meta = p.regime_key == cur.regime_key
                    && p.scene_version == cur.scene_version
                    && p.viewport_px == cur.viewport_px;
                if !same_meta {
                    false
                } else if dt == 0.0 {
                    // Frozen clock: compare against IMMUTABLE `frozen_anchor` (not rolling `prev`)
                    // with tight noise-floor tolerance so incremental 0.01° zoom cannot drift!
                    let a = self.frozen_anchor.unwrap_or(p);
                    let jump = vec3_len([
                        cur.eye_world[0] - a.eye_world[0],
                        cur.eye_world[1] - a.eye_world[1],
                        cur.eye_world[2] - a.eye_world[2],
                    ]);
                    let fwd_dot = vec3_dot(cur.forward, a.forward);
                    let fx_ratio = (cur.focal_px_x / a.focal_px_x - 1.0).abs();
                    let fy_ratio = (cur.focal_px_y / a.focal_px_y - 1.0).abs();
                    let weather_diff = (cur.weather - a.weather).abs();
                    let vis_diff = (cur.visibility_m - a.visibility_m).abs();
                    jump <= 1e-4
                        && fwd_dot >= 0.999_999
                        && fx_ratio <= 1e-5
                        && fy_ratio <= 1e-5
                        && weather_diff <= 1e-5
                        && vis_diff <= 1e-3
                } else {
                    let jump = vec3_len([
                        cur.eye_world[0] - p.eye_world[0],
                        cur.eye_world[1] - p.eye_world[1],
                        cur.eye_world[2] - p.eye_world[2],
                    ]);
                    let fwd_dot = vec3_dot(cur.forward, p.forward);
                    let fx_ratio = (cur.focal_px_x / p.focal_px_x - 1.0).abs();
                    let fy_ratio = (cur.focal_px_y / p.focal_px_y - 1.0).abs();
                    let weather_diff = (cur.weather - p.weather).abs();
                    let vis_diff = (cur.visibility_m - p.visibility_m).abs();
                    dt > 0.0
                        && dt <= 0.5
                        && jump <= self.cfg.max_continuous_jump_m
                        && fwd_dot >= self.cfg.min_continuous_fwd_dot
                        && fx_ratio <= 0.05
                        && fy_ratio <= 0.05
                        && weather_diff <= 0.10
                        && vis_diff <= 200.0
                }
            }
        };

        if !is_continuous {
            if self.prev.is_some() || !self.pages.is_empty() || !self.bridge_states.is_empty() {
                self.pages.clear();
                self.bridge_states.clear();
                self.telemetry.discontinuity_resets += 1;
            }
            self.frozen_anchor = Some(cur);
        } else if self.prev.is_some_and(|p| cur.sim_time_s > p.sim_time_s) {
            // Clock advanced cleanly -> move anchor to latest live timestamp.
            self.frozen_anchor = Some(cur);
        }
        // Note: when `is_continuous && dt == 0.0`, `frozen_anchor` stays strictly untouched!

        self.continuous_frame = is_continuous;
        self.prev = Some(cur);
    }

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

        if !self.mode.is_active()
            || !view.eligible_view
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

        if !desc.is_extensible() {
            self.telemetry.rejected_beyond_base += 1;
            return TileDecision::Skip;
        }

        let breakdown = self.scorer.score(desc, view, sky);
        let tau_mid = self.cfg.tau_mid();

        let self_retained = if !breakdown.hard_eligible || breakdown.score <= 0.0 {
            if let Some((_, slots)) = self.pages.get_mut(&page.page_id) {
                if let Some(slot) = slots.get_mut(tile_idx) {
                    if slot.is_some_and(|s| s.retained) {
                        self.telemetry.state_switches += 1;
                    }
                    *slot = None;
                }
            }
            false
        } else {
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
            match *slot {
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
            }
        };

        // Strictly per-tile own-cap decision (zero tile-to-tile relay, zero over-own-cap!).
        // Cross-seam building synchronization happens atomically per `SeamComponent` in `emit_page_runs`.
        let next_retained = self_retained;

        #[cfg(all(test, target_os = "macos"))]
        if self.mode == Mode::Null {
            self.telemetry.fallback_to_base += 1;
            return TileDecision::Skip;
        }

        if !next_retained {
            if !breakdown.hard_eligible || breakdown.score <= 0.0 {
                self.telemetry.hard_cap_rejects += 1;
            }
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
                    self.telemetry.extended_tris += (page.ext_ranges[tile_idx].len() / 3) as u64;
                    TileDecision::DrawExt
                } else {
                    self.telemetry.rejected_beyond_base += 1;
                    TileDecision::Skip
                }
            }
            TileLayer::Base => TileDecision::Skip,
        }
    }

    /// Evaluates one atomic cross-seam building component under strict own-cap intersection
    /// (`all(member_in_own_cap)`), returning true iff the component should be active on this frame.
    ///
    /// `full_drawn_flags[ti]` must be true whenever tile `ti` was already drawn in full during
    /// Pass 1 (either within `base_near` or promoted as `WholeChunk`). Passing `full_drawn_flags`
    /// prevents a Pass-1/Pass-2 dwell desync when one endpoint enters frustum cold (`>= tau_mid`)
    /// while the seam component already held warm `retained=false` state (`tour258` tile 266/286).
    pub fn decide_seam_component(
        &mut self,
        page: &PageIndex,
        comp_idx: usize,
        full_drawn_flags: &[bool],
        view: &ViewState,
        sky: &SkyLightingState,
    ) -> bool {
        if !self.mode.is_active()
            || !self.mode.uses_seam_components()
            || !view.eligible_view
            || view.preview
            || view.economy
            || !view.is_valid()
            || !sky.is_valid()
            || page.mode != self.mode
            || page.scene_version != view.scene_version
        {
            return false;
        }
        let Some(comp) = page.seam_components.get(comp_idx) else {
            return false;
        };
        if comp.slices.len() < 2 {
            return false;
        }
        let entry = self
            .bridge_states
            .entry(page.page_id)
            .or_insert_with(|| (page.scene_version, vec![None; page.seam_components.len()]));
        if entry.0 != page.scene_version || entry.1.len() != page.seam_components.len() {
            entry.0 = page.scene_version;
            entry.1.clear();
            entry.1.resize(page.seam_components.len(), None);
        }
        if let Some(cached) = entry.1[comp_idx] {
            if cached.last_seen_seq == self.frame_seq {
                return cached.retained;
            }
        }

        // Strict own-cap intersection across ALL member tiles: no destination tile may EVER
        // exceed its own hard cap, and both ends enter/exit hard cap on the exact same frame!
        let mut all_in_cap = true;
        let mut any_full_drawn = false;
        let mut max_score = 0.0f32;
        for sl in comp.slices.iter() {
            let ti = sl.tile_idx as usize;
            let Some(desc) = page.descriptors.get(ti) else {
                all_in_cap = false;
                break;
            };
            let is_drawn = full_drawn_flags.get(ti).copied().unwrap_or(false);
            if is_drawn {
                any_full_drawn = true;
                continue;
            }
            // Non-extensible (< 500 m² standalone) seam wings are strictly gated by their OWN
            // hard cap (`probe`), while contributing 0 to `max_score` so they never initiate
            // early extension on their own without an active/extensible partner (AT6).
            let bd = if desc.is_extensible() {
                self.scorer.score(desc, view, sky)
            } else {
                let probe = ChunkDescriptor {
                    layer: TileLayer::SidecarFacade,
                    ext_tri_count: desc.ext_tri_count.max(1),
                    ..*desc
                };
                self.scorer.score(&probe, view, sky)
            };
            if !bd.hard_eligible {
                all_in_cap = false;
                break;
            }
            if desc.is_extensible() {
                max_score = max_score.max(bd.score);
            }
        }

        let d_seam = vec3_len([
            comp.seam_center[0] - view.eye_world[0],
            comp.seam_center[1] - view.eye_world[1],
            comp.seam_center[2] - view.eye_world[2],
        ]);
        let eff_vis = sky.visibility_m.max(view.visibility_m);
        let vis_ok = eff_vis <= 0.0 || d_seam < eff_vis * 1.35 + comp.seam_radius;
        let atm_ok = d_seam.is_finite()
            && atmospheric_transmittance(
                d_seam,
                view.eye_world[1],
                comp.seam_center[1],
                sky.weather,
                eff_vis,
            ) >= MIN_ATM_TRANSMITTANCE;
        let hard_ok = all_in_cap && vis_ok && atm_ok;

        let slot = &mut entry.1[comp_idx];
        if !hard_ok {
            // Clear state on hard-cap rejection (matching `decide_tile`) so crossing from
            // outside to inside the hard cap initializes cleanly without a 0.35 s dwell lock (AT5).
            if slot.is_some_and(|s| s.retained) {
                self.telemetry.state_switches += 1;
            }
            *slot = None;
            return false;
        }
        if any_full_drawn {
            let sw_time = slot
                .filter(|s| s.retained)
                .map_or(view.sim_time_s, |s| s.last_switch_time_s);
            *slot = Some(TileState {
                retained: true,
                last_switch_time_s: sw_time,
                last_seen_seq: self.frame_seq,
            });
            return true;
        }
        if max_score <= 0.0 {
            if slot.is_some_and(|s| s.retained) {
                self.telemetry.state_switches += 1;
            }
            *slot = None;
            return false;
        }

        let tau_mid = self.cfg.tau_mid();
        match *slot {
            Some(prev)
                if self.continuous_frame
                    && self.frame_seq.saturating_sub(prev.last_seen_seq) <= 2 =>
            {
                let can_flip = (view.sim_time_s - prev.last_switch_time_s) >= self.cfg.dwell_s;
                let retained = if prev.retained {
                    !(max_score <= self.cfg.tau_off && can_flip)
                } else {
                    max_score >= self.cfg.tau_on && can_flip
                };
                let sw_time = if retained != prev.retained {
                    view.sim_time_s
                } else {
                    prev.last_switch_time_s
                };
                *slot = Some(TileState {
                    retained,
                    last_switch_time_s: sw_time,
                    last_seen_seq: self.frame_seq,
                });
                retained
            }
            _ => {
                let init = max_score >= tau_mid;
                *slot = Some(TileState {
                    retained: init,
                    last_switch_time_s: view.sim_time_s,
                    last_seen_seq: self.frame_seq,
                });
                init
            }
        }
    }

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
        let has_seams = self.mode.uses_seam_components()
            && !page.seam_components.is_empty()
            && view.eligible_view
            && !view.preview
            && !view.economy
            && view.is_valid()
            && sky.is_valid()
            && page.mode == self.mode
            && page.scene_version == view.scene_version;

        let mut vis_flags = if has_seams { vec![false; tiles.len()] } else { Vec::new() };
        let mut full_base_drawn = if has_seams { vec![false; tiles.len()] } else { Vec::new() };

        let mut pending: Option<DrawRun> = None;
        for (idx, tile) in tiles.iter().enumerate() {
            if !in_view(tile) {
                continue;
            }
            let base_near = near_enough(tile);
            let decision = self.decide_tile(page, idx, base_near, view, sky);
            if has_seams {
                vis_flags[idx] = true;
                if decision == TileDecision::DrawBase {
                    full_base_drawn[idx] = true;
                }
            }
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

        // Pass 2: Atomic cross-seam building components (strict own-cap intersection, zero double-draw).
        if has_seams {
            let mut seam_slices: Vec<(Range<u32>, bool)> = Vec::new();
            for gi in 0..page.seam_components.len() {
                // Quick frustum reject: skip if no member tile of this component is in view.
                let comp = &page.seam_components[gi];
                let any_vis = comp
                    .slices
                    .iter()
                    .any(|s| vis_flags.get(s.tile_idx as usize).copied().unwrap_or(false));
                if !any_vis {
                    continue;
                }
                if !self.decide_seam_component(page, gi, &full_base_drawn, view, sky) {
                    continue;
                }
                let comp = &page.seam_components[gi];
                for sl in comp.slices.iter() {
                    let ti = sl.tile_idx as usize;
                    if sl.range.is_empty()
                        || !vis_flags.get(ti).copied().unwrap_or(false)
                        || full_base_drawn.get(ti).copied().unwrap_or(false)
                    {
                        continue;
                    }
                    let tile_pure = pure35.get(ti).copied().unwrap_or(false);
                    self.telemetry.extended_by_importance += 1;
                    self.telemetry.extended_tris += (sl.range.len() / 3) as u64;
                    seam_slices.push((sl.range.clone(), tile_pure));
                }
            }
            if !seam_slices.is_empty() {
                seam_slices.sort_unstable_by_key(|(r, _)| r.start);
                let mut seam_pending: Option<DrawRun> = None;
                for (range, tile_pure) in seam_slices {
                    if let Some(prev) = &mut seam_pending {
                        if prev.range.end == range.start {
                            prev.range.end = range.end;
                            prev.all_pure35 &= tile_pure;
                            continue;
                        }
                    }
                    if let Some(done) = seam_pending.replace(DrawRun {
                        is_ext: true,
                        all_pure35: tile_pure,
                        range,
                    }) {
                        emit(done);
                    }
                }
                if let Some(done) = seam_pending {
                    emit(done);
                }
            }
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
            verts.push(RawVertex { p, paint_w, part: CITY_PART });
        }
        indices.extend_from_slice(&[base, base + 1, base + 2, base, base + 2, base + 3]);
    }

    fn sunset_sky() -> SkyLightingState {
        SkyLightingState::new([-0.285, -0.038128457, -1.0], 0.0, 1.0, 0.0, 0.0)
    }

    #[test]
    fn ct2_and_at2_cross_group_mutual_exclusion_covers_c5_c4io_c1_c6_a2_house_window() {
        for &(var, val) in &[
            ("SKY261_C5", "reindex"),
            ("SKY261_C5", "part_dedup"),
            ("SKY261_C4_IO", "pack"),
            ("SKY261_C4_IO", "span"),
            ("SKY261_C", "compact"),
            ("SKY261_C", "compact_strict"),
            ("SKY261_C_SURVEY", "d04"),
            ("SKY261_C6", "plane"),
            ("SKY261_C6_PAGE", "weld-pack"),
            ("SKY261_C6_KEY", "first"),
            ("SKY261_C6_B6", "weld"),
            ("SKY261_A", "glass"),
            ("SKY261_A1", "1"),
            ("SKY261_A2", "1"),
            ("SKY261_A2", "ordinary"),
            ("SKY261_HOUSE", "glass"),
            ("SKY261_WINDOW", "1"),
            ("SKY261_A6", "1"),
            ("SKY261_A6R2", "1"),
            ("SKY261_B", "g1"),
            ("SKY261_B_BASE", "1"),
            ("SKY261_B5", "1"),
            ("SKY261_B6", "1"),
            ("SKY261_C2", "1"),
            ("SKY261_C4", "window"),
            ("SKY261_C4", "house"),
            ("SKY261_D2", "1"),
            ("SKY261_A3T", "rise"),
            ("SKY261_A6R3", "group"),
            ("SKY261_A6R4", "group+far"),
            ("SKY261_C1_IO", "1"),
        ] {
            for a5_val in ["chunk", "chunk_balanced", "chunk_tight", "facade", "facade_framed"] {
                let (mode, hit, invalid) = resolve_mode_from_lookup(|k| {
                    if k == "SKY261_A5" {
                        Some(a5_val.to_owned())
                    } else if k == var {
                        Some(val.to_owned())
                    } else {
                        None
                    }
                });
                assert_eq!((mode, hit, invalid), (Mode::Off, Some(var), false), "{a5_val} + {var}={val}");
            }
        }
        // Inactive / "0" / "off" / "base" sibling values must NOT disable A5.
        let (mode, hit, invalid) = resolve_mode_from_lookup(|k| match k {
            "SKY261_A5" => Some("facade".to_owned()),
            "SKY261_C5" | "SKY261_A2" | "SKY261_WINDOW" => Some("0".to_owned()),
            "SKY261_HOUSE" | "SKY261_C4_IO" => Some("off".to_owned()),
            "SKY261_C" | "SKY261_C4" => Some("base".to_owned()),
            _ => None,
        });
        assert_eq!((mode, hit, invalid), (Mode::Facade, None, false));
    }

    #[test]
    fn ct2_reverse_65541_vertex_u32_sidecar_never_truncates_or_misreads_format() {
        // CT2 exact counterexample: 65,541 vertices (> 65,535), reverse-ordered indices
        // so corner #65535 expects vertex 5 (65540 - 65535 = 5), NOT 65540 or truncated u16!
        let n_verts = 65_541usize;
        let mut verts = Vec::with_capacity(n_verts);
        for i in 0..n_verts {
            let z = (i % 128) as f32 * 2.0 - 128.0;
            let y = 20.0 + (i / 128) as f32 * 0.25;
            verts.push(RawVertex {
                p: [3000.0, y, z],
                paint_w: 32.0,
                part: CITY_PART,
            });
        }
        // Reverse-order triangles covering all 65,541 vertices (21,847 tris = 65,541 corners).
        // Corner c = 65535 -> vertex index 65540 - 65535 = 5!
        let mut indices = Vec::with_capacity(n_verts);
        for c in 0..n_verts {
            indices.push((n_verts - 1 - c) as u32);
        }
        assert_eq!(indices[65_535], 5);
        assert_eq!(indices[0], 65_540);
        // Make the first triangle large enough to easily qualify (>500 m²) by setting verts 65540..65538.
        verts[65_540].p = [3000.0, 20.0, -50.0];
        verts[65_539].p = [3000.0, 120.0, -50.0];
        verts[65_538].p = [3000.0, 120.0, 50.0];

        let tile = RawTile {
            center: [3000.0, 70.0, 0.0],
            radius: 180.0,
            reach: 2500.0,
            range: 0..(indices.len() as u32),
        };
        let plan = prepare_page(1, 1, Mode::Facade, &verts, &indices, std::slice::from_ref(&tile));
        assert_eq!(plan.index.expected_vertex_count, 65_541);
        // Sidecar contains index 65540 >= 65535 -> MUST be marked `ext_fits_u16 == false` (Uint32)!
        assert!(!plan.index.ext_fits_u16, "65541-vertex sidecar must require Uint32");
        assert_eq!(plan.ext_indices.len(), 65_541);
        assert_eq!(plan.ext_indices[0], 65_540);
        assert_eq!(plan.ext_indices[65_535], 5, "corner #65535 must resolve to exact vertex 5");
    }

    #[test]
    fn at2_frozen_incremental_001_deg_zoom_from_21_to_60_never_drifts_or_sticks() {
        let sky = sunset_sky();
        let dim = [1426u32, 1004];
        let asp = dim[0] as f32 / dim[1] as f32;
        let mut d = ChunkDescriptor::base_only([3000.0, 80.0, 0.0], 85.0, 2500.0, 2);
        d.layer = TileLayer::WholeChunk;
        d.glass.add_face(14_400.0, [1.0, 0.0, 0.0]);
        d.facade_m2_per_tri = 7200.0;
        let idx = PageIndex {
            mode: Mode::Chunk,
            scene_version: 1,
            page_id: 1,
            descriptors: vec![d].into_boxed_slice(),
            ext_ranges: vec![0..0].into_boxed_slice(),
            expected_vertex_count: 4,
            ext_fits_u16: true,
            has_ext_indices: false,
            seam_components: Box::new([]),
        };
        let mut ev = HysteresisEvaluator::new(Mode::Chunk);
        let test_deg = |e: &mut HysteresisEvaluator, deg: f32| {
            let eye = [0.0, 80.0, 0.0];
            let vp = perspective_look_at_rh(deg, asp, eye, d.center);
            let v = ViewState::from_vp(vp, eye, dim, 0.0, 1.0, false, false, 1.0, 1);
            e.begin_frame(&v, &sky);
            e.decide_tile(&idx, 0, false, &v, &sky)
        };
        for i in 0..=3900 {
            let deg = 21.0 + i as f32 * 0.01;
            let got = test_deg(&mut ev, deg);
            let cold = test_deg(&mut HysteresisEvaluator::new(Mode::Chunk), deg);
            assert_eq!(got, cold, "frozen zoom drifted from cold decision at deg={deg:.2}");
        }
        let cold_60 = test_deg(&mut HysteresisEvaluator::new(Mode::Chunk), 60.0);
        assert_eq!(cold_60, TileDecision::Skip);
        let held = (0..100).filter(|_| test_deg(&mut ev, 60.0) != cold_60).count();
        assert_eq!(held, 0, "after 0.01 deg frozen zoom 21->60, 0/100 frames may remain stuck");
        // Single 0.01 deg threshold crossing (33.12 -> 33.13) must also refresh cleanly!
        let mut tiny = HysteresisEvaluator::new(Mode::Chunk);
        let low = test_deg(&mut tiny, 33.12);
        let high = test_deg(&mut tiny, 33.13);
        let clean = test_deg(&mut HysteresisEvaluator::new(Mode::Chunk), 33.13);
        assert_eq!(low, TileDecision::DrawBase);
        assert_eq!(high, clean, "single 0.01 deg frozen step 33.12 -> 33.13 must match cold decision");
    }

    #[test]
    fn at1_probe_regressions_preview_hard_cap_version_aspect_offaxis_and_nan() {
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
            expected_vertex_count: 4,
            ext_fits_u16: true,
            has_ext_indices: false,
            seam_components: Box::new([]),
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

        let va = camera(0.0, 21.0, 1.0, 1);
        let vb = camera(0.0, 60.0, 1.0, 1);
        // Preview -> settled reset
        let mut ep = HysteresisEvaluator::new(Mode::Chunk);
        ep.begin_frame(&va, &sun);
        assert_eq!(ep.decide_tile(&idx, 0, false, &va, &sun), TileDecision::DrawBase);
        let mut drag = vb;
        drag.preview = true;
        ep.begin_frame(&drag, &sun);
        assert_eq!(ep.decide_tile(&idx, 0, false, &drag, &sun), TileDecision::Skip);
        ep.begin_frame(&vb, &sun);
        assert_eq!(ep.decide_tile(&idx, 0, false, &vb, &sun), TileDecision::Skip);

        // Stale version fail-closed
        let mut v2 = va;
        v2.scene_version = 2;
        assert_eq!(single(&v2, &sun, &idx), TileDecision::Skip);

        // Invalid sun & invalid VP fail-closed
        let nan_sun = SkyLightingState::new([f32::NAN, 0.0, 0.0], 0.0, 1.0, 0.0, 0.0);
        assert!(!nan_sun.is_valid());
        assert_eq!(single(&va, &nan_sun, &idx), TileDecision::Skip);
        let mut bad_vp = perspective_look_at_rh(21.0, asp, va.eye_world, d.center);
        bad_vp[12] = f32::NAN;
        let bad_v = ViewState::from_vp(bad_vp, va.eye_world, dim, 0.0, 1.0, false, false, 1.0, 1);
        assert!(!bad_v.is_valid());
        assert_eq!(single(&bad_v, &sun, &idx), TileDecision::Skip);

        // Hard envelope cap (4410 m) never breached by dwell
        let mut big_idx = idx.clone();
        big_idx.descriptors[0].glass = NormalTensor::default();
        big_idx.descriptors[0].glass.add_face(450_000.0, [1.0, 0.0, 0.0]);
        big_idx.descriptors[0].ext_tri_count = 1000;
        big_idx.descriptors[0].facade_m2_per_tri = 450.0;
        big_idx.descriptors[0].radius = 285.0;
        let mut e_cap = HysteresisEvaluator::new(Mode::Chunk);
        for j in 0..6 {
            let dist = 4335.0 + 16.0 * j as f32;
            let v = camera(3000.0 - dist, 10.0, j as f32 * 0.065, 1);
            e_cap.begin_frame(&v, &sun);
            let dec = e_cap.decide_tile(&big_idx, 0, false, &v, &sun);
            if dist >= 4410.0 {
                assert_eq!(dec, TileDecision::Skip);
            }
        }

        // Aspect & off-axis invariance
        let eye = [0.0, 80.0, 0.0];
        let vp0 = perspective_look_at_rh(60.0, asp, eye, d.center);
        let mut offset = vp0;
        for c in 0..4 {
            offset[c * 4] += 0.50 * vp0[c * 4 + 3];
        }
        let shifted = ViewState::from_vp(offset, eye, dim, 0.0, 1.0, false, false, 1.0, 1);
        assert!((shifted.focal_px_x / vb.focal_px_x - 1.0).abs() < 1e-4);
        let wide_dim = [dim[0] * 2, dim[1]];
        let vpw = perspective_look_at_rh(60.0, 2.0 * asp, eye, d.center);
        let wide = ViewState::from_vp(vpw, eye, wide_dim, 0.0, 1.0, false, false, 1.0, 1);
        assert!((wide.ref_px2_per_sr() / vb.ref_px2_per_sr() - 1.0).abs() < 1e-4);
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
        assert_eq!(count_bool_flips(Mode::Chunk.config()), 0);
        let mut no_hyst = Mode::Chunk.config();
        let mid = no_hyst.tau_mid();
        no_hyst.tau_on = mid;
        no_hyst.tau_off = mid;
        no_hyst.dwell_s = 0.0;
        assert!(count_bool_flips(no_hyst) >= 8);
    }

    #[test]
    fn at3_map_drag_settle_pick_economy_and_non_target_views_reset_history() {
        let sky = sunset_sky();
        let dim = [1536u32, 1081];
        let asp = dim[0] as f32 / dim[1] as f32;
        let mut verts = Vec::new();
        let mut indices = Vec::new();
        make_facade_quad(&mut verts, &mut indices, [3000.0, 60.0, 0.0], 140.0, 90.0, true, 32.0);
        let tile = RawTile { center: [3000.0, 60.0, 0.0], radius: 100.0, reach: 2500.0, range: 0..6 };
        let plan = prepare_page(1, 1, Mode::Facade, &verts, &indices, std::slice::from_ref(&tile));
        let eye = [0.0, 120.0, 0.0];
        let vp_near = perspective_look_at_rh(21.0, asp, eye, tile.center);
        let vp_mid = perspective_look_at_rh(45.0, asp, eye, tile.center);

        let mut ev = HysteresisEvaluator::new(Mode::Facade);
        // 1. Arc07 flight activates sidecar extension.
        let v_flight = ViewState::from_vp(vp_near, eye, dim, 0.0, 1.0, false, false, 1.0, 1).with_eligible_view(true);
        ev.begin_frame(&v_flight, &sky);
        assert_eq!(ev.decide_tile(&plan.index, 0, false, &v_flight, &sky), TileDecision::DrawExt);

        // 2. Map drag (preview=true, eligible_view=false) -> Skip + history cleared.
        let v_drag = ViewState::from_vp(vp_near, eye, dim, 0.0, 0.646, true, false, 1.05, 1).with_eligible_view(false);
        ev.begin_frame(&v_drag, &sky);
        assert_eq!(ev.decide_tile(&plan.index, 0, false, &v_drag, &sky), TileDecision::Skip);
        assert!(ev.pages.is_empty() && ev.bridge_states.is_empty());

        // 3. Settled balanced map (preview=false, economy=false, map=true -> eligible_view=false) -> Skip!
        //    Guarantees map picking depth uses untouched baseline geometry.
        let v_map_settled = ViewState::from_vp(vp_near, eye, dim, 0.0, 1.0, false, false, 1.10, 1).with_eligible_view(false);
        ev.begin_frame(&v_map_settled, &sky);
        assert_eq!(ev.decide_tile(&plan.index, 0, false, &v_map_settled, &sky), TileDecision::Skip);

        // 4. Settled economy map / Arc49 / Quad / tracked -> all Skip and keep history clear.
        for (preview, economy, eligible) in [
            (false, true, false),  // settled economy map
            (false, false, false), // Arc49 / Quad / tracked flight
        ] {
            let v = ViewState::from_vp(vp_near, eye, dim, 0.0, 1.0, preview, economy, 1.15, 1).with_eligible_view(eligible);
            ev.begin_frame(&v, &sky);
            assert_eq!(ev.decide_tile(&plan.index, 0, false, &v, &sky), TileDecision::Skip);
        }

        // 5. Return to Arc07 flight at mid-FOV where cold decision is Skip (must NOT hold stale hysteresis!).
        let v_ret = ViewState::from_vp(vp_mid, eye, dim, 0.0, 1.0, false, false, 1.20, 1).with_eligible_view(true);
        let mut cold_ev = HysteresisEvaluator::new(Mode::Facade);
        cold_ev.begin_frame(&v_ret, &sky);
        let cold_dec = cold_ev.decide_tile(&plan.index, 0, false, &v_ret, &sky);
        ev.begin_frame(&v_ret, &sky);
        assert_eq!(ev.decide_tile(&plan.index, 0, false, &v_ret, &sky), cold_dec);
    }

    #[test]
    fn at4_atomic_seam_components_prevent_tile_relay_and_over_own_cap() {
        let sky = sunset_sky();
        let dim = [1536u32, 1081];
        let asp = dim[0] as f32 / dim[1] as f32;
        // Three tiles mirroring AT4's `291 - 310 - 309` chain:
        //  - Tile 0 (huge facade, high score) shares Component A with Tile 1.
        //  - Tile 1 (moderate facade, below threshold) ALSO shares separate Component B with Tile 2.
        //  - Tile 2 (low facade, below threshold).
        // Verify:
        //  (1) Component A draws BOTH its Tile 0 & Tile 1 slices, while Component B stays OFF on BOTH
        //      Tile 1 & Tile 2 (ZERO 309/310 single-sided split; Tile 0 never activates whole Tile 1!).
        //  (2) When Tile 1 is pushed 1 m BEYOND its own hard cap while Tile 0 is inside cap,
        //      NEITHER Tile 1 NOR Component A draws (ZERO A5-2 over-own-cap violation & ZERO boundary tear!).
        //  (3) When Tile 2 enters `base_near`, Component B immediately co-admits Tile 1's slice of B (289/308!).
        let mut verts = Vec::new();
        let mut indices = Vec::new();

        // Tile 0: huge 24,000 m2 wall + 600 m2 wing of Comp A at z = -4032..=-4012
        let s0 = indices.len() as u32;
        make_facade_quad(&mut verts, &mut indices, [2450.0, 60.0, -3900.0], 240.0, 100.0, true, 39.0);
        let b0 = verts.len() as u32;
        for p in [
            [2450.0, 20.0, -4032.0],
            [2450.0, 50.0, -4032.0],
            [2450.0, 50.0, -4012.0],
            [2450.0, 20.0, -4012.0],
        ] {
            verts.push(RawVertex { p, paint_w: 39.0, part: CITY_PART });
        }
        indices.extend_from_slice(&[b0, b0 + 1, b0 + 2, b0, b0 + 2, b0 + 3]);
        let e0 = indices.len() as u32;

        // Tile 1: 600 m2 wing of Comp A (z=-4052..-4032) + separate 450 m2 wing of Comp B (z=-4480..-4465)
        let s1 = indices.len() as u32;
        let b1 = verts.len() as u32;
        for p in [
            [2450.0, 20.0, -4052.0],
            [2450.0, 50.0, -4052.0],
            [2450.0, 50.0, -4032.0],
            [2450.0, 20.0, -4032.0],
        ] {
            verts.push(RawVertex { p, paint_w: 39.0, part: CITY_PART });
        }
        indices.extend_from_slice(&[b1, b1 + 1, b1 + 2, b1, b1 + 2, b1 + 3]);
        let b1c = verts.len() as u32;
        for p in [
            [2450.0, 20.0, -4480.0],
            [2450.0, 50.0, -4480.0],
            [2450.0, 50.0, -4465.0],
            [2450.0, 20.0, -4465.0],
        ] {
            verts.push(RawVertex { p, paint_w: 32.25, part: CITY_PART });
        }
        indices.extend_from_slice(&[b1c, b1c + 1, b1c + 2, b1c, b1c + 2, b1c + 3]);
        let e1 = indices.len() as u32;

        // Tile 2: 450 m2 wing of Comp B (z=-4495..-4480)
        let s2 = indices.len() as u32;
        let b2 = verts.len() as u32;
        for p in [
            [2450.0, 20.0, -4495.0],
            [2450.0, 50.0, -4495.0],
            [2450.0, 50.0, -4480.0],
            [2450.0, 20.0, -4480.0],
        ] {
            verts.push(RawVertex { p, paint_w: 32.25, part: CITY_PART });
        }
        indices.extend_from_slice(&[b2, b2 + 1, b2 + 2, b2, b2 + 2, b2 + 3]);
        let e2 = indices.len() as u32;

        let tiles = vec![
            RawTile { center: [2450.0, 50.0, -3950.0], radius: 150.0, reach: 2500.0, range: s0..e0 },
            RawTile { center: [2450.0, 35.0, -4250.0], radius: 240.0, reach: 2500.0, range: s1..e1 },
            RawTile { center: [2450.0, 35.0, -4490.0], radius: 80.0, reach: 2500.0, range: s2..e2 },
        ];
        let plan_cb = prepare_page(1, 1, Mode::ChunkBalanced, &verts, &indices, &tiles);
        assert_eq!(plan_cb.index.seam_components.len(), 2, "expected Comp A (0,1) and Comp B (1,2)");
        let plan_ct = prepare_page(2, 1, Mode::ChunkTight, &verts, &indices, &tiles);
        assert!(plan_ct.index.seam_components.is_empty(), "ChunkTight must stay 0 MiB per-tile control");

        // (1) Both Tile 0 & Tile 1 inside cap: Tile 0 draws base; Tile 1 does NOT draw whole base;
        //     Comp A's Tile 1 slice draws via sidecar; Comp B stays completely OFF on BOTH Tile 1 & Tile 2!
        let eye = [-350.0, 250.0, -3500.0];
        let vp = perspective_look_at_rh(39.0, asp, eye, [2450.0, 45.0, -4100.0]);
        let view = ViewState::from_vp(vp, eye, dim, 0.0, 1.0, false, false, 1.0, 1);
        let mut ev = HysteresisEvaluator::new(Mode::ChunkBalanced);
        ev.begin_frame(&view, &sky);
        let mut runs = Vec::new();
        ev.emit_page_runs(
            &plan_cb.index, &tiles, &[true; 3], &view, &sky,
            |t| t.range.clone(), |_| true, |_| false, |r| runs.push(r),
        );
        // Tile 0 drew base; Tile 1 & Tile 2 did NOT draw base; ONLY Comp A's Tile 1 slice drew in ext!
        assert!(runs.iter().any(|r| !r.is_ext && r.range == tiles[0].range));
        assert!(!runs.iter().any(|r| !r.is_ext && r.range == tiles[1].range));
        let comp_a = &plan_cb.index.seam_components[0];
        let comp_b = &plan_cb.index.seam_components[1];
        let covers_ext = |list: &[DrawRun], target: &Range<u32>| {
            list.iter().any(|r| r.is_ext && r.range.start <= target.start && r.range.end >= target.end)
        };
        assert!(covers_ext(&runs, &comp_a.slices[1].range), "Comp A tile-1 slice must draw");
        assert!(!covers_ext(&runs, &comp_b.slices[0].range), "Comp B tile-1 slice must stay OFF (0 309/310 split)");
        assert!(!covers_ext(&runs, &comp_b.slices[1].range), "Comp B tile-2 slice must stay OFF");

        // (2) A5-2 over-own-cap test: push eye so Tile 0 is inside cap (~4000m) while Tile 1 is 5m OVER cap (>4140m)!
        let cap1 = (2500.0 * Mode::ChunkBalanced.config().kappa_max).min(2500.0 + Mode::ChunkBalanced.config().max_extra_reach_m) + 240.0;
        let eye_over = [2450.0 - (cap1 + 5.0), 35.0, -4250.0];
        let vp_over = perspective_look_at_rh(21.0, asp, eye_over, [2450.0, 45.0, -4032.0]);
        let v_over = ViewState::from_vp(vp_over, eye_over, dim, 0.0, 1.0, false, false, 2.0, 1);
        let mut ev_over = HysteresisEvaluator::new(Mode::ChunkBalanced);
        ev_over.begin_frame(&v_over, &sky);
        assert_eq!(ev_over.decide_tile(&plan_cb.index, 1, false, &v_over, &sky), TileDecision::Skip);
        let mut runs_over = Vec::new();
        ev_over.emit_page_runs(
            &plan_cb.index, &tiles, &[true; 3], &v_over, &sky,
            |t| t.range.clone(), |_| true, |_| false, |r| runs_over.push(r),
        );
        assert!(!runs_over.iter().any(|r| r.is_ext), "NO seam slice may draw when destination tile exceeds its own cap");

        // (3) 289/308 base_near completion: when Tile 2 is in base_near and Tile 1 is within cap,
        //     Comp B immediately emits Tile 1's slice of Comp B (coalesced or standalone)!
        let mut ev_b = HysteresisEvaluator::new(Mode::ChunkBalanced);
        ev_b.begin_frame(&view, &sky);
        let mut runs_b = Vec::new();
        ev_b.emit_page_runs(
            &plan_cb.index, &tiles, &[true; 3], &view, &sky,
            |t| t.range.clone(), |_| true, |t| t.range == tiles[2].range, |r| runs_b.push(r),
        );
        assert!(covers_ext(&runs_b, &comp_b.slices[0].range), "Comp B must complete Tile 1 slice when Tile 2 is in base_near");
    }

    #[test]
    fn at5_hard_cap_entry_no_dwell_lock_and_cross_reach_voxel_isolation() {
        // Reproduces BOTH AT5 `review/AT5/witness.rs` counterexamples across all 4 seam modes!
        let add_tile = |verts: &mut Vec<RawVertex>, ix: &mut Vec<u32>, tiles: &mut Vec<RawTile>, reach: f32, quads: &[[f32; 5]]| {
            let start = ix.len() as u32;
            let mut lo = [f32::MAX; 3];
            let mut hi = [f32::MIN; 3];
            for &[x0, z0, x1, z1, h] in quads {
                let off = verts.len() as u32;
                for p in [[x0, 0.0, z0], [x0, h, z0], [x1, h, z1], [x1, 0.0, z1]] {
                    for k in 0..3 {
                        lo[k] = lo[k].min(p[k]);
                        hi[k] = hi[k].max(p[k]);
                    }
                    verts.push(RawVertex { p, paint_w: 39.0, part: CITY_PART });
                }
                ix.extend_from_slice(&[off, off + 1, off + 2, off, off + 2, off + 3]);
            }
            let center = [0.5 * (lo[0] + hi[0]), 0.5 * (lo[1] + hi[1]), 0.5 * (lo[2] + hi[2])];
            let radius = 0.5 * vec3_len([hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]]) + 0.05;
            tiles.push(RawTile { center, radius, reach, range: start..ix.len() as u32 });
        };
        let make_wall = |reach: f32, foreign: bool| {
            let (mut v, mut ix, mut t) = (Vec::new(), Vec::new(), Vec::new());
            if foreign {
                add_tile(&mut v, &mut ix, &mut t, 2500.0, &[[384.0, 0.0, 370.0, 21.0, 60.0]]);
            }
            add_tile(&mut v, &mut ix, &mut t, reach, &[[4.0, -440.0, 320.0, -440.0, 430.0], [336.0, -32.0, 384.0, 0.0, 60.0]]);
            add_tile(&mut v, &mut ix, &mut t, reach, &[[384.0, 0.0, 432.0, 32.0, 60.0]]);
            (v, ix, t)
        };
        let make_view = |z: f32, time: f32, fov: f32| {
            let eye = [408.0, 30.0, z];
            let dim = [1536, 1081];
            let sy = 1.0 / (0.5 * fov.to_radians()).tan();
            let sx = sy * 1081.0 / 1536.0;
            let vp = [-sx, 0.0, 0.0, 0.0, 0.0, sy, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, sx * eye[0], -sy * eye[1], 0.55, -eye[2]];
            ViewState::from_vp(vp, eye, dim, 0.0, 1.0, false, false, time, 1)
        };
        let sky = sunset_sky();
        let collect_quads = |plan: &PagePlan, ix_src: &[u32], tiles: &[RawTile], ev: &mut HysteresisEvaluator, v: ViewState| -> Vec<u32> {
            let mut out = Vec::new();
            ev.begin_frame(&v, &sky);
            ev.emit_page_runs(
                &plan.index, tiles, &[], &v, &sky,
                |t| t.range.clone(),
                |_| true,
                |t| vec3_len([t.center[0] - v.eye_world[0], t.center[1] - v.eye_world[1], t.center[2] - v.eye_world[2]]) <= t.reach + t.radius,
                |r| {
                    let src = if r.is_ext { &plan.ext_indices } else { ix_src };
                    for tri in src[r.range.start as usize..r.range.end as usize].chunks_exact(3) {
                        out.push(tri[0] / 4);
                    }
                },
            );
            out.sort_unstable();
            out
        };

        for mode in [Mode::ChunkBalanced, Mode::Chunk, Mode::Facade, Mode::FacadeFramed] {
            // (1) Hard-cap entry from B_gap=+2m to B_gap=-4m MUST immediately match cold (0 dwell lag)!
            let (v, ix, t) = make_wall(2500.0, false);
            let plan = prepare_page(1, 1, mode, &v, &ix, &t);
            assert_eq!(plan.index.seam_components.len(), 1);
            let cfg = mode.config();
            let cap = (cfg.kappa_max * 2500.0).min(2500.0 + cfg.max_extra_reach_m) + t[1].radius;
            for fov in [39.0f32, 21.0] {
                let mut ev = HysteresisEvaluator::new(mode);
                for (time, offset) in [(0.0f32, 2.0f32), (1.0 / 30.0, -4.0), (10.0 / 30.0, -58.0), (11.0 / 30.0, -64.0)] {
                    let view = make_view(16.0 - cap - offset, time, fov);
                    let actual = collect_quads(&plan, &ix, &t, &mut ev, view);
                    let cold = collect_quads(&plan, &ix, &t, &mut HysteresisEvaluator::new(mode), view);
                    assert_eq!(actual, cold, "AT5 #1 dwell lock on {mode:?} fov={fov} t={time:.4} offset={offset}");
                }
            }

            // (2) Foreign 2500 m tile touching shared edge MUST NOT shadow 5000 m <-> 5000 m component!
            for foreign in [false, true] {
                let (v, ix, t) = make_wall(5000.0, foreign);
                let plan = prepare_page(2, 1, mode, &v, &ix, &t);
                assert_eq!(plan.index.seam_components.len(), 1, "AT5 #2 reach shadow on {mode:?} foreign={foreign}");
                let mut ev = HysteresisEvaluator::new(mode);
                let submitted = collect_quads(&plan, &ix, &t, &mut ev, make_view(-5500.0, 0.0, 39.0));
                let expected: Vec<u32> = if foreign { vec![1, 1, 2, 2, 3, 3] } else { vec![0, 0, 1, 1, 2, 2] };
                assert_eq!(submitted, expected, "AT5 #2 missing partner slice on {mode:?} foreign={foreign}");
                assert!(ev.telemetry().extended_tris >= 2, "seam completion must report extended_tris");
            }
        }

        // (3) Pass-1/Pass-2 frustum-entry dwell sync (tour258 tile 266/286):
        // Frame 0: only low-score partner B is visible (component stays off, warm retained=false);
        // Frame 1 (dt = 1/30 < dwell_s): high-score tile A enters frustum cold and promotes in
        // Pass 1 (`DrawBase`); Pass 2 MUST immediately sync B's seam slice while B is inside cap.
        for mode in [Mode::Chunk, Mode::ChunkBalanced] {
            let (v, ix, t) = make_wall(2500.0, false);
            let plan = prepare_page(3, 1, mode, &v, &ix, &t);
            let cfg = mode.config();
            let cap = (cfg.kappa_max * 2500.0).min(2500.0 + cfg.max_extra_reach_m) + t[1].radius;
            let mut ev = HysteresisEvaluator::new(mode);
            // Frame 0: only tile 1 (B) visible, inside cap with low score -> warms seam component false.
            let v0 = make_view(16.0 - cap + 10.0, 0.0, 39.0);
            ev.begin_frame(&v0, &sky);
            let mut f0_quads = Vec::new();
            ev.emit_page_runs(
                &plan.index, &t, &[], &v0, &sky,
                |tile| tile.range.clone(),
                |tile| tile.range.start == t[1].range.start,
                |_| false,
                |r| {
                    let src = if r.is_ext { &plan.ext_indices } else { &ix };
                    for tri in src[r.range.start as usize..r.range.end as usize].chunks_exact(3) {
                        f0_quads.push(tri[0] / 4);
                    }
                },
            );
            // Frame 1: both tile 0 (A) and tile 1 (B) visible, dt = 1/30 < 0.35 s!
            let v1 = make_view(16.0 - cap + 16.0, 1.0 / 30.0, 39.0);
            let f1_quads = collect_quads(&plan, &ix, &t, &mut ev, v1);
            assert_eq!(f1_quads, vec![0, 0, 1, 1, 2, 2], "Pass-1/Pass-2 dwell desync on {mode:?}");
        }
    }

    #[test]
    fn at6_near_cap_smoothstep_precision_and_small_adjacent_wing() {
        let sky = SkyLightingState::new([-0.285, -0.038128457, -1.0], 0.0, 1.0, 0.0, 0.0);
        let add_tile = |verts: &mut Vec<RawVertex>, ix: &mut Vec<u32>, tiles: &mut Vec<RawTile>, reach: f32, quads: &[[f32; 5]]| {
            let start = ix.len() as u32;
            let mut lo = [f32::MAX; 3];
            let mut hi = [f32::MIN; 3];
            for &[x0, z0, x1, z1, h] in quads {
                let off = verts.len() as u32;
                for p in [[x0, 0.0, z0], [x0, h, z0], [x1, h, z1], [x1, 0.0, z1]] {
                    for k in 0..3 {
                        lo[k] = lo[k].min(p[k]);
                        hi[k] = hi[k].max(p[k]);
                    }
                    verts.push(RawVertex { p, paint_w: 39.0, part: CITY_PART });
                }
                ix.extend([off, off + 1, off + 2, off, off + 2, off + 3]);
            }
            tiles.push(RawTile {
                center: [0.5 * (lo[0] + hi[0]), 0.5 * (lo[1] + hi[1]), 0.5 * (lo[2] + hi[2])],
                radius: 0.5 * vec3_len([hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]]) + 0.05,
                reach,
                range: start..ix.len() as u32,
            });
        };
        let make_view = |z: f32, fov: f32| {
            let eye = [408.0, 30.0, z];
            let sy = 1.0 / (0.5 * fov.to_radians()).tan();
            let sx = sy * 1081.0 / 1536.0;
            let vp = [
                -sx, 0.0, 0.0, 0.0,
                0.0, sy, 0.0, 0.0,
                0.0, 0.0, 0.0, 1.0,
                sx * eye[0], -sy * eye[1], 0.55, -eye[2],
            ];
            ViewState::from_vp(vp, eye, [1536, 1081], 0.0, 1.0, false, false, 0.0, 1)
        };
        let collect_quads = |plan: &PagePlan, ix_src: &[u32], tiles: &[RawTile], ev: &mut HysteresisEvaluator, v: ViewState| -> Vec<u32> {
            let mut out = Vec::new();
            ev.begin_frame(&v, &sky);
            ev.emit_page_runs(
                &plan.index, tiles, &[], &v, &sky,
                |t| t.range.clone(),
                |_| true,
                |t| vec3_len([t.center[0] - v.eye_world[0], t.center[1] - v.eye_world[1], t.center[2] - v.eye_world[2]]) <= t.reach + t.radius,
                |r| {
                    let src = if r.is_ext { &plan.ext_indices } else { ix_src };
                    for tri in src[r.range.start as usize..r.range.end as usize].chunks_exact(3) {
                        out.push(tri[0] / 4);
                    }
                },
            );
            out.sort_unstable();
            out
        };

        // (1) AT6 near-cap smoothstep precision: 0.01 m & 0.10 m inside max_cut must NEVER zero out!
        for mode in [Mode::ChunkBalanced, Mode::Chunk, Mode::Facade, Mode::FacadeFramed] {
            let (mut v, mut ix, mut t) = (Vec::new(), Vec::new(), Vec::new());
            add_tile(&mut v, &mut ix, &mut t, 2500.0, &[[4.0, -440.0, 320.0, -440.0, 430.0], [336.0, -32.0, 384.0, 0.0, 60.0]]);
            add_tile(&mut v, &mut ix, &mut t, 2500.0, &[[384.0, 0.0, 432.0, 32.0, 60.0]]);
            let plan = prepare_page(10, 1, mode, &v, &ix, &t);
            let cfg = mode.config();
            let sc = ContinuousFacadeModel::new(cfg);
            let cap = (cfg.kappa_max * 2500.0).min(2500.0 + cfg.max_extra_reach_m) + t[1].radius;
            for inward in [-1.0f32, 0.01, 0.10, 0.50, 1.0] {
                let view = make_view(16.0 - (cap - inward), 21.0);
                let b = sc.score(&plan.index.descriptors[1], &view, &sky);
                let drawn = collect_quads(&plan, &ix, &t, &mut HysteresisEvaluator::new(mode), view);
                if inward < 0.0 {
                    assert!(!b.hard_eligible && b.w_dist == 0.0 && b.score == 0.0);
                    assert!(!drawn.contains(&2));
                } else {
                    assert!(b.dist_center_m < cap && b.w_dist > 0.0 && b.score > 0.0 && b.hard_eligible,
                        "AT6 near-cap zeroing on {mode:?} inward={inward}: {b:?}");
                    assert!(drawn.contains(&2), "AT6 near-cap missing partner on {mode:?} inward={inward}");
                }
            }
        }

        // (2) AT6 shared-edge 480 m² wing retained across ALL 4 seam modes while unconnected 480 m² stays Base.
        for mode in [Mode::ChunkBalanced, Mode::Chunk, Mode::Facade, Mode::FacadeFramed] {
            for width in [8.0f32, 9.0] {
                let (mut v, mut ix, mut t) = (Vec::new(), Vec::new(), Vec::new());
                add_tile(&mut v, &mut ix, &mut t, 2500.0, &[[4.0, -440.0, 320.0, -440.0, 430.0], [336.0, -32.0, 384.0, 0.0, 60.0]]);
                add_tile(&mut v, &mut ix, &mut t, 2500.0, &[[384.0, 0.0, 384.0 + width, 0.0, 60.0]]);
                let plan = prepare_page(11, 1, mode, &v, &ix, &t);
                assert_eq!(plan.index.seam_components.len(), 1, "AT6 480m² wing dropped on {mode:?} w={width}");
                let drawn = collect_quads(&plan, &ix, &t, &mut HysteresisEvaluator::new(mode), make_view(-2750.0, 39.0));
                assert_eq!(drawn, vec![0, 0, 1, 1, 2, 2], "AT6 wing omitted on {mode:?} w={width}");
                if mode.uses_sidecar() && width == 8.0 {
                    assert!(!plan.index.descriptors[1].is_extensible(), "standalone <500m² tile must remain non-extensible");
                }
            }
            // Unconnected 480 m² tile in Facade/FacadeFramed must NOT extend on its own!
            if mode.uses_sidecar() {
                let (mut v, mut ix, mut t) = (Vec::new(), Vec::new(), Vec::new());
                add_tile(&mut v, &mut ix, &mut t, 2500.0, &[[400.0, 0.0, 408.0, 0.0, 60.0]]);
                let plan = prepare_page(12, 1, mode, &v, &ix, &t);
                assert_eq!(plan.index.seam_components.len(), 0);
                let drawn = collect_quads(&plan, &ix, &t, &mut HysteresisEvaluator::new(mode), make_view(-2750.0, 39.0));
                assert!(drawn.is_empty(), "isolated 480m² tile must not extend in {mode:?}");
            }
        }
    }

    #[test]
    fn at7_10cm_gap_no_false_link_no_reverse_block_and_live_reload_switches() {
        let sky = SkyLightingState::new([-0.285, -0.038128457, -1.0], 0.0, 1.0, 0.0, 0.0);
        let add_tile = |verts: &mut Vec<RawVertex>, ix: &mut Vec<u32>, tiles: &mut Vec<RawTile>, reach: f32, quads: &[[f32; 5]]| {
            let start = ix.len() as u32;
            let mut lo = [f32::MAX; 3];
            let mut hi = [f32::MIN; 3];
            for &[x0, z0, x1, z1, h] in quads {
                let off = verts.len() as u32;
                for p in [[x0, 0.0, z0], [x0, h, z0], [x1, h, z1], [x1, 0.0, z1]] {
                    for k in 0..3 { lo[k] = lo[k].min(p[k]); hi[k] = hi[k].max(p[k]); }
                    verts.push(RawVertex { p, paint_w: 39.0, part: CITY_PART });
                }
                ix.extend([off, off + 1, off + 2, off, off + 2, off + 3]);
            }
            tiles.push(RawTile {
                center: [0.5 * (lo[0] + hi[0]), 0.5 * (lo[1] + hi[1]), 0.5 * (lo[2] + hi[2])],
                radius: 0.5 * vec3_len([hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]]) + 0.05,
                reach,
                range: start..ix.len() as u32,
            });
        };
        let make_view = |z: f32| {
            let eye = [408.0, 30.0, z];
            let sy = 1.0 / (0.5 * 39.0f32.to_radians()).tan();
            let sx = sy * 1081.0 / 1536.0;
            let vp = [
                -sx, 0.0, 0.0, 0.0,
                0.0, sy, 0.0, 0.0,
                0.0, 0.0, 0.0, 1.0,
                sx * eye[0], -sy * eye[1], 0.55, -eye[2],
            ];
            ViewState::from_vp(vp, eye, [1536, 1081], 0.0, 1.0, false, false, 0.0, 1)
        };
        let collect = |plan: &PagePlan, ix_src: &[u32], tiles: &[RawTile], mode: Mode, v: ViewState| -> Vec<u32> {
            let mut ev = HysteresisEvaluator::new(mode);
            let mut out = Vec::new();
            ev.begin_frame(&v, &sky);
            ev.emit_page_runs(
                &plan.index, tiles, &[], &v, &sky,
                |t| t.range.clone(),
                |_| true,
                |t| vec3_len([t.center[0] - v.eye_world[0], t.center[1] - v.eye_world[1], t.center[2] - v.eye_world[2]]) <= t.reach + t.radius,
                |r| {
                    let src = if r.is_ext { &plan.ext_indices } else { ix_src };
                    for tri in src[r.range.start as usize..r.range.end as usize].chunks_exact(3) {
                        out.push(tri[0] / 4);
                    }
                },
            );
            out.sort_unstable();
            out
        };

        // (1) AT7 10 cm gap (and 1 cm gap, 12.51 cm gap) MUST NOT link or reverse-block A!
        for mode in [Mode::ChunkBalanced, Mode::Chunk, Mode::Facade, Mode::FacadeFramed] {
            for width in [8.0f32, 48.0] {
                for gap in [0.0f32, 0.01, 0.10, 0.1251] {
                    let (mut v, mut ix, mut t) = (Vec::new(), Vec::new(), Vec::new());
                    add_tile(&mut v, &mut ix, &mut t, 2500.0, &[[4.0, -440.0, 320.0, -440.0, 430.0], [336.0, -32.0, 384.0, 0.0, 60.0]]);
                    add_tile(&mut v, &mut ix, &mut t, 2500.0, &[[384.0, gap, 384.0 + width, gap, 60.0]]);
                    let plan = prepare_page(20, 1, mode, &v, &ix, &t);
                    let cfg = mode.config();
                    let cap = (cfg.kappa_max * 2500.0).min(2500.0 + cfg.max_extra_reach_m) + t[1].radius;
                    let near = collect(&plan, &ix, &t, mode, make_view(-2750.0));
                    let far = collect(&plan, &ix, &t, mode, make_view(-cap - 2.0));
                    if gap == 0.0 {
                        assert_eq!(plan.index.seam_components.len(), 1, "shared edge must connect {mode:?} w={width}");
                        assert!(near.contains(&2), "shared-edge wing must draw near {mode:?} w={width}");
                        if mode.uses_sidecar() {
                            assert!(!far.contains(&1), "shared-edge component gated when B outside cap {mode:?}");
                        }
                    } else {
                        assert_eq!(plan.index.seam_components.len(), 0, "AT7 false link at gap={gap} {mode:?} w={width}");
                        if width == 8.0 && mode.uses_sidecar() {
                            assert!(!near.contains(&2), "unconnected 480m² wing must not be pulled in at gap={gap}");
                        }
                        assert!(far.contains(&1), "AT7 reverse-blocking of A at gap={gap} {mode:?} w={width}");
                    }
                }
            }
        }

        // (2) Single-point corner touch (only 1 shared corner, NO shared edge) MUST NOT link!
        for mode in [Mode::Facade, Mode::FacadeFramed] {
            let (mut v, mut ix, mut t) = (Vec::new(), Vec::new(), Vec::new());
            // Quad 1 top-right corner at (384, 60, 0), bottom-right at (384, 0, 0).
            // Quad 2 sits at y in [60, 120] touching ONLY single point (384, 60, 0)!
            add_tile(&mut v, &mut ix, &mut t, 2500.0, &[[4.0, -440.0, 320.0, -440.0, 430.0], [336.0, -32.0, 384.0, 0.0, 60.0]]);
            let start = ix.len() as u32;
            let off = v.len() as u32;
            for p in [[384.0, 60.0, 0.0], [384.0, 120.0, 0.0], [392.0, 120.0, 0.0], [392.0, 60.0, 0.0]] {
                v.push(RawVertex { p, paint_w: 39.0, part: CITY_PART });
            }
            ix.extend([off, off + 1, off + 2, off, off + 2, off + 3]);
            t.push(RawTile { center: [388.0, 90.0, 0.0], radius: 31.0, reach: 2500.0, range: start..ix.len() as u32 });
            let plan = prepare_page(21, 1, mode, &v, &ix, &t);
            assert_eq!(plan.index.seam_components.len(), 0, "single-point corner touch must not form seam on {mode:?}");
        }

        // (3) AT7 sibling exclusions (A6R5..A6R8, B_WINDOW) + same-process live reload.
        for sibling in ["SKY261_A6R5", "SKY261_A6R6", "SKY261_A6R7", "SKY261_A6R8", "SKY261_B_WINDOW"] {
            let r = resolve_mode_from_lookup(|k| {
                if k == "SKY261_A5" { Some("facade".to_string()) }
                else if k == sibling { Some("group+far".to_string()) }
                else { None }
            });
            assert_eq!(r, (Mode::Off, Some(sibling), false), "AT7 missing exclusion for {sibling}");
        }
    }

    #[test]
    fn at8_collinear_tjunction_subsegment_overlap_and_negative_controls() {
        let sky = SkyLightingState::new([-0.285, -0.038128457, -1.0], 0.0, 1.0, 0.0, 0.0);
        let add_tile = |verts: &mut Vec<RawVertex>, ix: &mut Vec<u32>, tiles: &mut Vec<RawTile>, reach: f32, quads: &[[f32; 5]]| {
            let start = ix.len() as u32;
            let mut lo = [f32::MAX; 3];
            let mut hi = [f32::MIN; 3];
            for &[x0, z0, x1, z1, h] in quads {
                let off = verts.len() as u32;
                for p in [[x0, 0.0, z0], [x0, h, z0], [x1, h, z1], [x1, 0.0, z1]] {
                    for k in 0..3 { lo[k] = lo[k].min(p[k]); hi[k] = hi[k].max(p[k]); }
                    verts.push(RawVertex { p, paint_w: 39.0, part: CITY_PART });
                }
                ix.extend([off, off + 1, off + 2, off, off + 2, off + 3]);
            }
            tiles.push(RawTile {
                center: [0.5 * (lo[0] + hi[0]), 0.5 * (lo[1] + hi[1]), 0.5 * (lo[2] + hi[2])],
                radius: 0.5 * vec3_len([hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]]) + 0.05,
                reach,
                range: start..ix.len() as u32,
            });
        };
        let make_view = |z: f32| {
            let eye = [408.0, 30.0, z];
            let sy = 1.0 / (0.5 * 39.0f32.to_radians()).tan();
            let sx = sy * 1081.0 / 1536.0;
            let vp = [
                -sx, 0.0, 0.0, 0.0,
                0.0, sy, 0.0, 0.0,
                0.0, 0.0, 0.0, 1.0,
                sx * eye[0], -sy * eye[1], 0.55, -eye[2],
            ];
            ViewState::from_vp(vp, eye, [1536, 1081], 0.0, 1.0, false, false, 0.0, 1)
        };
        let collect = |plan: &PagePlan, ix_src: &[u32], tiles: &[RawTile], mode: Mode, v: ViewState| -> Vec<u32> {
            let mut ev = HysteresisEvaluator::new(mode);
            let mut out = Vec::new();
            ev.begin_frame(&v, &sky);
            ev.emit_page_runs(
                &plan.index, tiles, &[], &v, &sky,
                |t| t.range.clone(),
                |_| true,
                |t| vec3_len([t.center[0] - v.eye_world[0], t.center[1] - v.eye_world[1], t.center[2] - v.eye_world[2]]) <= t.reach + t.radius,
                |r| {
                    let src = if r.is_ext { &plan.ext_indices } else { ix_src };
                    for tri in src[r.range.start as usize..r.range.end as usize].chunks_exact(3) {
                        out.push(tri[0] / 4);
                    }
                },
            );
            out.sort_unstable();
            out
        };

        // (1) Exact AT8 `extra.inc` T-junction: 60 m shared edge split at midpoint y=30 m on B!
        for mode in [Mode::ChunkBalanced, Mode::Chunk, Mode::Facade, Mode::FacadeFramed] {
            for split in [false, true] {
                let (mut v, mut ix, mut t) = (Vec::new(), Vec::new(), Vec::new());
                add_tile(&mut v, &mut ix, &mut t, 2500.0, &[[4.0, -440.0, 320.0, -440.0, 430.0], [336.0, -32.0, 384.0, 0.0, 60.0]]);
                add_tile(&mut v, &mut ix, &mut t, 2500.0, &[[384.0, 0.0, 392.0, 0.0, 60.0]]);
                if split {
                    let mut mid = v[8];
                    mid.p[1] = 30.0;
                    v.push(mid);
                    ix.truncate(12);
                    ix.extend([8, 12, 10, 12, 9, 10, 8, 10, 11]);
                    t[1].range.end = 21;
                }
                let plan = prepare_page(30, 1, mode, &v, &ix, &t);
                assert_eq!(plan.index.seam_components.len(), 1, "AT8 T-junction lost on {mode:?} split={split}");
                let drawn = collect(&plan, &ix, &t, mode, make_view(-2750.0));
                let expected = if split { vec![0, 0, 1, 1, 2, 2, 3] } else { vec![0, 0, 1, 1, 2, 2] };
                assert_eq!(drawn, expected, "AT8 T-junction missing B tris on {mode:?} split={split}");
            }
        }

        // (2) Strictly interior sub-segment ([20, 40] inside [0, 60], ZERO shared endpoints) connects,
        //     while 10 cm gap with midpoint split STILL stays strictly disconnected (seams == 0)!
        for gap in [0.0f32, 0.01, 0.10] {
            let (mut v, mut ix, mut t) = (Vec::new(), Vec::new(), Vec::new());
            add_tile(&mut v, &mut ix, &mut t, 2500.0, &[[4.0, -440.0, 320.0, -440.0, 430.0], [336.0, -32.0, 384.0, 0.0, 60.0]]);
            let start = ix.len() as u32;
            let off = v.len() as u32;
            for p in [[384.0, 20.0, gap], [384.0, 40.0, gap], [392.0, 40.0, gap], [392.0, 20.0, gap]] {
                v.push(RawVertex { p, paint_w: 39.0, part: CITY_PART });
            }
            ix.extend([off, off + 1, off + 2, off, off + 2, off + 3]);
            t.push(RawTile { center: [388.0, 30.0, gap], radius: 11.0, reach: 2500.0, range: start..ix.len() as u32 });
            let plan = prepare_page(31, 1, Mode::Facade, &v, &ix, &t);
            assert_eq!(
                plan.index.seam_components.len(),
                usize::from(gap == 0.0),
                "AT8 interior sub-segment vs gap={gap} mismatch"
            );
        }

        // (3) Diagonal 3D T-junction at x = 4000 m (verifies zero world-origin lever-arm error!).
        {
            let (mut v, mut ix, mut t) = (Vec::new(), Vec::new(), Vec::new());
            let base = [4000.0f32, 10.0, -3500.0];
            // Tile 0: diagonal edge from base to base + (30, 40, 20)
            let p0 = base;
            let p1 = [base[0] + 30.0, base[1] + 40.0, base[2] + 20.0];
            let p2 = [base[0] + 30.0, base[1] + 40.0, base[2] - 20.0];
            v.extend([p0, p1, p2].map(|p| RawVertex { p, paint_w: 39.0, part: CITY_PART }));
            ix.extend([0, 1, 2]);
            t.push(RawTile { center: [4015.0, 30.0, -3500.0], radius: 40.0, reach: 2500.0, range: 0..3 });
            // Tile 1: sub-segment from 25% to 75% along p0..p1 (zero shared endpoints, 4 km from origin!)
            let q0 = [p0[0] + 7.5, p0[1] + 10.0, p0[2] + 5.0];
            let q1 = [p0[0] + 22.5, p0[1] + 30.0, p0[2] + 15.0];
            let q2 = [q1[0] + 10.0, q1[1], q1[2] + 10.0];
            v.extend([q0, q1, q2].map(|p| RawVertex { p, paint_w: 39.0, part: CITY_PART }));
            ix.extend([3, 4, 5]);
            t.push(RawTile { center: [4020.0, 30.0, -3485.0], radius: 30.0, reach: 2500.0, range: 3..6 });
            let plan = prepare_page(32, 1, Mode::Facade, &v, &ix, &t);
            assert_eq!(plan.index.seam_components.len(), 1, "diagonal 3D T-junction at 4 km failed");
        }
    }

    #[test]
    fn at8_backing_anchored_corner_positive_and_alley_negative_controls() {
        // Helper to push a vertical outward-wound quad from (x0,z0) to (x1,z1) height [y0,y1]:
        // With right-handed `(v1-v0)x(v2-v0)` where v0=(x0,y0,z0), v1=(x1,y0,z1), v2=(x1,y1,z1),
        // normal is `(z0-z1, 0, x1-x0)` (pointing to the right of (x0,z0)->(x1,z1) in XZ? Let's
        // check: e1=(dx,0,dz), e2=(dx,h,dz) -> e1 x e2 = (-h*dz, 0, h*dx)!).
        let push_quad = |v: &mut Vec<RawVertex>,
                         ix: &mut Vec<u32>,
                         x0: f32,
                         z0: f32,
                         x1: f32,
                         z1: f32,
                         y0: f32,
                         y1: f32,
                         pw: f32| {
            let off = v.len() as u32;
            for p in [[x0, y0, z0], [x1, y0, z1], [x1, y1, z1], [x0, y1, z0]] {
                v.push(RawVertex { p, paint_w: pw, part: CITY_PART });
            }
            ix.extend([off, off + 1, off + 2, off, off + 2, off + 3]);
        };
        let push_tile = |v: &[RawVertex], ix: &[u32], t: &mut Vec<RawTile>, reach: f32, start: u32| {
            let mut lo = [f32::MAX; 3];
            let mut hi = [f32::MIN; 3];
            for &id in &ix[start as usize..] {
                let p = v[id as usize].p;
                for k in 0..3 {
                    lo[k] = lo[k].min(p[k]);
                    hi[k] = hi[k].max(p[k]);
                }
            }
            let c = [(lo[0] + hi[0]) * 0.5, (lo[1] + hi[1]) * 0.5, (lo[2] + hi[2]) * 0.5];
            let r = ((hi[0] - lo[0]).powi(2) + (hi[1] - lo[1]).powi(2) + (hi[2] - lo[2]).powi(2)).sqrt() * 0.5 + 0.1;
            t.push(RawTile { center: c, radius: r, reach, range: start..ix.len() as u32 });
        };

        // (1) Positive control (real Kovik 289/308 corner geometry):
        // Permanent backing (reach=10000, pw=4.25) has TWO walls sharing exact corner edge (0, 20..40, 0):
        //   BackA: (-10, 0) -> (0, 0), outward normal (0, 0, +1)
        //   BackB: (0, 0) -> (0, -10), outward normal (+1, 0, 0)
        // Two 2500 m glass panels extruded +5.4 cm outward along their respective normals:
        //   SkinA (tile 0): (-10, 0.054) -> (0, 0.054), outward normal (0, 0, +1)
        //   SkinB (tile 1): (0.054, 0) -> (0.054, -10), outward normal (+1, 0, 0)
        // Corner gap between SkinA and SkinB is sqrt(0.054^2 + 0.054^2) = 7.64 cm (no shared edge!).
        {
            let (mut v, mut ix, mut t) = (Vec::new(), Vec::new(), Vec::new());
            let s0 = ix.len() as u32;
            push_quad(&mut v, &mut ix, -10.0, 0.054, 0.0, 0.054, 24.0, 36.0, 32.25);
            push_tile(&v, &ix, &mut t, 2500.0, s0);
            let s1 = ix.len() as u32;
            push_quad(&mut v, &mut ix, 0.054, 0.0, 0.054, -10.0, 24.0, 36.0, 32.25);
            push_tile(&v, &ix, &mut t, 2500.0, s1);
            let s2 = ix.len() as u32;
            push_quad(&mut v, &mut ix, -10.0, 0.0, 0.0, 0.0, 20.0, 40.0, 4.25);
            push_quad(&mut v, &mut ix, 0.0, 0.0, 0.0, -10.0, 20.0, 40.0, 4.25);
            push_tile(&v, &ix, &mut t, 10000.0, s2);
            for mode in [Mode::Facade, Mode::FacadeFramed, Mode::ChunkBalanced, Mode::Chunk] {
                let plan = prepare_page(33, 1, mode, &v, &ix, &t);
                assert_eq!(plan.index.seam_components.len(), 1, "{mode:?} shared backing corner must link");
            }
        }

        // (2) Negative control A: TWO separate buildings 10 cm apart SIDE-BY-SIDE, BOTH having
        //     permanent backing shells -> MUST NOT link (seams == 0)!
        {
            let (mut v, mut ix, mut t) = (Vec::new(), Vec::new(), Vec::new());
            // Building A: corner at (0, 0), walls (-10,0)->(0,0) and (0,0)->(0,-10)
            let s0 = ix.len() as u32;
            push_quad(&mut v, &mut ix, -10.0, 0.054, 0.0, 0.054, 24.0, 36.0, 32.25);
            push_tile(&v, &ix, &mut t, 2500.0, s0);
            // Building B: starts 10 cm away at x = +0.10, extends to x = +10.10, same normal (0,0,+1)
            let s1 = ix.len() as u32;
            push_quad(&mut v, &mut ix, 0.10, 0.054, 10.10, 0.054, 24.0, 36.0, 32.25);
            push_tile(&v, &ix, &mut t, 2500.0, s1);
            // Separate permanent backing shells for Building A (x<=0) and Building B (x>=0.10)
            let s2 = ix.len() as u32;
            push_quad(&mut v, &mut ix, -10.0, 0.0, 0.0, 0.0, 20.0, 40.0, 4.25);
            push_quad(&mut v, &mut ix, 0.0, 0.0, 0.0, -10.0, 20.0, 40.0, 4.25);
            push_quad(&mut v, &mut ix, 0.10, 0.0, 10.10, 0.0, 20.0, 40.0, 4.25);
            push_quad(&mut v, &mut ix, 0.10, -10.0, 0.10, 0.0, 20.0, 40.0, 4.25);
            push_tile(&v, &ix, &mut t, 10000.0, s2);
            for mode in [Mode::Facade, Mode::FacadeFramed, Mode::ChunkBalanced, Mode::Chunk] {
                let plan = prepare_page(34, 1, mode, &v, &ix, &t);
                assert_eq!(plan.index.seam_components.len(), 0, "{mode:?} side-by-side 10cm alley buildings must NOT link");
            }
        }

        // (3) Negative control B: TWO separate buildings 10 cm apart FACING EACH OTHER across an
        //     alley (opposite outward normals), BOTH with permanent backing shells -> MUST NOT link!
        {
            let (mut v, mut ix, mut t) = (Vec::new(), Vec::new(), Vec::new());
            // Building A: corner at (0, 0), front skin at z = +0.054 facing +Z
            let s0 = ix.len() as u32;
            push_quad(&mut v, &mut ix, -10.0, 0.054, 0.0, 0.054, 24.0, 36.0, 32.25);
            push_tile(&v, &ix, &mut t, 2500.0, s0);
            // Building B: directly across a 10 cm alley at z = +0.154 facing -Z (opposite winding!)
            let s1 = ix.len() as u32;
            push_quad(&mut v, &mut ix, 0.0, 0.154, -10.0, 0.154, 24.0, 36.0, 32.25);
            push_tile(&v, &ix, &mut t, 2500.0, s1);
            // Separate permanent backing shells for A (z=0) and B (z=0.208)
            let s2 = ix.len() as u32;
            push_quad(&mut v, &mut ix, -10.0, 0.0, 0.0, 0.0, 20.0, 40.0, 4.25);
            push_quad(&mut v, &mut ix, 0.0, 0.0, 0.0, -10.0, 20.0, 40.0, 4.25);
            push_quad(&mut v, &mut ix, 0.0, 0.208, -10.0, 0.208, 20.0, 40.0, 4.25);
            push_quad(&mut v, &mut ix, 0.0, 10.208, 0.0, 0.208, 20.0, 40.0, 4.25);
            push_tile(&v, &ix, &mut t, 10000.0, s2);
            for mode in [Mode::Facade, Mode::FacadeFramed, Mode::ChunkBalanced, Mode::Chunk] {
                let plan = prepare_page(35, 1, mode, &v, &ix, &t);
                assert_eq!(plan.index.seam_components.len(), 0, "{mode:?} opposite-facing 10cm alley buildings must NOT link");
            }
        }
    }
}
