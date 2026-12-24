//! Submit to the planar mirror only what a visible sea fragment can sample.
//!
//! sea_fs is the only reader of the mirror texture. Its lookup is the
//! fragment's own screen position plus a bounded ripple offset, a short
//! filter tap and one bilinear texel, on a repeat sampler. `Gate` marks a
//! superset of those texels from the terrain cells that can hold open sea.
//! A static tile whose mirrored bounds miss every mark cannot change the
//! frame. Nothing here depends on ray coverage, distance or occlusion.
//!
//! The mask is refined best first and stops at a fixed number of projected
//! cells. Whatever is left is marked whole, so a smaller budget only submits
//! more. `Pace` picks the budget from the savings of the frames before it. It
//! affects cost, never the image.
//!
//! The mask is stored on axes turned with the horizon, so that banking
//! cameras do not widen the shoreline into a coarse staircase.
use super::{survey, Mesh, Tile};
use glam::{Mat3, Mat4, Vec3, Vec4};
use std::collections::BinaryHeap;

const COLS: usize = 128;
const ROWS: usize = 256;
const CELL: f32 = 32.;
/// Survey half width in cells, and half width of the traversal root. The
/// sea grid ends 35 915 m from the eye.
const HALF: i32 = 768;
const ROOT: i32 = 2048;
/// Highest sea vertex is 3.334 m.
const SWELL: f32 = 3.5;
/// Lowest 16 m post of a cell that is not open sea.
const DRY: f32 = 5.;
/// Rounding allowance in screen units.
const EPS: f32 = 2e-5;
const WET: u8 = 1;
const LAND: u8 = 2;
/// Projected cells per frame.
const FINE: u32 = 1024;
const COARSE: u32 = 256;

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
    /// No terrain surface is higher.
    peak: f32,
}
impl Shore {
    pub(crate) fn survey(heights: &[f32]) -> Self {
        use sky_world::relief::{coast_post, refine};
        Self::new(heights, |x, z, h| {
            // The vertices detailed_map gives this square. Banks of inland
            // water may be cut below their posts.
            refine(x, z, h)
                && (0..81).any(|k| {
                    let y = coast_post(x + (k % 9) as f32 * 2., z + (k / 9) as f32 * 2.);
                    !(y > SWELL)
                })
        })
    }
    /// `sinks` tells whether the 2 m mesh of a 16 m square reaches the sea.
    fn new(heights: &[f32], sinks: impl Fn(f32, f32, [f32; 4]) -> bool + Sync) -> Self {
        let side = 2 * HALF as usize;
        let nodes = 2 * side + 1;
        assert_eq!(heights.len(), nodes * nodes);
        let sinks = &sinks;
        let dry = |i: usize, j: usize| {
            let at = 2 * j * nodes + 2 * i;
            (0..9).all(|k| {
                let h = heights[at + k / 3 * nodes + k % 3];
                h.is_finite() && h >= DRY
            }) && (0..4).all(|k| {
                let (a, b) = (k % 2, k / 2);
                let n = at + b * nodes + a;
                let x = (i as i32 - HALF) as f32 * CELL + a as f32 * 16.;
                let z = (j as i32 - HALF) as f32 * CELL + b as f32 * 16.;
                let h = [heights[n], heights[n + 1], heights[n + nodes], heights[n + nodes + 1]];
                !sinks(x, z, h)
            })
        };
        let dry = &dry;
        let mut base = vec![WET; side * side].into_boxed_slice();
        let workers = std::thread::available_parallelism().map_or(2, usize::from).min(6);
        let lines = side.div_ceil(workers);
        std::thread::scope(|s| {
            for (n, rows) in base.chunks_mut(lines * side).enumerate() {
                s.spawn(move || {
                    for (k, cell) in rows.iter_mut().enumerate() {
                        if dry(k % side, n * lines + k / side) {
                            *cell = LAND;
                        }
                    }
                });
            }
        });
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
        let top = heights.iter().copied().filter(|h| h.is_finite()).fold(0f32, f32::max);
        Self { levels, peak: top + 64. }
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

struct Lens {
    vp: Mat4,
    axes: Axes,
    /// Everything on screen at or below the water has at least this clip w.
    front: f32,
}
impl Lens {
    /// None unless `vp` is an infinite reversed projection seen from `eye`,
    /// `height` metres above the highest wave.
    fn new(vp: Mat4, eye: Vec3, height: f32) -> Option<Self> {
        let t = vp.transpose();
        let near = t.z_axis.w;
        let at = vp * eye.extend(1.);
        if !vp.is_finite()
            || t.z_axis.truncate() != Vec3::ZERO
            || !(near > 0.)
            || !(at.x.abs().max(at.y.abs()).max(at.w.abs()) < 0.02)
        {
            return None;
        }
        // Rows x, y and w take a direction d to clip c. On screen |c| is at
        // most sqrt(3) w, and |d| <= |inverse| |c|. So w >= |d| / (sqrt(3)
        // |inverse|), and nothing at the water is closer than `height`.
        let m = Mat3::from_cols(t.x_axis.truncate(), t.y_axis.truncate(), t.w_axis.truncate());
        if !(m.determinant().abs() > 1e-6) {
            return None;
        }
        let inv = m.inverse();
        let size = (inv.x_axis.length_squared()
            + inv.y_axis.length_squared()
            + inv.z_axis.length_squared())
        .sqrt();
        let front = 0.5 * height / (1.7321 * size);
        // An extreme lens leaves no safe distance.
        (front > 0.25).then(|| Self { vp, axes: level_axes(inv * Vec3::Y), front: front.max(near) })
    }
}
/// Mask rows follow the world horizon for any roll or off-axis lens. It is
/// the image line k.x * x + k.y * y + k.z = 0.
fn level_axes(k: Vec3) -> Axes {
    let n = k.x.hypot(k.y);
    let (a, b) = if n > 0. && n > 1e-3 * k.z.abs() { (k.x / n, k.y / n) } else { (0., 1.) };
    let r = 1. / (a.abs() + b.abs());
    [[b * r, -a * r], [a * r, b * r]]
}

/// Texels of the mirror that the sea may read in this frame.
pub(crate) struct Gate {
    rows: [u128; ROWS],
    lens: Lens,
    origin: Vec3,
    mirror: [u32; 2],
    /// Raster snapping on the mask axes.
    slack: [f32; 2],
    /// Projected cells.
    work: u32,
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

/// Bounds on screen and on the mask of the part of a box beyond the front
/// plane, not clamped to the view. None if there is no such part.
fn project(lens: &Lens, lo: Vec3, hi: Vec3) -> Option<[Rect; 2]> {
    let (vp, axes, front) = (&lens.vp, &lens.axes, lens.front);
    let d = hi - lo;
    let first = *vp * lo.extend(1.);
    let step = [vp.x_axis * d.x, vp.y_axis * d.y, vp.z_axis * d.z];
    let corner: [Vec4; 8] = std::array::from_fn(|i| {
        let mut c = first;
        for (k, s) in step.iter().enumerate() {
            if i >> k & 1 != 0 {
                c += *s;
            }
        }
        c
    });
    let mut r = [EMPTY; 2];
    let mut add = |c: Vec4| {
        let (x, y) = (c.x / c.w, c.y / c.w);
        include(&mut r[0], [x, y]);
        include(&mut r[1], turn(axes, x, y));
    };
    for (i, &a) in corner.iter().enumerate() {
        if a.w >= front {
            add(a);
        }
        for bit in [1, 2, 4] {
            let b = corner[i ^ bit];
            if i & bit == 0 && (a.w < front) != (b.w < front) {
                let mut c = a + (b - a) * ((front - a.w) / (b.w - a.w));
                c.w = front;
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

struct Node {
    i: i32,
    j: i32,
    size: i32,
    marks: std::ops::Range<usize>,
}
struct Scan<'a> {
    shore: &'a Shore,
    v: &'a View,
    gate: Gate,
    sides: [Vec4; 4],
    lens: [[f32; 2]; 2],
    signed: [[f32; 2]; 2],
    pixel: [f32; 2],
    tap: [f32; 2],
    /// Greatest height difference from the eye to any terrain.
    upright: f32,
    marks: Vec<Mark>,
    nodes: Vec<Node>,
    queue: BinaryHeap<(u32, u32)>,
}
impl Scan<'_> {
    fn write(&mut self, marks: std::ops::Range<usize>) {
        for &(a, b, bits) in &self.marks[marks] {
            for m in &mut self.gate.rows[a..=b] {
                *m |= bits;
            }
        }
    }
    fn done(&self, marks: std::ops::Range<usize>) -> bool {
        self.marks[marks]
            .iter()
            .all(|&(a, b, bits)| self.gate.rows[a..=b].iter().all(|m| m & bits == bits))
    }
    /// Mark a cell that is small enough, or queue it for refinement.
    fn add(&mut self, i: i32, j: i32, size: i32) {
        let v = self.v;
        let mut state = self.shore.state(i, j, size);
        let a = Vec3::new(i as f32 * CELL, 0., j as f32 * CELL) - v.origin;
        let b = a + Vec3::new(size as f32 * CELL, 0., size as f32 * CELL);
        let far = (a - v.eye).abs().max((b - v.eye).abs());
        let reach = far.x.hypot(far.z);
        // Land tiles are dropped beyond the weather cutoff, whatever their
        // height. The sea is not. Points within it always keep their tile.
        if !(reach.hypot(self.upright) < v.cutoff - 1.) {
            state = WET;
        }
        if state & WET == 0 {
            return;
        }
        let gap = (a - v.eye).max(v.eye - b).max(Vec3::ZERO);
        let level = gap.x.hypot(gap.z);
        // Swell ends at 1008 m, plus the largest grid triangle there.
        let wave = level < 1100.;
        let lift = Vec3::Y * if wave { SWELL } else { 0.05 };
        let (lo, hi) = (a - lift, b + lift);
        if self.sides.iter().any(|s| {
            let n = s.truncate();
            n.dot((lo + hi) * 0.5) + n.abs().dot((hi - lo) * 0.5) + s.w < 0.
        }) {
            return;
        }
        self.gate.work += 1;
        let Some([seen, area]) = project(&self.gate.lens, lo, hi) else {
            return;
        };
        if off_screen(&seen) {
            return;
        }
        let axes = &self.gate.lens.axes;
        let (pixel, tap) = (self.pixel, self.tap);
        let near = level.hypot((gap.y - SWELL).max(0.));
        let c = chop(near, far.length() + SWELL, v.strong_waves);
        let steady = 1. - 0.55 * ramp(1200., 5200., near);
        let lift = if wave { 0.0301 } else { 0. };
        let mut ripple: [f32; 2] = std::array::from_fn(|k| {
            (c[0] * self.lens[k][0] + c[1] * self.lens[k][1]) * steady + pixel[k]
        });
        ripple[1] += lift;
        let u = [seen[0].max(0.), seen[1].min(1.)];
        let w = [seen[2].max(0.), seen[3].min(1.)];
        let inside = |r: [f32; 2], e: f32| r[0] - e >= 0.002 && r[1] + e <= 0.998;
        let margin = if inside(u, ripple[0]) && inside(w, ripple[1]) {
            // No clamp: x and y ripples partly cancel on turned axes.
            let fixed = spread(axes, [pixel[0] + tap[0], pixel[1] + tap[1] + lift]);
            std::array::from_fn(|k| {
                (c[0] * self.signed[k][0] + c[1] * self.signed[k][1]) * steady + fixed[k]
            })
        } else {
            spread(axes, std::array::from_fn(|k| ripple[k].max(0.002) + tap[k]))
        };
        let start = self.marks.len();
        self.marks.push(mark(grow(area, margin)));
        let us = lookups(u[0], u[1], ripple[0], tap[0]);
        let ws = lookups(w[0], w[1], ripple[1], tap[1]);
        for (i, a) in us.iter().enumerate() {
            for (j, b) in ws.iter().enumerate() {
                if let (true, Some(a), Some(b)) = (i + j > 0, a, b) {
                    self.marks.push(mark(screen_rect(axes, *a, *b)));
                }
            }
        }
        let marks = start..self.marks.len();
        let width = (area[1].min(1.) - area[0].max(0.)) * COLS as f32;
        let height = (area[3].min(1.) - area[2].max(0.)) * ROWS as f32;
        let mixed = state & LAND != 0;
        let limit = if mixed { [3., 1.5] } else { [12., 8.] };
        if size == 1 || (width <= limit[0] && height <= limit[1]) {
            self.write(marks);
            self.marks.truncate(start);
            return;
        }
        let gain = width.max(0.5) * height.max(0.5) * if mixed { 1024. } else { 128. };
        self.queue.push((gain as u32, self.nodes.len() as u32));
        self.nodes.push(Node { i, j, size, marks });
    }
}

impl Gate {
    /// None keeps the original submission. Used close to the water, off the
    /// map, and for any projection that is not covered by the bounds.
    pub(crate) fn new(shore: &Shore, v: &View, budget: u32) -> Option<Self> {
        let eye = v.eye + v.origin;
        if !(10. ..1e5).contains(&eye.y)
            || !(eye.x.abs().max(eye.z.abs()) < 29000.)
            || v.cutoff.is_nan()
            || v.screen.contains(&0)
            || v.mirror.contains(&0)
        {
            return None;
        }
        let lens = Lens::new(v.vp, v.eye, eye.y - SWELL)?;
        let (vp, axes) = (&v.vp, &lens.axes);
        let t = vp.transpose();
        let slack = spread(axes, v.mirror.map(|n| 0.1 / n as f32 + EPS));
        let mut scan = Scan {
            shore,
            v,
            sides: [
                t.w_axis + t.x_axis,
                t.w_axis - t.x_axis,
                t.w_axis + t.y_axis,
                t.w_axis - t.y_axis,
            ],
            // warp in sea_fs uses the x and z columns of the main projection.
            lens: [
                [vp.x_axis.x.abs() * 0.079, vp.z_axis.x.abs() * 0.079],
                [vp.x_axis.y.abs() * 0.134, vp.z_axis.y.abs() * 0.134],
            ],
            signed: axes.map(|[a, b]| {
                [
                    (a * vp.x_axis.x * 0.079 - b * vp.x_axis.y * 0.134).abs(),
                    (a * vp.z_axis.x * 0.079 - b * vp.z_axis.y * 0.134).abs(),
                ]
            }),
            pixel: v.screen.map(|n| 1. / n as f32 + EPS),
            tap: [
                0.0005 + 1. / v.mirror[0] as f32 + EPS,
                0.0036 + 1. / v.mirror[1] as f32 + EPS,
            ],
            upright: eye.y.max(shore.peak - eye.y),
            marks: Vec::with_capacity(1024),
            nodes: Vec::with_capacity(512),
            queue: BinaryHeap::with_capacity(512),
            gate: Self {
                rows: [0; ROWS],
                lens,
                origin: v.origin,
                mirror: v.mirror,
                slack,
                work: 0,
            },
        };
        scan.add(-ROOT, -ROOT, 2 * ROOT);
        while let Some((_, k)) = scan.queue.pop() {
            let Node { i, j, size, ref marks } = scan.nodes[k as usize];
            let marks = marks.clone();
            if scan.done(marks.clone()) {
                continue;
            }
            // Out of budget: the whole cell counts as sea.
            if scan.gate.work + 4 > budget {
                scan.write(marks);
                continue;
            }
            let h = size / 2;
            for (i, j) in [(i, j), (i + h, j), (i, j + h), (i + h, j + h)] {
                scan.add(i, j, h);
            }
        }
        Some(scan.gate)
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
        // The mirrored box is under the water plane, so the part before the
        // front plane is off screen.
        let Some([seen, area]) = project(&self.lens, lo, hi) else {
            return false;
        };
        // Marks are texel centres. Allow for raster snapping only.
        !off_screen(&seen) && self.any(grow(area, self.slack))
    }
    fn any(&self, r: Rect) -> bool {
        let (a, b, bits) = mark(r);
        self.rows[a..=b].iter().any(|m| m & bits != 0)
    }

    /// Disjoint scissors [x,y,w,h] that cover all marked texels, and the
    /// share of the mirror outside them. The sky volume need not be
    /// evaluated there.
    pub(crate) fn bands(&self) -> (Vec<[u32; 4]>, f32) {
        const N: u32 = 16;
        // First texel whose centre is not left of k / N.
        let edge = |k: u32, size: u32| (2 * k * size + N - 1) / (2 * N);
        let at = |k: u32| k as f32 / N as f32;
        let [w, h] = self.mirror;
        let rects: Vec<_> = (0..N)
            .filter_map(|j| {
                let v = [at(j), at(j + 1)];
                let hit = |i: &u32| {
                    let r = screen_rect(&self.lens.axes, [at(*i), at(*i + 1)], v);
                    self.any(grow(r, [EPS; 2]))
                };
                let first = (0..N).find(hit)?;
                let last = (first..N).rev().find(hit)?;
                let (x0, x1) = (edge(first, w), edge(last + 1, w));
                let (y0, y1) = (edge(j, h), edge(j + 1, h));
                (x1 > x0 && y1 > y0).then(|| [x0, y0, x1 - x0, y1 - y0])
            })
            .collect();
        let area: f32 = rects.iter().map(|r| r[2] as f32 * r[3] as f32).sum();
        (rects, 1. - area / (w as f32 * h as f32))
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq)]
enum Mode {
    #[default]
    Probe,
    Trial,
    Fine,
    Coarse,
    Rest,
}
/// Budget for the next frame. Every half second a fine and a coarse frame are
/// compared. The fine mask stays only while it drops clearly more triangles,
/// and the gate rests while neither triangles nor sky are saved.
#[derive(Clone, Copy, Debug, Default)]
pub(crate) struct Pace {
    mode: Mode,
    left: u8,
    fine: f32,
}
impl Pace {
    /// Least share of the mirror triangles or sky area worth the work.
    const GAIN: f32 = 1. / 12.;
    pub(crate) fn budget(self) -> u32 {
        match setting() {
            Setting::Off => 0,
            Setting::Fine => FINE,
            Setting::Coarse => COARSE,
            Setting::Auto => self.auto(),
        }
    }
    fn auto(self) -> u32 {
        match self.mode {
            Mode::Probe | Mode::Fine => FINE,
            Mode::Trial | Mode::Coarse => COARSE,
            Mode::Rest => 0,
        }
    }
    /// `tris` and `sky` are the shares saved in the frame just recorded.
    pub(crate) fn next(self, tris: f32, sky: f32) -> Self {
        let hold = |mode, left| Self { mode, left, fine: 0. };
        match self.mode {
            Mode::Probe => Self { mode: Mode::Trial, left: 0, fine: tris },
            Mode::Trial if self.fine - tris >= Self::GAIN => hold(Mode::Fine, 30),
            Mode::Trial if tris.max(sky) >= Self::GAIN => hold(Mode::Coarse, 30),
            Mode::Trial => hold(Mode::Rest, 60),
            Mode::Fine if tris < Self::GAIN => Self::default(),
            Mode::Coarse if tris.max(sky) < Self::GAIN => Self::default(),
            _ if self.left == 0 => Self::default(),
            mode => hold(mode, self.left - 1),
        }
    }
}

#[derive(Clone, Copy, PartialEq)]
enum Setting {
    Off,
    Fine,
    Coarse,
    Auto,
}
/// `SKY_MIRROR_GATE` = off | fine | coarse fixes the budget for A/B runs.
fn setting() -> Setting {
    static ON: std::sync::OnceLock<Setting> = std::sync::OnceLock::new();
    *ON.get_or_init(|| match std::env::var("SKY_MIRROR_GATE").as_deref() {
        Ok("off") => Setting::Off,
        Ok("fine") => Setting::Fine,
        Ok("coarse") => Setting::Coarse,
        _ => Setting::Auto,
    })
}

/// `SKY_MIRROR_LOG=1` prints one line per mirror pass. Not for timed runs.
pub(crate) fn log(gate: Option<&Gate>, sent: [u32; 2], original: u32, sky: f32, micros: u128) {
    static LOG: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    if *LOG.get_or_init(|| std::env::var_os("SKY_MIRROR_LOG").is_some()) {
        let work = gate.map_or(0, |g| g.work);
        let [tris, draws] = sent;
        eprintln!("MIRROR_GATE sent={tris} original={original} draws={draws} sky_saved={sky:.3} work={work} mask_us={micros}");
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
        Shore::new(&h, |_, _, _| false)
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
        let [x, y] = turn(&g.lens.axes, 2. * x - 1., 1. - 2. * y);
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
            let budget = [1, 40, COARSE, FINE, u32::MAX][k % 5];
            let g = Gate::new(&shore, &v, budget).unwrap();
            assert!(g.work <= budget);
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
            let g = Gate::new(&shore, &v, FINE).unwrap();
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
        let g = Gate::new(&shore(), &view(eye, Vec3::new(1500., 0., 0.), 0.), FINE).unwrap();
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
            let axes = Lens::new(v.vp, v.eye, 700.).unwrap().axes;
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
        let safe = || view(Vec3::new(-900., 90., 0.), Vec3::ZERO, 0.);
        assert!(Gate::new(&s, &safe(), FINE).is_some());
        assert!(Gate::new(&s, &view(Vec3::new(-900., 9., 0.), Vec3::ZERO, 0.), FINE).is_none());
        let refuse = |change: &dyn Fn(&mut View)| {
            let mut v = safe();
            change(&mut v);
            assert!(Gate::new(&s, &v, FINE).is_none());
        };
        refuse(&|v| v.vp.x_axis.x = f32::NAN);
        refuse(&|v| v.cutoff = f32::NAN);
        // A finite far plane, an eye that is not the centre of projection,
        // and a lens so wide that the water may be near the image plane.
        refuse(&|v| {
            v.vp = Mat4::perspective_rh(1., 1.4, 0.5, 9000.)
                * Mat4::look_at_rh(v.eye, v.eye + Vec3::new(1., -0.1, 0.), Vec3::Y)
        });
        refuse(&|v| v.eye.x += 1.);
        refuse(&|v| {
            v.vp = Mat4::perspective_infinite_reverse_rh(3.138, 1.4, 0.5)
                * Mat4::look_at_rh(v.eye, v.eye + Vec3::new(1., -0.1, 0.), Vec3::Y)
        });
    }

    #[test]
    fn mist_counts_high_ground_by_its_real_distance() {
        let s = shore();
        let mut v = view(Vec3::new(-6000., 760., 0.), Vec3::new(1500., 0., 0.), 0.);
        let clear = Gate::new(&s, &v, u32::MAX).unwrap();
        v.cutoff = 4725.;
        let mist = Gate::new(&s, &v, u32::MAX).unwrap();
        assert!(clear.rows.iter().zip(&mist.rows).all(|(a, b)| a & !b == 0));
        assert_ne!(clear.rows, mist.rows);
        // The same shore with a 2900 m summit elsewhere. Land that tall can
        // be dropped at a shorter ground distance.
        let tall = Shore { levels: s.levels, peak: 2964. };
        let high = Gate::new(&tall, &v, u32::MAX).unwrap();
        assert!(mist.rows.iter().zip(&high.rows).all(|(a, b)| a & !b == 0));
    }

    /// Cockpit, quadcopter and chase lenses. Every point of a mirrored box
    /// that reaches the screen must lie beyond the front plane, so clipping
    /// there cannot lose it, however close the camera is to a building.
    #[test]
    fn nothing_visible_lies_before_the_front_plane() {
        let mut d = Dice(23);
        let mut shown = 0;
        for k in 0..60 {
            let near = [0.025, 0.15, 0.55][k % 3];
            let origin = Vec3::new(500., 40., -900.);
            let eye = Vec3::new(d.span(-9., 9.), d.span(-29.9, 80.), d.span(-9., 9.));
            let ahead = Vec3::new(d.span(-1., 1.), d.span(-1.2, 0.5), d.span(-1., 1.));
            let vp = Mat4::perspective_infinite_reverse_rh(d.span(0.4, 2.2), d.span(0.5, 2.4), near)
                * Mat4::look_at_rh(eye, eye + ahead, Vec3::new(d.span(-1., 1.), 1., 0.3));
            let lens = Lens::new(vp, eye, (eye + origin).y - SWELL).unwrap();
            let g = Gate {
                rows: [u128::MAX; ROWS],
                lens,
                origin,
                mirror: [768, 541],
                slack: [0.; 2],
                work: 0,
            };
            for _ in 0..200 {
                // Walls that surround the camera or almost touch its column.
                let a = Vec3::new(eye.x + d.span(-60., 1.), 0., eye.z + d.span(-60., 1.));
                let b = a + Vec3::new(d.span(0.1, 90.), d.span(1., 300.), d.span(0.1, 90.));
                let (a, b) = (a + origin * Vec3::new(1., 0., 1.), b + origin * Vec3::new(1., 0., 1.));
                let kept = g.sees(Some(&[a, b]));
                for _ in 0..20 {
                    let p = Vec3::new(d.span(a.x, b.x), -d.span(a.y, b.y), d.span(a.z, b.z));
                    let c = vp * (p - origin).extend(1.);
                    if c.w >= near && c.x.abs() <= c.w && c.y.abs() <= c.w {
                        shown += 1;
                        assert!(kept && c.w >= g.lens.front);
                    }
                }
            }
        }
        assert!(shown > 1000, "{shown}");
    }

    #[test]
    fn a_smaller_budget_never_drops_more_sky() {
        let s = shore();
        let v = view(Vec3::new(-3000., 500., 0.), Vec3::new(2000., 0., 500.), 0.4);
        let full = Gate::new(&s, &v, u32::MAX).unwrap();
        let saved = |n| Gate::new(&s, &v, n).unwrap().bands().1;
        assert!(saved(1) <= saved(COARSE) + 1e-6 && saved(COARSE) <= full.bands().1 + 1e-6);
        assert!(Gate::new(&s, &v, 1).unwrap().sees(Some(&[Vec3::ZERO, Vec3::splat(90.)])));
    }

    #[test]
    fn pace_leaves_views_without_savings() {
        let run = |mut p: Pace, frames: usize, tris: &dyn Fn(u32) -> f32, sky: f32| {
            let mut spent = 0;
            for _ in 0..frames {
                let n = p.auto();
                spent += n;
                p = if n == 0 { p.next(0., 0.) } else { p.next(tris(n), sky) };
            }
            (p, spent as f32 / frames as f32)
        };
        // Nothing to save: about two masks per second.
        let (_, cost) = run(Pace::default(), 630, &|_| 0., 0.02);
        assert!(cost < 25., "{cost}");
        assert_eq!(run(Pace::default(), 10, &|_| 0., 0.02).0.mode, Mode::Rest);
        // Only sky, or the same triangles: coarse. More triangles: fine.
        assert_eq!(run(Pace::default(), 10, &|_| 0., 0.3).0.mode, Mode::Coarse);
        assert_eq!(run(Pace::default(), 10, &|_| 0.5, 0.).0.mode, Mode::Coarse);
        let gain = |n: u32| -> f32 { if n == FINE { 0.7 } else { 0.1 } };
        let (fine, _) = run(Pace::default(), 10, &gain, 0.);
        assert_eq!(fine.mode, Mode::Fine);
        // Roll into a view without savings: at rest after four frames.
        assert_eq!(run(fine, 4, &|_| 0., 0.).0.mode, Mode::Rest);
        // The rest ends by itself.
        let rest = run(Pace::default(), 10, &|_| 0., 0.).0;
        assert_eq!(run(rest, 70, &gain, 0.).0.mode, Mode::Fine);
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
            lens: Lens { vp: Mat4::IDENTITY, axes: [[1., 0.], [0., 1.]], front: 1. },
            origin: Vec3::ZERO,
            mirror: [769, 541],
            slack: [0.; 2],
            work: 0,
        };
        g.rows[0] = 1 << 127 | 1 << 90;
        g.rows[200] = 3 << 20;
        let mut hits = vec![0u8; 769 * 541];
        for [x, y, w, h] in g.bands().0 {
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
    fn cells_follow_all_nine_posts_and_sinking_banks() {
        let mut h = vec![6f32; NODES * NODES];
        h[(2 * 10 + 1) * NODES + 2 * 20 + 1] = 4.9;
        h[(2 * 30) * NODES + 2 * 40] = f32::NAN;
        // One 16 m square, the south-east quarter of its cell.
        let s = Shore::new(&h, |x, z, h| h == [6.; 4] && (x, z) == (-8176., -4080.));
        let at = |i: i32, j: i32| s.state(i - HALF, j - HALF, 1);
        assert_eq!((at(20, 10), at(21, 10), at(19, 9)), (WET, LAND, LAND));
        assert!([(40, 30), (39, 30), (40, 29), (39, 29)].iter().all(|&(i, j)| at(i, j) == WET));
        assert_eq!((at(512, 640), at(513, 640), at(512, 641)), (WET, LAND, LAND));
        assert_eq!(s.state(-HALF, -HALF, 256), WET | LAND);
        assert_eq!(s.state(HALF, 0, 256), WET);
        assert_eq!(s.peak, 70.);
    }

    /// Real survey: no rendered 2 m vertex of a land cell reaches the sea.
    #[test]
    fn land_cells_stay_above_the_sea_at_two_metres() {
        use sky_world::relief::{coast_post, refine};
        let h = crate::world::lighting::heights();
        let s = Shore::survey(h);
        let mut banks = 0;
        for j in 0..2 * HALF {
            for i in 0..2 * HALF {
                if s.state(i - HALF, j - HALF, 1) != LAND {
                    continue;
                }
                for k in 0..4 {
                    let (a, b) = ((2 * i + k % 2) as usize, (2 * j + k / 2) as usize);
                    let n = b * NODES + a;
                    let q = [h[n], h[n + 1], h[n + NODES], h[n + NODES + 1]];
                    let (x, z) = (a as f32 * 16. - 24576., b as f32 * 16. - 24576.);
                    assert!(q.iter().all(|&y| y >= DRY));
                    if refine(x, z, q) {
                        banks += 1;
                        assert!((0..81).all(|k| {
                            coast_post(x + (k % 9) as f32 * 2., z + (k / 9) as f32 * 2.) > SWELL
                        }));
                    }
                }
            }
        }
        // Lake and river banks must not all fall back to open sea.
        assert!(banks > 5000, "{banks}");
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
