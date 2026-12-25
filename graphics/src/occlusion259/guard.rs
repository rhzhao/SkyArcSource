//! Conservative occlusion, diagnosis only (B03 diag4). std only, f64, no crate types.
//!
//! The screen is cut into square cells. A cell holds a view depth `w` such that
//! every ray through the cell, widened by `EDGE` pixels, has met a drawn opaque
//! surface before `w`. Two kinds of proof may fill it:
//!   ground  the whole beam is below the terrain at `w`, and began above it
//!   face    one real triangle or quad covers the whole widened cell
//! A box is hidden only if every cell it can touch is filled nearer than the box.
//! Bounds of buildings are never occluders.
use std::collections::HashMap;

pub type V3 = [f64; 3];
pub type Tri = [[f32; 3]; 3];
pub const CELL: usize = 8;
/// Pixels around a cell. More than vertex snapping plus half a pixel of jitter.
pub const EDGE: f64 = 1.;
/// The proof is used above sea level only, where no terrain cell is left out.
pub const BASE: f64 = 1.;
/// Metres a beam must be below the lowest drawn surface.
pub const SKIN: f64 = 0.25;
pub const POST: f64 = 16.;
/// Posts along one side of a terrain tile, minus one.
pub const TILE: usize = 64;

/// Deliberate mistakes. Every one must produce a false cull in the tests.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Fault {
    None,
    /// A cell counts as covered when one of its corners is.
    Outer,
    /// Keeps the nearest depth of an occluder instead of the farthest.
    Nearest,
    /// Ignores that the near plane cuts the occluder open.
    NoNear,
    /// Uses the highest terrain in a post cell instead of the lowest.
    Upper,
}
impl Fault {
    pub fn named(s: &str) -> Self {
        match s {
            "" | "none" => Self::None,
            "outer" => Self::Outer,
            "nearest" => Self::Nearest,
            "nonear" => Self::NoNear,
            "upper" => Self::Upper,
            _ => panic!("unknown fault {s}"),
        }
    }
}

/// Angles in degrees, as in path.txt: yaw 0 looks along -Z, positive pitch looks down.
#[derive(Clone, Copy, Debug)]
pub struct Pose {
    pub eye: V3,
    pub yaw: f64,
    pub pitch: f64,
    pub roll: f64,
    pub fov: f64,
    pub near: f64,
    pub size: [usize; 2],
}

pub fn dot(a: V3, b: V3) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
pub fn sub(a: V3, b: V3) -> V3 {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}
/// `a + b * k`
pub fn along(a: V3, b: V3, k: f64) -> V3 {
    [a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k]
}
pub fn wide(p: [f32; 3]) -> V3 {
    p.map(f64::from)
}

#[derive(Clone, Copy, Debug)]
pub struct View {
    pub eye: V3,
    pub right: V3,
    pub up: V3,
    pub fwd: V3,
    pub tan: [f64; 2],
    pub near: f64,
    pub size: [f64; 2],
}
impl View {
    /// Columns of Ry(-yaw) * Rx(-pitch) * Rz(roll), the harness convention.
    pub fn new(p: &Pose) -> Self {
        let (sy, cy) = (-p.yaw).to_radians().sin_cos();
        let (sx, cx) = (-p.pitch).to_radians().sin_cos();
        let (sz, cz) = p.roll.to_radians().sin_cos();
        let turn = |v: V3| {
            let v = [v[0], cx * v[1] - sx * v[2], sx * v[1] + cx * v[2]];
            [cy * v[0] + sy * v[2], v[1], -sy * v[0] + cy * v[2]]
        };
        let size = p.size.map(|n| n as f64);
        let t = (p.fov * 0.5).to_radians().tan();
        Self {
            eye: p.eye,
            right: turn([cz, sz, 0.]),
            up: turn([-sz, cz, 0.]),
            fwd: turn([0., 0., -1.]),
            tan: [t * size[0] / size[1], t],
            near: p.near,
            size,
        }
    }
    /// Direction with view depth 1 through a pixel position.
    pub fn ray(&self, x: f64, y: f64) -> V3 {
        let a = (2. * x / self.size[0] - 1.) * self.tan[0];
        let b = (1. - 2. * y / self.size[1]) * self.tan[1];
        along(along(self.fwd, self.right, a), self.up, b)
    }
    /// Pixel position and view depth. The position means nothing unless the depth is positive.
    pub fn place(&self, p: V3) -> V3 {
        let d = sub(p, self.eye);
        let w = dot(d, self.fwd);
        let x = dot(d, self.right) / (w * self.tan[0]);
        let y = dot(d, self.up) / (w * self.tan[1]);
        [(x + 1.) * 0.5 * self.size[0], (1. - y) * 0.5 * self.size[1], w]
    }
    /// Same test as `in_view` in gpu.rs: four side planes, no near plane.
    pub fn sphere(&self, c: V3, r: f64) -> bool {
        let d = sub(c, self.eye);
        let w = dot(d, self.fwd);
        [(dot(d, self.right), self.tan[0]), (dot(d, self.up), self.tan[1])]
            .iter()
            .all(|&(a, t)| w * t - a.abs() >= -r * (1. + t * t).sqrt())
    }
}

