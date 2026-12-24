//! Conservative visibility for the planar reflection. Rejecting an entire
//! screen rectangle fails for narrow sea channels and for repeat-addressed
//! water taps. Instead build a union of possible taps, then occlude its
//! complement in reverse Z. Never crop or rescale the actual projection.
use crate::world::{NODES, SPAN};
#[cfg(test)]
use crate::world::Tile;
use glam::{Mat4, Vec2, Vec3, Vec4};

const W: usize = 64;
const H: usize = 48;
const SIZE: usize = 768;
const HALF: f32 = SIZE as f32 * 16.;
const WAVE: f32 = 3.5;

// A 32 m square spans at most two intervals of the fallback survey.
// Certify all nine 16 m posts and exclude *all* possible 2 m refinements.
// Shared vertices between LOD levels keep the terrain a continuous cover.
// Outside the inner 24.6 km square we only use the horizon test.
pub(super) struct Cover {
    wet: Vec<u32>,
    peak: Vec<f32>,
}
impl Cover {
    pub fn new(heights: &[f32]) -> Self {
        Self::survey(heights, false)
    }
    /// 239. `new`, plus the refined cells that `bank` proves to be land. `bank`
    /// reads the loaded survey, which never changes in this process. None for
    /// any other heights: then the whole trial stays off.
    pub fn banks(heights: &[f32]) -> Option<Self> {
        if !std::ptr::eq(heights, sky_world::relief::grid()) {
            eprintln!("SkyArc mirror trial OFF: not the loaded survey");
            return None;
        }
        Some(Self::survey(heights, true))
    }
    fn survey(heights: &[f32], banks: bool) -> Self {
        const P: usize = SIZE + 1;
        let mut wet = vec![0; P * P];
        let mut peak = vec![0.; SIZE * SIZE];
        let origin = ((SPAN - HALF) / 16.) as usize;
        for j in 0..SIZE {
            let mut row = 0;
            for i in 0..SIZE {
                let start = (origin + 2 * j) * NODES + origin + 2 * i;
                let mut low = f32::INFINITY;
                let mut high = f32::NEG_INFINITY;
                for z in 0..=2 {
                    for x in 0..=2 {
                        let h = heights[start + z * NODES + x];
                        low = low.min(h);
                        high = high.max(h);
                    }
                }
                let dry = low > 5.
                    && (0..2).all(|z| {
                        (0..2).all(|x| {
                            let k = start + z * NODES + x;
                            let (a, b) = (
                                (i * 32 + x * 16) as f32 - HALF,
                                (j * 32 + z * 16) as f32 - HALF,
                            );
                            !sky_world::relief::refine(
                                a,
                                b,
                                [
                                    heights[k],
                                    heights[k + 1],
                                    heights[k + NODES],
                                    heights[k + NODES + 1],
                                ],
                            ) || (banks && bank(a, b))
                        })
                    });
                if !dry {
                    row += 1;
                }
                peak[j * SIZE + i] = high;
                wet[(j + 1) * P + i + 1] = wet[j * P + i + 1] + row;
            }
        }
        Self { wet, peak }
    }
    fn covered(&self, lo: Vec2, hi: Vec2) -> bool {
        if !lo.is_finite()
            || !hi.is_finite()
            || lo.cmpgt(hi).any()
            || lo.min_element() <= -HALF
            || hi.max_element() >= HALF
        {
            return false;
        }
        let a = ((lo + HALF) / 32.).as_uvec2();
        let b = ((hi + HALF) / 32.).as_uvec2() + glam::UVec2::ONE;
        // The last representable position inside HALF can round up
        // when translated by HALF. Never let a prefix lookup wrap a row.
        if b.max_element() > SIZE as u32 {
            return false;
        }
        let at = |x: u32, z: u32| self.wet[z as usize * (SIZE + 1) + x as usize];
        at(a.x, a.y) + at(b.x, b.y) == at(a.x, b.y) + at(b.x, a.y)
    }
    fn above(&self, eye: Vec3) -> bool {
        // Leave low, under-terrain or boundary cameras untouched. The
        // near plane is 0.55m, the test spans at least 32m on every side.
        if eye.y < 64. || eye.x.abs().max(eye.z.abs()) >= HALF - 66. {
            return false;
        }
        let x = ((eye.x + HALF) / 32.) as usize;
        let z = ((eye.z + HALF) / 32.) as usize;
        (z - 1..=z + 1).all(|j| (x - 1..=x + 1).all(|i| self.peak[i + SIZE * j] < eye.y - 32.))
    }

    pub fn mask(
        &self,
        vp: Mat4,
        local: Vec3,
        eye: Vec3,
        night: bool,
        strong: bool,
        dim: [u32; 2],
        cutoff: f32,
        out: &mut Vec<[f32; 4]>,
    ) -> Rows {
        out.clear();
        // Below 334 px a horizontal bilinear footprint after smudging can
        // wrap to the opposite edge. Keep the full mirror in small windows.
        if !eye.is_finite()
            || !vp.is_finite()
            || !local.is_finite()
            || !self.above(eye)
            || dim[0] < 384
            || dim[1] < 192
            || local.length_squared() > 256. * 256.
        {
            return Rows::full(dim);
        }
        // Camera-relative coordinates avoid subtracting the entire world
        // position. Homogeneous directions are affine across the image.
        let inv = vp.inverse();
        let dir = |x, y| {
            let h = inv * Vec4::new(x, y, 0.5, 1.);
            h.truncate() - local * h.w
        };
        let d = dir(0., 0.);
        if !d.is_finite() || !(0.98..1.02).contains(&d.length()) {
            return Rows::full(dim);
        }
        let dx = dir(1., 0.) - d;
        let dy = dir(0., 1.) - d;
        let mut rows = [0u64; H];
        let xz = Vec2::new(eye.x, eye.z);
        let line = |j: usize| {
            std::array::from_fn::<_, { W + 1 }, _>(|i| {
                let v = d
                    + dx * (i as f32 * (2. / W as f32) - 1.)
                    + dy * (1. - j as f32 * (2. / H as f32));
                let q = Vec2::new(v.x, v.z) * ((eye.y - 4.) / (-v.y).max(0.0001));
                (v.y, q)
            })
        };
        let mut top = line(0);
        // slope and warp bounds depend on distance but not on screen position.
        let mut pads = [(0, 0); 128];
        for (k, pad) in pads.iter_mut().enumerate() {
            *pad = grow(vp, night, strong, dim, k as f32 * 32.);
        }
        for j in 0..H {
            let bottom = line(j + 1);
            for i in 0..W {
                let corners = [top[i], top[i + 1], bottom[i], bottom[i + 1]];
                let mut lo = Vec2::splat(f32::INFINITY);
                let mut hi = Vec2::splat(f32::NEG_INFINITY);
                let mut down = 0f32;
                let mut all = true;
                for (y, q) in corners {
                    down = down.max(-y);
                    all &= y < -0.002;
                    lo = lo.min(q);
                    hi = hi.max(q);
                }
                if corners.iter().all(|(y, _)| *y > 0.0002) {
                    continue;
                }
                // A ray to a crest has to cross y=4 first. Projective
                // extrema on a downward tile lie at the four corners.
                let dist = (eye.y - WAVE) * 0.99 / (down + 0.0002);
                let far = hi.abs().max(lo.abs()).extend(eye.y).length();
                if all && far + 1800. < cutoff && self.covered(xz + lo - 3., xz + hi + 3.) {
                    continue;
                }
                let (u, v) = pads[((dist / 32.) as usize).min(127)];
                keep(&mut rows, i, j, u, v);
            }
            top = bottom;
        }
        // lookup ± smudge is applied *after* clamping. Keep both opposite
        // edges even if a blur sample wraps past v=1 or v=0.
        rows[0] = u64::MAX;
        rows[H - 1] = u64::MAX;
        rectangles(&rows, out);
        Rows { kept: rows, dim }
    }
}

/// One bit per potentially sampled cell, in exactly the order used by
/// `rectangles`. Returned by value so a skipped mask cannot reuse an old one.
#[cfg_attr(not(test), allow(dead_code))]
pub(super) struct Rows {
    kept: [u64; H],
    dim: [u32; 2],
}

impl Rows {
    fn full(dim: [u32; 2]) -> Self {
        Self {
            kept: [u64::MAX; H],
            dim,
        }
    }

    /// Use the *reflected* vertex uniforms. The mask itself was generated
    /// with the main camera, but it occludes draws made with the mirror VP.
    #[cfg(test)]
    pub(super) fn project(self, vp: Mat4, origin: Vec3) -> Option<TileCull> {
        let z = vp.row(2);
        if self.kept.iter().all(|&r| r == u64::MAX)
            || !origin.is_finite()
            || !vp.is_finite()
            || z.truncate() != Vec3::ZERO
            || z.w <= 0.
        {
            return None;
        }
        // Metal raster rows start at the top. Flip clip Y exactly once.
        let x = vp.row(0).truncate();
        let y = -vp.row(1).truncate();
        let w = vp.row(3).truncate();
        let ww = w.length_squared();
        if !(0.98..1.02).contains(&ww) {
            return None;
        }
        Some(TileCull {
            kept: self.kept,
            vp,
            origin,
            aa: Vec2::new(x.length_squared(), y.length_squared()),
            aw: Vec2::new(x.dot(w), y.dot(w)),
            ww,
            w_len: ww.sqrt(),
            // Two extra mirror pixels on each edge for raster rounding.
            guard: Vec2::new(4. / self.dim[0] as f32, 4. / self.dim[1] as f32),
        })
    }
}

#[cfg(test)]
pub(super) struct TileCull {
    kept: [u64; H],
    vp: Mat4,
    origin: Vec3,
    aa: Vec2,
    aw: Vec2,
    ww: f32,
    w_len: f32,
    guard: Vec2,
}

#[cfg(test)]
impl TileCull {
    /// Only for draws whose post-vertex-shader positions are enclosed by the
    /// source sphere (static facades and ridges, never animated settlements).
    pub(super) fn occludes(&self, tile: &Tile) -> bool {
        let p = self.vp * (tile.center - self.origin).extend(1.);
        // Cover world-space subtraction and matrix rounding. Reverse-Z cover
        // writes 1, but equal depth passes, so retain near-plane candidates.
        let r = tile.radius + 0.25;
        let dw = r * self.w_len;
        let front = p.w - dw;
        if !p.is_finite() || !tile.radius.is_finite() || tile.radius <= 0. || front <= p.z + 1. {
            return false;
        }

        // Project the entire sphere, including the variation in W. For each
        // axis with row a and clip coordinate A, a projected value u requires
        // (u*p.w - A)^2 <= r^2 * |a - u*w|^2. Solve about q = A/p.w.
        let q = Vec2::new(p.x, -p.y) / p.w;
        let k = r * r / (front * (p.w + dw));
        let shift = (q * self.ww - self.aw) * k;
        let half2 = shift * shift + (self.aa + q * (q * self.ww - 2. * self.aw)) * k;
        let half = Vec2::new(half2.x.sqrt(), half2.y.sqrt()) + self.guard;
        let lo = q + shift - half;
        let hi = q + shift + half;
        if !lo.is_finite() || !hi.is_finite() || lo.min_element() <= -1. || hi.max_element() >= 1. {
            return false;
        }
        let scale = Vec2::new(W as f32, H as f32) * 0.5;
        let a = ((lo + 1.) * scale).as_uvec2();
        let b = ((hi + 1.) * scale).as_uvec2();
        // Adding one can round an interior endpoint up to the grid boundary.
        if b.x >= W as u32 || b.y >= H as u32 {
            return false;
        }
        let columns = (u64::MAX << a.x) & (u64::MAX >> (W as u32 - 1 - b.x));
        self.kept[a.y as usize..=b.y as usize]
            .iter()
            .all(|row| row & columns == 0)
    }
}

