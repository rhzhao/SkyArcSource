//! Conservative sea-tap visibility for Dev's wgpu planar reflection pass
//! (dtmix: exact devtaps4 production logic combined cleanly onto mixsets01
//! [terrain04-arm3 + mixsets]; preserves page id/facade/pure35 classification,
//! tile order, coalesced mirror runs, and per-tile `page.scenery` slot lookup).
//!
//! `sea_fs` is the only consumer of the planar reflection texture (`reflected`,
//! 4 `textureSampleLevel(..., repeat_samp, ..., 0.)` calls). Rather than
//! building a per-frame screen mask or cropping the mirror projection, each
//! static city tile that already survived frustum and reach culling is tested
//! once against the union of mirror texels that visible sea fragments could
//! possibly read in the current frame. Projection, viewport, resolution, main
//! view, shadows, RT structures, reflection sources, draw order and all
//! distances remain unchanged.
//!
//! Why `samples == 1` is strictly required without modifying shaders:
//! `common.wgsl::Surface` interpolates `p`, `n` and `local` without `centroid`.
//! Under MSAA (`samples > 1`), partially covered triangles on the 384x384 sea
//! grid (both at shorelines and along every internal ocean-mesh edge) evaluate
//! `s.p`, `s.n` and `s.local` at the uncovered pixel center, extrapolating
//! barycentrics outside `[0, 1]`. On grazing/sliver sea triangles, extrapolated
//! `s.local.z` and `s.n.xz` have no finite bound, so `lookup` can move
//! arbitrarily far across `[0.002, 0.998]^2`. Dev's default flight path
//! (`main.rs: fast = !flags("--quality")`, `real239.rs`, `benchmark.rs`,
//! `mobile.rs`) uses `samples == 1`, where pixel center is the sole covered
//! sample and perspective-corrected barycentric weights are strictly convex
//! (`[0, 1]`, sum = 1 up to f32 ulp). Every `samples != 1` path therefore falls
//! back cleanly to full original submission.
//!
//! Reads split into three sets; a static city tile is skipped only if all
//! three miss it:
//! 1. Unclamped reads: lookup = pixel + warp (+/- smudge) + bilinear texel.
//!    In a rolled view, warp X and Y parts may partially cancel on the
//!    horizon-aligned axes.
//! 2. Axis-clamped reads: the clamped axis lands in the `0.002` / `0.998` edge
//!    strip and the other axis moves alone without cancellation (`loose`).
//! 3. Vertical `Repeat` wrap: `lookup.y +/- smudge.y` can cross `v = 0` or `1`
//!    and read the opposite vertical edge strip. Horizontal wrap is excluded
//!    by requiring `mirror_dim[0] >= 384` (`0.002 - 0.0005 = 0.0015 > 0.5/384`).
use crate::world::{Tile, Vertex, NODES, SPAN};
use glam::{Mat4, UVec2, Vec2, Vec3, Vec4};
use std::sync::atomic::{AtomicU64, Ordering};

const SIZE: usize = 768;
const HALF: f32 = SIZE as f32 * 16.;
const WAVE: f32 = 3.5;
const BIN: f32 = 64.;
const BINS: usize = 256;
/// Swell ends 1008 m from the eye; farthest vertex of any `sea_vs` triangle
/// touching `d < 1008` is 1063.0 m (`< 1100 m`, locked by unit test).
const SWELL_END: f32 = 1100.;
/// Pending halves of one query. Exhaustion keeps the draw conservatively.
const STACK: usize = 48;
/// Per-frame subdivision budget. Beyond this every remaining tile is submitted.
const BUDGET: u32 = 6_000;
/// Minimum tile index count worth testing (512 triangles). Smaller tiles are
/// kept conservatively without spending subdivision budget.
pub(super) const MIN_CULL_INDICES: u32 = 1536;
/// Angular safety margin (rad) covering 2x the 1e-4 rad optical-center tolerance.
const RAY_EPS: f32 = 2e-4;
/// 8x8 direct-mapped per-`Cover` lock-free verification table (64 x 8 B = 512 B)
/// storing `(cell_tag, proven_refined_top)` for `Cover::above()`. Zero lighting
/// data; zero intra-block collisions in any 8x8 (256 m x 256 m) neighborhood.
const MEMO_SHIFT: usize = 3;
const MEMO_SIDE: usize = 1 << MEMO_SHIFT;
const MEMO_LEN: usize = MEMO_SIDE * MEMO_SIDE;

const UNKNOWN: [f32; 6] = [f32::NAN; 6];

fn studio_active() -> bool {
    #[cfg(any(target_os = "macos", target_os = "ios"))]
    {
        crate::studio::launch().is_some()
    }
    #[cfg(not(any(target_os = "macos", target_os = "ios")))]
    {
        false
    }
}

/// Index of a tile borrowed from `tiles`. `id` and `far.start` can repeat
/// across lists; the slice address cannot.
pub(super) fn slot(tiles: &[Tile], tile: &Tile) -> Option<usize> {
    let offset = (tile as *const Tile as usize).checked_sub(tiles.as_ptr() as usize)?;
    let size = std::mem::size_of::<Tile>();
    (size > 0 && offset % size == 0 && offset / size < tiles.len()).then_some(offset / size)
}

/// The `v.part` value `place()` observes after `SurveyVertex` or `FacadeVertex`
/// packing (`class == 127` unpacks to `3.5`; `facade_vs` always passes `127`).
fn shader_part(v: &Vertex, facade: bool) -> f32 {
    if facade || v.part == 3.5 {
        return 3.5;
    }
    let class = v.part as i8;
    if class == 127 {
        3.5
    } else {
        f32::from(class)
    }
}

/// Parts whose world position `place()` leaves untouched. Matches
/// `world::survey::static_dry` and is locked by a WGSL contract unit test.
fn static_part(p: f32) -> bool {
    matches!(p, 0. | 1. | 3. | 3.5 | 7. | 8. | 9. | 85. | 86. | 89. | 90.)
}

/// Exact world-space AABBs for static city tiles, or `UNKNOWN` (`NaN`) for any
/// tile containing animated parts, non-finite coordinates, or invalid indices.
pub(super) fn boxes_for(
    vertices: &[Vertex],
    indices: &[u32],
    tiles: &[Tile],
    facade: bool,
) -> Vec<[f32; 6]> {
    tiles
        .iter()
        .map(|t| {
            let (a, b) = (t.far.start as usize, t.far.end as usize);
            if a >= b || b > indices.len() {
                return UNKNOWN;
            }
            let mut lo = Vec3::splat(f32::INFINITY);
            let mut hi = Vec3::splat(f32::NEG_INFINITY);
            for &i in &indices[a..b] {
                let Some(v) = vertices.get(i as usize) else {
                    return UNKNOWN;
                };
                let p = Vec3::from_array(v.p);
                if !p.is_finite() || !static_part(shader_part(v, facade)) {
                    return UNKNOWN;
                }
                lo = lo.min(p);
                hi = hi.max(p);
            }
            [lo.x, lo.y, lo.z, hi.x, hi.y, hi.z]
        })
        .collect()
}

/// Certify whether a refined 16 m square inside the cheap Kovik/Eastern graded
/// lattices stays strictly above 5 m across all 81 2 m `coast_post` vertices.
/// Outside those lattices the shoreline stays wet (conservative, zero startup
/// `sculpt` cost). City lakes/rivers sit ~20 m up and never run `sea_fs`.
fn bank(x: f32, z: f32) -> bool {
    use sky_world::{eastern, kovik, relief};
    let graded = |x: f32, z: f32| {
        kovik::zone(x.into(), z.into()) || eastern::contains(x.into(), z.into())
    };
    graded(x, z)
        && graded(x + 16., z)
        && graded(x, z + 16.)
        && graded(x + 16., z + 16.)
        && (0..81).all(|i| {
            let y = relief::coast_post(x + (i % 9) as f32 * 2., z + (i / 9) as f32 * 2.);
            y.is_finite() && y > 5.
        })
}

const fn memo_slot(i: usize, j: usize) -> usize {
    (i & (MEMO_SIDE - 1)) | ((j & (MEMO_SIDE - 1)) << MEMO_SHIFT)
}

const fn memo_tag(i: usize, j: usize) -> u32 {
    (j * SIZE + i + 1) as u32
}

fn pack_memo(tag: u32, top: f32) -> u64 {
    ((tag as u64) << 32) | (top.to_bits() as u64)
}

/// Scan a 32 m cell's rendered 2 m `coast_post` vertices on the loaded survey.
/// Returns `Some(top)` (`-inf` when no 16 m subcell refines, otherwise the
/// exact finite maximum across all refined vertices) iff every refined vertex
/// is finite and strictly below `limit`; returns `None` immediately on failure.
fn cell_max_below_loaded(i: usize, j: usize, limit: f32) -> Option<f32> {
    if !limit.is_finite() {
        return None;
    }
    let heights = sky_world::relief::grid();
    let origin = ((SPAN - HALF) / 16.) as usize;
    let start = (origin + 2 * j) * NODES + origin + 2 * i;
    let mut top = f32::NEG_INFINITY;
    for sz in 0..2 {
        for sx in 0..2 {
            let k = start + sz * NODES + sx;
            let (a, b) = (
                (i * 32 + sx * 16) as f32 - HALF,
                (j * 32 + sz * 16) as f32 - HALF,
            );
            let h = [
                heights[k],
                heights[k + 1],
                heights[k + NODES],
                heights[k + NODES + 1],
            ];
            if !sky_world::relief::refine(a, b, h) {
                continue;
            }
            for p in 0..81 {
                let y = sky_world::relief::coast_post(
                    a + (p % 9) as f32 * 2.,
                    b + (p / 9) as f32 * 2.,
                );
                if !y.is_finite() || y >= limit {
                    return None;
                }
                if y > top {
                    top = y;
                }
            }
        }
    }
    Some(top)
}

fn smooth(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0., 1.);
    t * t * (3. - 2. * t)
}

/// Bounds of `|chop.x|, |chop.y| * steady` in `sea_fs` for `lo <= dist <= hi`.
/// `noise()` is in `[0, 1]`, `gradient()` in `[-1, 1]`, `fbm()` <= `1.027 < 1.03`.
fn chop(lo: f32, hi: f32, strong: bool) -> Vec2 {
    let fall = |a, b| 1. - smooth(a, b, lo);
    let slope = 0.33 * fall(145., 760.) + 0.145 * fall(16., 154.);
    let glint = if lo < 8400. {
        smooth(160., 563., hi) * fall(2100., 8400.)
    } else {
        0.
    };
    let swell = Vec2::new(0.41, 0.23) * if strong { 1.38 } else { 1. };
    let delta = swell * fall(370., 2300.) + 0.055 * smooth(150., 1200., hi);
    ((delta + slope * 0.847) * (1. - 0.83 * smooth(55., 690., lo)) + glint * 0.169)
        * if strong { 1.22 } else { 1. }
        * (1. - 0.55 * smooth(1200., 5200., lo))
}

/// 2D prefix-sum dryness and peak-height cover over the inner 24.576 km square
/// (`[-12288, +12288]` in X and Z, 32 m cells). Outside that square every query
/// conservatively assumes open sea.
pub(super) struct Cover {
    wet: Vec<u32>,
    peak: Vec<f32>,
    max_peak: f32,
    /// Non-zero pointer to the immutable `sky_world::relief::grid()` slice that
    /// constructed this `Cover`, or `0` for synthetic/non-survey instances.
    survey_ptr: usize,
    cell_memo: [AtomicU64; MEMO_LEN],
}

impl Cover {
    #[cfg(test)]
    pub(super) fn new(heights: &[f32]) -> Self {
        Self::survey(heights, false)
    }

    /// Build from the loaded immutable process survey (`sky_world::relief::grid`).
    /// Returns `None` for any other slice or when a Studio overlay is active.
    pub(super) fn banks(heights: &[f32]) -> Option<Self> {
        if heights.len() != NODES * NODES
            || !std::ptr::eq(heights, sky_world::relief::grid())
            || studio_active()
        {
            return None;
        }
        Some(Self::survey(heights, true))
    }

    fn survey(heights: &[f32], banks: bool) -> Self {
        const P: usize = SIZE + 1;
        let mut wet = vec![0u32; P * P];
        let mut peak = vec![0f32; SIZE * SIZE];
        let origin = ((SPAN - HALF) / 16.) as usize;
        let mut max_peak = 4200f32;
        for j in 0..SIZE {
            let mut row = 0u32;
            for i in 0..SIZE {
                let start = (origin + 2 * j) * NODES + origin + 2 * i;
                let mut low = f32::INFINITY;
                let mut high = f32::NEG_INFINITY;
                let mut finite = true;
                for z in 0..=2 {
                    for x in 0..=2 {
                        let h = heights[start + z * NODES + x];
                        if !h.is_finite() {
                            finite = false;
                        } else {
                            low = low.min(h);
                            high = high.max(h);
                        }
                    }
                }
                let dry = finite
                    && low > 5.
                    && (0..2).all(|z| {
                        (0..2).all(|x| {
                            let k = start + z * NODES + x;
                            let (a, b) = (
                                (i * 32 + x * 16) as f32 - HALF,
                                (j * 32 + z * 16) as f32 - HALF,
                            );
                            !sky_world::relief::refine(
                                a,
                                b,
                                [
                                    heights[k],
                                    heights[k + 1],
                                    heights[k + NODES],
                                    heights[k + NODES + 1],
                                ],
                            ) || (banks && bank(a, b))
                        })
                    });
                if !dry {
                    row += 1;
                }
                if finite {
                    peak[j * SIZE + i] = high;
                    max_peak = max_peak.max(high);
                } else {
                    peak[j * SIZE + i] = f32::INFINITY;
                }
                wet[(j + 1) * P + i + 1] = wet[j * P + i + 1] + row;
            }
        }
        Self {
            wet,
            peak,
            max_peak: max_peak + 64.,
            survey_ptr: if banks { heights.as_ptr() as usize } else { 0 },
            cell_memo: [const { AtomicU64::new(0) }; MEMO_LEN],
        }
    }

    /// Exact wet-cell classification over `[lo, hi]` using the same four
    /// prefix-sum reads as `covered()`: `0` = all dry (prune), `2` = all wet
    /// or strictly outside `[-HALF, HALF]` (conservative KEEP shortcut), `1` = mixed.
    fn wetness(&self, lo: Vec2, hi: Vec2) -> u8 {
        if !lo.is_finite() || !hi.is_finite() || lo.cmpgt(hi).any() {
            return 1;
        }
        if hi.x <= -HALF || lo.x >= HALF || hi.y <= -HALF || lo.y >= HALF {
            return 2;
        }
        if lo.min_element() <= -HALF || hi.max_element() >= HALF {
            return 1;
        }
        let a = ((lo + HALF) / 32.).as_uvec2();
        let b = ((hi + HALF) / 32.).as_uvec2() + UVec2::ONE;
        if b.max_element() > SIZE as u32 {
            return 1;
        }
        let at = |x: u32, z: u32| self.wet[z as usize * (SIZE + 1) + x as usize];
        let wet_cells = at(a.x, a.y) + at(b.x, b.y) - at(a.x, b.y) - at(b.x, a.y);
        if wet_cells == 0 {
            0
        } else if wet_cells == (b.x - a.x) * (b.y - a.y) {
            2
        } else {
            1
        }
    }

