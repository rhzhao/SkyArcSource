//! B5 R9: DAG Threshold Continuous Gain Control Model (Mac Dev / Arc07, std-only).
//!
//! Designed as an independent diagnostic control & far-field Horizon module (`graphics/src/gpu/b261/gain.rs`),
//! mutually exclusive with fixed-`tau` `facade_guard` (`B2/r5`, `B2/r6`), `B1/r7` daily specialization,
//! `B1/r8` `STAGE`/`SLIM`, `BATCH > 1`, and `B6` linear morph (when Horizon `inv_d_far > 0`).
//!
//! Key additions in R9 (addressing BT7 `review/BT7/check.rs` & `check.log`):
//! 1. **Parallel non-stacked per-page hysteresis during whole-frame fallback** (`bt7 staggered`):
//!    `in_burden_fallback` no longer clears `page_hyst` or bypasses per-page 6-frame re-entry
//!    debounce on exit. Each page advances its own `reenter_streak` in parallel during fallback
//!    while whole-frame candidate forecast stays history-free; on continuous fallback exit, ONLY
//!    pages that individually reached `reenter_streak >= 6` are admitted (`staggered` page 2
//!    peeking 0.2 m on `f=6` only is cleanly held back: `active[6] = [1]`, `active[7] = [1]`
//!    across both `GpuCompute`/`CpuSelect` and all 4 modes).
//! 2. **Exact `predicted_tiers` error classification on parent-only buckets** (`bt7 tiers`):
//!    tracks `min_nonzero_err` per bucket and only classifies a bucket as `L0` (`0.0 m`) when
//!    `leaf_tris > 0` and leaves actually dominate, eliminating `L0:115200 maxErr:0.00m`
//!    misclassification on zero-leaf parent buckets (`pred == counted == <=0.5m:115200 maxErr:0.10m`).
//! 3. **Verified CPU closed-loop vs GPU open-loop & WGSL layer audit**:
//!    `r13gain/b261.rs:790` feeds `cpu_dag_tris` into `observe_retired` ONLY on `CpuSelect`
//!    (`SKY261_B=c3`), NEVER on `GpuCompute` (`SKY261_B=g3`); `observed_frame_ms`/`observed_geom_ms`
//!    remain unwired API hooks (`None` in both `c3` and `g3`). All 3 GPU compute kernels
//!    (`compute.wgsl`, `classic.wgsl`, `packed.wgsl`) receive identical `Cut.extra.y = inv_d_far`.
//!
//! Projection scope note: `tau_px` is a center-projection pixel error target; `effective_stretch`
//! applies a configurable half-weight (`corner_stretch_weight = 0.5`) rather than a full-corner
//! hard screen cap. Callers enabling upscaling must pass actual output height.
//!
//! Default state is OFF (`SKY261_B5` unset or `"0"`). No image metrics, pixel diffs,
//! hashes, or color statistics exist anywhere in this module.

/// Number of log-spaced world-error bins per spatial bucket in [`PageProfile`].
pub const PROFILE_BINS: usize = 32;
/// Minimum world-error bin edge (metres).
pub const PROFILE_ERR_MIN_M: f32 = 0.02;
/// Maximum world-error bin edge (metres).
pub const PROFILE_ERR_MAX_M: f32 = 128.0;
/// Sentinel threshold matching `B1/API.md`.
pub const INF_SENTINEL: f32 = 1.0e29;
/// Hard lower bound (pixels) for historical/slew-limited `tau` when Layer A refines below `tau_min_px`
/// to protect a conservatively visible far outlier without causing a clamp jump on exit.
pub const TAU_HARD_MIN_PX: f32 = 0.15;

/// Exact 64-byte cluster record matching `B1/API.md` (`Cluster`).
#[repr(C)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct ClusterRecord {
    pub bounds: [f32; 4],
    pub own: [f32; 4],
    pub parent: [f32; 4],
    pub error: f32,
    pub parent_error: f32,
    pub first: u32,
    pub count: u32,
}

/// Exact uniform cut payload matching `B1/API.md` (`Cut`).
///
/// - `extra[0]`: visibility cutoff distance in metres (`1e30` if infinite).
/// - `extra[1]`: monotone rational horizon inverse-distance `lambda = inv_d_far >= 0.0`.
///   `0.0` = Layer A linear predicate (`error * gain <= away`);
///   `> 0.0` = Layer B Horizon predicate (`error * gain <= away / (1 + away * lambda)`).
#[repr(C)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct CutParams {
    pub side: [[f32; 4]; 4],
    pub eye: [f32; 4],
    pub origin: [f32; 4],
    pub extra: [f32; 4],
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum ExecutionPath {
    GpuCompute,
    CpuSelect,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum ViewKind {
    Main,
    Mirror,
    Shadow,
    Ray,
}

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
    Off,
    AdaptiveLinear,
    AdaptiveHorizon,
    Conservative,
    Aggressive,
    #[cfg(test)]
    FaultForceCoarse,
    #[cfg(test)]
    FaultBypassDisabled,
}

impl ControlMode {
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

    /// Reads `SKY261_B5` directly on every call (NO process-wide `OnceLock`!) so rebuilding
    /// a `Scene` in the same process with updated environment flags never suffers stale mode lock.
    pub fn from_env() -> Self {
        if !cfg!(target_os = "macos") {
            return ControlMode::Off;
        }
        let raw = std::env::var_os("SKY261_B5").map(|v| v.to_string_lossy().into_owned());
        Self::parse(raw.as_deref(), cfg!(test)).unwrap_or_else(|| {
            eprintln!("[B261/B5] SKY261_B5={raw:?} is unrecognized; gain control stays OFF");
            ControlMode::Off
        })
    }

    pub const fn uses_horizon_envelope(self) -> bool {
        matches!(
            self,
            Self::AdaptiveHorizon | Self::Conservative | Self::Aggressive
        )
    }

    pub const fn label(self) -> &'static str {
        match self {
            Self::Off => "off",
            Self::AdaptiveLinear => "linear",
            Self::AdaptiveHorizon => "horizon",
            Self::Conservative => "conservative",
            Self::Aggressive => "aggressive",
            #[cfg(test)]
            Self::FaultForceCoarse => "fault_coarse",
            #[cfg(test)]
            Self::FaultBypassDisabled => "fault_no_bypass",
        }
    }
}

/// Which active control layer produced the frame cut (for verifiable logging).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ActiveLayer {
    Off,
    LayerALinear,
    LayerBHorizon,
    Fallback(FallbackReason),
}

