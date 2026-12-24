//! 219 · C04 R7 · J05-R5-01 C04 share: oblique (diagonal) separating-axis
//! intervals for the planar-mirror whole-parent proof. Independent CPU
//! model; NOT wired to any package. It only adds a conservative bypass for
//! V1's existing proof when that proof already failed because some uncovered
//! cells of the axis-aligned bounding rectangle were touched. The R5 side-
//! plane test (`c04mirror219::outside`) and every earlier verdict are frozen.
//!
//! Screen convention (decision text): X = h0, Y = -h1 (screen down is +),
//! W = h3. For each of the 8 box corners the numerator X +- Y is widened by
//! err0 + err1 and the denominator by +-err3 (W - err3 must stay > 0); the
//! four end-point ratios are enumerated and the union over corners is taken.
//! On a box the affine fraction is a positive-weight average of the corner
//! ratios, so the corner union bounds the whole projection. Never add the
//! separately found x and y extremes (that loses the correlation).
use super::c04mirror219::{valid_box, valid_view, Box3};

const WORLD: f64 = 32768.;

#[derive(Clone, Copy, Debug)]
pub(crate) struct Corner {
    /// Clip coordinates (x, y, z, w) of the corner, world-minus-origin frame.
    pub h: [f64; 4],
    /// Absolute error bound per component.
    pub err: [f64; 4],
}

/// Closed cell rectangle in NDC with screen-down y: [x0, x1] x [y0, y1].
#[derive(Clone, Copy, Debug)]
pub(crate) struct Cell {
    pub x0: f64,
    pub x1: f64,
    pub y0: f64,
    pub y1: f64,
}

/// Bounds of u = (X+Y)/W and v = (X-Y)/W over the projection.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct Diag {
    pub u: [f64; 2],
    pub v: [f64; 2],
}

fn down(x: f64) -> f64 {
    if !x.is_finite() {
        return x;
    }
    let b = x.to_bits();
    f64::from_bits(if x > 0. {
        b - 1
    } else if x < 0. {
        b + 1
    } else {
        0x8000_0000_0000_0001
    })
}
fn up(x: f64) -> f64 {
    -down(-x)
}

/// Corners of `b` under `rev_vp` with the same unsigned error model as the
/// side planes (32 f32 eps times the unsigned expression, plus one f32 ulp
/// of the origin subtraction folded into the magnitude). None for invalid
/// inputs or any corner whose W interval reaches zero (near-plane crossing).
pub(crate) fn project_corners(
    rev_vp: &[f32; 16],
    origin: &[f32; 4],
    b: &Box3,
) -> Option<[Corner; 8]> {
    if !valid_view(rev_vp, origin) || !valid_box(b) {
        return None;
    }
    let eps = f64::from(f32::EPSILON);
    let mut out = [Corner {
        h: [0.; 4],
        err: [0.; 4],
    }; 8];
    for (n, c) in out.iter_mut().enumerate() {
        let p = [
            f64::from(if n & 1 == 0 { b[0] } else { b[3] }) - f64::from(origin[0]),
            f64::from(if n & 2 == 0 { b[1] } else { b[4] }) - f64::from(origin[1]),
            f64::from(if n & 4 == 0 { b[2] } else { b[5] }) - f64::from(origin[2]),
        ];
        for i in 0..4 {
            let mut v = f64::from(rev_vp[12 + i]);
            let mut mag = v.abs();
            for j in 0..3 {
                let m = f64::from(rev_vp[4 * j + i]);
                v += m * p[j];
                mag += m.abs() * (WORLD + f64::from(origin[j]).abs());
            }
            c.h[i] = v;
            c.err[i] = 32. * eps * mag;
        }
        // R7 (N05-R6-04): positive W is not enough. Metal keeps 0 <= z <= w;
        // with infinite reverse Z the near plane is z = w, so every corner
        // must have W's lower bound strictly above Z's upper bound. A box
        // crossing, touching or within the error band of the near plane
        // returns None (the parent is kept).
        if !c.h.iter().chain(&c.err).all(|x| x.is_finite())
            || !(c.h[3] - c.err[3] > 0.)
            || !(c.h[3] - c.err[3] > c.h[2] + c.err[2])
        {
            return None;
        }
    }
    Some(out)
}

