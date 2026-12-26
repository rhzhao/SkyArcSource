//! Pluggable continuous facade/chunk importance model for SkyArc Dev (Arc07-261 A5).
//!
//! Pure `std` Rust (zero external crates, zero GPU, zero image/pixel inputs).
//! Selects distant glass (`k ∈ {32, 37, 49, 59, 63}`) and exterior facade
//! cladding (`k ∈ {38..=45, 64}`) detail chunks (or partitioned facade-skin
//! sub-chunks) beyond their nominal 2.5 km / 5 km detail reach using:
//!   1. Distance & bounded local extension envelope (never extends city-wide reach),
//!   2. Camera FOV & viewport focal scale (derived analytically from `vp` & `dim`),
//!   3. Rotation-invariant projected facade area via Cauchy-Schwarz normal tensors,
//!   4. Surface orientation (grazing Fresnel sky reflection & sun/sky alignment),
//!   5. Sky/period lighting contrast & analytical atmospheric fog transmittance,
//!   6. Co-located procedural-window backing risk & triangle-efficiency anti-clutter,
//!   7. Per-tile Schmitt-trigger hysteresis + dwell + discontinuity/version reset.
//!
//! Default policy (`SKY261_A5` unset or `"0"`) is `Mode::Off`, leaving Dev 259
//! completely unchanged. Any non-finite input or descriptor mismatch fails
//! closed back to the exact base distance predicate.

use std::collections::HashMap;
use std::ops::Range;
use std::sync::OnceLock;

/// Architectural city surface part tag after `Mesh::cluster` restores detail tags.
pub const CITY_PART: f32 = 3.5;

/// Minimum clamping distance (metres) when the camera is inside a tile sphere.
const MIN_EFFECTIVE_DIST_M: f32 = 50.0;

/// Maximum base reach eligible for selective local extension (excludes 10 km shells & INF).
const MAX_ELIGIBLE_BASE_REACH_M: f32 = 8500.0;

/// Runtime mode controlled by `SKY261_A5`.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Mode {
    /// Disabled (default): exact Dev 259 behavior, zero mesh or draw changes.
    Off,
    /// Whole-chunk continuous importance (zero geometry split, maximum object integrity).
    Chunk,
    /// Tighter-budget whole-chunk profile (fewer extended chunks, lower triangle overhead).
    ChunkTight,
    /// Sub-chunk facade-skin partitioning (glass + exterior cladding kept atomic;
    /// minor non-facade clutter stays at original reach).
    Facade,
    /// Sub-chunk facade-skin + coupled frames/mullions/liners (`k ∈ {33, 34, 35}`).
    FacadeFramed,
    /// Mac test-only null control: evaluates full model & telemetry, forces base decision.
    #[cfg(all(test, target_os = "macos"))]
    Null,
    /// Mac test-only falsification fault: deliberately inverts facade vs clutter selection.
    #[cfg(all(test, target_os = "macos"))]
    FaultInvert,
}

impl Mode {
    pub fn is_active(self) -> bool {
        self != Self::Off
    }

    pub fn partitions_mesh(self) -> bool {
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

/// Reads `SKY261_A5` once per process; defaults to `Mode::Off` on unset or invalid value.
pub fn mode_from_env() -> Mode {
    static MODE: OnceLock<Mode> = OnceLock::new();
    *MODE.get_or_init(|| {
        let raw = std::env::var_os("SKY261_A5").map(|v| v.to_string_lossy().into_owned());
        Mode::parse(raw.as_deref()).unwrap_or_else(|| {
            eprintln!("SKY261_A5={raw:?} is unrecognized; A5 facade importance stays Off");
            Mode::Off
        })
    })
}

/// Material role for city triangles (`scene.wgsl` & `district.wgsl` material codes).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum MaterialClass {
    /// Glazing sheets, framed glass, soft-sky glazing, curtain-wall glazing.
    Glass,
    /// Exterior architectural cladding / masonry / brick / slate / fins / timber / metal seams.
    Cladding,
    /// Facade metal mullions, shadow-box liners, dark frames (`k = 33, 34, 35`).
    Frame,
    /// Procedural-window backing walls (`k = 1..=5`, vertical faces).
    ProceduralBacking,
    /// Roads, paving, roofs, props, foliage, signs, plain `k = 0`, non-city parts.
    Other,
}

/// Classifies a triangle vertex using the exact material codes of `scene.wgsl` / `district.wgsl`.
#[inline]
pub fn classify_material(part: f32, paint_w: f32, normal_y_abs: f32) -> MaterialClass {
    if (part - CITY_PART).abs() > 0.04 || !paint_w.is_finite() {
        return MaterialClass::Other;
    }
    let k = paint_w.round() as i32;
    match k {
        32 | 37 | 49 | 59 | 63 => MaterialClass::Glass,
        38..=45 | 64 => MaterialClass::Cladding,
        33..=35 => MaterialClass::Frame,
        1..=5 if normal_y_abs < 0.58 => MaterialClass::ProceduralBacking,
        _ => MaterialClass::Other,
    }
}

/// Role of a tile/sub-tile within a city page.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum TileLayer {
    /// `reach == INF` or structural shell (`reach >= 8500 m`): never altered by A5.
    Base,
    /// Unpartitioned finite-reach detail tile (`Mode::Chunk` / `ChunkTight`).
    WholeChunk,
    /// Partitioned facade-skin sub-tile (glass + exterior cladding [+ optional frames]).
    FacadeSkin,
    /// Partitioned minor-detail sub-tile: stays strictly at original `base_reach`.
    MinorDetail,
}

/// Symmetric 3x3 area-weighted second-moment normal tensor:
/// `M = sum_t A_t * (n_t * n_t^T)` stored as `[xx, yy, zz, xy, xz, yz]`.
///
/// For any unit direction `v`, Cauchy-Schwarz guarantees:
/// `sum_t A_t |n_t · v| <= sqrt(total_area * (v^T M v))`,
/// with equality for coplanar facades, 100% rotational invariance, and zero
/// triangle-winding sign sensitivity (matching two-sided `district_normal`).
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

    /// Rotation-invariant Cauchy-Schwarz projected area `sqrt(A * v^T M v)` in m².
    #[inline]
    pub fn projected_area(&self, unit_dir: [f32; 3]) -> f32 {
        if self.total_area <= 0.0 {
            return 0.0;
        }
        (self.total_area * self.quad_form(unit_dir)).sqrt()
    }

    /// RMS directional cosine `sqrt((v^T M v) / A) ∈ [0, 1]`.
    #[inline]
    pub fn rms_cos(&self, unit_dir: [f32; 3]) -> f32 {
        if self.total_area <= 1e-6 {
            return 0.0;
        }
        (self.quad_form(unit_dir) / self.total_area).sqrt().clamp(0.0, 1.0)
    }

    /// Fraction of surface area that is vertical (1 - M_yy / A) ∈ [0, 1].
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