impl ActiveLayer {
    pub const fn label(self) -> &'static str {
        match self {
            Self::Off => "off",
            Self::LayerALinear => "A-linear",
            Self::LayerBHorizon => "B-horizon",
            Self::Fallback(FallbackReason::DisabledByEnv) => "fallback(off)",
            Self::Fallback(FallbackReason::IneligibleContext) => "fallback(ineligible)",
            Self::Fallback(FallbackReason::UnsupportedViewKind) => "fallback(view)",
            Self::Fallback(FallbackReason::InvalidProjection) => "fallback(bad_proj)",
            Self::Fallback(FallbackReason::InvalidCameraOrPlanes) => "fallback(bad_cam)",
            Self::Fallback(FallbackReason::EmptyOrInvalidProfiles) => "fallback(empty)",
            Self::Fallback(FallbackReason::BurdenInversion) => "fallback(burden_inversion)",
            Self::Fallback(FallbackReason::RevisionMismatch) => "fallback(rev_mismatch)",
            Self::Fallback(FallbackReason::FullDetailControl) => "fallback(full_detail_tau0)",
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum FallbackReason {
    DisabledByEnv,
    FullDetailControl,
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
    pub fov_y_rad: f32,
    pub width_px: f32,
    pub height_in_px: f32,
    pub height_out_px: f32,
    pub near_m: f32,
    pub visibility_cutoff_m: f32,
    pub view_kind: ViewKind,
}

impl ProjectionLens {
    /// Extract a validated centered, square-pixel [`ProjectionLens`] directly from an
    /// infinite reversed-Z view-projection matrix (`vp` rows `[row0, row1, row2, row3]`).
    ///
    /// Normalizes by homogeneous `|row3.xyz|` and verifies orthonormality & right-handedness
    /// (matching `B1/r3/lens.rs`), rejecting skewed / off-axis projections cleanly.
    pub fn from_infinite_reverse_z_rows(
        row0: [f32; 4],
        row1: [f32; 4],
        row2: [f32; 4],
        row3: [f32; 4],
        height_px: u32,
        cutoff_m: f32,
        view_kind: ViewKind,
    ) -> Result<Self, FallbackReason> {
        const TOL: f32 = 2.0e-4;
        if height_px < 16 || !(cutoff_m > 0.0) || cutoff_m.is_nan() {
            return Err(FallbackReason::InvalidProjection);
        }
        let all_finite = [row0, row1, row2, row3]
            .iter()
            .all(|r| r.iter().all(|v| v.is_finite()));
        if !all_finite {
            return Err(FallbackReason::InvalidProjection);
        }
        let w = (row3[0] * row3[0] + row3[1] * row3[1] + row3[2] * row3[2]).sqrt();
        if !w.is_finite() || w < 1e-5 {
            return Err(FallbackReason::InvalidProjection);
        }
        let inv_w = 1.0 / w;
        let x = [row0[0] * inv_w, row0[1] * inv_w, row0[2] * inv_w];
        let y = [row1[0] * inv_w, row1[1] * inv_w, row1[2] * inv_w];
        let z = [row2[0] * inv_w, row2[1] * inv_w, row2[2] * inv_w];
        let d = [row3[0] * inv_w, row3[1] * inv_w, row3[2] * inv_w];
        let near = row2[3] * inv_w;
        let z2 = z[0] * z[0] + z[1] * z[1] + z[2] * z[2];
        let fx = (x[0] * x[0] + x[1] * x[1] + x[2] * x[2]).sqrt();
        let fy = (y[0] * y[0] + y[1] * y[1] + y[2] * y[2]).sqrt();
        if !near.is_finite()
            || near <= 0.0
            || z2 > 1e-12
            || !fx.is_finite()
            || !fy.is_finite()
            || fx <= 1e-5
            || fy <= 1e-5
        {
            return Err(FallbackReason::InvalidProjection);
        }
        let u = [x[0] / fx, x[1] / fx, x[2] / fx];
        let v = [y[0] / fy, y[1] / fy, y[2] / fy];
        let dot = |a: [f32; 3], b: [f32; 3]| a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
        let cross = [
            u[1] * v[2] - u[2] * v[1],
            u[2] * v[0] - u[0] * v[2],
            u[0] * v[1] - u[1] * v[0],
        ];
        if dot(u, v).abs() > TOL
            || dot(u, d).abs() > TOL
            || dot(v, d).abs() > TOL
            || (dot(cross, d) + 1.0).abs() > TOL
        {
            return Err(FallbackReason::InvalidProjection);
        }
        let fov_y_rad = 2.0 * (1.0 / fy).atan();
        let h = height_px as f32;
        let aspect = (fy / fx).clamp(0.25, 8.0);
        let lens = Self {
            fov_y_rad,
            width_px: h * aspect,
            height_in_px: h,
            height_out_px: h,
            near_m: near,
            visibility_cutoff_m: cutoff_m,
            view_kind,
        };
        lens.validate()?;
        Ok(lens)
    }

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

    #[inline]
    pub fn scale(&self) -> f32 {
        let judged_h = (self.height_in_px * self.height_out_px.max(self.height_in_px)).sqrt();
        0.5 * self.cot_half_fov() * judged_h
    }

    #[inline]
    pub fn output_scale(&self) -> f32 {
        0.5 * self.cot_half_fov() * self.height_out_px.max(self.height_in_px)
    }

    #[inline]
    pub fn corner_stretch(&self) -> f32 {
        let y = (self.fov_y_rad * 0.5).tan();
        let x = y * (self.width_px / self.height_in_px);
        1.0 + x * x + y * y
    }

    #[inline]
    pub fn effective_stretch(&self, corner_weight: f32) -> f32 {
        let w = corner_weight.clamp(0.0, 1.0);
        1.0 + w * (self.corner_stretch() - 1.0)
    }

    #[inline]
    pub fn upscale_ratio(&self) -> f32 {
        (self.height_out_px.max(self.height_in_px) / self.height_in_px).sqrt()
    }
}

/// Monotone distance-shaping envelope `F(d) = d / (1 + inv_d_far * d)`.
/// Strictly increasing for all `inv_d_far >= 0.0`, guaranteeing zero DAG cut inversions.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Envelope {
    pub gain: f32,
    pub inv_d_far: f32,
    pub near_m: f32,
}

impl Envelope {
    pub fn new(gain: f32, inv_d_far: f32, near_m: f32) -> Option<Self> {
        if gain.is_nan() || !(gain > 0.0) {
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

    #[inline]
    pub fn effective_depth(&self, raw_dist: f32) -> f32 {
        let d = raw_dist.max(self.near_m);
        if self.inv_d_far > 0.0 {
            d / (1.0 + d * self.inv_d_far)
        } else {
            d
        }
    }

    #[inline]
    pub fn allowed_world_error_m(&self, dist_m: f32) -> f32 {
        if self.gain > INF_SENTINEL {
            return 0.0;
        }
        self.effective_depth(dist_m) / self.gain
    }

    #[inline]
    pub fn asymptotic_world_error_cap_m(&self) -> Option<f32> {
        if self.inv_d_far > 0.0 && self.gain <= INF_SENTINEL {
            Some(1.0 / (self.gain * self.inv_d_far))
        } else {
            None
        }
    }

    #[inline]
    pub fn fits_sphere(&self, sphere: &[f32; 4], error: f32, eye: [f32; 3]) -> bool {
        if error == 0.0 {
            return true;
        }
        if self.gain > INF_SENTINEL || !error.is_finite() || error >= INF_SENTINEL {
            return false;
        }
        let dx = sphere[0] - eye[0];
        let dy = sphere[1] - eye[1];
        let dz = sphere[2] - eye[2];
        let dist = (dx * dx + dy * dy + dz * dz).sqrt() - sphere[3];
        error * self.gain <= self.effective_depth(dist)
    }

    #[inline]
    pub fn takes(&self, c: &ClusterRecord, eye: [f32; 3]) -> bool {
        self.fits_sphere(&c.own, c.error, eye) && !self.fits_sphere(&c.parent, c.parent_error, eye)
    }
}

/// Exact visibility test matching `B3/cpu.rs` and `B4/compute.wgsl`.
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

/// Reference exact cut selector matching paired `B3/cpu.rs` + `B4/compute.wgsl` R2.
#[inline]
pub fn takes_cut(c: &ClusterRecord, cut: &CutParams) -> bool {
    if !cluster_visible(&c.bounds, cut) {
        return false;
    }
    let lam = if cut.extra[1].is_finite() && cut.extra[1] > 0.0 {
        cut.extra[1]
    } else {
        0.0
    };
    let env = Envelope {
        gain: cut.eye[3],
        inv_d_far: lam,
        near_m: cut.origin[3].max(1e-4),
    };
    env.takes(c, [cut.eye[0], cut.eye[1], cut.eye[2]])
}

/// Selected triangle breakdown by DAG world-error tier (pure geometry counters for
/// verifiable layer-selection logging).
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct TierBreakdown {
    /// Untouched leaves (`error == 0.0`).
    pub l0_tris: u64,
    /// Fine simplified clusters (`0 < error <= 0.5 m`).
    pub fine_tris: u64,
    /// Mid simplified clusters (`0.5 < error <= 2.0 m`).
    pub mid_tris: u64,
    /// Coarse simplified clusters (`2.0 < error <= 8.0 m`).
    pub coarse_tris: u64,
    /// Very coarse clusters (`error > 8.0 m`).
    pub ultra_tris: u64,
    /// Irreducible root triangles selected (`parent_error >= 1e29`).
    pub root_tris: u64,
    pub max_err_m: f32,
    pub far_max_err_m: f32,
}

impl TierBreakdown {
    #[inline]
    pub fn record(&mut self, error: f32, parent_error: f32, count: u32, dist_m: f32) {
        let t = u64::from(count);
        if error == 0.0 {
            self.l0_tris += t;
        } else if error <= 0.5 {
            self.fine_tris += t;
        } else if error <= 2.0 {
            self.mid_tris += t;
        } else if error <= 8.0 {
            self.coarse_tris += t;
        } else {
            self.ultra_tris += t;
        }
        if !parent_error.is_finite() || parent_error >= INF_SENTINEL {
            self.root_tris += t;
        }
        if error > self.max_err_m {
            self.max_err_m = error;
        }
        if dist_m >= 2000.0 && error > self.far_max_err_m {
            self.far_max_err_m = error;
        }
    }

    #[inline]
    pub fn total_tris(&self) -> u64 {
        self.l0_tris + self.fine_tris + self.mid_tris + self.coarse_tris + self.ultra_tris
    }

    #[inline]
    pub fn merge(&mut self, other: &Self) {
        self.l0_tris += other.l0_tris;
        self.fine_tris += other.fine_tris;
        self.mid_tris += other.mid_tris;
        self.coarse_tris += other.coarse_tris;
        self.ultra_tris += other.ultra_tris;
        self.root_tris += other.root_tris;
        self.max_err_m = self.max_err_m.max(other.max_err_m);
        self.far_max_err_m = self.far_max_err_m.max(other.far_max_err_m);
    }

    pub fn format_compact(&self) -> String {
        format!(
            "[L0:{},<=0.5m:{},<=2m:{},<=8m:{},>8m:{}|root:{}|maxErr:{:.2}m|farErr:{:.2}m]",
            self.l0_tris,
            self.fine_tris,
            self.mid_tris,
            self.coarse_tris,
            self.ultra_tris,
            self.root_tris,
            self.max_err_m,
            self.far_max_err_m
        )
    }
}

/// Exact per-error-tier breakdown for selected clusters (self-contained in `gain.rs`
/// so `b261/cpu.rs` keeps its minimal `B1`/`B3/r2` API with no extra symbol coupling).
pub fn count_selected_tiers(clusters: &[ClusterRecord], cut: &CutParams, tiers: &mut TierBreakdown) {
    for c in clusters {
        if !takes_cut(c, cut) {
            continue;
        }
        let dx = c.bounds[0] - cut.eye[0];
        let dy = c.bounds[1] - cut.eye[1];
        let dz = c.bounds[2] - cut.eye[2];
        let dist = ((dx * dx + dy * dy + dz * dz).sqrt() - c.bounds[3]).max(cut.origin[3]);
        tiers.record(c.error, c.parent_error, c.count, dist);
    }
}

/// Original Dev259 tile culling metadata (from `Mesh::scenery` for pages `1..=22` and
/// `Mesh::scenery[span]` for page `00`). Used ONLY to compute exact replaced static triangles
/// (`in_view && near_enough`); NEVER used to shorten DAG visibility distance.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct StaticTile {
    pub center: [f32; 3],
    pub radius: f32,
    pub reach: f32,
    pub tris: u32,
}

impl StaticTile {
    #[inline]
    pub fn is_valid(&self) -> bool {
        self.center.iter().all(|v| v.is_finite())
            && self.radius.is_finite()
            && self.radius >= 0.0
            && !self.reach.is_nan()
            && self.reach >= 0.0
    }
}

/// One spatial bucket inside a [`PageProfile`].
///
/// Decouples two distinct geometric bounds:
/// 1. Tight feedforward bounds (`aabb_min/max`, `typical_radius` = 75th percentile): keeps
///    per-frame triangle estimation accurate without giant-root inflation.
/// 2. Independent ULP-safe conservative closure (`err_bounds_min/max` + `max_err_bounds_radius`
///    in exact unrounded coordinates + `own_err_min/max`, `min_own_err_radius`, `max_cluster_error`
///    over all `error > 0` clusters): evaluated in `f64` with positive support corners relative
///    to `origin` and scale-aware ULP/FMA slack, guaranteeing zero false negatives even at large
///    world coordinates (`bt3_float_closure`).
#[derive(Clone, Debug, PartialEq)]
pub struct SpatialBucket {
    pub aabb_min: [f32; 3],
    pub aabb_max: [f32; 3],
    pub typical_radius: f32,
    /// Exact maximum `bounds.r` across ALL clusters in this bucket (including leaves).
    pub max_bounds_radius: f32,
    /// Whether this bucket contains any non-root cluster (`parent_error < INF_SENTINEL`).
    pub has_nonroot: bool,
    /// Exact AABB of `parent.xyz` across all non-root clusters in this bucket.
    pub par_min: [f32; 3],
    pub par_max: [f32; 3],
    /// Exact maximum `parent.r` across all non-root clusters in this bucket.
    pub max_par_radius: f32,
    /// Whether this bucket contains any cluster with `error > 0.0`.
    pub has_nonzero_err: bool,
    /// Exact AABB of `bounds.xyz` centers across all clusters in this bucket with `error > 0.0`
    /// (stored without `±r` addition to avoid `f32` ULP rounding inward at large coordinates).
    pub err_bounds_min: [f32; 3],
    pub err_bounds_max: [f32; 3],
    /// Exact maximum `bounds.r` across all clusters in this bucket with `error > 0.0`.
    pub max_err_bounds_radius: f32,
    /// Exact AABB of `own.xyz` across all clusters in this bucket with `error > 0.0`.
    pub own_err_min: [f32; 3],
    pub own_err_max: [f32; 3],
    /// Minimum `own.r` across all clusters in this bucket with `error > 0.0`.
    pub min_own_err_radius: f32,
    /// Minimum non-zero `error` (metres) of any cluster in this bucket (`0.0` if leaves-only).
    pub min_nonzero_err: f32,
    /// Maximum `error` (metres) of any cluster in this bucket (`0.0` if leaves-only).
    pub max_cluster_error: f32,
    pub total_clusters: u32,
    pub leaf_tris: u32,
    pub root_tris: u32,
    pub tris_at_error: [u32; PROFILE_BINS],
    /// Cumulative activated triangles `sum_{c.error <= T_s} c.count`:
    /// `s = 0` is `T_0 = 0.0`, `s = 1..=PROFILE_BINS` is `T_s = edges[s-1]`,
    /// `s = PROFILE_BINS + 1` is `T = +inf` (all clusters in bucket).
    pub act_at: [u32; PROFILE_BINS + 2],
    /// Cumulative deactivated non-root triangles `sum_{!is_root && c.parent_error <= T_s} c.count`.
    pub deact_at: [u32; PROFILE_BINS + 2],
}

/// Precomputed per-page DAG geometry summary built ONCE at page attach or after page rebuild.
#[derive(Clone, Debug, PartialEq)]
pub struct PageProfile {
    pub page_id: usize,
    pub revision: u64,
    pub total_clusters: u32,
    pub leaf_tris: u32,
    pub root_tris: u32,
    /// `false` if any cluster or static tile had non-finite bounds/errors or malformed spheres.
    pub valid: bool,
    pub buckets: Vec<SpatialBucket>,
    /// Optional exact Dev259 tile culling metadata from the same generation's `Mesh::scenery`.
    pub static_tiles: Vec<StaticTile>,
}

#[inline]
fn profile_bin_edges() -> [f32; PROFILE_BINS] {
    let ratio = PROFILE_ERR_MAX_M / PROFILE_ERR_MIN_M;
    let denom = (PROFILE_BINS - 1) as f32;
    std::array::from_fn(|k| PROFILE_ERR_MIN_M * ratio.powf(k as f32 / denom))
}

#[inline]
fn log_err_edges() -> (f32, f32) {
    (PROFILE_ERR_MIN_M.ln(), PROFILE_ERR_MAX_M.ln())
}

impl PageProfile {
    pub fn is_valid(&self) -> bool {
        if !self.valid {
            return false;
        }
        if !self.static_tiles.iter().all(StaticTile::is_valid) {
            return false;
        }
        self.buckets.iter().all(|b| {
            let tight_ok = b.typical_radius.is_finite()
                && b.typical_radius >= 0.0
                && b.max_bounds_radius.is_finite()
                && b.max_bounds_radius >= 0.0
                && (0..3).all(|k| {
                    b.aabb_min[k].is_finite()
                        && b.aabb_max[k].is_finite()
                        && b.aabb_min[k] <= b.aabb_max[k]
                });
            let par_ok = !b.has_nonroot
                || (b.max_par_radius.is_finite()
                    && b.max_par_radius >= 0.0
                    && (0..3).all(|k| {
                        b.par_min[k].is_finite()
                            && b.par_max[k].is_finite()
                            && b.par_min[k] <= b.par_max[k]
                    }));
            let cons_ok = b.max_cluster_error.is_finite()
                && b.max_cluster_error >= 0.0
                && b.min_nonzero_err.is_finite()
                && b.min_nonzero_err >= 0.0
                && b.min_nonzero_err <= b.max_cluster_error
                && (!b.has_nonzero_err
                    || (b.max_err_bounds_radius.is_finite()
                        && b.max_err_bounds_radius >= 0.0
                        && (0..3).all(|k| {
                            b.err_bounds_min[k].is_finite()
                                && b.err_bounds_max[k].is_finite()
                                && b.err_bounds_min[k] <= b.err_bounds_max[k]
                        })));
            let own_ok = !b.has_nonzero_err
                || (b.min_own_err_radius.is_finite()
                    && b.min_own_err_radius >= 0.0
                    && (0..3).all(|k| {
                        b.own_err_min[k].is_finite()
                            && b.own_err_max[k].is_finite()
                            && b.own_err_min[k] <= b.own_err_max[k]
                    }));
            let tables_ok = b.act_at.windows(2).all(|w| w[0] <= w[1])
                && b.deact_at.windows(2).all(|w| w[0] <= w[1])
                && b.act_at
                    .iter()
                    .zip(b.deact_at.iter())
                    .all(|(&a, &d)| a >= d);
            tight_ok && par_ok && cons_ok && own_ok && tables_ok
        })
    }

    /// Attach exact same-generation Dev259 `StaticTile` metadata for true replaced-workload accounting.
    pub fn with_static_tiles(mut self, tiles: Vec<StaticTile>) -> Self {
        if !tiles.iter().all(StaticTile::is_valid) {
            self.valid = false;
            self.static_tiles.clear();
        } else {
            self.static_tiles = tiles;
        }
        self
    }

    pub fn from_clusters(page_id: usize, revision: u64, clusters: &[ClusterRecord]) -> Self {
        let total_clusters = clusters.len() as u32;
        if clusters.is_empty() {
            return Self {
                page_id,
                revision,
                total_clusters: 0,
                leaf_tris: 0,
                root_tris: 0,
                valid: true,
                buckets: Vec::new(),
                static_tiles: Vec::new(),
            };
        }
        let mut leaf_tris = 0u32;
        let mut root_tris = 0u32;
        for c in clusters {
            let bounds_ok = c.bounds.iter().all(|v| v.is_finite()) && c.bounds[3] >= 0.0;
            let own_ok = c.own.iter().all(|v| v.is_finite()) && c.own[3] >= 0.0;
            let err_ok = c.error.is_finite() && c.error >= 0.0;
            let perr_ok = !c.parent_error.is_nan() && c.parent_error > c.error;
            let is_root = !c.parent_error.is_finite() || c.parent_error >= INF_SENTINEL;
            let par_ok = is_root || (c.parent.iter().all(|v| v.is_finite()) && c.parent[3] >= 0.0);
            if !bounds_ok || !own_ok || !err_ok || !perr_ok || !par_ok {
                return Self {
                    page_id,
                    revision,
                    total_clusters,
                    leaf_tris: 0,
                    root_tris: 0,
                    valid: false,
                    buckets: Vec::new(),
                    static_tiles: Vec::new(),
                };
            }
            if c.error == 0.0 {
                leaf_tris = leaf_tris.saturating_add(c.count);
            }
            if !c.parent_error.is_finite() || c.parent_error >= INF_SENTINEL {
                root_tris = root_tris.saturating_add(c.count);
            }
        }
        let mut indices: Vec<usize> = (0..clusters.len()).collect();
        let depth = ((clusters.len() / 256).max(1)).ilog2().min(6);
        let mut buckets = Vec::with_capacity(1usize << depth);
        let edges = profile_bin_edges();
        Self::split_into_buckets(clusters, &mut indices, depth, 128, &edges, &mut buckets);
        Self {
            page_id,
            revision,
            total_clusters,
            leaf_tris,
            root_tris,
            valid: true,
            buckets,
            static_tiles: Vec::new(),
        }
    }

