//! Submit to the planar mirror only what a visible sea fragment can sample.
//!
//! sea_fs is the only reader of the mirror texture. Its lookup is the
//! fragment's own screen position plus a bounded ripple offset, a short
//! filter tap and one bilinear texel, on a repeat sampler. `Gate` marks a
//! superset of those texels from the terrain posts that can hold open water.
//! A static tile whose mirrored bounds miss every mark cannot change the
//! frame. Nothing here depends on ray coverage, distance or occlusion.
//!
//! The mask is stored on axes turned with the horizon, so that banking
//! cameras do not widen the shoreline into a coarse staircase.
use super::{survey, Mesh, Tile};
use glam::{Mat3, Mat4, Vec3, Vec4};

const COLS: usize = 128;
const ROWS: usize = 256;
const CELL: f32 = 32.;
/// Survey half width in cells, and half width of the traversal root. The
/// sea grid ends 35 915 m from the eye.
const HALF: i32 = 768;
const ROOT: i32 = 2048;
/// Highest sea vertex is 3.334 m. Cells with all posts above this level are
/// never refined by relief::refine at sea level, so both terrain meshes stay
/// above the water there.
const DRY: f32 = 5.;
const SWELL: f32 = 3.5;
/// Largest lowering applied by relief::coast_post near an inland level.
const RESIDUAL: f32 = 19.;
const NEAR_W: f32 = 0.25;
/// Rounding allowance in screen units.
const EPS: f32 = 2e-5;
const WET: u8 = 1;
const LAND: u8 = 2;

type Bounds = [Vec3; 2];
/// u0, u1, v0, v1 with v downwards.
type Rect = [f32; 4];
/// Rows taking clip xy to mask xy. Both stay within -1..=1 on screen.
type Axes = [[f32; 2]; 2];

/// Exact source bounds, or None for anything the vertex shader can move.
pub(crate) fn extents(m: &Mesh, tiles: &[Tile]) -> Box<[Option<Bounds>]> {
    tiles
        .iter()
        .map(|t| {
            let mut b = [Vec3::INFINITY, Vec3::NEG_INFINITY];
            for &i in &m.indices[t.far.start as usize..t.far.end as usize] {
                let v = &m.vertices[i as usize];
                let p = Vec3::from(v.p);
                if !survey::fixed_part(v.part) || !p.is_finite() {
                    return None;
                }
                b = [b[0].min(p), b[1].max(p)];
            }
            (!t.far.is_empty()).then_some(b)
        })
        .collect()
}

/// Pyramid over the 32 m survey cells. Each entry records whether open sea
/// and dry land occur below it.
pub(crate) struct Shore {
    levels: Vec<Box<[u8]>>,
}
impl Shore {
    pub(crate) fn survey(heights: &[f32]) -> Self {
        Self::new(heights, |x, z| {
            let (x, z) = (f64::from(x), f64::from(z));
            // coast_post returns the base survey, or a 0.3 m ripple, here.
            if sky_world::kovik::height(x, z).is_some()
                || sky_world::kovik::stage(x, z).is_some()
                || sky_world::eastern::contains(x, z)
            {
                0.
            } else {
                sky_world::water(x, z) as f32
            }
        })
    }
    fn new(heights: &[f32], inland: impl Fn(f32, f32) -> f32) -> Self {
        let side = 2 * HALF as usize;
        let nodes = 2 * side + 1;
        assert_eq!(heights.len(), nodes * nodes);
        let mut base = vec![LAND; side * side].into_boxed_slice();
        for (k, cell) in base.iter_mut().enumerate() {
            let (i, j) = (k % side, k / side);
            let mut low = f32::INFINITY;
            let mut valid = true;
            for row in 0..3 {
                let at = (2 * j + row) * nodes + 2 * i;
                for &h in &heights[at..at + 3] {
                    valid &= h.is_finite();
                    low = low.min(h);
                }
            }
            let mut wet = !valid || low < DRY;
            if !wet && low < DRY + RESIDUAL {
                // A refined bank of a low inland lake may dip below its posts.
                let x = (i as i32 - HALF) as f32 * CELL;
                let z = (j as i32 - HALF) as f32 * CELL;
                wet = [(8., 8.), (24., 8.), (8., 24.), (24., 24.)]
                    .iter()
                    .any(|&(a, b)| inland(x + a, z + b) > 0.);
            }
            if wet {
                *cell = WET;
            }
        }
        let mut levels = vec![base];
        let mut n = side;
        while n > side / 256 {
            let below = levels.last().unwrap();
            let next = (0..n * n / 4)
                .map(|k| {
                    let a = k / (n / 2) * 2 * n + k % (n / 2) * 2;
                    below[a] | below[a + 1] | below[a + n] | below[a + n + 1]
                })
                .collect();
            levels.push(next);
            n /= 2;
        }
        Self { levels }
    }
    fn state(&self, i: i32, j: i32, size: i32) -> u8 {
        let outside = |a: i32| a + size <= -HALF || a >= HALF;
        if outside(i) || outside(j) {
            return WET;
        }
        if size > 256 {
            return WET | LAND;
        }
        let level = size.trailing_zeros();
        let side = (2 * HALF) >> level;
        self.levels[level as usize][(((j + HALF) >> level) * side + ((i + HALF) >> level)) as usize]
    }
}

