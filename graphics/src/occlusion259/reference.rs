//! The independent baseline (B03 diag4): plain per-sample depth and brute-force rays.
//! Shares only plain data and vector helpers with guard.rs. Its projection, clipping
//! and coverage are written separately. No cells, bounds or margins.
use super::guard::{along, dot, sub, Pose, Tri, V3};

/// Undoes yaw, pitch and roll one after the other. x right, y up, z = view depth.
pub fn local(p: &Pose, v: V3) -> V3 {
    let d = sub(v, p.eye);
    let (s, c) = p.yaw.to_radians().sin_cos();
    let d = [d[0] * c + d[2] * s, d[1], -d[0] * s + d[2] * c];
    let (s, c) = p.pitch.to_radians().sin_cos();
    let d = [d[0], d[1] * c - d[2] * s, d[1] * s + d[2] * c];
    let (s, c) = p.roll.to_radians().sin_cos();
    [d[0] * c + d[1] * s, -d[0] * s + d[1] * c, -d[2]]
}
/// Pixel position of a point in front of the eye.
pub fn screen(p: &Pose, v: V3) -> [f64; 2] {
    let f = p.size[1] as f64 * 0.5 / (p.fov * 0.5).to_radians().tan();
    [p.size[0] as f64 * 0.5 + f * v[0] / v[2], p.size[1] as f64 * 0.5 - f * v[1] / v[2]]
}

/// One sample per pixel, at the centre plus `shift`. Larger is nearer (1 / view depth).
pub struct Raster {
    pose: Pose,
    shift: [f64; 2],
    depth: Vec<f64>,
}
impl Raster {
    pub fn new(pose: Pose, shift: [f64; 2]) -> Self {
        Self { pose, shift, depth: vec![0.; pose.size[0] * pose.size[1]] }
    }
    fn scan(&self, t: &Tri, mut f: impl FnMut(usize, f64)) {
        let near = self.pose.near;
        let v = t.map(|p| local(&self.pose, p.map(f64::from)));
        if v.iter().all(|p| p[2] < near) {
            return;
        }
        let mut poly = [[0f64; 3]; 4];
        let mut n = 0;
        for k in 0..3 {
            let (a, b) = (v[k], v[(k + 1) % 3]);
            if a[2] >= near {
                poly[n] = a;
                n += 1;
            }
            if (a[2] >= near) != (b[2] >= near) {
                poly[n] = along(a, sub(b, a), (near - a[2]) / (b[2] - a[2]));
                poly[n][2] = near;
                n += 1;
            }
        }
        let q = poly.map(|p| if p[2] > 0. { screen(&self.pose, p) } else { [0.; 2] });
        for k in 1..n.max(2) - 1 {
            self.flat([q[0], q[k], q[k + 1]], [poly[0][2], poly[k][2], poly[k + 1][2]], &mut f);
        }
    }
    fn flat(&self, q: [[f64; 2]; 3], w: [f64; 3], f: &mut impl FnMut(usize, f64)) {
        let first = |a: usize| {
            let lo = q[0][a].min(q[1][a]).min(q[2][a]) - 0.5 - self.shift[a];
            lo.ceil().max(0.)
        };
        let last = |a: usize| {
            let hi = q[0][a].max(q[1][a]).max(q[2][a]) - 0.5 - self.shift[a];
            hi.floor().min(self.pose.size[a] as f64 - 1.)
        };
        let (x0, x1, y0, y1) = (first(0), last(0), first(1), last(1));
        if x0 > x1 || y0 > y1 {
            return;
        }
        let area = (q[1][0] - q[0][0]) * (q[2][1] - q[0][1]) - (q[1][1] - q[0][1]) * (q[2][0] - q[0][0]);
        if area == 0. {
            return;
        }
        for y in y0 as usize..=y1 as usize {
            for x in x0 as usize..=x1 as usize {
                let p = [x as f64 + 0.5 + self.shift[0], y as f64 + 0.5 + self.shift[1]];
                let e = |a: [f64; 2], b: [f64; 2]| {
                    ((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) / area
                };
                let k = [e(q[1], q[2]), e(q[2], q[0]), e(q[0], q[1])];
                if k.iter().all(|&k| k >= 0.) {
                    f(y * self.pose.size[0] + x, k[0] / w[0] + k[1] / w[1] + k[2] / w[2]);
                }
            }
        }
    }
    pub fn fill(&mut self, t: &Tri) {
        let mut depth = std::mem::take(&mut self.depth);
        self.scan(t, |i, v| depth[i] = depth[i].max(v));
        self.depth = depth;
    }
    /// Samples covered, and those with nothing nearer. A tie counts as visible.
    pub fn sees(&self, t: &Tri) -> [u32; 2] {
        let mut n = [0; 2];
        self.scan(t, |i, v| {
            n[0] += 1;
            n[1] += u32::from(v >= self.depth[i]);
        });
        n
    }
}

/// Segments from the eye. Hits nearer than the near plane do not block.
pub struct Ray {
    pub to: V3,
    dir: V3,
    from: f64,
    pub blocked: bool,
}
impl Ray {
    /// None unless the point is in front of the near plane and on screen.
    pub fn new(p: &Pose, to: V3) -> Option<Self> {
        let v = local(p, to);
        if v[2] <= p.near {
            return None;
        }
        let s = screen(p, v);
        let on = (0..2).all(|a| s[a] >= 0. && s[a] <= p.size[a] as f64);
        on.then(|| Self { to, dir: sub(to, p.eye), from: p.near / v[2], blocked: false })
    }
    pub fn meet(&mut self, eye: V3, t: &Tri) {
        if self.blocked {
            return;
        }
        let [a, b, c] = t.map(|p| p.map(f64::from));
        let (e, f) = (sub(b, a), sub(c, a));
        let h = times(self.dir, f);
        let det = dot(e, h);
        if det == 0. {
            return;
        }
        let s = sub(eye, a);
        let u = dot(s, h) / det;
        let q = times(s, e);
        let v = dot(self.dir, q) / det;
        let k = dot(f, q) / det;
        // A hair of slack: a ray may pass exactly through a shared edge.
        self.blocked = u >= -1e-9 && v >= -1e-9 && u + v <= 1. + 1e-9 && k > self.from && k < 1. - 1e-5;
    }
}
fn times(a: V3, b: V3) -> V3 {
    [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}
