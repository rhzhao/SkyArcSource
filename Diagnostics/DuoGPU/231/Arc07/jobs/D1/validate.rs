// Independent projected-area and orientation cross-checks. First reconstruct
// f32 clip coordinates as exact dyadic rationals, scaling each x/y/w column
// independently. Runtime checks bound all six determinant terms in i128.
fn exact_column(column: [f32; 3]) -> ([i128; 3], i32, i32) {
    let raw = column.map(f32::to_bits);
    let mut lo = 256;
    let mut hi = 0;
    for v in raw {
        if v & 0x7fff_ffff != 0 {
            let exp = ((v >> 23) & 255) as i32;
            assert!((1..255).contains(&exp));
            lo = lo.min(exp);
            hi = hi.max(exp);
        }
    }
    if hi == 0 {
        return ([0; 3], 0, 0);
    }
    assert!(hi - lo <= 95);
    let normalized = raw.map(|v| {
        if v & 0x7fff_ffff == 0 {
            return 0;
        }
        let sign = if v >> 31 == 0 { 1 } else { -1 };
        let m = ((v & 0x7f_ffff) | 0x80_0000) as i128;
        (m * sign) << (((v >> 23) & 255) as i32 - lo)
    });
    (normalized, lo - 150, 24 + hi - lo)
}
fn exact_det(v: [Vec4; 3]) -> f64 {
    let (x, ex, bx) = exact_column(v.map(|p| p.x));
    let (y, ey, by) = exact_column(v.map(|p| p.y));
    let (w, ew, bw) = exact_column(v.map(|p| p.w));
    assert!(bx + by + bw <= 124);
    let d = x[0] * (y[1] * w[2] - y[2] * w[1]) - x[1] * (y[0] * w[2] - y[2] * w[0])
        + x[2] * (y[0] * w[1] - y[1] * w[0]);
    d as f64 * 2f64.powi(ex + ey + ew)
}
// 2D clipping in NDC, in reverse order, using linear edge interpolation and
// the shoelace sum instead of a clip-space fan. Used for side crossings only.
fn ndc_oracle(v: [DVec4; 3]) -> (usize, f64) {
    let mut poly: Vec<_> = v.into_iter().map(|q| [q.x / q.w, q.y / q.w]).collect();
    for (axis, sign) in [(1, 1.), (1, -1.), (0, 1.), (0, -1.)] {
        if poly.is_empty() {
            return (0, 0.);
        }
        let mut next = vec![];
        for j in 0..poly.len() {
            let a = poly[j];
            let b = poly[(j + 1) % poly.len()];
            let da = 1. - a[axis] * sign;
            let db = 1. - b[axis] * sign;
            if da >= 0. {
                next.push(a)
            }
            if (da > 0. && db < 0.) || (da < 0. && db > 0.) {
                let t = da / (da - db);
                let mut p = [0.; 2];
                p[axis] = sign;
                p[1 - axis] = a[1 - axis] + (b[1 - axis] - a[1 - axis]) * t;
                next.push(p);
            }
        }
        poly = next;
    }
    let mut sum = 0.;
    for i in 0..poly.len() {
        let j = (i + 1) % poly.len();
        sum += poly[i][0] * poly[j][1] - poly[i][1] * poly[j][0];
    }
    (poly.len(), -sum * (W * H) as f64 / 8.)
}
#[derive(Default)]
struct Check {
    checks: usize,
    side_tests: usize,
    near_tests: usize,
    min_gap: Option<f64>,
    max_area_error: f64,
    f32_sign_disagreements: usize,
    f32_zero: usize,
    duplicate_vertex: usize,
}
impl Check {
    fn observe(&mut self, v: [DVec4; 3], s: &Poly) {
        if s.and != 0 {
            return;
        }
        let q = v.map(|x| x.as_vec4());
        let d = exact_det(q);
        let reference = if s.or == 0 {
            -d * (W * H) as f64 / (8. * v[0].w * v[1].w * v[2].w)
        } else if s.or & 3 == 0 {
            self.side_tests += 1;
            let (n, a) = ndc_oracle(v);
            assert_eq!(n, s.len);
            a
        } else {
            self.near_tests += 1;
            return;
        };
        self.checks += 1;
        let error = (reference.abs() - s.a).abs();
        self.max_area_error = self.max_area_error.max(error);
        assert!(
            error < 1e-7,
            "area discrepancy {reference} vs {}, verts={v:?}",
            s.a
        );
        if s.kind == 0 {
            assert_eq!(reference, 0.);
            return;
        }
        assert_eq!(
            bin(2. * reference),
            s.kind,
            "bucket/winding disagrees at {v:?}"
        );
        if s.kind == 1 {
            if q[0] == q[1] || q[1] == q[2] || q[2] == q[0] {
                self.duplicate_vertex += 1;
            }
            if s.or == 0 {
                assert_eq!(d, 0.)
            }
            return;
        }
        assert_eq!(d < 0., s.kind < 6); // Viewport +Y is down.
        for cut in [0.25, 1., 4.] {
            let dist = (s.a - cut).abs();
            self.min_gap = Some(self.min_gap.map_or(dist, |m| m.min(dist)));
        }
        // Evaluate the cancellation-prone direct f32 expression as a negative
        // control only. Exact d determines the reference sign.
        let [a, b, c] = q;
        let naive = a.x * (b.y * c.w - c.y * b.w) - b.x * (a.y * c.w - c.y * a.w)
            + c.x * (a.y * b.w - b.y * a.w);
        self.f32_sign_disagreements += ((naive >= 0.) != (d >= 0.)) as usize;
        self.f32_zero += (naive == 0.) as usize;
    }
    fn print(&self, serial: usize) {
        println!("CHECK serial={serial} projected={} side_oracle={} near_or_far_pending={} max_abs_area_delta={:.12e} min_area_cut_gap={:?} f32_det_sign_diff_incl_ties={} f32_det_zero={} duplicate_vertices={}",self.checks,self.side_tests,self.near_tests,self.max_area_error,self.min_gap,self.f32_sign_disagreements,self.f32_zero,self.duplicate_vertex);
    }
}