pub(crate) struct View {
    pub vp: Mat4,
    /// Camera relative to `origin`, as in g.eye and g.origin.
    pub eye: Vec3,
    pub origin: Vec3,
    pub cutoff: f32,
    pub strong_waves: bool,
    pub screen: [u32; 2],
    pub mirror: [u32; 2],
}

/// Texels of the mirror that the sea may read in this frame.
pub(crate) struct Gate {
    rows: [u128; ROWS],
    vp: Mat4,
    axes: Axes,
    origin: Vec3,
    mirror: [u32; 2],
}

fn ramp(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0., 1.);
    t * t * (3. - 2. * t)
}

/// Bound |chop.x| and |chop.y| of sea_fs for all distances in lo..=hi.
/// noise() is in [0,1], so gradient() is in [-1,1] and fbm() in [0,1.027].
fn chop(lo: f32, hi: f32, strong: bool) -> [f32; 2] {
    let fall = |a, b| 1. - ramp(a, b, lo);
    let glint = if lo < 8400. { ramp(160., 563., hi) * fall(2100., 8400.) } else { 0. };
    let slope = 0.33 * fall(145., 760.) + 0.145 * fall(16., 154.);
    [0.41f32, 0.235].map(|swell| {
        let swell = if strong { swell * 1.38 } else { swell };
        let delta = swell * fall(370., 2300.) + 0.055 * ramp(150., 1200., hi);
        let broad = (delta + 0.847 * slope) * (1. - 0.83 * ramp(55., 690., lo));
        (broad + glint * 0.073 * 2.303) * if strong { 1.2444 } else { 1.02 }
    })
}

/// Mask rows follow the world horizon for any roll or off-axis lens.
fn level_axes(vp: &Mat4) -> Axes {
    let t = vp.transpose();
    let m = Mat3::from_cols(t.x_axis.truncate(), t.y_axis.truncate(), t.w_axis.truncate());
    let (mut a, mut b) = (0., 1.);
    if m.determinant().abs() > 1e-9 {
        // The horizon is the image line k.x * x + k.y * y + k.z = 0.
        let k = m.inverse() * Vec3::Y;
        let n = k.x.hypot(k.y);
        if n > 0. && n > 1e-3 * k.z.abs() {
            (a, b) = (k.x / n, k.y / n);
        }
    }
    let r = 1. / (a.abs() + b.abs());
    [[b * r, -a * r], [a * r, b * r]]
}
fn turn(axes: &Axes, x: f32, y: f32) -> [f32; 2] {
    axes.map(|[a, b]| a * x + b * y)
}
/// Half extents on the mask axes of a box with half extents e on screen.
fn spread(axes: &Axes, e: [f32; 2]) -> [f32; 2] {
    axes.map(|[a, b]| a.abs() * e[0] + b.abs() * e[1])
}
const EMPTY: Rect = [f32::INFINITY, f32::NEG_INFINITY, f32::INFINITY, f32::NEG_INFINITY];
fn include(r: &mut Rect, [x, y]: [f32; 2]) {
    let (u, v) = (0.5 + 0.5 * x, 0.5 - 0.5 * y);
    *r = [r[0].min(u), r[1].max(u), r[2].min(v), r[3].max(v)];
}
fn grow(r: Rect, e: [f32; 2]) -> Rect {
    [r[0] - e[0], r[1] + e[0], r[2] - e[1], r[3] + e[1]]
}
fn off_screen(r: &Rect) -> bool {
    r[1] < 0. || r[0] > 1. || r[3] < 0. || r[2] > 1.
}