/// Lowest and highest drawn terrain per 16 m cell, over every state a tile can
/// be in. A cell is usable only when all `states` were given for its tile.
pub struct Ground {
    pub tiles: [usize; 2],
    pub from: [f64; 2],
    states: u8,
    low: Vec<f64>,
    high: Vec<f64>,
    seen: Vec<u8>,
    /// Open edges that no neighbour is known to close. Any one disables the proof.
    pub defects: usize,
}
impl Ground {
    pub fn new(from: [f64; 2], tiles: [usize; 2], states: u8) -> Self {
        let n = tiles[0] * tiles[1] * TILE * TILE;
        Self {
            tiles,
            from,
            states,
            low: vec![f64::INFINITY; n],
            high: vec![f64::NEG_INFINITY; n],
            seen: vec![0; n],
            defects: 0,
        }
    }
    /// All triangles of one tile in one state. `post` is the shared height field.
    pub fn add(&mut self, at: [usize; 2], tris: impl Iterator<Item = Tri>, post: impl Fn(f32, f32) -> f32) {
        assert!(at[0] < self.tiles[0] && at[1] < self.tiles[1]);
        let span = TILE as f64 * POST;
        let o = [self.from[0] + at[0] as f64 * span, self.from[1] + at[1] as f64 * span];
        let mut low = vec![f64::INFINITY; TILE * TILE];
        let mut high = vec![f64::NEG_INFINITY; TILE * TILE];
        // Signed area against total area finds holes, overlaps and folds.
        let mut area = vec![[0f64; 2]; TILE * TILE];
        // -0. and 0. are one position.
        let key = |p: [f32; 3]| p.map(|v| (v + 0.).to_bits());
        let mut edges: HashMap<([u32; 3], [u32; 3]), i32> = HashMap::new();
        for t in tris {
            for k in 0..3 {
                let (a, b) = (key(t[k]), key(t[(k + 1) % 3]));
                if a < b {
                    *edges.entry((a, b)).or_default() += 1;
                } else {
                    *edges.entry((b, a)).or_default() -= 1;
                }
            }
            let p = t.map(|v| [f64::from(v[0]) - o[0], f64::from(v[2]) - o[1]]);
            let y = t.map(|v| f64::from(v[1]));
            let (y0, y1) = (y[0].min(y[1]).min(y[2]), y[0].max(y[1]).max(y[2]));
            let bound = |a: usize| {
                let lo = p[0][a].min(p[1][a]).min(p[2][a]);
                let hi = p[0][a].max(p[1][a]).max(p[2][a]);
                (lo, hi)
            };
            let (x, z) = (bound(0), bound(1));
            if x.0 < 0. || z.0 < 0. || x.1 > span || z.1 > span {
                self.defects += 1;
                continue;
            }
            let range = |r: (f64, f64)| {
                let i = (r.0 / POST) as usize;
                i..((r.1 / POST).ceil() as usize).max(i + 1).min(TILE)
            };
            for j in range(z) {
                for i in range(x) {
                    let c = j * TILE + i;
                    low[c] = low[c].min(y0);
                    high[c] = high[c].max(y1);
                    let s = clipped(&p, [i as f64 * POST, j as f64 * POST]);
                    area[c][0] += s;
                    area[c][1] += s.abs();
                }
            }
        }
        for (&(a, b), &n) in &edges {
            if n == 0 {
                continue;
            }
            let (a, b) = (a.map(f32::from_bits), b.map(f32::from_bits));
            // Next to cells left out under water. No beam uses them above BASE.
            if n.abs() == 1 && a[1] < 0. && b[1] < 0. {
                continue;
            }
            // Between tiles both sides must use the same posts and the same step.
            let on = |p: [f32; 3], q: usize| {
                let v = f64::from(p[if q < 2 { 0 } else { 2 }]);
                v == o[q / 2] + if q % 2 == 0 { 0. } else { span }
            };
            let rim = (0..4).any(|q| on(a, q) && on(b, q));
            let lattice = |p: [f32; 3]| {
                p[0] % POST as f32 == 0. && p[2] % POST as f32 == 0. && post(p[0], p[2]).to_bits() == p[1].to_bits()
            };
            let step = f64::from((a[0] - b[0]).abs() + (a[2] - b[2]).abs());
            if n.abs() != 1 || !rim || !lattice(a) || !lattice(b) || step != POST {
                self.defects += 1;
            }
        }
        let full = POST * POST;
        for j in 0..TILE {
            for i in 0..TILE {
                let c = j * TILE + i;
                let g = ((at[1] * TILE + j) * self.tiles[0] + at[0]) * TILE + i;
                let tight = (area[c][0].abs() - full).abs() < 1e-3 && (area[c][1] - full).abs() < 1e-3;
                self.low[g] = self.low[g].min(if tight { low[c] } else { f64::NEG_INFINITY });
                self.high[g] = self.high[g].max(if tight { high[c] } else { f64::INFINITY });
                self.seen[g] += 1;
            }
        }
    }
    /// Cells touching a rectangle, borders included. None when it leaves the map.
    fn over(&self, x: [f64; 2], z: [f64; 2], mut f: impl FnMut(usize)) -> Option<()> {
        let r = |v: [f64; 2], a: usize| {
            let n = self.tiles[a] * TILE;
            let lo = ((v[0] - self.from[a]) / POST).ceil() - 1.;
            let hi = ((v[1] - self.from[a]) / POST).floor();
            (lo >= 0. && hi < n as f64).then(|| lo as usize..=hi as usize)
        };
        let (i, j) = (r(x, 0)?, r(z, 1)?);
        for j in j {
            for i in i.clone() {
                f(j * self.tiles[0] * TILE + i);
            }
        }
        Some(())
    }
    pub fn lowest(&self, x: [f64; 2], z: [f64; 2]) -> f64 {
        let mut v = f64::INFINITY;
        self.over(x, z, |c| v = v.min(if self.seen[c] == self.states { self.low[c] } else { f64::NEG_INFINITY }))
            .map_or(f64::NEG_INFINITY, |_| v)
    }
    pub fn highest(&self, x: [f64; 2], z: [f64; 2]) -> f64 {
        let mut v = f64::NEG_INFINITY;
        self.over(x, z, |c| v = v.max(if self.seen[c] == self.states { self.high[c] } else { f64::INFINITY }))
            .map_or(f64::INFINITY, |_| v)
    }
    /// The whole near rectangle is above every terrain state, so all beams start outside
    /// and no crossing is cut away by the near plane.
    pub fn clear(&self, v: &View) -> bool {
        let r = v.near * (1. + v.tan[0].powi(2) + v.tan[1].powi(2)).sqrt() * 1.1 + 0.05;
        let e = v.eye;
        e[1] - r > BASE && e[1] - r > self.highest([e[0] - r, e[0] + r], [e[2] - r, e[2] + r])
    }
}

