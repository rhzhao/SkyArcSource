//! Conservative sun-space scissor for Original A's foliage depth map (`leafDepth`).
//!
//! Strictly preserves Original A's `LeafKey`, snapped `leaf_center`, geometry and shaders.
//! Every active `textureSampleCompareLevel(leafDepth, ...)` call in the native Apple shader
//! suite occurs in `canopy_visibility()` (`lighting.wgsl`), guarded by:
//!   - `g.origin.w <= 0.5` (excludes planar reflections; RT reflections never call it),
//!   - `dist < CROWN_END` (1240 m from the main camera `eye`),
//!   - `p.y <= 1450.0` m,
//!   - main-pass rasterized pixels inside the main camera frustum (`v.vp`), plus `tree_fs`'s
//!     ellipsoid reconstruction shift `|(point - s.n) * scale| <= CROWN_SHIFT` (52 m).
//!
//! Projecting the exact Minkowski sum `(Frustum ∩ Ball(eye, CROWN_END)) ⊕ Ball(0, MARGIN)`
//! onto the orthogonal sun plane `(right, up)` yields a tight, mathematically conservative
//! scissor rect in `[0, 3072]^2`. Depth along `sun` is unconstrained, so off-screen shadow
//! casters remain intact.
use glam::{Mat4, Vec3, Vec4};
use metal::MTLScissorRect;

/// Side length of `self.foliage` (1 m per texel, half-extent 1536 m in `leaf_space`).
pub(crate) const SIDE: u32 = 3072;
const HALF_SIDE: f32 = 1536.;
/// Matches `grove.wgsl` `const CROWN_END:f32=1240.;` and `lighting.wgsl` `dist>=CROWN_END`.
const CROWN_END: f32 = 1240.;
/// Matches `lighting.wgsl` `p.y>1450.`.
const MAX_RECEIVER_Y: f32 = 1450.;
/// Strict global upper bound on `|(point - s.n) * scale|` in `tree_fs` (`grove.wgsl`),
/// including wind flex and grazing overhead corners (analytic worst case 50.51 m).
const CROWN_SHIFT: f32 = 52.;
/// Bilinear 2x2 PCF footprint (±1 texel, conservatively 2 m) + numerical guard (2 m).
const FILTER_MARGIN: f32 = 4.;
const MARGIN: f32 = CROWN_SHIFT + FILTER_MARGIN;
/// Strict upper bound on `leaf_vs` vertex offset from root (`<= 38 m`) plus tile refinement slack.
const TREE_CAST: f32 = 64.;
/// Padding absorbed into the rendered rect so 1–2 frames of flight stay inside the same `LeafKey`.
const PAD_DAY: u32 = 32;
const PAD_DUSK: u32 = 128;
/// First same-key rotation miss expands generously; the next escalates to `Rect::FULL` so a
/// stationary orbiting camera never thrashes.
const PAD_ESCALATE: u32 = 256;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) struct Rect {
    pub x0: u32,
    pub y0: u32,
    pub x1: u32,
    pub y1: u32,
}

impl Rect {
    pub(crate) const EMPTY: Self = Self { x0: 0, y0: 0, x1: 0, y1: 0 };
    pub(crate) const FULL: Self = Self { x0: 0, y0: 0, x1: SIDE, y1: SIDE };

    pub(crate) fn is_empty(self) -> bool {
        self.x0 >= self.x1 || self.y0 >= self.y1
    }

    pub(crate) fn contains(self, inner: Self) -> bool {
        inner.is_empty()
            || (!self.is_empty()
                && self.x0 <= inner.x0
                && self.y0 <= inner.y0
                && inner.x1 <= self.x1
                && inner.y1 <= self.y1)
    }

    pub(crate) fn padded(self, pad: u32) -> Self {
        if self.is_empty() {
            return Self::EMPTY;
        }
        Self {
            x0: self.x0.saturating_sub(pad),
            y0: self.y0.saturating_sub(pad),
            x1: self.x1.saturating_add(pad).min(SIDE),
            y1: self.y1.saturating_add(pad).min(SIDE),
        }
    }