    fn split_into_buckets(
        clusters: &[ClusterRecord],
        indices: &mut [usize],
        depth: u32,
        min_clusters: usize,
        edges: &[f32; PROFILE_BINS],
        out: &mut Vec<SpatialBucket>,
    ) {
        if indices.is_empty() {
            return;
        }
        if indices.len() <= min_clusters || depth == 0 {
            out.push(Self::make_bucket(clusters, indices, edges));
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
        // Prefer spatial midpoint partition so separated geometry islands (e.g. near + far
        // outlier clusters on the same page) never leak into a single stretched AABB.
        // Fall back to object median only when spatial midpoint is degenerate.
        let mut mid = 0usize;
        if spans[axis] > 1e-4 {
            let split_val = 0.5 * (lo[axis] + hi[axis]);
            let mut i = 0usize;
            for j in 0..indices.len() {
                if clusters[indices[j]].bounds[axis] <= split_val {
                    indices.swap(i, j);
                    i += 1;
                }
            }
            if i > 0 && i < indices.len() {
                mid = i;
            }
        }
        if mid == 0 || mid == indices.len() {
            mid = indices.len() / 2;
            indices.select_nth_unstable_by(mid, |&a, &b| {
                clusters[a].bounds[axis]
                    .total_cmp(&clusters[b].bounds[axis])
                    .then_with(|| a.cmp(&b))
            });
        }
        let (left, right) = indices.split_at_mut(mid);
        Self::split_into_buckets(clusters, left, depth - 1, min_clusters, edges, out);
        Self::split_into_buckets(clusters, right, depth - 1, min_clusters, edges, out);
    }

    fn make_bucket(
        clusters: &[ClusterRecord],
        indices: &[usize],
        edges: &[f32; PROFILE_BINS],
    ) -> SpatialBucket {
        let mut aabb_min = [f32::INFINITY; 3];
        let mut aabb_max = [f32::NEG_INFINITY; 3];
        let mut max_bounds_radius = 0.0f32;
        let mut has_nonroot = false;
        let mut par_min = [f32::INFINITY; 3];
        let mut par_max = [f32::NEG_INFINITY; 3];
        let mut max_par_radius = 0.0f32;
        let mut has_nonzero_err = false;
        let mut err_bounds_min = [f32::INFINITY; 3];
        let mut err_bounds_max = [f32::NEG_INFINITY; 3];
        let mut max_err_bounds_radius = 0.0f32;
        let mut own_err_min = [f32::INFINITY; 3];
        let mut own_err_max = [f32::NEG_INFINITY; 3];
        let mut min_own_err_radius = f32::INFINITY;
        let mut min_nonzero_err = f32::INFINITY;
        let mut max_cluster_error = 0.0f32;
        let mut radii = Vec::with_capacity(indices.len());
        let mut leaf_tris = 0u32;
        let mut root_tris = 0u32;
        let mut diff = [0i64; PROFILE_BINS + 1];
        let mut act_diff = [0u64; PROFILE_BINS + 2];
        let mut deact_diff = [0u64; PROFILE_BINS + 2];

        for &idx in indices {
            let c = &clusters[idx];
            let br = c.bounds[3].max(0.0);
            max_bounds_radius = max_bounds_radius.max(br);
            for k in 0..3 {
                aabb_min[k] = aabb_min[k].min(c.bounds[k]);
                aabb_max[k] = aabb_max[k].max(c.bounds[k]);
            }
            radii.push(br);
            if c.error == 0.0 {
                leaf_tris = leaf_tris.saturating_add(c.count);
                act_diff[0] += u64::from(c.count);
            } else {
                has_nonzero_err = true;
                min_nonzero_err = min_nonzero_err.min(c.error);
                max_cluster_error = max_cluster_error.max(c.error);
                max_err_bounds_radius = max_err_bounds_radius.max(br);
                min_own_err_radius = min_own_err_radius.min(c.own[3].max(0.0));
                for k in 0..3 {
                    err_bounds_min[k] = err_bounds_min[k].min(c.bounds[k]);
                    err_bounds_max[k] = err_bounds_max[k].max(c.bounds[k]);
                    own_err_min[k] = own_err_min[k].min(c.own[k]);
                    own_err_max[k] = own_err_max[k].max(c.own[k]);
                }
                let ka = edges.partition_point(|&ek| ek < c.error);
                act_diff[ka + 1] += u64::from(c.count);
            }
            let is_root = !c.parent_error.is_finite() || c.parent_error >= INF_SENTINEL;
            if is_root {
                root_tris = root_tris.saturating_add(c.count);
            } else {
                has_nonroot = true;
                max_par_radius = max_par_radius.max(c.parent[3].max(0.0));
                for k in 0..3 {
                    par_min[k] = par_min[k].min(c.parent[k]);
                    par_max[k] = par_max[k].max(c.parent[k]);
                }
                let kd = edges.partition_point(|&ek| ek < c.parent_error);
                deact_diff[kd + 1] += u64::from(c.count);
            }
            // Exact bin membership: cluster active at edges[k] iff c.error <= edges[k] < c.parent_error.
            let lo = edges.partition_point(|&ek| ek < c.error);
            let hi = if is_root {
                PROFILE_BINS
            } else {
                edges.partition_point(|&ek| ek < c.parent_error)
            };
            if lo < hi {
                diff[lo] += i64::from(c.count);
                diff[hi] -= i64::from(c.count);
            }
        }
        if !has_nonroot {
            par_min = [0.0; 3];
            par_max = [0.0; 3];
            max_par_radius = 0.0;
        }
        if !has_nonzero_err {
            err_bounds_min = [0.0; 3];
            err_bounds_max = [0.0; 3];
            max_err_bounds_radius = 0.0;
            own_err_min = [0.0; 3];
            own_err_max = [0.0; 3];
            min_own_err_radius = 0.0;
            min_nonzero_err = 0.0;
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
        let mut act_at = [0u32; PROFILE_BINS + 2];
        let mut deact_at = [0u32; PROFILE_BINS + 2];
        let mut acc_a = 0u64;
        let mut acc_d = 0u64;
        for s in 0..(PROFILE_BINS + 2) {
            acc_a += act_diff[s];
            acc_d += deact_diff[s];
            act_at[s] = acc_a.min(u64::from(u32::MAX)) as u32;
            deact_at[s] = acc_d.min(u64::from(u32::MAX)) as u32;
        }
        SpatialBucket {
            aabb_min,
            aabb_max,
            typical_radius,
            max_bounds_radius,
            has_nonroot,
            par_min,
            par_max,
            max_par_radius,
            has_nonzero_err,
            err_bounds_min,
            err_bounds_max,
            max_err_bounds_radius,
            own_err_min,
            own_err_max,
            min_own_err_radius,
            min_nonzero_err,
            max_cluster_error,
            total_clusters: indices.len() as u32,
            leaf_tris,
            root_tris,
            tris_at_error,
            act_at,
            deact_at,
        }
    }

    #[inline]
    pub fn reducible_fraction(&self) -> f32 {
        if self.leaf_tris == 0 {
            return 0.0;
        }
        self.leaf_tris.saturating_sub(self.root_tris) as f32 / self.leaf_tris as f32
    }
}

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
    let d_tris_d_ln_e = (y1 - y0) / step;
    (tris, d_tris_d_ln_e)
}

/// Exact mathematical inclusion-exclusion upper bound on triangles selected inside `bucket`
/// when every `error > 0` cluster has `allowed_world_error(away(own)) <= e_max` and every
/// non-root cluster has `allowed_world_error(away(parent)) >= e_min`:
///
///   `exact_cut_tris(B) <= act_at[s_hi] - deact_at[s_lo]`
///
/// Holds for ALL valid cluster arrays (`parent_error > error >= 0`), including cross-bucket
/// parent/child splits (`tris_at_error` increasing!), mixed-radius leaves (`r = 76` vs `r = 4.5`),
/// and non-monotone DAGs (`bt6 probe_mixed`).
#[inline]
fn eval_bucket_interval_upper(
    bucket: &SpatialBucket,
    edges: &[f32; PROFILE_BINS],
    e_min: f32,
    e_max: f32,
) -> f32 {
    if !bucket.has_nonzero_err {
        let act = bucket.act_at[0];
        let deact = if !bucket.has_nonroot || e_min < edges[0] {
            0
        } else {
            let s_lo = edges.partition_point(|&ek| ek <= e_min);
            bucket.deact_at[s_lo]
        };
        return act.saturating_sub(deact) as f32;
    }
    let e_hi = e_max.max(0.0);
    let e_lo = e_min.clamp(0.0, e_hi);
    let s_hi = if e_hi == 0.0 {
        0
    } else if e_hi > edges[PROFILE_BINS - 1] {
        PROFILE_BINS + 1
    } else {
        edges.partition_point(|&ek| ek < e_hi) + 1
    };
    let s_lo = if !bucket.has_nonroot || e_lo < edges[0] {
        0
    } else {
        edges.partition_point(|&ek| ek <= e_lo)
    };
    bucket.act_at[s_hi].saturating_sub(bucket.deact_at[s_lo]) as f32
}

/// Pairwise `Vec4` dot product `(p0*lx + p1*ly) + (p2*lz + p3*1.0)` matching `glam::Vec4::dot`
/// on ARM64 NEON (`vaddvq_f32`) and x86 SSE horizontal add so `StaticTile` frustum tests agree
/// bit-for-bit with `gpu.rs` (`plane.dot((tile.center - s.p).extend(1.0))`).
#[inline]
fn vec4_plane_dot(p: [f32; 4], lx: f32, ly: f32, lz: f32) -> f32 {
    (p[0] * lx + p[1] * ly) + (p[2] * lz + p[3])
}

/// Independent ULP/FMA-safe conservative visibility & worst-case `away(own)` distance closure.
///
/// Evaluates the exact positive support corner of `[err_bounds_min, err_bounds_max]` relative to
/// `origin` in `f64` against `-max_err_bounds_radius - eps_scale`, avoiding any `f32` `c ± r`
/// inward rounding at large world coordinates (`bt3_float_closure`).
///
/// Theorem: For every `f32` CPU/WGSL evaluation order and FMA rounding, if ANY cluster `c` in
/// `bucket` satisfies `cluster_visible(&c.bounds, cut)` and has `c.error > 0`, then this function
/// is GUARANTEED to return `Some(d_own_max)` with `away_f32(c.own) <= d_own_max`.
fn bucket_conservative_reach(
    bucket: &SpatialBucket,
    eye: [f32; 3],
    origin: [f32; 3],
    side_planes: &[[f32; 4]; 4],
    cutoff_m: f32,
    near_m: f32,
) -> Option<f32> {
    if !bucket.has_nonzero_err {
        return None;
    }
    let max_r = f64::from(bucket.max_err_bounds_radius);
    let ex = f64::from(eye[0]);
    let ey = f64::from(eye[1]);
    let ez = f64::from(eye[2]);
    let ox = f64::from(origin[0]);
    let oy = f64::from(origin[1]);
    let oz = f64::from(origin[2]);

    // 1. Conservative cutoff test in `f64`: closest center in `[err_bounds_min, err_bounds_max]`
    //    to `eye`, compared against `cutoff_m + max_err_bounds_radius + eps_c`.
    if cutoff_m <= 1.0e18 {
        let qx = ex.clamp(f64::from(bucket.err_bounds_min[0]), f64::from(bucket.err_bounds_max[0])) - ex;
        let qy = ey.clamp(f64::from(bucket.err_bounds_min[1]), f64::from(bucket.err_bounds_max[1])) - ey;
        let qz = ez.clamp(f64::from(bucket.err_bounds_min[2]), f64::from(bucket.err_bounds_max[2])) - ez;
        let d_min = (qx * qx + qy * qy + qz * qz).sqrt();
        let cut = f64::from(cutoff_m);
        let scale_c = (d_min + cut + max_r).max(1.0);
        let eps_c = 16.0 * f64::from(f32::EPSILON) * scale_c + 1.0e-3;
        if d_min > cut + max_r + eps_c {
            return None;
        }
    }

    // 2. Conservative frustum test in `f64`: exact positive support corner of `[err_bounds_min, err_bounds_max]`
    //    shifted by `origin` (matching per-cluster `c.bounds.xyz - cut.origin.xyz`), compared against `-max_r - eps`.
    for p in side_planes {
        let nx = f64::from(p[0]);
        let ny = f64::from(p[1]);
        let nz = f64::from(p[2]);
        let nw = f64::from(p[3]);
        let sx = f64::from(if nx >= 0.0 {
            bucket.err_bounds_max[0]
        } else {
            bucket.err_bounds_min[0]
        });
        let sy = f64::from(if ny >= 0.0 {
            bucket.err_bounds_max[1]
        } else {
            bucket.err_bounds_min[1]
        });
        let sz = f64::from(if nz >= 0.0 {
            bucket.err_bounds_max[2]
        } else {
            bucket.err_bounds_min[2]
        });
        let lx = sx - ox;
        let ly = sy - oy;
        let lz = sz - oz;
        let val = nx * lx + ny * ly + nz * lz + nw;
        let scale = (nx.abs() * (sx.abs() + ox.abs())
            + ny.abs() * (sy.abs() + oy.abs())
            + nz.abs() * (sz.abs() + oz.abs())
            + nw.abs()
            + max_r)
            .max(1.0);
        let eps = 16.0 * f64::from(f32::EPSILON) * scale + 1.0e-3;
        if val < -max_r - eps {
            return None;
        }
    }

    // 3. Exact upper bound in `f64` on `away_f32(c.own) = max(||c.own.xyz - eye|| - c.own.r, near_m)`
    //    across every non-zero-error cluster in this bucket (with upward ULP margin).
    let fx = (f64::from(bucket.own_err_min[0]) - ex)
        .abs()
        .max((f64::from(bucket.own_err_max[0]) - ex).abs());
    let fy = (f64::from(bucket.own_err_min[1]) - ey)
        .abs()
        .max((f64::from(bucket.own_err_max[1]) - ey).abs());
    let fz = (f64::from(bucket.own_err_min[2]) - ez)
        .abs()
        .max((f64::from(bucket.own_err_max[2]) - ez).abs());
    let max_center_dist = (fx * fx + fy * fy + fz * fz).sqrt();
    let min_own_r = f64::from(bucket.min_own_err_radius);
    let slack = 16.0 * f64::from(f32::EPSILON) * (max_center_dist + min_own_r + 1.0) + 1.0e-3;
    let d_own_max = (max_center_dist - min_own_r + slack).max(f64::from(near_m)) as f32;
    Some(d_own_max)
}

/// Exact Dev259 static triangle count for one page (`gpu.rs:1778-1785, 2190-2230`,
/// Arc07 flight `detail_range = 1.0`). Evaluates `(t.center - origin) - eye_local` in `f32`
/// (matching `gpu.rs` bit-for-bit when `eye_local` is provided!). Never multiplied by `cal`.
fn exact_static_visible_tris(
    tiles: &[StaticTile],
    eye: [f32; 3],
    origin: [f32; 3],
    eye_local: Option<[f32; 3]>,
    side_planes: &[[f32; 4]; 4],
    cutoff_m: f32,
) -> f32 {
    let delta = eye_local.unwrap_or([
        eye[0] - origin[0],
        eye[1] - origin[1],
        eye[2] - origin[2],
    ]);
    let mut tris = 0u64;
    let has_cutoff = cutoff_m <= 1.0e18;
    for t in tiles {
        let lx = t.center[0] - origin[0];
        let ly = t.center[1] - origin[1];
        let lz = t.center[2] - origin[2];
        let dx = lx - delta[0];
        let dy = ly - delta[1];
        let dz = lz - delta[2];
        let d2 = dx * dx + dy * dy + dz * dz;
        if has_cutoff {
            let lim = cutoff_m + t.radius;
            if d2 > lim * lim {
                continue;
            }
        }
        if t.reach.is_finite() {
            let lim = t.reach + t.radius;
            if d2 > lim * lim {
                continue;
            }
        }
        let in_frustum = side_planes
            .iter()
            .all(|p| vec4_plane_dot(*p, lx, ly, lz) >= -t.radius);
        if in_frustum {
            tris += u64::from(t.tris);
        }
    }
    tris as f32
}

/// Public helper to evaluate exact Dev259 static visible triangles for a `FrameInput`.
pub fn exact_static_visible_tris_for_input(tiles: &[StaticTile], input: &FrameInput) -> f32 {
    let cutoff = if input.lens.visibility_cutoff_m.is_finite() {
        input.lens.visibility_cutoff_m
    } else {
        1.0e30
    };
    exact_static_visible_tris(
        tiles,
        input.eye,
        input.origin,
        input.eye_local,
        &input.side_planes,
        cutoff,
    )
}

/// Bucket visibility and exact `f64` ULP-safe distance bounds:
/// returns `(vis_smooth, vis_upper, d_rep, d_par_min, d_own_max, d_far)`.
///
/// - `vis_upper`: `f64` ULP-safe conservative visibility (`1.0` if ANY cluster in the bucket
///   can pass `cluster_visible` under any `f32`/FMA evaluation order; `0.0` only when guaranteed
///   100% outside cutoff or frustum).
/// - `vis_smooth`: exact center-spread fraction using pure center half-extents `hx_c, hy_c, hz_c`
///   (NO `+ radius` AABB dilation!) against `-max_bounds_radius`, so zero-extent point clusters
///   just inside a frustum boundary (`dist >= -r`) ALWAYS evaluate to `1.0` (`bt5 main`).
/// - `d_par_min`: `f64` ULP-safe lower bound on `away_f32(c.parent)` across all non-root clusters
///   in `bucket` (never polluted by large-radius fixed leaves!).
/// - `d_own_max`: `f64` ULP-safe upper bound on `away_f32(c.own)` across all `error > 0` clusters
///   in `bucket` (never polluted by large-radius fixed leaves!).
fn bucket_visibility(
    bucket: &SpatialBucket,
    eye: [f32; 3],
    origin: [f32; 3],
    side_planes: &[[f32; 4]; 4],
    cutoff_m: f32,
    near_m: f32,
) -> (f32, f32, f32, f32, f32, f32) {
    if !(bucket.typical_radius.is_finite()
        && bucket.typical_radius >= 0.0
        && bucket.max_bounds_radius.is_finite()
        && bucket.max_bounds_radius >= 0.0
        && (0..3).all(|k| {
            bucket.aabb_min[k].is_finite()
                && bucket.aabb_max[k].is_finite()
                && bucket.aabb_min[k] <= bucket.aabb_max[k]
        }))
    {
        return (0.0, 0.0, 0.0, near_m, near_m, 0.0);
    }
    let cx = 0.5 * (bucket.aabb_min[0] + bucket.aabb_max[0]);
    let cy = 0.5 * (bucket.aabb_min[1] + bucket.aabb_max[1]);
    let cz = 0.5 * (bucket.aabb_min[2] + bucket.aabb_max[2]);
    // Pure center half-extents (NEVER add `+ radius` here; radius shifts the plane threshold!).
    let hx_c = 0.5 * (bucket.aabb_max[0] - bucket.aabb_min[0]);
    let hy_c = 0.5 * (bucket.aabb_max[1] - bucket.aabb_min[1]);
    let hz_c = 0.5 * (bucket.aabb_max[2] - bucket.aabb_min[2]);
    let r_max = bucket.max_bounds_radius;

    let ex = f64::from(eye[0]);
    let ey = f64::from(eye[1]);
    let ez = f64::from(eye[2]);
    let ox = f64::from(origin[0]);
    let oy = f64::from(origin[1]);
    let oz = f64::from(origin[2]);

    let qx = ex.clamp(f64::from(bucket.aabb_min[0]), f64::from(bucket.aabb_max[0])) - ex;
    let qy = ey.clamp(f64::from(bucket.aabb_min[1]), f64::from(bucket.aabb_max[1])) - ey;
    let qz = ez.clamp(f64::from(bucket.aabb_min[2]), f64::from(bucket.aabb_max[2])) - ez;
    let d_near_f64 = (qx * qx + qy * qy + qz * qz).sqrt();
    let d_near = d_near_f64 as f32;
    let d_cent = ((cx - eye[0]).powi(2) + (cy - eye[1]).powi(2) + (cz - eye[2]).powi(2)).sqrt();
    let d_rep = (0.5 * (d_near + d_cent) - bucket.typical_radius).max(0.0);

    // Exact `f64` ULP-safe lower bound on `away(c.parent)` over non-root clusters.
    let d_par_min = if bucket.has_nonroot {
        let qpx = ex.clamp(f64::from(bucket.par_min[0]), f64::from(bucket.par_max[0])) - ex;
        let qpy = ey.clamp(f64::from(bucket.par_min[1]), f64::from(bucket.par_max[1])) - ey;
        let qpz = ez.clamp(f64::from(bucket.par_min[2]), f64::from(bucket.par_max[2])) - ez;
        let d_min_p = (qpx * qpx + qpy * qpy + qpz * qpz).sqrt();
        let rp = f64::from(bucket.max_par_radius);
        let slack_p = 16.0 * f64::from(f32::EPSILON) * (d_min_p + rp + 1.0) + 1.0e-3;
        (d_min_p - rp - slack_p).max(f64::from(near_m)) as f32
    } else {
        near_m
    };

    // Exact `f64` ULP-safe upper bound on `away(c.own)` over `error > 0` clusters.
    let d_own_max = if bucket.has_nonzero_err {
        let fox = (f64::from(bucket.own_err_min[0]) - ex)
            .abs()
            .max((f64::from(bucket.own_err_max[0]) - ex).abs());
        let foy = (f64::from(bucket.own_err_min[1]) - ey)
            .abs()
            .max((f64::from(bucket.own_err_max[1]) - ey).abs());
        let foz = (f64::from(bucket.own_err_min[2]) - ez)
            .abs()
            .max((f64::from(bucket.own_err_max[2]) - ez).abs());
        let d_max_o = (fox * fox + foy * foy + foz * foz).sqrt();
        let ro = f64::from(bucket.min_own_err_radius);
        let slack_o = 16.0 * f64::from(f32::EPSILON) * (d_max_o + ro + 1.0) + 1.0e-3;
        (d_max_o - ro + slack_o).max(f64::from(near_m)) as f32
    } else {
        near_m
    };

    // Conservative farthest point in this bucket for hard horizon completeness protection.
    let fx = (bucket.aabb_min[0] - eye[0])
        .abs()
        .max((bucket.aabb_max[0] - eye[0]).abs());
    let fy = (bucket.aabb_min[1] - eye[1])
        .abs()
        .max((bucket.aabb_max[1] - eye[1]).abs());
    let fz = (bucket.aabb_min[2] - eye[2])
        .abs()
        .max((bucket.aabb_max[2] - eye[2]).abs());
    let d_far = (fx * fx + fy * fy + fz * fz).sqrt();

    // 1. Exact `f64` ULP-safe conservative cutoff test.
    if cutoff_m <= 1.0e18 {
        let cut = f64::from(cutoff_m);
        let r64 = f64::from(r_max);
        let scale_c = (d_near_f64 + cut + r64).max(1.0);
        let eps_c = 16.0 * f64::from(f32::EPSILON) * scale_c + 1.0e-3;
        if d_near_f64 > cut + r64 + eps_c {
            return (0.0, 0.0, d_rep, d_par_min, d_own_max, d_far);
        }
    }

    // 2. Exact `f64` ULP-safe conservative frustum test (`vis_upper`) + exact center-spread `vis_smooth`.
    let r64 = f64::from(r_max);
    for p in side_planes {
        let nx = f64::from(p[0]);
        let ny = f64::from(p[1]);
        let nz = f64::from(p[2]);
        let nw = f64::from(p[3]);
        let sx = f64::from(if nx >= 0.0 {
            bucket.aabb_max[0]
        } else {
            bucket.aabb_min[0]
        });
        let sy = f64::from(if ny >= 0.0 {
            bucket.aabb_max[1]
        } else {
            bucket.aabb_min[1]
        });
        let sz = f64::from(if nz >= 0.0 {
            bucket.aabb_max[2]
        } else {
            bucket.aabb_min[2]
        });
        let val = nx * (sx - ox) + ny * (sy - oy) + nz * (sz - oz) + nw;
        let scale = (nx.abs() * (sx.abs() + ox.abs())
            + ny.abs() * (sy.abs() + oy.abs())
            + nz.abs() * (sz.abs() + oz.abs())
            + nw.abs()
            + r64)
            .max(1.0);
        let eps = 16.0 * f64::from(f32::EPSILON) * scale + 1.0e-3;
        if val < -r64 - eps {
            return (0.0, 0.0, d_rep, d_par_min, d_own_max, d_far);
        }
    }

    let lx = cx - origin[0];
    let ly = cy - origin[1];
    let lz = cz - origin[2];
    let mut frac = 1.0f32;
    for p in side_planes {
        let dist = vec4_plane_dot(*p, lx, ly, lz);
        let ext_c = p[0].abs() * hx_c + p[1].abs() * hy_c + p[2].abs() * hz_c;
        if dist + ext_c < -r_max {
            // Within ULP margin of `vis_upper`, keep `vis_smooth = 0.0` while `vis_upper = 1.0`
            // protects admission against boundary rounding.
            return (0.0, 1.0, d_rep, d_par_min, d_own_max, d_far);
        }
        if dist - ext_c < -r_max && ext_c > 1e-5 {
            frac *= ((dist + r_max + ext_c) / (2.0 * ext_c)).clamp(0.0, 1.0);
        }
    }
    (frac, 1.0, d_rep, d_par_min, d_own_max, d_far)
}

/// Calibratable hardware/path burden & quality preference model.
/// Defaults are uncalibrated analytical priors (`calibrated: false`) for Mac M5 Pro Dev.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct BurdenModel {
    pub calibrated: bool,
    pub path: ExecutionPath,
    pub fixed_overhead_ms: f32,
    pub per_page_overhead_ms: f32,
    pub per_kcluster_scan_ms: f32,
    pub per_ktri_copy_ms: f32,
    pub per_ktri_geom_ms: f32,
    pub base_geom_share: f32,
    pub activation_margin_ms: f32,
    pub tau_min_px: f32,
    pub tau_max_px: f32,
    pub tau_free_px: f32,
    pub visual_penalty_ms_per_px2: f32,
    pub far_error_budget_m: f32,
    pub corner_stretch_weight: f32,
    pub max_coarsen_log_step: f32,
    pub max_refine_log_step: f32,
}

impl BurdenModel {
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