/// Bounds on screen and on the mask of the part of a box in front of the
/// eye, not clamped to the view. None if the whole box is behind it.
fn project(vp: &Mat4, axes: &Axes, lo: Vec3, hi: Vec3) -> Option<[Rect; 2]> {
    let corner: [Vec4; 8] = std::array::from_fn(|i| {
        let pick = |bit: usize, a: f32, b: f32| if i & bit == 0 { a } else { b };
        *vp * Vec3::new(pick(1, lo.x, hi.x), pick(2, lo.y, hi.y), pick(4, lo.z, hi.z)).extend(1.)
    });
    let mut r = [EMPTY; 2];
    let mut add = |c: Vec4| {
        let (x, y) = (c.x / c.w, c.y / c.w);
        include(&mut r[0], [x, y]);
        include(&mut r[1], turn(axes, x, y));
    };
    for (i, &a) in corner.iter().enumerate() {
        if a.w >= NEAR_W {
            add(a);
        }
        for bit in [1, 2, 4] {
            let b = corner[i ^ bit];
            if i & bit == 0 && (a.w < NEAR_W) != (b.w < NEAR_W) {
                let mut c = a + (b - a) * ((NEAR_W - a.w) / (b.w - a.w));
                c.w = NEAR_W;
                add(c);
            }
        }
    }
    (r[0][0] <= r[0][1]).then_some(r)
}

/// Lookups from the screen interval [a,b] after the ripple, the shader
/// clamp, the filter taps and one texel. Entries 1 and 2 are repeat wraps.
fn lookups(a: f32, b: f32, ripple: f32, tap: f32) -> [Option<[f32; 2]>; 3] {
    let a = (a - ripple).clamp(0.002, 0.998) - tap;
    let b = (b + ripple).clamp(0.002, 0.998) + tap;
    [
        Some([a.max(0.), b.min(1.)]),
        (a < 0.).then_some([a + 1., 1.]),
        (b > 1.).then_some([0., b - 1.]),
    ]
}
fn screen_rect(axes: &Axes, u: [f32; 2], v: [f32; 2]) -> Rect {
    let mut r = EMPTY;
    for u in u {
        for v in v {
            include(&mut r, turn(axes, 2. * u - 1., 1. - 2. * v));
        }
    }
    r
}
/// First and last mask row, and the column bits, that a rectangle touches.
type Mark = (usize, usize, u128);
fn mark(r: Rect) -> Mark {
    let at = |x: f32, n: usize| ((x.clamp(0., 1.) * n as f32) as usize).min(n - 1);
    let (a, b) = (at(r[0], COLS), at(r[1], COLS));
    let bits = (u128::MAX >> (COLS - 1 - (b - a))) << a;
    (at(r[2], ROWS), at(r[3], ROWS), bits)
}

