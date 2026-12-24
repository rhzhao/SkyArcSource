pub(super) mod sea_proof {
    use glam::{Mat4, Vec2, Vec3, Vec4};
    use std::cell::RefCell;
    use std::f32::consts::{FRAC_PI_2, FRAC_PI_4, PI, TAU};

    // Same definitions as world::{NODES, SPAN}.
    const NODES: usize = sky_world::relief::NODES;
    const SPAN: f32 = sky_world::HALF_EXTENT as f32;
    // world::water patches bound every displaced sea vertex by |y| <= 3.5 m
    // (sea_vs reaches 3.334 m). sea_vs never moves vertices in x or z.
    const WAVE: f32 = 3.5;
    // sea_vs grid_axis(+-1) = 65 + 850 + 35000 m, centred on the camera.
    const GRID: f32 = 35916.;
    // Base cell: 4 x 4 survey intervals (64 m). Fallback (32 m) and fine
    // (16 m) terrain triangles both interpolate posts inside one base cell,
    // so the minimum post bounds the rendered surface from below unless a
    // 16 m interval is refined to the 2 m shoreline patch (then unknown).
    const STEP: usize = 4;
    const CELL: f32 = 16. * STEP as f32;
    // Cells whose lowest post is not above this are left unknown, which
    // also skips the refinement query for coasts and the sea floor.
    const FLOOR: f32 = 8.;
    // Screen cells, adaptive split depth and tested ray heights.
    const W: usize = 64;
    const H: usize = 48;
    const DEPTH: u32 = 3;
    const LEVELS: usize = 8;
    // Horizon profile: azimuth bins and geometric distance rings.
    const BINS: usize = 360;
    const RING0: f32 = 24.;
    const RATIO: f32 = 1.08;

    fn refines(h: &[f32], x: usize, z: usize) -> bool {
        let k = z * NODES + x;
        sky_world::relief::refine(
            x as f32 * 16. - SPAN,
            z as f32 * 16. - SPAN,
            [h[k], h[k + 1], h[k + NODES], h[k + NODES + 1]],
        )
    }

    pub(crate) struct Relief {
        heights: &'static [f32],
        // (side, lower bounds); level 0 is the 64 m grid, then 2 x 2 minima.
        // NEG_INFINITY marks unknown or outside cells.
        pyramid: Vec<(usize, Vec<f32>)>,
    }

    impl Relief {
        pub(crate) fn new(heights: &'static [f32]) -> Self {
            let side = (NODES - 1) / STEP;
            let mut base = vec![f32::NEG_INFINITY; side * side];
            if heights.len() == NODES * NODES {
                let threads = std::thread::available_parallelism()
                    .map_or(2, usize::from)
                    .clamp(1, 6);
                let rows = side.div_ceil(threads);
                std::thread::scope(|scope| {
                    for (k, chunk) in base.chunks_mut(rows * side).enumerate() {
                        scope.spawn(move || {
                            for (r, row) in chunk.chunks_mut(side).enumerate() {
                                let z0 = (k * rows + r) * STEP;
                                for (i, out) in row.iter_mut().enumerate() {
                                    let x0 = i * STEP;
                                    let mut low = f32::INFINITY;
                                    for z in z0..=z0 + STEP {
                                        for x in x0..=x0 + STEP {
                                            low = low.min(heights[z * NODES + x]);
                                        }
                                    }
                                    // NaN and low cells stay unknown.
                                    if !(low > FLOOR) || !low.is_finite() {
                                        continue;
                                    }
                                    let refined = (z0..z0 + STEP)
                                        .any(|z| (x0..x0 + STEP).any(|x| refines(heights, x, z)));
                                    if !refined {
                                        *out = low;
                                    }
                                }
                            }
                        });
                    }
                });
            }
            let mut pyramid = vec![(side, base)];
            loop {
                let (s, prev) = pyramid.last().unwrap();
                let s = *s;
                if s <= 1 {
                    break;
                }
                let n = s.div_ceil(2);
                let mut next = vec![f32::NEG_INFINITY; n * n];
                for j in 0..n {
                    for i in 0..n {
                        let mut m = f32::INFINITY;
                        for (dx, dz) in [(0, 0), (1, 0), (0, 1), (1, 1)] {
                            let (x, z) = (2 * i + dx, 2 * j + dz);
                            m = m.min(if x < s && z < s { prev[z * s + x] } else { f32::NEG_INFINITY });
                        }
                        next[j * n + i] = m;
                    }
                }
                pyramid.push((n, next));
            }
            Self { heights, pyramid }
        }

        // Lower bound of the rendered terrain over a world x/z box. Uses a
        // superset of cells, so the result never exceeds the true minimum.
        pub(crate) fn lowest(&self, lo: Vec2, hi: Vec2) -> f32 {
            if !lo.is_finite() || !hi.is_finite() || lo.cmpgt(hi).any() {
                return f32::NEG_INFINITY;
            }
            let side = self.pyramid[0].0 as f32;
            let a = (lo + SPAN) / CELL;
            let b = (hi + SPAN) / CELL;
            if a.min_element() < 0. || b.max_element() >= side {
                return f32::NEG_INFINITY;
            }
            let (mut a, mut b) = (a.as_uvec2(), b.as_uvec2());
            for (s, data) in &self.pyramid {
                if b.x - a.x <= 3 && b.y - a.y <= 3 {
                    let mut m = f32::INFINITY;
                    for z in a.y..=b.y {
                        for x in a.x..=b.x {
                            m = m.min(data[z as usize * s + x as usize]);
                        }
                    }
                    return m;
                }
                a /= 2;
                b /= 2;
            }
            f32::NEG_INFINITY
        }

        // The eye must be above the rendered surface. Within +-96 m every
        // post is 32 m lower and no interval is refined, so any terrain
        // crossing is at least 32 m away (beyond the 0.55 m near plane).
        fn clear(&self, eye: Vec3) -> bool {
            if self.heights.len() != NODES * NODES {
                return false;
            }
            let lo = ((Vec2::new(eye.x, eye.z) - 96. + SPAN) / 16.).floor();
            let hi = ((Vec2::new(eye.x, eye.z) + 96. + SPAN) / 16.).ceil();
            if lo.min_element() < 0. || hi.max_element() > (NODES - 1) as f32 {
                return false;
            }
            let (lo, hi) = (lo.as_uvec2(), hi.as_uvec2());
            for z in lo.y..=hi.y {
                for x in lo.x..=hi.x {
                    if !(self.heights[z as usize * NODES + x as usize] < eye.y - 32.) {
                        return false;
                    }
                }
            }
            for z in lo.y..hi.y {
                for x in lo.x..hi.x {
                    if refines(self.heights, x as usize, z as usize) {
                        return false;
                    }
                }
            }
            true
        }

        /// `vp`, `local`: main-pass matrix and camera in its coordinates (as
        /// Cover::mask). `eye`: world camera. `cutoff`: Scene terrain range.
        pub(crate) fn hidden(&self, vp: Mat4, local: Vec3, eye: Vec3, cutoff: f32) -> bool {
            self.hidden_impl::<0>(vp, local, eye, cutoff)
        }

        // FX11. 0 = original, 1 = grouped, 2 = grouped with per-block and frame checks.
        pub(crate) fn hidden_mode(&self, mode: u8, vp: Mat4, local: Vec3, eye: Vec3, cutoff: f32) -> bool {
            match mode {
                0 => self.hidden(vp, local, eye, cutoff),
                1 => self.hidden_impl::<1>(vp, local, eye, cutoff),
                2 => {
                    let original = self.hidden(vp, local, eye, cutoff);
                    let checked = self.hidden_impl::<2>(vp, local, eye, cutoff);
                    assert_eq!(original, checked, "FX11 frame mismatch eye={eye:?} cutoff={cutoff}");
                    original
                }
                _ => panic!("invalid FX11 mode"),
            }
        }

        fn hidden_impl<const MODE: u8>(&self, vp: Mat4, local: Vec3, eye: Vec3, cutoff: f32) -> bool {
            if !vp.is_finite()
                || !local.is_finite()
                || !eye.is_finite()
                || cutoff.is_nan()
                || cutoff <= 0.
                || eye.y < 64.
                || local.length_squared() > 256. * 256.
                || !self.clear(eye)
            {
                return false;
            }
            let inv = vp.inverse();
            // Homogeneous w is affine in screen x,y. Require a finite,
            // front-facing perspective ray across the entire clip rectangle.
            if !inv.is_finite() { return false; }
            for x in [-1., 1.] {
                for y in [-1., 1.] {
                    let h = inv * Vec4::new(x,y,0.5,1.);
                    if !h.is_finite() || h.w <= 0. { return false; }
                }
            }
            let dir = |x: f32, y: f32| {
                let h = inv * Vec4::new(x, y, 0.5, 1.);
                h.truncate() - local * h.w
            };
            let d = dir(0., 0.);
            if !d.is_finite() || !(0.98..1.02).contains(&d.length()) {
                return false;
            }
            let p = Probe {
                d,
                dx: dir(1., 0.) - d,
                dy: dir(0., 1.) - d,
                eye,
                cutoff: cutoff * 0.999,
                levels: std::array::from_fn(|k| {
                    let t = (LEVELS - 1 - k) as f32 / (LEVELS - 1) as f32;
                    WAVE + 1.5 + (eye.y - 40. - WAVE - 1.5) * t * t.sqrt()
                }),
                bins: RefCell::new(vec![None; BINS]),
            };
            if !p.dx.is_finite() || !p.dy.is_finite() {
                return false;
            }
            // Every test only gets easier for a smaller cell, so one
            // unprovable single ray rejects the frame early (open sea).
            for j in 0..=12 {
                for i in 0..=16 {
                    let v = p.d + p.dx * (i as f32 / 8. - 1.) + p.dy * (j as f32 / 6. - 1.);
                    if !self.proved(&p, &[v; 4]) {
                        return false;
                    }
                }
            }
            // A margin of 0.002 NDC covers raster rounding at the edges.
            let (sx, sy) = (2.004 / W as f32, 2.004 / H as f32);
            if MODE != 0 {
                return self.grouped::<MODE>(&p, sx, sy);
            }
            for j in 0..H {
                for i in 0..W {
                    let x = -1.002 + i as f32 * sx;
                    let y = -1.002 + j as f32 * sy;
                    if !self.cell(&p, x, y, sx, sy, DEPTH) {
                        return false;
                    }
                }
            }
            true
        }

        // Preserve every original x calculation, including x(last) + sx.
        // A successful group implies a direct proof for ALL constituent cells.
        // An unresolved group always goes through the original recursion.
        fn grouped<const MODE: u8>(&self, p: &Probe, sx: f32, sy: f32) -> bool {
            const GROUP: usize = 8;
            const _: () = assert!(W % GROUP == 0);
            let x = |i: usize| -1.002 + i as f32 * sx;
            let mut hint = 0; // Only an ordering hint, local to this one invocation.
            for j in 0..H {
                let y = -1.002 + j as f32 * sy;
                for i in (0..W).step_by(GROUP) {
                    let end = i + GROUP;
                    let passed = self.group_direct(p, x(i), x(end - 1) + sx, y, y + sy, &mut hint);
                    if !passed || MODE == 2 {
                        for k in i..end {
                            if !self.cell(p, x(k), y, sx, sy, DEPTH) {
                                assert!(!passed, "FX11 invalid group at {k},{j} eye={:?}", p.eye);
                                return false;
                            }
                        }
                    }
                }
            }
            true
        }

        // At each of the two original y coordinates, each component of
        // d + dx*u + dy*v is monotone in u, including FP32 rounding. Bound
        // the component AND the scale separately. Cross products of the
        // endpoint intervals include every projected interior corner even
        // when dx.y != 0. No horizon or azimuth assumption is used here.
        fn group_direct(&self, p: &Probe, x0: f32, x1: f32, y0: f32, y1: f32, hint: &mut usize) -> bool {
            let at = |u: f32, v: f32| p.d + p.dx * u + p.dy * v;
            let rows = [[at(x0, y0), at(x1, y0)], [at(x0, y1), at(x1, y1)]];
            if !rows.iter().flatten().all(|v| v.is_finite()) {
                return false;
            }
            if rows.iter().flatten().all(|v| v.y > 0.) {
                return true;
            }
            if !rows.iter().flatten().all(|v| v.y < -1e-6) {
                return false;
            }
            let xz = Vec2::new(p.eye.x, p.eye.z);
            for offset in 0..LEVELS {
                let k = (*hint + offset) % LEVELS;
                let h = p.levels[k];
                let drop = p.eye.y - h;
                if !(drop > 0. && drop.is_finite()) {
                    return false;
                }
                let mut lo = Vec2::splat(f32::INFINITY);
                let mut hi = Vec2::splat(f32::NEG_INFINITY);
                for [a, b] in rows {
                    let u = Vec2::new(a.x, a.z);
                    let v = Vec2::new(b.x, b.z);
                    let sa = drop / -a.y;
                    let sb = drop / -b.y;
                    if !sa.is_finite() || !sb.is_finite() {
                        return false;
                    }
                    lo = lo.min(u * sa).min(v * sa).min(u * sb).min(v * sb);
                    hi = hi.max(u * sa).max(v * sa).max(u * sb).max(v * sb);
                }
                // A larger box can only increase far and select the same
                // or a coarser pyramid level. Every parent is the minimum
                // of all its children (missing entries are -infinity).
                let far = lo.abs().max(hi.abs()).extend(drop).length();
                if far < p.cutoff && self.lowest(xz + lo - 2., xz + hi + 2.) > h + 0.5 {
                    *hint = k;
                    return true;
                }
            }
            false
        }

        fn cell(&self, p: &Probe, x: f32, y: f32, sx: f32, sy: f32, depth: u32) -> bool {
            let at = |u: f32, v: f32| p.d + p.dx * u + p.dy * v;
            let c = [at(x, y), at(x + sx, y), at(x, y + sy), at(x + sx, y + sy)];
            if self.proved(p, &c) {
                return true;
            }
            if depth == 0 {
                return false;
            }
            let (hx, hy) = (sx * 0.5, sy * 0.5);
            self.cell(p, x, y, hx, hy, depth - 1)
                && self.cell(p, x + hx, y, hx, hy, depth - 1)
                && self.cell(p, x, y + hy, hx, hy, depth - 1)
                && self.cell(p, x + hx, y + hy, hx, hy, depth - 1)
        }

        // Directions are affine across the screen, so every ray of the cell
        // is a positive combination of the four corners.
        fn proved(&self, p: &Probe, c: &[Vec3; 4]) -> bool {
            // 1. Every ray rises: it never reaches the sea band.
            if c.iter().all(|v| v.y > 0.) {
                return true;
            }
            // 2. Every ray reaches y = WAVE outside the sea grid. a.v is a
            // linear minorant of max(|x|, |z|), so corners bound the cell.
            let lift = p.eye.y - WAVE;
            if [Vec3::X, Vec3::NEG_X, Vec3::Z, Vec3::NEG_Z]
                .iter()
                .any(|a| c.iter().all(|v| GRID * -v.y < lift * a.dot(*v)))
            {
                return true;
            }
            // 3. Every ray is below drawn terrain at one height h > WAVE.
            // It is above the sea band before that point and behind
            // terrain after it. Projective extrema lie at the corners.
            if !c.iter().all(|v| v.y < -1e-6) {
                return self.profiled(p, c);
            }
            let xz = Vec2::new(p.eye.x, p.eye.z);
            for &h in &p.levels {
                let mut lo = Vec2::splat(f32::INFINITY);
                let mut hi = Vec2::splat(f32::NEG_INFINITY);
                for v in c {
                    let q = Vec2::new(v.x, v.z) * ((p.eye.y - h) / -v.y);
                    lo = lo.min(q);
                    hi = hi.max(q);
                }
                // Scene draws terrain tiles within `cutoff` of the camera.
                let far = lo.abs().max(hi.abs()).extend(p.eye.y - h).length();
                if !(far < p.cutoff) {
                    continue;
                }
                if self.lowest(xz + lo - 2., xz + hi + 2.) > h + 0.5 {
                    return true;
                }
            }
            self.profiled(p, c)
        }

        // 4. Horizon profile. Each ray's slope s = -y/|xz| and azimuth lie in
        // bounds taken from the corners (y and q.u linear, |q| convex). A ray
        // of a bin is blocked by ring [r0, r1] when a point at d in the ring
        // has WAVE < eye.y - s d < lb, i.e. (eye.y-lb)/r1 < s < (eye.y-WAVE)/r0.
        fn profiled(&self, p: &Probe, c: &[Vec3; 4]) -> bool {
            let mid = Vec2::new(c.iter().map(|v| v.x).sum(), c.iter().map(|v| v.z).sum());
            if !(mid.length() > 1e-4) {
                return false;
            }
            let u = mid.normalize();
            let base = u.y.atan2(u.x);
            let (mut low, mut up) = (f32::INFINITY, 0f32);
            let (mut ya, mut yb) = (f32::INFINITY, f32::NEG_INFINITY);
            let (mut amin, mut amax) = (0f32, 0f32);
            for v in c {
                let q = Vec2::new(v.x, v.z);
                low = low.min(q.dot(u));
                up = up.max(q.length());
                ya = ya.min(-v.y);
                yb = yb.max(-v.y);
                let mut a = q.y.atan2(q.x) - base;
                if a > PI {
                    a -= TAU;
                } else if a <= -PI {
                    a += TAU;
                }
                amin = amin.min(a);
                amax = amax.max(a);
            }
            // Corners in one open half-plane: the cone is convex and narrow.
            if !(low > 1e-4) || !(amax - amin < 1.4) || !up.is_finite() {
                return false;
            }
            let s1 = if yb > 0. { yb / low } else { yb / up };
            let s0 = if ya > 0. { ya / up } else { ya / low };
            if !(s1 > 0.) {
                return s1 <= 0.;
            }
            let step = TAU / BINS as f32;
            let first = ((base + amin - 1e-4 + PI) / step).floor() as i64;
            let last = ((base + amax + 1e-4 + PI) / step).floor() as i64;
            let mut bins = p.bins.borrow_mut();
            for k in first..=last {
                let b = k.rem_euclid(BINS as i64) as usize;
                if bins[b].is_none() {
                    bins[b] = Some(self.coverage(p, b));
                }
                let ok = bins[b]
                    .as_ref()
                    .unwrap()
                    .iter()
                    .any(|&(a, z)| a < s0 && s1 < z);
                if !ok {
                    return false;
                }
            }
            true
        }

        // Merged open slope intervals blocked for every ray of bin b.
        fn coverage(&self, p: &Probe, b: usize) -> Vec<(f32, f32)> {
            let step = TAU / BINS as f32;
            let f0 = -PI + b as f32 * step - 1e-4;
            let f1 = -PI + (b + 1) as f32 * step + 1e-4;
            let lift = p.eye.y - WAVE;
            let cheb = |f: f32| f.cos().abs().max(f.sin().abs());
            let mut cmin = cheb(f0).min(cheb(f1));
            for k in -4..=4 {
                let a = FRAC_PI_4 + k as f32 * FRAC_PI_2;
                if a > f0 && a < f1 {
                    cmin = cmin.min(cheb(a));
                }
            }
            // Rays reaching y = WAVE beyond the sea grid, and all rising rays.
            let mut iv = vec![(f32::NEG_INFINITY, lift * cmin / GRID * 0.999)];
            let (u0, u1) = (Vec2::new(f0.cos(), f0.sin()), Vec2::new(f1.cos(), f1.sin()));
            let xz = Vec2::new(p.eye.x, p.eye.z);
            let mut r0 = RING0;
            while r0 < GRID * std::f32::consts::SQRT_2 {
                let r1 = r0 * RATIO;
                // Scene draws terrain tiles within `cutoff`; every point of
                // the ray before y = WAVE is within hypot(r1, lift).
                if !(r1.hypot(lift) < p.cutoff) {
                    break;
                }
                let n = ((r1 - r0) / (r1 * (f1 - f0)).max(48.)).ceil().clamp(1., 4.) as usize;
                let mut lb = f32::INFINITY;
                for i in 0..n {
                    let ra = r0 + (r1 - r0) * i as f32 / n as f32;
                    let rb = r0 + (r1 - r0) * (i + 1) as f32 / n as f32;
                    let mut lo = (u0 * ra).min(u0 * rb).min(u1 * ra).min(u1 * rb);
                    let mut hi = (u0 * ra).max(u0 * rb).max(u1 * ra).max(u1 * rb);
                    for k in -2..=2 {
                        let a = k as f32 * FRAC_PI_2;
                        if a > f0 && a < f1 {
                            let q = Vec2::new(a.cos(), a.sin()) * rb;
                            lo = lo.min(q);
                            hi = hi.max(q);
                        }
                    }
                    lb = lb.min(self.lowest(xz + lo - 2., xz + hi + 2.));
                    if !(lb > WAVE + 0.5) {
                        break;
                    }
                }
                if lb > WAVE + 0.5 {
                    let a = (p.eye.y - lb) / r1;
                    iv.push((a + a.abs() * 1e-4 + 1e-7, lift / r0 * (1. - 1e-4)));
                }
                r0 = r1;
            }
            iv.sort_by(|x, y| x.0.total_cmp(&y.0));
            let mut out: Vec<(f32, f32)> = Vec::with_capacity(iv.len());
            for (a, z) in iv {
                if !(a < z) {
                    continue;
                }
                match out.last_mut() {
                    Some(last) if a < last.1 => last.1 = last.1.max(z),
                    _ => out.push((a, z)),
                }
            }
            out
        }
    }

    struct Probe {
        d: Vec3,
        dx: Vec3,
        dy: Vec3,
        eye: Vec3,
        cutoff: f32,
        levels: [f32; LEVELS],
        bins: RefCell<Vec<Option<Vec<(f32, f32)>>>>,
    }

    #[cfg(test)]
    mod tests {
        use super::*;
        fn relief(h: f32) -> Relief {
            let heights: &'static [f32] = Box::leak(vec![h; NODES * NODES].into_boxed_slice());
            Relief::new(heights)
        }
        // Camera at the origin of the matrix coordinates (local = 0).
        fn view(_eye: Vec3, pitch: f32) -> Mat4 {
            let fwd = glam::Quat::from_rotation_x(pitch.to_radians()) * Vec3::NEG_Z;
            Mat4::perspective_infinite_reverse_rh(43f32.to_radians(), 1.42, 0.55)
                * Mat4::look_at_rh(Vec3::ZERO, fwd, Vec3::Y)
        }
        #[test]
        fn sky_is_hidden_and_flat_sea_is_not() {
            let low = relief(-20.);
            let eye = Vec3::new(100., 800., 200.);
            assert!(low.hidden(view(eye, 60.), Vec3::ZERO, eye, f32::INFINITY));
            assert!(!low.hidden(view(eye, -12.), Vec3::ZERO, eye, f32::INFINITY));
            assert!(!low.hidden(view(eye, -12.), Vec3::ZERO, eye, f32::NAN));
            assert!(!low.hidden(view(eye, 60.), Vec3::ZERO, Vec3::splat(f32::NAN), 1e9));
        }
        #[test]
        fn plateau_hides_until_eye_or_range_fails() {
            let high = relief(600.);
            let eye = Vec3::new(100., 900., 200.);
            // Lowest ray 40 + 21.5 deg down meets the plateau within 300 m.
            assert!(high.hidden(view(eye, -40.), Vec3::ZERO, eye, f32::INFINITY));
            // Horizon in view: a 600 m plateau blocks every ray before the
            // world edge that could reach the sea grid (slope > 0.0121 vs
            // grid miss below 0.0249). A 100 m plateau leaves slopes
            // 0.025..0.032 reaching sea beyond the edge: keep the pass.
            assert!(high.hidden(view(eye, -12.), Vec3::ZERO, eye, f32::INFINITY));
            let flat = relief(100.);
            assert!(!flat.hidden(view(eye, -12.), Vec3::ZERO, eye, f32::INFINITY));
            assert!(flat.hidden(view(eye, -40.), Vec3::ZERO, eye, f32::INFINITY));
            // Terrain beyond cutoff is not drawn.
            assert!(!high.hidden(view(eye, -40.), Vec3::ZERO, eye, 200.));
            // Eye below the surface, or too close above it.
            let under = Vec3::new(100., 620., 200.);
            assert!(!high.hidden(view(under, -40.), Vec3::ZERO, under, f32::INFINITY));
        }
        #[test]
        fn lowest_is_conservative_and_rejects_outside() {
            let r = relief(50.);
            assert_eq!(r.lowest(Vec2::splat(-SPAN - 1.), Vec2::ZERO), f32::NEG_INFINITY);
            assert_eq!(r.lowest(Vec2::ZERO, Vec2::splat(SPAN)), f32::NEG_INFINITY);
            assert_eq!(r.lowest(Vec2::splat(f32::NAN), Vec2::ZERO), f32::NEG_INFINITY);
            assert!(r.lowest(Vec2::ZERO, Vec2::splat(5000.)) <= 50.);
        }
    }
}
