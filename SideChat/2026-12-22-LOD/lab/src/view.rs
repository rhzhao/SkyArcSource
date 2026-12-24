//! Frozen Nora poses (D1 of build 231), Metal clip space, reversed depth.
#[derive(Clone)]
pub struct View {
    pub serial: u32,
    pub t: f32,
    pub origin: [f32; 3],
    pub eye: [f32; 3],
    /// Column major, applied to (position - origin, 1).
    pub vp: [f32; 16],
}
pub const W: usize = 1536;
pub const H: usize = 1081;
/// cot(39° / 2)
pub const COT: f32 = 2.823_912_9;

pub fn load(path: &str) -> Vec<View> {
    std::fs::read_to_string(path)
        .unwrap()
        .lines()
        .skip(1)
        .map(|l| {
            let c: Vec<&str> = l.split(',').collect();
            let f = |i: usize| c[i].parse::<f32>().unwrap();
            let vp: Vec<f32> = c[9].split(' ').map(|h| f32::from_bits(u32::from_str_radix(h, 16).unwrap())).collect();
            View {
                serial: c[0].parse().unwrap(),
                t: f(2),
                origin: [f(3), f(4), f(5)],
                eye: [f(6), f(7), f(8)],
                vp: vp.try_into().unwrap(),
            }
        })
        .collect()
}
impl View {
    pub fn clip(&self, p: [f32; 3]) -> [f64; 4] {
        let q = [0, 1, 2].map(|i| (p[i] - self.origin[i]) as f64);
        std::array::from_fn(|r| {
            (0..3).map(|c| self.vp[c * 4 + r] as f64 * q[c]).sum::<f64>() + self.vp[12 + r] as f64
        })
    }
    /// Side planes, normalized, for (position - origin).
    pub fn planes(&self) -> [[f32; 4]; 4] {
        let row = |r: usize| [0, 1, 2, 3].map(|c| self.vp[c * 4 + r]);
        let (x, y, w) = (row(0), row(1), row(3));
        [(1., x), (-1., x), (1., y), (-1., y)].map(|(s, a)| {
            let p: [f32; 4] = std::array::from_fn(|i| w[i] + s * a[i]);
            let l = (p[0] * p[0] + p[1] * p[1] + p[2] * p[2]).sqrt();
            p.map(|v| v / l)
        })
    }
    pub fn sees(&self, planes: &[[f32; 4]; 4], c: [f32; 3], r: f32) -> bool {
        let q = [0, 1, 2].map(|i| c[i] - self.origin[i]);
        planes.iter().all(|p| p[0] * q[0] + p[1] * q[1] + p[2] * q[2] + p[3] >= -r)
    }
    pub fn distance(&self, c: [f32; 3]) -> f32 {
        (0..3).map(|i| (c[i] - self.eye[i]).powi(2)).sum::<f32>().sqrt()
    }
}
/// Visible area in pixels after clipping to the six planes.
pub fn area(v: [[f64; 4]; 3]) -> (bool, f64) {
    let d = |p: &[f64; 4], i: usize| match i {
        0 => p[3] + p[0],
        1 => p[3] - p[0],
        2 => p[3] + p[1],
        3 => p[3] - p[1],
        4 => p[2],
        _ => p[3] - p[2],
    };
    let mut poly: Vec<[f64; 4]> = v.to_vec();
    for i in 0..6 {
        if poly.iter().all(|p| d(p, i) >= 0.) {
            continue;
        }
        let mut next = Vec::with_capacity(poly.len() + 1);
        for k in 0..poly.len() {
            let (a, b) = (poly[k], poly[(k + 1) % poly.len()]);
            let (da, db) = (d(&a, i), d(&b, i));
            if da >= 0. {
                next.push(a);
            }
            if (da < 0.) != (db < 0.) {
                let t = da / (da - db);
                next.push(std::array::from_fn(|j| a[j] + (b[j] - a[j]) * t));
            }
        }
        poly = next;
        if poly.len() < 3 {
            return (false, 0.);
        }
    }
    let q: Vec<[f64; 2]> = poly
        .iter()
        .map(|p| [(p[0] / p[3] * 0.5 + 0.5) * W as f64, (0.5 - p[1] / p[3] * 0.5) * H as f64])
        .collect();
    let mut s = 0.;
    for k in 1..q.len() - 1 {
        s += (q[k][0] - q[0][0]) * (q[k + 1][1] - q[0][1]) - (q[k + 1][0] - q[0][0]) * (q[k][1] - q[0][1]);
    }
    (true, s.abs() * 0.5)
}