/// Diagonal bounds over the corners, each widened outward by `guard`
/// (caller passes 4/width + 4/height in NDC units) and by one ulp.
pub(crate) fn diag_bounds(corners: &[Corner; 8], guard: f64) -> Option<Diag> {
    if !(guard.is_finite() && guard >= 0.) {
        return None;
    }
    let mut u = [f64::INFINITY, f64::NEG_INFINITY];
    let mut v = [f64::INFINITY, f64::NEG_INFINITY];
    for c in corners {
        let (x, y, w) = (c.h[0], -c.h[1], c.h[3]);
        let e = c.err[0] + c.err[1];
        let (w0, w1) = (w - c.err[3], w + c.err[3]);
        if !(w0 > 0.) {
            return None;
        }
        for (s, acc) in [(x + y, &mut u), (x - y, &mut v)] {
            for num in [s - e, s + e] {
                for den in [w0, w1] {
                    let r = num / den;
                    acc[0] = acc[0].min(r);
                    acc[1] = acc[1].max(r);
                }
            }
        }
    }
    let d = Diag {
        u: [down(u[0] - guard), up(u[1] + guard)],
        v: [down(v[0] - guard), up(v[1] + guard)],
    };
    (d.u.iter().chain(&d.v).all(|x| x.is_finite())).then_some(d)
}