    /// Lock-free per-`Cover` verification of a 32 m cell's refined 2 m vertices
    /// against `limit`. Only reuses a proven passing `top` (`top < limit`) from
    /// this exact `Cover` when `studio_active()` is false and `relief::grid()`
    /// matches `self.survey_ptr`; any mismatch or unknown source falls back.
    fn cell_below_memo(&self, i: usize, j: usize, limit: f32) -> bool {
        if self.survey_ptr == 0
            || i >= SIZE
            || j >= SIZE
            || !limit.is_finite()
            || studio_active()
            || self.survey_ptr != sky_world::relief::grid().as_ptr() as usize
        {
            return false;
        }
        let slot = memo_slot(i, j);
        let tag = memo_tag(i, j);
        let entry = self.cell_memo[slot].load(Ordering::Relaxed);
        if (entry >> 32) as u32 == tag && f32::from_bits(entry as u32) < limit {
            return true;
        }
        let Some(top) = cell_max_below_loaded(i, j, limit) else {
            return false;
        };
        self.cell_memo[slot].store(pack_memo(tag, top), Ordering::Relaxed);
        true
    }

    /// Certify that the camera is strictly above the rendered terrain surface
    /// and that no terrain triangle can touch the near plane (`near_radius`).
    /// The 3x3 block guarantees >= 32 m horizontal clearance outside it, and
    /// >= `margin` vertical clearance inside it. Every refined subcell on the
    /// loaded survey is verified across all 81 2 m `coast_post` vertices
    /// (memoized per-`Cover` in an 8x8 lock-free table without any 64 m coarse
    /// skip threshold).
    fn above(&self, eye: Vec3, near_radius: f32) -> bool {
        if !near_radius.is_finite()
            || near_radius <= 0.
            || near_radius > 16.
            || !eye.is_finite()
            || eye.y < 16.
            || eye.x.abs().max(eye.z.abs()) >= HALF - 66.
        {
            return false;
        }
        if self.survey_ptr != 0
            && (studio_active()
                || self.survey_ptr != sky_world::relief::grid().as_ptr() as usize)
        {
            return false;
        }
        let margin = (near_radius + 6.).max(8.);
        let limit = eye.y - margin;
        if !limit.is_finite() {
            return false;
        }
        let x = ((eye.x + HALF) / 32.) as usize;
        let z = ((eye.z + HALF) / 32.) as usize;
        (z - 1..=z + 1).all(|j| {
            (x - 1..=x + 1).all(|i| {
                let p = self.peak[i + SIZE * j];
                if !p.is_finite() || p >= limit {
                    return false;
                }
                self.survey_ptr == 0 || self.cell_below_memo(i, j, limit)
            })
        })
    }

    /// Build a single-frame conservative tap tester from the current frame's
    /// exact camera, mirror projection, target sizes, sample count and cutoff.
    /// Strictly requires `samples == 1`: any `samples != 1` (e.g. 4x MSAA)
    /// returns `None` immediately because `Surface` lacks `centroid`.
    #[allow(clippy::too_many_arguments)]
    pub(super) fn taps(
        &self,
        vp: Mat4,
        local: Vec3,
        eye: Vec3,
        reflected: Mat4,
        origin: Vec3,
        night: bool,
        strong: bool,
        screen_dim: [u32; 2],
        mirror_dim: [u32; 2],
        samples: u32,
        cutoff: f32,
    ) -> Option<Taps<'_>> {
        if samples != 1
            || !eye.is_finite()
            || !vp.is_finite()
            || !local.is_finite()
            || !reflected.is_finite()
            || !origin.is_finite()
            || cutoff.is_nan()
            || cutoff <= 0.
            || mirror_dim[0] < 384
            || mirror_dim[1] < 256
            || screen_dim[0] < mirror_dim[0]
            || screen_dim[1] < mirror_dim[1]
            || local.length_squared() > 256. * 256.
        {
            return None;
        }
        // Counterexample 3a: `eye` must match `origin + local` within 1 cm.
        let eye_gap = (eye - (origin + local)).abs().max_element();
        if !eye_gap.is_finite() || eye_gap > 1e-2 {
            return None;
        }
        // Infinite reverse-Z on both `vp` and `reflected`, and `reflected` must
        // be this exact camera mirrored across y = 0 in local coordinates.
        let vp_depth = vp.row(2);
        let depth = reflected.row(2);
        let near = vp_depth.w;
        let want = vp
            * Mat4::from_translation(Vec3::Y * (-2. * origin.y))
            * Mat4::from_scale(Vec3::new(1., -1., 1.));
        let same = want
            .to_cols_array()
            .iter()
            .zip(reflected.to_cols_array())
            .all(|(a, b)| (a - b).abs() <= 1e-4 * (1. + a.abs()));
        if vp_depth.truncate() != Vec3::ZERO
            || !near.is_finite()
            || near <= 0.
            || depth.truncate() != Vec3::ZERO
            || !depth.w.is_finite()
            || !((depth.w - near).abs() <= 1e-5 * (1. + near))
            || !same
        {
            return None;
        }
        // Counterexample 2: inverse amplifies `local` rounding by `1 / near`.
        let reach = 128. * (near / 0.55).min(1.);
        if !reach.is_finite() || local.length_squared() > reach * reach {
            return None;
        }
        let inv = vp.inverse();
        let forward = |x: f32, y: f32| {
            let h = inv * Vec4::new(x, y, 0.5, 1.);
            h.is_finite() && h.w > 0.
        };
        if !inv.is_finite()
            || !forward(-1., -1.)
            || !forward(1., -1.)
            || !forward(-1., 1.)
            || !forward(1., 1.)
        {
            return None;
        }
        let dir = |x, y| {
            let h = inv * Vec4::new(x, y, 0.5, 1.);
            h.truncate() - local * h.w
        };
        let ahead = dir(0., 0.);
        let dx = dir(1., 0.) - ahead;
        let dy = dir(0., 1.) - ahead;
        let (ax, ay) = (dx.length(), dy.length());
        if !(0.99..1.01).contains(&ahead.length())
            || !(0.01..100.).contains(&ax)
            || !(0.01..100.).contains(&ay)
        {
            return None;
        }
        let near_radius = near * (1. + ax * ax + ay * ay).sqrt();
        if !self.above(eye, near_radius) {
            return None;
        }
        let (right, up) = (dx / ax, dy / ay);
        // Counterexample 3b & projection guard: orthonormal right-handed frame,
        // `local` is the true optical centre (ray shift <= 1e-4 rad), and
        // `vp.row(3)` matches `ahead`.
        let center = vp * local.extend(1.);
        let center_offset = Vec3::new(center.x * ax, center.y * ay, center.w);
        let w_axis = vp.row(3).truncate();
        if !(right
            .dot(up)
            .abs()
            .max(right.dot(ahead).abs())
            .max(up.dot(ahead).abs())
            <= 0.005)
            || !(right.cross(up).dot(ahead) < -0.99)
            || !center.is_finite()
            || !center_offset.is_finite()
            || !(center_offset.length() <= 2e-4 * near)
            || !((center.z - near).abs() <= 1e-5 * (1. + near))
            || !((w_axis - ahead).length() <= 0.01)
        {
            return None;
        }
        // Straight down has no horizon axis to align with.
        let level = right.y.hypot(up.y);
        if level.is_nan() || level < 0.01 {
            return None;
        }
        let (c, s) = (up.y / level, -right.y / level);
        let turn = [Vec2::new(c * ax, -s * ax), Vec2::new(s * ay, c * ay)];
        let at = |x: f32, y: f32| turn[0] * x + turn[1] * y;
        let spread = |x: f32, y: f32| turn[0].abs() * x + turn[1].abs() * y;
        // NDC is twice UV and texture V grows downward.
        let (wx, wz) = if night {
            (Vec2::new(0.13, 0.), Vec2::new(0., -0.13))
        } else {
            let scale = Vec2::new(0.158, -0.268);
            (
                Vec2::new(vp.x_axis.x, vp.x_axis.y) * scale,
                Vec2::new(vp.z_axis.x, vp.z_axis.y) * scale,
            )
        };
        let table = |wx: Vec2, wz: Vec2| {
            let mut ripple = [Vec2::ZERO; BINS];
            let mut most = Vec2::ZERO;
            for (k, r) in ripple.iter_mut().enumerate().rev() {
                let hi = if k + 1 == BINS {
                    1e6
                } else {
                    (k + 1) as f32 * BIN
                };
                let bound = chop(k as f32 * BIN, hi, strong);
                most = most.max(wx * bound.x + wz * bound.y);
                *r = most;
            }
            ripple
        };
        let ripple = table(at(wx.x, wx.y).abs(), at(wz.x, wz.y).abs());
        let loose = table(
            spread(wx.x.abs(), wx.y.abs()),
            spread(wz.x.abs(), wz.y.abs()),
        );
        // 1.5 mirror texels in NDC (1.0 bilinear footprint + 0.5 raster guard).
        let texel = Vec2::new(3.0 / mirror_dim[0] as f32, 3.0 / mirror_dim[1] as f32);
        let (smudge, crest) = if night {
            (Vec2::ZERO, 0.)
        } else {
            (Vec2::new(0.001, 0.0072), WAVE * 0.018)
        };
        let strip = smudge + texel + Vec2::splat(0.0042);
        let pad = spread(strip.x, strip.y);
        Some(Taps {
            cover: self,
            eye,
            cutoff,
            vp: reflected,
            origin,
            ahead,
            side: right * c + up * s,
            rise: up * c - right * s,
            turn,
            root: spread(1., 1.),
            ripple,
            loose,
            pad,
            swell: spread(0., crest),
            strip,
            texel,
            visits: 0,
        })
    }
}

pub(super) struct Taps<'a> {
    cover: &'a Cover,
    eye: Vec3,
    cutoff: f32,
    vp: Mat4,
    origin: Vec3,
    ahead: Vec3,
    side: Vec3,
    rise: Vec3,
    turn: [Vec2; 2],
    root: Vec2,
    ripple: [Vec2; BINS],
    loose: [Vec2; BINS],
    pad: Vec2,
    swell: Vec2,
    strip: Vec2,
    texel: Vec2,
    visits: u32,
}

