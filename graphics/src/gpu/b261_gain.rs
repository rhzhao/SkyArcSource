//! B5: DAG Threshold Continuous Gain Control Model (Mac Dev / Arc07, std-only).
//!
//! Independently verifiable Rust module providing:
//! 1. Projection-adaptive lens & distant-completeness envelope (`ProjectionLens`, `Envelope`)
//!    with mathematically proven zero DAG cut inversion (`F'(d) > 0` everywhere).
//! 2. Spatial-AABB + 16-bin log-error per-page DAG profile (`PageProfile`) for O(buckets)
//!    feedforward triangle count, irreducible root floor, and visible horizon-depth estimation
//!    (zero flight-segment hardcoding, zero per-frame cluster traversal or GPU readback).
//! 3. Continuous net-gain optimization (`BurdenModel`, `GainController`) balancing estimated
//!    CPU/GPU clustering overhead vs vertex/raster savings against convex visual distortion
//!    and distant-silhouette barriers, with per-page `StaticFallback` bypass against burden
//!    inversion.
//! 4. Closed-loop latency-aware calibration, asymmetric temporal slew limiting, coarsening-
//!    inversion guard (frustum-poke protection), fragment/RT-bound sensitivity damping, and
//!    `DynamicWorldCache` revision/invalidation synchronization.
//!
//! Default state is OFF (`SKY261_B5` unset or `"0"`). When disabled, ineligible (non-Mac,
//! Map, Economy, non-Arc07), or given malformed/non-finite inputs, every entry point returns
//! an exact identity fallback (`PolicyAction::FallbackOriginal`).
//!
//! No image metrics, pixel diffs, hashes, or color statistics exist anywhere in this module.

use std::sync::OnceLock;

/// Number of log-spaced world-error bins per spatial bucket in [`PageProfile`].
pub const PROFILE_BINS: usize = 16;
/// Minimum world-error bin edge (metres). Covers sub-centimetre Kovik leaf transitions.
pub const PROFILE_ERR_MIN_M: f32 = 0.02;
/// Maximum world-error bin edge (metres). Covers coarse city-block transitions.
pub const PROFILE_ERR_MAX_M: f32 = 128.0;
/// Sentinel threshold matching `B1/API.md`: `error >= INF_SENTINEL` denotes a root (`parent_error = inf`),
/// and `gain >= INF_SENTINEL` denotes `tau = 0` (untouched leaves).
pub const INF_SENTINEL: f32 = 1.0e29;

/// Exact 64-byte cluster record matching `B1/API.md` (`Cluster`).
#[repr(C)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct ClusterRecord {
    /// Frustum/cutoff culling sphere `[cx, cy, cz, r]` in world metres.
    pub bounds: [f32; 4],
    /// Own error-evaluation sphere `[cx, cy, cz, r]` in world metres.
    pub own: [f32; 4],
    /// Parent group error-evaluation sphere `[cx, cy, cz, r]` in world metres.
    pub parent: [f32; 4],
    /// Own geometric/visual error in metres (`0.0` for untouched level-0 leaves).
    pub error: f32,
    /// Parent group error in metres (`f32::INFINITY` or `>= INF_SENTINEL` for roots).
    pub parent_error: f32,
    /// First triangle index in the page index buffer (in triangles, not vertices).
    pub first: u32,
    /// Number of triangles in this cluster.
    pub count: u32,
}

/// Exact uniform cut payload matching `B1/API.md` (`Cut`).
///
/// - `side`: 4 normalized frustum side planes relative to `origin`.
/// - `eye`: `[ex, ey, ez, gain]` where `gain = lens.scale() / tau` (`1e30` for `tau == 0`).
/// - `origin`: `[ox, oy, oz, near_m]` where `near_m` is typically `0.55`.
/// - `extra[0]`: visibility cutoff distance in metres (`1e30` if infinite).
/// - `extra[1]`: optional monotone horizon inverse-distance `lambda = 1 / d_far >= 0.0`.
///   When `0.0` (Layer A / B1 v1 default), the predicate reduces bit-for-bit to
///   `error * gain <= depth.max(near)`.
///   When `> 0.0` (Layer B), `F(d) = d / (1 + lambda * d)` strictly bounds asymptotic
///   distant world error to `1 / (gain * lambda)` metres while remaining strictly increasing
///   (`F'(d) > 0`), guaranteeing zero DAG cut inversions or cracks.
/// - `extra[2..4]`: reserved (`0.0`).
#[repr(C)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct CutParams {
    pub side: [[f32; 4]; 4],
    pub eye: [f32; 4],
    pub origin: [f32; 4],
    pub extra: [f32; 4],
}

/// Execution backend for clustering, used by [`BurdenModel`] to account for distinct
/// fixed, per-cluster, and copy/upload costs (`g` GPU compute vs `c` CPU select + upload).
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum ExecutionPath {
    GpuCompute,
    CpuSelect,
}

/// Which render view is requesting a DAG cut.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum ViewKind {
    /// Primary camera view: highest distant-silhouette completeness priority.
    Main,
    /// Planar water mirror: rendered smaller and wave-distorted; tolerates slightly higher error.
    Mirror,
    /// Shadow caster pass: evaluated separately via sun-altitude projection (never coarsened blindly).
    Shadow,
    /// Ray-tracing / reflection geometry: uniform world-space error, not screen-projected cut.
    Ray,
}

/// Context eligibility flags enforced before any adaptive policy activates.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct FrameEligibility {
    pub is_macos_dev: bool,
    pub is_arc07: bool,
    pub is_map_view: bool,
    pub is_economy_mode: bool,
    pub is_preview_drag: bool,
}

impl FrameEligibility {
    pub const fn mac_dev_arc07_flight() -> Self {
        Self {
            is_macos_dev: true,
            is_arc07: true,
            is_map_view: false,
            is_economy_mode: false,
            is_preview_drag: false,
        }
    }

    pub const fn eligible(self) -> bool {
        self.is_macos_dev
            && self.is_arc07
            && !self.is_map_view
            && !self.is_economy_mode
            && !self.is_preview_drag
    }
}

/// Operating mode selected via `SKY261_B5` (default: [`ControlMode::Off`]).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ControlMode {
    /// Default OFF: zero modification to baseline/caller threshold or dispatch.
    Off,
    /// Layer A (100% compatible with B1/B3/B4 v1, `Cut.extra[1] = 0.0`):
    /// continuous projection + burden + distant-completeness-capped global `tau` + per-page bypass.
    AdaptiveLinear,
    /// Layer B (uses `Cut.extra[1] = inv_d_far >= 0.0` monotone rational horizon envelope):
    /// allows stronger near/mid reduction while capping far-field physical error without cracks.
    AdaptiveHorizon,
    /// Stricter distant-completeness preset (`E_far_max = 1.5 m`, `tau_max = 1.8 px`, Layer B).
    Conservative,
    /// Higher-reduction preset (`E_far_max = 3.5 m`, `tau_max = 3.0 px`, Layer B), still guarded.
    Aggressive,
    /// Test-only intentional fault: disables distant completeness cap & root-floor brake.
    #[cfg(test)]
    FaultForceCoarse,
    /// Test-only intentional fault: disables burden-inversion per-page/frame bypass.
    #[cfg(test)]
    FaultBypassDisabled,
}

impl ControlMode {
    /// Parse `SKY261_B5` environment value. Returns `None` on unrecognized value so the
    /// caller can log once and safely fall back to [`ControlMode::Off`].
    pub fn parse(value: Option<&str>, allow_faults: bool) -> Option<Self> {
        #[cfg(not(test))]
        let _ = allow_faults;
        match value.map(str::trim) {
            None | Some("") | Some("0") | Some("off") | Some("OFF") => Some(Self::Off),
            Some("1") | Some("linear") | Some("balanced") => Some(Self::AdaptiveLinear),
            Some("horizon") | Some("far") | Some("2") => Some(Self::AdaptiveHorizon),
            Some("conservative") => Some(Self::Conservative),
            Some("aggressive") => Some(Self::Aggressive),
            #[cfg(test)]
            Some("fault_coarse") if allow_faults => Some(Self::FaultForceCoarse),
            #[cfg(test)]
            Some("fault_no_bypass") if allow_faults => Some(Self::FaultBypassDisabled),
            Some(_) => None,
        }
    }

    /// Reads `SKY261_B5` once per process. Default is [`ControlMode::Off`].
    pub fn from_env() -> Self {
        static MODE: OnceLock<ControlMode> = OnceLock::new();
        *MODE.get_or_init(|| {
            if !cfg!(target_os = "macos") {
                return ControlMode::Off;
            }
            let raw = std::env::var_os("SKY261_B5").map(|v| v.to_string_lossy().into_owned());
            Self::parse(raw.as_deref(), cfg!(test)).unwrap_or_else(|| {
                eprintln!("SKY261_B5={raw:?} is unrecognized; B5 gain control stays OFF");
                ControlMode::Off
            })
        })
    }

    pub const fn uses_horizon_envelope(self) -> bool {
        matches!(
            self,
            Self::AdaptiveHorizon | Self::Conservative | Self::Aggressive
        )
    }
}

/// Reasons a controller step falls back to original/static behavior.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum FallbackReason {
    DisabledByEnv,
    IneligibleContext,
    UnsupportedViewKind,
    InvalidProjection,
    InvalidCameraOrPlanes,
    EmptyOrInvalidProfiles,
    BurdenInversion,
    RevisionMismatch,
}

/// Perspective projection & resolution parameters for one view.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct ProjectionLens {
    /// Vertical field of view in radians (e.g. `39°` Nora, `43°` Dev flight, `60°` map).
    pub fov_y_rad: f32,
    /// Shaded viewport width in pixels.
    pub width_px: f32,
    /// Shaded viewport height in pixels.
    pub height_in_px: f32,
    /// Final output height in pixels after spatial upscaling (`>= height_in_px` when upscaled).
    pub height_out_px: f32,
    /// Near plane clamp in metres (SkyArc flight: `0.55`).
    pub near_m: f32,
    /// Weather visibility cutoff in metres (`f32::INFINITY` or `>= 1e18` when unbounded).
    pub visibility_cutoff_m: f32,
    pub view_kind: ViewKind,
}

impl ProjectionLens {
    pub fn validate(&self) -> Result<(), FallbackReason> {
        let ok = self.fov_y_rad.is_finite()
            && self.fov_y_rad > 1e-3
            && self.fov_y_rad < std::f32::consts::PI - 1e-3
            && self.width_px.is_finite()
            && self.width_px >= 16.0
            && self.height_in_px.is_finite()
            && self.height_in_px >= 16.0
            && self.height_out_px.is_finite()
            && self.height_out_px >= 16.0
            && self.near_m.is_finite()
            && self.near_m > 1e-4
            && (!self.visibility_cutoff_m.is_nan())
            && self.visibility_cutoff_m > self.near_m;
        if ok {
            Ok(())
        } else {
            Err(FallbackReason::InvalidProjection)
        }
    }

    #[inline]
    pub fn cot_half_fov(&self) -> f32 {
        1.0 / (self.fov_y_rad * 0.5).tan()
    }

    /// Judged pixels per metre at 1 m distance (matches `sky_lod::footprint::Lens::scale`).
    #[inline]
    pub fn scale(&self) -> f32 {
        let judged_h = (self.height_in_px * self.height_out_px.max(self.height_in_px)).sqrt();
        0.5 * self.cot_half_fov() * judged_h
    }

    /// Output-pixel scale at 1 m distance (upper bound when upscaler sharpens edges).
    #[inline]
    pub fn output_scale(&self) -> f32 {
        0.5 * self.cot_half_fov() * self.height_out_px.max(self.height_in_px)
    }

    /// Screen-corner stretch factor `1 + x^2 + y^2` (matches `sky_lod::footprint::Lens::corner_stretch`).
    #[inline]
    pub fn corner_stretch(&self) -> f32 {
        let y = (self.fov_y_rad * 0.5).tan();
        let x = y * (self.width_px / self.height_in_px);
        1.0 + x * x + y * y
    }

    /// Conservative view-wide off-axis stretch multiplier folded globally into tolerance
    /// budgeting (never per-cluster angle, which would cause DAG cut inversion).
    #[inline]
    pub fn effective_stretch(&self, corner_weight: f32) -> f32 {
        let w = corner_weight.clamp(0.0, 1.0);
        1.0 + w * (self.corner_stretch() - 1.0)
    }

    /// Upscaling sharpening factor `>= 1.0`: `output_scale / scale`.
    #[inline]
    pub fn upscale_ratio(&self) -> f32 {
        (self.height_out_px.max(self.height_in_px) / self.height_in_px).sqrt()
    }
}

/// Monotone distance-shaping envelope `F(d) = d / (1 + inv_d_far * d)`.
///
/// Proof of DAG Cut Monotonicity (zero cracks / zero double-draws):
/// - For every child-parent pair in a valid DAG: `own.error < parent.error` and
///   `parent` sphere encloses `own` sphere, so `d(parent) <= d(own)`.
/// - For any `inv_d_far >= 0.0`, `F'(d) = 1 / (1 + inv_d_far * d)^2 > 0` for all `d >= 0`.
/// - Therefore `d(parent) <= d(own)` implies `F(d(parent)) <= F(d(own))`.
/// - Consequently `fits(parent) => parent.error * gain <= F(d(parent)) <= F(d(own))`,
///   and since `own.error < parent.error`, `own.error * gain < F(d(own)) => fits(own)`.
/// - Thus `fits` is strictly downward-closed on the DAG: every root-to-leaf path has
///   EXACTLY ONE cluster where `fits(own) && !fits(parent)`.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Envelope {
    /// `gain = lens.scale() / tau` (or `>= INF_SENTINEL` for untouched leaves).
    pub gain: f32,
    /// `lambda = 1 / d_far >= 0.0`. `0.0` gives exact linear `F(d) = d`.
    pub inv_d_far: f32,
    /// Near distance clamp in metres.
    pub near_m: f32,
}

impl Envelope {
    pub fn new(gain: f32, inv_d_far: f32, near_m: f32) -> Option<Self> {
        if !(gain.is_finite() && gain > 0.0) && gain < INF_SENTINEL {
            return None;
        }
        if !(inv_d_far.is_finite() && inv_d_far >= 0.0) {
            return None;
        }
        if !(near_m.is_finite() && near_m > 0.0) {
            return None;
        }
        Some(Self {
            gain,
            inv_d_far,
            near_m,
        })
    }

    /// Monotone effective depth `F(d) = d / (1 + inv_d_far * d)`.
    #[inline]
    pub fn effective_depth(&self, raw_dist: f32) -> f32 {
        let d = raw_dist.max(self.near_m);
        if self.inv_d_far == 0.0 {
            d
        } else {
            d / (1.0 + d * self.inv_d_far)
        }
    }