/// Signed area of a triangle inside one post cell.
fn clipped(p: &[[f64; 2]; 3], at: [f64; 2]) -> f64 {
    let mut poly = [[0f64; 2]; 8];
    poly[..3].copy_from_slice(p);
    let mut n = 3;
    for (axis, sign, limit) in [(0, 1., at[0]), (0, -1., at[0] + POST), (1, 1., at[1]), (1, -1., at[1] + POST)] {
        let mut out = [[0f64; 2]; 8];
        let mut m = 0;
        for k in 0..n {
            let (a, b) = (poly[k], poly[(k + 1) % n]);
            let (da, db) = (sign * (a[axis] - limit), sign * (b[axis] - limit));
            if da >= 0. {
                out[m] = a;
                m += 1;
            }
            if (da > 0. && db < 0.) || (da < 0. && db > 0.) {
                let t = da / (da - db);
                let mut c = [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
                c[axis] = limit;
                out[m] = c;
                m += 1;
            }
        }
        (poly, n) = (out, m);
        if n < 3 {
            return 0.;
        }
    }
    (0..n).map(|k| cross(poly[k], poly[(k + 1) % n])).sum::<f64>() * 0.5
}
fn cross(a: [f64; 2], b: [f64; 2]) -> f64 {
    a[0] * b[1] - a[1] * b[0]
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Seen {
    /// Wholly off screen or behind the near plane. Not an occlusion result.
    Outside,
    /// Crosses the near plane. Always treated as visible.
    Near,
    Open,
    Hidden,
}

#[derive(Clone)]
pub struct Depth {
    pub view: View,
    pub fault: Fault,
    cols: usize,
    rows: usize,
    w: Vec<f64>,
}
impl Depth {
    pub fn new(view: View, fault: Fault) -> Self {
        let cols = (view.size[0] as usize).div_ceil(CELL);
        let rows = (view.size[1] as usize).div_ceil(CELL);
        Self { view, fault, cols, rows, w: vec![f64::INFINITY; cols * rows] }
    }
    pub fn filled(&self) -> usize {
        self.w.iter().filter(|w| w.is_finite()).count()
    }
    /// Both proofs hold on their own, so the nearer one may be kept.
    pub fn join(&mut self, other: &Self) {
        assert_eq!(self.w.len(), other.w.len());
        for (a, b) in self.w.iter_mut().zip(&other.w) {
            *a = a.min(*b);
        }
    }
    fn corners(c: usize, r: usize) -> [[f64; 2]; 4] {
        let n = CELL as f64;
        let (x0, y0) = (c as f64 * n - EDGE, r as f64 * n - EDGE);
        let s = n + 2. * EDGE;
        [[x0, y0], [x0 + s, y0], [x0 + s, y0 + s], [x0, y0 + s]]
    }
    /// Walks every beam until all of it is below the terrain. A point below the
    /// surface can only be reached by crossing it, wherever that happened.
    pub fn ground(&mut self, g: &Ground, far: f64) {
        if g.defects > 0 || !g.clear(&self.view) {
            return;
        }
        for r in 0..self.rows {
            for c in 0..self.cols {
                let rays = Self::corners(c, r).map(|p| self.view.ray(p[0], p[1]));
                let mut w = (self.view.near * 2.).max(4.);
                while w < far {
                    // At one view depth the beam is the hull of its four corners.
                    let mut lo = [f64::INFINITY; 3];
                    let mut hi = [f64::NEG_INFINITY; 3];
                    for d in rays {
                        let p = along(self.view.eye, d, w);
                        for a in 0..3 {
                            lo[a] = lo[a].min(p[a]);
                            hi[a] = hi[a].max(p[a]);
                        }
                    }
                    if lo[1] < BASE {
                        break;
                    }
                    let (x, z) = ([lo[0], hi[0]], [lo[2], hi[2]]);
                    let top = if self.fault == Fault::Upper { g.highest(x, z) } else { g.lowest(x, z) };
                    if top.is_finite() && hi[1] <= top - SKIN {
                        let slot = &mut self.w[r * self.cols + c];
                        *slot = slot.min(w);
                        break;
                    }
                    w += (w * 0.004).max(4.);
                }
            }
        }
    }
    /// A real triangle, or a quad drawn as (0,1,2) and (0,2,3). It need not be flat.
    pub fn face(&mut self, p: &[V3]) {
        debug_assert!(p.len() == 3 || p.len() == 4);
        let n = p.len();
        let mut q = [[0f64; 3]; 4];
        for (q, &p) in q.iter_mut().zip(p) {
            *q = self.view.place(p);
            // Cut by the near plane: whatever is left may have a hole here.
            if q[2] <= if self.fault == Fault::NoNear { 0. } else { self.view.near * 1.01 } {
                return;
            }
        }
        let q = &q[..n];
        let bound = |a: usize| {
            q.iter().fold((f64::INFINITY, f64::NEG_INFINITY), |b, v| (b.0.min(v[a]), b.1.max(v[a])))
        };
        let (bx, by) = (bound(0), bound(1));
        let least = if self.fault == Fault::Outer { 0. } else { CELL as f64 + 2. * EDGE };
        if bx.1 - bx.0 < least || by.1 - by.0 < least {
            return;
        }
        let turn = |a: V3, b: V3, x: f64, y: f64| (b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]);
        let side = turn(q[0], q[1], q[2][0], q[2][1]).signum();
        // Strictly convex on screen, or the two triangles do not add up to its outline.
        if (0..n).any(|k| {
            let c = q[(k + 2) % n];
            side * turn(q[k], q[(k + 1) % n], c[0], c[1]) <= 1e-6
        }) {
            return;
        }
        let range = |b: (f64, f64), n: usize| {
            let lo = ((b.0 - EDGE) / CELL as f64).floor().clamp(0., n as f64) as usize;
            let hi = ((b.1 + EDGE) / CELL as f64).ceil().clamp(0., n as f64) as usize;
            lo..hi
        };
        let farthest = q.iter().fold(0f64, |m, v| m.max(v[2]));
        for r in range(by, self.rows) {
            for c in range(bx, self.cols) {
                let at = Self::corners(c, r);
                let inside = |p: &[f64; 2]| (0..n).all(|k| side * turn(q[k], q[(k + 1) % n], p[0], p[1]) >= 0.);
                let w = if self.fault == Fault::Outer {
                    if !at.iter().any(inside) {
                        continue;
                    }
                    farthest
                } else {
                    if !at.iter().all(inside) {
                        continue;
                    }
                    // 1/w is linear on screen, so its extremes are at the corners.
                    let mut inv = (f64::INFINITY, f64::NEG_INFINITY);
                    for t in 1..n - 1 {
                        let (a, b, d) = (q[0], q[t], q[t + 1]);
                        let full = turn(a, b, d[0], d[1]);
                        for p in at {
                            let u = turn(b, d, p[0], p[1]) / full;
                            let v = turn(d, a, p[0], p[1]) / full;
                            let i = u / a[2] + v / b[2] + (1. - u - v) / d[2];
                            inv = (inv.0.min(i), inv.1.max(i));
                        }
                    }
                    let i = if self.fault == Fault::Nearest { inv.1 } else { inv.0 };
                    if !(i > 0.) {
                        continue;
                    }
                    1. / i
                };
                let slot = &mut self.w[r * self.cols + c];
                *slot = slot.min(w);
            }
        }
    }
    /// Everything inside the box is hidden, or not.
    pub fn test(&self, lo: V3, hi: V3) -> Seen {
        let (mut x, mut y) = ((f64::INFINITY, f64::NEG_INFINITY), (f64::INFINITY, f64::NEG_INFINITY));
        let mut nearest = f64::INFINITY;
        let mut behind = 0;
        for k in 0..8 {
            let p = self.view.place(std::array::from_fn(|a| if k >> a & 1 == 0 { lo[a] } else { hi[a] }));
            nearest = nearest.min(p[2]);
            behind += u8::from(p[2] <= self.view.near);
            x = (x.0.min(p[0]), x.1.max(p[0]));
            y = (y.0.min(p[1]), y.1.max(p[1]));
        }
        if behind == 8 {
            return Seen::Outside;
        }
        if behind > 0 {
            return Seen::Near;
        }
        if x.1 + EDGE < 0. || y.1 + EDGE < 0. || x.0 - EDGE > self.view.size[0] || y.0 - EDGE > self.view.size[1] {
            return Seen::Outside;
        }
        let range = |b: (f64, f64), n: usize| {
            let lo = ((b.0 - EDGE) / CELL as f64).floor().clamp(0., (n - 1) as f64) as usize;
            let hi = ((b.1 + EDGE) / CELL as f64).floor().clamp(0., (n - 1) as f64) as usize;
            lo..=hi
        };
        for r in range(y, self.rows) {
            for c in range(x, self.cols) {
                let w = self.w[r * self.cols + c];
                if !(w + w * 1e-3 + 0.05 < nearest) {
                    return Seen::Open;
                }
            }
        }
        Seen::Hidden
    }
}
