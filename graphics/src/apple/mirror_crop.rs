//! Conservative scissor for the planar reflection pass.
//!
//! `sea_fs` samples the mirror at `uv = frag.xy / size` (main-target
//! pixels, y down) plus a bounded perturbation, so the mirror texels that
//! can ever be read are the screen footprint of the sea, grown by that
//! perturbation. The mirror texture has the main target's aspect
//! (`mirror_size`), so a screen uv is also a mirror uv.
//!
//! Proof sketch.
//! 1. Height. Every `sea_vs` vertex has local y = `sea_y + h` with
//!    |h| <= CREST (3.5 m, strong waves included). A rasterised fragment
//!    is a convex combination of its triangle's vertices, so its point P
//!    satisfies P.y <= top = sea_y + CREST. Near-plane clipping only
//!    replaces vertices by points on edges, which keeps that bound; a patch
//!    crossing w = 0 therefore changes nothing.
//! 2. Half plane. P lies on the eye ray through the pixel centre, in front
//!    of the eye. If eye.y > top, P.y < eye.y, i.e. that ray points down.
//!    Unprojecting the pixel at any fixed NDC depth gives a point of the
//!    same ray in front of the eye, so "points down" is
//!    s * g(x, y) < 0 with g linear in NDC (x, y) and s = sign(w), which is
//!    constant over the screen for any perspective * rigid matrix (checked;
//!    otherwise we fall back to the full target). Rotation, roll and pitch
//!    only move this line. The sea footprint is inside
//!    screen ∩ {s g <= 0}, a convex polygon whose box we take.
//!    If eye.y <= top a crest may be seen looking up: full target.
//! 3. Perturbation. Each noise() is in [0,1], so each `gradient`
//!    component is in [-1,1] and fbm <= .53 * 1.9375 < 1.03. The swell
//!    slope |water.yz| per component is bounded by SWELL_SLOPE (packet
//!    slopes ~.1, chart warp and 2.49/1.11 gain give < .45; 1.0 kept as
//!    margin). With those, per component
//!      slopes <= SWELL_SLOPE + .055 + .475 * (.61 + .23 * 1.03)
//!      catspaw term <= .073 * (.37 + 1.47 + .45 * 1.03)
//!      chop <= (slopes + catspaw) * 1.22 (strong) — see `chop_bound`.
//!    Night: offset = chop * .065 * steady, steady <= 1, then clamp.
//!    Day: offset = warp * (.079, .134) * steady + (0, local.z * .009),
//!    |warp.x| <= C(|vp00| + |vp20|), |warp.y| <= C(|vp01| + |vp21|),
//!    |local.z| <= CREST, then clamp to [.002, .998] and ± smudge
//!    (.0005, .0018 + .0017 * 1.03). The repeat wrap of `clamp ± smudge`
//!    past the texture edge is left to the caller.
//! 4. Filtering. One extra texel each side covers bilinear taps.

use glam::{Mat4, Vec3, Vec4};

const CREST: f32 = 3.5;
const SWELL_SLOPE: f32 = 1.0;
const FBM_MAX: f32 = 1.03;

fn chop_bound(strong: bool) -> f32 {
    let slopes = SWELL_SLOPE + 0.055 + 0.475 * (0.61 + 0.23 * FBM_MAX);
    let catspaw = 0.073 * (0.37 + 1.47 + 0.45 * FBM_MAX);
    (slopes + catspaw) * if strong { 1.22 } else { 1. }
}