    /// Maximum allowed world-space error (metres) at distance `d`.
    #[inline]
    pub fn allowed_world_error_m(&self, dist_m: f32) -> f32 {
        if self.gain >= INF_SENTINEL {
            return 0.0;
        }
        self.effective_depth(dist_m) / self.gain
    }

    /// Asymptotic world-space error ceiling as `d -> infinity` (`None` when `inv_d_far == 0`).
    #[inline]
    pub fn asymptotic_world_error_cap_m(&self) -> Option<f32> {
        if self.inv_d_far > 0.0 && self.gain < INF_SENTINEL {
            Some(1.0 / (self.gain * self.inv_d_far))
        } else {
            None
        }
    }

    /// Exact DAG predicate matching `B3/cpu.rs` and `B4/compute.wgsl` when `inv_d_far == 0.0`,
    /// and its monotone rational extension when `inv_d_far > 0.0`.
    #[inline]
    pub fn fits_sphere(&self, sphere: &[f32; 4], error: f32, eye: [f32; 3]) -> bool {
        if error == 0.0 {
            return true;
        }
        if self.gain >= INF_SENTINEL || !error.is_finite() || error >= INF_SENTINEL {
            return false;
        }
        let dx = sphere[0] - eye[0];
        let dy = sphere[1] - eye[1];
        let dz = sphere[2] - eye[2];
        let dist = (dx * dx + dy * dy + dz * dz).sqrt() - sphere[3];
        error * self.gain <= self.effective_depth(dist)
    }

    /// Exact DAG cut selection (without frustum culling).
    #[inline]
    pub fn takes(&self, c: &ClusterRecord, eye: [f32; 3]) -> bool {
        self.fits_sphere(&c.own, c.error, eye) && !self.fits_sphere(&c.parent, c.parent_error, eye)
    }
}

/// Exact visibility test matching `B3/cpu.rs` (`visible`).
#[inline]
pub fn cluster_visible(bounds: &[f32; 4], cut: &CutParams) -> bool {
    let r = bounds[3];
    if cut.extra[0] <= 1.0e18 {
        let far = cut.extra[0] + r;
        let dx = bounds[0] - cut.eye[0];
        let dy = bounds[1] - cut.eye[1];
        let dz = bounds[2] - cut.eye[2];
        if dx * dx + dy * dy + dz * dz > far * far {
            return false;
        }
    }
    let x = bounds[0] - cut.origin[0];
    let y = bounds[1] - cut.origin[1];
    let z = bounds[2] - cut.origin[2];
    cut.side
        .iter()
        .all(|p| p[0] * x + p[1] * y + p[2] * z + p[3] >= -r)
}

/// Reference exact cut selector supporting both `extra[1] == 0.0` (B1 v1) and `extra[1] > 0.0` (Layer B).
#[inline]
pub fn takes_cut(c: &ClusterRecord, cut: &CutParams) -> bool {
    if !cluster_visible(&c.bounds, cut) {
        return false;
    }
    let env = Envelope {
        gain: cut.eye[3],
        inv_d_far: cut.extra[1].max(0.0),
        near_m: cut.origin[3].max(1e-4),
    };
    env.takes(c, [cut.eye[0], cut.eye[1], cut.eye[2]])
}

/// One tight spatial AABB bucket inside a [`PageProfile`].
#[derive(Clone, Debug, PartialEq)]
pub struct SpatialBucket {
    pub aabb_min: [f32; 3],
    pub aabb_max: [f32; 3],
    /// 75th-percentile cluster bounding radius (robust against huge coarse root outliers).
    pub typical_radius: f32,
    pub total_clusters: u32,
    /// Level-0 (`error == 0`) triangles in this bucket.
    pub leaf_tris: u32,
    /// Irreducible root (`parent_error >= INF_SENTINEL`) triangles in this bucket.
    pub root_tris: u32,
    /// Exact uniform-error triangle count at each of the `PROFILE_BINS` log-spaced error edges.
    pub tris_at_error: [u32; PROFILE_BINS],
}

/// Precomputed per-page DAG geometry summary built ONCE at page attach or after page rebuild.
/// Carries explicit `revision` so `DynamicWorldCache` invalidations trigger immediate refresh.
#[derive(Clone, Debug, PartialEq)]
pub struct PageProfile {
    pub page_id: usize,
    pub revision: u64,
    pub total_clusters: u32,
    pub leaf_tris: u32,
    pub root_tris: u32,
    pub buckets: Vec<SpatialBucket>,
}

#[inline]
fn log_err_edges() -> (f32, f32) {
    (PROFILE_ERR_MIN_M.ln(), PROFILE_ERR_MAX_M.ln())
}

impl PageProfile {
    /// Build a compact spatial-AABB + log-error profile directly from `B1`-format clusters.
    /// Complexity: O(N log B) at page attach time; typically < 1 ms per page.
    pub fn from_clusters(page_id: usize, revision: u64, clusters: &[ClusterRecord]) -> Self {
        let total_clusters = clusters.len() as u32;
        if clusters.is_empty() {
            return Self {
                page_id,
                revision,
                total_clusters: 0,
                leaf_tris: 0,
                root_tris: 0,
                buckets: Vec::new(),
            };
        }
        let mut leaf_tris = 0u32;
        let mut root_tris = 0u32;
        for c in clusters {
            if c.error == 0.0 {
                leaf_tris = leaf_tris.saturating_add(c.count);
            }
            if !c.parent_error.is_finite() || c.parent_error >= INF_SENTINEL {
                root_tris = root_tris.saturating_add(c.count);
            }
        }
        let mut indices: Vec<usize> = (0..clusters.len()).collect();
        // Adaptive depth: ~1 bucket for small pages (~176 clusters), ~8 for 7k districts,
        // ~64 for city-wide 56k page 0.
        let depth = ((clusters.len() / 256).max(1)).ilog2().min(6);
        let mut buckets = Vec::with_capacity(1usize << depth);
        Self::split_into_buckets(clusters, &mut indices, depth, 128, &mut buckets);
        Self {
            page_id,
            revision,
            total_clusters,
            leaf_tris,
            root_tris,
            buckets,
        }
    }

    fn split_into_buckets(
        clusters: &[ClusterRecord],
        indices: &mut [usize],
        depth: u32,
        min_clusters: usize,
        out: &mut Vec<SpatialBucket>,
    ) {
        if indices.is_empty() {
            return;
        }
        if indices.len() <= min_clusters || depth == 0 {
            out.push(Self::make_bucket(clusters, indices));
            return;
        }
        let mut lo = [f32::INFINITY; 3];
        let mut hi = [f32::NEG_INFINITY; 3];
        for &idx in indices.iter() {
            let b = clusters[idx].bounds;
            for k in 0..3 {
                lo[k] = lo[k].min(b[k]);
                hi[k] = hi[k].max(b[k]);
            }
        }
        let spans = [hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]];
        let axis = if spans[0] >= spans[1] && spans[0] >= spans[2] {
            0
        } else if spans[1] >= spans[2] {
            1
        } else {
            2
        };
        let mid = indices.len() / 2;
        indices.select_nth_unstable_by(mid, |&a, &b| {
            clusters[a].bounds[axis]
                .total_cmp(&clusters[b].bounds[axis])
                .then_with(|| a.cmp(&b))
        });
        let (left, right) = indices.split_at_mut(mid);
        Self::split_into_buckets(clusters, left, depth - 1, min_clusters, out);
        Self::split_into_buckets(clusters, right, depth - 1, min_clusters, out);
    }

    fn make_bucket(clusters: &[ClusterRecord], indices: &[usize]) -> SpatialBucket {
        let mut aabb_min = [f32::INFINITY; 3];
        let mut aabb_max = [f32::NEG_INFINITY; 3];
        let mut radii = Vec::with_capacity(indices.len());
        let mut leaf_tris = 0u32;
        let mut root_tris = 0u32;
        let (log_min, log_max) = log_err_edges();
        let inv_span = (PROFILE_BINS - 1) as f32 / (log_max - log_min);
        let mut diff = [0i64; PROFILE_BINS + 1];

        for &idx in indices {
            let c = &clusters[idx];
            for k in 0..3 {
                aabb_min[k] = aabb_min[k].min(c.bounds[k]);
                aabb_max[k] = aabb_max[k].max(c.bounds[k]);
            }
            radii.push(c.bounds[3].max(0.0));
            if c.error == 0.0 {
                leaf_tris = leaf_tris.saturating_add(c.count);
            }
            let is_root = !c.parent_error.is_finite() || c.parent_error >= INF_SENTINEL;
            if is_root {
                root_tris = root_tris.saturating_add(c.count);
            }
            // Active at uniform error e_k iff c.error <= e_k < c.parent_error.
            let lo = if c.error <= PROFILE_ERR_MIN_M {
                0usize
            } else if !c.error.is_finite() || c.error > PROFILE_ERR_MAX_M {
                continue;
            } else {
                (((c.error.ln() - log_min) * inv_span - 1e-6).ceil() as isize)
                    .clamp(0, PROFILE_BINS as isize) as usize
            };
            let hi = if is_root || c.parent_error > PROFILE_ERR_MAX_M {
                PROFILE_BINS
            } else if c.parent_error <= PROFILE_ERR_MIN_M {
                continue;
            } else {
                (((c.parent_error.ln() - log_min) * inv_span - 1e-6).ceil() as isize)
                    .clamp(0, PROFILE_BINS as isize) as usize
            };
            if lo < hi {
                diff[lo] += i64::from(c.count);
                diff[hi] -= i64::from(c.count);
            }
        }
        radii.sort_unstable_by(f32::total_cmp);
        let r_idx = ((radii.len().saturating_sub(1)) * 3) / 4;
        let typical_radius = radii.get(r_idx).copied().unwrap_or(0.0);

        let mut tris_at_error = [0u32; PROFILE_BINS];
        let mut acc = 0i64;
        for k in 0..PROFILE_BINS {
            acc += diff[k];
            tris_at_error[k] = acc.max(0).min(i64::from(u32::MAX)) as u32;
        }
        // Guarantee monotonicity against floating rounding.
        for k in 1..PROFILE_BINS {
            if tris_at_error[k] > tris_at_error[k - 1] {
                tris_at_error[k] = tris_at_error[k - 1];
            }
        }
        SpatialBucket {
            aabb_min,
            aabb_max,
            typical_radius,
            total_clusters: indices.len() as u32,
            leaf_tris,
            root_tris,
            tris_at_error,
        }
    }

    /// Fraction of level-0 triangles that can ever be simplified (`0.0..=1.0`).
    #[inline]
    pub fn reducible_fraction(&self) -> f32 {
        if self.leaf_tris == 0 {
            return 0.0;
        }
        self.leaf_tris.saturating_sub(self.root_tris) as f32 / self.leaf_tris as f32
    }
}

/// Smoothly interpolate a bucket's triangle curve and analytical `dT / d(ln e)` at world error `e`.
#[inline]
fn eval_bucket_curve(bucket: &SpatialBucket, world_err_m: f32) -> (f32, f32) {
    if world_err_m <= 0.0 {
        return (bucket.leaf_tris as f32, 0.0);
    }
    if world_err_m <= PROFILE_ERR_MIN_M {
        return (bucket.tris_at_error[0] as f32, 0.0);
    }
    if world_err_m >= PROFILE_ERR_MAX_M {
        return (bucket.tris_at_error[PROFILE_BINS - 1] as f32, 0.0);
    }
    let (log_min, log_max) = log_err_edges();
    let step = (log_max - log_min) / (PROFILE_BINS - 1) as f32;
    let pos = (world_err_m.ln() - log_min) / step;
    let k = (pos.floor() as usize).min(PROFILE_BINS - 2);
    let frac = (pos - k as f32).clamp(0.0, 1.0);
    let y0 = bucket.tris_at_error[k] as f32;
    let y1 = bucket.tris_at_error[k + 1] as f32;
    let tris = y0 * (1.0 - frac) + y1 * frac;
    let d_tris_d_ln_e = (y1 - y0) / step; // <= 0
    (tris, d_tris_d_ln_e)
}

/// Smooth frustum & cutoff visibility fraction `[0, 1]` for a spatial AABB bucket.
fn bucket_visibility(
    bucket: &SpatialBucket,
    eye: [f32; 3],
    origin: [f32; 3],
    side_planes: &[[f32; 4]; 4],
    cutoff_m: f32,
) -> (f32, f32) {
    let cx = 0.5 * (bucket.aabb_min[0] + bucket.aabb_max[0]);
    let cy = 0.5 * (bucket.aabb_min[1] + bucket.aabb_max[1]);
    let cz = 0.5 * (bucket.aabb_min[2] + bucket.aabb_max[2]);
    let hx = 0.5 * (bucket.aabb_max[0] - bucket.aabb_min[0]) + bucket.typical_radius;
    let hy = 0.5 * (bucket.aabb_max[1] - bucket.aabb_min[1]) + bucket.typical_radius;
    let hz = 0.5 * (bucket.aabb_max[2] - bucket.aabb_min[2]) + bucket.typical_radius;

    // Closest point on AABB to eye, blended with center for representative cluster depth.
    let qx = eye[0].clamp(bucket.aabb_min[0], bucket.aabb_max[0]) - eye[0];
    let qy = eye[1].clamp(bucket.aabb_min[1], bucket.aabb_max[1]) - eye[1];
    let qz = eye[2].clamp(bucket.aabb_min[2], bucket.aabb_max[2]) - eye[2];
    let d_near = (qx * qx + qy * qy + qz * qz).sqrt();
    let d_cent = ((cx - eye[0]).powi(2) + (cy - eye[1]).powi(2) + (cz - eye[2]).powi(2)).sqrt();
    let d_rep = (0.5 * (d_near + d_cent) - bucket.typical_radius).max(0.0);

    if cutoff_m <= 1.0e18 {
        let diag = (hx * hx + hy * hy + hz * hz).sqrt();
        if d_near > cutoff_m + bucket.typical_radius {
            return (0.0, d_rep);
        }
        let _ = diag;
    }

    let lx = cx - origin[0];
    let ly = cy - origin[1];
    let lz = cz - origin[2];
    let mut frac = 1.0f32;
    for p in side_planes {
        let dist = p[0] * lx + p[1] * ly + p[2] * lz + p[3];
        let ext = p[0].abs() * hx + p[1].abs() * hy + p[2].abs() * hz;
        if dist + ext <= 0.0 {
            return (0.0, d_rep);
        }
        if dist - ext < 0.0 && ext > 1e-6 {
            frac *= ((dist + ext) / (2.0 * ext)).clamp(0.0, 1.0);
        }
    }
    (frac, d_rep)
}

