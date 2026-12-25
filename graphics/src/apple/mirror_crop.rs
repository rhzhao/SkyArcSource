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