/// Screen-uv box (u0, v0, u1, v1), y down, of pixels whose eye ray points
/// below horizontal. `None` when no pixel does.
fn footprint(vp: Mat4, eye: Vec3, top: f32) -> Option<[f32; 4]> {
    if eye.y <= top {
        return Some([0., 0., 1., 1.]);
    }
    let inv = vp.inverse();
    let m = inv.transpose(); // rows of inv as axes
    let z = 0.5;
    // Homogeneous P = inv * (x, y, z, 1): P.w and P.y - eye.y * P.w.
    let wrow = m.w_axis;
    let grow = m.y_axis - eye.y * m.w_axis;
    let lin = |r: Vec4| (r.x, r.y, r.z * z + r.w);
    let (wa, wb, wc) = lin(wrow);
    let (ga, gb, gc) = lin(grow);
    let ws = [(-1., -1.), (1., -1.), (-1., 1.), (1., 1.)].map(|(x, y)| wa * x + wb * y + wc);
    if !(ws.iter().all(|w| *w > 0.) || ws.iter().all(|w| *w < 0.)) {
        return Some([0., 0., 1., 1.]);
    }
    let s = ws[0].signum();
    let h = |x: f32, y: f32| s * (ga * x + gb * y + gc);
    let mut pts: Vec<(f32, f32)> = Vec::with_capacity(8);
    let corners = [(-1f32, -1f32), (1., -1.), (1., 1.), (-1., 1.)];
    for i in 0..4 {
        let (a, b) = (corners[i], corners[(i + 1) % 4]);
        let (ha, hb) = (h(a.0, a.1), h(b.0, b.1));
        if ha <= 0. {
            pts.push(a);
        }
        if (ha < 0. && hb > 0.) || (ha > 0. && hb < 0.) {
            let t = ha / (ha - hb);
            pts.push((a.0 + (b.0 - a.0) * t, a.1 + (b.1 - a.1) * t));
        }
    }
    if pts.is_empty() {
        return None;
    }
    let (mut x0, mut x1, mut y0, mut y1) = (1f32, -1f32, 1f32, -1f32);
    for (x, y) in pts {
        x0 = x0.min(x);
        x1 = x1.max(x);
        y0 = y0.min(y);
        y1 = y1.max(y);
    }
    Some([(x0 + 1.) * 0.5, (1. - y1) * 0.5, (x1 + 1.) * 0.5, (1. - y0) * 0.5])
}

pub(super) fn crop(
    vp: Mat4,
    eye: Vec3,
    sea_y: f32,
    size: [u32; 2],
    night: bool,
    strong: bool,
) -> [u32; 4] {
    let Some([u0, v0, u1, v1]) = footprint(vp, eye, sea_y + CREST) else {
        return [0, 0, 0, 0];
    };
    let c = chop_bound(strong);
    let (dx, dy, sx, sy) = if night {
        (c * 0.065, c * 0.065, 0., 0.)
    } else {
        let wx = c * (vp.x_axis.x.abs() + vp.z_axis.x.abs());
        let wy = c * (vp.x_axis.y.abs() + vp.z_axis.y.abs());
        (wx * 0.079, wy * 0.134 + CREST * 0.009, 0.0005, 0.0018 + 0.0017 * FBM_MAX)
    };
    let cl = |v: f32| v.clamp(0.002, 0.998);
    let (a0, a1) = (cl(u0 - dx) - sx, cl(u1 + dx) + sx);
    let (b0, b1) = (cl(v0 - dy) - sy, cl(v1 + dy) + sy);
    let [w, hgt] = size.map(|n| n as f32);
    let px = |t: f32, n: f32| (t * n).clamp(0., n);
    let x0 = (px(a0, w).floor() - 1.).max(0.) as u32;
    let x1 = ((px(a1, w).ceil() + 1.).min(w)) as u32;
    let y0 = (px(b0, hgt).floor() - 1.).max(0.) as u32;
    let y1 = ((px(b1, hgt).ceil() + 1.).min(hgt)) as u32;
    [x0, y0, x1.saturating_sub(x0), y1.saturating_sub(y0)]
}

/// Side planes of the scissored region in `rev_vp` clip space, same
/// convention as `scene::planes`: dot(p, (pos, 1)) >= 0 inside, order
/// left, right, bottom, top, normalised by |p.xyz|.
pub(super) fn planes(rev_vp: Mat4, size: [u32; 2], rect: [u32; 4]) -> [Vec4; 4] {
    let m = rev_vp.transpose();
    let (w, h) = (size[0].max(1) as f32, size[1].max(1) as f32);
    let x0 = rect[0] as f32 / w * 2. - 1.;
    let x1 = (rect[0] + rect[2]) as f32 / w * 2. - 1.;
    let y1 = 1. - rect[1] as f32 / h * 2.;
    let y0 = 1. - (rect[1] + rect[3]) as f32 / h * 2.;
    [
        m.x_axis - x0 * m.w_axis,
        x1 * m.w_axis - m.x_axis,
        m.y_axis - y0 * m.w_axis,
        y1 * m.w_axis - m.y_axis,
    ]
    .map(|p| p / p.truncate().length().max(1e-5))
}

#[cfg(test)]
mod tests {
    use super::*;

    const SIZE: [u32; 2] = [800, 500];