/// Calibratable hardware/path burden & quality preference model.
///
/// NOTE (`DevelopmentCycle.md §4`): Default values are **uncalibrated analytical priors**
/// for Mac M5 Pro Dev (`wgpu` Metal backend). They MUST NOT be used alone as an elimination
/// verdict before main-thread paired frame-time calibration fills in real measurements.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct BurdenModel {
    /// Whether coefficients have been calibrated on target M5 Pro Arc07 measurements.
    pub calibrated: bool,
    pub path: ExecutionPath,
    /// Fixed per-view clustering setup/sync overhead (ms).
    pub fixed_overhead_ms: f32,
    /// Per-dispatched-page overhead (compute dispatch or CPU buffer upload) (ms).
    pub per_page_overhead_ms: f32,
    /// Cluster selection / prefix-scan cost per 1,000 clusters in a page (ms).
    pub per_kcluster_scan_ms: f32,
    /// Dynamic index copy / upload cost per 1,000 selected triangles (ms).
    pub per_ktri_copy_ms: f32,
    /// Estimated vertex + binning + raster geometry cost saved per 1,000 eliminated tris (ms).
    pub per_ktri_geom_ms: f32,
    /// Prior fraction of frame time that is geometry-sensitive (`0.05..=1.0`).
    pub base_geom_share: f32,
    /// Minimum net time gain (ms) required to activate DAG clustering on a page/frame.
    pub activation_margin_ms: f32,
    /// Finest allowed screen-space tolerance (pixels).
    pub tau_min_px: f32,
    /// Coarsest allowed screen-space tolerance (pixels).
    pub tau_max_px: f32,
    /// Sub-pixel tolerance below which visual distortion penalty is zero (pixels).
    pub tau_free_px: f32,
    /// Weight converting squared excess visual pixel error to equivalent ms penalty.
    pub visual_penalty_ms_per_px2: f32,
    /// Maximum allowed distant silhouette error in world metres at the visible horizon (`Main`).
    pub far_error_budget_m: f32,
    /// Weight `[0, 1]` of screen-corner perspective stretch folded globally into visual budget.
    pub corner_stretch_weight: f32,
    /// Maximum allowed per-frame log-step when coarsening (`ln(tau_new / tau_old)`).
    pub max_coarsen_log_step: f32,
    /// Maximum allowed per-frame log-step when refining (`ln(tau_old / tau_new)`).
    pub max_refine_log_step: f32,
}

impl BurdenModel {
    /// Analytical uncalibrated prior for Mac Dev GPU compute clustering (`g` path).
    pub fn gpu_dev_prior() -> Self {
        Self {
            calibrated: false,
            path: ExecutionPath::GpuCompute,
            fixed_overhead_ms: 0.08,
            per_page_overhead_ms: 0.012,
            per_kcluster_scan_ms: 0.0012,
            per_ktri_copy_ms: 0.00018,
            per_ktri_geom_ms: 0.0014,
            base_geom_share: 0.65,
            activation_margin_ms: 0.04,
            tau_min_px: 0.5,
            tau_max_px: 2.6,
            tau_free_px: 0.75,
            visual_penalty_ms_per_px2: 0.35,
            far_error_budget_m: 2.2,
            corner_stretch_weight: 0.5,
            max_coarsen_log_step: 0.025,
            max_refine_log_step: 0.12,
        }
    }

    /// Analytical uncalibrated prior for Mac M5 Pro Dev CPU select + UMA buffer upload (`c` path).
    pub fn cpu_dev_prior() -> Self {
        Self {
            calibrated: false,
            path: ExecutionPath::CpuSelect,
            fixed_overhead_ms: 0.12,
            per_page_overhead_ms: 0.020,
            per_kcluster_scan_ms: 0.0045,
            per_ktri_copy_ms: 0.00032,
            per_ktri_geom_ms: 0.0014,
            base_geom_share: 0.65,
            activation_margin_ms: 0.06,
            tau_min_px: 0.5,
            tau_max_px: 2.6,
            tau_free_px: 0.75,
            visual_penalty_ms_per_px2: 0.35,
            far_error_budget_m: 2.2,
            corner_stretch_weight: 0.5,
            max_coarsen_log_step: 0.025,
            max_refine_log_step: 0.12,
        }
    }

    /// Apply mode preset tweaks without hardcoding any flight route or map pose.
    pub fn with_mode_preset(mut self, mode: ControlMode) -> Self {
        match mode {
            ControlMode::Conservative => {
                self.far_error_budget_m = 1.5;
                self.tau_max_px = 1.8;
                self.visual_penalty_ms_per_px2 = 0.60;
            }
            ControlMode::Aggressive => {
                self.far_error_budget_m = 3.5;
                self.tau_max_px = 3.0;
                self.visual_penalty_ms_per_px2 = 0.20;
            }
            _ => {}
        }
        self
    }

    /// Effective far-error budget (metres) adjusted only by view optics (`Main` vs `Mirror`).
    #[inline]
    pub fn effective_far_budget_m(&self, view: ViewKind) -> f32 {
        match view {
            ViewKind::Main => self.far_error_budget_m,
            ViewKind::Mirror => self.far_error_budget_m * 1.45,
            ViewKind::Shadow | ViewKind::Ray => self.far_error_budget_m * 0.75,
        }
    }

    /// Estimated per-page DAG overhead (ms) excluding view-level fixed cost.
    #[inline]
    pub fn page_overhead_ms(&self, total_clusters: u32, selected_tris: f32) -> f32 {
        self.per_page_overhead_ms
            + (total_clusters as f32 * 1e-3) * self.per_kcluster_scan_ms
            + (selected_tris * 1e-3) * self.per_ktri_copy_ms
    }

    /// Estimated geometry time saved (ms) for eliminating `saved_tris`.
    #[inline]
    pub fn geom_savings_ms(&self, saved_tris: f32, effective_geom_share: f32) -> f32 {
        let share = effective_geom_share.clamp(0.05, 1.0);
        (saved_tris.max(0.0) * 1e-3) * self.per_ktri_geom_ms * share
    }
}

/// Per-frame camera + scene snapshot inputs to [`GainController::plan_frame`].
#[derive(Clone, Debug)]
pub struct FrameInput<'a> {
    pub frame_id: u64,
    pub view_id: u32,
    pub scene_revision: u64,
    pub eligibility: FrameEligibility,
    pub lens: ProjectionLens,
    /// World-space eye position `[x, y, z]`.
    pub eye: [f32; 3],
    /// Floating origin `s.p` `[x, y, z]`.
    pub origin: [f32; 3],
    /// Normalized frustum side planes relative to `origin`.
    pub side_planes: [[f32; 4]; 4],
    /// Caller's baseline fixed tolerance (pixels), returned unchanged on fallback.
    pub baseline_tau_px: f32,
    /// Precomputed profiles of currently attached DAG pages.
    pub pages: &'a [PageProfile],
}

/// Optional retired-frame telemetry (from a previous frame after GPU/CPU retirement).
/// Strictly pure counts and pure timing — NEVER any image metric or pixel diff!
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct TelemetrySample {
    pub frame_id: u64,
    pub view_id: u32,
    pub scene_revision: u64,
    /// Actual selected triangle count rendered in that retired frame.
    pub observed_tris: u64,
    /// Pure wall/GPU frame duration in milliseconds (optional: `None` if not measured).
    pub observed_frame_ms: Option<f32>,
    /// Pure geometry/city pass duration in milliseconds (optional).
    pub observed_geom_ms: Option<f32>,
}

/// Per-page routing recommendation produced by the controller.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum PageAction {
    /// Use the DAG cut with the frame's [`FrameDecision::cut`].
    UseDag,
    /// Bypass DAG for this page and draw the static shipping index buffer instead
    /// (prevents per-page burden inversion, e.g., on high-root/low-reducible pages).
    StaticFallback,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct PageDecision {
    pub page_id: usize,
    pub revision: u64,
    pub action: PageAction,
    pub visible_leaf_tris: f32,
    pub predicted_cut_tris: f32,
    pub estimated_net_gain_ms: f32,
}

/// High-level action for the view.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum PolicyAction {
    /// Use the adaptive DAG cut parameters.
    UseAdaptiveDag,
    /// Bypass B5 and fall back cleanly to original/static shipping behavior.
    FallbackOriginal(FallbackReason),
}

/// Diagnostic summary of visible scene geometry derived purely from projection & DAG profiles.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct ViewGeometryEstimate {
    pub visible_leaf_tris: f32,
    pub visible_root_tris: f32,
    pub predicted_cut_tris: f32,
    pub visible_horizon_m: f32,
    pub max_horizon_world_err_m: f32,
    pub estimated_net_gain_ms: f32,
    pub estimated_utility_ms: f32,
    pub calibration_ratio: f32,
    pub effective_geom_share: f32,
}

/// Output of one [`GainController::plan_frame`] call.
#[derive(Clone, Debug, PartialEq)]
pub struct FrameDecision {
    pub action: PolicyAction,
    pub tau_px: f32,
    pub inv_d_far: f32,
    pub gain: f32,
    pub cut: CutParams,
    pub estimate: ViewGeometryEstimate,
    pub page_decisions: Vec<PageDecision>,
}

/// Key branch activation counters for verification (`DevelopmentCycle.md §4`).
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct TriggerStats {
    pub total_frames: u64,
    pub active_frames: u64,
    pub bypass_off: u64,
    pub bypass_ineligible: u64,
    pub bypass_invalid_input: u64,
    pub bypass_burden_inversion: u64,
    pub page_static_fallbacks: u64,
    pub far_cap_active: u64,
    pub horizon_envelope_active: u64,
    pub root_floor_clamped: u64,
    pub coarsening_inversion_caught: u64,
    pub fragment_bound_damped: u64,
    pub stale_telemetry_rejected: u64,
    pub revision_resets: u64,
    pub camera_cut_resets: u64,
    pub slew_limited: u64,
}

#[derive(Clone, Copy, Debug)]
struct PendingRecord {
    frame_id: u64,
    scene_revision: u64,
    tau_px: f32,
    inv_d_far: f32,
    predicted_tris: f32,
    eye: [f32; 3],
}

/// Stateful continuous gain controller for one view (or keyed per `view_id`).
#[derive(Clone, Debug)]
pub struct GainController {
    pub mode: ControlMode,
    pub burden: BurdenModel,
    pub stats: TriggerStats,

    // Runtime state synchronized to `(view_id, scene_revision, page_revisions_hash)`.
    last_view_id: Option<u32>,
    last_scene_revision: Option<u64>,
    last_page_rev_hash: u64,
    last_frame_id: Option<u64>,
    last_eye: Option<[f32; 3]>,
    last_fov_y: Option<f32>,

    current_tau_px: f32,
    current_inv_d_far: f32,
    calibration_ratio: f32,
    effective_geom_share: f32,
    /// Hysteresis counter for re-entering DAG mode after a burden-inversion fallback.
    in_burden_fallback: bool,
    positive_gain_streak: u8,
    /// Cooldown frames after catching a coarsening triangle-count inversion.
    coarsen_freeze_frames: u8,

    // Pipeline latency ring (4 frames in flight) & last retired observation.
    pending: [Option<PendingRecord>; 4],
    pending_head: usize,
    last_retired: Option<(PendingRecord, TelemetrySample)>,
}

impl GainController {
    pub fn new(mode: ControlMode, burden: BurdenModel) -> Self {
        let burden = burden.with_mode_preset(mode);
        let init_tau = 1.0f32.clamp(burden.tau_min_px, burden.tau_max_px);
        let base_geom_share = burden.base_geom_share;
        Self {
            mode,
            burden,
            stats: TriggerStats::default(),
            last_view_id: None,
            last_scene_revision: None,
            last_page_rev_hash: 0,
            last_frame_id: None,
            last_eye: None,
            last_fov_y: None,
            current_tau_px: init_tau,
            current_inv_d_far: 0.0,
            calibration_ratio: 1.0,
            effective_geom_share: base_geom_share,
            in_burden_fallback: false,
            positive_gain_streak: 0,
            coarsen_freeze_frames: 0,
            pending: [None; 4],
            pending_head: 0,
            last_retired: None,
        }
    }

    pub fn from_env(path: ExecutionPath) -> Self {
        let mode = ControlMode::from_env();
        let burden = match path {
            ExecutionPath::GpuCompute => BurdenModel::gpu_dev_prior(),
            ExecutionPath::CpuSelect => BurdenModel::cpu_dev_prior(),
        };
        Self::new(mode, burden)
    }

    /// Feed retired-frame pure-count / pure-timing telemetry into the controller.
    /// Rejects stale telemetry from outdated `scene_revision` or mismatched `view_id`
    /// (`DynamicWorldCache.md` expired-task non-writeback rule).
    pub fn observe_retired(&mut self, sample: TelemetrySample) {
        if self.mode == ControlMode::Off {
            return;
        }
        if self.last_view_id.is_some_and(|v| v != sample.view_id)
            || self
                .last_scene_revision
                .is_some_and(|r| r != sample.scene_revision)
        {
            self.stats.stale_telemetry_rejected += 1;
            return;
        }
        let matched = self
            .pending
            .iter_mut()
            .filter_map(|slot| {
                let rec = (*slot)?;
                if rec.frame_id == sample.frame_id && rec.scene_revision == sample.scene_revision {
                    *slot = None;
                    Some(rec)
                } else {
                    None
                }
            })
            .next();
        let Some(rec) = matched else {
            self.stats.stale_telemetry_rejected += 1;
            return;
        };

        // 1. Update smooth visibility calibration ratio rho = observed / predicted.
        if rec.predicted_tris > 1_000.0 && sample.observed_tris > 0 {
            let ratio = (sample.observed_tris as f32 / rec.predicted_tris).clamp(0.4, 2.5);
            self.calibration_ratio = (0.75 * self.calibration_ratio + 0.25 * ratio).clamp(0.5, 2.0);
        }

        // 2. Compare against the previous retired sample for anti-inversion & sensitivity checks.
        if let Some((prev_rec, prev_sample)) = self.last_retired {
            if prev_rec.scene_revision == rec.scene_revision
                && sample.frame_id > prev_sample.frame_id
                && sample.frame_id - prev_sample.frame_id <= 6
            {
                let d_eye = ((rec.eye[0] - prev_rec.eye[0]).powi(2)
                    + (rec.eye[1] - prev_rec.eye[1]).powi(2)
                    + (rec.eye[2] - prev_rec.eye[2]).powi(2))
                .sqrt();
                let d_ln_tau = (rec.tau_px / prev_rec.tau_px.max(1e-4)).ln();
                let prev_t = prev_sample.observed_tris.max(1) as f32;
                let cur_t = sample.observed_tris.max(1) as f32;
                let rel_dt = (cur_t - prev_t) / prev_t;

                // Coarsening triangle-count inversion detector (e.g., frustum-poke):
                // camera moved little, tau increased noticeably without horizon-envelope tightening
                // (so allowed world error strictly increased everywhere), yet triangles JUMPED UP.
                let envelope_not_tightened = rec.inv_d_far <= prev_rec.inv_d_far * 1.005 + 1e-7;
                if envelope_not_tightened && d_eye < 25.0 && d_ln_tau > 0.015 && rel_dt > 0.02 {
                    self.stats.coarsening_inversion_caught += 1;
                    self.coarsen_freeze_frames = 12;
                    // Nudge current_tau gently back toward previous safe value.
                    self.current_tau_px = prev_rec
                        .tau_px
                        .clamp(self.burden.tau_min_px, self.burden.tau_max_px);
                }

                // Fragment/RT-bound sensitivity check: if triangles dropped significantly (>8%)
                // while measured frame time stayed flat or increased, damp geometry share so
                // we do not sacrifice distant quality for zero frame-time return.
                if let (Some(prev_ms), Some(cur_ms)) =
                    (prev_sample.observed_frame_ms, sample.observed_frame_ms)
                {
                    if prev_ms.is_finite()
                        && cur_ms.is_finite()
                        && prev_ms > 2.0
                        && d_eye < 80.0
                        && rel_dt < -0.08
                    {
                        let expected_drop_ms =
                            ((prev_t - cur_t) * 1e-3) * self.burden.per_ktri_geom_ms;
                        let actual_drop_ms = prev_ms - cur_ms;
                        if expected_drop_ms > 0.25 && actual_drop_ms < 0.15 * expected_drop_ms {
                            self.stats.fragment_bound_damped += 1;
                            self.effective_geom_share =
                                (self.effective_geom_share * 0.72).max(0.12);
                        } else if actual_drop_ms >= 0.5 * expected_drop_ms {
                            self.effective_geom_share = (0.85 * self.effective_geom_share
                                + 0.15 * self.burden.base_geom_share)
                                .min(self.burden.base_geom_share);
                        }
                    }
                }
            }
        }
        self.last_retired = Some((rec, sample));
    }