/// Static precomputed per-tile geometric & material descriptor (built once at upload).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct ChunkDescriptor {
    pub layer: TileLayer,
    pub center: [f32; 3],
    pub radius: f32,
    pub base_reach: f32,
    pub tri_count: u32,
    pub glass: NormalTensor,
    pub cladding: NormalTensor,
    pub frame: NormalTensor,
    /// Co-located higher-reach procedural-window (`k=1..5`) vertical backing risk ∈ [0, 1].
    pub backing_proc_risk: f32,
    /// Facade area (glass + cladding) per triangle (m²/tri) for anti-clutter weighting.
    pub facade_m2_per_tri: f32,
    /// True iff all source vertices and bounds were finite and validated.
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
            tri_count,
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
            && matches!(self.layer, TileLayer::WholeChunk | TileLayer::FacadeSkin)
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
    /// Horizontal & vertical focal lengths in pixels: `0.5 * W * ||row0(vp)||`, `0.5 * H * ||row1(vp)||`.
    pub focal_px_x: f32,
    pub focal_px_y: f32,
    pub viewport_px: [u32; 2],
    /// Weather visibility cutoff in metres (`0.0` = clear/unlimited).
    pub visibility_m: f32,
    /// Existing Dev `detail_range` scale (`1.0` in flight / settled map; `< 1.0` in map drag).
    pub detail_range: f32,
    /// True during map interactive drag preview (A5 stays inactive).
    pub preview: bool,
    /// True in economy mode (A5 stays inactive).
    pub economy: bool,
    /// Simulation time in seconds (`Sample::time`).
    pub sim_time_s: f32,
    /// Dynamic-world scene version epoch; changes flush hysteresis deterministically.
    pub scene_version: u64,
}

impl ViewState {
    /// Extracts `forward` and `(focal_px_x, focal_px_y)` directly from a column-major
    /// `vp = proj * view` matrix (RH infinite reverse-Z or standard perspective) and viewport `[W, H]`.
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
        // In column-major 4x4: element (row r, col c) is vp_cols[c * 4 + r].
        let row0 = [vp_cols[0], vp_cols[4], vp_cols[8]];
        let row1 = [vp_cols[1], vp_cols[5], vp_cols[9]];
        // In RH perspective (both standard and infinite reverse-Z), row 3 is (0, 0, -1, 0) * V,
        // so its spatial part (vp[3], vp[7], vp[11]) points directly along the camera forward axis!
        let row3 = [vp_cols[3], vp_cols[7], vp_cols[11]];

        let r0_len = vec3_len(row0);
        let r1_len = vec3_len(row1);
        let fwd = vec3_normalize(row3).unwrap_or([0.0, 0.0, 0.0]);
        let focal_px_x = 0.5 * viewport_px[0] as f32 * r0_len;
        let focal_px_y = 0.5 * viewport_px[1] as f32 * r1_len;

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
        }
    }

    pub fn is_valid(&self) -> bool {
        self.eye_world.iter().all(|v| v.is_finite())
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

    /// Resolution-normalized angular focal scale (reference-1000p pixels² per steradian).
    /// Scales quadratically with `cot(vfov / 2)` (so telephoto zoom automatically increases
    /// importance and wide FOV reduces it), while keeping only a mild sub-linear dependence
    /// (`H^0.35`) on raw pixel height so Retina/4K does not explode triangle budgets.
    #[inline]
    pub fn ref_px2_per_sr(&self) -> f32 {
        let w = self.viewport_px[0] as f32;
        let h = self.viewport_px[1] as f32;
        let cot_x = (2.0 * self.focal_px_x / w).max(0.05);
        let cot_y = (2.0 * self.focal_px_y / h).max(0.05);
        let h_clamped = h.clamp(480.0, 3000.0);
        let h_eff = 1000.0 * (h_clamped / 1000.0).powf(0.35);
        let half_ref = 0.5 * h_eff;
        // Geometric mean of horizontal/vertical angular cotangent preserves aspect fairness.
        (half_ref * half_ref) * (cot_x * cot_y)
    }
}

/// Analytical sky & period lighting state (derived from `TimeOfDay::look()` and weather).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct SkyLightingState {
    pub sun_dir: [f32; 3],
    pub sun_intensity: f32,
    pub purple_sky: f32,
    /// `climate.x`: 0 = clear, 1 = overcast/coastal haze, >1 = storm.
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
            sun_dir: vec3_normalize(sun_dir).unwrap_or([0.0, 1.0, 0.0]),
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

    /// Compact key identifying lighting-regime transitions for hysteresis continuity.
    pub fn regime_key(&self) -> u32 {
        let p = u32::from(self.purple_sky > 0.5);
        let s = (self.sun_intensity.clamp(0.0, 1.0) * 16.0).round() as u32;
        (p << 8) | s
    }
}

/// Tunable parameters of the continuous facade importance model.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct ModelConfig {
    /// Maximum relative reach multiplier (`base_reach * kappa_max`), preventing city-wide extension.
    pub kappa_max: f32,
    /// Hard additive cap on extension distance in metres (`base_reach + max_extra_reach_m`).
    pub max_extra_reach_m: f32,
    /// Schmitt-trigger enter threshold (normalized importance units ≈ reference px²).
    pub tau_on: f32,
    /// Schmitt-trigger exit threshold (`tau_off < tau_on` creates flicker-free deadband).
    pub tau_off: f32,
    /// Minimum dwell time (seconds) between state flips during continuous flight.
    pub dwell_s: f32,
    /// Weight for glazing projected screen area.
    pub weight_glass: f32,
    /// Weight for exterior architectural cladding projected screen area.
    pub weight_cladding: f32,
    /// Weight for coupled metal frames/liners (gated by presence of glass/cladding).
    pub weight_frame: f32,
    /// Maximum multiplier boost from co-located procedural-window backing risk.
    pub backing_boost: f32,
    /// Minimum facade area (m²) required to partition a tile into `[minor | facade_skin]`.
    pub min_partition_facade_area_m2: f32,
    /// Minimum fraction of minor-detail triangles required to justify partitioning a tile.
    pub min_partition_minor_tri_frac: f32,
    /// Maximum camera jump (m) considered temporally continuous.
    pub max_continuous_jump_m: f32,
    /// Minimum forward-direction dot product considered temporally continuous.
    pub min_continuous_fwd_dot: f32,
}

