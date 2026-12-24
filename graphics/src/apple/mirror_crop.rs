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
                            !sky_world::relief::refine(
                                (i * 32 + x * 16) as f32 - HALF,
                                (j * 32 + z * 16) as f32 - HALF,
                                [
                                    heights[k],
                                    heights[k + 1],
                                    heights[k + NODES],
                                    heights[k + NODES + 1],
                                ],
                            )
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

const BIN: f32 = 64.;
const BINS: usize = 256;
/// Swell ends 1008 m from the eye, plus the longest grid edge there (78 m).
const SWELL_END: f32 = 1100.;
/// Queries per frame. Beyond this every remaining tile is submitted.
const BUDGET: u32 = 24_000;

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
    /// Largest ripple at any distance from bin * BIN outwards.
    ripple: [Vec2; BINS],
    pad: Vec2,
    swell: Vec2,
    clamp: Vec2,
    /// NDC height at both edges where clamped or wrapped taps can land.
    strip: f32,
    /// NDC reach of one bilinear footprint.
    texel: Vec2,
    visits: u32,
    stack: Vec<(Vec2, Vec2)>,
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
            || !self.above(eye)
            || dim[0] < 384
            || dim[1] < 256
            || local.length_squared() > 256. * 256.
        {
            return None;
        }
        let inv = vp.inverse();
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
        // Distances below assume that no ray is shorter than the centre ray.
        if right
            .dot(up)
            .abs()
            .max(right.dot(ahead).abs())
            .max(up.dot(ahead).abs())
            > 0.005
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
            (at(0.13, 0.), at(0., -0.13))
        } else {
            (
                at(vp.x_axis.x * 0.158, vp.x_axis.y * -0.268),
                at(vp.z_axis.x * 0.158, vp.z_axis.y * -0.268),
            )
        };
        let mut ripple = [Vec2::ZERO; BINS];
        let mut most = Vec2::ZERO;
        for (k, r) in ripple.iter_mut().enumerate().rev() {
            let hi = if k + 1 == BINS {
                1e6
            } else {
                (k + 1) as f32 * BIN
            };
            let bound = chop(k as f32 * BIN, hi, strong);
            most = most.max(wx.abs() * bound.x + wz.abs() * bound.y);
            *r = most;
        }
        let texel = Vec2::new(2.5 / dim[0] as f32, 2.5 / dim[1] as f32);
        let (smudge, crest) = if night {
            (Vec2::ZERO, 0.)
        } else {
            (Vec2::new(0.001, 0.0072), WAVE * 0.018)
        };
        // The clamp moves a tap by 0.002 at most. In y it only matters to
        // tiles at the edges, which `unread` handles.
        let pad = spread(smudge.x + texel.x + 0.0042, smudge.y + texel.y + 0.0002);
        Some(Taps {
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
            pad,
            swell: spread(0., crest),
            clamp: spread(0., 0.004),
            strip: smudge.y + texel.y + 0.0042,
            texel,
            visits: 0,
            stack: Vec::with_capacity(32),
        })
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
        for i in 0..8u32 {
            let pick = |bit: u32, a: f32, b: f32| if i & bit == 0 { a } else { b };
            let h = self.vp
                * Vec4::new(
                    pick(1, lo.x, hi.x),
                    pick(2, lo.y, hi.y),
                    pick(4, lo.z, hi.z),
                    1.,
                );
            // Keep anything that reaches the near plane.
            if !h.is_finite() || h.w <= h.z + 1. {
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
        let top = ur.y > 1. - self.strip;
        let bottom = ll.y < self.strip - 1.;
        let extra = if top || bottom {
            self.clamp
        } else {
            Vec2::ZERO
        };
        if self.readable(p.max(a), q.min(b), extra) {
            return false;
        }
        // The sampler repeats: a tap past one edge reads the other one.
        for (touches, y) in [
            (top, [-1. - self.strip, -1.]),
            (bottom, [1., 1. + self.strip]),
        ] {
            if touches {
                let (a, b) = self.level(Vec2::new(ll.x, y[0]), Vec2::new(ur.x, y[1]));
                if self.readable(a, b, extra) {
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

    /// Where the corner rays cross y = 4, relative to the eye. As in `mask`,
    /// dry ground there hides crests and troughs behind it too. None if the
    /// rectangle reaches the horizon.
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

    /// Can any possible water pixel look up a point in this plane rectangle?
    fn readable(&mut self, lo: Vec2, hi: Vec2, extra: Vec2) -> bool {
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
        self.stack.clear();
        self.stack.push((-self.root, self.root));
        while let Some((a, b)) = self.stack.pop() {
            self.visits += 1;
            if self.visits > BUDGET {
                return true;
            }
            let down = self.descent(a.y);
            if down < -0.0002 {
                continue;
            }
            // Nearest sea in this part of the view bounds its ripple.
            let dist = (self.eye.y - WAVE) * 0.98 / (down + 0.0002);
            let shore = self.ground(a, b).map_or(0., |g| {
                let (near, far) = bounds(&g);
                near.max(-far).max(Vec2::ZERO).length()
            });
            let mut reach = self.ripple[((dist / BIN) as usize).min(BINS - 1)] + self.pad + extra;
            if shore < SWELL_END {
                reach += self.swell;
            }
            let a = a.max(lo - reach);
            let b = b.min(hi + reach);
            if a.cmpgt(b).any() {
                continue;
            }
            let rise = self.descent(b.y);
            let Some(g) = self.ground(a, b) else {
                // Beyond the survey the sea is open. Only halve away the
                // part that can still be proved, down to a sliver.
                if b.y - a.y < 0.002 {
                    return true;
                }
                let y = (a.y + b.y) * 0.5;
                self.stack.push((a, Vec2::new(b.x, y)));
                self.stack.push((Vec2::new(a.x, y), b));
                continue;
            };
            let (near, far) = bounds(&g);
            let end = near.abs().max(far.abs()).extend(self.eye.y).length();
            if end + 1800. < self.cutoff && self.cover.covered(xz + near - 3., xz + far + 3.) {
                continue;
            }
            // One and a half survey cells.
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
                self.stack.push((a, Vec2::new(x, b.y)));
                self.stack.push((Vec2::new(x, a.y), b));
            } else {
                // Halve the distance on the ground, not the angle.
                let low = self.descent(a.y);
                let y = -(self.ahead.y + 2. * low * rise / (low + rise)) / self.rise.y;
                if y.is_nan() || y <= a.y || y >= b.y {
                    return true;
                }
                self.stack.push((a, Vec2::new(b.x, y)));
                self.stack.push((Vec2::new(a.x, y), b));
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
                let uv = Vec2::new(d.unit(), d.unit());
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
        // Same lower height limit as `mask`.
        let low = shot(Vec3::new(0., 63., 0.), Vec3::new(0., -0.2, -1.), 0.);
        assert!(ask(&dry, &low, false, false).is_none());
        let down = shot(Vec3::new(0., 200., 0.), Vec3::new(0.001, -1., 0.), 0.);
        assert!(ask(&dry, &down, false, false).is_none());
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
            "let chop=(slopes+glint*catspaw*(.37+1.47*fetch+.45*broad))*select(1.,1.22,period_has(PERIOD_STRONG_WAVES));",
            "let uv=clamp(s.clip.xy/g.size.xy+chop*.065*steady,vec2f(.002),vec2f(.998));",
            "let lookup=clamp(uv+warp*vec2f(.079,.134)*steady+vec2f(0.,s.local.z*.009*(1.-aerial)),vec2f(.002),vec2f(.998));",
            "let smudge=vec2f(.0005,.0018+.0017*broad);",
        ] {
            assert_eq!(scene.matches(line).count(), 1, "{line}");
        }
        assert_eq!(scene.matches("(reflected,").count(), 4);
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