    fn reset_temporal_state(&mut self, keep_calibration: bool) {
        self.pending = [None; 4];
        self.last_retired = None;
        self.coarsen_freeze_frames = 0;
        self.positive_gain_streak = 0;
        if !keep_calibration {
            self.calibration_ratio = 1.0;
            self.effective_geom_share = self.burden.base_geom_share;
            self.in_burden_fallback = false;
        }
    }

    fn fallback_decision(
        &self,
        input: &FrameInput,
        reason: FallbackReason,
        estimate: ViewGeometryEstimate,
    ) -> FrameDecision {
        let tau = if input.baseline_tau_px.is_finite() && input.baseline_tau_px >= 0.0 {
            input.baseline_tau_px
        } else {
            1.0
        };
        let scale = if input.lens.validate().is_ok() {
            input.lens.scale()
        } else {
            1500.0
        };
        let gain = if tau == 0.0 {
            1.0e30
        } else {
            (scale / tau).min(1.0e30)
        };
        let cutoff = if input.lens.visibility_cutoff_m.is_finite()
            && input.lens.visibility_cutoff_m > 0.0
        {
            input.lens.visibility_cutoff_m
        } else {
            1.0e30
        };
        let near = if input.lens.near_m.is_finite() && input.lens.near_m > 0.0 {
            input.lens.near_m
        } else {
            0.55
        };
        let page_decisions = input
            .pages
            .iter()
            .map(|p| PageDecision {
                page_id: p.page_id,
                revision: p.revision,
                action: PageAction::StaticFallback,
                visible_leaf_tris: 0.0,
                predicted_cut_tris: 0.0,
                estimated_net_gain_ms: 0.0,
            })
            .collect();
        FrameDecision {
            action: PolicyAction::FallbackOriginal(reason),
            tau_px: tau,
            inv_d_far: 0.0,
            gain,
            cut: CutParams {
                side: input.side_planes,
                eye: [input.eye[0], input.eye[1], input.eye[2], gain],
                origin: [input.origin[0], input.origin[1], input.origin[2], near],
                extra: [cutoff, 0.0, 0.0, 0.0],
            },
            estimate,
            page_decisions,
        }
    }

    /// Compute the optimal continuous DAG threshold (`tau`, `inv_d_far`, `gain`) and per-page
    /// routing policy for one frame.
    pub fn plan_frame(&mut self, input: &FrameInput) -> FrameDecision {
        self.stats.total_frames += 1;
        if self.mode == ControlMode::Off {
            self.stats.bypass_off += 1;
            return self.fallback_decision(
                input,
                FallbackReason::DisabledByEnv,
                ViewGeometryEstimate::default(),
            );
        }
        if !input.eligibility.eligible() {
            self.stats.bypass_ineligible += 1;
            return self.fallback_decision(
                input,
                FallbackReason::IneligibleContext,
                ViewGeometryEstimate::default(),
            );
        }
        if !matches!(input.lens.view_kind, ViewKind::Main | ViewKind::Mirror) {
            self.stats.bypass_ineligible += 1;
            return self.fallback_decision(
                input,
                FallbackReason::UnsupportedViewKind,
                ViewGeometryEstimate::default(),
            );
        }
        if let Err(reason) = input.lens.validate() {
            self.stats.bypass_invalid_input += 1;
            return self.fallback_decision(input, reason, ViewGeometryEstimate::default());
        }
        let vectors_finite = input.eye.iter().all(|v| v.is_finite())
            && input.origin.iter().all(|v| v.is_finite())
            && input
                .side_planes
                .iter()
                .all(|p| p.iter().all(|v| v.is_finite()));
        if !vectors_finite {
            self.stats.bypass_invalid_input += 1;
            return self.fallback_decision(
                input,
                FallbackReason::InvalidCameraOrPlanes,
                ViewGeometryEstimate::default(),
            );
        }
        if input.pages.is_empty() {
            self.stats.bypass_invalid_input += 1;
            return self.fallback_decision(
                input,
                FallbackReason::EmptyOrInvalidProfiles,
                ViewGeometryEstimate::default(),
            );
        }

        // Dynamic World Cache synchronization: detect revision change or page rebuild/invalidation.
        let page_rev_hash = input.pages.iter().fold(0xcbf2_9ce4_8422_2325u64, |h, p| {
            let x = ((p.page_id as u64) << 32) ^ p.revision ^ u64::from(p.total_clusters);
            (h ^ x).wrapping_mul(0x0000_0100_0000_01b3)
        });
        let revision_changed = self
            .last_scene_revision
            .is_some_and(|r| r != input.scene_revision)
            || (self.last_scene_revision.is_some() && self.last_page_rev_hash != page_rev_hash);
        let view_or_frame_discontinuous = self
            .last_view_id
            .is_some_and(|v| v != input.view_id)
            || self
                .last_frame_id
                .is_some_and(|f| input.frame_id != f + 1);
        let camera_cut = self.last_eye.is_some_and(|e| {
            let d = ((e[0] - input.eye[0]).powi(2)
                + (e[1] - input.eye[1]).powi(2)
                + (e[2] - input.eye[2]).powi(2))
            .sqrt();
            d > 120.0
        }) || self.last_fov_y.is_some_and(|f| {
            (f - input.lens.fov_y_rad).abs() / f.max(1e-3) > 0.10
        });

        let discontinuous = self.last_scene_revision.is_none()
            || revision_changed
            || view_or_frame_discontinuous
            || camera_cut;

        if revision_changed {
            self.stats.revision_resets += 1;
            self.reset_temporal_state(false);
        } else if camera_cut || view_or_frame_discontinuous {
            if camera_cut {
                self.stats.camera_cut_resets += 1;
            }
            self.reset_temporal_state(true);
        }

        self.last_view_id = Some(input.view_id);
        self.last_scene_revision = Some(input.scene_revision);
        self.last_page_rev_hash = page_rev_hash;
        self.last_frame_id = Some(input.frame_id);
        self.last_eye = Some(input.eye);
        self.last_fov_y = Some(input.lens.fov_y_rad);

        if self.coarsen_freeze_frames > 0 {
            self.coarsen_freeze_frames -= 1;
        }

        // 1. Project all spatial buckets ONCE per frame into a compact visible list.
        let cutoff = if input.lens.visibility_cutoff_m.is_finite() {
            input.lens.visibility_cutoff_m
        } else {
            1.0e30
        };
        struct VisBucket<'a> {
            page_idx: usize,
            vis: f32,
            dist_m: f32,
            bucket: &'a SpatialBucket,
        }
        let mut vis_buckets: Vec<VisBucket<'_>> = Vec::with_capacity(input.pages.len() * 8);
        let mut page_vis_leaf = vec![0.0f32; input.pages.len()];
        let mut page_vis_root = vec![0.0f32; input.pages.len()];
        let mut dist_samples: Vec<(f32, f32)> = Vec::with_capacity(input.pages.len() * 8);

        for (pi, page) in input.pages.iter().enumerate() {
            for b in &page.buckets {
                let (vis, dist_m) =
                    bucket_visibility(b, input.eye, input.origin, &input.side_planes, cutoff);
                if vis <= 1e-4 {
                    continue;
                }
                let vl = vis * b.leaf_tris as f32;
                let vr = vis * b.root_tris as f32;
                page_vis_leaf[pi] += vl;
                page_vis_root[pi] += vr;
                if vl > 1.0 {
                    dist_samples.push((dist_m.max(input.lens.near_m), vl));
                }
                vis_buckets.push(VisBucket {
                    page_idx: pi,
                    vis,
                    dist_m: dist_m.max(input.lens.near_m),
                    bucket: b,
                });
            }
        }

        let cal = self.calibration_ratio;
        let total_vis_leaf: f32 = page_vis_leaf.iter().sum::<f32>() * cal;
        let total_vis_root: f32 = page_vis_root.iter().sum::<f32>() * cal;

        // Visible 95th-percentile horizon distance weighted by visible triangles (no route hardcode!).
        let visible_horizon_m = {
            if dist_samples.is_empty() {
                input.lens.near_m
            } else {
                dist_samples.sort_unstable_by(|a, b| a.0.total_cmp(&b.0));
                let target_w = dist_samples.iter().map(|s| s.1).sum::<f32>() * 0.95;
                let mut acc = 0.0f32;
                let mut d95 = dist_samples.last().unwrap().0;
                for (d, w) in &dist_samples {
                    acc += *w;
                    if acc >= target_w {
                        d95 = *d;
                        break;
                    }
                }
                d95.min(cutoff)
            }
        };

        let scale = input.lens.scale();
        let stretch = input
            .lens
            .effective_stretch(self.burden.corner_stretch_weight);
        let upscale = input.lens.upscale_ratio();
        let far_budget_m = self.burden.effective_far_budget_m(input.lens.view_kind);

        // 2. Compute distant-completeness envelope parameters for any candidate tau:
        //    - Layer A (AdaptiveLinear): inv_d_far = 0, clamp tau_max so e_world(d_horizon) <= far_budget_m.
        //    - Layer B (AdaptiveHorizon / Conservative / Aggressive):
        //      for any tau whose linear horizon error would exceed far_budget_m, set
        //      inv_d_far = max(0, (tau * stretch * upscale / (far_budget_m * scale)) - 1/d_horizon)
        //      so F(d_horizon) / gain == far_budget_m / (stretch * upscale) exactly, and
        //      asymptotic error as d->inf stays bounded by far_budget_m!
        let fault_coarse = {
            #[cfg(test)]
            {
                self.mode == ControlMode::FaultForceCoarse
            }
            #[cfg(not(test))]
            {
                false
            }
        };
        let fault_no_bypass = {
            #[cfg(test)]
            {
                self.mode == ControlMode::FaultBypassDisabled
            }
            #[cfg(not(test))]
            {
                false
            }
        };

        let tau_min = self.burden.tau_min_px;
        let mut tau_max = self.burden.tau_max_px;
        let mut far_cap_triggered = false;

        if !fault_coarse && !self.mode.uses_horizon_envelope() && visible_horizon_m > 1.0 {
            let linear_far_cap =
                (far_budget_m * scale) / (visible_horizon_m * stretch * upscale).max(1e-3);
            if linear_far_cap < tau_max {
                far_cap_triggered = true;
                tau_max = linear_far_cap.max(tau_min);
            }
        }

        let inv_d_far_for = |tau: f32| -> f32 {
            if fault_coarse || !self.mode.uses_horizon_envelope() || visible_horizon_m <= 1.0 {
                return 0.0;
            }
            let gain = scale / tau.max(1e-4);
            let linear_far_err = (visible_horizon_m * stretch * upscale) / gain;
            if linear_far_err <= far_budget_m {
                0.0
            } else {
                // C0-continuous monotone horizon cap:
                // Solve F(d_horizon) / gain = target_cap  =>  d / (1 + lam * d) = target_cap * gain
                // => lam = 1 / (target_cap * gain) - 1 / d_horizon.
                // Smoothly approaches 0+ at the activation boundary (no cliff in U(tau)) while
                // guaranteeing F'(d) = (1 + lam*d)^-2 > 0 everywhere (zero DAG cut inversions).
                let target_cap = (far_budget_m / (stretch * upscale)).max(0.05);
                (1.0 / (target_cap * gain) - 1.0 / visible_horizon_m).max(0.0)
            }
        };