impl ModelConfig {
    pub const fn chunk() -> Self {
        Self {
            kappa_max: 1.65,
            max_extra_reach_m: 1650.0,
            tau_on: 4200.0,
            tau_off: 3000.0,
            dwell_s: 0.35,
            weight_glass: 1.25,
            weight_cladding: 1.05,
            weight_frame: 0.12,
            backing_boost: 0.45,
            min_partition_facade_area_m2: 500.0,
            min_partition_minor_tri_frac: 0.25,
            max_continuous_jump_m: 80.0,
            min_continuous_fwd_dot: 0.90,
        }
    }

    pub const fn chunk_tight() -> Self {
        Self {
            kappa_max: 1.48,
            max_extra_reach_m: 1200.0,
            tau_on: 7200.0,
            tau_off: 5200.0,
            ..Self::chunk()
        }
    }

    pub const fn facade() -> Self {
        Self {
            kappa_max: 1.70,
            max_extra_reach_m: 1750.0,
            tau_on: 3800.0,
            tau_off: 2700.0,
            weight_frame: 0.08,
            ..Self::chunk()
        }
    }

    pub const fn facade_framed() -> Self {
        Self {
            kappa_max: 1.65,
            max_extra_reach_m: 1650.0,
            tau_on: 4000.0,
            tau_off: 2850.0,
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
            && self.tau_on > self.tau_off
            && self.dwell_s.is_finite()
            && self.dwell_s >= 0.0
    }
}

/// Detailed factor breakdown returned by an `ImportanceScorer` for diagnostics & audit.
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
}

/// Pluggable scoring trait so Round 2/3 can swap or calibrate continuous models
/// without altering renderer wiring or hysteresis mechanics.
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
    if trans.is_finite() {
        trans.clamp(0.0, 1.0)
    } else {
        0.0
    }
}

/// Smooth period & sky-contrast factor derived from `common.wgsl` / `radiance.wgsl`.
/// Highest in clear twilight/afterglow (where dropping glass/cladding exposes bright
/// procedural walls against a dark umbra scene), elevated in dusk & night, neutral in day.
pub fn period_lighting_factor(sky: &SkyLightingState) -> f32 {
    let clear = 1.0 - 0.55 * sky.weather.clamp(0.0, 1.0);
    // Twilight/afterglow: purple_sky == 1 && sun_intensity == 0
    let twilight = sky.purple_sky.clamp(0.0, 1.0) * (1.0 - smoothstep(0.0, 0.25, sky.sun_intensity));
    // Low-sun dusk: 0 < sun_intensity < 0.5 and not twilight
    let dusk = (1.0 - twilight)
        * smoothstep(0.0, 0.08, sky.sun_intensity)
        * (1.0 - smoothstep(0.30, 0.70, sky.sun_intensity));
    // Night: sun_intensity == 0 and purple_sky == 0
    let night = (1.0 - sky.purple_sky.clamp(0.0, 1.0)) * (1.0 - smoothstep(0.0, 0.15, sky.sun_intensity));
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
                ..ScoreBreakdown::default()
            };
        }

        // 1. Projected screen area in reference-1000p pixels² (strictly analytic).
        let d_eff = (dist_center - desc.radius).max(MIN_EFFECTIVE_DIST_M);
        let px_per_m2 = view.ref_px2_per_sr() / (d_eff * d_eff);
        let ag_proj = desc.glass.projected_area(v_dir);
        let ac_proj = desc.cladding.projected_area(v_dir);
        let af_proj = desc.frame.projected_area(v_dir);
        let pg = ag_proj * px_per_m2;
        let pc = ac_proj * px_per_m2;
        let pf = af_proj * px_per_m2;

        // 2. Glass grazing Fresnel boost (from `district.wgsl:facade_glass`).
        let mu_g = desc.glass.rms_cos(v_dir);
        let fresnel = 0.055 + 0.945 * (1.0 - mu_g).powi(5);
        // Gate frame contribution by actual glass+cladding presence so pure metal clutter scores 0.
        let frame_gate = ((pg + pc) / 400.0).clamp(0.0, 1.0);
        let p_facade = self.cfg.weight_glass * pg * (0.72 + 0.45 * fresnel)
            + self.cfg.weight_cladding * pc
            + self.cfg.weight_frame * pf * frame_gate;

        if p_facade <= 0.0 || !p_facade.is_finite() {
            return ScoreBreakdown {
                dist_center_m: dist_center,
                base_cut_m: base_cut,
                max_cut_m: max_cut,
                ..ScoreBreakdown::default()
            };
        }

        // 3. View-center angular salience (gentle exponent avoids edge popping while panning).
        let w_fov = 0.55 + 0.45 * dot_fwd.clamp(0.0, 1.0).powf(1.5);

        // 4. Sky & period lighting + sun/sky facade normal alignment + fog transmittance.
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
        let w_atm = atmospheric_transmittance(
            dist_center,
            view.eye_world[1],
            desc.center[1],
            sky.weather,
            sky.visibility_m.max(view.visibility_m),
        );
        let w_light = w_period * w_sky_dir * w_atm;

        // 5. Co-located procedural-window backing risk & triangle-efficiency guard.
        let w_back = 1.0 + self.cfg.backing_boost * desc.backing_proc_risk.clamp(0.0, 1.0);
        let w_eff = 0.15 + 0.85 * smoothstep(0.05, 0.60, desc.facade_m2_per_tri);

        // 6. Smooth C¹ rolloff over [base_cut, max_cut] (zero hard jump at envelope edge).
        let w_dist = 1.0 - smoothstep(base_cut, max_cut, dist_center);

        let score = p_facade * w_fov * w_light * w_back * w_eff * w_dist;
        ScoreBreakdown {
            score: if score.is_finite() && score > 0.0 {
                score
            } else {
                0.0
            },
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
        }
    }
}

/// Static index of descriptors for one city page (`places[i]`).
#[derive(Clone, Debug)]
pub struct PageIndex {
    pub page_id: u64,
    pub scene_version: u64,
    pub mode: Mode,
    pub descriptors: Box<[ChunkDescriptor]>,
}

/// Minimal input triangle/tile view for building descriptors & optional sub-tile partitions.
#[derive(Clone, Debug)]
pub struct RawTile {
    pub center: [f32; 3],
    pub radius: f32,
    pub reach: f32,
    pub range: Range<u32>,
}

/// Minimal vertex attributes needed at mesh upload time (zero engine type coupling).
#[derive(Clone, Copy, Debug)]
pub struct RawVertex {
    pub p: [f32; 3],
    pub paint_w: f32,
    pub part: f32,
}

/// Result of optional sub-tile partitioning (`Mode::Facade` / `FacadeFramed`).
#[derive(Clone, Debug)]
pub struct PartitionOutcome {
    pub tiles: Vec<RawTile>,
    pub index: PageIndex,
    pub partitioned_tile_count: usize,
}