fn smooth(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0., 1.);
    t * t * (3. - 2. * t)
}
fn grow(m: Mat4, night: bool, strong: bool, dim: [u32; 2], d: f32) -> (usize, usize) {
    // waves.wgsl: sum |amplitude*k| * 1.44 incl. Jacobian and
    // gain 2.49/1.11 gives <= (0.403, 0.227) before strong-wave gain.
    // Near 190m the shader has fully switched to the fragment swell.
    let sw = (1. - smooth(690., 1008., d)) * if strong { 1.38 } else { 1. };
    let slope = 0.33 * (1. - smooth(145., 760., d)) + 0.145 * (1. - smooth(16., 154., d));
    let upper = |s: f32| {
        ((s * sw + 0.055 + slope * 0.847) * (1. - 0.83 * smooth(55., 690., d)) + 0.169)
            * (1. - 0.55 * smooth(1200., 5200., d))
            * if strong { 1.22 } else { 1. }
    };
    let a = upper(0.41);
    let b = upper(0.23);
    let (x, y) = if night {
        (0.065 * a, 0.065 * b)
    } else {
        let x = (m.x_axis.x.abs() * a + m.z_axis.x.abs() * b) * 0.079;
        let y = (m.x_axis.y.abs() * a + m.z_axis.y.abs() * b) * 0.134;
        (x + 0.0005, y + WAVE * 0.009 + 0.0036)
    };
    // Filtering, clamp edge inset and conservative raster guard.
    let u = ((x + 0.002 + 1.5 / dim[0] as f32) * W as f32).ceil() as usize;
    let v = ((y + 0.002 + 1.5 / dim[1] as f32) * H as f32).ceil() as usize;
    (u.min(W), v.min(H))
}
fn keep(rows: &mut [u64; H], i: usize, j: usize, u: usize, v: usize) {
    let bits = (!0u64 << i.saturating_sub(u)) & (!0u64 >> (W - 1).saturating_sub(i + u));
    for r in &mut rows[j.saturating_sub(v)..(j + v + 1).min(H)] {
        *r |= bits;
    }
}
fn rectangles(rows: &[u64; H], out: &mut Vec<[f32; 4]>) {
    let mut j = 0;
    while j < H {
        let mut end = j + 1;
        while end < H && rows[end] == rows[j] {
            end += 1;
        }
        let mut bits = !rows[j];
        while bits != 0 {
            let x = bits.trailing_zeros();
            let right = x + (bits >> x).trailing_ones();
            bits = if right >= 64 {
                0
            } else {
                bits & (!0u64 << right)
            };
            let u = |n| n as f32 * (2. / W as f32) - 1.;
            let v = |n| 1. - n as f32 * (2. / H as f32);
            out.push([u(x), v(end), u(right), v(j)]);
        }
        j = end;
    }
}
// ---------------------------------------------------------------------------
// 239. The sampled part of the mirror, asked once per static city tile.
//
// sea_fs is the only reader. Its lookup is the fragment's own position plus
// a bounded ripple, a filter tap and one bilinear texel. Invert that: grow the
// tile's mirrored bounds by the ripple, unproject to the sea and ask `covered`.
// If no possible water pixel is left, no texel of the tile can be read. Only
// submission changes. Projection, viewport, resolution and order stay.
//
// Reads split into three sets, and a tile goes only if all three miss it.
// 1. No axis clamped: the lookup is pixel + warp exactly, so the warp's x and
//    y parts may cancel in a rolled view.
// 2. An axis clamped: that coordinate is .002 or .998, so the texel lies in
//    that edge strip. The other axis moves on alone and nothing may cancel.
// 3. Past v = 0 or 1 the sampler repeats: the strip of the opposite edge.

const BIN: f32 = 64.;
const BINS: usize = 256;
/// Swell ends 1008 m from the eye, plus the longest grid edge there (78 m).
const SWELL_END: f32 = 1100.;
/// Pending halves of one query. One more keeps the draw.
const STACK: usize = 48;
/// Queries per frame. Beyond this every remaining tile is submitted.
const BUDGET: u32 = 24_000;

/// Is a refined 16 m cell land after all? The near mesh fills it with convex
/// combinations of these 81 vertices and the far mesh with its corner posts,
/// so nothing it draws there is lower. City lakes and rivers lie 20 m up and
/// `sea_fs` never draws them. Only the cheap lattices are asked: elsewhere the
/// shoreline is resculpted, stays wet and costs nothing at load.
fn bank(x: f32, z: f32) -> bool {
    use sky_world::{eastern, kovik, relief};
    let graded =
        |x: f32, z: f32| kovik::zone(x.into(), z.into()) || eastern::contains(x.into(), z.into());
    graded(x, z)
        && graded(x + 16., z + 16.)
        && (0..81)
            .all(|i| relief::coast_post(x + (i % 9) as f32 * 2., z + (i / 9) as f32 * 2.) > 5.)
}

/// Bounds of |chop.x|, |chop.y| times `steady` in sea_fs, for lo <= dist <= hi.
/// noise() is in 0..=1, so gradient() is in -1..=1 and fbm() below 1.03.
fn chop(lo: f32, hi: f32, strong: bool) -> Vec2 {
    let fall = |a, b| 1. - smooth(a, b, lo);
    let slope = 0.33 * fall(145., 760.) + 0.145 * fall(16., 154.);
    let glint = if lo < 8400. {
        smooth(160., 563., hi) * fall(2100., 8400.)
    } else {
        0.
    };
    let swell = Vec2::new(0.41, 0.23) * if strong { 1.38 } else { 1. };
    let delta = swell * fall(370., 2300.) + 0.055 * smooth(150., 1200., hi);
    ((delta + slope * 0.847) * (1. - 0.83 * smooth(55., 690., lo)) + glint * 0.169)
        * if strong { 1.22 } else { 1. }
        * (1. - 0.55 * smooth(1200., 5200., lo))
}

type Grounded = ([Vec2; 4], Vec2, Vec2);

const _: () = assert!(STACK >= 2);

#[inline]
fn ground_bounds(g: &[Vec2; 4]) -> (Vec2, Vec2) {
    (
        g[0].min(g[1]).min(g[2]).min(g[3]),
        g[0].max(g[1]).max(g[2]).max(g[3]),
    )
}

/// Plane coordinates are level: x runs along the horizon and y is the only
/// one that changes the ray's descent. Roll then costs little precision.
pub(super) struct Taps<'a> {
    cover: &'a Cover,
    eye: Vec3,
    cutoff: f32,
    /// Reflected view, relative to `origin`, as in the mirror's uniforms.
    vp: Mat4,
    origin: Vec3,
    ahead: Vec3,
    side: Vec3,
    rise: Vec3,
    /// Columns take NDC x and y to plane coordinates.
    turn: [Vec2; 2],
    root: Vec2,
    /// Largest ripple plus `pad` at any distance from bin * BIN outwards.
    ripple: [Vec2; BINS],
    /// The same where one axis is clamped (`pad + (loose + clamp)`).
    loose: [Vec2; BINS],
    swell: Vec2,
    /// NDC depth of the edges where clamped or wrapped taps can land.
    strip: Vec2,
    /// NDC reach of one bilinear footprint.
    texel: Vec2,
    /// Frame-constant parameters for the fixed root `(-root, root)`.
    root_down: f32,
    root_rise: f32,
    root_reach: [Vec2; 2],
    root_ground: Option<Grounded>,
    root_skip: bool,
    /// Per-frame reusable scratch stack for `readable`.
    stack: [(Vec2, Vec2); STACK],
    visits: u32,
}

impl Cover {
    /// `vp`, `local`, `eye`, `night`, `strong`, `dim` and `cutoff` as in
    /// `mask`. None keeps every draw, under at least the same conditions.
    #[allow(clippy::too_many_arguments)]
    pub fn taps(
        &self,
        vp: Mat4,
        local: Vec3,
        eye: Vec3,
        reflected: Mat4,
        origin: Vec3,
        night: bool,
        strong: bool,
        dim: [u32; 2],
        cutoff: f32,
    ) -> Option<Taps<'_>> {
        if !eye.is_finite()
            || !vp.is_finite()
            || !local.is_finite()
            || !reflected.is_finite()
            || !origin.is_finite()
            || cutoff.is_nan()
            || cutoff <= 0.
            || !self.above(eye)
            || dim[0] < 384
            || dim[1] < 256
            || local.length_squared() > 256. * 256.
        {
            return None;
        }
        // Counterexample 3a: `eye` must agree with `origin + local` (1 cm covers
        // worst-case f32 ulp at +/-12.3 km while staying 300x below the 3 m margin).
        let eye_gap = (eye - (origin + local)).abs().max_element();
        if !eye_gap.is_finite() || eye_gap > 1e-2 {
            return None;
        }
        // Infinite reverse Z on both `vp` and `reflected`, and this very camera
        // mirrored in the sea plane. Any mismatch falls back conservatively to None.
        let vp_depth = vp.row(2);
        let depth = reflected.row(2);
        let near = vp_depth.w;
        let want = vp
            * Mat4::from_translation(Vec3::Y * (-2. * origin.y))
            * Mat4::from_scale(Vec3::new(1., -1., 1.));
        let same = want
            .to_cols_array()
            .iter()
            .zip(reflected.to_cols_array())
            .all(|(a, b)| (a - b).abs() <= 1e-4 * (1. + a.abs()));
        if vp_depth.truncate() != Vec3::ZERO
            || !near.is_finite()
            || near <= 0.
            || depth.truncate() != Vec3::ZERO
            || !depth.w.is_finite()
            || !((depth.w - near).abs() <= 1e-5 * (1. + near))
            || !same
        {
            return None;
        }
        // Counterexample 2: the inverse divides the rounding of `local` by `near`.
        // 128 m at 0.55 m keep all rays within a fifth of the horizon margin.
        let reach = 128. * (near / 0.55).min(1.);
        if !reach.is_finite() || local.length_squared() > reach * reach {
            return None;
        }
        let inv = vp.inverse();
        // w is affine over the screen: four corners prove every ray forward.
        let forward = |x: f32, y: f32| {
            let h = inv * Vec4::new(x, y, 0.5, 1.);
            h.is_finite() && h.w > 0.
        };
        if !inv.is_finite()
            || !forward(-1., -1.)
            || !forward(1., -1.)
            || !forward(-1., 1.)
            || !forward(1., 1.)
        {
            return None;
        }
        let dir = |x, y| {
            let h = inv * Vec4::new(x, y, 0.5, 1.);
            h.truncate() - local * h.w
        };
        let ahead = dir(0., 0.);
        let dx = dir(1., 0.) - ahead;
        let dy = dir(0., 1.) - ahead;
        let (ax, ay) = (dx.length(), dy.length());
        if !(0.99..1.01).contains(&ahead.length())
            || !(0.01..100.).contains(&ax)
            || !(0.01..100.).contains(&ay)
        {
            return None;
        }
        let (right, up) = (dx / ax, dy / ay);
        // Counterexample 3b & projection guard: `local` must be the true optical
        // centre of a right-handed `vp` (ray shift <= 1e-4 rad) and `vp.row(3)`
        // must agree with `ahead`.
        let center = vp * local.extend(1.);
        let center_offset = Vec3::new(center.x * ax, center.y * ay, center.w);
        let w_axis = vp.row(3).truncate();
        if !(right
            .dot(up)
            .abs()
            .max(right.dot(ahead).abs())
            .max(up.dot(ahead).abs())
            <= 0.005)
            || !(right.cross(up).dot(ahead) < -0.99)
            || !center.is_finite()
            || !center_offset.is_finite()
            || !(center_offset.length() <= 2e-4 * near)
            || !((center.z - near).abs() <= 1e-5 * (1. + near))
            || !((w_axis - ahead).length() <= 0.01)
        {
            return None;
        }
        // Straight down there is no horizon to align with.
        let level = right.y.hypot(up.y);
        if level.is_nan() || level < 0.01 {
            return None;
        }
        let (c, s) = (up.y / level, -right.y / level);
        let turn = [Vec2::new(c * ax, -s * ax), Vec2::new(s * ay, c * ay)];
        let at = |x: f32, y: f32| turn[0] * x + turn[1] * y;
        let spread = |x: f32, y: f32| turn[0].abs() * x + turn[1].abs() * y;
        // NDC is twice the texture coordinate, and v grows downwards.
        let (wx, wz) = if night {
            (Vec2::new(0.13, 0.), Vec2::new(0., -0.13))
        } else {
            let scale = Vec2::new(0.158, -0.268);
            (
                Vec2::new(vp.x_axis.x, vp.x_axis.y) * scale,
                Vec2::new(vp.z_axis.x, vp.z_axis.y) * scale,
            )
        };
        let texel = Vec2::new(2.5 / dim[0] as f32, 2.5 / dim[1] as f32);
        let (smudge, crest) = if night {
            (Vec2::ZERO, 0.)
        } else {
            (Vec2::new(0.001, 0.0072), WAVE * 0.018)
        };
        // The clamp moves a tap by 0.002 at most, and only in the strips.
        let pad = spread(smudge.x + texel.x + 0.0042, smudge.y + texel.y + 0.0002);
        let clamp = spread(0., 0.004);
        let (rwx, rwz) = (at(wx.x, wx.y).abs(), at(wz.x, wz.y).abs());
        let (lwx, lwz) = (
            spread(wx.x.abs(), wx.y.abs()),
            spread(wz.x.abs(), wz.y.abs()),
        );
        let mut ripple = [Vec2::ZERO; BINS];
        let mut loose = [Vec2::ZERO; BINS];
        let (mut most_r, mut most_l) = (Vec2::ZERO, Vec2::ZERO);
        for k in (0..BINS).rev() {
            let hi = if k + 1 == BINS {
                1e6
            } else {
                (k + 1) as f32 * BIN
            };
            let bound = chop(k as f32 * BIN, hi, strong);
            most_r = most_r.max(rwx * bound.x + rwz * bound.y);
            most_l = most_l.max(lwx * bound.x + lwz * bound.y);
            ripple[k] = pad + most_r;
            loose[k] = pad + (most_l + clamp);
        }
        let mut taps = Taps {
            cover: self,
            eye,
            cutoff,
            vp: reflected,
            origin,
            ahead,
            side: right * c + up * s,
            rise: up * c - right * s,
            turn,
            root: spread(1., 1.),
            ripple,
            loose,
            swell: spread(0., crest),
            strip: smudge + texel + 0.0042,
            texel,
            root_down: 0.,
            root_rise: 0.,
            root_reach: [Vec2::ZERO; 2],
            root_ground: None,
            root_skip: false,
            stack: [(Vec2::ZERO, Vec2::ZERO); STACK],
            visits: 0,
        };
        let root_a = -taps.root;
        let root_b = taps.root;
        taps.root_down = taps.descent(root_a.y);
        taps.root_rise = taps.descent(root_b.y);
        taps.root_skip = taps.root_down < -0.0002;
        if !taps.root_skip {
            let dist = (taps.eye.y - WAVE) * 0.98 / (taps.root_down + 0.0002);
            taps.root_ground = taps
                .ground_with(root_a, root_b, taps.root_down, taps.root_rise)
                .map(|g| {
                    let (near, far) = ground_bounds(&g);
                    (g, near, far)
                });
            let shore = taps.root_ground.map_or(0., |(_, near, far)| {
                near.max(-far).max(Vec2::ZERO).length()
            });
            let bin = ((dist / BIN) as usize).min(BINS - 1);
            let mut r0 = taps.ripple[bin];
            let mut r1 = taps.loose[bin];
            if shore < SWELL_END {
                r0 += taps.swell;
                r1 += taps.swell;
            }
            taps.root_reach = [r0, r1];
        }
        Some(taps)
    }
}