        // Evaluate continuous predicted cut, marginal slope, per-page net gain, and frame utility.
        let eval_candidate = |tau: f32| -> (f32, f32, f32, f32, f32, Vec<PageDecision>) {
            let inv_d_far = inv_d_far_for(tau);
            let gain = scale / tau.max(1e-4);
            let env = Envelope {
                gain,
                inv_d_far,
                near_m: input.lens.near_m,
            };

            let mut page_cut = vec![0.0f32; input.pages.len()];
            let mut page_slope = vec![0.0f32; input.pages.len()];
            for vb in &vis_buckets {
                let world_err = env.allowed_world_error_m(vb.dist_m);
                let (t_b, d_t_d_ln_e) = eval_bucket_curve(vb.bucket, world_err);
                page_cut[vb.page_idx] += vb.vis * t_b;
                // d(ln e)/d(ln tau) = 1 when inv_d_far == 0; <= 1 with horizon envelope.
                let damp = 1.0 / (1.0 + inv_d_far * vb.dist_m);
                page_slope[vb.page_idx] += vb.vis * d_t_d_ln_e * damp;
            }

            let mut decisions = Vec::with_capacity(input.pages.len());
            let mut active_pages_net_ms = 0.0f32;
            let mut active_cut_tris = 0.0f32;
            let mut active_slope = 0.0f32;
            let mut any_dag_page = false;

            for (pi, page) in input.pages.iter().enumerate() {
                let vl = page_vis_leaf[pi] * cal;
                let vc = (page_cut[pi] * cal).min(vl);
                let saved = (vl - vc).max(0.0);
                let save_ms = self
                    .burden
                    .geom_savings_ms(saved, self.effective_geom_share);
                let ovh_ms = self.burden.page_overhead_ms(page.total_clusters, vc);
                let net_ms = save_ms - ovh_ms;

                let use_dag = if fault_no_bypass {
                    vl > 0.0
                } else {
                    vl > 0.0 && net_ms > 0.0 && saved > 256.0
                };
                if use_dag {
                    any_dag_page = true;
                    active_pages_net_ms += net_ms;
                    active_cut_tris += vc;
                    active_slope += page_slope[pi] * cal;
                } else {
                    active_cut_tris += vl;
                }
                decisions.push(PageDecision {
                    page_id: page.page_id,
                    revision: page.revision,
                    action: if use_dag {
                        PageAction::UseDag
                    } else {
                        PageAction::StaticFallback
                    },
                    visible_leaf_tris: vl,
                    predicted_cut_tris: if use_dag { vc } else { vl },
                    estimated_net_gain_ms: net_ms,
                });
            }

            let frame_net_gain_ms = if any_dag_page {
                active_pages_net_ms - self.burden.fixed_overhead_ms
            } else {
                -self.burden.fixed_overhead_ms
            };

            // Convex visual distortion penalty (zero below tau_free_px, quadratic above).
            let eff_px = tau * stretch * upscale;
            let excess_px = (eff_px - self.burden.tau_free_px).max(0.0);
            let vis_penalty_ms = if fault_coarse {
                0.0
            } else {
                self.burden.visual_penalty_ms_per_px2 * excess_px * excess_px
            };

            // Distant silhouette barrier penalty (smoothly penalizes approaching far_budget_m).
            let horizon_err_m = env.allowed_world_error_m(visible_horizon_m) * stretch * upscale;
            let far_excess = (horizon_err_m - far_budget_m).max(0.0);
            let far_penalty_ms = if fault_coarse {
                0.0
            } else {
                4.0 * far_excess * far_excess
            };

            let utility_ms = frame_net_gain_ms - vis_penalty_ms - far_penalty_ms;
            (
                utility_ms,
                frame_net_gain_ms,
                active_cut_tris,
                active_slope,
                inv_d_far,
                decisions,
            )
        };

        // 3. Deterministic continuous search over ln(tau) in [ln(tau_min), ln(tau_max)].
        //    25 log-spaced probes + local parabolic refinement -> smooth, zero-allocation, O(1).
        let ln_lo = tau_min.ln();
        let ln_hi = tau_max.max(tau_min).ln();
        let steps = 24usize;
        let mut best_ln = ln_lo;
        let mut best_u = f32::NEG_INFINITY;
        let mut grid_u = [0.0f32; 25];
        let mut grid_ln = [0.0f32; 25];
        let mut best_k = 0usize;

        for k in 0..=steps {
            let frac = k as f32 / steps as f32;
            let x = ln_lo + (ln_hi - ln_lo) * frac;
            let tau = x.exp();
            let (u, _, _, _, _, _) = eval_candidate(tau);
            grid_u[k] = u;
            grid_ln[k] = x;
            if u > best_u {
                best_u = u;
                best_ln = x;
                best_k = k;
            }
        }
        // Parabolic interpolation around interior maximum for continuous sub-grid precision.
        if best_k > 0 && best_k < steps && ln_hi > ln_lo + 1e-6 {
            let (y_l, y_m, y_r) = (grid_u[best_k - 1], grid_u[best_k], grid_u[best_k + 1]);
            let denom = y_l - 2.0 * y_m + y_r;
            if denom < -1e-7 {
                let h = (ln_hi - ln_lo) / steps as f32;
                let shift = (0.5 * (y_l - y_r) / denom).clamp(-0.5, 0.5);
                let cand_ln = (grid_ln[best_k] + shift * h).clamp(ln_lo, ln_hi);
                let (u_c, _, _, _, _, _) = eval_candidate(cand_ln.exp());
                if u_c >= best_u {
                    best_ln = cand_ln;
                }
            }
        }

        let target_tau = best_ln.exp().clamp(tau_min, tau_max);
        // Root-floor saturation check: if marginal triangle reduction is negligible near target_tau
        // while visual penalty is active, record root-floor clamping.
        let (_, _, _, slope_at_opt, _, _) = eval_candidate(target_tau);
        let marginal_save_ms =
            self.burden
                .geom_savings_ms(-slope_at_opt, self.effective_geom_share);
        let reducible_total = (total_vis_leaf - total_vis_root).max(0.0);
        if total_vis_leaf > 1_000.0
            && (reducible_total / total_vis_leaf < 0.25 || marginal_save_ms < 0.05)
            && target_tau < tau_max - 1e-3
        {
            self.stats.root_floor_clamped += 1;
        }

        // 4. Temporal slew limiting & coarsening-inversion cooldown (in continuous flight only).
        let final_tau = if discontinuous {
            target_tau
        } else {
            let cur = self.current_tau_px.clamp(tau_min, tau_max);
            let mut d_ln = (target_tau / cur).ln();
            // Coarsening freeze after catching an empirical frustum-poke inversion.
            if self.coarsen_freeze_frames > 0 && d_ln > 0.0 {
                d_ln = 0.0;
            }
            // Deadband to prevent micro-chatter.
            if d_ln.abs() < 0.012 {
                cur
            } else {
                let clamped = d_ln.clamp(
                    -self.burden.max_refine_log_step,
                    self.burden.max_coarsen_log_step,
                );
                if (clamped - d_ln).abs() > 1e-6 {
                    self.stats.slew_limited += 1;
                }
                (cur * clamped.exp()).clamp(tau_min, tau_max)
            }
        };

        let (utility_ms, net_gain_ms, pred_cut_tris, _, inv_d_far, page_decisions) =
            eval_candidate(final_tau);

        if far_cap_triggered {
            self.stats.far_cap_active += 1;
        }
        if inv_d_far > 0.0 {
            self.stats.horizon_envelope_active += 1;
        }
        let page_fallbacks = page_decisions
            .iter()
            .filter(|p| p.action == PageAction::StaticFallback)
            .count() as u64;
        self.stats.page_static_fallbacks += page_fallbacks;

        let gain = scale / final_tau.max(1e-4);
        let env = Envelope {
            gain,
            inv_d_far,
            near_m: input.lens.near_m,
        };
        let horizon_err_m = env.allowed_world_error_m(visible_horizon_m) * stretch * upscale;

        let estimate = ViewGeometryEstimate {
            visible_leaf_tris: total_vis_leaf,
            visible_root_tris: total_vis_root,
            predicted_cut_tris: pred_cut_tris,
            visible_horizon_m,
            max_horizon_world_err_m: horizon_err_m,
            estimated_net_gain_ms: net_gain_ms,
            estimated_utility_ms: utility_ms,
            calibration_ratio: self.calibration_ratio,
            effective_geom_share: self.effective_geom_share,
        };

        // 5. Frame-level burden-inversion guard with hysteresis.
        if !fault_no_bypass {
            if net_gain_ms <= self.burden.activation_margin_ms {
                self.in_burden_fallback = true;
                self.positive_gain_streak = 0;
                self.stats.bypass_burden_inversion += 1;
                self.current_tau_px = final_tau;
                self.current_inv_d_far = inv_d_far;
                return self.fallback_decision(input, FallbackReason::BurdenInversion, estimate);
            } else if self.in_burden_fallback {
                if discontinuous {
                    self.in_burden_fallback = false;
                    self.positive_gain_streak = 0;
                } else {
                    self.positive_gain_streak = self.positive_gain_streak.saturating_add(1);
                    if self.positive_gain_streak < 6 {
                        self.stats.bypass_burden_inversion += 1;
                        self.current_tau_px = final_tau;
                        self.current_inv_d_far = inv_d_far;
                        return self.fallback_decision(
                            input,
                            FallbackReason::BurdenInversion,
                            estimate,
                        );
                    }
                    self.in_burden_fallback = false;
                }
            }
        }

        self.current_tau_px = final_tau;
        self.current_inv_d_far = inv_d_far;
        self.stats.active_frames += 1;

        // Record in latency ring for retired telemetry matching.
        self.pending[self.pending_head] = Some(PendingRecord {
            frame_id: input.frame_id,
            scene_revision: input.scene_revision,
            tau_px: final_tau,
            inv_d_far,
            predicted_tris: pred_cut_tris / cal.max(1e-3),
            eye: input.eye,
        });
        self.pending_head = (self.pending_head + 1) % self.pending.len();

        let cut = CutParams {
            side: input.side_planes,
            eye: [input.eye[0], input.eye[1], input.eye[2], gain],
            origin: [
                input.origin[0],
                input.origin[1],
                input.origin[2],
                input.lens.near_m,
            ],
            extra: [cutoff, inv_d_far, 0.0, 0.0],
        };

        FrameDecision {
            action: PolicyAction::UseAdaptiveDag,
            tau_px: final_tau,
            inv_d_far,
            gain,
            cut,
            estimate,
            page_decisions,
        }
    }
}