/// Computes `(unit_normal, area)` of a triangle; returns `None` for degenerate/non-finite faces.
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

/// Computes tight `(center, radius)` from a slice of triangle indices (exact match to `Mesh::sector`).
fn bounds_for_indices(verts: &[RawVertex], indices: &[u32]) -> Option<([f32; 3], f32)> {
    if indices.is_empty() {
        return None;
    }
    let mut lo = [f32::MAX; 3];
    let mut hi = [f32::MIN; 3];
    for &idx in indices {
        let v = verts.get(idx as usize)?;
        for k in 0..3 {
            let x = v.p[k];
            if !x.is_finite() {
                return None;
            }
            lo[k] = lo[k].min(x);
            hi[k] = hi[k].max(x);
        }
    }
    let center = [
        0.5 * (lo[0] + hi[0]),
        0.5 * (lo[1] + hi[1]),
        0.5 * (lo[2] + hi[2]),
    ];
    let radius = 0.5 * vec3_len([hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]]) + 0.05;
    Some((center, radius))
}

/// Computes co-located procedural-window (`k=1..5`) vertical backing area per 448 m cell
/// from all higher-reach (`reach >= 8500 m` or `INF`) tiles in the same mesh.
fn backing_area_by_cell(verts: &[RawVertex], indices: &[u32], tiles: &[RawTile]) -> HashMap<(i32, i32), f32> {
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
            let (Some(v0), Some(v1), Some(v2)) = (
                verts.get(tri[0] as usize),
                verts.get(tri[1] as usize),
                verts.get(tri[2] as usize),
            ) else {
                continue;
            };
            let Some((n, area)) = tri_normal_area(v0.p, v1.p, v2.p) else {
                continue;
            };
            if classify_material(v0.part, v0.paint_w, n[1].abs()) == MaterialClass::ProceduralBacking
            {
                let cell = ((v0.p[0] / 448.0).floor() as i32, (v0.p[2] / 448.0).floor() as i32);
                *map.entry(cell).or_insert(0.0) += area;
            }
        }
    }
    map
}

/// Builds a `ChunkDescriptor` for one tile or sub-tile from its exact vertex/index slice.
fn describe_tile(
    verts: &[RawVertex],
    indices: &[u32],
    tile: &RawTile,
    layer: TileLayer,
    backing_cells: &HashMap<(i32, i32), f32>,
) -> ChunkDescriptor {
    let start = tile.range.start as usize;
    let end = tile.range.end as usize;
    if start >= end || end > indices.len() || (end - start) % 3 != 0 {
        return ChunkDescriptor::base_only(tile.center, tile.radius, tile.reach, 0);
    }
    let tri_count = ((end - start) / 3) as u32;
    if layer == TileLayer::Base || layer == TileLayer::MinorDetail {
        let mut d = ChunkDescriptor::base_only(tile.center, tile.radius, tile.reach, tri_count);
        d.layer = layer;
        return d;
    }

    let mut glass = NormalTensor::default();
    let mut cladding = NormalTensor::default();
    let mut frame = NormalTensor::default();
    let mut all_valid = tile.center.iter().all(|v| v.is_finite())
        && tile.radius.is_finite()
        && tile.radius >= 0.0;

    for tri in indices[start..end].chunks_exact(3) {
        let (Some(v0), Some(v1), Some(v2)) = (
            verts.get(tri[0] as usize),
            verts.get(tri[1] as usize),
            verts.get(tri[2] as usize),
        ) else {
            all_valid = false;
            break;
        };
        let Some((n, area)) = tri_normal_area(v0.p, v1.p, v2.p) else {
            continue;
        };
        // Score only vertical/steep facade faces (`|n_y| < 0.58`, matching `district.wgsl`'s
        // vertical-wall gate) in the normal tensors so minor horizontal copings/ledges never
        // inflate top-down Cauchy-Schwarz projections. Partitioning still keeps all faces of
        // glass/cladding materials intact to preserve whole-facade geometry without cracks.
        let vertical = n[1].abs() < 0.58;
        if vertical {
            match classify_material(v0.part, v0.paint_w, n[1].abs()) {
                MaterialClass::Glass => glass.add_face(area, n),
                MaterialClass::Cladding => cladding.add_face(area, n),
                MaterialClass::Frame => frame.add_face(area, n),
                MaterialClass::ProceduralBacking | MaterialClass::Other => {}
            }
        }
    }

    let cell = (
        (tile.center[0] / 448.0).floor() as i32,
        (tile.center[2] / 448.0).floor() as i32,
    );
    let back_area = backing_cells.get(&cell).copied().unwrap_or(0.0);
    let backing_proc_risk = (back_area / 12_000.0).clamp(0.0, 1.0);
    let facade_area = glass.total_area + cladding.total_area;
    let facade_m2_per_tri = facade_area / (tri_count.max(1) as f32);

    ChunkDescriptor {
        layer,
        center: tile.center,
        radius: tile.radius,
        base_reach: tile.reach,
        tri_count,
        glass,
        cladding,
        frame,
        backing_proc_risk,
        facade_m2_per_tri,
        valid: all_valid && glass.is_valid() && cladding.is_valid() && frame.is_valid(),
    }
}