impl Gate {
    /// None keeps the original submission. Used below the lowest safe eye
    /// height, off the map, and if the traversal exceeds its budget.
    pub(crate) fn new(shore: &Shore, v: &View) -> Option<Self> {
        let eye = v.eye + v.origin;
        if !(10. ..1e5).contains(&eye.y)
            || !(eye.x.abs().max(eye.z.abs()) < 29000.)
            || !v.vp.is_finite()
            || v.screen.contains(&0)
            || v.mirror.contains(&0)
        {
            return None;
        }
        let t = v.vp.transpose();
        let sides = [t.w_axis + t.x_axis, t.w_axis - t.x_axis, t.w_axis + t.y_axis, t.w_axis - t.y_axis];
        // warp in sea_fs uses the x and z columns of the main projection.
        let lens = [
            [v.vp.x_axis.x.abs() * 0.079, v.vp.z_axis.x.abs() * 0.079],
            [v.vp.x_axis.y.abs() * 0.134, v.vp.z_axis.y.abs() * 0.134],
        ];
        let axes = level_axes(&v.vp);
        let signed = axes.map(|[a, b]| {
            [
                (a * v.vp.x_axis.x * 0.079 - b * v.vp.x_axis.y * 0.134).abs(),
                (a * v.vp.z_axis.x * 0.079 - b * v.vp.z_axis.y * 0.134).abs(),
            ]
        });
        let pixel = v.screen.map(|n| 1. / n as f32 + EPS);
        let tap = [
            0.0005 + 1. / v.mirror[0] as f32 + EPS,
            0.0036 + 1. / v.mirror[1] as f32 + EPS,
        ];
        let mut gate = Self {
            rows: [0; ROWS],
            vp: v.vp,
            axes,
            origin: v.origin,
            mirror: v.mirror,
        };
        let mut stack = Vec::with_capacity(256);
        stack.push((-ROOT, -ROOT, 2 * ROOT));
        let mut visits = 0;
        while let Some((i, j, size)) = stack.pop() {
            visits += 1;
            if visits > 60_000 {
                return None;
            }
            let mut state = shore.state(i, j, size);
            let a = Vec3::new(i as f32 * CELL, 0., j as f32 * CELL) - v.origin;
            let b = a + Vec3::new(size as f32 * CELL, 0., size as f32 * CELL);
            let gap = (a - v.eye).max(v.eye - b).max(Vec3::ZERO);
            let far = (a - v.eye).abs().max((b - v.eye).abs());
            let level = gap.x.hypot(gap.z);
            // Coarse land is dropped beyond the weather cutoff. The sea is not.
            if far.length() + SWELL >= v.cutoff {
                state = WET;
            }
            if state & WET == 0 {
                continue;
            }
            // Swell ends at 1008 m, plus the largest grid triangle there.
            let wave = level < 1100.;
            let lift = Vec3::Y * if wave { SWELL } else { 0.05 };
            let (lo, hi) = (a - lift, b + lift);
            if sides.iter().any(|s| {
                let n = s.truncate();
                n.dot((lo + hi) * 0.5) + n.abs().dot((hi - lo) * 0.5) + s.w < 0.
            }) {
                continue;
            }
            let Some([seen, area]) = project(&v.vp, &axes, lo, hi) else {
                continue;
            };
            if off_screen(&seen) {
                continue;
            }
            let near = level.hypot((gap.y - SWELL).max(0.));
            let c = chop(near, far.length() + SWELL, v.strong_waves);
            let steady = 1. - 0.55 * ramp(1200., 5200., near);
            let lift = if wave { 0.0301 } else { 0. };
            let mut ripple: [f32; 2] =
                std::array::from_fn(|k| (c[0] * lens[k][0] + c[1] * lens[k][1]) * steady + pixel[k]);
            ripple[1] += lift;
            let u = [seen[0].max(0.), seen[1].min(1.)];
            let w = [seen[2].max(0.), seen[3].min(1.)];
            let inside = |r: [f32; 2], e: f32| r[0] - e >= 0.002 && r[1] + e <= 0.998;
            let margin = if inside(u, ripple[0]) && inside(w, ripple[1]) {
                // No clamp: x and y ripples partly cancel on turned axes.
                let fixed = spread(&axes, [pixel[0] + tap[0], pixel[1] + tap[1] + lift]);
                std::array::from_fn(|k| (c[0] * signed[k][0] + c[1] * signed[k][1]) * steady + fixed[k])
            } else {
                spread(&axes, std::array::from_fn(|k| ripple[k].max(0.002) + tap[k]))
            };
            let mut marks: [Mark; 9] = [mark(grow(area, margin)); 9];
            let mut count = 1;
            let us = lookups(u[0], u[1], ripple[0], tap[0]);
            let ws = lookups(w[0], w[1], ripple[1], tap[1]);
            for (i, a) in us.iter().enumerate() {
                for (j, b) in ws.iter().enumerate() {
                    if let (true, Some(a), Some(b)) = (i + j > 0, a, b) {
                        marks[count] = mark(screen_rect(&axes, *a, *b));
                        count += 1;
                    }
                }
            }
            let marks = &marks[..count];
            if marks.iter().all(|&(a, b, bits)| gate.rows[a..=b].iter().all(|m| m & bits == bits)) {
                continue;
            }
            let width = (area[1].min(1.) - area[0].max(0.)) * COLS as f32;
            let height = (area[3].min(1.) - area[2].max(0.)) * ROWS as f32;
            let limit = if state & LAND == 0 { [6., 4.] } else { [1.5, 1.5] };
            if size == 1 || (width <= limit[0] && height <= limit[1]) {
                for &(a, b, bits) in marks {
                    for m in &mut gate.rows[a..=b] {
                        *m |= bits;
                    }
                }
                continue;
            }
            let h = size / 2;
            stack.extend([(i, j, h), (i + h, j, h), (i, j + h, h), (i + h, j + h, h)]);
        }
        Some(gate)
    }