    /// Snap outward to 32-texel Metal TBDR tile boundaries (`3072 = 96 * 32`).
    pub(crate) fn aligned(self) -> Self {
        if self.is_empty() {
            return Self::EMPTY;
        }
        Self {
            x0: self.x0 & !31,
            y0: self.y0 & !31,
            x1: ((self.x1.saturating_add(31)) & !31).min(SIDE),
            y1: ((self.y1.saturating_add(31)) & !31).min(SIDE),
        }
    }

    pub(crate) fn to_mtl(self) -> MTLScissorRect {
        MTLScissorRect {
            x: u64::from(self.x0),
            y: u64::from(self.y0),
            width: u64::from(self.x1.saturating_sub(self.x0)),
            height: u64::from(self.y1.saturating_sub(self.y0)),
        }
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub(crate) struct State {
    pub valid: Option<Rect>,
    pub same_key_misses: u8,
}

impl State {
    /// Decide whether `Foliage sunlight` must redraw and which scissor rect to render.
    /// Returns `None` when `need` is empty (no receiver can sample `leafDepth`) or when the
    /// cached `LeafKey` and previously rendered `valid` region already cover `need`.
    pub(crate) fn plan(&mut self, need: Rect, key_hit: bool, clear: bool, forced: bool) -> Option<Rect> {
        if need.is_empty() {
            return None;
        }
        if !forced && key_hit && self.valid.is_some_and(|v| v.contains(need)) {
            return None;
        }
        let draw = if !key_hit || forced {
            self.same_key_misses = 0;
            let pad = if clear { PAD_DUSK } else { PAD_DAY };
            need.padded(pad).aligned()
        } else {
            self.same_key_misses = self.same_key_misses.saturating_add(1);
            if self.same_key_misses == 1 {
                need.padded(PAD_ESCALATE).aligned()
            } else {
                Rect::FULL
            }
        };
        Some(draw)
    }
}

/// Same orthogonal sun basis as `leaf_space()` in `lighting.wgsl` and `frame::leaf_center`.
fn sun_basis(sun: Vec3) -> Option<(Vec3, Vec3)> {
    let cross = sun.cross(Vec3::Y);
    if !cross.is_finite() || cross.length_squared() < 1e-8 {
        return None;
    }
    let right = cross.normalize();
    let up = right.cross(sun);
    if !up.is_finite() || up.length_squared() < 0.5 {
        return None;
    }
    Some((right, up))
}

fn unproject_ray(inv: Mat4, eye: Vec3, nx: f32, ny: f32) -> Option<Vec3> {
    let a = inv * Vec4::new(nx, ny, 1., 1.);
    let b = inv * Vec4::new(nx, ny, 0.5, 1.);
    if !(a.is_finite() && b.is_finite()) || a.w <= 1e-6 || b.w <= 1e-6 {
        return None;
    }
    let pa = a.truncate() / a.w;
    let pb = b.truncate() / b.w;
    let da = pa - eye;
    let db = pb - eye;
    if !(da.is_finite() && db.is_finite()) || db.length_squared() <= da.length_squared() {
        return None;
    }
    let dir = (pb - pa).try_normalize()?;
    let da_dir = da.try_normalize()?;
    if dir.dot(da_dir) < 0.9999 {
        return None;
    }
    Some(dir)
}

/// Exact support function `max_{q in Cone(rays, normals), |q| <= radius} dir.dot(q)`.
fn cone_ball_support(rays: &[Vec3; 4], normals: &[Vec3; 4], radius: f32, dir: Vec3) -> f32 {
    if normals.iter().all(|n| dir.dot(*n) >= -1e-6) {
        return radius;
    }
    let mut best = 0.0f32;
    for r in rays {
        best = best.max(dir.dot(*r));
    }
    for n in normals {
        let proj = dir - *n * dir.dot(*n);
        if let Some(u) = proj.try_normalize() {
            if normals.iter().all(|nj| u.dot(*nj) >= -1e-5) {
                best = best.max(dir.dot(u));
            }
        }
    }
    radius * best
}

/// Compute the conservative sun-space texel rect `[x0..x1) x [y0..y1)` covering every possible
/// `leafDepth` bilinear PCF tap for the current main camera `vp`, local `eye`, world `absolute`,
/// unit `sun`, and snapped `leaf_center`. Falls back to `Rect::FULL` on any non-pinhole or
/// degenerate input.
pub(crate) fn required_rect(
    vp: Mat4,
    eye: Vec3,
    absolute: Vec3,
    sun: Vec3,
    leaf_center: [f32; 4],
) -> Rect {
    if !vp.is_finite()
        || !eye.is_finite()
        || !absolute.is_finite()
        || !sun.is_finite()
        || !leaf_center.iter().all(|v| v.is_finite())
    {
        return Rect::FULL;
    }
    if absolute.y > MAX_RECEIVER_Y + CROWN_END + CROWN_SHIFT {
        return Rect::EMPTY;
    }
    let Some((right, up)) = sun_basis(sun) else {
        return Rect::FULL;
    };
    let m = vp.transpose();
    let raw = [
        m.w_axis + m.x_axis,
        m.w_axis - m.x_axis,
        m.w_axis + m.y_axis,
        m.w_axis - m.y_axis,
    ];
    let mut normals = [Vec3::ZERO; 4];
    let mut plane_slack = 0.0f32;
    for (i, p) in raw.into_iter().enumerate() {
        let len = p.truncate().length();
        if !len.is_finite() || len < 1e-6 {
            return Rect::FULL;
        }
        let n = p.truncate() / len;
        let d = (n.dot(eye) + p.w / len).abs();
        if !d.is_finite() || d > 0.25 {
            return Rect::FULL;
        }
        normals[i] = n;
        plane_slack = plane_slack.max(d);
    }
    if vp.determinant().abs() < 1e-12 {
        return Rect::FULL;
    }
    let inv = vp.inverse();
    if !inv.is_finite() {
        return Rect::FULL;
    }
    let Some(fwd) = unproject_ray(inv, eye, 0., 0.) else {
        return Rect::FULL;
    };
    if !normals.iter().all(|n| n.dot(fwd) > 1e-3) {
        return Rect::FULL;
    }
    let corners = [(-1., -1.), (1., -1.), (1., 1.), (-1., 1.)];
    let mut rays = [Vec3::ZERO; 4];
    for (i, (nx, ny)) in corners.into_iter().enumerate() {
        let Some(r) = unproject_ray(inv, eye, nx, ny) else {
            return Rect::FULL;
        };
        if r.dot(fwd) <= 0.05 || !normals.iter().all(|n| n.dot(r) >= -1e-3) {
            return Rect::FULL;
        }
        rays[i] = r;
    }

    let pad = MARGIN + plane_slack;
    let r_pos = cone_ball_support(&rays, &normals, CROWN_END, right) + pad;
    let r_neg = cone_ball_support(&rays, &normals, CROWN_END, -right) + pad;
    let u_pos = cone_ball_support(&rays, &normals, CROWN_END, up) + pad;
    let u_neg = cone_ball_support(&rays, &normals, CROWN_END, -up) + pad;

    // Matches lighting.wgsl:
    //   c.xy = (vec2(dot(right, p), dot(up, p)) - leaf_center.xy) / 1536.
    //   uv   = c.xy * vec2(0.5, -0.5) + 0.5  ->  pixel_x = 1536 + dx, pixel_y = 1536 - dy.
    let er = right.dot(absolute) - leaf_center[0];
    let eu = up.dot(absolute) - leaf_center[1];
    let side_f = SIDE as f32;
    let x0_f = (HALF_SIDE + er - r_neg).floor();
    let x1_f = (HALF_SIDE + er + r_pos).ceil();
    let y0_f = (HALF_SIDE - (eu + u_pos)).floor();
    let y1_f = (HALF_SIDE - (eu - u_neg)).ceil();
    if x1_f <= 0. || x0_f >= side_f || y1_f <= 0. || y0_f >= side_f {
        return Rect::EMPTY;
    }
    Rect {
        x0: x0_f.clamp(0., side_f) as u32,
        y0: y0_f.clamp(0., side_f) as u32,
        x1: x1_f.clamp(0., side_f) as u32,
        y1: y1_f.clamp(0., side_f) as u32,
    }
}

/// Conservative sun-space 2D overlap check for a terrain tile's trees.
/// Depth along `sun` is intentionally ignored so off-screen shadow casters are never dropped.
pub(crate) fn tile_hits_rect(
    tile_center: Vec3,
    tile_radius: f32,
    sun: Vec3,
    leaf_center: [f32; 4],
    rect: Rect,
) -> bool {
    if rect.is_empty() {
        return false;
    }
    let Some((right, up)) = sun_basis(sun) else {
        return true;
    };
    let tx = HALF_SIDE + (right.dot(tile_center) - leaf_center[0]);
    let ty = HALF_SIDE - (up.dot(tile_center) - leaf_center[1]);
    let r = tile_radius + TREE_CAST;
    if !(tx.is_finite() && ty.is_finite() && r.is_finite()) {
        return true;
    }
    tx + r >= rect.x0 as f32
        && tx - r <= rect.x1 as f32
        && ty + r >= rect.y0 as f32
        && ty - r <= rect.y1 as f32
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::period::TimeOfDay;

    fn lcg(seed: &mut u32) -> f32 {
        *seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
        (*seed >> 8) as f32 / 16777216. * 2. - 1.
    }

    fn leaf_pixel(p: Vec3, sun: Vec3, lc: [f32; 4]) -> (f32, f32) {
        let (right, up) = sun_basis(sun).unwrap();
        let dx = right.dot(p) - lc[0];
        let dy = up.dot(p) - lc[1];
        (HALF_SIDE + dx, HALF_SIDE - dy)
    }

    #[test]
    fn constants_match_shaders() {
        let grove = include_str!("../../shaders/grove.wgsl");
        let light = include_str!("lighting.wgsl");
        assert!(grove.contains("const CROWN_END:f32=1240.;"));
        assert!(light.contains("vec4f(delta.xy/1536.,.5-delta.z/4096.,1.)"));
        assert!(light.contains("let uv=c.xy*vec2f(.5,-.5)+.5;"));
        assert!(light.contains("dist>=CROWN_END || p.y>1450. || g.origin.w>.5"));
        assert_eq!(SIDE % 32, 0);
        assert_eq!(SIDE as f32, 2. * HALF_SIDE);
    }

    #[test]
    fn required_rect_contains_every_frustum_point_crown_shift_and_pcf_tap() {
        let mut seed = 247u32;
        for (time, step) in [(TimeOfDay::Day, 12.), (TimeOfDay::Dusk, 120.)] {
            let sun = time.sun();
            for case in 0..40 {
                let yaw = lcg(&mut seed) * std::f32::consts::PI;
                let pitch = lcg(&mut seed) * 1.1;
                let roll = lcg(&mut seed) * 0.8;
                let fov = [39f32, 43., 60., 85.][case % 4].to_radians();
                let aspect = [2853. / 2007., 1.6, 1.0][case % 3];
                let eye_local = Vec3::new(lcg(&mut seed) * 30., lcg(&mut seed) * 20., lcg(&mut seed) * 30.);
                let origin = Vec3::new(lcg(&mut seed) * 4000., 50. + (lcg(&mut seed) + 1.) * 400., lcg(&mut seed) * 4000.);
                let absolute = origin + eye_local;
                let rot = glam::Quat::from_rotation_y(yaw)
                    * glam::Quat::from_rotation_x(pitch)
                    * glam::Quat::from_rotation_z(roll);
                let vp = Mat4::perspective_infinite_reverse_rh(fov, aspect, 0.55)
                    * Mat4::from_rotation_translation(rot, eye_local).inverse();
                let lc = super::super::frame::leaf_center(sun, absolute, step);
                let rect = required_rect(vp, eye_local, absolute, sun, lc);
                assert!(!rect.is_empty());
                if case % 4 == 0 {
                    let area = (rect.x1 - rect.x0) as f32 * (rect.y1 - rect.y0) as f32 / (SIDE * SIDE) as f32;
                    assert!(area < 0.25, "flight rect too large: {area:.3}");
                }
                for _ in 0..300 {
                    let q = Vec3::new(lcg(&mut seed), lcg(&mut seed), lcg(&mut seed)) * CROWN_END;
                    if q.length() > CROWN_END {
                        continue;
                    }
                    let local_p = eye_local + q;
                    let clip = vp * local_p.extend(1.);
                    if clip.w <= 0. || clip.x.abs() > clip.w || clip.y.abs() > clip.w {
                        continue;
                    }
                    let shift = Vec3::new(lcg(&mut seed), lcg(&mut seed), lcg(&mut seed)).normalize_or_zero() * CROWN_SHIFT;
                    let world_p = absolute + q + shift;
                    let (px, py) = leaf_pixel(world_p, sun, lc);
                    // All 4 bilinear PCF taps lie in [floor(px - 0.5), floor(px - 0.5) + 1].
                    let tx0 = (px - 0.5).floor();
                    let tx1 = tx0 + 1.;
                    let ty0 = (py - 0.5).floor();
                    let ty1 = ty0 + 1.;
                    assert!(
                        rect.x0 as f32 <= tx0 && tx1 < rect.x1 as f32
                            && rect.y0 as f32 <= ty0 && ty1 < rect.y1 as f32,
                        "PCF tap ({tx0}..={tx1}, {ty0}..={ty1}) escaped {rect:?}"
                    );
                }
            }
        }
    }

    #[test]
    fn offscreen_shadow_caster_tile_is_never_culled() {
        let sun = TimeOfDay::Day.sun();
        let eye = Vec3::new(1000., 200., -3000.);
        let lc = super::super::frame::leaf_center(sun, eye, 12.);
        let rect = Rect { x0: 1100, y0: 1100, x1: 1900, y1: 1900 };
        // Place a tile 1800 m behind/above along +sun: outside view frustum, casts right into rect!
        let caster_tile = eye + sun * 1800.;
        assert!(tile_hits_rect(caster_tile, 820., sun, lc, rect));
        // A tile 2500 m laterally outside along +right cannot project into rect.
        let (right, _) = sun_basis(sun).unwrap();
        let far_side = eye + right * 2500.;
        assert!(!tile_hits_rect(far_side, 820., sun, lc, rect));
    }

    #[test]
    fn high_altitude_is_empty_and_degenerate_inputs_fall_back_to_full() {
        let sun = TimeOfDay::Day.sun();
        let vp = Mat4::perspective_infinite_reverse_rh(39f32.to_radians(), 1.4, 0.55)
            * Mat4::look_at_rh(Vec3::Z * 30., Vec3::ZERO, Vec3::Y);
        let high = Vec3::new(0., 2800., 0.);
        let lc = super::super::frame::leaf_center(sun, high, 12.);
        assert!(required_rect(vp, Vec3::Z * 30., high, sun, lc).is_empty());
        // Orthographic or NaN matrix must safely fall back to Rect::FULL.
        let ortho = Mat4::orthographic_rh(-100., 100., -100., 100., 0.1, 1000.);
        assert_eq!(required_rect(ortho, Vec3::ZERO, Vec3::Y * 200., sun, lc), Rect::FULL);
        assert_eq!(required_rect(Mat4::NAN, Vec3::ZERO, Vec3::Y * 200., sun, lc), Rect::FULL);
    }

    #[test]
    fn stationary_orbit_escalates_and_stops_redrawing() {
        let mut st = State::default();
        let r0 = Rect { x0: 1000, y0: 1000, x1: 1800, y1: 1800 };
        let d0 = st.plan(r0, false, false, false).unwrap();
        st.valid = Some(d0);
        // Small jitter inside PAD_DAY is a cache hit.
        let r1 = Rect { x0: 1010, y0: 1005, x1: 1810, y1: 1805 };
        assert_eq!(st.plan(r1, true, false, false), None);
        // First camera turn outside valid escalates to PAD_ESCALATE.
        let r2 = Rect { x0: 1400, y0: 1000, x1: 2200, y1: 1800 };
        let d2 = st.plan(r2, true, false, false).unwrap();
        assert_eq!(d2, r2.padded(PAD_ESCALATE).aligned());
        st.valid = Some(d2);
        // Second turn on the same LeafKey escalates to FULL, ending further redraws.
        let r3 = Rect { x0: 200, y0: 1000, x1: 1000, y1: 1800 };
        let d3 = st.plan(r3, true, false, false).unwrap();
        assert_eq!(d3, Rect::FULL);
        st.valid = Some(d3);
        assert_eq!(st.plan(r0, true, false, false), None);
        assert_eq!(st.plan(r2, true, false, false), None);
    }
}