/// True only if EVERY listed uncovered cell is strictly separated from the
/// projection on at least one diagonal axis (each cell may use a different
/// axis). Tangency, non-finite input, an empty projection or more than
/// `budget` cells all return false (keep the parent).
pub(crate) fn cells_separated(d: &Diag, cells: &[Cell], budget: usize) -> bool {
    // R7 (J05-R6): an empty list is never a proof (the caller may have
    // failed to enumerate cells); keep.
    if cells.is_empty() || cells.len() > budget {
        return false;
    }
    cells.iter().all(|c| {
        let ok =
            [c.x0, c.x1, c.y0, c.y1].iter().all(|x| x.is_finite()) && c.x0 <= c.x1 && c.y0 <= c.y1;
        if !ok {
            return false;
        }
        // R7 (J05-R6): round the cell's diagonal end points outward too.
        let (cu0, cu1) = (down(c.x0 + c.y0), up(c.x1 + c.y1));
        let (cv0, cv1) = (down(c.x0 - c.y1), up(c.x1 - c.y0));
        let sep_u = cu0 > d.u[1] || cu1 < d.u[0];
        let sep_v = cv0 > d.v[1] || cv1 < d.v[0];
        sep_u || sep_v
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn diag(u: [f64; 2], v: [f64; 2]) -> Diag {
        Diag { u, v }
    }

    #[test]
    fn decision_example_corner_cell_is_excluded() {
        // Projection with |x - y| <= 0.10 (guard already included).
        let d = diag([-1.5, 1.5], [-0.10, 0.10]);
        // Empty corner x >= 0.5, y <= -0.5 : v = x - y in [1.0, 2.0].
        let corner = Cell {
            x0: 0.5,
            x1: 1.0,
            y0: -1.0,
            y1: -0.5,
        };
        assert!(cells_separated(&d, &[corner], 8));
    }

    #[test]
    fn diagonal_slit_and_tangency_are_kept() {
        let d = diag([-1.5, 1.5], [-0.10, 0.10]);
        // A one-cell slit lying on the diagonal can never be excluded.
        let slit = Cell {
            x0: 0.2,
            x1: 0.3,
            y0: 0.2,
            y1: 0.3,
        };
        assert!(!cells_separated(&d, &[slit], 8));
        // Touching the v bound exactly is not strict separation.
        let touch = Cell {
            x0: 0.6,
            x1: 0.7,
            y0: 0.5,
            y1: 0.6,
        };
        assert_eq!(touch.x0 - touch.y1, 0.0);
        let d2 = diag([-1.5, 1.5], [-0.10, 0.0]);
        assert!(!cells_separated(&d2, &[touch], 8));
        // One bad cell among good ones keeps the parent.
        let corner = Cell {
            x0: 0.5,
            x1: 1.0,
            y0: -1.0,
            y1: -0.5,
        };
        assert!(!cells_separated(&d, &[corner, slit], 8));
        // Budget, empty list and non-finite input keep.
        assert!(!cells_separated(&d, &[corner; 3], 2));
        assert!(!cells_separated(&d, &[], 8));
        let nan = Cell {
            x0: f64::NAN,
            ..corner
        };
        assert!(!cells_separated(&d, &[nan], 8));
    }

    #[test]
    fn corner_union_bounds_the_whole_box_projection() {
        // Perspective-like view (x_clip = x, y_clip = y, w = -z), box in front.
        let mut m = [0f32; 16];
        m[0] = 1.;
        m[5] = 1.;
        m[11] = -1.;
        m[14] = 0.55;
        let o = [0., 0., 0., 1.];
        let b = [-1., -0.5, -6., 2., 1.5, -3.];
        let cs = project_corners(&m, &o, &b).unwrap();
        let d = diag_bounds(&cs, 0.).unwrap();
        // Dense interior sampling of the box stays inside the bounds.
        for i in 0..=10 {
            for j in 0..=10 {
                for k in 0..=10 {
                    let p = [
                        b[0] + (b[3] - b[0]) * i as f32 / 10.,
                        b[1] + (b[4] - b[1]) * j as f32 / 10.,
                        b[2] + (b[5] - b[2]) * k as f32 / 10.,
                    ];
                    let w = -f64::from(p[2]);
                    let (x, y) = (f64::from(p[0]) / w, -f64::from(p[1]) / w);
                    assert!(x + y >= d.u[0] && x + y <= d.u[1]);
                    assert!(x - y >= d.v[0] && x - y <= d.v[1]);
                }
            }
        }
        // R7 near-plane gate: z_clip = 0.55 (constant row 2), W = -z.
        // Box z in [-1, -0.4]: W_min = 0.4 > 0 but below the near plane -> None.
        let near_cross = [-0.1, -0.1, -1., 0.1, 0.1, -0.4];
        assert!(project_corners(&m, &o, &near_cross).is_none());
        // Touching the near plane (W = 0.55 exactly) and inside the error band -> None.
        let touch = [-0.1, -0.1, -1., 0.1, 0.1, -0.55];
        assert!(project_corners(&m, &o, &touch).is_none());
        let band = [-0.1, -0.1, -1., 0.1, 0.1, -0.550001];
        assert!(project_corners(&m, &o, &band).is_none());
        // Error band: err3 = 32 eps * (|vp15| + |vp11| * 32768) ~= 0.125 here,
        // so W must exceed 0.55 + 0.125; z = -0.6 is still inside the band.
        let in_band = [-0.1, -0.1, -1., 0.1, 0.1, -0.6];
        assert!(project_corners(&m, &o, &in_band).is_none());
        // Far-side positive control beyond the band is accepted.
        let far = [-0.1, -0.1, -1., 0.1, 0.1, -0.8];
        assert!(project_corners(&m, &o, &far).is_some());
        // Box crossing the eye plane: no bounds.
        let cross = [-1., -0.5, -2., 2., 1.5, 3.];
        assert!(project_corners(&m, &o, &cross).is_none());
        // Guard widens outward.
        let g = diag_bounds(&cs, 0.01).unwrap();
        assert!(g.u[0] < d.u[0] && g.v[1] > d.v[1]);
        assert!(diag_bounds(&cs, f64::NAN).is_none());
    }
}