    /// Unknown or moving bounds are always submitted.
    pub(crate) fn sees(&self, bounds: Option<&Bounds>) -> bool {
        let Some([a, b]) = bounds else {
            return true;
        };
        // Every mirror pipeline drops geometry below the water plane.
        if b.y < 0. {
            return false;
        }
        let pad = Vec3::splat(0.05);
        let lo = Vec3::new(a.x, -b.y, a.z) - self.origin - pad;
        let hi = Vec3::new(b.x, -a.y.max(0.), b.z) - self.origin + pad;
        let Some([seen, area]) = project(&self.vp, &self.axes, lo, hi) else {
            return false;
        };
        if off_screen(&seen) {
            return false;
        }
        // Marks are texel centres. Allow for raster snapping only.
        let slack = spread(&self.axes, self.mirror.map(|n| 0.1 / n as f32 + EPS));
        self.any(grow(area, slack))
    }
    fn any(&self, r: Rect) -> bool {
        let (a, b, bits) = mark(r);
        self.rows[a..=b].iter().any(|m| m & bits != 0)
    }

    /// Disjoint scissors [x,y,w,h] that cover all marked texels. The sky
    /// volume need not be evaluated anywhere else.
    pub(crate) fn bands(&self) -> impl Iterator<Item = [u32; 4]> + '_ {
        const N: u32 = 16;
        // First texel whose centre is not left of k / N.
        let edge = |k: u32, size: u32| (2 * k * size + N - 1) / (2 * N);
        let at = |k: u32| k as f32 / N as f32;
        (0..N).filter_map(move |j| {
            let v = [at(j), at(j + 1)];
            let hit = |i: &u32| {
                self.any(grow(screen_rect(&self.axes, [at(*i), at(*i + 1)], v), [EPS; 2]))
            };
            let first = (0..N).find(hit)?;
            let last = (first..N).rev().find(hit)?;
            let [w, h] = self.mirror;
            let (x0, x1) = (edge(first, w), edge(last + 1, w));
            let (y0, y1) = (edge(j, h), edge(j + 1, h));
            (x1 > x0 && y1 > y0).then(|| [x0, y0, x1 - x0, y1 - y0])
        })
    }
}

/// `SKY_MIRROR_GATE=off` restores the original submission for A/B runs.
pub(crate) fn enabled() -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *ON.get_or_init(|| std::env::var_os("SKY_MIRROR_GATE").is_none_or(|v| v != "off"))
}