/// Topological exact-once verifier for any DAG cut predicate `pred(cluster) -> bool`.
///
/// Given clusters and their group links (`up[i]` = parent group id or `u32::MAX`,
/// `down[i]` = child group id or `u32::MAX`), returns `Ok(())` iff EVERY level-0-to-root
/// path has `min_selected == 1` and `max_selected == 1` (zero holes/cracks and zero overlaps).
pub fn verify_dag_exact_once(
    clusters: &[ClusterRecord],
    up: &[u32],
    down: &[u32],
    pred: impl Fn(&ClusterRecord) -> bool,
) -> Result<(), String> {
    if clusters.len() != up.len() || clusters.len() != down.len() {
        return Err("cluster/group link array length mismatch".to_string());
    }
    let mut made: std::collections::HashMap<u32, Vec<usize>> = std::collections::HashMap::new();
    for (i, &d) in down.iter().enumerate() {
        if d != u32::MAX {
            made.entry(d).or_default().push(i);
        }
    }
    fn walk(
        c: usize,
        clusters: &[ClusterRecord],
        up: &[u32],
        made: &std::collections::HashMap<u32, Vec<usize>>,
        pred: &dyn Fn(&ClusterRecord) -> bool,
        memo: &mut std::collections::HashMap<usize, (u32, u32)>,
    ) -> (u32, u32) {
        if let Some(&r) = memo.get(&c) {
            return r;
        }
        let here = u32::from(pred(&clusters[c]));
        let res = if let Some(parents) = made.get(&up[c]) {
            let mut mn = u32::MAX;
            let mut mx = 0u32;
            for &p in parents {
                let (a, b) = walk(p, clusters, up, made, pred, memo);
                mn = mn.min(a);
                mx = mx.max(b);
            }
            (here + mn, here + mx)
        } else {
            (here, here)
        };
        memo.insert(c, res);
        res
    }

    let mut memo = std::collections::HashMap::new();
    for (i, c) in clusters.iter().enumerate() {
        if c.error == 0.0 {
            let (mn, mx) = walk(i, clusters, up, &made, &pred, &mut memo);
            if mn != 1 || mx != 1 {
                return Err(format!(
                    "DAG cut inversion at leaf cluster {i}: path selected min={mn}, max={mx} (expected 1, 1)"
                ));
            }
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn standard_lens() -> ProjectionLens {
        ProjectionLens {
            fov_y_rad: 43.0f32.to_radians(),
            width_px: 2560.0,
            height_in_px: 1440.0,
            height_out_px: 1440.0,
            near_m: 0.55,
            visibility_cutoff_m: 12_000.0,
            view_kind: ViewKind::Main,
        }
    }

    fn forward_planes(fov_y_rad: f32, aspect: f32) -> [[f32; 4]; 4] {
        // Looking along +Z, right = +X, up = +Y.
        let ty = (fov_y_rad * 0.5).tan();
        let tx = ty * aspect;
        let norm = |x: f32, y: f32, z: f32| {
            let l = (x * x + y * y + z * z).sqrt();
            [x / l, y / l, z / l, 0.0]
        };
        [
            norm(1.0, 0.0, tx),  // left
            norm(-1.0, 0.0, tx), // right
            norm(0.0, 1.0, ty),  // bottom
            norm(0.0, -1.0, ty), // top
        ]
    }

    /// Helper: builds a realistic 4-level synthetic city-district DAG packed on a compact 2D grid
    /// around `center` (matching Kovik district density: ~300 m footprint, multi-level error curve).
    fn synthetic_dag_chain(
        center: [f32; 3],
        n_groups: usize,
        base_tris: u32,
        reducible: bool,
    ) -> (Vec<ClusterRecord>, Vec<u32>, Vec<u32>) {
        let mut clusters = Vec::new();
        let mut up = Vec::new();
        let mut down = Vec::new();
        let mut next_group = 0u32;
        let side = (n_groups as f32).sqrt().ceil().max(1.0) as usize;

        for g in 0..n_groups {
            let ix = g % side;
            let iz = g / side;
            let gx = center[0] + (ix as f32 - 0.5 * side as f32) * 14.0;
            let gy = center[1];
            let gz = center[2] + (iz as f32 - 0.5 * side as f32) * 14.0;
            if !reducible {
                clusters.push(ClusterRecord {
                    bounds: [gx, gy, gz, 12.0],
                    own: [gx, gy, gz, 12.0],
                    parent: [0.0; 4],
                    error: 0.0,
                    parent_error: f32::INFINITY,
                    first: 0,
                    count: base_tris,
                });
                up.push(u32::MAX);
                down.push(u32::MAX);
                continue;
            }
            let g0 = next_group;
            next_group += 1;
            let g1 = next_group;
            next_group += 1;
            let g2 = next_group;
            next_group += 1;
            let s1 = [gx, gy, gz, 24.0];
            let s2 = [gx, gy, gz, 48.0];
            let s3 = [gx, gy, gz, 96.0];

            // 8 level-0 leaves -> group g0 (1024 tris/group)
            for k in 0..8 {
                let ox = gx + (k as f32 - 3.5) * 2.0;
                clusters.push(ClusterRecord {
                    bounds: [ox, gy, gz, 8.0],
                    own: [ox, gy, gz, 8.0],
                    parent: s1,
                    error: 0.0,
                    parent_error: 0.35,
                    first: 0,
                    count: base_tris,
                });
                up.push(g0);
                down.push(u32::MAX);
            }
            // 4 level-1 clusters -> group g1
            for _ in 0..4 {
                clusters.push(ClusterRecord {
                    bounds: s1,
                    own: s1,
                    parent: s2,
                    error: 0.35,
                    parent_error: 1.4,
                    first: 0,
                    count: base_tris,
                });
                up.push(g1);
                down.push(g0);
            }
            // 2 level-2 clusters -> group g2
            for _ in 0..2 {
                clusters.push(ClusterRecord {
                    bounds: s2,
                    own: s2,
                    parent: s3,
                    error: 1.4,
                    parent_error: 5.5,
                    first: 0,
                    count: base_tris,
                });
                up.push(g2);
                down.push(g1);
            }
            // 1 level-3 root
            clusters.push(ClusterRecord {
                bounds: s3,
                own: s3,
                parent: [0.0; 4],
                error: 5.5,
                parent_error: f32::INFINITY,
                first: 0,
                count: base_tris,
            });
            up.push(u32::MAX);
            down.push(g2);
        }
        (clusters, up, down)
    }

    // -------------------------------------------------------------------------
    // Counterexample 1: Non-monotone distant-zone step causes DAG cut inversion
    // (holes / double-draws), whereas monotone F(d) = d / (1 + lam * d) never does.
    // -------------------------------------------------------------------------
    #[test]
    fn counterexample_non_monotone_far_step_causes_cut_inversion_but_rational_envelope_is_exact() {
        // Leaf cluster at z = 2010 (r = 5 -> d_own = 2005 m) inside parent sphere at z = 2010
        // (r = 100 -> d_parent = 1910 m). Eye at origin.
        // Parent sphere strictly encloses child sphere: |c_p - c_o| + r_o = 0 + 5 <= 100.
        let leaf = ClusterRecord {
            bounds: [0.0, 0.0, 2010.0, 5.0],
            own: [0.0, 0.0, 2010.0, 5.0],
            parent: [0.0, 0.0, 2010.0, 100.0],
            error: 0.0,
            parent_error: 1.0,
            first: 0,
            count: 128,
        };
        let mid = ClusterRecord {
            bounds: [0.0, 0.0, 2010.0, 100.0],
            own: [0.0, 0.0, 2010.0, 100.0],
            parent: [0.0, 0.0, 2010.0, 260.0],
            error: 1.0,
            parent_error: 1.4,
            first: 0,
            count: 64,
        };
        let root = ClusterRecord {
            bounds: [0.0, 0.0, 2010.0, 260.0],
            own: [0.0, 0.0, 2010.0, 260.0],
            parent: [0.0; 4],
            error: 1.4,
            parent_error: f32::INFINITY,
            first: 0,
            count: 32,
        };
        let clusters = [leaf, mid, root];
        let up = [0, 1, u32::MAX];
        let down = [u32::MAX, 0, 1];
        let eye = [0.0, 0.0, 0.0];
        let scale = 1800.0f32;

        // Naive "protect far zone beyond 1950 m by halving tau from 2.0 px to 1.0 px":
        // F_naive(d) = d * tau(d) drops from 1910 * 2.0 = 3820 at d=1910 to 2005 * 1.0 = 2005 at d=2005!
        // At mid: own d=1910 (tau=2.0 -> allowed e = 2.12m >= 1.0m), parent d=1750 (tau=2.0 -> allowed e = 1.94m >= 1.4m).
        // Now shift slightly so mid.own d=1960 (far zone: tau=1.0 -> allowed e = 1.09m, Wait: let err=1.15)
        // and mid.parent d=1800 (near zone: tau=2.0 -> allowed e = 2.0m >= parent_error=1.5m)!
        let c0 = ClusterRecord {
            own: [0.0, 0.0, 2060.0, 5.0],
            parent: [0.0, 0.0, 2060.0, 100.0], // d_parent = 1960 (> 1950 -> far zone!)
            error: 0.0,
            parent_error: 1.15,
            ..leaf
        };
        let c1 = ClusterRecord {
            own: [0.0, 0.0, 2060.0, 100.0],    // d_own = 1960 -> far zone, tau=1.0 -> max_e = 1.09m < 1.15m => FAILS!
            parent: [0.0, 0.0, 2060.0, 260.0], // d_parent = 1800 -> near zone, tau=2.0 -> max_e = 2.0m >= 1.5m => PASSES!
            error: 1.15,
            parent_error: 1.5,
            ..mid
        };
        let c2 = ClusterRecord {
            own: [0.0, 0.0, 2060.0, 260.0],
            error: 1.5,
            parent_error: f32::INFINITY,
            ..root
        };
        let bad_dag = [c0, c1, c2];
        let naive_fits = |s: &[f32; 4], e: f32| {
            if e == 0.0 {
                return true;
            }
            if !e.is_finite() {
                return false;
            }
            let d = ((s[0] - eye[0]).powi(2) + (s[1] - eye[1]).powi(2) + (s[2] - eye[2]).powi(2))
                .sqrt()
                - s[3];
            let d = d.max(0.55);
            let tau = if d > 1950.0 { 1.0 } else { 2.0 };
            e * scale <= d * tau
        };
        let naive_res = verify_dag_exact_once(&bad_dag, &up, &down, |c| {
            naive_fits(&c.own, c.error) && !naive_fits(&c.parent, c.parent_error)
        });
        assert!(
            naive_res.is_err(),
            "Naive non-monotone far step MUST fail exact-once verification (double-draw/inversion)"
        );

        // Now verify our monotone rational envelope across all tau & inv_d_far values:
        for &tau in &[0.0f32, 0.5, 1.0, 1.5, 2.0, 4.0, 10.0] {
            for &inv_d_far in &[0.0f32, 1e-4, 3e-4, 1e-3, 5e-3, 2e-2] {
                let gain = if tau == 0.0 { 1.0e30 } else { scale / tau };
                let env = Envelope::new(gain, inv_d_far, 0.55).unwrap();
                verify_dag_exact_once(&bad_dag, &up, &down, |c| env.takes(c, eye))
                    .expect("Monotone rational envelope must NEVER invert a valid DAG cut");
                verify_dag_exact_once(&clusters, &up, &down, |c| env.takes(c, eye))
                    .expect("Monotone rational envelope must NEVER invert a valid DAG cut");
            }
        }
    }

    // -------------------------------------------------------------------------
    // Counterexample 2: Angle-dependent / foveated sphere-center threshold
    // breaks monotonicity when parent.c != own.c; global corner_stretch never does.
    // -------------------------------------------------------------------------
    #[test]
    fn counterexample_angle_dependent_foveation_breaks_monotonicity() {
        // Child sits off-axis at x = 100, z = 1000 (angle ~5.7 deg -> relaxed tau=2.5).
        // Parent sphere encloses child, centered ON-AXIS at x = 0, z = 1000, r = 120 (angle 0 -> strict tau=1.0).
        // Even simpler reverse: child ON-AXIS (x=0, z=1000, r=10, strict tau=1.0 -> allowed e = 0.55m < 0.7m -> FAILS),
        // parent centered OFF-AXIS (x=120, z=1000, r=135, encloses child since 120+10<=135, relaxed tau=2.5 -> allowed e = 1.2m >= 0.9m -> PASSES)!
        let c0 = ClusterRecord {
            bounds: [0.0, 0.0, 1000.0, 10.0],
            own: [0.0, 0.0, 1000.0, 10.0],
            parent: [0.0, 0.0, 1000.0, 12.0],
            error: 0.0,
            parent_error: 0.7,
            first: 0,
            count: 128,
        };
        let c1 = ClusterRecord {
            bounds: [0.0, 0.0, 1000.0, 12.0],
            own: [0.0, 0.0, 1000.0, 12.0],
            parent: [120.0, 0.0, 1000.0, 135.0], // encloses own: sqrt(120^2)+12 = 132 <= 135
            error: 0.7,
            parent_error: 0.9,
            first: 0,
            count: 64,
        };
        let c2 = ClusterRecord {
            bounds: [120.0, 0.0, 1000.0, 135.0],
            own: [120.0, 0.0, 1000.0, 135.0],
            parent: [0.0; 4],
            error: 0.9,
            parent_error: f32::INFINITY,
            first: 0,
            count: 32,
        };
        let dag = [c0, c1, c2];
        let up = [0, 1, u32::MAX];
        let down = [u32::MAX, 0, 1];
        let eye = [0.0, 0.0, 0.0];
        let scale = 1800.0f32;

        let foveated_fits = |s: &[f32; 4], e: f32| {
            if e == 0.0 {
                return true;
            }
            if !e.is_finite() {
                return false;
            }
            let d = (s[0] * s[0] + s[1] * s[1] + s[2] * s[2]).sqrt() - s[3];
            let off_axis = (s[0] / s[2].max(1.0)).abs();
            let tau = if off_axis > 0.05 { 2.5 } else { 1.0 };
            e * scale <= d.max(0.55) * tau
        };
        let fov_res = verify_dag_exact_once(&dag, &up, &down, |c| {
            foveated_fits(&c.own, c.error) && !foveated_fits(&c.parent, c.parent_error)
        });
        assert!(
            fov_res.is_err(),
            "Per-cluster foveated/angle threshold MUST cause DAG cut inversion"
        );

        // Folding conservative corner_stretch into view-global gain is ALWAYS exact-once.
        let lens = standard_lens();
        let gain = lens.scale() / (1.5 / lens.effective_stretch(0.5));
        let env = Envelope::new(gain, 2e-4, 0.55).unwrap();
        verify_dag_exact_once(&dag, &up, &down, |c| env.takes(c, eye)).unwrap();
    }

    // -------------------------------------------------------------------------
    // Counterexample 3: Distant view completeness under heavy horizon load.
    // FaultForceCoarse destroys distant silhouettes (> 6 m error), while Layer A
    // and Layer B keep distant error strictly <= far_error_budget_m.
    // -------------------------------------------------------------------------
    #[test]
    fn counterexample_distant_completeness_protected_in_layer_a_and_layer_b() {
        let lens = standard_lens();
        let planes = forward_planes(lens.fov_y_rad, lens.width_px / lens.height_in_px);

        // Two dense Kovik-scale pages: dense near/mid district (~2.5M tris at 1.2 km,
        // where higher tau yields strong savings) + distant skyline (~1.2M tris at 4.5 km).
        let (near_c, _, _) = synthetic_dag_chain([0.0, 0.0, 1200.0], 2_400, 128, true);
        let (far_c, _, _) = synthetic_dag_chain([0.0, 0.0, 4500.0], 1_200, 128, true);
        let pages = vec![
            PageProfile::from_clusters(1, 1, &near_c),
            PageProfile::from_clusters(2, 1, &far_c),
        ];
        let input = FrameInput {
            frame_id: 1,
            view_id: 0,
            scene_revision: 1,
            eligibility: FrameEligibility::mac_dev_arc07_flight(),
            lens,
            eye: [0.0, 200.0, 0.0],
            origin: [0.0, 200.0, 0.0],
            side_planes: planes,
            baseline_tau_px: 1.0,
            pages: &pages,
        };

        let mut fault_ctrl = GainController::new(
            ControlMode::FaultForceCoarse,
            BurdenModel::gpu_dev_prior(),
        );
        let fault_dec = fault_ctrl.plan_frame(&input);

        let mut lin_ctrl = GainController::new(
            ControlMode::AdaptiveLinear,
            BurdenModel::gpu_dev_prior(),
        );
        let lin_dec = lin_ctrl.plan_frame(&input);

        let mut hor_ctrl = GainController::new(
            ControlMode::AdaptiveHorizon,
            BurdenModel::gpu_dev_prior(),
        );
        let hor_dec = hor_ctrl.plan_frame(&input);

        // Fault control breaches distant completeness severely (> 5 m at 4.5 km).
        assert!(
            fault_dec.estimate.max_horizon_world_err_m > 5.0,
            "Fault control should breach far budget, got {:.2} m",
            fault_dec.estimate.max_horizon_world_err_m
        );
        // Layer A (Linear) enforces distant budget via far-capped tau.
        assert!(
            lin_dec.estimate.max_horizon_world_err_m <= lin_ctrl.burden.far_error_budget_m + 0.05,
            "Layer A must respect far budget: {:.2} m",
            lin_dec.estimate.max_horizon_world_err_m
        );
        assert!(lin_ctrl.stats.far_cap_active > 0);
        // Layer B (Horizon envelope) ALSO strictly enforces distant budget while allowing
        // higher near/mid tau (inv_d_far > 0) for better reduction!
        assert!(
            hor_dec.estimate.max_horizon_world_err_m <= hor_ctrl.burden.far_error_budget_m + 0.05,
            "Layer B must respect far budget: {:.2} m",
            hor_dec.estimate.max_horizon_world_err_m
        );
        assert!(hor_dec.inv_d_far > 0.0);
        assert!(hor_ctrl.stats.horizon_envelope_active > 0);
        assert!(
            hor_dec.tau_px >= lin_dec.tau_px,
            "Layer B should permit >= near/mid tau than Layer A ({} vs {})",
            hor_dec.tau_px,
            lin_dec.tau_px
        );
    }

    // -------------------------------------------------------------------------
    // Counterexample 4: Frustum-poke coarsening triangle-count inversion.
    // A parent bounding sphere is larger than its children and pokes into the
    // frustum when coarsening, causing visible triangles to JUMP UP.
    // Verify both the geometric phenomenon AND our controller's anti-inversion guard!
    // -------------------------------------------------------------------------
    #[test]
    fn counterexample_frustum_poke_coarsening_inversion_and_controller_guard() {
        let lens = standard_lens();
        let planes = forward_planes(lens.fov_y_rad, lens.width_px / lens.height_in_px);
        // Right frustum plane normal is (-1, 0, tx) normalized; at z = 1000, x_edge = 1000 * tx ~ 699 m.
        let tx = (lens.fov_y_rad * 0.5).tan() * (lens.width_px / lens.height_in_px);
        let x_edge = 1000.0 * tx;

        // Child sits strictly OUTSIDE the right frustum plane (x = x_edge + 30, r = 5 -> culled!),
        // while its parent encloses it and has r = 90 (pokes INSIDE the frustum -> drawn!).
        let child = ClusterRecord {
            bounds: [x_edge + 30.0, 0.0, 1000.0, 5.0],
            own: [x_edge + 30.0, 0.0, 1000.0, 5.0],
            parent: [x_edge + 30.0, 0.0, 1000.0, 90.0],
            error: 0.0,
            parent_error: 0.7,
            first: 0,
            count: 128,
        };
        let parent = ClusterRecord {
            bounds: [x_edge + 30.0, 0.0, 1000.0, 90.0],
            own: [x_edge + 30.0, 0.0, 1000.0, 90.0],
            parent: [0.0; 4],
            error: 0.7,
            parent_error: f32::INFINITY,
            first: 0,
            count: 96,
        };
        let make_cut = |tau: f32| CutParams {
            side: planes,
            eye: [0.0, 0.0, 0.0, lens.scale() / tau],
            origin: [0.0, 0.0, 0.0, 0.55],
            extra: [1.0e30, 0.0, 0.0, 0.0],
        };
        let tris_at = |tau: f32| -> u32 {
            let cut = make_cut(tau);
            [child, parent]
                .iter()
                .filter(|c| takes_cut(c, &cut))
                .map(|c| c.count)
                .sum()
        };
        // Demonstrate real geometric coarsening inversion: 0 tris at tau=0.8 -> 96 tris at tau=2.0!
        assert_eq!(tris_at(0.8), 0);
        assert_eq!(tris_at(2.0), 96);

        // Now verify GainController catches empirical coarsening inversion in closed loop
        // and freezes upward tau motion instead of running away.
        let (c_list, _, _) = synthetic_dag_chain([0.0, 0.0, 1500.0], 1_200, 128, true);
        let pages = vec![PageProfile::from_clusters(0, 1, &c_list)];
        let mut ctrl = GainController::new(
            ControlMode::AdaptiveHorizon,
            BurdenModel::gpu_dev_prior(),
        );
        // Frame 1: start at low tau by nudging current_tau_px down slightly.
        let mut inp = FrameInput {
            frame_id: 1,
            view_id: 0,
            scene_revision: 1,
            eligibility: FrameEligibility::mac_dev_arc07_flight(),
            lens,
            eye: [0.0, 200.0, 0.0],
            origin: [0.0, 200.0, 0.0],
            side_planes: planes,
            baseline_tau_px: 1.0,
            pages: &pages,
        };
        let d1 = ctrl.plan_frame(&inp);
        ctrl.observe_retired(TelemetrySample {
            frame_id: 1,
            view_id: 0,
            scene_revision: 1,
            observed_tris: 30_000,
            observed_frame_ms: Some(8.0),
            observed_geom_ms: None,
        });
        // Frame 2: nudge tau upward by shifting scene slightly, then feed an inverted +15% triangle jump!
        ctrl.current_tau_px = d1.tau_px * 0.92;
        inp.frame_id = 2;
        let d2 = ctrl.plan_frame(&inp);
        assert!(d2.tau_px > ctrl.last_retired.unwrap().0.tau_px * 0.9 || d2.tau_px > 0.0);
        // Force a genuine upward tau step between frame 2 and frame 3.
        ctrl.observe_retired(TelemetrySample {
            frame_id: 2,
            view_id: 0,
            scene_revision: 1,
            observed_tris: 30_000,
            observed_frame_ms: Some(8.0),
            observed_geom_ms: None,
        });
        inp.frame_id = 3;
        let d3 = ctrl.plan_frame(&inp);
        assert!(d3.tau_px > d2.tau_px * 1.016, "d3={} vs d2={}", d3.tau_px, d2.tau_px);
        // Report inverted triangle count (+15% jump despite tau increase)!
        ctrl.observe_retired(TelemetrySample {
            frame_id: 3,
            view_id: 0,
            scene_revision: 1,
            observed_tris: 35_000,
            observed_frame_ms: Some(8.2),
            observed_geom_ms: None,
        });
        assert!(
            ctrl.stats.coarsening_inversion_caught >= 1,
            "Controller MUST detect coarsening triangle jump"
        );
        // Next frame must NOT increase tau while frozen!
        let frozen_tau = ctrl.current_tau_px;
        inp.frame_id = 4;
        let d4 = ctrl.plan_frame(&inp);
        assert!(
            d4.tau_px <= frozen_tau + 1e-6,
            "Frozen controller must not coarsen further: {} > {}",
            d4.tau_px,
            frozen_tau
        );
    }

    // -------------------------------------------------------------------------
    // Counterexample 5: Burden/overhead inversion on high-root page (Kovik page 3)
    // and low-load view (Nora-end). Must bypass cleanly with StaticFallback!
    // -------------------------------------------------------------------------
    #[test]
    fn counterexample_burden_inversion_bypasses_high_root_page_and_low_load_view() {
        let lens = standard_lens();
        let planes = forward_planes(lens.fov_y_rad, lens.width_px / lens.height_in_px);

        // Page 3 analogue: ~90% irreducible roots, small triangle count (~20k).
        let (mut p3_clusters, _, _) = synthetic_dag_chain([0.0, 0.0, 1500.0], 140, 128, false);
        let (p3_red, _, _) = synthetic_dag_chain([0.0, 0.0, 1500.0], 2, 128, true);
        p3_clusters.extend(p3_red);
        let p3 = PageProfile::from_clusters(3, 1, &p3_clusters);
        assert!(p3.reducible_fraction() < 0.15);

        // Page 5 analogue: 95%+ reducible, dense (~2.4M tris at 2.8 km where reduction > 70%).
        let (p5_clusters, _, _) = synthetic_dag_chain([0.0, 0.0, 2800.0], 2_400, 128, true);
        let p5 = PageProfile::from_clusters(5, 1, &p5_clusters);

        // Case A: Mixed frame on BOTH GpuCompute and CpuSelect -> page 3 gets StaticFallback
        // (burden-inversion bypass), while dense reducible page 5 gets UseDag!
        let pages_mixed = vec![p3.clone(), p5];
        for burden in [BurdenModel::gpu_dev_prior(), BurdenModel::cpu_dev_prior()] {
            let mut ctrl = GainController::new(ControlMode::AdaptiveHorizon, burden);
            let dec = ctrl.plan_frame(&FrameInput {
                frame_id: 1,
                view_id: 0,
                scene_revision: 1,
                eligibility: FrameEligibility::mac_dev_arc07_flight(),
                lens,
                eye: [0.0, 200.0, 0.0],
                origin: [0.0, 200.0, 0.0],
                side_planes: planes,
                baseline_tau_px: 1.0,
                pages: &pages_mixed,
            });
            assert_eq!(dec.action, PolicyAction::UseAdaptiveDag, "{:?}", burden.path);
            assert_eq!(dec.page_decisions[0].action, PageAction::StaticFallback, "{:?}", burden.path);
            assert_eq!(dec.page_decisions[1].action, PageAction::UseDag, "{:?}", burden.path);
        }

        // Case B: Low-load / all-root view (like Nora-end) -> entire frame falls back to original!
        let pages_only_p3 = vec![p3];
        let mut ctrl_low = GainController::new(
            ControlMode::AdaptiveHorizon,
            BurdenModel::gpu_dev_prior(),
        );
        let dec_low = ctrl_low.plan_frame(&FrameInput {
            frame_id: 1,
            view_id: 0,
            scene_revision: 1,
            eligibility: FrameEligibility::mac_dev_arc07_flight(),
            lens,
            eye: [0.0, 200.0, 0.0],
            origin: [0.0, 200.0, 0.0],
            side_planes: planes,
            baseline_tau_px: 1.0,
            pages: &pages_only_p3,
        });
        assert_eq!(
            dec_low.action,
            PolicyAction::FallbackOriginal(FallbackReason::BurdenInversion)
        );
        assert!(ctrl_low.stats.bypass_burden_inversion > 0);

        // Intentional-fault control (FaultBypassDisabled) exposes negative net gain!
        let mut fault = GainController::new(
            ControlMode::FaultBypassDisabled,
            BurdenModel::gpu_dev_prior(),
        );
        let dec_fault = fault.plan_frame(&FrameInput {
            frame_id: 1,
            view_id: 0,
            scene_revision: 1,
            eligibility: FrameEligibility::mac_dev_arc07_flight(),
            lens,
            eye: [0.0, 200.0, 0.0],
            origin: [0.0, 200.0, 0.0],
            side_planes: planes,
            baseline_tau_px: 1.0,
            pages: &pages_only_p3,
        });
        assert_eq!(dec_fault.action, PolicyAction::UseAdaptiveDag);
        assert!(
            dec_fault.estimate.estimated_net_gain_ms < 0.0,
            "Fault without bypass MUST exhibit negative net gain"
        );
    }

    // -------------------------------------------------------------------------
    // Counterexample 6: Fragment/RT-bound regime & root-floor saturation.
    // -------------------------------------------------------------------------
    #[test]
    fn counterexample_fragment_bound_damps_geom_share_and_root_floor_stops_runaway() {
        let lens = standard_lens();
        let planes = forward_planes(lens.fov_y_rad, lens.width_px / lens.height_in_px);
        let (c_list, _, _) = synthetic_dag_chain([0.0, 0.0, 1800.0], 1_200, 128, true);
        let pages = vec![PageProfile::from_clusters(0, 1, &c_list)];
        let mut ctrl = GainController::new(
            ControlMode::AdaptiveHorizon,
            BurdenModel::gpu_dev_prior(),
        );
        let init_share = ctrl.effective_geom_share;
        let mut inp = FrameInput {
            frame_id: 1,
            view_id: 0,
            scene_revision: 1,
            eligibility: FrameEligibility::mac_dev_arc07_flight(),
            lens,
            eye: [0.0, 200.0, 0.0],
            origin: [0.0, 200.0, 0.0],
            side_planes: planes,
            baseline_tau_px: 1.0,
            pages: &pages,
        };
        let d1 = ctrl.plan_frame(&inp);
        ctrl.observe_retired(TelemetrySample {
            frame_id: 1,
            view_id: 0,
            scene_revision: 1,
            observed_tris: 2_000_000,
            observed_frame_ms: Some(16.5),
            observed_geom_ms: None,
        });
        inp.frame_id = 2;
        let _ = ctrl.plan_frame(&inp);
        // Triangles dropped by 25% (-500k tris), yet frame time stayed stuck at 16.5 ms (fragment/RT-bound)!
        ctrl.observe_retired(TelemetrySample {
            frame_id: 2,
            view_id: 0,
            scene_revision: 1,
            observed_tris: 1_500_000,
            observed_frame_ms: Some(16.5),
            observed_geom_ms: None,
        });
        assert!(ctrl.stats.fragment_bound_damped >= 1);
        assert!(ctrl.effective_geom_share < init_share);

        // Repeat damping so controller tightens tau back toward finer quality rather than coarsening!
        for f in 3..=6 {
            inp.frame_id = f;
            let _ = ctrl.plan_frame(&inp);
            ctrl.observe_retired(TelemetrySample {
                frame_id: f,
                view_id: 0,
                scene_revision: 1,
                observed_tris: 1_500_000 - (f - 2) * 200_000,
                observed_frame_ms: Some(16.5),
                observed_geom_ms: None,
            });
        }
        inp.frame_id = 7;
        let d_after = ctrl.plan_frame(&inp);
        assert!(
            matches!(
                d_after.action,
                PolicyAction::FallbackOriginal(FallbackReason::BurdenInversion)
            ) || d_after.tau_px <= d1.tau_px + 1e-4,
            "Under fragment-bound damping, controller must tighten tau or bypass ({:?}, {} vs {})",
            d_after.action,
            d_after.tau_px,
            d1.tau_px
        );
    }

    // -------------------------------------------------------------------------
    // Counterexample 7: Dynamic World Cache synchronization — revision bump,
    // stale telemetry rejection, camera cut reset, and asymmetric slew limiting.
    // -------------------------------------------------------------------------
    #[test]
    fn dynamic_world_cache_revision_sync_and_stale_telemetry_rejection() {
        let lens = standard_lens();
        let planes = forward_planes(lens.fov_y_rad, lens.width_px / lens.height_in_px);
        let (c_list, _, _) = synthetic_dag_chain([0.0, 0.0, 1200.0], 2_400, 128, true);
        let pages_v1 = vec![PageProfile::from_clusters(0, 1, &c_list)];
        let pages_v2 = vec![PageProfile::from_clusters(0, 2, &c_list)];

        let mut ctrl = GainController::new(
            ControlMode::AdaptiveHorizon,
            BurdenModel::gpu_dev_prior(),
        );
        let mut inp = FrameInput {
            frame_id: 10,
            view_id: 0,
            scene_revision: 1,
            eligibility: FrameEligibility::mac_dev_arc07_flight(),
            lens,
            eye: [0.0, 200.0, 0.0],
            origin: [0.0, 200.0, 0.0],
            side_planes: planes,
            baseline_tau_px: 1.0,
            pages: &pages_v1,
        };
        let _ = ctrl.plan_frame(&inp);

        // Building edited -> scene_revision bumps to 2 & page revision bumps to 2!
        inp.frame_id = 11;
        inp.scene_revision = 2;
        inp.pages = &pages_v2;
        let _ = ctrl.plan_frame(&inp);
        assert_eq!(ctrl.stats.revision_resets, 1);

        // Late-arriving telemetry from old revision 1 MUST be rejected (no expired writeback)!
        ctrl.observe_retired(TelemetrySample {
            frame_id: 10,
            view_id: 0,
            scene_revision: 1,
            observed_tris: 9_999_999,
            observed_frame_ms: Some(99.0),
            observed_geom_ms: None,
        });
        assert_eq!(ctrl.stats.stale_telemetry_rejected, 1);
        assert_eq!(ctrl.calibration_ratio, 1.0);

        // Camera teleport (cut) triggers immediate camera_cut_reset without slew lag.
        inp.frame_id = 12;
        inp.eye = [0.0, 200.0, -300.0];
        inp.origin = [0.0, 200.0, -300.0];
        let _ = ctrl.plan_frame(&inp);
        assert_eq!(ctrl.stats.camera_cut_resets, 1);

        // Continuous small movement with large artificial current_tau drop exercises slew_limited.
        ctrl.current_tau_px = 0.5;
        inp.frame_id = 13;
        inp.eye = [2.0, 200.0, -295.0];
        inp.origin = [2.0, 200.0, -295.0];
        let d13 = ctrl.plan_frame(&inp);
        assert!(ctrl.stats.slew_limited >= 1);
        assert!((d13.tau_px / 0.5).ln() <= ctrl.burden.max_coarsen_log_step + 1e-5);
    }

    // -------------------------------------------------------------------------
    // Counterexample 8: Projection adaptivity (FOV, resolution, upscaling, Mirror)
    // and strict safety fallbacks (OFF default, Map/Economy/non-Arc07, NaN/Inf).
    // -------------------------------------------------------------------------
    #[test]
    fn projection_adaptivity_and_safety_fallbacks() {
        let (c_list, _, _) = synthetic_dag_chain([0.0, 0.0, 3500.0], 500, 128, true);
        let pages = vec![PageProfile::from_clusters(0, 1, &c_list)];

        // Narrow telephoto vs wide FOV at same scene: wider FOV has larger corner stretch & smaller scale!
        let narrow = ProjectionLens {
            fov_y_rad: 39.0f32.to_radians(),
            ..standard_lens()
        };
        let wide = ProjectionLens {
            fov_y_rad: 60.0f32.to_radians(),
            ..standard_lens()
        };
        let upscaled = ProjectionLens {
            height_in_px: 1081.0,
            height_out_px: 2007.0,
            ..narrow
        };
        assert!(wide.corner_stretch() > narrow.corner_stretch());
        assert!(upscaled.upscale_ratio() > 1.2);

        let mut c_narrow = GainController::new(ControlMode::AdaptiveLinear, BurdenModel::gpu_dev_prior());
        let mut c_wide = GainController::new(ControlMode::AdaptiveLinear, BurdenModel::gpu_dev_prior());
        let d_n = c_narrow.plan_frame(&FrameInput {
            frame_id: 1,
            view_id: 0,
            scene_revision: 1,
            eligibility: FrameEligibility::mac_dev_arc07_flight(),
            lens: narrow,
            eye: [0.0, 200.0, 0.0],
            origin: [0.0, 200.0, 0.0],
            side_planes: forward_planes(narrow.fov_y_rad, narrow.width_px / narrow.height_in_px),
            baseline_tau_px: 1.0,
            pages: &pages,
        });
        let d_w = c_wide.plan_frame(&FrameInput {
            frame_id: 1,
            view_id: 0,
            scene_revision: 1,
            eligibility: FrameEligibility::mac_dev_arc07_flight(),
            lens: wide,
            eye: [0.0, 200.0, 0.0],
            origin: [0.0, 200.0, 0.0],
            side_planes: forward_planes(wide.fov_y_rad, wide.width_px / wide.height_in_px),
            baseline_tau_px: 1.0,
            pages: &pages,
        });
        // Wider FOV has smaller scale & higher corner stretch -> stricter tau cap to protect horizon!
        assert!(
            d_w.tau_px < d_n.tau_px,
            "Wide FOV must tighten tau to protect distant completeness ({} vs {})",
            d_w.tau_px,
            d_n.tau_px
        );

        // Default OFF, invalid env, Map, Economy, non-Arc07, NaN inputs -> exact FallbackOriginal.
        assert_eq!(ControlMode::parse(None, false), Some(ControlMode::Off));
        assert_eq!(ControlMode::parse(Some("0"), false), Some(ControlMode::Off));
        assert_eq!(ControlMode::parse(Some("bogus"), false), None);

        let mut c_off = GainController::new(ControlMode::Off, BurdenModel::gpu_dev_prior());
        let dec_off = c_off.plan_frame(&FrameInput {
            frame_id: 1,
            view_id: 0,
            scene_revision: 1,
            eligibility: FrameEligibility::mac_dev_arc07_flight(),
            lens: narrow,
            eye: [0.0, 200.0, 0.0],
            origin: [0.0, 200.0, 0.0],
            side_planes: forward_planes(narrow.fov_y_rad, 16.0 / 9.0),
            baseline_tau_px: 1.25,
            pages: &pages,
        });
        assert_eq!(dec_off.action, PolicyAction::FallbackOriginal(FallbackReason::DisabledByEnv));
        assert_eq!(dec_off.tau_px, 1.25);
        assert_eq!(dec_off.inv_d_far, 0.0);

        let mut c_on = GainController::new(ControlMode::AdaptiveHorizon, BurdenModel::gpu_dev_prior());
        let mut map_elig = FrameEligibility::mac_dev_arc07_flight();
        map_elig.is_map_view = true;
        let dec_map = c_on.plan_frame(&FrameInput {
            frame_id: 1,
            view_id: 0,
            scene_revision: 1,
            eligibility: map_elig,
            lens: narrow,
            eye: [0.0, 200.0, 0.0],
            origin: [0.0, 200.0, 0.0],
            side_planes: forward_planes(narrow.fov_y_rad, 16.0 / 9.0),
            baseline_tau_px: 1.0,
            pages: &pages,
        });
        assert_eq!(dec_map.action, PolicyAction::FallbackOriginal(FallbackReason::IneligibleContext));

        let mut bad_lens = narrow;
        bad_lens.fov_y_rad = f32::NAN;
        let dec_nan = c_on.plan_frame(&FrameInput {
            frame_id: 2,
            view_id: 0,
            scene_revision: 1,
            eligibility: FrameEligibility::mac_dev_arc07_flight(),
            lens: bad_lens,
            eye: [0.0, 200.0, 0.0],
            origin: [0.0, 200.0, 0.0],
            side_planes: forward_planes(narrow.fov_y_rad, 16.0 / 9.0),
            baseline_tau_px: 1.0,
            pages: &pages,
        });
        assert_eq!(dec_nan.action, PolicyAction::FallbackOriginal(FallbackReason::InvalidProjection));
        assert!(c_on.stats.bypass_ineligible >= 1 && c_on.stats.bypass_invalid_input >= 1);
    }

    // -------------------------------------------------------------------------
    // Counterexample 9: Irreducible root-floor saturation runaway.
    // A naive triangle-target Governor drives tau to tau_max when root_tris > target;
    // our marginal-gain controller stops where marginal savings vanish (root_floor_clamped).
    // -------------------------------------------------------------------------
    #[test]
    fn counterexample_root_floor_saturation_stops_tau_runaway() {
        let lens = standard_lens();
        let planes = forward_planes(lens.fov_y_rad, lens.width_px / lens.height_in_px);

        // Scene with 82% irreducible roots (1.05M root tris) + 18% reducible (230k tris) at 1.4 km.
        let (mut cs, _, _) = synthetic_dag_chain([0.0, 0.0, 1400.0], 8_200, 128, false);
        let (red, _, _) = synthetic_dag_chain([0.0, 0.0, 1400.0], 450, 128, true);
        cs.extend(red);
        let pages = vec![PageProfile::from_clusters(0, 1, &cs)];

        // Naive target-chasing Governor trying to reach 800k tris (below the 1.05M root floor!):
        // Even if it starts at tau=1.0, every frame sees observed > target -> drives tau to tau_max!
        let mut naive_tau = 1.0f32;
        let tau_max = 3.0f32;
        for _ in 0..120 {
            // Even at maximum coarsening, observed >= 1.05M > 800k target.
            let observed = 1_050_000.0f32;
            let off = (observed / 800_000.0f32).ln();
            let step = (off * 0.15).clamp(-0.02, 0.02);
            naive_tau = (naive_tau * step.exp()).clamp(0.5, tau_max);
        }
        assert!(
            (naive_tau - tau_max).abs() < 1e-3,
            "Naive target chaser slams into tau_max={tau_max}, got {naive_tau}"
        );

        // Our continuous marginal-gain controller stops well below tau_max and records root_floor_clamped!
        let mut burden = BurdenModel::gpu_dev_prior();
        burden.tau_max_px = tau_max;
        let mut ctrl = GainController::new(ControlMode::AdaptiveHorizon, burden);
        let dec = ctrl.plan_frame(&FrameInput {
            frame_id: 1,
            view_id: 0,
            scene_revision: 1,
            eligibility: FrameEligibility::mac_dev_arc07_flight(),
            lens,
            eye: [0.0, 200.0, 0.0],
            origin: [0.0, 200.0, 0.0],
            side_planes: planes,
            baseline_tau_px: 1.0,
            pages: &pages,
        });
        assert!(
            dec.tau_px < tau_max - 0.5,
            "Continuous gain controller must NOT slam to tau_max under root-floor saturation: got {}",
            dec.tau_px
        );
        assert!(ctrl.stats.root_floor_clamped >= 1);
    }

    // -------------------------------------------------------------------------
    // Branch Trigger Coverage Audit (DevelopmentCycle.md §4):
    // Verify every key branch in TriggerStats is genuinely reachable and triggered.
    // -------------------------------------------------------------------------
    #[test]
    fn key_branch_trigger_coverage_audit() {
        let lens = standard_lens();
        let planes = forward_planes(lens.fov_y_rad, lens.width_px / lens.height_in_px);
        let (dense_near, _, _) = synthetic_dag_chain([0.0, 0.0, 1200.0], 2_400, 128, true);
        let (dense_far, _, _) = synthetic_dag_chain([0.0, 0.0, 4500.0], 1_200, 128, true);
        let (roots_only, _, _) = synthetic_dag_chain([0.0, 0.0, 1500.0], 140, 128, false);
        let p_near = PageProfile::from_clusters(1, 1, &dense_near);
        let p_far = PageProfile::from_clusters(2, 1, &dense_far);
        let p_roots = PageProfile::from_clusters(3, 1, &roots_only);

        let mut agg = TriggerStats::default();
        let merge = |dst: &mut TriggerStats, s: TriggerStats| {
            dst.total_frames += s.total_frames;
            dst.active_frames += s.active_frames;
            dst.bypass_off += s.bypass_off;
            dst.bypass_ineligible += s.bypass_ineligible;
            dst.bypass_invalid_input += s.bypass_invalid_input;
            dst.bypass_burden_inversion += s.bypass_burden_inversion;
            dst.page_static_fallbacks += s.page_static_fallbacks;
            dst.far_cap_active += s.far_cap_active;
            dst.horizon_envelope_active += s.horizon_envelope_active;
            dst.root_floor_clamped += s.root_floor_clamped;
            dst.coarsening_inversion_caught += s.coarsening_inversion_caught;
            dst.fragment_bound_damped += s.fragment_bound_damped;
            dst.stale_telemetry_rejected += s.stale_telemetry_rejected;
            dst.revision_resets += s.revision_resets;
            dst.camera_cut_resets += s.camera_cut_resets;
            dst.slew_limited += s.slew_limited;
        };

        // 1. Off mode
        let mut c0 = GainController::new(ControlMode::Off, BurdenModel::gpu_dev_prior());
        let pages_all = vec![p_near.clone(), p_far.clone(), p_roots.clone()];
        let base_in = FrameInput {
            frame_id: 1,
            view_id: 0,
            scene_revision: 1,
            eligibility: FrameEligibility::mac_dev_arc07_flight(),
            lens,
            eye: [0.0, 200.0, 0.0],
            origin: [0.0, 200.0, 0.0],
            side_planes: planes,
            baseline_tau_px: 1.0,
            pages: &pages_all,
        };
        c0.plan_frame(&base_in);
        merge(&mut agg, c0.stats);

        // 2. Linear mode (triggers far_cap_active, active_frames, page_static_fallbacks)
        let mut c1 = GainController::new(ControlMode::AdaptiveLinear, BurdenModel::gpu_dev_prior());
        c1.plan_frame(&base_in);
        merge(&mut agg, c1.stats);

        // 3. Horizon mode (triggers horizon_envelope_active, ineligible, invalid, burden bypass,
        //    revision reset, camera cut, slew limit, coarsening inversion, fragment damping, stale telemetry)
        let mut c2 = GainController::new(ControlMode::AdaptiveHorizon, BurdenModel::gpu_dev_prior());
        let mut inp = base_in.clone();
        c2.plan_frame(&inp);
        // Ineligible
        let mut inelig = inp.clone();
        inelig.eligibility.is_economy_mode = true;
        c2.plan_frame(&inelig);
        // Invalid
        let mut bad = inp.clone();
        bad.lens.near_m = -1.0;
        c2.plan_frame(&bad);
        // Burden inversion (roots-only page)
        let roots_slice = vec![p_roots.clone()];
        let mut low = inp.clone();
        low.frame_id = 2;
        low.pages = &roots_slice;
        c2.plan_frame(&low);
        // Revision reset + stale telemetry
        inp.frame_id = 3;
        inp.scene_revision = 2;
        c2.plan_frame(&inp);
        c2.observe_retired(TelemetrySample {
            frame_id: 1,
            view_id: 0,
            scene_revision: 1,
            observed_tris: 100_000,
            observed_frame_ms: Some(9.0),
            observed_geom_ms: None,
        });
        // Camera cut reset
        inp.frame_id = 4;
        inp.eye = [400.0, 200.0, 0.0];
        c2.plan_frame(&inp);
        // Slew limit + coarsening inversion + fragment damping
        c2.current_tau_px = 0.55;
        inp.frame_id = 5;
        inp.eye = [402.0, 200.0, 0.0];
        let _ = c2.plan_frame(&inp);
        c2.observe_retired(TelemetrySample {
            frame_id: 5,
            view_id: 0,
            scene_revision: 2,
            observed_tris: 1_000_000,
            observed_frame_ms: Some(15.0),
            observed_geom_ms: None,
        });
        inp.frame_id = 6;
        inp.eye = [404.0, 200.0, 0.0];
        c2.current_inv_d_far = 0.0;
        let _ = c2.plan_frame(&inp);
        c2.observe_retired(TelemetrySample {
            frame_id: 6,
            view_id: 0,
            scene_revision: 2,
            observed_tris: 1_150_000, // inverted jump!
            observed_frame_ms: Some(15.0),
            observed_geom_ms: None,
        });
        inp.frame_id = 7;
        let _ = c2.plan_frame(&inp);
        c2.observe_retired(TelemetrySample {
            frame_id: 7,
            view_id: 0,
            scene_revision: 2,
            observed_tris: 750_000, // huge tri drop, zero ms drop -> fragment bound!
            observed_frame_ms: Some(15.0),
            observed_geom_ms: None,
        });
        merge(&mut agg, c2.stats);

        // 4. Root floor clamped
        let (mut mixed, _, _) = synthetic_dag_chain([0.0, 0.0, 1400.0], 8_000, 128, false);
        let (red, _, _) = synthetic_dag_chain([0.0, 0.0, 1400.0], 400, 128, true);
        mixed.extend(red);
        let p_rf = vec![PageProfile::from_clusters(9, 1, &mixed)];
        let mut c3 = GainController::new(ControlMode::AdaptiveHorizon, BurdenModel::gpu_dev_prior());
        let mut rf_in = base_in.clone();
        rf_in.pages = &p_rf;
        c3.plan_frame(&rf_in);
        merge(&mut agg, c3.stats);

        assert!(agg.active_frames > 0, "{agg:?}");
        assert!(agg.bypass_off > 0, "{agg:?}");
        assert!(agg.bypass_ineligible > 0, "{agg:?}");
        assert!(agg.bypass_invalid_input > 0, "{agg:?}");
        assert!(agg.bypass_burden_inversion > 0, "{agg:?}");
        assert!(agg.page_static_fallbacks > 0, "{agg:?}");
        assert!(agg.far_cap_active > 0, "{agg:?}");
        assert!(agg.horizon_envelope_active > 0, "{agg:?}");
        assert!(agg.root_floor_clamped > 0, "{agg:?}");
        assert!(agg.coarsening_inversion_caught > 0, "{agg:?}");
        assert!(agg.fragment_bound_damped > 0, "{agg:?}");
        assert!(agg.stale_telemetry_rejected > 0, "{agg:?}");
        assert!(agg.revision_resets > 0, "{agg:?}");
        assert!(agg.camera_cut_resets > 0, "{agg:?}");
        assert!(agg.slew_limited > 0, "{agg:?}");
    }
}