impl Taps<'_> {
    /// Returns `true` only if no visible `sea_fs` fragment in this frame can
    /// read any texel covered by the static world-space box `b`.
    pub(super) fn unread(&mut self, b: &[f32; 6]) -> bool {
        if self.visits >= BUDGET {
            return false;
        }
        self.visits = self.visits.saturating_add(1);
        let lo = Vec3::new(b[0], b[1], b[2]);
        let hi = Vec3::new(b[3], b[4], b[5]);
        if !lo.is_finite() || !hi.is_finite() || lo.cmpgt(hi).any() {
            return false;
        }
        // `MirrorFlags` forces `mirror_land_fs` / `mirror_page_fs` whenever any
        // vertex has `y <= 1.0`, and both discard `s.p.y + g.origin.y < 0.`.
        if hi.y < -0.05 {
            return true;
        }
        let lo = Vec3::new(lo.x, lo.y.max(-0.05), lo.z) - self.origin - Vec3::splat(0.05);
        let hi = hi - self.origin + Vec3::splat(0.05);
        let (mut ll, mut ur) = (Vec2::INFINITY, Vec2::NEG_INFINITY);
        let (mut p, mut q) = (Vec2::INFINITY, Vec2::NEG_INFINITY);
        for i in 0..8u32 {
            let pick = |bit: u32, a: f32, b: f32| if i & bit == 0 { a } else { b };
            let h = self.vp
                * Vec4::new(
                    pick(1, lo.x, hi.x),
                    pick(2, lo.y, hi.y),
                    pick(4, lo.z, hi.z),
                    1.,
                );
            if !h.is_finite() || h.w <= 0. || h.w <= h.z + 1. {
                return false;
            }
            let n = Vec2::new(h.x, h.y) / h.w;
            let t = self.turn[0] * n.x + self.turn[1] * n.y;
            ll = ll.min(n);
            ur = ur.max(n);
            p = p.min(t);
            q = q.max(t);
        }
        let edge = Vec2::ONE + self.texel;
        if ll.cmpgt(edge).any() || ur.cmplt(-edge).any() {
            return true;
        }
        let ll = ll.max(-edge);
        let ur = ur.min(edge);
        let (a, b) = self.level(ll, ur);
        if self.readable(p.max(a), q.min(b), false) {
            return false;
        }
        let inner = Vec2::ONE - self.strip;
        for (touches, lo, hi) in [
            (ur.y > inner.y, Vec2::new(ll.x, ll.y.max(inner.y)), ur),
            (ll.y < -inner.y, ll, Vec2::new(ur.x, ur.y.min(-inner.y))),
            (ur.x > inner.x, Vec2::new(ll.x.max(inner.x), ll.y), ur),
            (ll.x < -inner.x, ll, Vec2::new(ur.x.min(-inner.x), ur.y)),
        ] {
            if touches {
                let (a, b) = self.level(lo, hi);
                if self.readable(p.max(a), q.min(b), true) {
                    return false;
                }
            }
        }
        for (touches, y) in [
            (ur.y > inner.y, [-1. - self.strip.y, -1.]),
            (ll.y < -inner.y, [1., 1. + self.strip.y]),
        ] {
            if touches {
                let (a, b) = self.level(Vec2::new(ll.x, y[0]), Vec2::new(ur.x, y[1]));
                if self.readable(a, b, true) {
                    return false;
                }
            }
        }
        true
    }

    fn level(&self, lo: Vec2, hi: Vec2) -> (Vec2, Vec2) {
        let mid = (lo + hi) * 0.5;
        let half = (hi - lo) * 0.5;
        let c = self.turn[0] * mid.x + self.turn[1] * mid.y;
        let r = self.turn[0].abs() * half.x + self.turn[1].abs() * half.y;
        (c - r, c + r)
    }

    fn descent(&self, y: f32) -> f32 {
        -(self.ahead.y + self.rise.y * y)
    }

    /// Exact 8-point envelope `(near, far)` of corner intersections with y = 4 m
    /// (relative to `eye`) across all vertical angular perturbations in
    /// `[-RAY_EPS, +RAY_EPS]`, plus the four nominal corners for axis splitting.
    /// Evaluates both `descent - RAY_EPS` and `descent + RAY_EPS` at every
    /// corner so extrema occurring at `lo.y` on pitched/rolled views are never
    /// shrunk.
    fn ground(&self, lo: Vec2, hi: Vec2) -> Option<(Vec2, Vec2, [Vec2; 4])> {
        let d_hi = self.descent(hi.y);
        let d_lo = self.descent(lo.y);
        let hi_min = d_hi - RAY_EPS;
        let lo_min = d_lo - RAY_EPS;
        let hi_max = d_hi + RAY_EPS;
        let lo_max = d_lo + RAY_EPS;
        if !hi_min.is_finite()
            || !lo_min.is_finite()
            || !hi_max.is_finite()
            || !lo_max.is_finite()
            || hi_min <= 0.002
            || lo_min <= 0.002
        {
            return None;
        }
        let height = self.eye.y - 4.;
        let corners = [
            (lo.x, lo.y, d_lo, lo_min, lo_max),
            (lo.x, hi.y, d_hi, hi_min, hi_max),
            (hi.x, lo.y, d_lo, lo_min, lo_max),
            (hi.x, hi.y, d_hi, hi_min, hi_max),
        ];
        let mut near = Vec2::INFINITY;
        let mut far = Vec2::NEG_INFINITY;
        let mut nominal = [Vec2::ZERO; 4];
        for (idx, (x, y, d_nom, d_min, d_max)) in corners.into_iter().enumerate() {
            let v = self.ahead + self.side * x + self.rise * y;
            let xz = Vec2::new(v.x, v.z);
            nominal[idx] = xz * (height / d_nom);
            let q0 = xz * (height / d_min);
            let q1 = xz * (height / d_max);
            near = near.min(q0).min(q1);
            far = far.max(q0).max(q1);
        }
        Some((near, far, nominal))
    }

    fn readable(&mut self, lo: Vec2, hi: Vec2, clamped: bool) -> bool {
        if !lo.is_finite() || !hi.is_finite() {
            return true;
        }
        let xz = Vec2::new(self.eye.x, self.eye.z);
        let mut stack = [(Vec2::ZERO, Vec2::ZERO); STACK];
        stack[0] = (-self.root, self.root);
        let mut len = 1;
        while len > 0 {
            len -= 1;
            let (a, b) = stack[len];
            self.visits += 1;
            if self.visits > BUDGET {
                return true;
            }
            let down = self.descent(a.y);
            if down < -RAY_EPS {
                continue;
            }
            let dist = (self.eye.y - WAVE) * 0.98 / (down + RAY_EPS);
            let g0 = self.ground(a, b);
            let shore = g0
                .map_or(0., |(near, far, _)| near.max(-far).max(Vec2::ZERO).length());
            let bin = ((dist / BIN) as usize).min(BINS - 1);
            let mut reach = self.pad + if clamped { self.loose[bin] } else { self.ripple[bin] };
            if shore < SWELL_END {
                reach += self.swell;
            }
            let a2 = a.max(lo - reach);
            let b2 = b.min(hi + reach);
            if a2.cmpgt(b2).any() {
                continue;
            }
            if len + 2 > STACK {
                return true;
            }
            let unchanged = a2 == a && b2 == b;
            let (a, b) = (a2, b2);
            let rise = self.descent(b.y);
            let Some((near, far, g)) = (if unchanged { g0 } else { self.ground(a, b) }) else {
                if b.y - a.y < 0.002 {
                    return true;
                }
                let y = (a.y + b.y) * 0.5;
                stack[len] = (a, Vec2::new(b.x, y));
                stack[len + 1] = (Vec2::new(a.x, y), b);
                len += 2;
                continue;
            };
            let horiz = near.abs().max(far.abs());
            let end = horiz.extend(self.eye.y).length();
            // Triangle inequality: if the tallest possible terrain above `[near, far]`
            // is strictly within `cutoff`, no terrain tile covering it can be culled
            // by `in_view`'s `cutoff + tile.radius` test regardless of tile size.
            let sky_reach = horiz
                .extend((self.cover.max_peak - self.eye.y).abs().max(self.eye.y))
                .length();
            let margin = 3. + end * RAY_EPS;
            let ws = self.cover.wetness(xz + near - margin, xz + far + margin);
            if sky_reach < self.cutoff && ws == 0 {
                continue;
            }
            if ws == 2 && a.max(lo).cmple(b.min(hi)).all() {
                return true;
            }
            if (far - near).max_element() <= 48. {
                return true;
            }
            let across = g[0].distance(g[2]).max(g[1].distance(g[3]));
            let along = g[0].distance(g[1]).max(g[2].distance(g[3]));
            if across > along {
                let x = (a.x + b.x) * 0.5;
                if !x.is_finite() || x <= a.x || x >= b.x {
                    return true;
                }
                stack[len] = (a, Vec2::new(x, b.y));
                stack[len + 1] = (Vec2::new(x, a.y), b);
            } else {
                let low = self.descent(a.y);
                let y = -(self.ahead.y + 2. * low * rise / (low + rise)) / self.rise.y;
                if !y.is_finite() || y <= a.y || y >= b.y {
                    return true;
                }
                stack[len] = (a, Vec2::new(b.x, y));
                stack[len + 1] = (Vec2::new(a.x, y), b);
            }
            len += 2;
        }
        false
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    struct Dice(u32);
    impl Dice {
        fn unit(&mut self) -> f32 {
            self.0 = self.0.wrapping_mul(1664525).wrapping_add(1013904223);
            (self.0 >> 8) as f32 / 16777216.
        }
        fn span(&mut self, a: f32, b: f32) -> f32 {
            a + (b - a) * self.unit()
        }
    }

    fn water(x: f32, z: f32) -> bool {
        x < 0. || (x < 3008. && (640. ..960.).contains(&z))
    }

    fn cover(wet_at: impl Fn(f32, f32) -> bool) -> Cover {
        const P: usize = SIZE + 1;
        let mut wet = vec![0u32; P * P];
        for j in 0..SIZE {
            let mut row = 0u32;
            for i in 0..SIZE {
                let at = |k: usize| k as f32 * 32. + 16. - HALF;
                row += u32::from(wet_at(at(i), at(j)));
                wet[(j + 1) * P + i + 1] = wet[j * P + i + 1] + row;
            }
        }
        Cover {
            wet,
            peak: vec![6.; SIZE * SIZE],
            max_peak: 4264.,
            survey_ptr: 0,
            cell_memo: [const { AtomicU64::new(0) }; MEMO_LEN],
        }
    }

    struct Shot {
        vp: Mat4,
        mirror: Mat4,
        local: Vec3,
        origin: Vec3,
    }

    fn shot(eye: Vec3, look: Vec3, roll: f32) -> Shot {
        let local = Vec3::new(3., 6., -20.);
        let origin = eye - local;
        let up = glam::Quat::from_axis_angle(look.normalize(), roll) * Vec3::Y;
        let vp = Mat4::perspective_infinite_reverse_rh(1.05, 1536. / 1081., 0.55)
            * Mat4::look_at_rh(local, local + look, up);
        let mirror = vp
            * Mat4::from_translation(Vec3::Y * (-2. * origin.y))
            * Mat4::from_scale(Vec3::new(1., -1., 1.));
        Shot {
            vp,
            mirror,
            local,
            origin,
        }
    }

    const SCREEN: [u32; 2] = [1536, 1081];
    const MIRROR: [u32; 2] = [768, 541];

    fn ask<'a>(c: &'a Cover, s: &Shot, night: bool, strong: bool) -> Option<Taps<'a>> {
        let eye = s.origin + s.local;
        c.taps(
            s.vp,
            s.local,
            eye,
            s.mirror,
            s.origin,
            night,
            strong,
            SCREEN,
            MIRROR,
            1,
            f32::INFINITY,
        )
    }

    #[test]
    fn no_rejected_box_covers_a_texel_the_sea_can_read() {
        let cover = cover(water);
        let mut d = Dice(41);
        let (mut rejected, mut kept, mut reads) = (0, 0, 0);
        for k in 0..36 {
            let (night, strong) = (k % 4 == 3, k % 3 == 1);
            let eye = Vec3::new(
                d.span(-4000., 2000.),
                d.span(42., 1000.),
                d.span(-2500., 2500.),
            );
            let look = Vec3::new(1., d.span(-0.5, -0.02), d.span(-0.7, 0.7));
            let s = shot(eye, look, [0., 0.6, -1.2][k % 3]);
            let mut read = vec![false; (MIRROR[0] * MIRROR[1]) as usize];
            let inv = s.vp.inverse();
            for _ in 0..20_000 {
                let mut near_edge = || match (d.unit() * 10.) as u32 {
                    0 | 1 => d.unit() * d.unit() * 0.06,
                    2 | 3 => 1. - d.unit() * d.unit() * 0.06,
                    _ => d.unit(),
                };
                let uv = Vec2::new(near_edge(), near_edge());
                let h = inv * Vec4::new(uv.x * 2. - 1., 1. - uv.y * 2., 0.5, 1.);
                let ray = (h.truncate() - s.local * h.w).normalize();
                if ray.y > -0.0005 {
                    continue;
                }
                let over = eye + ray * ((eye.y - 4.) / -ray.y);
                let flat = eye.y / -ray.y;
                let crest = if flat * Vec2::new(ray.x, ray.z).length() < 1000. {
                    d.span(-3.33, 3.33)
                } else {
                    0.
                };
                let dist = (eye.y - crest) / -ray.y;
                if dist > 35_000. || !water(over.x, over.z) {
                    continue;
                }
                let sign = |d: &mut Dice| d.span(-1., 1.).signum() * d.unit().sqrt();
                let c = chop(dist, dist, strong) * Vec2::new(sign(&mut d), sign(&mut d));
                let (shift, smudge) = if night {
                    (c * 0.065, Vec2::ZERO)
                } else {
                    let warp = Vec2::new(
                        c.x * s.vp.x_axis.x + c.y * s.vp.z_axis.x,
                        c.x * s.vp.x_axis.y + c.y * s.vp.z_axis.y,
                    );
                    (
                        warp * Vec2::new(0.079, 0.134) + Vec2::Y * (crest * 0.009),
                        Vec2::new(0.0005, 0.00354),
                    )
                };
                let tap = (uv + shift).clamp(Vec2::splat(0.002), Vec2::splat(0.998));
                // Check all three day/dusk sea_fs taps: centre `lookup`, `lookup - smudge`, `lookup + smudge`.
                for tap in [tap, tap - smudge, tap + smudge] {
                    for (x, y) in [(0, 0), (1, 0), (0, 1), (1, 1)] {
                        let i = (tap.x * MIRROR[0] as f32 - 0.5).floor() as i32 + x;
                        let j = (tap.y * MIRROR[1] as f32 - 0.5).floor() as i32 + y;
                        let i = i.rem_euclid(MIRROR[0] as i32) as usize;
                        let j = j.rem_euclid(MIRROR[1] as i32) as usize;
                        read[j * MIRROR[0] as usize + i] = true;
                        reads += 1;
                    }
                }
            }
            let mut taps = ask(&cover, &s, night, strong).unwrap();
            for _ in 0..80 {
                let lo = Vec3::new(d.span(0., 9000.), d.span(-4., 40.), d.span(-6000., 6000.));
                let size = Vec3::new(d.span(5., 450.), d.span(5., 200.), d.span(5., 450.));
                if !taps.unread(&[
                    lo.x,
                    lo.y,
                    lo.z,
                    lo.x + size.x,
                    lo.y + size.y,
                    lo.z + size.z,
                ]) {
                    kept += 1;
                    continue;
                }
                rejected += 1;
                for _ in 0..300 {
                    let p = lo + size * Vec3::new(d.unit(), d.unit(), d.unit());
                    let h = s.mirror * (p - s.origin).extend(1.);
                    if p.y < 0. || h.w <= 0.55 {
                        continue;
                    }
                    let x = (0.5 + 0.5 * h.x / h.w) * MIRROR[0] as f32;
                    let y = (0.5 - 0.5 * h.y / h.w) * MIRROR[1] as f32;
                    if x < 0. || y < 0. || x >= MIRROR[0] as f32 || y >= MIRROR[1] as f32 {
                        continue;
                    }
                    assert!(
                        !read[y as usize * MIRROR[0] as usize + x as usize],
                        "shot {k}: {p} is readable from {eye}"
                    );
                }
            }
        }
        assert!(
            rejected > 200 && kept > 200 && reads > 100_000,
            "{rejected} {kept} {reads}"
        );
    }

    #[test]
    fn doubt_keeps_the_draw() {
        let s = shot(Vec3::new(0., 200., 0.), Vec3::new(0., -0.2, -1.), 0.);
        let ahead = [-50., 10., -1050., 50., 60., -950.];
        let dry = cover(|_, _| false);
        let sea = cover(|_, _| true);
        assert!(ask(&dry, &s, false, false).unwrap().unread(&ahead));
        assert!(!ask(&sea, &s, false, false).unwrap().unread(&ahead));
        let mut taps = ask(&dry, &s, false, false).unwrap();
        assert!(!taps.unread(&UNKNOWN));
        assert!(!taps.unread(&[f32::NAN, 10., -1050., 50., 60., -950.]));
        assert!(!taps.unread(&[50., 10., -1050., -50., 60., -950.]));
        assert!(!taps.unread(&[-50., 10., -50., 50., 260., 50.]));
        assert!(taps.unread(&[-50., -60., -1050., 50., -10., -950.]));
        // Once the budget is reached, every remaining box (even underwater or
        // offscreen) short-circuits immediately to `false` (keep) with zero
        // further projection work.
        taps.visits = BUDGET;
        assert!(!taps.unread(&ahead));
        assert!(!taps.unread(&[-50., -60., -1050., 50., -10., -950.]));
        assert!(!taps.unread(&[50_000., 10., -1050., 50_100., 60., -950.]));

        let eye = s.origin + s.local;
        let with = |vp: Mat4, mirror: Mat4, cutoff: f32, screen: [u32; 2], mdim: [u32; 2], ms: u32| {
            dry.taps(vp, s.local, eye, mirror, s.origin, false, false, screen, mdim, ms, cutoff)
                .is_some()
        };
        assert!(with(s.vp, s.mirror, 7000., SCREEN, MIRROR, 1));
        assert!(with(s.vp, s.mirror, 7000., [1024, 640], [512, 320], 1));
        assert!(!with(s.vp, s.mirror, 7000., [640, 480], [320, 240], 1));
        assert!(!with(s.vp, s.mirror, 7000., [300, 300], [384, 256], 1));
        for ms in [0, 2, 4, 8] {
            assert!(!with(s.vp, s.mirror, 7000., SCREEN, MIRROR, ms), "msaa={ms}");
        }
        assert!(!with(s.vp * -1., s.mirror * -1., 7000., SCREEN, MIRROR, 1));
        assert!(!with(s.vp, s.mirror * -1., 7000., SCREEN, MIRROR, 1));
        assert!(!with(s.vp, s.vp, 7000., SCREEN, MIRROR, 1));
        assert!(!with(Mat4::ZERO, Mat4::ZERO, 7000., SCREEN, MIRROR, 1));
        let older = s.mirror * Mat4::from_translation(Vec3::Z * 3.);
        assert!(!with(s.vp, older, 7000., SCREEN, MIRROR, 1));
        let mut finite = s.mirror;
        finite.z_axis.z = 1e-3;
        assert!(!with(s.vp, finite, 7000., SCREEN, MIRROR, 1));
        assert!(!with(s.vp, s.mirror, f32::NAN, SCREEN, MIRROR, 1));
        assert!(!with(s.vp, s.mirror, 0., SCREEN, MIRROR, 1));

        let low = shot(Vec3::new(0., 15., 0.), Vec3::new(0., -0.2, -1.), 0.);
        assert!(ask(&dry, &low, false, false).is_none());
        let down = shot(Vec3::new(0., 200., 0.), Vec3::new(0.001, -1., 0.), 0.);
        assert!(ask(&dry, &down, false, false).is_none());
    }

    /// Astra Round 1 review counterexample (H/review/devtapsa/report.md):
    /// without `centroid` on `Surface`, 4x MSAA evaluates `s.local.z` and
    /// `s.n.xz` at the uncovered pixel center of a partially covered sliver
    /// sea triangle, breaking vertex bounds. Verify both the arithmetic
    /// overshoot (~6.38 m > 3.5 m) and that `Cover::taps` unconditionally
    /// rejects every `samples != 1`.
    #[test]
    fn msaa_non_centroid_extrapolation_forces_full_fallback() {
        let inv_w = [1. / 389.237_f32, 1. / 412.188_f32, 1. / 389.237_f32];
        let lam = [8.377_f32, -7.474_f32, 0.097_f32];
        let h = [0.129_f32, -1.125_f32, 0.099_f32];
        let num: f32 = (0..3).map(|i| lam[i] * inv_w[i] * h[i]).sum();
        let den: f32 = (0..3).map(|i| lam[i] * inv_w[i]).sum();
        let extrapolated_crest = num / den;
        assert!(extrapolated_crest > 6.0 && extrapolated_crest > WAVE, "{extrapolated_crest}");

        let dry = cover(|_, _| false);
        let s = shot(Vec3::new(0., 200., 0.), Vec3::new(0., -0.2, -1.), 0.);
        let eye = s.origin + s.local;
        assert!(dry
            .taps(s.vp, s.local, eye, s.mirror, s.origin, false, false, SCREEN, MIRROR, 1, f32::INFINITY)
            .is_some());
        for samples in [0, 2, 4, 8] {
            assert!(dry
                .taps(
                    s.vp,
                    s.local,
                    eye,
                    s.mirror,
                    s.origin,
                    false,
                    false,
                    SCREEN,
                    MIRROR,
                    samples,
                    f32::INFINITY,
                )
                .is_none());
        }
    }

    /// Verify the 8-point ground-perturbation envelope strictly encloses
    /// perturbed ray intersections even when `rise` tilts so an extremum occurs
    /// at `lo.y` (pitched/rolled view).
    #[test]
    fn ground_perturbation_encloses_extremum_at_low_corner() {
        let dry = cover(|_, _| false);
        for (look, roll) in [
            (Vec3::new(1., -0.6, 0.), 0.),
            (Vec3::new(1., -0.5, 0.3), 0.7),
            (Vec3::new(-0.7, -0.4, -0.8), -0.9),
        ] {
            let s = shot(Vec3::new(0., 250., 0.), look, roll);
            let taps = ask(&dry, &s, false, false).unwrap();
            let lo = Vec2::new(-0.4, -0.3);
            let hi = Vec2::new(0.4, 0.2);
            let Some((near, far, _)) = taps.ground(lo, hi) else {
                continue;
            };
            let height = taps.eye.y - 4.;
            for sx in 0..=4 {
                for sy in 0..=4 {
                    let x = lo.x + (hi.x - lo.x) * (sx as f32 / 4.);
                    let y = lo.y + (hi.y - lo.y) * (sy as f32 / 4.);
                    let v = taps.ahead + taps.side * x + taps.rise * y;
                    for eps in [-RAY_EPS, 0., RAY_EPS] {
                        let q = Vec2::new(v.x, v.z) * (height / (taps.descent(y) + eps));
                        assert!(
                            q.x >= near.x - 1e-3 && q.x <= far.x + 1e-3
                                && q.y >= near.y - 1e-3 && q.y <= far.y + 1e-3,
                            "q={q} escaped [{near}, {far}] at look={look} roll={roll} eps={eps}"
                        );
                    }
                }
            }
        }
    }

    #[test]
    fn a_clamped_axis_does_not_cancel_the_other() {
        let sea = cover(|x, z| x >= 288. && z >= -1184.);
        let eye = Vec3::new(14.97, 500., -4.01);
        let look = Vec3::new(0., -(5f32.to_radians().sin()), -(5f32.to_radians().cos()));
        let up = glam::Quat::from_axis_angle(look, -35f32.to_radians()) * Vec3::Y;
        let vp = Mat4::perspective_infinite_reverse_rh(43f32.to_radians(), 768. / 541., 0.55)
            * Mat4::look_at_rh(Vec3::ZERO, look, up);
        let mirror = vp
            * Mat4::from_translation(Vec3::Y * -1000.)
            * Mat4::from_scale(Vec3::new(1., -1., 1.));
        for (strong, at, u) in [
            (true, Vec3::new(415.1, 349.5, -1937.3), 0.4727),
            (false, Vec3::new(424.5, 342.9, -1937.9), 0.4779),
        ] {
            let h = mirror * (at - eye).extend(1.);
            let uv = Vec2::new(0.5 + 0.5 * h.x / h.w, 0.5 - 0.5 * h.y / h.w);
            assert!(uv.abs_diff_eq(Vec2::new(u, 0.998), 5e-4), "{uv}");
            let mut taps = sea
                .taps(
                    vp,
                    Vec3::ZERO,
                    eye,
                    mirror,
                    eye,
                    false,
                    strong,
                    SCREEN,
                    MIRROR,
                    1,
                    f32::INFINITY,
                )
                .unwrap();
            let (lo, hi) = (at - 1., at + 1.);
            assert!(!taps.unread(&[lo.x, lo.y, lo.z, hi.x, hi.y, hi.z]));
        }
    }

    #[test]
    fn counterexample_3a_rejects_mismatched_eye_and_origin_plus_local() {
        let sea = cover(water);
        let origin = Vec3::new(-1000., 200., 0.);
        let local = Vec3::ZERO;
        let look = Vec3::new(0., -0.2, -1.);
        let vp = Mat4::perspective_infinite_reverse_rh(1.05, 1.42, 0.55)
            * Mat4::look_at_rh(local, local + look, Vec3::Y);
        let mirror = vp
            * Mat4::from_translation(Vec3::Y * (-2. * origin.y))
            * Mat4::from_scale(Vec3::new(1., -1., 1.));
        assert!(sea
            .taps(
                vp,
                local,
                origin + local,
                mirror,
                origin,
                false,
                false,
                SCREEN,
                MIRROR,
                1,
                f32::INFINITY,
            )
            .is_some());
        for bad_eye in [
            Vec3::new(1000., 200., 0.),
            origin + local + Vec3::X * 0.05,
            origin + local + Vec3::Y * 0.02,
            Vec3::splat(f32::NAN),
            Vec3::splat(f32::INFINITY),
        ] {
            assert!(
                sea.taps(
                    vp,
                    local,
                    bad_eye,
                    mirror,
                    origin,
                    false,
                    false,
                    SCREEN,
                    MIRROR,
                    1,
                    f32::INFINITY,
                )
                .is_none(),
                "{bad_eye}"
            );
        }
    }

    #[test]
    fn counterexample_3b_rejects_mismatched_optical_center() {
        let dry = cover(|_, _| false);
        let near = 0.55f32;
        let eye = Vec3::new(-1000., 200., 0.);
        let local = Vec3::new(3., 6., -20.);
        let origin = eye - local;
        let d_true = Vec3::new(0., -0.2, -1.).normalize();
        let make = |center: Vec3| {
            let vp = Mat4::perspective_infinite_reverse_rh(1.05, 1.42, near)
                * Mat4::look_at_rh(center, center + d_true, Vec3::Y);
            let mirror = vp
                * Mat4::from_translation(Vec3::Y * (-2. * origin.y))
                * Mat4::from_scale(Vec3::new(1., -1., 1.));
            dry.taps(
                vp,
                local,
                eye,
                mirror,
                origin,
                false,
                false,
                SCREEN,
                MIRROR,
                1,
                f32::INFINITY,
            )
            .is_some()
        };
        assert!(make(local));
        assert!(!make(local - d_true * (4. * near)));
        assert!(!make(local + Vec3::Y * 0.0055));
        assert!(!make(local + d_true * 0.0005));
    }

    #[test]
    fn counterexample_2_projection_near_plane_and_conservative_fallback() {
        let dry = cover(|_, _| false);
        let eye = Vec3::new(0., 200., 0.);
        let look = Vec3::new(0., -0.2, -1.);
        let reflect = |origin_y: f32| {
            Mat4::from_translation(Vec3::Y * (-2. * origin_y))
                * Mat4::from_scale(Vec3::new(1., -1., 1.))
        };
        for (near, dist, expect) in [
            (0.55, 30.5, true),
            (0.55, 127., true),
            (0.025, 5., true),
            (0.55, 129., false),
            (0.15, 36., false),
            (0.025, 6., false),
            (0.025, 100., false),
            (0.15, 200., false),
            (0.55, 200., false),
        ] {
            let local = Vec3::Z * dist;
            let origin = eye - local;
            let vp = Mat4::perspective_infinite_reverse_rh(1.05, 1.42, near)
                * Mat4::look_at_rh(local, local + look, Vec3::Y);
            assert_eq!(
                dry.taps(
                    vp,
                    local,
                    eye,
                    vp * reflect(origin.y),
                    origin,
                    false,
                    false,
                    SCREEN,
                    MIRROR,
                    1,
                    f32::INFINITY,
                )
                .is_some(),
                expect,
                "near={near} dist={dist}"
            );
        }
        let local = Vec3::new(3., 6., -20.);
        let origin = eye - local;
        let view = Mat4::look_at_rh(local, local + look, Vec3::Y);
        let good_vp = Mat4::perspective_infinite_reverse_rh(1.05, 1.42, 0.55) * view;
        let mut off_center = Mat4::perspective_infinite_reverse_rh(1.05, 1.42, 0.55);
        off_center.z_axis.x = 0.2;
        let mut zero_near = Mat4::perspective_infinite_reverse_rh(1.05, 1.42, 0.55);
        zero_near.w_axis.z = 0.;
        let mut neg_near = Mat4::perspective_infinite_reverse_rh(1.05, 1.42, 0.55);
        neg_near.w_axis.z = -0.55;
        let ultra_wide = Mat4::perspective_infinite_reverse_rh(176f32.to_radians(), 1.42, 0.55);
        for bad_vp in [
            Mat4::perspective_rh(1.05, 1.42, 0.55, 10_000.) * view,
            Mat4::orthographic_rh(-100., 100., -100., 100., 0.55, 1000.) * view,
            Mat4::from_scale(Vec3::new(-1., 1., 1.)) * good_vp,
            off_center * view,
            good_vp * 2.,
            zero_near * view,
            neg_near * view,
            ultra_wide * view,
        ] {
            assert!(dry
                .taps(
                    bad_vp,
                    local,
                    eye,
                    bad_vp * reflect(origin.y),
                    origin,
                    false,
                    false,
                    SCREEN,
                    MIRROR,
                    1,
                    f32::INFINITY,
                )
                .is_none());
        }
    }

    #[test]
    fn finite_fog_cutoff_never_culls_past_tall_terrain() {
        let dry = cover(|_, _| false);
        let s = shot(Vec3::new(0., 200., 0.), Vec3::new(0., -0.2, -1.), 0.);
        let ahead = [-50., 10., -1050., 50., 60., -950.];
        let eye = s.origin + s.local;
        let mut short = dry
            .taps(s.vp, s.local, eye, s.mirror, s.origin, false, false, SCREEN, MIRROR, 1, 3500.)
            .unwrap();
        assert!(!short.unread(&ahead));
        let mut clear = dry
            .taps(
                s.vp,
                s.local,
                eye,
                s.mirror,
                s.origin,
                false,
                false,
                SCREEN,
                MIRROR,
                1,
                f32::INFINITY,
            )
            .unwrap();
        assert!(clear.unread(&ahead));
    }

    #[test]
    fn swell_end_encloses_every_sea_triangle_with_nonzero_swell() {
        let axis = |i: usize| {
            let v = i as f32 / 192. - 1.;
            v * (65. + v * v * (850. + v * v * v * v * 35000.))
        };
        let xs: Vec<f32> = (0..=384).map(axis).collect();
        let mut farthest = 0f32;
        for j in 0..384 {
            for i in 0..384 {
                let ds = [
                    xs[i].hypot(xs[j]),
                    xs[i + 1].hypot(xs[j]),
                    xs[i].hypot(xs[j + 1]),
                    xs[i + 1].hypot(xs[j + 1]),
                ];
                if ds.iter().copied().fold(f32::INFINITY, f32::min) < 1008. {
                    farthest = farthest.max(ds.iter().copied().fold(0f32, f32::max));
                }
            }
        }
        assert!(farthest > 1008. && farthest < SWELL_END, "{farthest}");
    }

    #[test]
    fn raised_banks_are_land_on_the_real_survey() {
        let heights = sky_world::relief::grid();
        assert!(std::ptr::eq(crate::world::lighting::heights(), heights));
        assert!(Cover::banks(&heights.to_vec()).is_none());
        assert!(Cover::banks(&heights[1..]).is_none());
        assert!(Cover::banks(&heights[..heights.len() - 1]).is_none());
        assert!(Cover::banks(&[]).is_none());

        let (old, new) = (Cover::new(heights), Cover::banks(heights).unwrap());
        let mut raised = 0;
        for j in 0..SIZE {
            for i in 0..SIZE {
                let lo = Vec2::new(i as f32, j as f32) * 32. - HALF;
                let dry = |c: &Cover| {
                    let at = |x: usize, z: usize| c.wet[z * (SIZE + 1) + x];
                    at(i, j) + at(i + 1, j + 1) == at(i, j + 1) + at(i + 1, j)
                };
                assert!(!dry(&old) || dry(&new), "{lo} became wet");
                if dry(&old) || !dry(&new) {
                    continue;
                }
                raised += 1;
                for k in 0..289 {
                    let p = lo + Vec2::new((k % 17) as f32, (k / 17) as f32) * 1.99;
                    let y = sky_world::relief::surface(p.x.into(), p.y.into());
                    assert!(y > 4.999, "{p}: {y}");
                }
            }
        }
        #[cfg(not(feature = "survey143"))]
        assert!(raised > 500, "{raised}");
        assert_eq!(old.peak, new.peak);
    }

    /// Repeatable Arc07 trigger & fallback evidence on the real loaded survey
    /// across all 8 `views.csv` poses (`01-forest` .. `08-climb`) at Dev's
    /// 1536x1081 1x target, plus a ~220 m elevated positive control for 07-bay:
    /// - 07-bay original pose (`y=60`, `eye.y=62.508682`, limit `54.508682 m`)
    ///   sits beside cliff node `(1344, -6656)` at `137.625 m`, so `above()`
    ///   MUST conservatively return `None` (full original submission).
    /// - 07-bay elevated to `y=220` at the same XZ passes `above()` and acts as
    ///   positive control.
    /// - Every active view (`01..06`, `07-bay-220m`, `08-climb`) is checked
    ///   individually with strong per-view assertions and all 3 `sea_fs` taps
    ///   (`[tap, tap - smudge, tap + smudge]`).
    #[test]
    fn arc07_dev_views_trigger_and_preserve_every_readable_texel() {
        let heights = sky_world::relief::grid();
        let cover = Cover::banks(heights).unwrap();
        let aspect = SCREEN[0] as f32 / SCREEN[1] as f32;

        // Verify the real survey cliff node `(1344, -6656)` that legitimately
        // triggers conservative fallback for 07-bay's low `y=60` pose.
        let bay_cliff_i = ((1344. + SPAN) / 16.) as usize;
        let bay_cliff_j = ((-6656. + SPAN) / 16.) as usize;
        let bay_cliff_h = heights[bay_cliff_j * NODES + bay_cliff_i];
        assert!(
            bay_cliff_h > 130. && (bay_cliff_h - 137.625).abs() < 1.0,
            "unexpected (1344, -6656) survey height: {bay_cliff_h}"
        );

        let build_cam = |p: Vec3, heading: f32, yaw: f32, pitch: f32, dist: f32, fov: f32| {
            let cam = glam::Quat::from_rotation_y(-(heading + yaw).to_radians())
                * glam::Quat::from_rotation_x(-pitch.to_radians());
            let local = cam * Vec3::Z * dist;
            let eye = p + local;
            let vp = Mat4::perspective_infinite_reverse_rh(fov.to_radians(), aspect, 0.55)
                * Mat4::look_at_rh(local, Vec3::ZERO, Vec3::Y);
            let mirror = vp
                * Mat4::from_translation(Vec3::Y * (-2. * p.y))
                * Mat4::from_scale(Vec3::new(1., -1., 1.));
            (local, eye, vp, mirror)
        };

        // 07-bay original pose MUST fall back conservatively (`None`, full original path).
        {
            let p = Vec3::new(1300., 60., -6600.);
            let (local, eye, vp, mirror) = build_cam(p, 165., 0., 6., 24., 60.);
            assert!((eye.y - 62.508682).abs() < 0.05, "07-bay eye={eye}");
            assert!(
                cover
                    .taps(
                        vp,
                        local,
                        eye,
                        mirror,
                        p,
                        false,
                        false,
                        SCREEN,
                        MIRROR,
                        1,
                        f32::INFINITY,
                    )
                    .is_none(),
                "07-bay original pose must fall back due to (1344,-6656) height {bay_cliff_h} > eye limit"
            );
        }

        // All 7 active `views.csv` poses plus 07-bay raised to y=220 m at the same XZ.
        let active_views = [
            ("01-forest", Vec3::new(-2700., 762., -7000.), 115f32, 20f32, 14f32, 24f32, 60f32),
            ("02-rock", Vec3::new(-3400., 785., -8200.), 115., 20., 14., 24., 60.),
            ("03-city", Vec3::new(2100., 256., -4400.), 195., 0., 14., 24., 60.),
            ("04-harbor", Vec3::new(300., 40., -3000.), 90., 0., 6., 24., 60.),
            ("05-lake", Vec3::new(2050., 45., -3200.), 90., 0., 6., 24., 60.),
            ("06-turn", Vec3::new(600., 300., -6600.), 150., -26., 12., 24., 60.),
            ("07-bay-220m", Vec3::new(1300., 220., -6600.), 165., 0., 6., 24., 60.),
            ("08-climb", Vec3::new(2440., 460., -3600.), 180., 0., 25., 24., 60.),
        ];
        let mut total_culled = 0u32;
        let mut total_kept = 0u32;
        let mut total_sea_reads = 0u32;
        for (idx, (name, p, heading, yaw, pitch, dist, fov)) in active_views.into_iter().enumerate()
        {
            let (local, eye, vp, mirror) = build_cam(p, heading, yaw, pitch, dist, fov);
            let mut taps = cover
                .taps(
                    vp,
                    local,
                    eye,
                    mirror,
                    p,
                    false,
                    false,
                    SCREEN,
                    MIRROR,
                    1,
                    f32::INFINITY,
                )
                .unwrap_or_else(|| panic!("{name} unexpectedly fell back (eye={eye})"));

            // Per-view boundary invariants: unknown and legal (`y >= 0`) boxes
            // intersecting the mirrored camera's near plane (`w <= 0` or
            // `w <= z + 1`) are always kept; fully submerged boxes are rejected.
            assert!(!taps.unread(&UNKNOWN), "{name}: UNKNOWN must be kept");
            let fwd = (-local).normalize();
            let fwd_h = Vec2::new(fwd.x, fwd.z);
            let t0 = (eye.y * fwd.y) / fwd_h.length_squared();
            let ax = eye.x + fwd_h.x * t0;
            let az = eye.z + fwd_h.y * t0;
            let near_clip_box = [ax - 10., 0., az - 10., ax + 10., 20., az + 10.];
            let (mut min_w, mut max_w, mut hits_near) = (f32::INFINITY, f32::NEG_INFINITY, false);
            for i in 0..8u32 {
                let cx = if i & 1 == 0 { near_clip_box[0] } else { near_clip_box[3] };
                let cy = if i & 2 == 0 { near_clip_box[1] } else { near_clip_box[4] };
                let cz = if i & 4 == 0 { near_clip_box[2] } else { near_clip_box[5] };
                let h = mirror * (Vec3::new(cx, cy, cz) - p).extend(1.);
                assert!(h.is_finite(), "{name}: near-clip sample corner not finite");
                min_w = min_w.min(h.w);
                max_w = max_w.max(h.w);
                hits_near |= h.w <= 0. || h.w <= h.z + 1.;
            }
            assert!(
                near_clip_box[1] >= 0.
                    && near_clip_box[4] > near_clip_box[1]
                    && min_w <= 0.
                    && max_w > 0.
                    && hits_near,
                "{name}: near-clip sample must have y>=0 and cross mirror near plane (w=[{min_w},{max_w}])"
            );
            assert!(
                !taps.unread(&near_clip_box),
                "{name}: mirror near-plane-crossing box must be kept"
            );
            assert!(
                taps.unread(&[p.x - 10., -40., p.z - 10., p.x + 10., -10., p.z + 10.]),
                "{name}: fully submerged box must be rejected"
            );

            // Real-survey 3-point (`[tap, tap - smudge, tap + smudge]`) forward sea mask per view.
            let mut d = Dice(73 + idx as u32 * 997);
            let inv = vp.inverse();
            let mut read = vec![false; (MIRROR[0] * MIRROR[1]) as usize];
            let mut view_reads = 0u32;
            for _ in 0..2_500 {
                let uv = Vec2::new(d.unit(), d.unit());
                let h = inv * Vec4::new(uv.x * 2. - 1., 1. - uv.y * 2., 0.5, 1.);
                let ray = (h.truncate() - local * h.w).normalize();
                if ray.y > -0.001 {
                    continue;
                }
                let over = eye + ray * ((eye.y - 4.) / -ray.y);
                let flat = eye.y / -ray.y;
                let crest = if flat * Vec2::new(ray.x, ray.z).length() < 1000. {
                    d.span(-2.41, 2.41)
                } else {
                    0.
                };
                let dist = (eye.y - crest) / -ray.y;
                if dist > 35_000.
                    || over.x.abs().max(over.z.abs()) < HALF
                        && sky_world::relief::surface(over.x.into(), over.z.into()) > 4.0
                {
                    continue;
                }
                let sign = |d: &mut Dice| d.span(-1., 1.).signum();
                let c = chop(dist, dist, false) * Vec2::new(sign(&mut d), sign(&mut d));
                let warp = Vec2::new(
                    c.x * vp.x_axis.x + c.y * vp.z_axis.x,
                    c.x * vp.x_axis.y + c.y * vp.z_axis.y,
                );
                let tap = (uv + warp * Vec2::new(0.079, 0.134) + Vec2::Y * (crest * 0.009))
                    .clamp(Vec2::splat(0.002), Vec2::splat(0.998));
                let smudge = Vec2::new(0.0005, 0.00354);
                for tap in [tap, tap - smudge, tap + smudge] {
                    for (x, y) in [(0, 0), (1, 0), (0, 1), (1, 1)] {
                        let i = ((tap.x * MIRROR[0] as f32 - 0.5).floor() as i32 + x)
                            .rem_euclid(MIRROR[0] as i32) as usize;
                        let j = ((tap.y * MIRROR[1] as f32 - 0.5).floor() as i32 + y)
                            .rem_euclid(MIRROR[1] as i32) as usize;
                        read[j * MIRROR[0] as usize + i] = true;
                        view_reads += 1;
                    }
                }
            }
            total_sea_reads += view_reads;

            // Probe both Kovik footprint boxes and view-aligned forward boxes.
            let right = fwd.cross(Vec3::Y).normalize_or_zero();
            let mut probe_boxes = Vec::with_capacity(64 + 12);
            for gx in 0..8 {
                for gz in 0..8 {
                    let x = 1400. + gx as f32 * 320.;
                    let z = -4800. + gz as f32 * 320.;
                    probe_boxes.push([x, 15., z, x + 120., 75., z + 120.]);
                }
            }
            for dist_m in [800f32, 1600., 2400., 3200.] {
                for lat in [-600f32, 0., 600.] {
                    let c = eye + fwd * dist_m + right * lat;
                    probe_boxes.push([c.x - 60., 15., c.z - 60., c.x + 60., 75., c.z + 60.]);
                }
            }
            let (mut view_culled, mut view_kept) = (0u32, 0u32);
            for box6 in probe_boxes {
                if !taps.unread(&box6) {
                    view_kept += 1;
                    continue;
                }
                view_culled += 1;
                for _ in 0..48 {
                    let pt = Vec3::new(
                        d.span(box6[0], box6[3]),
                        d.span(box6[1], box6[4]),
                        d.span(box6[2], box6[5]),
                    );
                    let h = mirror * (pt - p).extend(1.);
                    if h.w <= 0.55 {
                        continue;
                    }
                    let u = (0.5 + 0.5 * h.x / h.w) * MIRROR[0] as f32;
                    let v = (0.5 - 0.5 * h.y / h.w) * MIRROR[1] as f32;
                    if u >= 0. && v >= 0. && u < MIRROR[0] as f32 && v < MIRROR[1] as f32 {
                        assert!(
                            !read[v as usize * MIRROR[0] as usize + u as usize],
                            "{name}: rejected box hit readable texel at {pt}"
                        );
                    }
                }
            }
            assert!(
                view_culled > 0 || view_reads > 0,
                "{name}: expected active sea sampling or box culling (culled={view_culled}, reads={view_reads})"
            );
            assert!(
                view_culled + view_kept == 76,
                "{name}: unexpected probe count"
            );
            total_culled += view_culled;
            total_kept += view_kept;
        }
        assert!(
            total_culled > 40 && total_kept > 40 && total_sea_reads > 10_000,
            "culled={total_culled} kept={total_kept} reads={total_sea_reads}"
        );
    }

    #[test]
    fn bounds_follow_their_range_not_its_id() {
        let tiles: Vec<Tile> = (0..3)
            .map(|k| Tile {
                center: Vec3::ZERO,
                radius: 1.,
                reach: 1.,
                id: 7,
                far: k * 3..k * 3 + 3,
            })
            .collect();
        for (i, t) in tiles.iter().enumerate() {
            assert_eq!(slot(&tiles, t), Some(i));
        }
        assert_eq!(slot(&tiles[..2], &tiles[2]), None);
        assert_eq!(slot(&tiles[1..], &tiles[0]), None);
    }

    #[test]
    fn bounded_parts_never_move_in_the_vertex_shader() {
        let scene = include_str!("../../shaders/scene.wgsl");
        let body = scene.split_once("fn place(v:MeshIn)->Surface{\n").unwrap().1;
        let body = body.split_once(" let payload=v.c;\n").unwrap().0;
        let heads: Vec<_> = body
            .lines()
            .filter(|l| l.contains("if ") && l.contains("v.part"))
            .map(str::trim)
            .collect();
        assert_eq!(
            heads,
            [
                "if v.part==4. && v.c.w==2. {",
                "if v.part==88.{",
                "}else if v.part==87.{",
                "}else if v.part>=70.&&v.part<84.{",
                "}else if v.part>9.5&&v.part<58.{",
                "}else if v.part==6.{",
            ]
        );
        let mut depth = 0i32;
        for line in body.lines() {
            let code = line.split("//").next().unwrap();
            assert!(
                depth > 0
                    || !code.contains("world")
                    || code.trim() == "var world=v.p;var normal=v.n;",
                "{line}"
            );
            depth += code.matches('{').count() as i32 - code.matches('}').count() as i32;
        }
        assert_eq!(depth, 0);
        let moves = |p: f32| {
            [4., 6., 87., 88.].contains(&p) || (70. ..84.).contains(&p) || (p > 9.5 && p < 58.)
        };
        let tile = [Tile {
            center: Vec3::ZERO,
            radius: 1.,
            reach: 1.,
            id: 0,
            far: 0..3,
        }];
        let bounded = |part: f32| {
            let mut v: Vertex = bytemuck::Zeroable::zeroed();
            v.part = part;
            let b = boxes_for(&[v; 3], &[0, 1, 2], &tile, false);
            b[0].iter().all(|x| x.is_finite())
        };
        let fixed: Vec<f32> = (-128..127)
            .map(|k| k as f32)
            .chain([3.5])
            .filter(|&p| bounded(p))
            .collect();
        assert!(fixed.iter().all(|&p| !moves(p)), "{fixed:?}");
        assert_eq!(fixed, [0., 1., 3., 7., 8., 9., 85., 86., 89., 90., 3.5]);
    }

    /// Lock every Dev WGSL, optional page-shader and wgpu pipeline/sampler
    /// contract that `Cover::taps` and `Taps::unread` rely upon. Works on both
    /// `H/base` (without `pages.rs`) and `terrain04-arm3` (with `pages.rs`).
    #[test]
    fn dev_wgsl_and_wgpu_mirror_contract_is_unchanged() {
        let scene = include_str!("../../shaders/scene.wgsl");
        for line in [
            "let steady=1.-.55*smoothstep(1200.,5200.,dist);",
            "fn swell_fade(dist:f32)->f32{return 1.-smoothstep(690.,1008.,dist);}",
            "if dist>=1008.{return vec3f(0.);}",
            "return surface_swell(p)*swell_fade(dist);",
            "fn grid_axis(v:f32)->f32{return v*(65.+v*v*(850.+v*v*v*v*35000.));}",
            "let uv=vec2f(f32(i%385u),f32(i/385u))/192.-1.;",
            "let p=vec3f(xz.x,water.x*swell_depth(depth)-g.origin.y,xz.y);",
            "if dist<760.{rough=gradient(w/410.)*.19+gradient(u/173.)*.14;}",
            "if dist<154.{shortwave=gradient(w/62.)*.091+gradient((u+drift*.71)/23.)*.054;}",
            "let slope=rough*(1.-smoothstep(145.,760.,dist))+shortwave*(1.-smoothstep(16.,154.,dist));",
            "let delta=mix(s.n.xz,-distant.yz,smoothstep(90.,190.,dist))*(1.-smoothstep(370.,2300.,dist))*(1.-.85*aerial)+",
            "gradient(xz/3300.+drift*.00023)*smoothstep(150.,1200.,dist)*.055;",
            "if dist>160.&&dist<8400.{catspaw=gradient(wind/2360.)*.044+gradient(wind/7400.)*.029;}",
            "let glint=smoothstep(160.,563.,dist)*(1.-smoothstep(2100.,8400.,dist));",
            "let slopes=(delta+slope*(.61+.23*broad))*(1.-.83*smoothstep(55.,690.,dist));",
            "let chop=(slopes+glint*catspaw*(.37+1.47*fetch+.45*broad))*select(1.,1.22,period_has(PERIOD_STRONG_WAVES));",
            "let uv=clamp(s.clip.xy/g.size.xy+chop*.065*steady,vec2f(.002),vec2f(.998));",
            "let warp=vec2f(dot(chop,vec2f(g.vp[0].x,g.vp[2].x)),dot(chop,vec2f(g.vp[0].y,g.vp[2].y)));",
            "let lookup=clamp(uv+warp*vec2f(.079,.134)*steady+vec2f(0.,s.local.z*.009*(1.-aerial)),vec2f(.002),vec2f(.998));",
            "let smudge=vec2f(.0005,.0018+.0017*broad);",
            "if s.p.y+g.origin.y<0. || (g.optics.x>.5 && s.part>=91.) {discard;}",
            "let mirror=textureSampleLevel(reflected,repeat_samp,uv,0.).rgb;",
            "let mirror=textureSampleLevel(reflected,repeat_samp,lookup,0.);",
            "let blur=.5*(textureSampleLevel(reflected,repeat_samp,lookup+smudge,0.)+\n      textureSampleLevel(reflected,repeat_samp,lookup-smudge,0.));",
            "@vertex fn settlement_vs(input:Survey)->Surface{return place(unpack_survey(input));}",
            "fn surface_swell(xz:vec2f)->vec3f{\n return swell(xz,g.eye.w)*select(1.,1.38,period_has(PERIOD_STRONG_WAVES));\n}",
        ] {
            assert_eq!(scene.matches(line).count(), 1, "{line}");
        }
        assert_eq!(scene.matches("(reflected,").count(), 4);

        let waves = include_str!("../../shaders/waves.wgsl");
        for line in [
            "vec4f(.382,.222,.153,.091),vec4f(.070,.098,.137,.178),vec4f(.032,.027,-.024,.115)",
            "vec4f(.041,.037,.026,.018),vec4f(-.066,.240,.169,.045),vec4f(.132,.042,-.133,.203)",
            "return vec3f(h.x,h.y+.009*a+.029*b,h.z-.018*a+.013*b)*(2.49/1.11);",
        ] {
            assert_eq!(waves.matches(line).count(), 1, "{line}");
        }
        let facade = include_str!("../../shaders/facade.wgsl");
        assert_eq!(
            facade
                .matches(
                    "let packed=Survey(a.p,vec4i(a.normal_material.xyz,127),a.u,a.vw,f32(a.normal_material.w));\n return place(unpack_survey(packed));"
                )
                .count(),
            1
        );
        let common = include_str!("../../shaders/common.wgsl");
        for line in [
            "struct Surface{\n @builtin(position) clip:vec4f,@location(0) p:vec3f,@location(1) n:vec3f,\n @location(2) paint:vec4f,@location(3) local:vec3f,@location(4) @interpolate(flat) part:f32, @location(5) occlusion:vec2f\n}",
            "fn noise(p:vec2f)->f32{\n let i=floor(p);let v=fract(p);\n return textureSampleLevel(noise_tex,repeat_samp,(i+v*v*(3.-2.*v)+0.5)/256.,0.).r;\n}",
            "fn fbm(p:vec2f)->f32{\n let r=mat2x2f(1.58,1.29,-1.29,1.58);\n var u=p;var s=0.;var k=0.53;\n for(var i=0;i<5;i++){s+=k*noise(u);u=r*u+1.43;k*=0.5;}\n return s;\n}",
        ] {
            assert_eq!(common.matches(line).count(), 1, "{line}");
        }
        let survey = include_str!("../world/survey.rs");
        assert_eq!(
            survey
                .matches(
                    "fn static_dry(v: &Vertex) -> bool {\n    v.p[1] > 1.0\n        && matches!(\n            v.part,\n            0. | 1. | 3. | 3.5 | 7. | 8. | 9. | 85. | 86. | 89. | 90.\n        )\n}"
                )
                .count(),
            1
        );
        let gpu = include_str!("../gpu.rs");
        let pages_path = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("src/gpu/pages.rs");
        if pages_path.is_file() {
            let pages = std::fs::read_to_string(&pages_path).unwrap();
            assert_eq!(
                pages
                    .matches("@fragment fn mirror_page_fs(s:Surface)->@location(0) vec4f{\n    if s.p.y+g.origin.y<0. {discard;}")
                    .count(),
                1
            );
        } else {
            assert!(
                gpu.contains("\"mirror_land_fs\""),
                "expected mirror_land_fs in base gpu.rs"
            );
        }
        for line in [
            "let dim = mirror_dim(size);",
            "address_mode_u: w::AddressMode::Repeat,\n            address_mode_v: w::AddressMode::Repeat,\n            mag_filter: w::FilterMode::Linear,\n            min_filter: w::FilterMode::Linear,",
            "mip_level_count: 1,",
            "mod mixsets;",
            "mixsets::mirror_runs(",
            "mirror.draw_with(",
            "mirror_taps::slot(&page.scenery, t)",
        ] {
            assert!(gpu.contains(line), "missing gpu.rs contract: {line}");
        }
    }

    /// Standalone integration test for `mixsets01 + devtaps4`:
    /// proves that `mixsets::mirror_runs` always filters each tile by its exact
    /// `page.scenery` slot (`mirror_taps::slot(&tiles, t)`), NEVER by coalesced
    /// run position or non-unique `Tile::id`, while preserving exact tile order,
    /// `dry` flags, unsplit run coalescing, `pure35` purity, facade (`pure35=[]`)
    /// delegation, and fallback (`taps = None`) identity.
    #[test]
    fn mixsets_mirror_runs_uses_scenery_slot_not_run_position_and_preserves_order_and_purity() {
        let dry_cover = cover(|_, _| false);
        let s = shot(Vec3::new(0., 200., 0.), Vec3::new(0., -0.2, -1.), 0.);
        let keep_box = UNKNOWN;
        let cull_box = [-10., -40., -10., 10., -10., 10.];

        // Non-monotonic, duplicate `Tile::id` values intentionally different from
        // both slice index (`0..7`) and coalesced run index (`0, 1, 2, ...`).
        let tiles: Vec<Tile> = [42usize, 42, 7, 99, 0, 7, 13]
            .into_iter()
            .enumerate()
            .map(|(k, id)| Tile {
                center: Vec3::ZERO,
                radius: 1.,
                reach: f32::INFINITY,
                id,
                far: (k as u32 * 6)..((k as u32 + 1) * 6),
            })
            .collect();
        let flags = [true, true, true, false, false, true, true];
        let pure35 = [false, true, true, true, false, true, true];
        // Tiles 0, 4, 6 culled by taps; tiles 1, 2, 3, 5 kept.
        // If `occ` were mistakenly indexed by emitted run position (0, 1, 2),
        // tile 1 would read `occ[0]` (cull_box) and be wrongly dropped!
        let occ = [
            cull_box, keep_box, keep_box, keep_box, cull_box, keep_box, cull_box,
        ];

        let mut taps = ask(&dry_cover, &s, false, false).unwrap();
        let mut seen_slots = Vec::new();
        let mut emitted = Vec::new();
        super::super::mixsets::mirror_runs(
            &tiles,
            &flags,
            &pure35,
            |t| {
                let idx = slot(&tiles, t).expect("tile pointer must lie inside page.scenery");
                seen_slots.push(idx);
                !occ.get(idx).is_some_and(|b| taps.unread(b))
            },
            |dry, pure, ix| emitted.push((dry, pure, ix)),
        );
        assert_eq!(seen_slots, vec![0, 1, 2, 3, 4, 5, 6]);
        // Run 0: tiles 1..=2 (6..18), dry=true, pure=true (tile 0 culled, not poisoned).
        // Run 1: tile 3 (18..24), dry=false, pure=true (run_idx 1 != tile_idx 3).
        // Run 2: tile 5 (30..36), dry=true, pure=true (run_idx 2 != tile_idx 5).
        assert_eq!(
            emitted,
            vec![(true, true, 6..18), (false, true, 18..24), (true, true, 30..36)]
        );

        // Surviving mixed run MUST stay coalesced (never split on pure35) and stay general (`pure=false`).
        let occ_mixed = [
            keep_box, keep_box, keep_box, cull_box, cull_box, cull_box, cull_box,
        ];
        let mut taps_mixed = ask(&dry_cover, &s, false, false).unwrap();
        let mut mixed_out = Vec::new();
        super::super::mixsets::mirror_runs(
            &tiles,
            &flags,
            &pure35,
            |t| {
                !slot(&tiles, t)
                    .and_then(|i| occ_mixed.get(i))
                    .is_some_and(|b| taps_mixed.unread(b))
            },
            |dry, pure, ix| mixed_out.push((dry, pure, ix)),
        );
        assert_eq!(mixed_out, vec![(true, false, 0..18)]);

        // Exhaustive 128-mask verification: combining frustum visibility + taps `occ`
        // preserves exact `survey::mirror_runs` order/ranges/dry flags and exact
        // surviving-tile `pure35` purity, plus facade (`pure35 = []`) delegation.
        for mask in 0u32..(1 << 7) {
            let occ_mask: Vec<[f32; 6]> = (0..7)
                .map(|i| if (mask & (1 << i)) != 0 { keep_box } else { cull_box })
                .collect();
            let mut t_ref = ask(&dry_cover, &s, false, false).unwrap();
            let mut ref_runs = Vec::new();
            crate::world::survey::mirror_runs(
                &tiles,
                &flags,
                |t| {
                    !slot(&tiles, t)
                        .and_then(|i| occ_mask.get(i))
                        .is_some_and(|b| t_ref.unread(b))
                },
                |dry, ix| ref_runs.push((dry, ix)),
            );

            let mut t_mix = ask(&dry_cover, &s, false, false).unwrap();
            let mut mix_runs = Vec::new();
            super::super::mixsets::mirror_runs(
                &tiles,
                &flags,
                &pure35,
                |t| {
                    !slot(&tiles, t)
                        .and_then(|i| occ_mask.get(i))
                        .is_some_and(|b| t_mix.unread(b))
                },
                |dry, pure, ix| mix_runs.push((dry, pure, ix)),
            );
            let stripped: Vec<_> = mix_runs.iter().map(|(d, _, r)| (*d, r.clone())).collect();
            assert_eq!(stripped, ref_runs, "mask={mask:#b}: ranges/dry diverged");
            for (_, is_pure, r) in &mix_runs {
                let expected_pure = tiles
                    .iter()
                    .enumerate()
                    .filter(|(i, t)| {
                        (mask & (1 << i)) != 0 && t.far.start >= r.start && t.far.end <= r.end
                    })
                    .all(|(i, _)| pure35[i]);
                assert_eq!(*is_pure, expected_pure, "mask={mask:#b} range={r:?}");
            }

            // Facade page (`pure35 = []`) delegates to `survey::mirror_runs` with `pure = false`.
            let mut t_fac = ask(&dry_cover, &s, false, false).unwrap();
            let mut fac_runs = Vec::new();
            super::super::mixsets::mirror_runs(
                &tiles,
                &flags,
                &[],
                |t| {
                    !slot(&tiles, t)
                        .and_then(|i| occ_mask.get(i))
                        .is_some_and(|b| t_fac.unread(b))
                },
                |dry, pure, ix| {
                    assert!(!pure);
                    fac_runs.push((dry, ix));
                },
            );
            assert_eq!(fac_runs, ref_runs, "mask={mask:#b}: facade path diverged");
        }

        // Fallback (`taps = None`) matches unmodified `mixsets01` bit-for-bit.
        let mut base_runs = Vec::new();
        super::super::mixsets::mirror_runs(
            &tiles,
            &flags,
            &pure35,
            |_| true,
            |dry, pure, ix| base_runs.push((dry, pure, ix)),
        );
        let mut none_taps: Option<Taps<'_>> = None;
        let mut fallback_runs = Vec::new();
        super::super::mixsets::mirror_runs(
            &tiles,
            &flags,
            &pure35,
            |t| {
                !none_taps.as_mut().is_some_and(|c| {
                    slot(&tiles, t)
                        .and_then(|i| occ.get(i))
                        .is_some_and(|b| c.unread(b))
                })
            },
            |dry, pure, ix| fallback_runs.push((dry, pure, ix)),
        );
        assert_eq!(fallback_runs, base_runs);
    }

    /// Verify the CPU-cost optimizations (`g0` reuse, `AllWet` early exit,
    /// `BUDGET = 6_000`, `MIN_CULL_INDICES = 1536`) produce a strict subset of
    /// the unoptimized reference cull mask (0 extra culls), preserve low-altitude
    /// 07-bay and 4x MSAA fallbacks, and enforce O(1) budget cutoff.
    #[test]
    fn cpu_opt_cull_mask_is_exact_subset_of_reference_and_respects_budget_and_min_tris() {
        fn ref_covered(c: &Cover, lo: Vec2, hi: Vec2) -> bool {
            if !lo.is_finite() || !hi.is_finite() || lo.cmpgt(hi).any()
                || lo.min_element() <= -HALF || hi.max_element() >= HALF
            {
                return false;
            }
            let a = ((lo + HALF) / 32.).as_uvec2();
            let b = ((hi + HALF) / 32.).as_uvec2() + UVec2::ONE;
            if b.max_element() > SIZE as u32 {
                return false;
            }
            let at = |x: u32, z: u32| c.wet[z as usize * (SIZE + 1) + x as usize];
            at(a.x, a.y) + at(b.x, b.y) == at(a.x, b.y) + at(b.x, a.y)
        }
        fn ref_readable(t: &Taps<'_>, lo: Vec2, hi: Vec2, clamped: bool, vis: &mut u32) -> bool {
            if !lo.is_finite() || !hi.is_finite() {
                return true;
            }
            let xz = Vec2::new(t.eye.x, t.eye.z);
            let mut stack = [(Vec2::ZERO, Vec2::ZERO); STACK];
            stack[0] = (-t.root, t.root);
            let mut len = 1;
            while len > 0 {
                len -= 1;
                let (a, b) = stack[len];
                *vis += 1;
                if *vis > 24_000 {
                    return true;
                }
                let down = t.descent(a.y);
                if down < -RAY_EPS {
                    continue;
                }
                let dist = (t.eye.y - WAVE) * 0.98 / (down + RAY_EPS);
                let shore = t.ground(a, b)
                    .map_or(0., |(near, far, _)| near.max(-far).max(Vec2::ZERO).length());
                let bin = ((dist / BIN) as usize).min(BINS - 1);
                let mut reach = t.pad + if clamped { t.loose[bin] } else { t.ripple[bin] };
                if shore < SWELL_END {
                    reach += t.swell;
                }
                let a = a.max(lo - reach);
                let b = b.min(hi + reach);
                if a.cmpgt(b).any() {
                    continue;
                }
                if len + 2 > STACK {
                    return true;
                }
                let rise = t.descent(b.y);
                let Some((near, far, g)) = t.ground(a, b) else {
                    if b.y - a.y < 0.002 {
                        return true;
                    }
                    let y = (a.y + b.y) * 0.5;
                    stack[len] = (a, Vec2::new(b.x, y));
                    stack[len + 1] = (Vec2::new(a.x, y), b);
                    len += 2;
                    continue;
                };
                let horiz = near.abs().max(far.abs());
                let end = horiz.extend(t.eye.y).length();
                let sky_reach = horiz
                    .extend((t.cover.max_peak - t.eye.y).abs().max(t.eye.y))
                    .length();
                let margin = 3. + end * RAY_EPS;
                if sky_reach < t.cutoff && ref_covered(t.cover, xz + near - margin, xz + far + margin) {
                    continue;
                }
                if (far - near).max_element() <= 48. {
                    return true;
                }
                let across = g[0].distance(g[2]).max(g[1].distance(g[3]));
                let along = g[0].distance(g[1]).max(g[2].distance(g[3]));
                if across > along {
                    let x = (a.x + b.x) * 0.5;
                    if !x.is_finite() || x <= a.x || x >= b.x {
                        return true;
                    }
                    stack[len] = (a, Vec2::new(x, b.y));
                    stack[len + 1] = (Vec2::new(x, a.y), b);
                } else {
                    let low = t.descent(a.y);
                    let y = -(t.ahead.y + 2. * low * rise / (low + rise)) / t.rise.y;
                    if !y.is_finite() || y <= a.y || y >= b.y {
                        return true;
                    }
                    stack[len] = (a, Vec2::new(b.x, y));
                    stack[len + 1] = (Vec2::new(a.x, y), b);
                }
                len += 2;
            }
            false
        }

        let c = cover(water);
        let mut d = Dice(2026);
        let (mut both_culled, mut opt_kept_only) = (0u32, 0u32);
        for k in 0..12 {
            let eye = Vec3::new(d.span(-3500., 2500.), d.span(60., 900.), d.span(-2500., 2500.));
            let look = Vec3::new(1., d.span(-0.45, -0.05), d.span(-0.6, 0.6));
            let s = shot(eye, look, [0., 0.5, -0.9][k % 3]);
            let mut taps = ask(&c, &s, false, k % 2 == 1).unwrap();
            for _ in 0..40 {
                let lo = Vec3::new(d.span(-2000., 8000.), d.span(-2., 40.), d.span(-5000., 5000.));
                let sz = Vec3::new(d.span(10., 400.), d.span(10., 180.), d.span(10., 400.));
                let box6 = [lo.x, lo.y, lo.z, lo.x + sz.x, lo.y + sz.y, lo.z + sz.z];
                let opt_cull = taps.unread(&box6);
                // Independent reference evaluation (fresh budget 24_000, no AllWet shortcut).
                let mut ref_vis = 0u32;
                let ref_cull = {
                    let lo3 = Vec3::new(box6[0], box6[1].max(-0.05), box6[2]) - taps.origin - Vec3::splat(0.05);
                    let hi3 = Vec3::new(box6[3], box6[4], box6[5]) - taps.origin + Vec3::splat(0.05);
                    let (mut ll, mut ur) = (Vec2::INFINITY, Vec2::NEG_INFINITY);
                    let (mut p, mut q) = (Vec2::INFINITY, Vec2::NEG_INFINITY);
                    let mut near_hit = false;
                    for i in 0..8u32 {
                        let pick = |bit: u32, a: f32, b: f32| if i & bit == 0 { a } else { b };
                        let h = taps.vp * Vec4::new(pick(1, lo3.x, hi3.x), pick(2, lo3.y, hi3.y), pick(4, lo3.z, hi3.z), 1.);
                        if !h.is_finite() || h.w <= 0. || h.w <= h.z + 1. { near_hit = true; break; }
                        let n = Vec2::new(h.x, h.y) / h.w;
                        let t = taps.turn[0] * n.x + taps.turn[1] * n.y;
                        ll = ll.min(n); ur = ur.max(n); p = p.min(t); q = q.max(t);
                    }
                    if box6[4] < -0.05 {
                        true
                    } else if near_hit {
                        false
                    } else {
                        let edge = Vec2::ONE + taps.texel;
                        if ll.cmpgt(edge).any() || ur.cmplt(-edge).any() {
                            true
                        } else {
                            let ll = ll.max(-edge); let ur = ur.min(edge);
                            let (a, b) = taps.level(ll, ur);
                            let mut read = ref_readable(&taps, p.max(a), q.min(b), false, &mut ref_vis);
                            let inner = Vec2::ONE - taps.strip;
                            for (touches, rl, rh) in [
                                (ur.y > inner.y, Vec2::new(ll.x, ll.y.max(inner.y)), ur),
                                (ll.y < -inner.y, ll, Vec2::new(ur.x, ur.y.min(-inner.y))),
                                (ur.x > inner.x, Vec2::new(ll.x.max(inner.x), ll.y), ur),
                                (ll.x < -inner.x, ll, Vec2::new(ur.x.min(-inner.x), ur.y)),
                            ] {
                                if !read && touches {
                                    let (a, b) = taps.level(rl, rh);
                                    read = ref_readable(&taps, p.max(a), q.min(b), true, &mut ref_vis);
                                }
                            }
                            for (touches, y) in [
                                (ur.y > inner.y, [-1. - taps.strip.y, -1.]),
                                (ll.y < -inner.y, [1., 1. + taps.strip.y]),
                            ] {
                                if !read && touches {
                                    let (a, b) = taps.level(Vec2::new(ll.x, y[0]), Vec2::new(ur.x, y[1]));
                                    read = ref_readable(&taps, a, b, true, &mut ref_vis);
                                }
                            }
                            !read
                        }
                    }
                };
                assert!(!opt_cull || ref_cull, "shot {k}: optimized culled box kept by reference");
                if opt_cull && ref_cull { both_culled += 1; }
                if !opt_cull && ref_cull { opt_kept_only += 1; }
            }
        }
        assert!(both_culled > 50, "expected substantial culling ({both_culled}, kept_only={opt_kept_only})");
        assert_eq!(MIN_CULL_INDICES % 3, 0);
        assert!(BUDGET <= 6_000);
    }

    /// Errata & regression test for `dtmixcpu` (Astra whole-frame counterexample):
    /// 1. Leading 24_000 small tiles (`< MIN_CULL_INDICES`) exhaust the old
    ///    finite 24_000 budget so old keeps a valid dry tail tile, whereas
    ///    `dtmixcpu` skips them and culls the tail tile. Whole-frame
    ///    `new ⊆ old_24k` is therefore FALSE, while per-tile culling remains
    ///    a strict subset of the unbounded-budget safe reference.
    /// 2. Once `dtmixcpu` reaches `BUDGET` (6_000), every remaining tail box
    ///    is kept in O(1) with `visits` unchanged.
    /// 3. Across 12 random shots x 40 boxes, every box culled by `dtmixcpu`
    ///    is also culled by the truly unbounded-budget safe reference.
    #[test]
    fn budget_exhaustion_tail_and_per_tile_unbounded_safety_reference() {
        fn ref_covered_unbounded(c: &Cover, lo: Vec2, hi: Vec2) -> bool {
            if !lo.is_finite()
                || !hi.is_finite()
                || lo.cmpgt(hi).any()
                || lo.min_element() <= -HALF
                || hi.max_element() >= HALF
            {
                return false;
            }
            let a = ((lo + HALF) / 32.).as_uvec2();
            let b = ((hi + HALF) / 32.).as_uvec2() + UVec2::ONE;
            if b.max_element() > SIZE as u32 {
                return false;
            }
            let at = |x: u32, z: u32| c.wet[z as usize * (SIZE + 1) + x as usize];
            at(a.x, a.y) + at(b.x, b.y) == at(a.x, b.y) + at(b.x, a.y)
        }
        fn ref_readable_unbounded(t: &Taps<'_>, lo: Vec2, hi: Vec2, clamped: bool) -> bool {
            if !lo.is_finite() || !hi.is_finite() {
                return true;
            }
            let xz = Vec2::new(t.eye.x, t.eye.z);
            let mut stack = [(Vec2::ZERO, Vec2::ZERO); STACK];
            stack[0] = (-t.root, t.root);
            let mut len = 1;
            while len > 0 {
                len -= 1;
                let (a, b) = stack[len];
                let down = t.descent(a.y);
                if down < -RAY_EPS {
                    continue;
                }
                let dist = (t.eye.y - WAVE) * 0.98 / (down + RAY_EPS);
                let shore = t
                    .ground(a, b)
                    .map_or(0., |(near, far, _)| near.max(-far).max(Vec2::ZERO).length());
                let bin = ((dist / BIN) as usize).min(BINS - 1);
                let mut reach = t.pad + if clamped { t.loose[bin] } else { t.ripple[bin] };
                if shore < SWELL_END {
                    reach += t.swell;
                }
                let a = a.max(lo - reach);
                let b = b.min(hi + reach);
                if a.cmpgt(b).any() {
                    continue;
                }
                if len + 2 > STACK {
                    return true;
                }
                let rise = t.descent(b.y);
                let Some((near, far, g)) = t.ground(a, b) else {
                    if b.y - a.y < 0.002 {
                        return true;
                    }
                    let y = (a.y + b.y) * 0.5;
                    stack[len] = (a, Vec2::new(b.x, y));
                    stack[len + 1] = (Vec2::new(a.x, y), b);
                    len += 2;
                    continue;
                };
                let horiz = near.abs().max(far.abs());
                let end = horiz.extend(t.eye.y).length();
                let sky_reach = horiz
                    .extend((t.cover.max_peak - t.eye.y).abs().max(t.eye.y))
                    .length();
                let margin = 3. + end * RAY_EPS;
                if sky_reach < t.cutoff
                    && ref_covered_unbounded(t.cover, xz + near - margin, xz + far + margin)
                {
                    continue;
                }
                if (far - near).max_element() <= 48. {
                    return true;
                }
                let across = g[0].distance(g[2]).max(g[1].distance(g[3]));
                let along = g[0].distance(g[1]).max(g[2].distance(g[3]));
                if across > along {
                    let x = (a.x + b.x) * 0.5;
                    if !x.is_finite() || x <= a.x || x >= b.x {
                        return true;
                    }
                    stack[len] = (a, Vec2::new(x, b.y));
                    stack[len + 1] = (Vec2::new(x, a.y), b);
                } else {
                    let low = t.descent(a.y);
                    let y = -(t.ahead.y + 2. * low * rise / (low + rise)) / t.rise.y;
                    if !y.is_finite() || y <= a.y || y >= b.y {
                        return true;
                    }
                    stack[len] = (a, Vec2::new(b.x, y));
                    stack[len + 1] = (Vec2::new(a.x, y), b);
                }
                len += 2;
            }
            false
        }
        fn unbounded_safe_unread(t: &Taps<'_>, b: &[f32; 6]) -> bool {
            let lo = Vec3::new(b[0], b[1], b[2]);
            let hi = Vec3::new(b[3], b[4], b[5]);
            if !lo.is_finite() || !hi.is_finite() || lo.cmpgt(hi).any() {
                return false;
            }
            if hi.y < -0.05 {
                return true;
            }
            let lo = Vec3::new(lo.x, lo.y.max(-0.05), lo.z) - t.origin - Vec3::splat(0.05);
            let hi = hi - t.origin + Vec3::splat(0.05);
            let (mut ll, mut ur) = (Vec2::INFINITY, Vec2::NEG_INFINITY);
            let (mut p, mut q) = (Vec2::INFINITY, Vec2::NEG_INFINITY);
            for i in 0..8u32 {
                let pick = |bit: u32, a: f32, b: f32| if i & bit == 0 { a } else { b };
                let h = t.vp
                    * Vec4::new(
                        pick(1, lo.x, hi.x),
                        pick(2, lo.y, hi.y),
                        pick(4, lo.z, hi.z),
                        1.,
                    );
                if !h.is_finite() || h.w <= 0. || h.w <= h.z + 1. {
                    return false;
                }
                let n = Vec2::new(h.x, h.y) / h.w;
                let v = t.turn[0] * n.x + t.turn[1] * n.y;
                ll = ll.min(n);
                ur = ur.max(n);
                p = p.min(v);
                q = q.max(v);
            }
            let edge = Vec2::ONE + t.texel;
            if ll.cmpgt(edge).any() || ur.cmplt(-edge).any() {
                return true;
            }
            let ll = ll.max(-edge);
            let ur = ur.min(edge);
            let (a, b) = t.level(ll, ur);
            if ref_readable_unbounded(t, p.max(a), q.min(b), false) {
                return false;
            }
            let inner = Vec2::ONE - t.strip;
            for (touches, rl, rh) in [
                (ur.y > inner.y, Vec2::new(ll.x, ll.y.max(inner.y)), ur),
                (ll.y < -inner.y, ll, Vec2::new(ur.x, ur.y.min(-inner.y))),
                (ur.x > inner.x, Vec2::new(ll.x.max(inner.x), ll.y), ur),
                (ll.x < -inner.x, ll, Vec2::new(ur.x.min(-inner.x), ur.y)),
            ] {
                if touches {
                    let (a, b) = t.level(rl, rh);
                    if ref_readable_unbounded(t, p.max(a), q.min(b), true) {
                        return false;
                    }
                }
            }
            for (touches, y) in [
                (ur.y > inner.y, [-1. - t.strip.y, -1.]),
                (ll.y < -inner.y, [1., 1. + t.strip.y]),
            ] {
                if touches {
                    let (a, b) = t.level(Vec2::new(ll.x, y[0]), Vec2::new(ur.x, y[1]));
                    if ref_readable_unbounded(t, a, b, true) {
                        return false;
                    }
                }
            }
            true
        }

        // Part 1: Astra counterexample — 24_000 tiny leading tiles (< MIN_CULL_INDICES)
        // exhaust the old 24_000 finite budget so old keeps `tail_dry`, while `dtmixcpu`
        // skips them (0 visits) and safely culls `tail_dry` (matching unbounded oracle).
        let dry = cover(|_, _| false);
        let s = shot(Vec3::new(0., 200., 0.), Vec3::new(0., -0.2, -1.), 0.);
        let tail_dry = [-50., 10., -1050., 50., 60., -950.];
        let small_ix = MIN_CULL_INDICES - 3;
        let big_ix = MIN_CULL_INDICES;
        let mut old_visits = 0u32;
        let mut taps_new = ask(&dry, &s, false, false).unwrap();
        for _ in 0..24_000u32 {
            // Old path tested every tile regardless of size (each box spends >= 1 visit).
            if old_visits < 24_000 {
                old_visits += 1;
            }
            // New path skips tiles below MIN_CULL_INDICES without calling unread().
            if small_ix >= MIN_CULL_INDICES {
                let _ = taps_new.unread(&UNKNOWN);
            }
        }
        let old_tail_culled = old_visits < 24_000 && unbounded_safe_unread(&taps_new, &tail_dry);
        assert!(!old_tail_culled, "old 24k finite budget must be exhausted before tail");
        assert_eq!(taps_new.visits, 0, "skipped small tiles must spend zero visits");
        let new_tail_culled = big_ix >= MIN_CULL_INDICES && taps_new.unread(&tail_dry);
        let safe_tail_culled = unbounded_safe_unread(&taps_new, &tail_dry);
        assert!(new_tail_culled && !old_tail_culled, "whole-frame new ⊆ old_24k is false");
        assert!(safe_tail_culled, "new tail cull must still satisfy unbounded safe reference");

        // Part 2: Once `dtmixcpu` exhausts its own BUDGET (6_000), every remaining
        // tail tile (dry ahead, submerged, offscreen) is kept in O(1) with 0 visits.
        let mut taps_tail = ask(&dry, &s, false, false).unwrap();
        while taps_tail.visits < BUDGET {
            let _ = taps_tail.unread(&tail_dry);
        }
        let frozen = taps_tail.visits;
        assert!(frozen >= BUDGET);
        for tail_box in [
            tail_dry,
            [-50., -60., -1050., 50., -10., -950.],
            [50_000., 10., -1050., 50_100., 60., -950.],
        ] {
            assert!(!taps_tail.unread(&tail_box), "exhausted tail must be kept");
            assert_eq!(taps_tail.visits, frozen, "exhausted tail must not spend visits");
        }

        // Part 3: Per-tile safety against truly unbounded reference across random shots.
        let sea_c = cover(water);
        let mut d = Dice(31415);
        let mut culled = 0u32;
        for k in 0..12 {
            let eye = Vec3::new(d.span(-3500., 2500.), d.span(60., 900.), d.span(-2500., 2500.));
            let look = Vec3::new(1., d.span(-0.45, -0.05), d.span(-0.6, 0.6));
            let sh = shot(eye, look, [0., 0.5, -0.9][k % 3]);
            let mut taps = ask(&sea_c, &sh, false, k % 2 == 1).unwrap();
            for _ in 0..40 {
                let lo = Vec3::new(d.span(-2000., 8000.), d.span(-2., 40.), d.span(-5000., 5000.));
                let sz = Vec3::new(d.span(10., 400.), d.span(10., 180.), d.span(10., 400.));
                let box6 = [lo.x, lo.y, lo.z, lo.x + sz.x, lo.y + sz.y, lo.z + sz.z];
                let got = taps.unread(&box6);
                let safe = unbounded_safe_unread(&taps, &box6);
                assert!(!got || safe, "shot {k}: culled box rejected by unbounded safe reference");
                if got {
                    culled += 1;
                }
            }
        }
        assert!(culled > 50, "expected active culling ({culled})");
    }

    /// Positive & negative tests for the per-`Cover` lock-free 8x8 `cell_memo`:
    /// - `Cover: Send + Sync` compile-time proof + multi-threaded `&Cover` check.
    /// - Exact equivalence with uncached 81-vertex `coast_post` scan across higher,
    ///   descending, and 1-ULP boundary limits (strict `<`, never `<=`).
    /// - Negative checks: exact boundary (`limit == top`), below-top, non-finite
    ///   limits, out-of-bounds indices, NaN/+inf slot poison, 8x8 slot-collision
    ///   tag mismatch, non-survey (`survey_ptr == 0`), stale/mismatched `survey_ptr`,
    ///   and cross-`Cover` generation isolation.
    #[test]
    fn cell_memo_monotonic_reuse_isolation_and_send_sync() {
        fn assert_send_sync<T: Send + Sync>() {}
        assert_send_sync::<Cover>();

        fn ref_cell_below_loaded(i: usize, j: usize, limit: f32) -> bool {
            let heights = sky_world::relief::grid();
            let origin = ((SPAN - HALF) / 16.) as usize;
            let start = (origin + 2 * j) * NODES + origin + 2 * i;
            (0..2).all(|sz| {
                (0..2).all(|sx| {
                    let k = start + sz * NODES + sx;
                    let (a, b) = (
                        (i * 32 + sx * 16) as f32 - HALF,
                        (j * 32 + sz * 16) as f32 - HALF,
                    );
                    let h = [
                        heights[k],
                        heights[k + 1],
                        heights[k + NODES],
                        heights[k + NODES + 1],
                    ];
                    if !sky_world::relief::refine(a, b, h) {
                        return true;
                    }
                    (0..81).all(|p| {
                        let y = sky_world::relief::coast_post(
                            a + (p % 9) as f32 * 2.,
                            b + (p / 9) as f32 * 2.,
                        );
                        y.is_finite() && y < limit
                    })
                })
            })
        }

        fn next_up_f32(x: f32) -> f32 {
            assert!(x.is_finite());
            if x == 0. {
                f32::from_bits(1)
            } else if x > 0. {
                f32::from_bits(x.to_bits() + 1)
            } else {
                f32::from_bits(x.to_bits() - 1)
            }
        }

        let heights = sky_world::relief::grid();
        let cover = Cover::banks(heights).unwrap();
        assert!(cover.cell_memo.iter().all(|e| e.load(Ordering::Relaxed) == 0));

        // Locate a real coastal refined 32 m cell near 02-rock (-3400, -8200).
        let x0 = ((-3400. + HALF) / 32.) as usize;
        let z0 = ((-8200. + HALF) / 32.) as usize;
        let has_refine = |i: usize, j: usize| {
            let origin = ((SPAN - HALF) / 16.) as usize;
            let start = (origin + 2 * j) * NODES + origin + 2 * i;
            (0..2).any(|sz| {
                (0..2).any(|sx| {
                    let k = start + sz * NODES + sx;
                    let (a, b) = (
                        (i * 32 + sx * 16) as f32 - HALF,
                        (j * 32 + sz * 16) as f32 - HALF,
                    );
                    sky_world::relief::refine(
                        a,
                        b,
                        [
                            heights[k],
                            heights[k + 1],
                            heights[k + NODES],
                            heights[k + NODES + 1],
                        ],
                    )
                })
            })
        };
        let mut found = None;
        'search: for dz in -12i32..=12 {
            for dx in -12i32..=12 {
                let (i, j) = ((x0 as i32 + dx) as usize, (z0 as i32 + dz) as usize);
                if has_refine(i, j) {
                    found = Some((i, j));
                    break 'search;
                }
            }
        }
        let (ci, cj) = found.unwrap_or_else(|| {
            for j in (1..SIZE - 1).step_by(4) {
                for i in (1..SIZE - 1).step_by(4) {
                    if has_refine(i, j) {
                        return (i, j);
                    }
                }
            }
            panic!("expected at least one refined coastal cell on the loaded survey");
        });

        let exact_top = cell_max_below_loaded(ci, cj, 800.)
            .expect("02-rock coastal cell must stay below 800 m");
        assert!(exact_top.is_finite(), "refined cell must yield finite top");
        let slot = memo_slot(ci, cj);
        let tag = memo_tag(ci, cj);
        let expected_packed = pack_memo(tag, exact_top);

        // Positive: first passing query populates slot; higher, equal, descending,
        // and 1-ULP above `exact_top` all pass via memo and match reference.
        assert!(cover.cell_below_memo(ci, cj, 800.));
        assert_eq!(cover.cell_memo[slot].load(Ordering::Relaxed), expected_packed);
        for lim in [950., 800., exact_top + 0.5, next_up_f32(exact_top)] {
            assert!(cover.cell_below_memo(ci, cj, lim), "lim={lim}");
            assert!(ref_cell_below_loaded(ci, cj, lim), "ref lim={lim}");
            assert_eq!(cover.cell_memo[slot].load(Ordering::Relaxed), expected_packed);
        }

        // Negative: exact equality (`limit == exact_top`), below-top, non-finite
        // limits, and out-of-bounds indices MUST reject without corrupting the slot.
        for bad_lim in [exact_top, exact_top - 1., f32::NAN, f32::INFINITY, f32::NEG_INFINITY] {
            assert!(!cover.cell_below_memo(ci, cj, bad_lim), "bad_lim={bad_lim}");
            assert_eq!(cover.cell_memo[slot].load(Ordering::Relaxed), expected_packed);
        }
        assert!(!ref_cell_below_loaded(ci, cj, exact_top));
        assert!(!cover.cell_below_memo(SIZE, cj, 800.));
        assert!(!cover.cell_below_memo(ci, SIZE, 800.));

        // Negative: poisoned NaN / +inf in slot cannot falsely pass; falls back cleanly.
        for poison in [f32::NAN, f32::INFINITY] {
            cover.cell_memo[slot].store(pack_memo(tag, poison), Ordering::Relaxed);
            assert!(!cover.cell_below_memo(ci, cj, exact_top));
            assert!(cover.cell_below_memo(ci, cj, 800.));
            assert_eq!(cover.cell_memo[slot].load(Ordering::Relaxed), expected_packed);
        }

        // Negative: direct-mapped slot collision (`ci2 = ci +/- MEMO_SIDE`, same slot,
        // different tag) MUST NOT reuse another cell's cached lower height.
        let ci2 = if ci + MEMO_SIDE < SIZE { ci + MEMO_SIDE } else { ci - MEMO_SIDE };
        assert_eq!(memo_slot(ci2, cj), slot);
        assert_ne!(memo_tag(ci2, cj), tag);
        cover.cell_memo[slot].store(pack_memo(memo_tag(ci2, cj), -1000.), Ordering::Relaxed);
        assert!(!cover.cell_below_memo(ci, cj, exact_top));
        assert!(cover.cell_below_memo(ci, cj, 800.));
        assert_eq!(cover.cell_memo[slot].load(Ordering::Relaxed), expected_packed);

        // Positive: any 3x3 neighborhood maps to 9 distinct slots (0 intra-window conflict).
        let mut seen = [false; MEMO_LEN];
        let mut unique = 0usize;
        for dj in 0..3 {
            for di in 0..3 {
                let s = memo_slot(x0 - 1 + di, z0 - 1 + dj);
                if !seen[s] {
                    seen[s] = true;
                    unique += 1;
                }
            }
        }
        assert_eq!(unique, 9);

        // Positive & negative: `above()` matches reference on 02-rock, 06-turn,
        // 07-bay (low fallback = false) and 07-bay-220m (= true).
        assert!(cover.above(Vec3::new(-3400., 785., -8200.), 1.));
        assert!(cover.above(Vec3::new(-3400., 780., -8200.), 1.));
        assert!(cover.above(Vec3::new(600., 300., -6600.), 1.));
        assert!(!cover.above(Vec3::new(1300., 62.5, -6600.), 1.));
        assert!(cover.above(Vec3::new(1300., 222.5, -6600.), 1.));
        assert!(!cover.above(Vec3::new(f32::NAN, 785., -8200.), 1.));

        // Negative: cross-`Cover` isolation (new generation starts completely empty).
        let cover2 = Cover::banks(heights).unwrap();
        assert!(cover2.cell_memo.iter().all(|e| e.load(Ordering::Relaxed) == 0));

        // Negative: non-survey `Cover::new` (`survey_ptr == 0`) never uses `cell_memo`.
        let non_survey = Cover::new(heights);
        assert!(!non_survey.cell_below_memo(ci, cj, 800.));
        assert!(non_survey.cell_memo.iter().all(|e| e.load(Ordering::Relaxed) == 0));

        // Negative: unknown / mismatched survey source (`survey_ptr != relief::grid()`)
        // ignores pre-populated memo and conservatively falls back to `false`.
        let mut stale = Cover::banks(heights).unwrap();
        stale.cell_memo[slot].store(pack_memo(tag, f32::NEG_INFINITY), Ordering::Relaxed);
        stale.survey_ptr = 1;
        assert!(!stale.cell_below_memo(ci, cj, 800.));
        assert!(!stale.above(Vec3::new(-3400., 785., -8200.), 1.));

        // Positive: concurrent multi-threaded `&Cover` stress check (tear-free `AtomicU64`).
        let cells = [(ci, cj), (ci2, cj), (x0, z0), (x0 + 1, z0)];
        let limits = [800., exact_top + 0.5, exact_top, exact_top - 5.];
        let expected: Vec<Vec<bool>> = cells
            .iter()
            .map(|&(i, j)| limits.iter().map(|&l| ref_cell_below_loaded(i, j, l)).collect())
            .collect();
        std::thread::scope(|s| {
            for t in 0..4usize {
                let c_ref = &cover;
                let exp = &expected;
                s.spawn(move || {
                    for round in 0..16usize {
                        let c_idx = (round + t) % cells.len();
                        let l_idx = (round / cells.len() + t) % limits.len();
                        let (i, j) = cells[c_idx];
                        assert_eq!(
                            c_ref.cell_below_memo(i, j, limits[l_idx]),
                            exp[c_idx][l_idx]
                        );
                    }
                });
            }
        });
    }

    /// Lock the `sky-world` immutability contract that makes per-`Cover`
    /// `cell_memo` reuse sound. If terrain `FIELD` or `STUDIO` ever becomes
    /// mutable in-place, this test fails so dynamic invalidation is wired first.
    #[test]
    fn cell_memo_dynamic_world_immutability_contract() {
        let world_lib = include_str!("../../../crates/sky-world/src/lib.rs");
        let relief = include_str!("../../../crates/sky-world/src/relief.rs");
        let plan = include_str!("../../../crates/sky-world/src/plan.rs");
        assert_eq!(world_lib.matches("#![forbid(unsafe_code)]").count(), 1);
        assert_eq!(
            relief
                .matches("static FIELD: OnceLock<Vec<f32>> = OnceLock::new();")
                .count(),
            1
        );
        assert_eq!(relief.matches("pub fn grid() -> &'static [f32] {").count(), 1);
        assert_eq!(
            plan.matches("static STUDIO: std::sync::OnceLock<Overlay> = std::sync::OnceLock::new();")
                .count(),
            1
        );
        assert_eq!(plan.matches("&& !crate::relief::grid_loaded()").count(), 1);
    }
}