    #[inline]
    pub fn effective_far_budget_m(&self, view: ViewKind) -> f32 {
        match view {
            ViewKind::Main => self.far_error_budget_m,
            ViewKind::Mirror => self.far_error_budget_m * 1.45,
            ViewKind::Shadow | ViewKind::Ray => self.far_error_budget_m * 0.75,
        }
    }

    #[inline]
    pub fn page_overhead_ms(&self, total_clusters: u32, selected_tris: f32) -> f32 {
        self.per_page_overhead_ms
            + (total_clusters as f32 * 1e-3) * self.per_kcluster_scan_ms
            + (selected_tris * 1e-3) * self.per_ktri_copy_ms
    }

    #[inline]
    pub fn geom_savings_ms(&self, saved_tris: f32, effective_geom_share: f32) -> f32 {
        let share = effective_geom_share.clamp(0.05, 1.0);
        (saved_tris.max(0.0) * 1e-3) * self.per_ktri_geom_ms * share
    }

    /// Signed geometry savings (ms): negative when DAG submits MORE triangles than
    /// the exact Dev259 `Tile.reach`-culled static baseline!
    #[inline]
    pub fn geom_savings_signed_ms(&self, saved_tris: f32, effective_geom_share: f32) -> f32 {
        let share = effective_geom_share.clamp(0.05, 1.0);
        (saved_tris * 1e-3) * self.per_ktri_geom_ms * share
    }
}

#[derive(Clone, Debug)]
pub struct FrameInput<'a> {
    pub frame_id: u64,
    pub view_id: u32,
    pub scene_revision: u64,
    pub eligibility: FrameEligibility,
    pub lens: ProjectionLens,
    pub eye: [f32; 3],
    pub origin: [f32; 3],
    /// Optional unrounded local camera offset `eye - origin` matching `gpu.rs:1778-1789`
    /// `(tile.center - origin) - eye_local`. Prevents `origin + eye_local` f32 rounding drift
    /// at large world coordinates (`bt4_static_boundary`).
    pub eye_local: Option<[f32; 3]>,
    pub side_planes: [[f32; 4]; 4],
    pub baseline_tau_px: f32,
    pub pages: &'a [PageProfile],
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct TelemetrySample {
    pub frame_id: u64,
    pub view_id: u32,
    pub scene_revision: u64,
    /// Required controller generation stamped at dispatch (`FrameDecision::dispatched_generation`).
    /// Both `None` (untagged) and mismatched `Some(g)` are strictly rejected as stale telemetry!
    pub generation: Option<u64>,
    pub observed_tris: u64,
    pub observed_frame_ms: Option<f32>,
    pub observed_geom_ms: Option<f32>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum PageAction {
    UseDag,
    StaticFallback,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct PageDecision {
    pub page_id: usize,
    pub revision: u64,
    pub action: PageAction,
    /// Replaced Dev259 static triangle baseline (exact `Tile.reach`-culled when `static_tiles`
    /// is populated; bucket-estimated visible leaves otherwise).
    pub visible_leaf_tris: f32,
    pub static_baseline_tris: f32,
    pub predicted_cut_tris: f32,
    pub estimated_net_gain_ms: f32,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum PolicyAction {
    UseAdaptiveDag,
    FallbackOriginal(FallbackReason),
}

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct ViewGeometryEstimate {
    pub visible_leaf_tris: f32,
    pub visible_root_tris: f32,
    /// Actual selected workload total (DAG predicted tris on `UseDag` pages + exact Dev259 static
    /// tris on `StaticFallback` pages; equals total static tris on whole-frame fallback).
    pub predicted_cut_tris: f32,
    /// Candidate adaptive workload total before whole-frame fallback decision (useful for diagnostics).
    pub candidate_cut_tris: f32,
    pub visible_horizon_m: f32,
    pub max_horizon_world_err_m: f32,
    pub estimated_net_gain_ms: f32,
    pub estimated_utility_ms: f32,
    pub calibration_ratio: f32,
    pub effective_geom_share: f32,
    /// Predicted triangle distribution matching the actual chosen route (`predicted_cut_tris`).
    pub predicted_tiers: TierBreakdown,
}

#[derive(Clone, Debug, PartialEq)]
pub struct FrameDecision {
    pub action: PolicyAction,
    pub layer: ActiveLayer,
    /// Controller generation at dispatch time; pass back via `TelemetrySample::generation`.
    pub dispatched_generation: u64,
    pub tau_px: f32,
    pub inv_d_far: f32,
    pub gain: f32,
    pub cut: CutParams,
    pub estimate: ViewGeometryEstimate,
    pub page_decisions: Vec<PageDecision>,
}

impl FrameDecision {
    /// Format a compact, deterministic, machine-parseable log line verifying which
    /// control layer, cut parameters, pages, and DAG error tiers were selected.
    pub fn format_log_line(
        &self,
        frame_id: u64,
        mode: ControlMode,
        path: ExecutionPath,
        b6_mutex: bool,
        orig_pages: &[usize],
        empty_pages: &[usize],
        exact_tiers: Option<&TierBreakdown>,
    ) -> String {
        let mut dag_pages = Vec::new();
        let mut fb_pages = Vec::new();
        for pd in &self.page_decisions {
            if empty_pages.contains(&pd.page_id) {
                continue;
            }
            match pd.action {
                PageAction::UseDag => dag_pages.push(pd.page_id),
                PageAction::StaticFallback => fb_pages.push(pd.page_id),
            }
        }
        let path_str = match path {
            ExecutionPath::GpuCompute => "gpu",
            ExecutionPath::CpuSelect => "cpu",
        };
        let tier_part = match exact_tiers {
            Some(ex) => format!(
                "exact_tiers={} pred_tiers={}",
                ex.format_compact(),
                self.estimate.predicted_tiers.format_compact()
            ),
            None => format!("pred_tiers={}", self.estimate.predicted_tiers.format_compact()),
        };
        format!(
            "[B261/B5] frame={frame_id} mode={} layer={} b6_mutex={} path={path_str} tau={:.3} inv_d_far={:.6} gain={:.1} horizon_m={:.1} est_far_err_m={:.2} net_ms={:+.2} dag_pages={dag_pages:?} fallback_pages={fb_pages:?} empty_pages={empty_pages:?} orig_pages={orig_pages:?} {tier_part}",
            mode.label(),
            self.layer.label(),
            u8::from(b6_mutex),
            self.tau_px,
            self.inv_d_far,
            self.gain,
            self.estimate.visible_horizon_m,
            self.estimate.max_horizon_world_err_m,
            self.estimate.estimated_net_gain_ms,
        )
    }
}

/// Exact active-page identity signature `(mask_lo_64, fnv_hash_all_ids)`.
#[inline]
fn active_page_signature(decisions: &[PageDecision]) -> (u64, u64) {
    let mut mask = 0u64;
    let mut hash = 0xcbf2_9ce4_8422_2325u64;
    for pd in decisions {
        if pd.action == PageAction::UseDag {
            if pd.page_id < 64 {
                mask |= 1u64 << pd.page_id;
            }
            hash ^= (pd.page_id as u64).wrapping_add(1);
            hash = hash.wrapping_mul(0x0100_0000_01b3);
        }
    }
    (mask, hash)
}

/// Rate-limited logger state (`SKY261_B5_LOG`: unset/default = first 3 frames + layer/page-set
/// transitions including same-count swaps + every 120 frames; `"all"` = every frame; `"0"` = silent).
#[derive(Clone, Debug)]
pub struct LogState {
    mode: LogMode,
    last_sig: Option<(ActiveLayer, u64, u64)>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum LogMode {
    Silent,
    Milestones,
    All,
}

impl LogState {
    pub fn from_env() -> Self {
        let mode = match std::env::var("SKY261_B5_LOG").ok().as_deref() {
            Some("0") | Some("off") => LogMode::Silent,
            Some("all") | Some("ALL") | Some("2") => LogMode::All,
            _ => LogMode::Milestones,
        };
        Self {
            mode,
            last_sig: None,
        }
    }

    pub fn should_log(&mut self, frame_id: u64, dec: &FrameDecision) -> bool {
        match self.mode {
            LogMode::Silent => false,
            LogMode::All => true,
            LogMode::Milestones => {
                let (mask, hash) = active_page_signature(&dec.page_decisions);
                let sig = (dec.layer, mask, hash);
                let changed = self.last_sig != Some(sig);
                self.last_sig = Some(sig);
                frame_id < 3 || changed || frame_id % 120 == 0
            }
        }
    }
}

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
    pub coarsening_inversion_suspected: u64,
    pub fragment_bound_damped: u64,
    pub stale_telemetry_rejected: u64,
    pub revision_resets: u64,
    pub camera_cut_resets: u64,
    pub slew_limited: u64,
    pub b6_mutex_downgrades: u64,
}

#[derive(Clone, Copy, Debug)]
struct PendingRecord {
    generation: u64,
    frame_id: u64,
    scene_revision: u64,
    tau_px: f32,
    gain: f32,
    lens_scale: f32,
    inv_d_far: f32,
    /// Exact active DAG page set identity (prevents page additions/swaps from triggering
    /// false coarsening inversions!).
    active_page_mask: u64,
    active_page_hash: u64,
    /// Predicted triangles across `UseDag` pages ONLY (exact scope match with CPU/GPU DAG counts).
    predicted_dag_tris: f32,
    eye: [f32; 3],
    /// Exact floating origin at dispatch (required for bit-exact same-pose check).
    origin: [f32; 3],
    /// Frustum side planes at dispatch (normal + offset `w`, required for bit-exact same-pose check).
    side_planes: [[f32; 4]; 4],
    /// Effective visibility cutoff distance (`1e30` if infinite) at dispatch.
    cutoff_m: f32,
    /// Near plane distance at dispatch.
    near_m: f32,
}

/// Per-page hysteresis entry `(page_id, currently_dag, positive_reenter_streak)`.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct PageHyst {
    page_id: usize,
    in_dag: bool,
    reenter_streak: u8,
}

#[derive(Clone, Debug)]
pub struct GainController {
    pub mode: ControlMode,
    pub burden: BurdenModel,
    pub stats: TriggerStats,
    /// True when B6 linear morphing is active and Horizon (`inv_d_far > 0`) is mutually excluded.
    pub b6_horizon_excluded: bool,
    /// Monotonically incremented on every revision/page-topology reset to prevent old telemetry writeback.
    pub generation: u64,

    last_view_id: Option<u32>,
    last_scene_revision: Option<u64>,
    /// Sorted exact `(page_id, revision, total_clusters, leaf_tris, root_tris)` list (collision-free!).
    last_page_revs: Vec<(usize, u64, u32, u32, u32)>,
    last_frame_id: Option<u64>,
    last_observed_frame_id: Option<u64>,
    last_eye: Option<[f32; 3]>,
    last_fov_y: Option<f32>,

    /// Slew-tracked warmup threshold used as the continuity anchor across active and fallback frames
    /// (NEVER overwritten by `observe_retired`).
    warmup_tau_px: f32,
    /// Last ACTUALLY DISPATCHED `tau_px` (updated ONLY when `plan_frame` returns `UseAdaptiveDag`!).
    last_dispatched_tau_px: Option<f32>,
    current_inv_d_far: f32,
    /// Optional refine target set by a confirmed coarsening inversion; applied to `target_tau`
    /// BEFORE the single per-frame slew limiter so actual adjacent steps NEVER exceed `-0.120`.
    inversion_target_tau: Option<f32>,
    calibration_ratio: f32,
    effective_geom_share: f32,
    in_burden_fallback: bool,
    positive_gain_streak: u8,
    low_gain_streak: u8,
    coarsen_freeze_frames: u8,
    page_hyst: Vec<PageHyst>,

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
            b6_horizon_excluded: false,
            generation: 0,
            last_view_id: None,
            last_scene_revision: None,
            last_page_revs: Vec::new(),
            last_frame_id: None,
            last_observed_frame_id: None,
            last_eye: None,
            last_fov_y: None,
            warmup_tau_px: init_tau,
            last_dispatched_tau_px: None,
            current_inv_d_far: 0.0,
            inversion_target_tau: None,
            calibration_ratio: 1.0,
            effective_geom_share: base_geom_share,
            in_burden_fallback: false,
            positive_gain_streak: 0,
            low_gain_streak: 0,
            coarsen_freeze_frames: 0,
            page_hyst: Vec::new(),
            pending: [None; 4],
            pending_head: 0,
            last_retired: None,
        }
    }

    /// Last `tau_px` actually dispatched via `PolicyAction::UseAdaptiveDag` (never modified during fallback).
    pub fn last_dispatched_tau_px(&self) -> Option<f32> {
        self.last_dispatched_tau_px
    }

    /// Current slew-tracked warmup `tau_px` (advances smoothly across both active and fallback frames).
    pub fn warmup_tau_px(&self) -> f32 {
        self.warmup_tau_px
    }

    /// Confirm a suspected coarsening inversion by evaluating the SAME camera pose at `prev_tau_px`
    /// vs current `tau_px`. Only freezes coarsening if triangles genuinely increased at fixed pose.
    pub fn confirm_same_pose_inversion(
        &mut self,
        tris_at_prev_tau: u64,
        tris_at_cur_tau: u64,
        prev_tau_px: f32,
    ) -> bool {
        if tris_at_cur_tau > tris_at_prev_tau && prev_tau_px.is_finite() && prev_tau_px > 0.0 {
            self.stats.coarsening_inversion_caught += 1;
            self.coarsen_freeze_frames = 12;
            let tau_hist_lo = TAU_HARD_MIN_PX.min(self.burden.tau_min_px);
            let target = prev_tau_px.clamp(tau_hist_lo, self.burden.tau_max_px);
            self.inversion_target_tau = Some(match self.inversion_target_tau {
                Some(existing) => existing.min(target),
                None => target,
            });
            true
        } else {
            false
        }
    }

    /// Construct a controller directly from a snapshotted `ControlMode` (e.g. `gate::Request`)
    /// without re-reading environment variables.
    pub fn new_for_mode(mode: ControlMode, path: ExecutionPath) -> Self {
        let burden = match path {
            ExecutionPath::GpuCompute => BurdenModel::gpu_dev_prior(),
            ExecutionPath::CpuSelect => BurdenModel::cpu_dev_prior(),
        };
        Self::new(mode, burden)
    }

    pub fn from_env(path: ExecutionPath) -> Self {
        Self::new_for_mode(ControlMode::from_env(), path)
    }

    /// Explicit mutual exclusion between B6 linear morphing (`SKY261_B6`) and B5 Horizon
    /// rational envelope (`inv_d_far > 0`):
    /// B6 computes morph factor linearly in `away / (error * gain)`, whereas Horizon shifts
    /// switch distance to `away / (1 + away * inv_d_far)`, causing phase mismatch (pops).
    /// When `b6_linear_morph_active` is true, any Horizon mode is deterministically downgraded
    /// to `ControlMode::AdaptiveLinear` (`inv_d_far == 0.0`, 100% in-phase with B6).
    /// Returns `true` if a downgrade occurred.
    pub fn enforce_b6_mutex(&mut self, b6_linear_morph_active: bool) -> bool {
        if !b6_linear_morph_active {
            return false;
        }
        self.b6_horizon_excluded = true;
        if self.mode.uses_horizon_envelope() {
            let prev = self.mode.label();
            self.mode = ControlMode::AdaptiveLinear;
            self.current_inv_d_far = 0.0;
            self.stats.b6_mutex_downgrades += 1;
            eprintln!(
                "[B261/B5] MUTEX: B6 linear morph active; mode={prev} (Horizon inv_d_far>0) is out-of-phase with B6 linear morph -> downgraded to Layer A linear (inv_d_far=0.0)"
            );
            true
        } else {
            false
        }
    }

    pub fn observe_retired(&mut self, sample: TelemetrySample) {
        if self.mode == ControlMode::Off {
            return;
        }
        // Strict generation enforcement: untagged (`None`) or mismatched generations are ALWAYS rejected!
        if sample.generation != Some(self.generation)
            || self.last_view_id.is_some_and(|v| v != sample.view_id)
            || self
                .last_scene_revision
                .is_some_and(|r| r != sample.scene_revision)
            || self
                .last_observed_frame_id
                .is_some_and(|last| sample.frame_id <= last)
        {
            self.stats.stale_telemetry_rejected += 1;
            return;
        }
        let cur_gen = self.generation;
        let matched = self
            .pending
            .iter_mut()
            .filter_map(|slot| {
                let rec = (*slot)?;
                if rec.generation == cur_gen
                    && rec.frame_id == sample.frame_id
                    && rec.scene_revision == sample.scene_revision
                {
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
        // Evict any older pending frames so out-of-order late completions are rejected.
        self.last_observed_frame_id = Some(sample.frame_id);
        for slot in &mut self.pending {
            if slot.is_some_and(|r| r.generation != cur_gen || r.frame_id <= sample.frame_id) {
                *slot = None;
            }
        }

        if rec.predicted_dag_tris > 1_000.0 && sample.observed_tris > 0 {
            // Safety ratchet >= 1.0: past over-predictions NEVER deflate future poses' predicted
            // DAG workload below 1.0x, while under-predictions still raise `calibration_ratio`
            // up to 2.0 and decay cleanly back to 1.0 once predictions match.
            let ratio = (sample.observed_tris as f32 / rec.predicted_dag_tris).clamp(1.0, 2.5);
            self.calibration_ratio = (0.75 * self.calibration_ratio + 0.25 * ratio).clamp(1.0, 2.0);
        }

        if let Some((prev_rec, prev_sample)) = self.last_retired {
            if prev_rec.generation == rec.generation
                && prev_rec.scene_revision == rec.scene_revision
                && sample.frame_id > prev_sample.frame_id
                && sample.frame_id - prev_sample.frame_id <= 6
            {
                let d_eye = ((rec.eye[0] - prev_rec.eye[0]).powi(2)
                    + (rec.eye[1] - prev_rec.eye[1]).powi(2)
                    + (rec.eye[2] - prev_rec.eye[2]).powi(2))
                .sqrt();
                let d_ln_tau = (rec.tau_px / prev_rec.tau_px.max(1e-4)).ln();
                let d_ln_gain_drop = (prev_rec.gain / rec.gain.max(1e-6)).ln();
                let prev_t = prev_sample.observed_tris.max(1) as f32;
                let cur_t = sample.observed_tris.max(1) as f32;
                let rel_dt = (cur_t - prev_t) / prev_t;

                let same_active_pages = prev_rec.active_page_mask == rec.active_page_mask
                    && prev_rec.active_page_hash == rec.active_page_hash;
                let max_plane_rot = (0..4)
                    .map(|p| {
                        let a = rec.side_planes[p];
                        let b = prev_rec.side_planes[p];
                        ((a[0] - b[0]).powi(2) + (a[1] - b[1]).powi(2) + (a[2] - b[2]).powi(2))
                            .sqrt()
                    })
                    .fold(0.0f32, f32::max);
                let pred_not_grown = rec.predicted_dag_tris <= prev_rec.predicted_dag_tris * 1.005;
                let envelope_not_tightened = rec.inv_d_far <= prev_rec.inv_d_far * 1.005 + 1e-7;

                // Strict bit-exact identical pose + projection scale: ANY translation (even 0.2 m,
                // `bt5 motion`), rotation, plane-offset shift, cutoff/near change, OR viewport
                // resolution/scale resize (`bt6 resize`) changes the geometric cut and MUST NEVER
                // mutate persistent freeze or geom-share state!
                let same_pose_exact = rec.eye == prev_rec.eye
                    && rec.origin == prev_rec.origin
                    && rec.side_planes == prev_rec.side_planes
                    && rec.cutoff_m == prev_rec.cutoff_m
                    && rec.near_m == prev_rec.near_m
                    && rec.lens_scale == prev_rec.lens_scale;

                if same_active_pages
                    && envelope_not_tightened
                    && d_ln_tau > 0.015
                    && d_ln_gain_drop > 0.015
                    && rel_dt > 0.02
                {
                    if same_pose_exact {
                        self.stats.coarsening_inversion_caught += 1;
                        self.coarsen_freeze_frames = 12;
                        let tau_hist_lo = TAU_HARD_MIN_PX.min(self.burden.tau_min_px);
                        let target = prev_rec.tau_px.clamp(tau_hist_lo, self.burden.tau_max_px);
                        self.inversion_target_tau = Some(match self.inversion_target_tau {
                            Some(existing) => existing.min(target),
                            None => target,
                        });
                    } else if d_eye < 25.0 && max_plane_rot <= 0.015 && pred_not_grown {
                        self.stats.coarsening_inversion_suspected += 1;
                    }
                }

                if let (Some(prev_ms), Some(cur_ms)) =
                    (prev_sample.observed_frame_ms, sample.observed_frame_ms)
                {
                    if prev_ms.is_finite()
                        && cur_ms.is_finite()
                        && prev_ms > 2.0
                        && same_pose_exact
                        && same_active_pages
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
        // ALWAYS bump generation on ANY temporal reset (revision change, frame-id rewind/repeat,
        // view change, or camera cut) so stale telemetry from before the reset can NEVER match!
        self.generation = self.generation.wrapping_add(1);
        self.pending = [None; 4];
        self.last_retired = None;
        self.last_observed_frame_id = None;
        self.last_dispatched_tau_px = None;
        self.coarsen_freeze_frames = 0;
        self.inversion_target_tau = None;
        self.positive_gain_streak = 0;
        self.low_gain_streak = 0;
        self.page_hyst.clear();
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
        let page_decisions = input
            .pages
            .iter()
            .map(|p| PageDecision {
                page_id: p.page_id,
                revision: p.revision,
                action: PageAction::StaticFallback,
                visible_leaf_tris: 0.0,
                static_baseline_tris: 0.0,
                predicted_cut_tris: 0.0,
                estimated_net_gain_ms: 0.0,
            })
            .collect();
        self.fallback_decision_with_pages(input, reason, estimate, page_decisions)
    }

    fn fallback_decision_with_pages(
        &self,
        input: &FrameInput,
        reason: FallbackReason,
        estimate: ViewGeometryEstimate,
        page_decisions: Vec<PageDecision>,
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
        let layer = if reason == FallbackReason::DisabledByEnv {
            ActiveLayer::Off
        } else {
            ActiveLayer::Fallback(reason)
        };
        FrameDecision {
            action: PolicyAction::FallbackOriginal(reason),
            layer,
            dispatched_generation: self.generation,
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
        // Always synchronize scene/page revisions BEFORE any early fallback returns
        // (e.g. empty page slice or invalid input on a newer revision must still purge
        // stale pending records so old telemetry can never write back!).
        let mut cur_page_revs: Vec<(usize, u64, u32, u32, u32)> = input
            .pages
            .iter()
            .map(|p| (p.page_id, p.revision, p.total_clusters, p.leaf_tris, p.root_tris))
            .collect();
        cur_page_revs.sort_unstable_by_key(|r| r.0);
        let duplicate_page_id = cur_page_revs.windows(2).any(|w| w[0].0 == w[1].0);
        let revision_changed = self
            .last_scene_revision
            .is_some_and(|r| r != input.scene_revision)
            || (self.last_scene_revision.is_some() && self.last_page_revs != cur_page_revs);
        if revision_changed {
            self.stats.revision_resets += 1;
            self.reset_temporal_state(false);
        }
        let had_prev_scene = self.last_scene_revision.is_some();
        self.last_scene_revision = Some(input.scene_revision);
        self.last_page_revs = cur_page_revs;

        // Explicit priority: fixed full-detail untouched control (`SKY261_B=g0/c0`, baseline_tau == 0)
        // ALWAYS takes precedence over B5 adaptive coarsening!
        if input.baseline_tau_px == 0.0 {
            self.stats.bypass_ineligible += 1;
            self.pending = [None; 4];
            return self.fallback_decision(
                input,
                FallbackReason::FullDetailControl,
                ViewGeometryEstimate::default(),
            );
        }
        if !input.eligibility.eligible() {
            self.stats.bypass_ineligible += 1;
            self.pending = [None; 4];
            return self.fallback_decision(
                input,
                FallbackReason::IneligibleContext,
                ViewGeometryEstimate::default(),
            );
        }
        if !matches!(input.lens.view_kind, ViewKind::Main | ViewKind::Mirror) {
            self.stats.bypass_ineligible += 1;
            self.pending = [None; 4];
            return self.fallback_decision(
                input,
                FallbackReason::UnsupportedViewKind,
                ViewGeometryEstimate::default(),
            );
        }
        if let Err(reason) = input.lens.validate() {
            self.stats.bypass_invalid_input += 1;
            self.pending = [None; 4];
            return self.fallback_decision(input, reason, ViewGeometryEstimate::default());
        }
        let vectors_finite = input.eye.iter().all(|v| v.is_finite())
            && input.origin.iter().all(|v| v.is_finite())
            && input
                .eye_local
                .is_none_or(|d| d.iter().all(|v| v.is_finite()))
            && input
                .side_planes
                .iter()
                .all(|p| p.iter().all(|v| v.is_finite()))
            && input.baseline_tau_px.is_finite()
            && input.baseline_tau_px >= 0.0;
        if !vectors_finite {
            self.stats.bypass_invalid_input += 1;
            self.pending = [None; 4];
            return self.fallback_decision(
                input,
                FallbackReason::InvalidCameraOrPlanes,
                ViewGeometryEstimate::default(),
            );
        }
        if input.pages.is_empty()
            || duplicate_page_id
            || !input.pages.iter().all(PageProfile::is_valid)
        {
            self.stats.bypass_invalid_input += 1;
            self.pending = [None; 4];
            return self.fallback_decision(
                input,
                FallbackReason::EmptyOrInvalidProfiles,
                ViewGeometryEstimate::default(),
            );
        }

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

        let discontinuous = !had_prev_scene
            || revision_changed
            || view_or_frame_discontinuous
            || camera_cut;

        if !revision_changed && (camera_cut || view_or_frame_discontinuous) {
            if camera_cut {
                self.stats.camera_cut_resets += 1;
            }
            self.reset_temporal_state(true);
        }

        self.last_view_id = Some(input.view_id);
        self.last_frame_id = Some(input.frame_id);
        self.last_eye = Some(input.eye);
        self.last_fov_y = Some(input.lens.fov_y_rad);

        if self.coarsen_freeze_frames > 0 {
            self.coarsen_freeze_frames -= 1;
        }

        let cutoff = if input.lens.visibility_cutoff_m.is_finite() {
            input.lens.visibility_cutoff_m
        } else {
            1.0e30
        };
        struct VisBucket<'a> {
            page_idx: usize,
            vis: f32,
            vis_upper: f32,
            dist_m: f32,
            d_par_min: f32,
            d_own_max: f32,
            bucket: &'a SpatialBucket,
        }
        struct ConsBucket {
            page_idx: usize,
            d_own_max: f32,
            max_cluster_error: f32,
        }
        let mut vis_buckets: Vec<VisBucket<'_>> = Vec::with_capacity(input.pages.len() * 8);
        let mut cons_buckets: Vec<ConsBucket> = Vec::with_capacity(input.pages.len() * 8);
        let mut page_vis_leaf = vec![0.0f32; input.pages.len()];
        let mut page_vis_root = vec![0.0f32; input.pages.len()];
        let mut page_static_tris = vec![0.0f32; input.pages.len()];
        let mut visible_far_max_m = input.lens.near_m;

        for (pi, page) in input.pages.iter().enumerate() {
            if !page.static_tiles.is_empty() {
                page_static_tris[pi] = exact_static_visible_tris(
                    &page.static_tiles,
                    input.eye,
                    input.origin,
                    input.eye_local,
                    &input.side_planes,
                    cutoff,
                );
            }
            for b in &page.buckets {
                // 1. Independent conservative visibility closure for hard far-error safety
                //    (catches large-radius outlier roots even when tight `vis == 0`!).
                if let Some(d_own_max) = bucket_conservative_reach(
                    b,
                    input.eye,
                    input.origin,
                    &input.side_planes,
                    cutoff,
                    input.lens.near_m,
                ) {
                    visible_far_max_m = visible_far_max_m.max(d_own_max);
                    cons_buckets.push(ConsBucket {
                        page_idx: pi,
                        d_own_max,
                        max_cluster_error: b.max_cluster_error,
                    });
                }
                // 2. Exact center-spread feedforward visibility + exact `f64` interval bounds.
                let (vis, vis_upper, dist_m, d_par_min, d_own_max, dist_far_m) = bucket_visibility(
                    b,
                    input.eye,
                    input.origin,
                    &input.side_planes,
                    cutoff,
                    input.lens.near_m,
                );
                if vis <= 1e-4 && vis_upper <= 0.0 {
                    continue;
                }
                let vl = vis * b.leaf_tris as f32;
                let vr = vis * b.root_tris as f32;
                page_vis_leaf[pi] += vl;
                page_vis_root[pi] += vr;
                if b.leaf_tris > 0 && (vis > 1e-4 || vis_upper > 0.0) {
                    visible_far_max_m = visible_far_max_m.max(dist_far_m.min(cutoff));
                }
                vis_buckets.push(VisBucket {
                    page_idx: pi,
                    vis,
                    vis_upper,
                    dist_m: dist_m.max(input.lens.near_m),
                    d_par_min,
                    d_own_max,
                    bucket: b,
                });
            }
        }

        let cal = self.calibration_ratio;
        let total_vis_leaf: f32 = page_vis_leaf.iter().sum::<f32>() * cal;
        let total_vis_root: f32 = page_vis_root.iter().sum::<f32>() * cal;
        // True conservative visible far extent (includes large-radius frustum-edge outliers!).
        let visible_horizon_m = visible_far_max_m;

        let scale = input.lens.scale();
        let stretch = input
            .lens
            .effective_stretch(self.burden.corner_stretch_weight);
        let upscale = input.lens.upscale_ratio();
        let far_budget_m = self.burden.effective_far_budget_m(input.lens.view_kind);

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

        let target_cap_m = (far_budget_m / (stretch * upscale)).max(0.05);
        let allow_horizon =
            !fault_coarse && !self.b6_horizon_excluded && self.mode.uses_horizon_envelope();
        let inv_d_far_for = |tau: f32| -> f32 {
            if !allow_horizon {
                return 0.0;
            }
            let gain = scale / tau.max(1e-4);
            1.0 / (target_cap_m * gain)
        };

        // In Layer A (linear, inv_d_far == 0), allow search lower bound to refine below tau_min
        // (down to TAU_HARD_MIN_PX = 0.15 px) when conservative far depth demands a finer safe
        // linear tau. Dynamic `tau_search_lo` is ONLY used for target search — historical `cur`
        // and slew-limited `final_tau` stay in static `[tau_hist_lo, tau_max]` so exiting a far
        // outlier NEVER causes a sudden upward clamp jump!
        let tau_min = self.burden.tau_min_px;
        let tau_max = self.burden.tau_max_px;
        let tau_hist_lo = TAU_HARD_MIN_PX.min(tau_min);
        let tau_search_lo = if !fault_coarse && !allow_horizon && visible_horizon_m > 1.0 {
            let safe_linear_tau = (target_cap_m * scale) / visible_horizon_m;
            if safe_linear_tau < tau_min {
                (safe_linear_tau * 0.98).clamp(tau_hist_lo, tau_min)
            } else {
                tau_min
            }
        } else {
            tau_min
        };

        // Reusable scratch buffers: ZERO heap allocations inside the 25-probe search loop!
        #[derive(Clone, Copy, PartialEq, Eq)]
        enum HystMode {
            Stateless,
            EnforceActive,
            TrackDuringFallback,
            EnforceReadOnly,
        }
        let edges = profile_bin_edges();
        let n_pages = input.pages.len();
        let mut scratch_cut = vec![0.0f32; n_pages];
        let mut scratch_cut_upper = vec![0.0f32; n_pages];
        let mut scratch_slope = vec![0.0f32; n_pages];
        let mut scratch_cons_err = vec![0.0f32; n_pages];
        let mut scratch_decisions: Vec<PageDecision> = Vec::with_capacity(n_pages);

        let mut eval_candidate = |tau: f32,
                                  hyst_mode: HystMode,
                                  page_hyst: &mut Vec<PageHyst>,
                                  out_decisions: &mut Vec<PageDecision>|
         -> (f32, f32, f32, f32, f32, f32, f32, bool) {
            let inv_d_far = inv_d_far_for(tau);
            let gain = scale / tau.max(1e-4);
            let env = Envelope {
                gain,
                inv_d_far,
                near_m: input.lens.near_m,
            };

            scratch_cut.fill(0.0);
            scratch_cut_upper.fill(0.0);
            scratch_slope.fill(0.0);
            scratch_cons_err.fill(0.0);
            for cb in &cons_buckets {
                // Exact upper bound on selectable world error for any cluster in this bucket.
                let bucket_worst = cb
                    .max_cluster_error
                    .min(env.allowed_world_error_m(cb.d_own_max));
                if bucket_worst > scratch_cons_err[cb.page_idx] {
                    scratch_cons_err[cb.page_idx] = bucket_worst;
                }
            }
            for vb in &vis_buckets {
                if vb.vis > 1e-4 {
                    let world_err = env.allowed_world_error_m(vb.dist_m);
                    let (t_b, d_t_d_ln_e) = eval_bucket_curve(vb.bucket, world_err);
                    scratch_cut[vb.page_idx] += vb.vis * t_b;
                    let damp = 1.0 / (1.0 + inv_d_far * vb.dist_m);
                    scratch_slope[vb.page_idx] += vb.vis * d_t_d_ln_e * damp;
                }
                if vb.vis_upper > 0.0 {
                    let e_max = env.allowed_world_error_m(vb.d_own_max) * (1.0 + 1e-4) + 1e-6;
                    let e_min = (env.allowed_world_error_m(vb.d_par_min) * (1.0 - 1e-4) - 1e-6)
                        .max(0.0);
                    let t_upper = eval_bucket_interval_upper(vb.bucket, &edges, e_min, e_max);
                    scratch_cut_upper[vb.page_idx] += vb.vis_upper * t_upper;
                }
            }

            out_decisions.clear();
            let mut active_pages_net_ms = 0.0f32;
            let mut active_cut_tris = 0.0f32;
            let mut dag_only_cut_tris = 0.0f32;
            let mut active_slope = 0.0f32;
            let mut any_dag_page = false;
            let mut any_page_far_capped = false;
            let mut max_active_dag_err_m = 0.0f32;

            for (pi, page) in input.pages.iter().enumerate() {
                let has_exact_static = !page.static_tiles.is_empty();
                // Exact Dev259 replaced workload (`in_view && near_enough`), UNSCALED by DAG `cal`.
                // When legacy callers omit `static_tiles`, fall back to bucket visible leaves.
                let orig_tris = if has_exact_static {
                    page_static_tris[pi]
                } else {
                    page_vis_leaf[pi] * cal
                };
                // DAG-side predicted workload calibrated by `cal` (>= 1.0) ONLY on the DAG side;
                // NOT clamped to `orig_tris` when `has_exact_static` so DAG > static is detected!
                let vc = if has_exact_static {
                    scratch_cut[pi] * cal
                } else {
                    (scratch_cut[pi] * cal).min(orig_tris)
                };
                // Exact inclusion-exclusion interval upper bound `A_B(e_max) - D_B(e_min)`
                // prevents cross-bucket / mixed-radius / frustum-edge under-prediction (`bt6 probe_mixed`).
                // Used consistently across admission, predicted_cut_tris, and telemetry calibration!
                let vc_upper = scratch_cut_upper[pi] * cal;
                let vc_eff = if has_exact_static { vc.max(vc_upper) } else { vc };
                let saved = orig_tris - vc_eff;
                let save_ms = self
                    .burden
                    .geom_savings_signed_ms(saved, self.effective_geom_share);
                let ovh_ms = self.burden.page_overhead_ms(page.total_clusters, vc_eff);
                let net_ms = save_ms - ovh_ms;

                // Hard conservative distant-completeness guard across ALL conservatively-visible
                // buckets of this page (including ULP-safe large-radius frustum-edge outliers).
                let page_far_err = scratch_cons_err[pi] * stretch * upscale;
                let far_safe = fault_coarse || page_far_err <= far_budget_m + 1e-4;
                if !far_safe {
                    any_page_far_capped = true;
                }

                let has_work = orig_tris > 0.0 || (!has_exact_static && page_vis_leaf[pi] > 0.0);
                let raw_use_dag = if fault_no_bypass {
                    has_work && far_safe
                } else {
                    has_work && far_safe && net_ms > 0.0 && saved > 256.0
                };

                let use_dag = if hyst_mode == HystMode::Stateless || fault_no_bypass {
                    raw_use_dag
                } else if hyst_mode == HystMode::EnforceReadOnly {
                    raw_use_dag
                        && page_hyst
                            .iter()
                            .find(|h| h.page_id == page.page_id)
                            .is_some_and(|h| h.in_dag)
                } else if discontinuous {
                    if let Some(h) = page_hyst.iter_mut().find(|h| h.page_id == page.page_id) {
                        h.in_dag = raw_use_dag;
                        h.reenter_streak = 0;
                    } else {
                        page_hyst.push(PageHyst {
                            page_id: page.page_id,
                            in_dag: raw_use_dag,
                            reenter_streak: 0,
                        });
                    }
                    raw_use_dag
                } else {
                    let h = if let Some(pos) =
                        page_hyst.iter().position(|h| h.page_id == page.page_id)
                    {
                        &mut page_hyst[pos]
                    } else {
                        page_hyst.push(PageHyst {
                            page_id: page.page_id,
                            in_dag: false,
                            reenter_streak: 0,
                        });
                        page_hyst.last_mut().unwrap()
                    };
                    let reenter_ok = raw_use_dag
                        && net_ms > 0.04
                        && (fault_coarse || page_far_err <= far_budget_m * 0.92);
                    match hyst_mode {
                        HystMode::TrackDuringFallback => {
                            // Track each page's independent 6-frame streak in parallel during
                            // whole-frame fallback without blocking candidate forecast (`raw_use_dag`).
                            if reenter_ok {
                                h.reenter_streak = h.reenter_streak.saturating_add(1).min(6);
                                h.in_dag = h.reenter_streak >= 6;
                            } else {
                                h.in_dag = false;
                                h.reenter_streak = 0;
                            }
                            raw_use_dag
                        }
                        HystMode::EnforceActive => {
                            if h.in_dag {
                                if !far_safe || !has_work || net_ms <= -0.01 || saved <= 128.0 {
                                    h.in_dag = false;
                                    h.reenter_streak = 0;
                                }
                            } else if reenter_ok {
                                h.reenter_streak = h.reenter_streak.saturating_add(1);
                                if h.reenter_streak >= 6 {
                                    h.in_dag = true;
                                    h.reenter_streak = 0;
                                }
                            } else {
                                h.reenter_streak = 0;
                            }
                            h.in_dag
                        }
                        HystMode::Stateless | HystMode::EnforceReadOnly => unreachable!(),
                    }
                };

                if use_dag {
                    any_dag_page = true;
                    active_pages_net_ms += net_ms;
                    active_cut_tris += vc_eff;
                    dag_only_cut_tris += vc_eff;
                    active_slope += scratch_slope[pi] * cal;
                    max_active_dag_err_m = max_active_dag_err_m.max(page_far_err);
                } else {
                    active_cut_tris += orig_tris;
                }
                out_decisions.push(PageDecision {
                    page_id: page.page_id,
                    revision: page.revision,
                    action: if use_dag {
                        PageAction::UseDag
                    } else {
                        PageAction::StaticFallback
                    },
                    visible_leaf_tris: orig_tris,
                    static_baseline_tris: orig_tris,
                    predicted_cut_tris: if use_dag { vc_eff } else { orig_tris },
                    estimated_net_gain_ms: net_ms,
                });
            }

            let frame_net_gain_ms = if any_dag_page {
                active_pages_net_ms - self.burden.fixed_overhead_ms
            } else {
                -self.burden.fixed_overhead_ms
            };

            let eff_px = tau * stretch * upscale;
            let excess_px = (eff_px - self.burden.tau_free_px).max(0.0);
            let vis_penalty_ms = if fault_coarse {
                0.0
            } else {
                self.burden.visual_penalty_ms_per_px2 * excess_px * excess_px
            };

            let far_excess = (max_active_dag_err_m - far_budget_m).max(0.0);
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
                dag_only_cut_tris,
                active_slope,
                inv_d_far,
                max_active_dag_err_m,
                any_page_far_capped,
            )
        };

        let ln_lo = tau_search_lo.ln();
        let ln_hi = tau_max.max(tau_search_lo).ln();
        let steps = 24usize;
        let mut best_ln = ln_lo;
        let mut best_u = f32::NEG_INFINITY;
        let mut grid_u = [0.0f32; 25];
        let mut grid_net = [0.0f32; 25];
        let mut grid_ln = [0.0f32; 25];
        let mut best_k = 0usize;
        let mut dummy_hyst = Vec::new();

        for k in 0..=steps {
            let frac = k as f32 / steps as f32;
            let x = ln_lo + (ln_hi - ln_lo) * frac;
            let tau = x.exp();
            let (u, net, _, _, _, _, _, _) =
                eval_candidate(tau, HystMode::Stateless, &mut dummy_hyst, &mut scratch_decisions);
            grid_u[k] = u;
            grid_net[k] = net;
            grid_ln[k] = x;
            if u > best_u {
                best_u = u;
                best_ln = x;
                best_k = k;
            }
        }
        if best_k > 0 && best_k < steps && ln_hi > ln_lo + 1e-6 {
            let (y_l, y_m, y_r) = (grid_u[best_k - 1], grid_u[best_k], grid_u[best_k + 1]);
            let denom = y_l - 2.0 * y_m + y_r;
            if denom < -1e-7 {
                let h = (ln_hi - ln_lo) / steps as f32;
                let shift = (0.5 * (y_l - y_r) / denom).clamp(-0.5, 0.5);
                let cand_ln = (grid_ln[best_k] + shift * h).clamp(ln_lo, ln_hi);
                let (u_c, _, _, _, _, _, _, _) = eval_candidate(
                    cand_ln.exp(),
                    HystMode::Stateless,
                    &mut dummy_hyst,
                    &mut scratch_decisions,
                );
                if u_c >= best_u {
                    best_ln = cand_ln;
                }
            }
        }

        let mut target_tau = best_ln.exp().clamp(tau_search_lo, tau_max);
        let (_, opt_net_ms, _, _, slope_at_opt, _, _, _) =
            eval_candidate(target_tau, HystMode::Stateless, &mut dummy_hyst, &mut scratch_decisions);
        let marginal_save_ms =
            self.burden
                .geom_savings_ms(-slope_at_opt, self.effective_geom_share);
        let reducible_total = (total_vis_leaf - total_vis_root).max(0.0);
        if !fault_coarse
            && total_vis_leaf > 1_000.0
            && (reducible_total / total_vis_leaf < 0.25 || marginal_save_ms < 0.05)
        {
            self.stats.root_floor_clamped += 1;
            if let Some(finest_k) = (0..=best_k).find(|&k| grid_net[k] >= opt_net_ms - 0.02) {
                target_tau = target_tau.min(grid_ln[finest_k].exp().clamp(tau_search_lo, tau_max));
            }
        }

        if let Some(inv_tau) = self.inversion_target_tau {
            target_tau = target_tau.min(inv_tau);
        }

        let final_tau = if discontinuous {
            self.inversion_target_tau = None;
            target_tau
        } else {
            // Static [tau_hist_lo, tau_max] clamp relative to `warmup_tau_px` (which equals
            // `last_dispatched_tau_px` on consecutive active frames and is NEVER overwritten by
            // `observe_retired` or clamped up to dynamic `tau_search_lo`).
            let cur = self.warmup_tau_px.clamp(tau_hist_lo, tau_max);
            let mut d_ln = (target_tau / cur).ln();
            if self.coarsen_freeze_frames > 0 && d_ln > 0.0 {
                d_ln = 0.0;
            }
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
                (cur * clamped.exp()).clamp(tau_hist_lo, tau_max)
            }
        };
        if self
            .inversion_target_tau
            .is_some_and(|inv_tau| final_tau <= inv_tau + 1e-4)
        {
            self.inversion_target_tau = None;
        }

        // While whole-frame `in_burden_fallback` is active, advance each page's own 6-frame
        // `PageHyst.reenter_streak` in parallel while keeping candidate forecast history-free.
        // On continuous exit from whole-frame fallback, ONLY pages that individually reached
        // `reenter_streak >= 6` are admitted (`bt7 staggered`), preventing 1-frame blips on a
        // newly-visible page that peeked in on the exact frame whole-frame fallback exited!
        let was_in_fallback = self.in_burden_fallback;
        let mut page_hyst = std::mem::take(&mut self.page_hyst);
        let mut page_decisions = Vec::with_capacity(n_pages);
        let (
            mut utility_ms,
            mut net_gain_ms,
            mut pred_cut_tris,
            mut pred_dag_only_tris,
            _,
            inv_d_far,
            mut horizon_err_m,
            mut far_cap_triggered,
        ) = eval_candidate(
            final_tau,
            if was_in_fallback {
                HystMode::TrackDuringFallback
            } else {
                HystMode::EnforceActive
            },
            &mut page_hyst,
            &mut page_decisions,
        );
        let any_dag_page = page_decisions.iter().any(|p| p.action == PageAction::UseDag);

        let page_fallbacks_cand = page_decisions
            .iter()
            .filter(|p| p.action == PageAction::StaticFallback)
            .count() as u64;

        // Schmitt-trigger burden-inversion hysteresis:
        // - Exit immediately if `!any_dag_page` or `net_gain_ms <= 0.0` (never allow DAG > static!).
        // - Inside thin positive buffer `0.0 < net_gain_ms <= activation_margin_ms`, require 3
        //   consecutive sub-margin frames before dropping the whole frame to fallback.
        // - Re-enter from `in_burden_fallback` only after 6 consecutive frames exceeding
        //   `activation_margin_ms + 0.05` AND only admitting pages whose individual per-page
        //   `reenter_streak` also reached 6 (`bt7 staggered`).
        let mut should_fallback = false;
        if !fault_no_bypass {
            let reenter_margin = self.burden.activation_margin_ms + 0.05;
            should_fallback = if self.in_burden_fallback {
                if discontinuous {
                    if any_dag_page && net_gain_ms > self.burden.activation_margin_ms {
                        self.in_burden_fallback = false;
                        self.positive_gain_streak = 0;
                        self.low_gain_streak = 0;
                        false
                    } else {
                        true
                    }
                } else if any_dag_page && net_gain_ms > reenter_margin {
                    self.positive_gain_streak = self.positive_gain_streak.saturating_add(1);
                    if self.positive_gain_streak >= 6 {
                        // Filter actual dispatched pages through per-page `h.in_dag` (streak >= 6)!
                        let (
                            u_f,
                            net_f,
                            cut_f,
                            dag_f,
                            _,
                            _,
                            hor_f,
                            far_f,
                        ) = eval_candidate(
                            final_tau,
                            HystMode::EnforceReadOnly,
                            &mut page_hyst,
                            &mut scratch_decisions,
                        );
                        let any_f = scratch_decisions
                            .iter()
                            .any(|p| p.action == PageAction::UseDag);
                        if any_f && net_f > reenter_margin {
                            utility_ms = u_f;
                            net_gain_ms = net_f;
                            pred_cut_tris = cut_f;
                            pred_dag_only_tris = dag_f;
                            horizon_err_m = hor_f;
                            far_cap_triggered = far_f;
                            std::mem::swap(&mut page_decisions, &mut scratch_decisions);
                            for h in &mut page_hyst {
                                if h.in_dag {
                                    h.reenter_streak = 0;
                                }
                            }
                            self.in_burden_fallback = false;
                            self.positive_gain_streak = 0;
                            self.low_gain_streak = 0;
                            false
                        } else {
                            // Keep streak armed at 5 until eligible pages individually hit 6!
                            self.positive_gain_streak = 5;
                            true
                        }
                    } else {
                        true
                    }
                } else {
                    self.positive_gain_streak = 0;
                    true
                }
            } else if !any_dag_page || net_gain_ms <= 0.0 {
                self.in_burden_fallback = true;
                self.positive_gain_streak = 0;
                self.low_gain_streak = 0;
                true
            } else if net_gain_ms <= self.burden.activation_margin_ms {
                if discontinuous {
                    self.in_burden_fallback = true;
                    self.positive_gain_streak = 0;
                    self.low_gain_streak = 0;
                    true
                } else {
                    self.low_gain_streak = self.low_gain_streak.saturating_add(1);
                    if self.low_gain_streak >= 3 {
                        self.in_burden_fallback = true;
                        self.positive_gain_streak = 0;
                        self.low_gain_streak = 0;
                        true
                    } else {
                        false
                    }
                }
            } else {
                self.low_gain_streak = 0;
                false
            };
        }

        if far_cap_triggered {
            self.stats.far_cap_active += 1;
        }
        if inv_d_far > 0.0 {
            self.stats.horizon_envelope_active += 1;
        }
        self.stats.page_static_fallbacks += page_fallbacks_cand;

        let gain = scale / final_tau.max(1e-4);
        let env = Envelope {
            gain,
            inv_d_far,
            near_m: input.lens.near_m,
        };

        let mut total_static_tris = 0.0f32;
        for pd in &page_decisions {
            total_static_tris += pd.static_baseline_tris;
        }

        if should_fallback {
            self.stats.bypass_burden_inversion += 1;
            // Advance warmup state ONLY (`last_dispatched_tau_px` stays untouched!).
            self.warmup_tau_px = final_tau;
            self.current_inv_d_far = inv_d_far;
            // When dropping from active -> whole-frame fallback, reset per-page `in_dag` & streak
            // so previously active pages must re-earn 6 clean frames; while STAYING in fallback,
            // PRESERVE per-page streaks (`bt7 staggered`)!
            if !was_in_fallback {
                for h in &mut page_hyst {
                    h.in_dag = false;
                    h.reenter_streak = 0;
                }
            }
            self.page_hyst = page_hyst;
            // Separate actual chosen fallback workload from rejected candidate forecast AND
            // keep `page_decisions` strictly aligned (`sum(predicted_cut_tris) == estimate`)!
            let mut fb_tiers = TierBreakdown::default();
            for pd in &mut page_decisions {
                pd.action = PageAction::StaticFallback;
                pd.predicted_cut_tris = pd.static_baseline_tris;
                let t = pd.static_baseline_tris.max(0.0).round() as u32;
                fb_tiers.record(0.0, 1.0, t, input.lens.near_m);
            }
            let estimate = ViewGeometryEstimate {
                visible_leaf_tris: total_vis_leaf,
                visible_root_tris: total_vis_root,
                predicted_cut_tris: total_static_tris,
                candidate_cut_tris: pred_cut_tris,
                visible_horizon_m,
                max_horizon_world_err_m: 0.0,
                estimated_net_gain_ms: net_gain_ms,
                estimated_utility_ms: utility_ms,
                calibration_ratio: self.calibration_ratio,
                effective_geom_share: self.effective_geom_share,
                predicted_tiers: fb_tiers,
            };
            return self.fallback_decision_with_pages(
                input,
                FallbackReason::BurdenInversion,
                estimate,
                page_decisions,
            );
        }

        self.page_hyst = page_hyst;

        // Compute predicted error-tier breakdown strictly aligned with final `page_decisions`:
        // - `StaticFallback` pages record their exact `static_baseline_tris` ONCE into L0.
        // - `UseDag` pages accumulate bucket-level DAG error tiers; zero-leaf parent buckets
        //   (`leaf_tris == 0`) NEVER misclassify as `L0` (`0.0 m`) (`bt7 tiers`).
        let mut predicted_tiers = TierBreakdown::default();
        for pd in &page_decisions {
            if pd.action == PageAction::StaticFallback {
                let t = pd.static_baseline_tris.max(0.0).round() as u32;
                predicted_tiers.record(0.0, 1.0, t, input.lens.near_m);
            }
        }
        for vb in &vis_buckets {
            let pi = vb.page_idx;
            if page_decisions[pi].action != PageAction::UseDag {
                continue;
            }
            let use_upper = !input.pages[pi].static_tiles.is_empty()
                && scratch_cut_upper[pi] >= scratch_cut[pi];
            let (t_raw, world_err, vis_w) = if use_upper {
                if vb.vis_upper <= 0.0 {
                    continue;
                }
                let e_max = env.allowed_world_error_m(vb.d_own_max) * (1.0 + 1e-4) + 1e-6;
                let e_min =
                    (env.allowed_world_error_m(vb.d_par_min) * (1.0 - 1e-4) - 1e-6).max(0.0);
                let t_u = eval_bucket_interval_upper(vb.bucket, &edges, e_min, e_max);
                (vb.vis_upper * t_u, env.allowed_world_error_m(vb.d_own_max), vb.vis_upper)
            } else {
                if vb.vis <= 1e-4 {
                    continue;
                }
                let w_err = env.allowed_world_error_m(vb.dist_m);
                let (t_b, _) = eval_bucket_curve(vb.bucket, w_err);
                (vb.vis * t_b, w_err, vb.vis)
            };
            let t_root = (vis_w * vb.bucket.root_tris as f32 * cal).round() as u32;
            let t_tot = (t_raw * cal).round() as u32;
            let eff_err = if !vb.bucket.has_nonzero_err {
                0.0
            } else if vb.bucket.leaf_tris > 0 && world_err < vb.bucket.min_nonzero_err {
                0.0
            } else if vb.bucket.leaf_tris > 0
                && t_tot >= (vis_w * vb.bucket.leaf_tris as f32 * cal * 0.98) as u32
                && world_err <= vb.bucket.min_nonzero_err * 1.05
            {
                0.0
            } else {
                world_err.min(vb.bucket.max_cluster_error)
            };
            predicted_tiers.record(eff_err, 1.0, t_tot, vb.dist_m);
            predicted_tiers.root_tris += u64::from(t_root.min(t_tot));
        }

        let estimate = ViewGeometryEstimate {
            visible_leaf_tris: total_vis_leaf,
            visible_root_tris: total_vis_root,
            predicted_cut_tris: pred_cut_tris,
            candidate_cut_tris: pred_cut_tris,
            visible_horizon_m,
            max_horizon_world_err_m: horizon_err_m,
            estimated_net_gain_ms: net_gain_ms,
            estimated_utility_ms: utility_ms,
            calibration_ratio: self.calibration_ratio,
            effective_geom_share: self.effective_geom_share,
            predicted_tiers,
        };

        self.warmup_tau_px = final_tau;
        self.last_dispatched_tau_px = Some(final_tau);
        self.current_inv_d_far = inv_d_far;
        self.stats.active_frames += 1;

        let (active_page_mask, active_page_hash) = active_page_signature(&page_decisions);
        self.pending[self.pending_head] = Some(PendingRecord {
            generation: self.generation,
            frame_id: input.frame_id,
            scene_revision: input.scene_revision,
            tau_px: final_tau,
            gain,
            lens_scale: scale,
            inv_d_far,
            active_page_mask,
            active_page_hash,
            predicted_dag_tris: pred_dag_only_tris / cal.max(1e-3),
            eye: input.eye,
            origin: input.origin,
            side_planes: input.side_planes,
            cutoff_m: cutoff,
            near_m: input.lens.near_m,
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
        let layer = if inv_d_far > 0.0 {
            ActiveLayer::LayerBHorizon
        } else {
            ActiveLayer::LayerALinear
        };

        FrameDecision {
            action: PolicyAction::UseAdaptiveDag,
            layer,
            dispatched_generation: self.generation,
            tau_px: final_tau,
            inv_d_far,
            gain,
            cut,
            estimate,
            page_decisions,
        }
    }
}

/// Topological exact-once verifier for any DAG cut predicate.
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
        let ty = (fov_y_rad * 0.5).tan();
        let tx = ty * aspect;
        let norm = |x: f32, y: f32, z: f32| {
            let l = (x * x + y * y + z * z).sqrt();
            [x / l, y / l, z / l, 0.0]
        };
        [
            norm(1.0, 0.0, tx),
            norm(-1.0, 0.0, tx),
            norm(0.0, 1.0, ty),
            norm(0.0, -1.0, ty),
        ]
    }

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

    #[test]
    fn vp_rows_extract_exact_lens_and_reject_skew_or_degenerate() {
        let fov = 43.0f32.to_radians();
        let aspect = 2560.0 / 1440.0;
        let near = 0.55f32;
        let cot_y = 1.0 / (fov * 0.5).tan();
        let cot_x = cot_y / aspect;
        // Centered right-handed infinite reversed-Z rows (looking along -Z rotated around Y by theta):
        let (s, c) = 0.6f32.sin_cos();
        let row0 = [cot_x * c, 0.0, cot_x * s, 0.0];
        let row1 = [0.0, cot_y, 0.0, 0.0];
        let row2 = [0.0, 0.0, 0.0, near];
        let row3 = [s, 0.0, -c, 0.0];
        for scale in [0.25f32, 1.0, 17.5] {
            let m = |r: [f32; 4]| [r[0] * scale, r[1] * scale, r[2] * scale, r[3] * scale];
            let lens = ProjectionLens::from_infinite_reverse_z_rows(
                m(row0),
                m(row1),
                m(row2),
                m(row3),
                1440,
                15_000.0,
                ViewKind::Main,
            )
            .unwrap();
            assert!((lens.fov_y_rad - fov).abs() < 1e-5);
            assert!((lens.width_px - 2560.0).abs() < 1e-2);
            assert!((lens.near_m - near).abs() < 1e-6);
            assert!((lens.scale() - 0.5 * cot_y * 1440.0).abs() < 1e-2);
        }

        // Skewed / off-axis projection (row0 += 0.1 * row3) MUST be rejected!
        let skewed = [
            row0[0] + 0.1 * row3[0],
            row0[1] + 0.1 * row3[1],
            row0[2] + 0.1 * row3[2],
            row0[3],
        ];
        assert!(ProjectionLens::from_infinite_reverse_z_rows(
            skewed,
            row1,
            row2,
            row3,
            1440,
            15_000.0,
            ViewKind::Main,
        )
        .is_err());

        // Non-infinite-reverse-Z matrix (row2.xyz != 0) rejected cleanly.
        assert!(ProjectionLens::from_infinite_reverse_z_rows(
            row0,
            row1,
            [0.0, 0.0, -1.0, near],
            row3,
            1440,
            15_000.0,
            ViewKind::Main,
        )
        .is_err());
    }

    #[test]
    fn eligibility_priority_and_universal_derivative_checks() {
        let lens = standard_lens();
        let planes = forward_planes(lens.fov_y_rad, lens.width_px / lens.height_in_px);
        let (cs, _, _) = synthetic_dag_chain([0.0, 0.0, 1400.0], 1_200, 128, true);
        let pages = vec![PageProfile::from_clusters(1, 1, &cs)];
        let base_inp = FrameInput {
            frame_id: 1,
            view_id: 0,
            scene_revision: 1,
            eligibility: FrameEligibility::mac_dev_arc07_flight(),
            lens,
            eye: [0.0, 200.0, 0.0],
            origin: [0.0, 200.0, 0.0],
            eye_local: Some([0.0, 0.0, 0.0]),
            side_planes: planes,
            baseline_tau_px: 1.0,
            pages: &pages,
        };

        // Explicit priority: fixed full-detail control (baseline_tau_px == 0) overrides B5!
        let mut c0 = GainController::new(ControlMode::AdaptiveHorizon, BurdenModel::gpu_dev_prior());
        let mut full_inp = base_inp.clone();
        full_inp.baseline_tau_px = 0.0;
        let d0 = c0.plan_frame(&full_inp);
        assert_eq!(d0.action, PolicyAction::FallbackOriginal(FallbackReason::FullDetailControl));
        assert_eq!(d0.tau_px, 0.0);
        assert_eq!(d0.inv_d_far, 0.0);

        // Actual assertions for Shadow, Ray, non-Arc07, preview_drag, non-macOS, Map, Economy!
        for vk in [ViewKind::Shadow, ViewKind::Ray] {
            let mut ctrl = GainController::new(ControlMode::AdaptiveHorizon, BurdenModel::gpu_dev_prior());
            let mut inp = base_inp.clone();
            inp.lens.view_kind = vk;
            assert_eq!(
                ctrl.plan_frame(&inp).action,
                PolicyAction::FallbackOriginal(FallbackReason::UnsupportedViewKind)
            );
        }
        for elig in [
            FrameEligibility { is_arc07: false, ..FrameEligibility::mac_dev_arc07_flight() },
            FrameEligibility { is_preview_drag: true, ..FrameEligibility::mac_dev_arc07_flight() },
            FrameEligibility { is_map_view: true, ..FrameEligibility::mac_dev_arc07_flight() },
            FrameEligibility { is_economy_mode: true, ..FrameEligibility::mac_dev_arc07_flight() },
            FrameEligibility { is_macos_dev: false, ..FrameEligibility::mac_dev_arc07_flight() },
        ] {
            let mut ctrl = GainController::new(ControlMode::AdaptiveHorizon, BurdenModel::gpu_dev_prior());
            let mut inp = base_inp.clone();
            inp.eligibility = elig;
            assert_eq!(
                ctrl.plan_frame(&inp).action,
                PolicyAction::FallbackOriginal(FallbackReason::IneligibleContext)
            );
        }

        // Verify analytical d(ln e)/d(ln tau) == 1/(1 + lambda*d) under universal lambda = tau/(E_cap*S)!
        let s = lens.scale();
        let e_cap = 1.73f32;
        let eval_e = |tau: f32, d: f32| {
            let g = s / tau;
            let lam = 1.0 / (e_cap * g);
            d / (g * (1.0 + lam * d))
        };
        for &d in &[500.0f32, 1800.0, 4500.0, 10_000.0] {
            let tau = 1.3f32;
            let eps = 1e-3f32;
            let num = (eval_e(tau * eps.exp(), d).ln() - eval_e(tau * (-eps).exp(), d).ln()) / (2.0 * eps);
            let lam = tau / (e_cap * s);
            let ana = 1.0 / (1.0 + lam * d);
            assert!((num - ana).abs() < 2e-3, "d={d} num={num} ana={ana}");
        }
    }

    #[test]
    fn horizon_predicate_matches_wgsl_semantics_and_handles_edge_values() {
        // Exact mirror of B4/compute.wgsl `accepts`:
        let wgsl_accepts = |s: [f32; 4], e: f32, cut: &CutParams| -> bool {
            if e == 0.0 {
                return true;
            }
            if e >= 1e29 || cut.eye[3] > 1e29 {
                return false;
            }
            let dx = s[0] - cut.eye[0];
            let dy = s[1] - cut.eye[1];
            let dz = s[2] - cut.eye[2];
            let away = ((dx * dx + dy * dy + dz * dz).sqrt() - s[3]).max(cut.origin[3]);
            let lam = cut.extra[1];
            let eff = if lam > 0.0 {
                away / (1.0 + away * lam)
            } else {
                away
            };
            e * cut.eye[3] <= eff
        };

        let c = ClusterRecord {
            bounds: [0.0, 0.0, 4000.0, 20.0],
            own: [0.0, 0.0, 4000.0, 20.0],
            parent: [0.0, 0.0, 4000.0, 60.0],
            error: 1.2,
            parent_error: 3.0,
            first: 0,
            count: 64,
        };
        let planes = forward_planes(43.0f32.to_radians(), 16.0 / 9.0);
        for &gain in &[500.0f32, 1200.0, 1828.0, 1.0e30] {
            for &lam in &[0.0f32, 1e-4, 4e-4, -0.5, f32::NAN] {
                let cut = CutParams {
                    side: planes,
                    eye: [0.0, 0.0, 0.0, gain],
                    origin: [0.0, 0.0, 0.0, 0.55],
                    extra: [1.0e30, lam, 0.0, 0.0],
                };
                let cpu_res = takes_cut(&c, &cut);
                let wgsl_res = cluster_visible(&c.bounds, &cut)
                    && wgsl_accepts(c.own, c.error, &cut)
                    && !wgsl_accepts(c.parent, c.parent_error, &cut);
                assert_eq!(cpu_res, wgsl_res, "gain={gain} lam={lam}");
            }
        }
    }

    #[test]
    fn counterexample_non_monotone_far_step_and_verifiable_layer_logging() {
        let lens = standard_lens();
        let planes = forward_planes(lens.fov_y_rad, lens.width_px / lens.height_in_px);
        let (near_c, _, _) = synthetic_dag_chain([0.0, 0.0, 1200.0], 2_400, 128, true);
        let (far_c, _, _) = synthetic_dag_chain([0.0, 0.0, 4500.0], 1_200, 128, true);
        let (p3_c, _, _) = synthetic_dag_chain([0.0, 0.0, 1500.0], 140, 128, false);
        let pages = vec![
            PageProfile::from_clusters(1, 1, &near_c),
            PageProfile::from_clusters(2, 1, &far_c),
            PageProfile::from_clusters(3, 1, &p3_c),
        ];

        let mut c_lin = GainController::new(ControlMode::AdaptiveLinear, BurdenModel::gpu_dev_prior());
        let mut c_hor = GainController::new(ControlMode::AdaptiveHorizon, BurdenModel::gpu_dev_prior());
        let inp = FrameInput {
            frame_id: 0,
            view_id: 0,
            scene_revision: 1,
            eligibility: FrameEligibility::mac_dev_arc07_flight(),
            lens,
            eye: [0.0, 200.0, 0.0],
            origin: [0.0, 200.0, 0.0],
            eye_local: Some([0.0, 0.0, 0.0]),
            side_planes: planes,
            baseline_tau_px: 1.0,
            pages: &pages,
        };
        let d_lin = c_lin.plan_frame(&inp);
        let d_hor = c_hor.plan_frame(&inp);
        assert_eq!(d_lin.layer, ActiveLayer::LayerALinear);
        assert_eq!(d_hor.layer, ActiveLayer::LayerBHorizon);
        assert!(d_hor.inv_d_far > 0.0);
        assert_eq!(d_lin.inv_d_far, 0.0);
        assert_eq!(d_hor.page_decisions[2].action, PageAction::StaticFallback);

        let log_lin = d_lin.format_log_line(0, c_lin.mode, ExecutionPath::GpuCompute, false, &[0], &[], None);
        let log_hor = d_hor.format_log_line(0, c_hor.mode, ExecutionPath::GpuCompute, false, &[0], &[], None);
        assert!(log_lin.contains("layer=A-linear"));
        assert_eq!(d_lin.page_decisions[2].action, PageAction::StaticFallback);
        assert!(log_hor.contains("layer=B-horizon") && log_hor.contains("dag_pages=[1, 2]") && log_hor.contains("fallback_pages=[3]"));
        assert!(log_hor.contains("pred_tiers=[L0:"));

        // Verify explicit B6 linear morph <-> Horizon mutual exclusion!
        let downgraded = c_hor.enforce_b6_mutex(true);
        assert!(downgraded);
        assert_eq!(c_hor.mode, ControlMode::AdaptiveLinear);
        assert_eq!(c_hor.stats.b6_mutex_downgrades, 1);
        let d_after_mutex = c_hor.plan_frame(&inp);
        assert_eq!(d_after_mutex.inv_d_far, 0.0);
        assert_eq!(d_after_mutex.layer, ActiveLayer::LayerALinear);
        let log_mutex = d_after_mutex.format_log_line(
            1,
            c_hor.mode,
            ExecutionPath::GpuCompute,
            c_hor.b6_horizon_excluded,
            &[0],
            &[],
            None,
        );
        assert!(log_mutex.contains("b6_mutex=1") && log_mutex.contains("layer=A-linear"));
    }
}