/// Prepares a city page at upload time.
///
/// - When `mode == Mode::Off`: returns original tiles & empty descriptor index (no-op).
/// - When `mode` is `Chunk` / `ChunkTight` / `Null`: leaves `indices` and `tiles` completely
///   untouched and builds one `ChunkDescriptor` per tile.
/// - When `mode` is `Facade` / `FacadeFramed` (or test `FaultInvert`): for eligible finite-reach
///   pure-city (`part == 3.5`) tiles with substantial glass+cladding and minor clutter,
///   stable-partitions the tile's index slice in place into `[minor_detail | facade_skin]`.
///   Placing `facade_skin` second ensures reverse-Z `GreaterEqual` gives glass/cladding priority
///   on any exact-depth tie, while `runs()` coalesces both sub-tiles back into a single draw
///   call whenever the tile is within its original `base_reach`.
///   `reach == INF` tiles (roads, vessels, canoes, harbour, base shells) are NEVER modified.
pub fn prepare_page(
    page_id: u64,
    scene_version: u64,
    mode: Mode,
    verts: &[RawVertex],
    indices: &mut [u32],
    tiles: &[RawTile],
) -> PartitionOutcome {
    if !mode.is_active() || tiles.is_empty() {
        return PartitionOutcome {
            tiles: tiles.to_vec(),
            index: PageIndex {
                page_id,
                scene_version,
                mode,
                descriptors: Box::new([]),
            },
            partitioned_tile_count: 0,
        };
    }

    let cfg = mode.config();
    let backing = backing_area_by_cell(verts, indices, tiles);
    let include_frames = mode.include_frames_in_skin();
    let do_partition = mode.partitions_mesh();

    let mut out_tiles = Vec::with_capacity(tiles.len() + if do_partition { tiles.len() / 2 } else { 0 });
    let mut descs = Vec::with_capacity(out_tiles.capacity());
    let mut partitioned_tile_count = 0usize;
    let mut scratch_minor: Vec<u32> = Vec::new();
    let mut scratch_skin: Vec<u32> = Vec::new();

    for t in tiles {
        let is_finite_detail = t.reach.is_finite() && t.reach > 0.0 && t.reach < MAX_ELIGIBLE_BASE_REACH_M;
        if !is_finite_detail {
            out_tiles.push(t.clone());
            descs.push(describe_tile(verts, indices, t, TileLayer::Base, &backing));
            continue;
        }

        let start = t.range.start as usize;
        let end = t.range.end as usize;
        let range_ok = start < end && end <= indices.len() && (end - start) % 3 == 0;
        if !range_ok {
            out_tiles.push(t.clone());
            descs.push(ChunkDescriptor::base_only(t.center, t.radius, t.reach, 0));
            continue;
        }

        if do_partition {
            // Only partition pure-city (part == 3.5) finite-reach tiles. Never touch vessels/water.
            let pure_city = indices[start..end]
                .iter()
                .all(|&idx| verts.get(idx as usize).is_some_and(|v| (v.part - CITY_PART).abs() <= 0.04));
            if pure_city {
                scratch_minor.clear();
                scratch_skin.clear();
                let mut skin_facade_area = 0.0f32;
                let mut total_tris = 0usize;
                for tri in indices[start..end].chunks_exact(3) {
                    total_tris += 1;
                    let v0 = verts[tri[0] as usize];
                    let v1 = verts[tri[1] as usize];
                    let v2 = verts[tri[2] as usize];
                    let cls = if let Some((n, area)) = tri_normal_area(v0.p, v1.p, v2.p) {
                        let c = classify_material(v0.part, v0.paint_w, n[1].abs());
                        if matches!(c, MaterialClass::Glass | MaterialClass::Cladding) {
                            skin_facade_area += area;
                        }
                        c
                    } else {
                        classify_material(v0.part, v0.paint_w, 0.0)
                    };
                    let in_skin = match cls {
                        MaterialClass::Glass | MaterialClass::Cladding => true,
                        MaterialClass::Frame => include_frames,
                        MaterialClass::ProceduralBacking | MaterialClass::Other => false,
                    };
                    if in_skin {
                        scratch_skin.extend_from_slice(tri);
                    } else {
                        scratch_minor.extend_from_slice(tri);
                    }
                }

                let minor_tris = scratch_minor.len() / 3;
                let skin_tris = scratch_skin.len() / 3;
                let minor_frac = minor_tris as f32 / (total_tris.max(1) as f32);
                if skin_tris > 0
                    && minor_tris > 0
                    && skin_facade_area >= cfg.min_partition_facade_area_m2
                    && minor_frac >= cfg.min_partition_minor_tri_frac
                {
                    let mid = start + scratch_minor.len();
                    // Stable partition in place: [minor_detail | facade_skin].
                    indices[start..mid].copy_from_slice(&scratch_minor);
                    indices[mid..end].copy_from_slice(&scratch_skin);

                    let (m_center, m_radius) =
                        bounds_for_indices(verts, &indices[start..mid]).unwrap_or((t.center, t.radius));
                    let (s_center, s_radius) =
                        bounds_for_indices(verts, &indices[mid..end]).unwrap_or((t.center, t.radius));

                    let minor_tile = RawTile {
                        center: m_center,
                        radius: m_radius,
                        reach: t.reach,
                        range: t.range.start..(mid as u32),
                    };
                    let skin_tile = RawTile {
                        center: s_center,
                        radius: s_radius,
                        reach: t.reach,
                        range: (mid as u32)..t.range.end,
                    };

                    descs.push(describe_tile(verts, indices, &minor_tile, TileLayer::MinorDetail, &backing));
                    out_tiles.push(minor_tile);
                    descs.push(describe_tile(verts, indices, &skin_tile, TileLayer::FacadeSkin, &backing));
                    out_tiles.push(skin_tile);
                    partitioned_tile_count += 1;
                    continue;
                }
            }
        }

        descs.push(describe_tile(verts, indices, t, TileLayer::WholeChunk, &backing));
        out_tiles.push(t.clone());
    }

    PartitionOutcome {
        tiles: out_tiles,
        index: PageIndex {
            page_id,
            scene_version,
            mode,
            descriptors: descs.into_boxed_slice(),
        },
        partitioned_tile_count,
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

    /// Starts a new main-view frame, classifying camera & lighting continuity.
    pub fn begin_frame(&mut self, view: &ViewState, sky: &SkyLightingState) {
        self.frame_seq = self.frame_seq.wrapping_add(1);
        if !self.mode.is_active() || view.preview || view.economy || !view.is_valid() || !sky.is_valid()
        {
            self.continuous_frame = false;
            return;
        }
        let regime_key = sky.regime_key();
        let is_continuous = self.prev.is_some_and(|p| {
            let jump = vec3_len([
                view.eye_world[0] - p.eye_world[0],
                view.eye_world[1] - p.eye_world[1],
                view.eye_world[2] - p.eye_world[2],
            ]);
            let fwd_dot = vec3_dot(view.forward, p.forward);
            let dt = view.sim_time_s - p.sim_time_s;
            jump <= self.cfg.max_continuous_jump_m
                && fwd_dot >= self.cfg.min_continuous_fwd_dot
                && p.regime_key == regime_key
                && p.scene_version == view.scene_version
                && (0.0..=0.5).contains(&dt)
        });
        if !is_continuous && self.prev.is_some() {
            self.pages.clear();
            self.telemetry.discontinuity_resets += 1;
        }
        self.continuous_frame = is_continuous;
        self.prev = Some(PrevFrame {
            eye_world: view.eye_world,
            forward: view.forward,
            sim_time_s: view.sim_time_s,
            regime_key,
            scene_version: view.scene_version,
        });
    }

    /// Evaluates whether tile `tile_idx` on `page` should be drawn in the main view.
    /// `base_near` is the exact Dev 259 distance decision (`near_enough(tile, detail_range)`).
    pub fn accept_tile(
        &mut self,
        page: &PageIndex,
        tile_idx: usize,
        base_near: bool,
        view: &ViewState,
        sky: &SkyLightingState,
    ) -> bool {
        self.telemetry.total_checked += 1;

        // 1. Preserve Off, map drag preview, economy mode, and fail-closed validation.
        if !self.mode.is_active() || view.preview || view.economy {
            self.telemetry.fallback_to_base += 1;
            if base_near {
                self.telemetry.accepted_base += 1;
            }
            return base_near;
        }
        if !view.is_valid()
            || !sky.is_valid()
            || !self.cfg.is_valid()
            || page.mode != self.mode
            || tile_idx >= page.descriptors.len()
        {
            self.telemetry.fallback_to_base += 1;
            if base_near {
                self.telemetry.accepted_base += 1;
            }
            return base_near;
        }

        let desc = &page.descriptors[tile_idx];
        if !desc.valid {
            self.telemetry.fallback_to_base += 1;
            if base_near {
                self.telemetry.accepted_base += 1;
            }
            return base_near;
        }

        // Mac test-only falsification control: deliberately invert facade vs minor selection.
        #[cfg(all(test, target_os = "macos"))]
        if self.mode == Mode::FaultInvert {
            return match desc.layer {
                TileLayer::FacadeSkin => false,
                TileLayer::MinorDetail => true,
                _ => base_near,
            };
        }

        // 2. Base shells, roads, roofs, and everything already within original reach are ALWAYS kept.
        if base_near {
            self.telemetry.accepted_base += 1;
            self.record_within_base(page.page_id, page.scene_version, page.descriptors.len(), tile_idx, view.sim_time_s);
            return true;
        }

        // 3. Non-extensible tiles (Base, MinorDetail, zero-facade chunks) stay strictly at base reach.
        if !desc.is_extensible() {
            self.telemetry.rejected_beyond_base += 1;
            return false;
        }

        // 4. Score using the pluggable continuous model.
        let breakdown = self.scorer.score(desc, view, sky);

        // 5. Schmitt-trigger hysteresis with offscreen-excursion & scene-version reset.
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
                // Cold start, teleport, period change, or offscreen re-entry: deterministic midpoint.
                let init = breakdown.score >= tau_mid;
                *slot = Some(TileState {
                    retained: init,
                    last_switch_time_s: view.sim_time_s,
                    last_seen_seq: self.frame_seq,
                });
                init
            }
        };

        // Mac test-only null control: compute everything, then force base decision (`false`).
        #[cfg(all(test, target_os = "macos"))]
        if self.mode == Mode::Null {
            self.telemetry.fallback_to_base += 1;
            return false;
        }

        if next_retained {
            self.telemetry.extended_by_importance += 1;
            self.telemetry.extended_tris += u64::from(desc.tri_count);
            true
        } else {
            self.telemetry.rejected_beyond_base += 1;
            false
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
        let f = vec3_normalize([target[0] - eye[0], target[1] - eye[1], target[2] - eye[2]]).unwrap();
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
        // V (world->view): row0 = s, row1 = u, row2 = -f
        let cot = 1.0 / (0.5 * vfov_deg.to_radians()).tan();
        let sx = cot / aspect;
        let sy = cot;
        let near = 0.55;
        // P (infinite reverse-Z RH): col0=(sx,0,0,0), col1=(0,sy,0,0), col2=(0,0,0,-1), col3=(0,0,near,0)
        // P * V in column-major:
        // row 0 = sx * [s.x, s.y, s.z, -dot(s, eye)]
        // row 1 = sy * [u.x, u.y, u.z, -dot(u, eye)]
        // row 2 = [0, 0, 0, near]
        // row 3 = [f.x, f.y, f.z, -dot(f, eye)]
        let r0 = [sx * s[0], sx * s[1], sx * s[2], -sx * vec3_dot(s, eye)];
        let r1 = [sy * u[0], sy * u[1], sy * u[2], -sy * vec3_dot(u, eye)];
        let r2 = [0.0, 0.0, 0.0, near];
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
    fn normal_tensor_is_rotation_invariant_and_bounds_projected_area() {
        let mut t = NormalTensor::default();
        // Single vertical wall facing +X of area 100 m².
        t.add_face(100.0, [1.0, 0.0, 0.0]);
        assert!((t.projected_area([1.0, 0.0, 0.0]) - 100.0).abs() < 1e-4);
        assert!((t.projected_area([-1.0, 0.0, 0.0]) - 100.0).abs() < 1e-4); // winding invariant
        assert!(t.projected_area([0.0, 1.0, 0.0]) < 1e-5); // top-down -> 0
        assert!(t.projected_area([0.0, 0.0, 1.0]) < 1e-5); // edge-on -> 0
        assert!((t.projected_area([0.6, 0.0, 0.8]) - 60.0).abs() < 1e-4); // exact equality

        // Symmetric 4-sided tower: 100 m² on +X, -X, +Z, -Z (400 m² total).
        let mut box_t = NormalTensor::default();
        for n in [[1., 0., 0.], [-1., 0., 0.], [0., 0., 1.], [0., 0., -1.]] {
            box_t.add_face(100.0, n);
        }
        // Projected area must be identical at ANY horizontal azimuth!
        let ref_a = box_t.projected_area([1.0, 0.0, 0.0]);
        for deg in (0..360).step_by(15) {
            let rad = (deg as f32).to_radians();
            let dir = [rad.cos(), 0.0, rad.sin()];
            let a = box_t.projected_area(dir);
            assert!((a - ref_a).abs() < 1e-3, "azimuth {deg}: {a} vs {ref_a}");
            // Must upper-bound exact L1 projection sum A_i |n_i . dir|.
            let exact = 200.0 * rad.cos().abs() + 200.0 * rad.sin().abs();
            assert!(a + 1e-3 >= exact, "Cauchy-Schwarz bound violated at {deg}");
        }
        assert!(box_t.projected_area([0.0, -1.0, 0.0]) < 1e-5);
        assert!((box_t.vertical_fraction() - 1.0).abs() < 1e-5);
    }

    #[test]
    fn vp_extraction_recovers_exact_focal_length_and_forward() {
        let eye = [-98.0, 436.0, -2618.0];
        let target = [2474.0, 68.0, -3840.0];
        let dim = [1426, 1004];
        let aspect = dim[0] as f32 / dim[1] as f32;
        let vp = perspective_look_at_rh(39.0, aspect, eye, target);
        let view = ViewState::from_vp(vp, eye, dim, 0.0, 1.0, false, false, 2.8, 1);
        assert!(view.is_valid());
        let expected_fy = 0.5 * dim[1] as f32 / (19.5f32.to_radians()).tan();
        assert!((view.focal_px_y - expected_fy).abs() < 0.05);
        assert!((view.focal_px_x - expected_fy).abs() < 0.05);
        let expected_fwd = vec3_normalize([target[0] - eye[0], target[1] - eye[1], target[2] - eye[2]]).unwrap();
        assert!(vec3_dot(view.forward, expected_fwd) > 0.99999);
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
        assert!(clear > 0.7 && misty < clear * 0.6 && fogged < 1e-4);
    }

    #[test]
    fn fov_orientation_and_fog_drive_continuous_selection_without_global_reach() {
        let mut verts = Vec::new();
        let mut indices = Vec::new();
        // Large vertical glass+cladding facade block at X=3000, facing -X toward origin.
        for i in 0..20 {
            let z = (i as f32 - 10.0) * 18.0;
            make_facade_quad(&mut verts, &mut indices, [3000.0, 50.0, z], 16.0, 60.0, true, 32.0);
            make_facade_quad(&mut verts, &mut indices, [3002.0, 50.0, z], 16.0, 60.0, true, 39.0);
        }
        let tile = RawTile {
            center: [3000.0, 50.0, 0.0],
            radius: 220.0,
            reach: 2500.0,
            range: 0..indices.len() as u32,
        };
        let out = prepare_page(1, 1, Mode::Chunk, &verts, &mut indices, std::slice::from_ref(&tile));
        let desc = &out.index.descriptors[0];
        let scorer = ContinuousFacadeModel::new(Mode::Chunk.config());

        // 1. Horizontal approach at 3000m (beyond 2500+220=2720m), vfov=39° -> high score!
        let vp_39 = perspective_look_at_rh(39.0, 1.42, [0.0, 150.0, 0.0], [3000.0, 50.0, 0.0]);
        let v_39 = ViewState::from_vp(vp_39, [0.0, 150.0, 0.0], [1426, 1004], 0.0, 1.0, false, false, 1.0, 1);
        let s_39 = scorer.score(desc, &v_39, &sunset_sky());
        assert!(s_39.score > Mode::Chunk.config().tau_on, "expected retention at 39°: {s_39:?}");

        // 2. Telephoto 21° increases score; wide 65° decreases score!
        let vp_21 = perspective_look_at_rh(21.0, 1.42, [0.0, 150.0, 0.0], [3000.0, 50.0, 0.0]);
        let v_21 = ViewState::from_vp(vp_21, [0.0, 150.0, 0.0], [1426, 1004], 0.0, 1.0, false, false, 1.0, 1);
        let vp_65 = perspective_look_at_rh(65.0, 1.42, [0.0, 150.0, 0.0], [3000.0, 50.0, 0.0]);
        let v_65 = ViewState::from_vp(vp_65, [0.0, 150.0, 0.0], [1426, 1004], 0.0, 1.0, false, false, 1.0, 1);
        assert!(scorer.score(desc, &v_21, &sunset_sky()).score > s_39.score * 2.5);
        assert!(scorer.score(desc, &v_65, &sunset_sky()).score < s_39.score * 0.5);

        // 3. Top-down counterexample (camera directly overhead at 3000m altitude): vertical walls edge-on -> ~0!
        let vp_top = perspective_look_at_rh(39.0, 1.42, [3000.0, 3050.0, 1.0], [3000.0, 50.0, 0.0]);
        let v_top = ViewState::from_vp(vp_top, [3000.0, 3050.0, 1.0], [1426, 1004], 0.0, 1.0, false, false, 1.0, 1);
        assert!(scorer.score(desc, &v_top, &sunset_sky()).score < 1.0);

        // 4. Hard distance envelope: beyond kappa_max * 2500 + radius (4345 m) -> strictly 0!
        let vp_far = perspective_look_at_rh(39.0, 1.42, [-2000.0, 150.0, 0.0], [3000.0, 50.0, 0.0]);
        let v_far = ViewState::from_vp(vp_far, [-2000.0, 150.0, 0.0], [1426, 1004], 0.0, 1.0, false, false, 1.0, 1);
        assert_eq!(scorer.score(desc, &v_far, &sunset_sky()).score, 0.0);

        // 5. Heavy fog visibility=1200m at 3000m distance -> score drops to ~0!
        let mut v_fog = v_39;
        v_fog.visibility_m = 1200.0;
        let sky_fog = SkyLightingState::new([-0.285, -0.038, -1.0], 0.0, 1.0, 1.5, 1200.0);
        assert!(scorer.score(desc, &v_fog, &sky_fog).score < 1.0);
    }

    #[test]
    fn schmitt_trigger_prevents_chatter_under_sinusoidal_threshold_oscillation() {
        // Synthetic scorer oscillating ±12% around tau_mid at 20 Hz for 5 seconds.
        struct OscScorer;
        impl ImportanceScorer for OscScorer {
            fn score(&self, _d: &ChunkDescriptor, v: &ViewState, _s: &SkyLightingState) -> ScoreBreakdown {
                let mid = Mode::Chunk.config().tau_mid();
                let amp = 0.12 * mid; // stays inside [tau_off, tau_on] deadband!
                let sc = mid + amp * (v.sim_time_s * 6.28318).sin();
                ScoreBreakdown { score: sc, ..Default::default() }
            }
        }
        let mut verts = Vec::new();
        let mut indices = Vec::new();
        make_facade_quad(&mut verts, &mut indices, [3000.0, 50.0, 0.0], 100.0, 60.0, true, 32.0);
        let tile = RawTile { center: [3000.0, 50.0, 0.0], radius: 80.0, reach: 2500.0, range: 0..6 };
        let out = prepare_page(1, 1, Mode::Chunk, &verts, &mut indices, std::slice::from_ref(&tile));
        let cfg = Mode::Chunk.config();
        let mut eval = HysteresisEvaluator::with_scorer(Mode::Chunk, cfg, OscScorer);
        let sky = sunset_sky();

        let mut last = None;
        let mut flips = 0u32;
        for step in 0..100 {
            let t = step as f32 * 0.05;
            let vp = perspective_look_at_rh(39.0, 1.42, [0.0, 150.0, 0.0], [3000.0, 50.0, 0.0]);
            let v = ViewState::from_vp(vp, [0.0, 150.0, 0.0], [1426, 1004], 0.0, 1.0, false, false, t, 1);
            eval.begin_frame(&v, &sky);
            let cur = eval.accept_tile(&out.index, 0, false, &v, &sky);
            if let Some(prev) = last {
                if cur != prev {
                    flips += 1;
                }
            }
            last = Some(cur);
        }
        assert_eq!(flips, 0, "oscillation inside deadband must produce ZERO switches");
        assert!(eval.telemetry().hysteresis_holds > 0);
    }

    #[test]
    fn partition_preserves_all_triangles_puts_facade_second_and_never_splits_base_tiles() {
        let mut verts = Vec::new();
        let mut indices = Vec::new();
        // Tile 0: Base (INF reach) with glass + other -> MUST NOT be partitioned!
        make_facade_quad(&mut verts, &mut indices, [100.0, 30.0, 0.0], 50.0, 40.0, true, 32.0);
        make_facade_quad(&mut verts, &mut indices, [100.0, 20.0, 0.0], 50.0, 40.0, true, 0.0);
        let t0 = RawTile { center: [100.0, 25.0, 0.0], radius: 60.0, reach: f32::INFINITY, range: 0..12 };

        // Tile 1: Finite reach (2500m) with large glass + cladding + frame + lots of k=0 clutter.
        let s1 = indices.len() as u32;
        make_facade_quad(&mut verts, &mut indices, [3000.0, 50.0, 0.0], 40.0, 30.0, true, 32.0); // glass (2 tris)
        make_facade_quad(&mut verts, &mut indices, [3000.0, 50.0, 50.0], 40.0, 30.0, true, 39.0); // clad (2 tris)
        make_facade_quad(&mut verts, &mut indices, [3000.0, 50.0, 25.0], 2.0, 30.0, true, 33.0); // frame (2 tris)
        for i in 0..10 {
            make_facade_quad(&mut verts, &mut indices, [3000.0, 22.0, i as f32 * 5.0], 1.0, 1.0, true, 0.0);
        }
        let t1 = RawTile { center: [3000.0, 40.0, 25.0], radius: 90.0, reach: 2500.0, range: s1..indices.len() as u32 };

        let orig_len = indices.len();
        let mut idx_facade = indices.clone();
        let out_f = prepare_page(1, 1, Mode::Facade, &verts, &mut idx_facade, &[t0.clone(), t1.clone()]);
        assert_eq!(out_f.partitioned_tile_count, 1);
        assert_eq!(out_f.tiles.len(), 3); // t0 untouched, t1 -> [minor | skin]
        assert_eq!(out_f.tiles[0].range, 0..12);
        assert_eq!(out_f.index.descriptors[0].layer, TileLayer::Base);
        assert_eq!(out_f.index.descriptors[1].layer, TileLayer::MinorDetail);
        assert_eq!(out_f.index.descriptors[2].layer, TileLayer::FacadeSkin);
        // Contiguous ranges covering exact original tile span [s1..orig_len]
        assert_eq!(out_f.tiles[1].range.start, s1);
        assert_eq!(out_f.tiles[1].range.end, out_f.tiles[2].range.start);
        assert_eq!(out_f.tiles[2].range.end, orig_len as u32);
        // In Mode::Facade, skin has glass(2)+clad(2)=4 tris=12 indices; minor has frame(2)+k0(20)=22 tris=66 indices.
        assert_eq!(out_f.tiles[2].range.len(), 12);
        assert_eq!(out_f.tiles[1].range.len(), 66);

        // In Mode::FacadeFramed, frame(2 tris=6 indices) moves into FacadeSkin -> 18 indices!
        let mut idx_framed = indices.clone();
        let out_fr = prepare_page(2, 1, Mode::FacadeFramed, &verts, &mut idx_framed, &[t0, t1]);
        assert_eq!(out_fr.tiles[2].range.len(), 18);
        assert_eq!(out_fr.tiles[1].range.len(), 60);
    }

    #[test]
    fn fail_closed_on_preview_economy_nan_mismatch_and_scene_version_change() {
        let mut verts = Vec::new();
        let mut indices = Vec::new();
        make_facade_quad(&mut verts, &mut indices, [3000.0, 50.0, 0.0], 200.0, 100.0, true, 32.0);
        let tile = RawTile { center: [3000.0, 50.0, 0.0], radius: 150.0, reach: 2500.0, range: 0..6 };
        let out = prepare_page(7, 1, Mode::Chunk, &verts, &mut indices, std::slice::from_ref(&tile));
        let sky = sunset_sky();
        let vp = perspective_look_at_rh(39.0, 1.42, [0.0, 150.0, 0.0], [3000.0, 50.0, 0.0]);

        let mut eval = HysteresisEvaluator::new(Mode::Chunk);
        // Preview & economy must strictly fall back to base_near (false here).
        for (preview, economy) in [(true, false), (false, true)] {
            let v = ViewState::from_vp(vp, [0.0, 150.0, 0.0], [1426, 1004], 0.0, 1.0, preview, economy, 1.0, 1);
            eval.begin_frame(&v, &sky);
            assert!(!eval.accept_tile(&out.index, 0, false, &v, &sky));
            assert!(eval.accept_tile(&out.index, 0, true, &v, &sky));
        }

        // NaN eye or zero viewport must fail closed to base_near.
        let v_nan = ViewState::from_vp(vp, [f32::NAN, 150.0, 0.0], [1426, 1004], 0.0, 1.0, false, false, 1.0, 1);
        eval.begin_frame(&v_nan, &sky);
        assert!(!eval.accept_tile(&out.index, 0, false, &v_nan, &sky));

        // Out-of-bounds tile index must fail closed.
        let v_ok = ViewState::from_vp(vp, [0.0, 150.0, 0.0], [1426, 1004], 0.0, 1.0, false, false, 1.0, 1);
        eval.begin_frame(&v_ok, &sky);
        assert!(!eval.accept_tile(&out.index, 99, false, &v_ok, &sky));

        // Scene version bump resets hysteresis cleanly.
        assert!(eval.accept_tile(&out.index, 0, false, &v_ok, &sky));
        let v_v2 = ViewState::from_vp(vp, [0.0, 150.0, 0.0], [1426, 1004], 0.0, 1.0, false, false, 1.05, 2);
        eval.begin_frame(&v_v2, &sky);
        assert!(eval.telemetry().discontinuity_resets >= 1);
    }

    #[cfg(target_os = "macos")]
    #[test]
    fn null_and_fault_invert_controls_are_detectable() {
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

        // Null control returns exact base_near (false) even for high-importance facade.
        let mut idx_n = indices.clone();
        let out_n = prepare_page(1, 1, Mode::Null, &verts, &mut idx_n, std::slice::from_ref(&tile));
        let mut ev_n = HysteresisEvaluator::new(Mode::Null);
        ev_n.begin_frame(&v, &sky);
        assert!(!ev_n.accept_tile(&out_n.index, 0, false, &v, &sky));

        // FaultInvert deliberately drops FacadeSkin even when base_near == true, and keeps MinorDetail when false!
        let mut idx_f = indices.clone();
        let out_f = prepare_page(2, 1, Mode::FaultInvert, &verts, &mut idx_f, std::slice::from_ref(&tile));
        let mut ev_f = HysteresisEvaluator::new(Mode::FaultInvert);
        ev_f.begin_frame(&v, &sky);
        assert!(ev_f.accept_tile(&out_f.index, 0, false, &v, &sky), "MinorDetail forced on");
        assert!(!ev_f.accept_tile(&out_f.index, 1, true, &v, &sky), "FacadeSkin forced off");
    }
}
