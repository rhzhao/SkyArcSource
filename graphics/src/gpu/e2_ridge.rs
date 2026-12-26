// A conservative lower bound on opaque terrain over a ray cone footprint.
// Each level stores a 2^level square starting at every valid 32 m cell,
// with inward rounding toward lower ground. Four overlapping squares
// cover a rectangle; extending its shorter axis can only lower the bound.
const FLOOR_LEVELS: usize = 5;
struct Ridge {
    levels: Vec<Vec<i16>>,
}
impl Ridge {
    fn build(low: Vec<i16>) -> Self {
        let mut levels = Vec::with_capacity(FLOOR_LEVELS);
        levels.push(low);
        for k in 1..FLOOR_LEVELS {
            let prev = &levels[k - 1];
            let mut next = vec![i16::MIN; S * S];
            let step = 1usize << (k - 1);
            for j in 0..=S - 2 * step {
                for i in 0..=S - 2 * step {
                    let a = j * S + i;
                    let b = a + step * S;
                    next[a] = prev[a].min(prev[a + step]).min(prev[b]).min(prev[b + step]);
                }
            }
            levels.push(next);
        }
        Self { levels }
    }
    fn floor(&self, a: Vec2, b: Vec2) -> Option<i16> {
        if !(a.min_element() > -HALF + 1. && b.max_element() < HALF - 1.)
            || !a.is_finite()
            || !b.is_finite()
            || a.cmpgt(b).any()
        {
            return None;
        }
        let lo = ((a + HALF) / CELL).as_uvec2();
        let hi = ((b + HALF) / CELL).as_uvec2();
        let n = (hi - lo).max_element() + 1;
        let k = n.ilog2();
        let k = if (1 << k) == n {
            k.saturating_sub(1)
        } else {
            k
        };
        let v = self.levels.get(k as usize)?;
        let side = 1usize << k;
        let corners = |a: u32, b: u32| {
            let x = (a as usize).min(S - side);
            [x, (b as usize + 1).saturating_sub(side).max(x)]
        };
        let [x, z] = corners(lo.x, hi.x);
        let [u, w] = corners(lo.y, hi.y);
        Some(
            v[u * S + x]
                .min(v[u * S + z])
                .min(v[w * S + x])
                .min(v[w * S + z]),
        )
    }
    // t never reaches even the closest intersection with the tallest crest.
    // At a fence plane, prove the entire cone is already below opaque ground.
    // The eye must first pass Banks::above(), outside the near clipping slab.
    // Neither a horizon crossing nor a missed fence is itself a rejection.
    fn hides(&self, eye: Vec3, dir: Vec3, delta: Vec3, near: f32) -> bool {
        let max_t = near.min(7600.) * 0.99;
        if max_t < 24. || !max_t.is_finite() {
            return false;
        }
        let e = Vec2::new(eye.x, eye.z);
        let d = Vec2::new(dir.x, dir.z);
        let spread = Vec2::new(delta.x, delta.z);
        for f in [1., 0.78, 0.55, 0.33, 0.16] {
            let t = max_t * f;
            let y = eye.y + (dir.y + delta.y) * t;
            let center = e + d * t;
            let pad = spread * t + 4.;
            if let Some(h) = self.floor(center - pad, center + pad) {
                if h as f32 > y.max(WAVE) + 2. {
                    return true;
                }
            }
        }
        false
    }
}