impl Taps<'_> {
    /// True only if no visible sea pixel can read a texel of this box. `b` is
    /// the world min and max of vertices that the vertex shader leaves alone.
    pub(super) fn unread(&mut self, b: &[f32; 6]) -> bool {
        let lo = Vec3::new(b[0], b[1], b[2]);
        let hi = Vec3::new(b[3], b[4], b[5]);
        if !lo.is_finite() || !hi.is_finite() || lo.cmpgt(hi).any() {
            return false;
        }
        // Every clipped mirror pipeline discards geometry below the sea plane.
        if hi.y < -0.05 {
            return true;
        }
        let lo = Vec3::new(lo.x, lo.y.max(-0.05), lo.z) - self.origin - Vec3::splat(0.05);
        let hi = hi - self.origin + Vec3::splat(0.05);
        let (mut ll, mut ur) = (Vec2::INFINITY, Vec2::NEG_INFINITY);
        let (mut p, mut q) = (Vec2::INFINITY, Vec2::NEG_INFINITY);
        let x0 = self.vp.x_axis * lo.x;
        let x1 = self.vp.x_axis * hi.x;
        let y0 = self.vp.y_axis * lo.y;
        let y1 = self.vp.y_axis * hi.y;
        let z0 = self.vp.z_axis * lo.z;
        let z1 = self.vp.z_axis * hi.z;
        let xy = [x0 + y0, x1 + y0, x0 + y1, x1 + y1];
        for z in [z0, z1] {
            for base in xy {
                let h = (base + z) + self.vp.w_axis;
                // Keep anything that reaches the near plane.
                if !h.is_finite() || h.w <= 0. || h.w <= h.z + 1. {
                    return false;
                }
                let n = Vec2::new(h.x, h.y) / h.w;
                let t = self.turn[0] * n.x + self.turn[1] * n.y;
                ll = ll.min(n);
                ur = ur.max(n);
                p = p.min(t);
                q = q.max(t);
            }
        }
        let edge = Vec2::ONE + self.texel;
        if ll.cmpgt(edge).any() || ur.cmplt(-edge).any() {
            return true;
        }
        let ll = ll.max(-edge);
        let ur = ur.min(edge);
        let (a, b) = self.level(ll, ur);
        if self.readable(p.max(a), q.min(b), false) {
            return false;
        }
        // Clamped reads. An empty side costs nothing.
        let inner = Vec2::ONE - self.strip;
        for (touches, lo, hi) in [
            (ur.y > inner.y, Vec2::new(ll.x, ll.y.max(inner.y)), ur),
            (ll.y < -inner.y, ll, Vec2::new(ur.x, ur.y.min(-inner.y))),
            (ur.x > inner.x, Vec2::new(ll.x.max(inner.x), ll.y), ur),
            (ll.x < -inner.x, ll, Vec2::new(ur.x.min(-inner.x), ur.y)),
        ] {
            if touches {
                let (a, b) = self.level(lo, hi);
                if self.readable(p.max(a), q.min(b), true) {
                    return false;
                }
            }
        }
        // The sampler repeats: a tap past one edge reads the other one. Its
        // origin may be clamped or not, the loose table covers both.
        for (touches, y) in [
            (ur.y > inner.y, [-1. - self.strip.y, -1.]),
            (ll.y < -inner.y, [1., 1. + self.strip.y]),
        ] {
            if touches {
                let (a, b) = self.level(Vec2::new(ll.x, y[0]), Vec2::new(ur.x, y[1]));
                if self.readable(a, b, true) {
                    return false;
                }
            }
        }
        true
    }

    /// Plane bounds of an NDC rectangle.
    fn level(&self, lo: Vec2, hi: Vec2) -> (Vec2, Vec2) {
        let mid = (lo + hi) * 0.5;
        let half = (hi - lo) * 0.5;
        let c = self.turn[0] * mid.x + self.turn[1] * mid.y;
        let r = self.turn[0].abs() * half.x + self.turn[1].abs() * half.y;
        (c - r, c + r)
    }

    fn descent(&self, y: f32) -> f32 {
        -(self.ahead.y + self.rise.y * y)
    }

    /// Where the corner rays cross y = 4, relative to the eye, using
    /// precomputed `low = descent(lo.y)` and `rise = descent(hi.y)`.
    #[inline]
    fn ground_with(&self, lo: Vec2, hi: Vec2, low: f32, rise: f32) -> Option<[Vec2; 4]> {
        if rise <= 0.002 {
            return None;
        }
        let h = self.eye.y - 4.;
        let s_lo = h / low;
        let s_hi = h / rise;
        let ahead = Vec2::new(self.ahead.x, self.ahead.z);
        let side = Vec2::new(self.side.x, self.side.z);
        let up = Vec2::new(self.rise.x, self.rise.z);
        let left = ahead + side * lo.x;
        let right = ahead + side * hi.x;
        let y_lo = up * lo.y;
        let y_hi = up * hi.y;
        Some([
            (left + y_lo) * s_lo,
            (left + y_hi) * s_hi,
            (right + y_lo) * s_lo,
            (right + y_hi) * s_hi,
        ])
    }

    #[inline(always)]
    #[allow(clippy::too_many_arguments)]
    fn eval_or_split(
        &mut self,
        a: Vec2,
        b: Vec2,
        low: f32,
        rise: f32,
        pre_g: Option<Option<Grounded>>,
        xz: Vec2,
        len: &mut usize,
    ) -> Option<bool> {
        let Some((g, near, far)) = (match pre_g {
            Some(gb) => gb,
            None => self.ground_with(a, b, low, rise).map(|g| {
                let (near, far) = ground_bounds(&g);
                (g, near, far)
            }),
        }) else {
            // Beyond the survey the sea is open. Only halve away the
            // part that can still be proved, down to a sliver.
            if b.y - a.y < 0.002 {
                return Some(true);
            }
            let y = (a.y + b.y) * 0.5;
            self.stack[*len] = (a, Vec2::new(b.x, y));
            self.stack[*len + 1] = (Vec2::new(a.x, y), b);
            *len += 2;
            return None;
        };
        let end = near.abs().max(far.abs()).extend(self.eye.y).length();
        if end + 1800. < self.cutoff && self.cover.covered(xz + near - 3., xz + far + 3.) {
            return Some(false);
        }
        // One and a half survey cells.
        if (far - near).max_element() <= 48. {
            return Some(true);
        }
        let across = g[0].distance(g[2]).max(g[1].distance(g[3]));
        let along = g[0].distance(g[1]).max(g[2].distance(g[3]));
        if across > along {
            let x = (a.x + b.x) * 0.5;
            if x <= a.x || x >= b.x {
                return Some(true);
            }
            self.stack[*len] = (a, Vec2::new(x, b.y));
            self.stack[*len + 1] = (Vec2::new(x, a.y), b);
        } else {
            // Halve the distance on the ground, not the angle.
            let y = -(self.ahead.y + 2. * low * rise / (low + rise)) / self.rise.y;
            if y.is_nan() || y <= a.y || y >= b.y {
                return Some(true);
            }
            self.stack[*len] = (a, Vec2::new(b.x, y));
            self.stack[*len + 1] = (Vec2::new(a.x, y), b);
        }
        *len += 2;
        None
    }

    /// Can any possible water pixel look up a point in this plane rectangle?
    fn readable(&mut self, lo: Vec2, hi: Vec2, clamped: bool) -> bool {
        if !lo.is_finite() || !hi.is_finite() {
            return true;
        }
        // Peeled root iteration: (-root, root) has frame-constant down, shore, reach.
        self.visits += 1;
        if self.visits > BUDGET {
            return true;
        }
        if self.root_skip {
            return false;
        }
        let root_a = -self.root;
        let root_b = self.root;
        let reach = self.root_reach[usize::from(clamped)];
        let a = root_a.max(lo - reach);
        let b = root_b.min(hi + reach);
        if a.cmpgt(b).any() {
            return false;
        }
        let mut len = 0usize;
        let xz = Vec2::new(self.eye.x, self.eye.z);
        let (low, rise, pre_g) = if a == root_a && b == root_b {
            (self.root_down, self.root_rise, Some(self.root_ground))
        } else {
            let low = if a.y == root_a.y {
                self.root_down
            } else {
                self.descent(a.y)
            };
            let rise = if b.y == root_b.y {
                self.root_rise
            } else {
                self.descent(b.y)
            };
            (low, rise, None)
        };
        if let Some(hit) = self.eval_or_split(a, b, low, rise, pre_g, xz, &mut len) {
            return hit;
        }

        let dist_num = (self.eye.y - WAVE) * 0.98;
        while len > 0 {
            len -= 1;
            let (a0, b0) = self.stack[len];
            self.visits += 1;
            if self.visits > BUDGET {
                return true;
            }
            let down = self.descent(a0.y);
            if down < -0.0002 {
                continue;
            }
            // Nearest sea in this part of the view bounds its ripple.
            let dist = dist_num / (down + 0.0002);
            let bin = ((dist / BIN) as usize).min(BINS - 1);
            let base_reach = if clamped {
                self.loose[bin]
            } else {
                self.ripple[bin]
            };
            let max_reach = base_reach + self.swell;
            let a_max = a0.max(lo - max_reach);
            let b_max = b0.min(hi + max_reach);
            if a_max.cmpgt(b_max).any() {
                continue;
            }
            let a_min = a0.max(lo - base_reach);
            let b_min = b0.min(hi + base_reach);
            let (a, b, low, rise, pre_g) = if a_max == a_min && b_max == b_min {
                // `swell` cannot alter the clamped bounds; skip the first `ground`.
                if len + 2 > STACK {
                    return true;
                }
                let low = if a_min.y == a0.y {
                    down
                } else {
                    self.descent(a_min.y)
                };
                let rise = self.descent(b_min.y);
                (a_min, b_min, low, rise, None)
            } else {
                let rise0 = self.descent(b0.y);
                let g0 = self.ground_with(a0, b0, down, rise0);
                let (shore, gb0) = match g0 {
                    Some(g) => {
                        let (near, far) = ground_bounds(&g);
                        (
                            near.max(-far).max(Vec2::ZERO).length(),
                            Some((g, near, far)),
                        )
                    }
                    None => (0., None),
                };
                let (a, b) = if shore < SWELL_END {
                    (a_max, b_max)
                } else {
                    (a_min, b_min)
                };
                if a.cmpgt(b).any() {
                    continue;
                }
                // Every split below adds two.
                if len + 2 > STACK {
                    return true;
                }
                if a == a0 && b == b0 {
                    (a, b, down, rise0, Some(gb0))
                } else {
                    let low = if a.y == a0.y { down } else { self.descent(a.y) };
                    let rise = if b.y == b0.y {
                        rise0
                    } else {
                        self.descent(b.y)
                    };
                    (a, b, low, rise, None)
                }
            };
            if self.eval_or_split(a, b, low, rise, pre_g, xz, &mut len) == Some(true) {
                return true;
            }
        }
        false
    }
}