    fn vp(eye: Vec3, dir: Vec3, up: Vec3) -> Mat4 {
        Mat4::perspective_rh(1.0, 1.6, 0.5, 40000.) * Mat4::look_to_rh(eye, dir, up)
    }

    /// Brute-force check: every sampled pixel whose ray points down lies in
    /// the unexpanded footprint (tests only; the real code never loops).
    fn covers(m: Mat4, eye: Vec3, r: [u32; 4]) {
        let inv = m.inverse();
        for j in 0..50 {
            for i in 0..80 {
                let (u, v) = ((i as f32 + 0.5) / 80., (j as f32 + 0.5) / 50.);
                let p = inv.project_point3(Vec3::new(u * 2. - 1., 1. - v * 2., 0.5));
                if p.y < eye.y - 1e-3 {
                    let (x, y) = (u * SIZE[0] as f32, v * SIZE[1] as f32);
                    assert!(x >= r[0] as f32 && x <= (r[0] + r[2]) as f32);
                    assert!(y >= r[1] as f32 && y <= (r[1] + r[3]) as f32);
                }
            }
        }
    }

    #[test]
    fn level_view_drops_the_sky() {
        let eye = Vec3::new(0., 300., 0.);
        let m = vp(eye, Vec3::NEG_Z, Vec3::Y);
        for night in [false, true] {
            let r = crop(m, eye, 0., SIZE, night, true);
            assert_eq!(r[0], 0);
            assert_eq!(r[2], SIZE[0]);
            assert_eq!(r[1] + r[3], SIZE[1]);
            assert!(r[1] > 0 && r[1] < SIZE[1] / 2, "{r:?}");
            covers(m, eye, r);
        }
    }

    #[test]
    fn looking_up_is_empty_and_below_crest_is_full() {
        let eye = Vec3::new(0., 300., 0.);
        let m = vp(eye, Vec3::new(0., 1., -0.2), Vec3::NEG_Z);
        assert_eq!(crop(m, eye, 0., SIZE, false, false), [0, 0, 0, 0]);
        let low = Vec3::new(0., 2., 0.);
        let m = vp(low, Vec3::NEG_Z, Vec3::Y);
        assert_eq!(crop(m, low, 0., SIZE, false, true), [0, 0, SIZE[0], SIZE[1]]);
    }

    #[test]
    fn rolled_and_pitched_views_stay_covered() {
        let eye = Vec3::new(10., 500., -40.);
        for (dir, up) in [
            (Vec3::new(0.3, -0.2, -1.), Vec3::new(1., 1., 0.)),
            (Vec3::new(-1., 0.1, 0.2), Vec3::new(0., 0.2, 1.)),
            (Vec3::new(0., -1., -0.01), Vec3::NEG_Z),
        ] {
            let m = vp(eye, dir.normalize(), up.normalize());
            let r = crop(m, eye, -20., SIZE, false, true);
            covers(m, eye, r);
        }
        // Rolled 90°: horizon is vertical, so one side is cropped.
        let m = vp(eye, Vec3::NEG_Z, Vec3::X);
        let r = crop(m, eye, 0., SIZE, true, false);
        assert_eq!(r[3], SIZE[1]);
        assert!(r[2] < SIZE[0]);
        covers(m, eye, r);
    }

    #[test]
    fn full_rect_planes_match_scene_convention() {
        let eye = Vec3::new(0., 300., 0.);
        let m = vp(eye, Vec3::new(0.2, -0.3, -1.).normalize(), Vec3::Y);
        let t = m.transpose();
        let w = t.w_axis;
        let want = [w + t.x_axis, w - t.x_axis, w + t.y_axis, w - t.y_axis]
            .map(|p| p / p.truncate().length().max(1e-5));
        let got = planes(m, SIZE, [0, 0, SIZE[0], SIZE[1]]);
        for (a, b) in got.iter().zip(want) {
            assert!((*a - b).abs().max_element() < 1e-4, "{a} {b}");
        }
        // A point projecting into the lower half is outside the top-half rect.
        let half = planes(m, SIZE, [0, 0, SIZE[0], SIZE[1] / 2]);
        let p = m.inverse().project_point3(Vec3::new(0., -0.5, 0.5)).extend(1.);
        assert!(half[2].dot(p) < 0.);
        assert!(half[3].dot(p) > 0.);
    }
}
