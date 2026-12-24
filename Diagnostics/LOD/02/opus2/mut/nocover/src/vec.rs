//! Three doubles. Enough to keep this crate free of dependencies.
use std::ops::{Add, Mul, Neg, Sub};

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct V3(pub f64, pub f64, pub f64);

impl V3 {
    pub fn of(p: [f32; 3]) -> Self {
        Self(p[0] as f64, p[1] as f64, p[2] as f64)
    }
    pub fn f32(self) -> [f32; 3] {
        [self.0 as f32, self.1 as f32, self.2 as f32]
    }
    pub fn dot(self, o: Self) -> f64 {
        self.0 * o.0 + self.1 * o.1 + self.2 * o.2
    }
    pub fn cross(self, o: Self) -> Self {
        Self(
            self.1 * o.2 - self.2 * o.1,
            self.2 * o.0 - self.0 * o.2,
            self.0 * o.1 - self.1 * o.0,
        )
    }
    pub fn len2(self) -> f64 {
        self.dot(self)
    }
    pub fn len(self) -> f64 {
        self.len2().sqrt()
    }
    pub fn min(self, o: Self) -> Self {
        Self(self.0.min(o.0), self.1.min(o.1), self.2.min(o.2))
    }
    pub fn max(self, o: Self) -> Self {
        Self(self.0.max(o.0), self.1.max(o.1), self.2.max(o.2))
    }
    pub fn axis(self, i: usize) -> f64 {
        [self.0, self.1, self.2][i]
    }
}
impl Add for V3 {
    type Output = Self;
    fn add(self, o: Self) -> Self {
        Self(self.0 + o.0, self.1 + o.1, self.2 + o.2)
    }
}
impl Sub for V3 {
    type Output = Self;
    fn sub(self, o: Self) -> Self {
        Self(self.0 - o.0, self.1 - o.1, self.2 - o.2)
    }
}
impl Mul<f64> for V3 {
    type Output = Self;
    fn mul(self, k: f64) -> Self {
        Self(self.0 * k, self.1 * k, self.2 * k)
    }
}
impl Neg for V3 {
    type Output = Self;
    fn neg(self) -> Self {
        self * -1.
    }
}

/// Closest point to `p` on segment ab.
pub fn on_segment(p: V3, a: V3, b: V3) -> V3 {
    let d = b - a;
    let l = d.len2();
    if l == 0. {
        return a;
    }
    a + d * ((p - a).dot(d) / l).clamp(0., 1.)
}

/// Closest point to `p` on triangle abc, including degenerate ones.
pub fn on_triangle(p: V3, a: V3, b: V3, c: V3) -> V3 {
    let (ab, ac) = (b - a, c - a);
    if ab.cross(ac).len2() <= 1e-24 {
        return [on_segment(p, a, b), on_segment(p, b, c), on_segment(p, c, a)]
            .into_iter()
            .min_by(|x, y| (*x - p).len2().total_cmp(&(*y - p).len2()))
            .unwrap();
    }
    let ap = p - a;
    let (d1, d2) = (ab.dot(ap), ac.dot(ap));
    if d1 <= 0. && d2 <= 0. {
        return a;
    }
    let bp = p - b;
    let (d3, d4) = (ab.dot(bp), ac.dot(bp));
    if d3 >= 0. && d4 <= d3 {
        return b;
    }
    let vc = d1 * d4 - d3 * d2;
    if vc <= 0. && d1 >= 0. && d3 <= 0. {
        return a + ab * (d1 / (d1 - d3));
    }
    let cp = p - c;
    let (d5, d6) = (ab.dot(cp), ac.dot(cp));
    if d6 >= 0. && d5 <= d6 {
        return c;
    }
    let vb = d5 * d2 - d1 * d6;
    if vb <= 0. && d2 >= 0. && d6 <= 0. {
        return a + ac * (d2 / (d2 - d6));
    }
    let va = d3 * d6 - d5 * d4;
    if va <= 0. && d4 - d3 >= 0. && d5 - d6 >= 0. {
        return b + (c - b) * ((d4 - d3) / ((d4 - d3) + (d5 - d6)));
    }
    let k = 1. / (va + vb + vc);
    a + ab * (vb * k) + ac * (vc * k)
}

#[test]
fn closest_point_regions() {
    let (a, b, c) = (V3(0., 0., 0.), V3(2., 0., 0.), V3(0., 2., 0.));
    for (p, q) in [
        (V3(0.5, 0.5, 3.), V3(0.5, 0.5, 0.)),
        (V3(-1., -1., 0.), a),
        (V3(5., -1., 0.), b),
        (V3(-1., 5., 1.), c),
        (V3(1., -4., 0.), V3(1., 0., 0.)),
        (V3(2., 2., 0.), V3(1., 1., 0.)),
    ] {
        assert!((on_triangle(p, a, b, c) - q).len() < 1e-12, "{p:?}");
    }
    // Zero-area input still answers with a point on the segment.
    assert!((on_triangle(V3(1., 1., 0.), a, b, b) - V3(1., 0., 0.)).len() < 1e-12);
}