/// `SKY_MIRROR_GATE=log` prints submitted / original mirror triangles.
pub(crate) fn log(sent: u32, original: u32, ranges: u32, micros: u128) {
    static LOG: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    if *LOG.get_or_init(|| std::env::var_os("SKY_MIRROR_GATE").is_some_and(|v| v == "log")) {
        eprintln!("MIRROR_GATE sent={sent} original={original} draws={ranges} mask_us={micros}");
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::world::Vertex;

    const NODES: usize = 4 * HALF as usize + 1;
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
    /// Sea west of x = 0, a 40 m plateau to the east with one inlet.
    fn shore() -> Shore {
        let mut h = vec![40f32; NODES * NODES];
        for (k, y) in h.iter_mut().enumerate() {
            let x = (k % NODES) as f32 * 16. - 24576.;
            let z = (k / NODES) as f32 * 16. - 24576.;
            if x < 0. || (x < 2000. && (400. ..640.).contains(&z)) {
                *y = -20.;
            }
        }
        Shore::new(&h, |_, _| 0.)
    }
    fn water(x: f32, z: f32) -> bool {
        x < 0. || (x < 2000. && (400. ..640.).contains(&z))
    }
    fn view(eye: Vec3, look: Vec3, roll: f32) -> View {
        let up = glam::Quat::from_axis_angle((look - eye).normalize(), roll) * Vec3::Y;
        let origin = eye - Vec3::new(3., 6., -20.);
        View {
            vp: Mat4::perspective_infinite_reverse_rh(1.05, 1.42, 0.55)
                * Mat4::look_at_rh(eye - origin, look - origin, up),
            eye: eye - origin,
            origin,
            cutoff: f32::INFINITY,
            strong_waves: roll > 0.,
            screen: [1536, 1081],
            mirror: [768, 541],
        }
    }
    fn marked(g: &Gate, texel: [i64; 2]) -> bool {
        let [x, y] = [0, 1].map(|k| {
            let n = i64::from(g.mirror[k]);
            (texel[k].rem_euclid(n) as f32 + 0.5) / n as f32
        });
        let [x, y] = turn(&g.axes, 2. * x - 1., 1. - 2. * y);
        let (row, col) = ((0.5 - 0.5 * y) * ROWS as f32, (0.5 + 0.5 * x) * COLS as f32);
        g.rows[row as usize] >> (col as usize) & 1 != 0
    }

    #[test]
    fn every_possible_sea_lookup_is_marked() {
        let shore = shore();
        let mut d = Dice(41);
        let mut samples = 0;
        for k in 0..24 {
            let eye = Vec3::new(d.span(-5000., 1500.), d.span(30., 1000.), d.span(-3000., 3000.));
            let look = eye + Vec3::new(d.span(-1., 1.), d.span(-0.5, -0.02), d.span(-1., 1.)) * 900.;
            let v = view(eye, look, (k % 4) as f32 * 0.35);
            let g = Gate::new(&shore, &v).unwrap();
            let inv = v.vp.inverse();
            for _ in 0..6000 {
                let uv = [d.unit(), d.unit()];
                let q = inv * Vec4::new(uv[0] * 2. - 1., 1. - 2. * uv[1], 0.01, 1.);
                let ray = (q.truncate() / q.w - v.eye).normalize();
                let t = -(eye.y) / ray.y;
                let p = eye + ray * t;
                if ray.y >= -1e-4 || t > 30000. || !water(p.x, p.z) {
                    continue;
                }
                samples += 1;
                let c = chop(t, t, v.strong_waves).map(|c| c * d.span(-1., 1.));
                let steady = 1. - 0.55 * ramp(1200., 5200., t);
                let warp = [
                    c[0] * v.vp.x_axis.x + c[1] * v.vp.z_axis.x,
                    c[0] * v.vp.x_axis.y + c[1] * v.vp.z_axis.y,
                ];
                let lift = if t < 1008. { d.span(-0.03, 0.03) } else { 0. };
                let tap = d.span(-1., 1.).signum();
                let look = [
                    (uv[0] + warp[0] * 0.079 * steady).clamp(0.002, 0.998) + tap * 0.0005,
                    (uv[1] + warp[1] * 0.134 * steady + lift).clamp(0.002, 0.998) + tap * 0.0035,
                ];
                let base = [0, 1].map(|i| (look[i] * v.mirror[i] as f32 - 0.5).floor() as i64);
                for (x, y) in [(0, 0), (1, 0), (0, 1), (1, 1)] {
                    assert!(marked(&g, [base[0] + x, base[1] + y]), "{eye} {uv:?} {look:?}");
                }
            }
        }
        assert!(samples > 20000);
    }

    #[test]
    fn a_tile_with_a_marked_texel_is_kept() {
        let shore = shore();
        let mut d = Dice(7);
        let mut dropped = 0;
        let mut covered = 0;
        for _ in 0..40 {
            let eye = Vec3::new(d.span(-5000., -300.), d.span(40., 900.), d.span(-2000., 2000.));
            let v = view(eye, eye + Vec3::new(900., d.span(-300., -40.), d.span(-300., 300.)), 0.);
            let g = Gate::new(&shore, &v).unwrap();
            for _ in 0..60 {
                let a = Vec3::new(d.span(-500., 9000.), 40., d.span(-5000., 5000.));
                let b = a + Vec3::new(d.span(20., 448.), d.span(5., 250.), d.span(20., 448.));
                let kept = g.sees(Some(&[a, b]));
                dropped += u32::from(!kept);
                let inv = v.vp.inverse();
                for _ in 0..40 {
                    let p = Vec3::new(d.span(a.x, b.x), -d.span(a.y, b.y), d.span(a.z, b.z));
                    let c = v.vp * (p - v.origin).extend(1.);
                    if c.w <= 0. || c.x.abs() >= c.w || c.y.abs() >= c.w {
                        continue;
                    }
                    let uv = [0.5 + 0.5 * c.x / c.w, 0.5 - 0.5 * c.y / c.w];
                    let texel = [0, 1].map(|i| (uv[i] * v.mirror[i] as f32) as i64);
                    // The rasteriser covers a texel only if the ray through
                    // its centre meets the mirrored box.
                    let mid = [0, 1].map(|i| (texel[i] as f32 + 0.5) / v.mirror[i] as f32);
                    let q = inv * Vec4::new(2. * mid[0] - 1., 1. - 2. * mid[1], 0.01, 1.);
                    let ray = q.truncate() / q.w - v.eye;
                    let s = (Vec3::new(a.x, -b.y, a.z) - v.origin - v.eye) / ray;
                    let t = (Vec3::new(b.x, -a.y, b.z) - v.origin - v.eye) / ray;
                    if s.min(t).max_element() > s.max(t).min_element() {
                        continue;
                    }
                    covered += u32::from(marked(&g, texel));
                    assert!(kept || !marked(&g, texel));
                }
            }
        }
        assert!(dropped > 200 && covered > 1000, "{dropped} {covered}");
    }

    #[test]
    fn waterfront_stays_and_deep_inland_goes() {
        let eye = Vec3::new(-6000., 760., 0.);
        let g = Gate::new(&shore(), &view(eye, Vec3::new(1500., 0., 0.), 0.)).unwrap();
        let tile = |x: f32| [Vec3::new(x, 40., -200.), Vec3::new(x + 400., 120., 200.)];
        assert!(g.sees(Some(&tile(0.))));
        assert!(!g.sees(Some(&tile(9000.))));
        assert!(g.sees(None));
        assert!(!g.sees(Some(&[Vec3::splat(-9.), Vec3::splat(-2.)])));
    }

    #[test]
    fn mask_rows_follow_a_banked_horizon() {
        let eye = Vec3::new(-6000., 760., 0.);
        for roll in [-1.2f32, -0.6, 0., 0.3, 1.5] {
            let v = view(eye, Vec3::new(1500., 0., 300.), roll);
            let axes = level_axes(&v.vp);
            let rows = [-0.5f32, 0., 0.5].map(|a| {
                let c = v.vp * Vec4::new(a.cos(), 0., a.sin(), 0.);
                turn(&axes, c.x / c.w, c.y / c.w)[1]
            });
            assert!((rows[0] - rows[1]).abs() < 1e-4 && (rows[2] - rows[1]).abs() < 1e-4);
            for (x, y) in [(-1., -1.), (1., -1.), (-1., 1.), (1., 1.)] {
                assert!(turn(&axes, x, y).iter().all(|a| a.abs() < 1.0001));
            }
        }
    }

    #[test]
    fn unsafe_views_keep_the_original_submission() {
        let s = shore();
        assert!(Gate::new(&s, &view(Vec3::new(-900., 9., 0.), Vec3::ZERO, 0.)).is_none());
        let mut v = view(Vec3::new(-900., 90., 0.), Vec3::ZERO, 0.);
        v.vp.x_axis.x = f32::NAN;
        assert!(Gate::new(&s, &v).is_none());
        // Beyond the weather cutoff there may be no land above the sea.
        let mut v = view(Vec3::new(-6000., 760., 0.), Vec3::new(1500., 0., 0.), 0.);
        let clear = Gate::new(&s, &v).unwrap();
        v.cutoff = 4725.;
        let mist = Gate::new(&s, &v).unwrap();
        assert!(clear.rows.iter().zip(&mist.rows).all(|(a, b)| a & !b == 0));
        assert_ne!(clear.rows, mist.rows);
    }

    #[test]
    fn repeat_addressing_and_scissors_cover_the_marks() {
        let near = |a: Option<[f32; 2]>, b: [f32; 2]| {
            let a = a.unwrap();
            assert!((a[0] - b[0]).abs() < 1e-5 && (a[1] - b[1]).abs() < 1e-5, "{a:?} {b:?}");
        };
        let r = lookups(0., 0.1, 0., 0.005);
        near(r[0], [0., 0.105]);
        near(r[1], [0.997, 1.]);
        assert!(r[2].is_none());
        let r = lookups(0.9, 1., 0., 0.005);
        near(r[0], [0.895, 1.]);
        near(r[2], [0., 0.003]);
        assert!(r[1].is_none());
        assert_eq!(mark([0., 1., 0., 1.]), (0, ROWS - 1, u128::MAX));
        assert_eq!(mark([0.999, 1.2, 0.5, 0.5]), (ROWS / 2, ROWS / 2, 1 << 127));
        let mut g = Gate {
            rows: [0; ROWS],
            vp: Mat4::IDENTITY,
            axes: [[1., 0.], [0., 1.]],
            origin: Vec3::ZERO,
            mirror: [769, 541],
        };
        g.rows[0] = 1 << 127 | 1 << 90;
        g.rows[200] = 3 << 20;
        let mut hits = vec![0u8; 769 * 541];
        for [x, y, w, h] in g.bands() {
            for j in y..y + h {
                for i in x..x + w {
                    hits[(j * 769 + i) as usize] += 1;
                }
            }
        }
        for (k, &n) in hits.iter().enumerate() {
            assert!(n <= 1);
            assert!(n == 1 || !marked(&g, [k as i64 % 769, k as i64 / 769]));
        }
    }

    #[test]
    fn cells_follow_all_nine_posts_and_low_lakes() {
        let mut h = vec![6f32; NODES * NODES];
        h[(2 * 10 + 1) * NODES + 2 * 20 + 1] = 4.9;
        h[(2 * 30) * NODES + 2 * 40] = f32::NAN;
        let s = Shore::new(&h, |x, _| if x > 24000. { 9. } else { 0. });
        let at = |i: i32, j: i32| s.state(i - HALF, j - HALF, 1);
        assert_eq!((at(20, 10), at(21, 10), at(19, 9)), (WET, LAND, LAND));
        assert!([(40, 30), (39, 30), (40, 29), (39, 29)].iter().all(|&(i, j)| at(i, j) == WET));
        assert_eq!((at(1535, 700), at(1400, 700)), (WET, LAND));
        assert_eq!(s.state(-HALF, -HALF, 256), WET | LAND);
        assert_eq!(s.state(HALF, 0, 256), WET);
    }

    #[test]
    fn moving_vertices_have_no_bounds() {
        let mut m = Mesh::default();
        m.vertices = [0., 5., 9.]
            .map(|x| Vertex { p: [x, 2. * x, -x], n: [0.; 3], paint: [0.; 4], part: 3.5 })
            .to_vec();
        m.indices = vec![0, 1, 2];
        let tile = Tile { center: Vec3::ZERO, radius: 9., reach: 9., id: 0, far: 0..3 };
        let b = extents(&m, std::slice::from_ref(&tile));
        assert_eq!(b[0], Some([Vec3::new(0., 0., -9.), Vec3::new(9., 18., 0.)]));
        for part in [4., 6., 10., 57., 70., 83., 87., 88., 91.] {
            m.vertices[1].part = part;
            assert!(extents(&m, std::slice::from_ref(&tile))[0].is_none());
        }
    }

    /// The bounds above restate these shader lines. Rederive them together.
    #[test]
    fn shader_lookup_matches_the_bound() {
        let s = include_str!("../../shaders/scene.wgsl");
        for line in [
            "let lookup=clamp(uv+warp*vec2f(.079,.134)*steady+vec2f(0.,s.local.z*.009*(1.-aerial)),vec2f(.002),vec2f(.998));",
            "let warp=vec2f(dot(chop,vec2f(g.vp[0].x,g.vp[2].x)),dot(chop,vec2f(g.vp[0].y,g.vp[2].y)));",
            "let smudge=vec2f(.0005,.0018+.0017*broad);",
            "let steady=1.-.55*smoothstep(1200.,5200.,dist);",
            "if dist<760.{rough=gradient(w/410.)*.19+gradient(u/173.)*.14;}",
            "if dist<154.{shortwave=gradient(w/62.)*.091+gradient((u+drift*.71)/23.)*.054;}",
            "let slope=rough*(1.-smoothstep(145.,760.,dist))+shortwave*(1.-smoothstep(16.,154.,dist));",
            "gradient(xz/3300.+drift*.00023)*smoothstep(150.,1200.,dist)*.055;",
            "if dist>160.&&dist<8400.{catspaw=gradient(wind/2360.)*.044+gradient(wind/7400.)*.029;}",
            "let glint=smoothstep(160.,563.,dist)*(1.-smoothstep(2100.,8400.,dist));",
            "let slopes=(delta+slope*(.61+.23*broad))*(1.-.83*smoothstep(55.,690.,dist));",
            "let chop=(slopes+glint*catspaw*(.37+1.47*fetch+.45*broad))*select(1.,1.22,period_has(PERIOD_STRONG_WAVES));",
            "fn swell_fade(dist:f32)->f32{return 1.-smoothstep(690.,1008.,dist);}",
        ] {
            assert!(s.contains(line), "{line}");
        }
        assert_eq!(s.matches("(reflected,").count(), 4);
    }
}