#[cfg(test)]
mod taps_tests {
    use super::*;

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
    /// Sea west of x = 0, dry land with one inlet to the east.
    fn water(x: f32, z: f32) -> bool {
        x < 0. || (x < 3008. && (640. ..960.).contains(&z))
    }
    fn cover(wet_at: impl Fn(f32, f32) -> bool) -> Cover {
        const P: usize = SIZE + 1;
        let mut wet = vec![0; P * P];
        for j in 0..SIZE {
            let mut row = 0;
            for i in 0..SIZE {
                let at = |k: usize| k as f32 * 32. + 16. - HALF;
                row += u32::from(wet_at(at(i), at(j)));
                wet[(j + 1) * P + i + 1] = wet[j * P + i + 1] + row;
            }
        }
        Cover {
            wet,
            peak: vec![6.; SIZE * SIZE],
        }
    }
    struct Shot {
        vp: Mat4,
        mirror: Mat4,
        local: Vec3,
        origin: Vec3,
    }
    fn shot(eye: Vec3, look: Vec3, roll: f32) -> Shot {
        let local = Vec3::new(3., 6., -20.);
        let origin = eye - local;
        let up = glam::Quat::from_axis_angle(look.normalize(), roll) * Vec3::Y;
        let vp = Mat4::perspective_infinite_reverse_rh(1.05, 1.42, 0.55)
            * Mat4::look_at_rh(local, local + look, up);
        let mirror = vp
            * Mat4::from_translation(Vec3::Y * (-2. * origin.y))
            * Mat4::from_scale(Vec3::new(1., -1., 1.));
        Shot {
            vp,
            mirror,
            local,
            origin,
        }
    }
    const DIM: [u32; 2] = [768, 541];
    fn ask<'a>(c: &'a Cover, s: &Shot, night: bool, strong: bool) -> Option<Taps<'a>> {
        let eye = s.origin + s.local;
        c.taps(
            s.vp,
            s.local,
            eye,
            s.mirror,
            s.origin,
            night,
            strong,
            DIM,
            f32::INFINITY,
        )
    }

    // Independent forward model of sea_fs: random water pixels, extreme
    // ripples, both filter taps and all four texels of each, with wrap.
    #[test]
    fn no_rejected_box_covers_a_texel_the_sea_can_read() {
        let cover = cover(water);
        let mut d = Dice(41);
        let (mut rejected, mut kept, mut reads) = (0, 0, 0);
        for k in 0..36 {
            let (night, strong) = (k % 4 == 3, k % 3 == 1);
            let eye = Vec3::new(
                d.span(-4000., 2000.),
                d.span(70., 1000.),
                d.span(-2500., 2500.),
            );
            let look = Vec3::new(1., d.span(-0.5, -0.02), d.span(-0.7, 0.7));
            let s = shot(eye, look, [0., 0.6, -1.2][k % 3]);
            let mut read = vec![false; (DIM[0] * DIM[1]) as usize];
            let inv = s.vp.inverse();
            for _ in 0..20_000 {
                // Four in ten pixels per axis sit where the lookup clamps.
                let mut near_edge = || match (d.unit() * 10.) as u32 {
                    0 | 1 => d.unit() * d.unit() * 0.06,
                    2 | 3 => 1. - d.unit() * d.unit() * 0.06,
                    _ => d.unit(),
                };
                let uv = Vec2::new(near_edge(), near_edge());
                let h = inv * Vec4::new(uv.x * 2. - 1., 1. - uv.y * 2., 0.5, 1.);
                let ray = (h.truncate() - s.local * h.w).normalize();
                if ray.y > -0.0005 {
                    continue;
                }
                let over = eye + ray * ((eye.y - 4.) / -ray.y);
                let flat = eye.y / -ray.y;
                let crest = if flat * Vec2::new(ray.x, ray.z).length() < 1000. {
                    d.span(-3.33, 3.33)
                } else {
                    0.
                };
                let dist = (eye.y - crest) / -ray.y;
                if dist > 35_000. || !water(over.x, over.z) {
                    continue;
                }
                let sign = |d: &mut Dice| d.span(-1., 1.).signum() * d.unit().sqrt();
                let c = chop(dist, dist, strong) * Vec2::new(sign(&mut d), sign(&mut d));
                let (shift, smudge) = if night {
                    (c * 0.065, Vec2::ZERO)
                } else {
                    let warp = Vec2::new(
                        c.x * s.vp.x_axis.x + c.y * s.vp.z_axis.x,
                        c.x * s.vp.x_axis.y + c.y * s.vp.z_axis.y,
                    );
                    (
                        warp * Vec2::new(0.079, 0.134) + Vec2::Y * (crest * 0.009),
                        Vec2::new(0.0005, 0.00354),
                    )
                };
                let tap = (uv + shift).clamp(Vec2::splat(0.002), Vec2::splat(0.998));
                for tap in [tap - smudge, tap + smudge] {
                    for (x, y) in [(0, 0), (1, 0), (0, 1), (1, 1)] {
                        let i = (tap.x * DIM[0] as f32 - 0.5).floor() as i32 + x;
                        let j = (tap.y * DIM[1] as f32 - 0.5).floor() as i32 + y;
                        let i = i.rem_euclid(DIM[0] as i32) as usize;
                        let j = j.rem_euclid(DIM[1] as i32) as usize;
                        read[j * DIM[0] as usize + i] = true;
                        reads += 1;
                    }
                }
            }
            let mut taps = ask(&cover, &s, night, strong).unwrap();
            for _ in 0..80 {
                let lo = Vec3::new(d.span(0., 9000.), d.span(-4., 40.), d.span(-6000., 6000.));
                let size = Vec3::new(d.span(5., 450.), d.span(5., 200.), d.span(5., 450.));
                if !taps.unread(&[
                    lo.x,
                    lo.y,
                    lo.z,
                    lo.x + size.x,
                    lo.y + size.y,
                    lo.z + size.z,
                ]) {
                    kept += 1;
                    continue;
                }
                rejected += 1;
                for _ in 0..300 {
                    let p = lo + size * Vec3::new(d.unit(), d.unit(), d.unit());
                    let h = s.mirror * (p - s.origin).extend(1.);
                    if p.y < 0. || h.w <= 0.55 {
                        continue;
                    }
                    let x = (0.5 + 0.5 * h.x / h.w) * DIM[0] as f32;
                    let y = (0.5 - 0.5 * h.y / h.w) * DIM[1] as f32;
                    if x < 0. || y < 0. || x >= DIM[0] as f32 || y >= DIM[1] as f32 {
                        continue;
                    }
                    assert!(
                        !read[y as usize * DIM[0] as usize + x as usize],
                        "shot {k}: {p} is readable from {eye}"
                    );
                }
            }
        }
        assert!(
            rejected > 200 && kept > 200 && reads > 100_000,
            "{rejected} {kept} {reads}"
        );
    }

    #[test]
    fn doubt_keeps_the_draw() {
        let s = shot(Vec3::new(0., 200., 0.), Vec3::new(0., -0.2, -1.), 0.);
        let ahead = [-50., 10., -1050., 50., 60., -950.];
        let dry = cover(|_, _| false);
        let sea = cover(|_, _| true);
        assert!(ask(&dry, &s, false, false).unwrap().unread(&ahead));
        assert!(!ask(&sea, &s, false, false).unwrap().unread(&ahead));
        let mut taps = ask(&dry, &s, false, false).unwrap();
        // Unknown bounds, the near plane and the exhausted budget.
        assert!(!taps.unread(&[f32::NAN; 6]));
        assert!(!taps.unread(&[f32::NAN, 10., -1050., 50., 60., -950.]));
        assert!(!taps.unread(&[-50., 10., -50., 50., 260., 50.]));
        assert!(taps.unread(&[-50., -60., -1050., 50., -10., -950.]));
        taps.visits = BUDGET;
        assert!(!taps.unread(&ahead));
        // The camera must be sound and the mirror must be this camera's.
        let eye = s.origin + s.local;
        let with = |vp: Mat4, mirror: Mat4, cutoff: f32| {
            dry.taps(
                vp, s.local, eye, mirror, s.origin, false, false, DIM, cutoff,
            )
            .is_some()
        };
        assert!(with(s.vp, s.mirror, 7000.));
        assert!(!with(s.vp * -1., s.mirror * -1., 7000.));
        assert!(!with(s.vp, s.mirror * -1., 7000.));
        assert!(!with(s.vp, s.vp, 7000.));
        assert!(!with(Mat4::ZERO, Mat4::ZERO, 7000.));
        let older = s.mirror * Mat4::from_translation(Vec3::Z * 3.);
        assert!(!with(s.vp, older, 7000.));
        let mut finite = s.mirror;
        finite.z_axis.z = 1e-3;
        assert!(!with(s.vp, finite, 7000.));
        assert!(!with(s.vp, s.mirror, f32::NAN) && !with(s.vp, s.mirror, 0.));
        // Same lower height limit as `mask`.
        let low = shot(Vec3::new(0., 63., 0.), Vec3::new(0., -0.2, -1.), 0.);
        assert!(ask(&dry, &low, false, false).is_none());
        let down = shot(Vec3::new(0., 200., 0.), Vec3::new(0.001, -1., 0.), 0.);
        assert!(ask(&dry, &down, false, false).is_none());
    }

    /// Review B1. One axis clamps, so the other half of a rolled warp loses
    /// the part that cancelled it. Round one dropped both boxes.
    #[test]
    fn a_clamped_axis_does_not_cancel_the_other() {
        let sea = cover(|x, z| x >= 288. && z >= -1184.);
        let eye = Vec3::new(14.97, 500., -4.01);
        let look = Vec3::new(0., -(5f32.to_radians().sin()), -(5f32.to_radians().cos()));
        let up = glam::Quat::from_axis_angle(look, -35f32.to_radians()) * Vec3::Y;
        let vp = Mat4::perspective_infinite_reverse_rh(43f32.to_radians(), 768. / 541., 0.55)
            * Mat4::look_at_rh(Vec3::ZERO, look, up);
        let mirror = vp
            * Mat4::from_translation(Vec3::Y * -1000.)
            * Mat4::from_scale(Vec3::new(1., -1., 1.));
        for (strong, at, u) in [
            (true, Vec3::new(415.1, 349.5, -1937.3), 0.4727),
            (false, Vec3::new(424.5, 342.9, -1937.9), 0.4779),
        ] {
            let h = mirror * (at - eye).extend(1.);
            let uv = Vec2::new(0.5 + 0.5 * h.x / h.w, 0.5 - 0.5 * h.y / h.w);
            assert!(uv.abs_diff_eq(Vec2::new(u, 0.998), 5e-4), "{uv}");
            let mut taps = sea
                .taps(
                    vp,
                    Vec3::ZERO,
                    eye,
                    mirror,
                    eye,
                    false,
                    strong,
                    DIM,
                    f32::INFINITY,
                )
                .unwrap();
            let (lo, hi) = (at - 1., at + 1.);
            assert!(!taps.unread(&[lo.x, lo.y, lo.z, hi.x, hi.y, hi.z]));
        }
    }

    /// Banks may only turn wet cells dry, and only where the drawn and the
    /// contact surface both stay above the ray test at 4 m.
    #[test]
    fn raised_banks_are_land_on_the_real_survey() {
        let heights = sky_world::relief::grid();
        let (old, new) = (Cover::new(heights), Cover::banks(heights).unwrap());
        let mut raised = 0;
        for j in 0..SIZE {
            for i in 0..SIZE {
                let lo = Vec2::new(i as f32, j as f32) * 32. - HALF;
                let dry = |c: &Cover| {
                    let at = |x: usize, z: usize| c.wet[z * (SIZE + 1) + x];
                    at(i, j) + at(i + 1, j + 1) == at(i, j + 1) + at(i + 1, j)
                };
                assert!(!dry(&old) || dry(&new), "{lo} became wet");
                if dry(&old) || !dry(&new) {
                    continue;
                }
                raised += 1;
                for k in 0..289 {
                    let p = lo + Vec2::new((k % 17) as f32, (k / 17) as f32) * 1.99;
                    let y = sky_world::relief::surface(p.x.into(), p.y.into());
                    assert!(y > 4.999, "{p}: {y}");
                }
            }
        }
        assert!(raised > 500, "{raised}");
        assert_eq!(old.peak, new.peak);
    }

    #[test]
    fn bounds_follow_their_range_not_its_id() {
        let tiles: Vec<Tile> = (0..3)
            .map(|k| Tile {
                center: Vec3::ZERO,
                radius: 1.,
                reach: 1.,
                id: 7,
                far: k * 3..k * 3 + 3,
            })
            .collect();
        for (i, t) in tiles.iter().enumerate() {
            assert_eq!(super::super::geometry::slot(&tiles, t), Some(i));
        }
        assert_eq!(super::super::geometry::slot(&tiles[..2], &tiles[2]), None);
        assert_eq!(super::super::geometry::slot(&tiles[1..], &tiles[0]), None);
    }

    /// `chop` and `taps` restate these lines. Derive the bounds again if one
    /// of them changes, or if another shader starts to read the mirror.
    #[test]
    fn the_sea_shader_still_samples_as_assumed() {
        let scene = include_str!("../../shaders/scene.wgsl");
        for line in [
            "let steady=1.-.55*smoothstep(1200.,5200.,dist);",
            "fn swell_fade(dist:f32)->f32{return 1.-smoothstep(690.,1008.,dist);}",
            "if dist>=1008.{return vec3f(0.);}",
            "return surface_swell(p)*swell_fade(dist);",
            "fn grid_axis(v:f32)->f32{return v*(65.+v*v*(850.+v*v*v*v*35000.));}",
            "let uv=vec2f(f32(i%385u),f32(i/385u))/192.-1.;",
            "let p=vec3f(xz.x,water.x*swell_depth(depth)-g.origin.y,xz.y);",
            "if dist<760.{rough=gradient(w/410.)*.19+gradient(u/173.)*.14;}",
            "if dist<154.{shortwave=gradient(w/62.)*.091+gradient((u+drift*.71)/23.)*.054;}",
            "let slope=rough*(1.-smoothstep(145.,760.,dist))+shortwave*(1.-smoothstep(16.,154.,dist));",
            "let delta=mix(s.n.xz,-distant.yz,smoothstep(90.,190.,dist))*(1.-smoothstep(370.,2300.,dist))*(1.-.85*aerial)+",
            "gradient(xz/3300.+drift*.00023)*smoothstep(150.,1200.,dist)*.055;",
            "if dist>160.&&dist<8400.{catspaw=gradient(wind/2360.)*.044+gradient(wind/7400.)*.029;}",
            "let glint=smoothstep(160.,563.,dist)*(1.-smoothstep(2100.,8400.,dist));",
            "let slopes=(delta+slope*(.61+.23*broad))*(1.-.83*smoothstep(55.,690.,dist));",
            "let chop=(slopes+glint*catspaw*(.37+1.47*fetch+.45*broad))*select(1.,1.22,period_has(PERIOD_STRONG_WAVES));",
            "let uv=clamp(s.clip.xy/g.size.xy+chop*.065*steady,vec2f(.002),vec2f(.998));",
            "let warp=vec2f(dot(chop,vec2f(g.vp[0].x,g.vp[2].x)),dot(chop,vec2f(g.vp[0].y,g.vp[2].y)));",
            "let lookup=clamp(uv+warp*vec2f(.079,.134)*steady+vec2f(0.,s.local.z*.009*(1.-aerial)),vec2f(.002),vec2f(.998));",
            "let smudge=vec2f(.0005,.0018+.0017*broad);",
            "if s.p.y+g.origin.y<0. || (g.optics.x>.5 && s.part>=91.) {discard;}",
            "@fragment fn mirror_ridge_fs(s:Surface)->@location(0) vec4f{if s.local.y<0.{discard;}return hills(s);}",
        ] {
            assert_eq!(scene.matches(line).count(), 1, "{line}");
        }
        let waves = include_str!("../../shaders/waves.wgsl");
        for line in [
            "vec4f(.382,.222,.153,.091),vec4f(.070,.098,.137,.178),vec4f(.032,.027,-.024,.115)",
            "vec4f(.041,.037,.026,.018),vec4f(-.066,.240,.169,.045),vec4f(.132,.042,-.133,.203)",
            "return vec3f(h.x,h.y+.009*a+.029*b,h.z-.018*a+.013*b)*(2.49/1.11);",
        ] {
            assert_eq!(waves.matches(line).count(), 1, "{line}");
        }
        let native = include_str!("../../native_shaders.rs");
        assert_eq!(
            native.matches("if s.p.y+g.origin.y<0. {discard;}").count(),
            1
        );
        assert_eq!(scene.matches("(reflected,").count(), 4);
    }

    /// Review M1. The lines above are not all that the bound relies on.
    #[test]
    fn the_rest_of_the_contract_is_unchanged() {
        let scene = include_str!("../../shaders/scene.wgsl");
        for line in [
            "fn surface_swell(xz:vec2f)->vec3f{\n return swell(xz,g.eye.w)*select(1.,1.38,period_has(PERIOD_STRONG_WAVES));\n}",
            "fn swell_depth(depth:f32)->f32{\n return mix(select(.15,.26,period_has(PERIOD_STRONG_WAVES)),1.,smoothstep(-.8,7.,depth));\n}",
            "let swellAmp=swell_fade(length(s.p.xz-g.eye.xz))*swell_depth(s.paint.x)*select(1.,1.38,period_has(PERIOD_STRONG_WAVES));",
            "fn gradient(u:vec2f)->vec2f{\n let v=u*256.;\n let x=noise(v+vec2f(.43,.0))-noise(v-vec2f(.43,.0));\n let y=noise(v+vec2f(.0,.43))-noise(v-vec2f(.0,.43));\n return vec2f(x,y);\n}",
            "let xz=s.local.xy;let v=normalize(g.eye.xyz-s.p);\n let ray=g.eye.xyz-s.p;let dist=length(ray);",
            "let aerial=smoothstep(.14,.42,v.y)*smoothstep(150.,430.,dist);",
            "let broad=fbm(xz*.023);",
            "if dist>90.{distant=ocean(xz,dist);}",
            "let fetch=noise(rotate(xz,.42)*vec2f(.004,.022)+drift*.003);",
            "let norm=vec3f(-water.y,1.,-water.z);",
            "return Surface(g.vp*vec4f(p,1.),p,norm,vec4f(depth,0.,0.,0.),vec3f(xy,water.x),0.,vec2f(0.,sun_visibility(vec3f(xy.x,0.,xy.y))));",
            "let mirror=textureSampleLevel(reflected,repeat_samp,uv,0.).rgb;",
            "let mirror=textureSampleLevel(reflected,repeat_samp,lookup,0.);",
            "let blur=.5*(textureSampleLevel(reflected,repeat_samp,lookup+smudge,0.)+\n      textureSampleLevel(reflected,repeat_samp,lookup-smudge,0.));",
            "return MeshIn(vertex.p,normal,vec4f(vertex.u,vec2f(vertex.vw)/1024.,vertex.info),select(f32(tag),3.5,tag==127));",
            "@vertex fn settlement_vs(input:Survey)->Surface{return place(unpack_survey(input));}",
            "@vertex fn land_vs(v:MeshIn)->Surface{\n let p=v.p-g.origin.xyz;\n",
            "return Surface(g.vp*vec4f(p,1.),p,v.n,payload,v.p,0.,vec2f(0.));",
            "@vertex fn ridge_vs(input:Survey)->Surface {\n let v=unpack_survey(input);\n let p=v.p-g.origin.xyz;\n",
            "return Surface(g.vp*vec4f(p,1.),p,v.n,painted,v.p,0.,vec2f(0.));",
            "let payload=v.c;\n let p=world-g.origin.xyz;\n",
            "return Surface(g.vp*vec4f(p,1.),p,normal,payload,local,v.part,vec2f(ridge,0.));",
        ] {
            assert_eq!(scene.matches(line).count(), 1, "{line}");
        }
        let facade = include_str!("../../shaders/facade.wgsl");
        for line in [
            "let packed=Survey(a.p,vec4i(a.normal_material.xyz,127),a.u,a.vw,f32(a.normal_material.w));\n return place(unpack_survey(packed));",
        ] {
            assert_eq!(facade.matches(line).count(), 1, "{line}");
        }
        let common = include_str!("../../shaders/common.wgsl");
        for line in [
            "fn noise(p:vec2f)->f32{\n let i=floor(p);let v=fract(p);\n return textureSampleLevel(noise_tex,repeat_samp,(i+v*v*(3.-2.*v)+0.5)/256.,0.).r;\n}",
            "fn fbm(p:vec2f)->f32{\n let r=mat2x2f(1.58,1.29,-1.29,1.58);\n var u=p;var s=0.;var k=0.53;\n for(var i=0;i<5;i++){s+=k*noise(u);u=r*u+1.43;k*=0.5;}\n return s;\n}",
        ] {
            assert_eq!(common.matches(line).count(), 1, "{line}");
        }
        let inputs = include_str!("inputs.rs");
        for line in [
            "sd.set_min_filter(MTLSamplerMinMagFilter::Linear);\n    sd.set_mag_filter(MTLSamplerMinMagFilter::Linear);\n    sd.set_mip_filter(MTLSamplerMipFilter::NotMipmapped);\n    let mode = if repeat {\n        MTLSamplerAddressMode::Repeat\n",
            "sd.set_address_mode_s(mode);\n    sd.set_address_mode_t(mode);\n",
            "repeat: sampler(d, true),",
            "(slot::REPEAT, &self.repeat)",
        ] {
            assert_eq!(inputs.matches(line).count(), 1, "{line}");
        }
        // One level, one sample, same size in the pass, the mask and the bound.
        let targets = include_str!("scene.rs");
        for line in [
            "let mirror = mirror_size(size);",
            "mirror: texture(d, mirror, COLOR, false)?,",
            "size.map(|n| (n * 1536).div_ceil(longest).max(1))",
        ] {
            assert_eq!(targets.matches(line).count(), 1, "{line}");
        }
        let render = include_str!("render.rs");
        for line in [
            ") -> Option<Texture> {\n    let t = TextureDescriptor::new();\n    t.set_pixel_format(fmt);\n    t.set_width(size[0] as u64);\n    t.set_height(size[1] as u64);\n    t.set_storage_mode(if shared {\n",
            "        MTLTextureUsage::RenderTarget | MTLTextureUsage::ShaderRead\n    });\n    allocate_texture(d, &t)\n}",
        ] {
            assert_eq!(render.matches(line).count(), 1, "{line}");
        }
        // The device runs these texts, edited after WGSL was translated.
        for (name, text) in [
            ("apple", include_str!(concat!(env!("OUT_DIR"), "/apple.metal"))),
            ("hardware", include_str!(concat!(env!("OUT_DIR"), "/hardware.metal"))),
            ("daylight", include_str!(concat!(env!("OUT_DIR"), "/daylight.metal"))),
            ("clear_dusk", include_str!(concat!(env!("OUT_DIR"), "/clear_dusk.metal"))),
            ("nocturnal", include_str!(concat!(env!("OUT_DIR"), "/nocturnal.metal"))),
            ("night", include_str!(concat!(env!("OUT_DIR"), "/night.metal"))),
        ] {
            let sea = text.split_once("fragment sea_fsOutput sea_fs(\n").unwrap().1;
            let sea = sea.split_once("\n}\n").unwrap().0;
            for part in [text, sea] {
                assert_eq!(part.matches("reflected.sample(").count(), 4, "{name}");
                assert_eq!(part.matches("reflected.sample(repeat_samp, ").count(), 4, "{name}");
            }
            assert_eq!(sea.matches("metal::float2(0.079, 0.134)").count(), 1, "{name}");
            assert_eq!(sea.matches("metal::float2(0.002), metal::float2(0.998)").count(), 2, "{name}");
        }
    }

    /// Review M1. A tile gets bounds only if `place` leaves all its parts alone.
    #[test]
    fn bounded_parts_never_move_in_the_vertex_shader() {
        let scene = include_str!("../../shaders/scene.wgsl");
        let body = scene.split_once("fn place(v:MeshIn)->Surface{\n").unwrap().1;
        let body = body.split_once(" let payload=v.c;\n").unwrap().0;
        let heads: Vec<_> = body
            .lines()
            .filter(|l| l.contains("if ") && l.contains("v.part"))
            .map(str::trim)
            .collect();
        assert_eq!(
            heads,
            [
                "if v.part==4. && v.c.w==2. {",
                "if v.part==88.{",
                "}else if v.part==87.{",
                "}else if v.part>=70.&&v.part<84.{",
                "}else if v.part>9.5&&v.part<58.{",
                "}else if v.part==6.{",
            ]
        );
        // Nothing outside those branches may touch the position.
        let mut depth = 0;
        for line in body.lines() {
            let code = line.split("//").next().unwrap();
            assert!(
                depth > 0 || !code.contains("world") || code.trim() == "var world=v.p;var normal=v.n;",
                "{line}"
            );
            depth += code.matches('{').count() as i32 - code.matches('}').count() as i32;
        }
        assert_eq!(depth, 0);
        let moves = |p: f32| {
            [4., 6., 87., 88.].contains(&p) || (70. ..84.).contains(&p) || (p > 9.5 && p < 58.)
        };
        let tile = [Tile {
            center: Vec3::ZERO,
            radius: 1.,
            reach: 1.,
            id: 0,
            far: 0..3,
        }];
        let bounded = |part: f32| {
            let mut v: crate::world::Vertex = bytemuck::Zeroable::zeroed();
            v.part = part;
            let b = super::super::lab218::boxes_for(&[v; 3], &[0, 1, 2], &tile, false);
            b[0].iter().all(|x| x.is_finite())
        };
        let fixed: Vec<f32> = (-128..127)
            .map(|k| k as f32)
            .chain([3.5])
            .filter(|&p| bounded(p))
            .collect();
        assert!(fixed.iter().all(|&p| !moves(p)), "{fixed:?}");
        assert_eq!(fixed, [0., 1., 3., 7., 8., 9., 85., 86., 89., 90., 3.5]);
    }

    /// Review M2. `bank` asks the loaded survey, so no other one may use it.
    #[test]
    fn banks_refuse_another_survey() {
        let heights = sky_world::relief::grid();
        assert!(std::ptr::eq(crate::world::lighting::heights(), heights));
        assert!(Cover::banks(&heights.to_vec()).is_none());
        assert!(Cover::banks(&heights[1..]).is_none());
        assert!(Cover::banks(&heights[..heights.len() - 1]).is_none());
        assert!(Cover::banks(&[]).is_none());
    }

    /// Rounding of the offset grows as the near plane shrinks.
    #[test]
    fn a_short_near_plane_limits_the_offset() {
        let dry = cover(|_, _| false);
        let ready = |near: f32, far: f32| {
            let eye = Vec3::new(0., 200., 0.);
            let local = Vec3::Z * far;
            let origin = eye - local;
            let look = local + Vec3::new(0., -0.2, -1.);
            let vp = Mat4::perspective_infinite_reverse_rh(1.05, 1.42, near)
                * Mat4::look_at_rh(local, look, Vec3::Y);
            let mirror = vp
                * Mat4::from_translation(Vec3::Y * (-2. * origin.y))
                * Mat4::from_scale(Vec3::new(1., -1., 1.));
            dry.taps(
                vp, local, eye, mirror, origin, false, false, DIM, f32::INFINITY,
            )
            .is_some()
        };
        assert!(ready(0.55, 30.5) && ready(0.55, 127.) && ready(0.025, 5.));
        assert!(!ready(0.55, 129.) && !ready(0.15, 36.) && !ready(0.025, 6.));
    }

    /// M4 / Counterexample 3a: `eye` must agree with `origin + local`.
    #[test]
    fn counterexample_3a_rejects_mismatched_eye_and_origin_plus_local() {
        let sea = cover(water);
        let origin = Vec3::new(-1000., 200., 0.);
        let local = Vec3::ZERO;
        let look = Vec3::new(0., -0.2, -1.);
        let vp = Mat4::perspective_infinite_reverse_rh(1.05, 1.42, 0.55)
            * Mat4::look_at_rh(local, local + look, Vec3::Y);
        let mirror = vp
            * Mat4::from_translation(Vec3::Y * (-2. * origin.y))
            * Mat4::from_scale(Vec3::new(1., -1., 1.));
        // Matching eye over sea succeeds.
        assert!(sea
            .taps(
                vp,
                local,
                origin + local,
                mirror,
                origin,
                false,
                false,
                DIM,
                f32::INFINITY,
            )
            .is_some());
        // Counterexample 3a: dry-land eye (+1000, 200, 0) with sea origin (-1000, 200, 0).
        for bad_eye in [
            Vec3::new(1000., 200., 0.),
            origin + local + Vec3::X * 0.05,
            origin + local + Vec3::Y * 0.02,
            Vec3::splat(f32::NAN),
            Vec3::splat(f32::INFINITY),
        ] {
            assert!(
                sea.taps(
                    vp,
                    local,
                    bad_eye,
                    mirror,
                    origin,
                    false,
                    false,
                    DIM,
                    f32::INFINITY,
                )
                .is_none(),
                "{bad_eye}"
            );
        }
        // Large world coordinates with `origin = eye - local` stay within f32 ulp (<= 1 cm).
        let dry = cover(|_, _| false);
        let far_eye = Vec3::new(12000., 200., -12000.);
        let far_local = Vec3::new(3., 6., -20.);
        let far_origin = far_eye - far_local;
        let far_vp = Mat4::perspective_infinite_reverse_rh(1.05, 1.42, 0.55)
            * Mat4::look_at_rh(far_local, far_local + look, Vec3::Y);
        let far_mirror = far_vp
            * Mat4::from_translation(Vec3::Y * (-2. * far_origin.y))
            * Mat4::from_scale(Vec3::new(1., -1., 1.));
        assert!(dry
            .taps(
                far_vp,
                far_local,
                far_eye,
                far_mirror,
                far_origin,
                false,
                false,
                DIM,
                f32::INFINITY,
            )
            .is_some());
    }

    /// M4 / Counterexample 3b: `local` must be the true optical centre of `vp`.
    #[test]
    fn counterexample_3b_rejects_mismatched_optical_center() {
        let dry = cover(|_, _| false);
        let near = 0.55f32;
        let eye = Vec3::new(-1000., 200., 0.);
        let local = Vec3::new(3., 6., -20.);
        let origin = eye - local;
        let d_true = Vec3::new(0., -0.2, -1.).normalize();
        let make = |center: Vec3| {
            let vp = Mat4::perspective_infinite_reverse_rh(1.05, 1.42, near)
                * Mat4::look_at_rh(center, center + d_true, Vec3::Y);
            let mirror = vp
                * Mat4::from_translation(Vec3::Y * (-2. * origin.y))
                * Mat4::from_scale(Vec3::new(1., -1., 1.));
            dry.taps(
                vp,
                local,
                eye,
                mirror,
                origin,
                false,
                false,
                DIM,
                f32::INFINITY,
            )
            .is_some()
        };
        assert!(make(local));
        // Exact flip: `local' = local - 4 * near * d_true` previously flipped `ahead` to `-d_true`.
        assert!(!make(local - d_true * (4. * near)));
        // 5.5 mm vertical shift (5e-3 rad turn) and 0.5 mm forward shift must both fall back.
        assert!(!make(local + Vec3::Y * 0.0055));
        assert!(!make(local + d_true * 0.0005));
    }

    /// M4 / Counterexample 2: projection, near-plane, offset and conservative fallback guards.
    #[test]
    fn counterexample_2_projection_near_plane_and_conservative_fallback() {
        let dry = cover(|_, _| false);
        let eye = Vec3::new(0., 200., 0.);
        let look = Vec3::new(0., -0.2, -1.);
        let reflect = |origin_y: f32| {
            Mat4::from_translation(Vec3::Y * (-2. * origin_y))
                * Mat4::from_scale(Vec3::new(1., -1., 1.))
        };
        // Short near plane / large offset pairs from mirror3n Counterexample 2.
        for (near, dist) in [(0.025, 100.), (0.15, 200.), (0.55, 200.)] {
            let local = Vec3::Z * dist;
            let origin = eye - local;
            let vp = Mat4::perspective_infinite_reverse_rh(1.05, 1.42, near)
                * Mat4::look_at_rh(local, local + look, Vec3::Y);
            assert!(
                dry.taps(
                    vp,
                    local,
                    eye,
                    vp * reflect(origin.y),
                    origin,
                    false,
                    false,
                    DIM,
                    f32::INFINITY,
                )
                .is_none(),
                "near={near} dist={dist}"
            );
        }
        // Invalid projections (finite-far, orthographic, left-handed, off-centre, scaled, zero near).
        let local = Vec3::new(3., 6., -20.);
        let origin = eye - local;
        let view = Mat4::look_at_rh(local, local + look, Vec3::Y);
        let good_vp = Mat4::perspective_infinite_reverse_rh(1.05, 1.42, 0.55) * view;
        let mut off_center = Mat4::perspective_infinite_reverse_rh(1.05, 1.42, 0.55);
        off_center.z_axis.x = 0.2;
        let mut zero_near = Mat4::perspective_infinite_reverse_rh(1.05, 1.42, 0.55);
        zero_near.w_axis.z = 0.;
        let mut neg_near = Mat4::perspective_infinite_reverse_rh(1.05, 1.42, 0.55);
        neg_near.w_axis.z = -0.55;
        for bad_vp in [
            Mat4::perspective_rh(1.05, 1.42, 0.55, 10_000.) * view,
            Mat4::orthographic_rh(-100., 100., -100., 100., 0.55, 1000.) * view,
            Mat4::from_scale(Vec3::new(-1., 1., 1.)) * good_vp,
            off_center * view,
            good_vp * 2.,
            zero_near * view,
            neg_near * view,
        ] {
            assert!(dry
                .taps(
                    bad_vp,
                    local,
                    eye,
                    bad_vp * reflect(origin.y),
                    origin,
                    false,
                    false,
                    DIM,
                    f32::INFINITY,
                )
                .is_none());
        }
    }

    /// M4 / FM contract: lock the F facade-split Metal libraries used by `FM`.
    #[test]
    fn fm_metal_libraries_match_the_mirror_contract() {
        for (name, text) in [
            ("daylight_f", include_str!(concat!(env!("OUT_DIR"), "/daylight_f.metal"))),
            ("clear_dusk_f", include_str!(concat!(env!("OUT_DIR"), "/clear_dusk_f.metal"))),
        ] {
            let sea = text.split_once("fragment sea_fsOutput sea_fs(\n").unwrap().1;
            let sea = sea.split_once("\n}\n").unwrap().0;
            for part in [text, sea] {
                assert_eq!(part.matches("reflected.sample(").count(), 4, "{name}");
                assert_eq!(part.matches("reflected.sample(repeat_samp, ").count(), 4, "{name}");
            }
            assert_eq!(sea.matches("metal::float2(0.079, 0.134)").count(), 1, "{name}");
            assert_eq!(
                sea.matches("metal::float2(0.002), metal::float2(0.998)").count(),
                2,
                "{name}"
            );
        }
    }

    /// Differential verification against a verbatim copy of the pre-patch
    /// `lab248z` `Taps` (`taps`, `unread`, `ground`, `readable`): asserts
    /// identical return values AND identical `visits` on every single call.
    #[test]
    fn tapscpu248_differential_matches_original_verbatim() {
        struct RefTaps<'a> {
            cover: &'a Cover,
            eye: Vec3,
            cutoff: f32,
            vp: Mat4,
            origin: Vec3,
            ahead: Vec3,
            side: Vec3,
            rise: Vec3,
            turn: [Vec2; 2],
            root: Vec2,
            ripple: [Vec2; BINS],
            loose: [Vec2; BINS],
            pad: Vec2,
            swell: Vec2,
            clamp: Vec2,
            strip: Vec2,
            texel: Vec2,
            visits: u32,
        }

        #[allow(clippy::too_many_arguments)]
        fn ref_taps(
            cover: &Cover,
            vp: Mat4,
            local: Vec3,
            eye: Vec3,
            reflected: Mat4,
            origin: Vec3,
            night: bool,
            strong: bool,
            dim: [u32; 2],
            cutoff: f32,
        ) -> Option<RefTaps<'_>> {
            if !eye.is_finite()
                || !vp.is_finite()
                || !local.is_finite()
                || !reflected.is_finite()
                || !origin.is_finite()
                || cutoff.is_nan()
                || cutoff <= 0.
                || !cover.above(eye)
                || dim[0] < 384
                || dim[1] < 256
                || local.length_squared() > 256. * 256.
            {
                return None;
            }
            let eye_gap = (eye - (origin + local)).abs().max_element();
            if !eye_gap.is_finite() || eye_gap > 1e-2 {
                return None;
            }
            let vp_depth = vp.row(2);
            let depth = reflected.row(2);
            let near = vp_depth.w;
            let want = vp
                * Mat4::from_translation(Vec3::Y * (-2. * origin.y))
                * Mat4::from_scale(Vec3::new(1., -1., 1.));
            let same = want
                .to_cols_array()
                .iter()
                .zip(reflected.to_cols_array())
                .all(|(a, b)| (a - b).abs() <= 1e-4 * (1. + a.abs()));
            if vp_depth.truncate() != Vec3::ZERO
                || !near.is_finite()
                || near <= 0.
                || depth.truncate() != Vec3::ZERO
                || !depth.w.is_finite()
                || !((depth.w - near).abs() <= 1e-5 * (1. + near))
                || !same
            {
                return None;
            }
            let reach = 128. * (near / 0.55).min(1.);
            if !reach.is_finite() || local.length_squared() > reach * reach {
                return None;
            }
            let inv = vp.inverse();
            let forward = |x: f32, y: f32| {
                let h = inv * Vec4::new(x, y, 0.5, 1.);
                h.is_finite() && h.w > 0.
            };
            if !inv.is_finite()
                || !forward(-1., -1.)
                || !forward(1., -1.)
                || !forward(-1., 1.)
                || !forward(1., 1.)
            {
                return None;
            }
            let dir = |x, y| {
                let h = inv * Vec4::new(x, y, 0.5, 1.);
                h.truncate() - local * h.w
            };
            let ahead = dir(0., 0.);
            let dx = dir(1., 0.) - ahead;
            let dy = dir(0., 1.) - ahead;
            let (ax, ay) = (dx.length(), dy.length());
            if !(0.99..1.01).contains(&ahead.length())
                || !(0.01..100.).contains(&ax)
                || !(0.01..100.).contains(&ay)
            {
                return None;
            }
            let (right, up) = (dx / ax, dy / ay);
            let center = vp * local.extend(1.);
            let center_offset = Vec3::new(center.x * ax, center.y * ay, center.w);
            let w_axis = vp.row(3).truncate();
            if !(right
                .dot(up)
                .abs()
                .max(right.dot(ahead).abs())
                .max(up.dot(ahead).abs())
                <= 0.005)
                || !(right.cross(up).dot(ahead) < -0.99)
                || !center.is_finite()
                || !center_offset.is_finite()
                || !(center_offset.length() <= 2e-4 * near)
                || !((center.z - near).abs() <= 1e-5 * (1. + near))
                || !((w_axis - ahead).length() <= 0.01)
            {
                return None;
            }
            let level = right.y.hypot(up.y);
            if level.is_nan() || level < 0.01 {
                return None;
            }
            let (c, s) = (up.y / level, -right.y / level);
            let turn = [Vec2::new(c * ax, -s * ax), Vec2::new(s * ay, c * ay)];
            let at = |x: f32, y: f32| turn[0] * x + turn[1] * y;
            let spread = |x: f32, y: f32| turn[0].abs() * x + turn[1].abs() * y;
            let (wx, wz) = if night {
                (Vec2::new(0.13, 0.), Vec2::new(0., -0.13))
            } else {
                let scale = Vec2::new(0.158, -0.268);
                (
                    Vec2::new(vp.x_axis.x, vp.x_axis.y) * scale,
                    Vec2::new(vp.z_axis.x, vp.z_axis.y) * scale,
                )
            };
            let table = |wx: Vec2, wz: Vec2| {
                let mut ripple = [Vec2::ZERO; BINS];
                let mut most = Vec2::ZERO;
                for (k, r) in ripple.iter_mut().enumerate().rev() {
                    let hi = if k + 1 == BINS {
                        1e6
                    } else {
                        (k + 1) as f32 * BIN
                    };
                    let bound = chop(k as f32 * BIN, hi, strong);
                    most = most.max(wx * bound.x + wz * bound.y);
                    *r = most;
                }
                ripple
            };
            let ripple = table(at(wx.x, wx.y).abs(), at(wz.x, wz.y).abs());
            let loose = table(
                spread(wx.x.abs(), wx.y.abs()),
                spread(wz.x.abs(), wz.y.abs()),
            );
            let texel = Vec2::new(2.5 / dim[0] as f32, 2.5 / dim[1] as f32);
            let (smudge, crest) = if night {
                (Vec2::ZERO, 0.)
            } else {
                (Vec2::new(0.001, 0.0072), WAVE * 0.018)
            };
            let pad = spread(smudge.x + texel.x + 0.0042, smudge.y + texel.y + 0.0002);
            Some(RefTaps {
                cover,
                eye,
                cutoff,
                vp: reflected,
                origin,
                ahead,
                side: right * c + up * s,
                rise: up * c - right * s,
                turn,
                root: spread(1., 1.),
                ripple,
                loose,
                pad,
                swell: spread(0., crest),
                clamp: spread(0., 0.004),
                strip: smudge + texel + 0.0042,
                texel,
                visits: 0,
            })
        }

        impl RefTaps<'_> {
            fn unread(&mut self, b: &[f32; 6]) -> bool {
                let lo = Vec3::new(b[0], b[1], b[2]);
                let hi = Vec3::new(b[3], b[4], b[5]);
                if !lo.is_finite() || !hi.is_finite() || lo.cmpgt(hi).any() {
                    return false;
                }
                if hi.y < -0.05 {
                    return true;
                }
                let lo = Vec3::new(lo.x, lo.y.max(-0.05), lo.z) - self.origin - Vec3::splat(0.05);
                let hi = hi - self.origin + Vec3::splat(0.05);
                let (mut ll, mut ur) = (Vec2::INFINITY, Vec2::NEG_INFINITY);
                let (mut p, mut q) = (Vec2::INFINITY, Vec2::NEG_INFINITY);
                for i in 0..8u32 {
                    let pick = |bit: u32, a: f32, b: f32| if i & bit == 0 { a } else { b };
                    let h = self.vp
                        * Vec4::new(
                            pick(1, lo.x, hi.x),
                            pick(2, lo.y, hi.y),
                            pick(4, lo.z, hi.z),
                            1.,
                        );
                    if !h.is_finite() || h.w <= 0. || h.w <= h.z + 1. {
                        return false;
                    }
                    let n = Vec2::new(h.x, h.y) / h.w;
                    let t = self.turn[0] * n.x + self.turn[1] * n.y;
                    ll = ll.min(n);
                    ur = ur.max(n);
                    p = p.min(t);
                    q = q.max(t);
                }
                let edge = Vec2::ONE + self.texel;
                if ll.cmpgt(edge).any() || ur.cmplt(-edge).any() {
                    return true;
                }
                let ll = ll.max(-edge);
                let ur = ur.min(edge);
                let (a, b) = self.level(ll, ur);
                if self.readable(p.max(a), q.min(b), false) {
                    return false;
                }
                let inner = Vec2::ONE - self.strip;
                for (touches, lo, hi) in [
                    (ur.y > inner.y, Vec2::new(ll.x, ll.y.max(inner.y)), ur),
                    (ll.y < -inner.y, ll, Vec2::new(ur.x, ur.y.min(-inner.y))),
                    (ur.x > inner.x, Vec2::new(ll.x.max(inner.x), ll.y), ur),
                    (ll.x < -inner.x, ll, Vec2::new(ur.x.min(-inner.x), ur.y)),
                ] {
                    if touches {
                        let (a, b) = self.level(lo, hi);
                        if self.readable(p.max(a), q.min(b), true) {
                            return false;
                        }
                    }
                }
                for (touches, y) in [
                    (ur.y > inner.y, [-1. - self.strip.y, -1.]),
                    (ll.y < -inner.y, [1., 1. + self.strip.y]),
                ] {
                    if touches {
                        let (a, b) = self.level(Vec2::new(ll.x, y[0]), Vec2::new(ur.x, y[1]));
                        if self.readable(a, b, true) {
                            return false;
                        }
                    }
                }
                true
            }
            fn level(&self, lo: Vec2, hi: Vec2) -> (Vec2, Vec2) {
                let mid = (lo + hi) * 0.5;
                let half = (hi - lo) * 0.5;
                let c = self.turn[0] * mid.x + self.turn[1] * mid.y;
                let r = self.turn[0].abs() * half.x + self.turn[1].abs() * half.y;
                (c - r, c + r)
            }
            fn descent(&self, y: f32) -> f32 {
                -(self.ahead.y + self.rise.y * y)
            }
            fn ground(&self, lo: Vec2, hi: Vec2) -> Option<[Vec2; 4]> {
                if self.descent(hi.y) <= 0.002 {
                    return None;
                }
                Some(
                    [(lo.x, lo.y), (lo.x, hi.y), (hi.x, lo.y), (hi.x, hi.y)].map(|(x, y)| {
                        let v = self.ahead + self.side * x + self.rise * y;
                        Vec2::new(v.x, v.z) * ((self.eye.y - 4.) / self.descent(y))
                    }),
                )
            }
            fn readable(&mut self, lo: Vec2, hi: Vec2, clamped: bool) -> bool {
                if !lo.is_finite() || !hi.is_finite() {
                    return true;
                }
                let bounds = |g: &[Vec2; 4]| {
                    (
                        g[0].min(g[1]).min(g[2]).min(g[3]),
                        g[0].max(g[1]).max(g[2]).max(g[3]),
                    )
                };
                let xz = Vec2::new(self.eye.x, self.eye.z);
                let mut stack = [(Vec2::ZERO, Vec2::ZERO); STACK];
                stack[0] = (-self.root, self.root);
                let mut len = 1;
                while len > 0 {
                    len -= 1;
                    let (a, b) = stack[len];
                    self.visits += 1;
                    if self.visits > BUDGET {
                        return true;
                    }
                    let down = self.descent(a.y);
                    if down < -0.0002 {
                        continue;
                    }
                    let dist = (self.eye.y - WAVE) * 0.98 / (down + 0.0002);
                    let shore = self.ground(a, b).map_or(0., |g| {
                        let (near, far) = bounds(&g);
                        near.max(-far).max(Vec2::ZERO).length()
                    });
                    let bin = ((dist / BIN) as usize).min(BINS - 1);
                    let mut reach = self.pad
                        + if clamped {
                            self.loose[bin] + self.clamp
                        } else {
                            self.ripple[bin]
                        };
                    if shore < SWELL_END {
                        reach += self.swell;
                    }
                    let a = a.max(lo - reach);
                    let b = b.min(hi + reach);
                    if a.cmpgt(b).any() {
                        continue;
                    }
                    if len + 2 > STACK {
                        return true;
                    }
                    let rise = self.descent(b.y);
                    let Some(g) = self.ground(a, b) else {
                        if b.y - a.y < 0.002 {
                            return true;
                        }
                        let y = (a.y + b.y) * 0.5;
                        stack[len] = (a, Vec2::new(b.x, y));
                        stack[len + 1] = (Vec2::new(a.x, y), b);
                        len += 2;
                        continue;
                    };
                    let (near, far) = bounds(&g);
                    let end = near.abs().max(far.abs()).extend(self.eye.y).length();
                    if end + 1800. < self.cutoff
                        && self.cover.covered(xz + near - 3., xz + far + 3.)
                    {
                        continue;
                    }
                    if (far - near).max_element() <= 48. {
                        return true;
                    }
                    let across = g[0].distance(g[2]).max(g[1].distance(g[3]));
                    let along = g[0].distance(g[1]).max(g[2].distance(g[3]));
                    if across > along {
                        let x = (a.x + b.x) * 0.5;
                        if x <= a.x || x >= b.x {
                            return true;
                        }
                        stack[len] = (a, Vec2::new(x, b.y));
                        stack[len + 1] = (Vec2::new(x, a.y), b);
                    } else {
                        let low = self.descent(a.y);
                        let y = -(self.ahead.y + 2. * low * rise / (low + rise)) / self.rise.y;
                        if y.is_nan() || y <= a.y || y >= b.y {
                            return true;
                        }
                        stack[len] = (a, Vec2::new(b.x, y));
                        stack[len + 1] = (Vec2::new(a.x, y), b);
                    }
                    len += 2;
                }
                false
            }
        }

        let covers = [
            cover(water),
            cover(|_, _| false),
            cover(|_, _| true),
            cover(|x, z| (((x / 128.).floor() as i32 + (z / 128.).floor() as i32) & 1) == 0),
        ];
        let cutoffs = [f32::INFINITY, 7000., 14000., 25000.];
        let dims = [DIM, [384, 256], [1536, 1082]];
        let rolls = [0., 0.6, -1.2, 0.35, -0.85, 1.45];
        let mut d = Dice(248);
        let mut total_visits = 0u64;
        let mut saw_root_skip = false;
        let mut saw_full_root = false;

        // 1. Randomized end-to-end `unread` differential across diverse cameras & covers.
        for k in 0..24 {
            let c = &covers[k % covers.len()];
            let night = k % 4 == 3;
            let strong = k % 3 == 1;
            let dim = dims[k % dims.len()];
            let cutoff = cutoffs[k % cutoffs.len()];
            let eye = Vec3::new(
                d.span(-4000., 3000.),
                d.span(68., 1100.),
                d.span(-3000., 3000.),
            );
            let look = if k == 23 {
                Vec3::new(0., 0.92, -0.39)
            } else {
                Vec3::new(d.span(-1., 1.), d.span(-0.65, 0.25), d.span(-1., 1.))
            };
            let look = if look.length_squared() < 1e-3 {
                Vec3::new(0., -0.2, -1.)
            } else {
                look
            };
            let s = shot(eye, look, rolls[k % rolls.len()]);
            let eye_s = s.origin + s.local;
            let opt = c.taps(
                s.vp, s.local, eye_s, s.mirror, s.origin, night, strong, dim, cutoff,
            );
            let orig = ref_taps(
                c, s.vp, s.local, eye_s, s.mirror, s.origin, night, strong, dim, cutoff,
            );
            assert_eq!(opt.is_some(), orig.is_some(), "shot {k}");
            let (Some(mut opt), Some(mut orig)) = (opt, orig) else {
                continue;
            };
            saw_root_skip |= opt.root_skip;
            let edge_boxes: [[f32; 6]; 7] = [
                [f32::NAN; 6],
                [0., 10., 0., -1., 20., 10.],
                [-50., -10., -500., 50., -0.06, -400.],
                [-50., -20., -500., 50., 20., -400.],
                [eye_s.x - 10., eye_s.y - 10., eye_s.z - 10., eye_s.x + 10., eye_s.y + 10., eye_s.z + 10.],
                [-1e20, 0., -1e20, 1e20, 100., 1e20],
                [-0.0, 0.0, -1000.0, 0.0, 50.0, -900.0],
            ];
            for (idx, b) in edge_boxes.iter().enumerate() {
                let got = opt.unread(b);
                let want = orig.unread(b);
                assert_eq!(got, want, "shot {k} edge {idx}");
                assert_eq!(opt.visits, orig.visits, "shot {k} edge {idx} visits");
            }
            for idx in 0..80 {
                let lo = Vec3::new(
                    eye_s.x + d.span(-6000., 6000.),
                    d.span(-20., 180.),
                    eye_s.z + d.span(-6000., 6000.),
                );
                let sz = Vec3::new(d.span(0., 600.), d.span(0., 260.), d.span(0., 600.));
                let b = [lo.x, lo.y, lo.z, lo.x + sz.x, lo.y + sz.y, lo.z + sz.z];
                let got = opt.unread(&b);
                let want = orig.unread(&b);
                assert_eq!(got, want, "shot {k} box {idx}");
                assert_eq!(opt.visits, orig.visits, "shot {k} box {idx} visits");
            }
            // 2. Direct `readable` differential: full root, swell boundaries, NaN/-0.0, budget.
            let direct_cases = [
                (-opt.root, opt.root),
                (-opt.root * 2., opt.root * 2.),
                (Vec2::new(f32::NAN, 0.), Vec2::ONE),
                (Vec2::ZERO, Vec2::new(f32::INFINITY, 1.)),
                (Vec2::new(0.2, 0.2), Vec2::new(-0.2, -0.2)),
                (Vec2::new(-0.0, -0.0), Vec2::new(0.0, 0.0)),
            ];
            for (idx, (lo, hi)) in direct_cases.into_iter().enumerate() {
                for clamped in [false, true] {
                    if idx == 0 && !opt.root_skip {
                        saw_full_root = true;
                    }
                    let got = opt.readable(lo, hi, clamped);
                    let want = orig.readable(lo, hi, clamped);
                    assert_eq!(got, want, "shot {k} direct {idx} clamped={clamped}");
                    assert_eq!(
                        opt.visits, orig.visits,
                        "shot {k} direct {idx} clamped={clamped} visits"
                    );
                }
            }
            for idx in 0..24 {
                let x0 = d.span(-opt.root.x * 1.3, opt.root.x * 1.3);
                let y0 = d.span(-opt.root.y * 1.3, opt.root.y * 1.3);
                let lo = Vec2::new(x0, y0);
                let hi = lo + Vec2::new(d.span(0., 0.8), d.span(0., 0.8));
                let clamped = idx & 1 == 1;
                let got = opt.readable(lo, hi, clamped);
                let want = orig.readable(lo, hi, clamped);
                assert_eq!(got, want, "shot {k} rand_readable {idx}");
                assert_eq!(opt.visits, orig.visits, "shot {k} rand_readable {idx} visits");
            }
            total_visits += opt.visits as u64;
        }
        assert!(saw_root_skip, "expected upward-camera root_skip branch coverage");
        assert!(saw_full_root, "expected full-root reuse branch coverage");
        assert!(total_visits > 1000, "too few visits exercised: {total_visits}");

        // 3. Budget exhaustion boundary crossing (`BUDGET - 15` across `BUDGET`).
        let s = shot(Vec3::new(-400., 260., 200.), Vec3::new(1., -0.22, -0.15), 0.45);
        let eye_s = s.origin + s.local;
        let mut opt = covers[0]
            .taps(s.vp, s.local, eye_s, s.mirror, s.origin, false, true, DIM, 14000.)
            .unwrap();
        let mut orig = ref_taps(
            &covers[0], s.vp, s.local, eye_s, s.mirror, s.origin, false, true, DIM, 14000.,
        )
        .unwrap();
        opt.visits = BUDGET - 15;
        orig.visits = BUDGET - 15;
        for idx in 0..40 {
            let lo = Vec3::new(d.span(0., 6000.), d.span(0., 40.), d.span(-2000., 2000.));
            let sz = Vec3::new(d.span(20., 300.), d.span(20., 120.), d.span(20., 300.));
            let b = [lo.x, lo.y, lo.z, lo.x + sz.x, lo.y + sz.y, lo.z + sz.z];
            assert_eq!(opt.unread(&b), orig.unread(&b), "budget box {idx}");
            assert_eq!(opt.visits, orig.visits, "budget box {idx} visits");
        }
        assert!(opt.visits > BUDGET);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn dry() -> Cover {
        Cover {
            wet: vec![0; (SIZE + 1).pow(2)],
            peak: vec![6.; SIZE * SIZE],
        }
    }
    fn tile(center: Vec3, radius: f32) -> Tile {
        Tile {
            center,
            radius,
            reach: f32::INFINITY,
            id: 0,
            far: 0..3,
        }
    }
    fn mirror(origin: Vec3, near: f32) -> Mat4 {
        Mat4::perspective_infinite_reverse_rh(std::f32::consts::FRAC_PI_2, 1., near)
            * Mat4::from_translation(Vec3::Y * (-2. * origin.y))
            * Mat4::from_scale(Vec3::new(1., -1., 1.))
    }
    fn mask_window() -> Rows {
        let mut rows = Rows::full([1024, 768]);
        for row in &mut rows.kept[32..40] {
            *row &= !(0xff_u64 << 28);
        }
        rows
    }
    #[test]
    fn mirror_uses_world_origin_and_top_down_rows() {
        let origin = Vec3::new(4096., 200., -2048.);
        let center = origin + Vec3::new(0., 100., -1000.);
        let vp = mirror(origin, 0.55);
        let mut rows = mask_window();
        let mut rects = vec![];
        rectangles(&rows.kept, &mut rects);
        // Reflected centre is at NDC (0, -0.5), grid point (32, 36).
        assert_eq!(rects.len(), 1);
        assert!(rects[0][1] < -0.5 && rects[0][3] > -0.5);
        let cull = mask_window().project(vp, origin).unwrap();
        assert!(cull.occludes(&tile(center, 80.)));
        assert!(!cull.occludes(&tile(center, 140.)));
        // Even one sampled cell in the interior must keep the whole draw.
        rows.kept[35] |= 1 << 31;
        assert!(!rows
            .project(vp, origin)
            .unwrap()
            .occludes(&tile(center, 80.)));
    }
    #[test]
    fn tangent_and_pixel_guard_keep_edge_samples() {
        let vp = mirror(Vec3::ZERO, 0.55);
        let mut rows = mask_window();
        rows.kept[32..40].fill(0);
        rows.kept[36] = 1 << 31;
        rows.kept[36] |= 1 << 50;
        let cull = rows.project(vp, Vec3::ZERO).unwrap();
        let center = Vec3::new(10., 500., -1000.);
        assert!(cull.occludes(&tile(center, 3.)));
        // Its left tangent is within two pixels of column 31.
        assert!(!cull.occludes(&tile(center, 8.)));
        // Centre-depth projection reaches x=0.55, but the right tangent
        // crosses into column 50 (x=0.5625) on the near side of the sphere.
        assert!(!cull.occludes(&tile(Vec3::new(450., 500., -1000.), 100.)));
    }
    #[test]
    fn near_plane_and_invalid_inputs_cannot_reject_draws() {
        let origin = Vec3::ZERO;
        let vp = mirror(origin, 30.);
        let cull = mask_window().project(vp, origin).unwrap();
        assert!(!cull.occludes(&tile(Vec3::new(0., 15., -30.), 0.1)));
        assert!(!cull.occludes(&tile(Vec3::new(0., -15., 30.), 0.1)));
        let center = Vec3::new(0., 500., -1000.);
        for r in [0., -1., f32::NAN, f32::INFINITY] {
            assert!(!cull.occludes(&tile(center, r)));
        }
        let bad = Vec3::splat(f32::NAN);
        assert!(!cull.occludes(&tile(bad, 1.)));
        assert!(mask_window().project(vp, bad).is_none());
        assert!(mask_window().project(Mat4::IDENTITY, origin).is_none());
        let mut invalid = vp;
        invalid.x_axis.x = f32::INFINITY;
        assert!(mask_window().project(invalid, origin).is_none());
    }
    #[test]
    fn rounded_last_post_is_uncertain() {
        let edge = f32::from_bits(HALF.to_bits() - 1);
        let cover = dry();
        assert_eq!(edge + HALF, HALF * 2.);
        for hi in [Vec2::splat(edge), Vec2::new(0., edge), Vec2::new(edge, 0.)] {
            assert!(!cover.covered(hi - 32., hi));
        }
        assert!(cover.covered(Vec2::ZERO, Vec2::splat(HALF - 1.)));
    }
    #[test]
    fn narrow_or_distant_cameras_leave_no_stale_rectangles() {
        let cover = dry();
        let mut rects = Vec::new();
        let vp = Mat4::perspective_infinite_reverse_rh(1., 1.5, 0.55);
        for (dim, local, full) in [
            ([768, 541], Vec3::ZERO, false),
            ([256, 192], Vec3::ZERO, true),
            ([333, 300], Vec3::ZERO, true),
            ([768, 541], Vec3::X * 512., true),
        ] {
            rects.push([1.; 4]);
            let rows = cover.mask(
                vp,
                local,
                Vec3::Y * 120.,
                false,
                true,
                dim,
                7000.,
                &mut rects,
            );
            assert_eq!(rects.is_empty(), full);
            let origin = Vec3::Y * 120. - local;
            assert_eq!(rows.project(mirror(origin, 0.55), origin).is_none(), full);
        }
    }
    #[test]
    fn mask_respects_taps() {
        let mut rows = [0u64; H];
        keep(&mut rows, 0, 1, 3, 2);
        keep(&mut rows, 62, 22, 2, 2);
        assert_eq!(rows[0], 15);
        assert_eq!(rows[20], 0xf000000000000000);
        let mut rects = vec![];
        rectangles(&rows, &mut rects);
        for (j, row) in rows.iter().enumerate() {
            for i in 0..W {
                let x = (2. * i as f32 + 1.) / W as f32 - 1.;
                let y = 1. - (2. * j as f32 + 1.) / H as f32;
                assert_eq!(
                    rects
                        .iter()
                        .any(|r| x > r[0] && x < r[2] && y > r[1] && y < r[3]),
                    row & (1 << i) == 0
                );
            }
        }
    }
}
