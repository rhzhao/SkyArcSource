//! A protected corner is reused by at most one later face. Remove its
//! lookup immediately on a hit. The previous face is then its only earlier
//! incidence, so no global edge dictionary is required.
use super::Row;
type Point = [f32; 3];
pub(super) type Face = [Point; 4];

#[inline(always)]
fn point(r: &Row) -> Point {
    [0, 1, 2].map(|k| f32::from_bits(r[k]))
}
pub(super) fn points(rows: &[Row]) -> Face {
    [0, 1, 2, 3].map(|i| point(&rows[i.min(rows.len() - 1)]))
}

pub(super) struct History([[u32; 4]; 128]);
impl History {
    pub(super) fn new() -> Self {
        Self([[u32::MAX; 4]; 128])
    }
    pub(super) fn note(&mut self, start: u32, ids: [u32; 4]) {
        self.0[(start & 127) as usize] = ids;
    }
    #[inline]
    pub(super) fn allows(
        &self,
        start: u32,
        id: u32,
        rows: &[Row],
        ids: &[u32; 4],
        pos: Face,
        n: usize,
        j: usize,
    ) -> bool {
        if j == 0 {
            return true;
        }
        // Birth is at most 64 source slots ago. No other start in the
        // live interval has overwritten this 128-entry ring.
        let prev = self.0[(start & 127) as usize];
        let old_n = if prev[3] == u32::MAX { 3 } else { 4 };
        let Some(b) = prev[..old_n].iter().position(|&p| p == id) else {
            return false;
        };
        for i in 0..j {
            if (i, j) == (1, 3) {
                continue;
            }
            let Some(a) = prev[..old_n].iter().position(|&p| p == ids[i]) else {
                continue;
            };
            let (l, h) = (a.min(b), a.max(b));
            if (l, h) == (1, 3) {
                continue;
            }
            // A diagonal belongs to two triangles. A third incident
            // triangle would overlap or fold against at least one of them.
            if (n == 4 && (i, j) == (0, 2)) || (old_n == 4 && (l, h) == (0, 2)) {
                return false;
            }
            let old = point(&rows[prev[third(l, h)] as usize]);
            let new = pos[third(i, j)];
            if !across(pos[i], pos[j], old, new) {
                return false;
            }
        }
        true
    }
}
#[inline(always)]
fn third(lo: usize, hi: usize) -> usize {
    if hi == 3 {
        5 - lo - hi
    } else {
        3 - lo - hi
    }
}
#[inline]
fn normal(a: Point, b: Point, c: Point) -> Option<[f64; 3]> {
    let delta = |p: Point, q: Point| [0, 1, 2].map(|i| p[i] as f64 - q[i] as f64);
    let len2 = |v: [f64; 3]| v[0] * v[0] + v[1] * v[1] + v[2] * v[2];
    let (u, v) = (delta(b, a), delta(c, a));
    let longest2 = len2(u).max(len2(v)).max(len2(delta(c, b)));
    let w = [
        u[1] * v[2] - u[2] * v[1],
        u[2] * v[0] - u[0] * v[2],
        u[0] * v[1] - u[1] * v[0],
    ];
    let area2 = len2(w);
    if !area2.is_finite() || area2 <= 1e-12 * longest2 * longest2 {
        return None;
    }
    let max_coord = a
        .into_iter()
        .chain(b)
        .chain(c)
        .fold(0f32, |m, x| m.max(x.abs()));
    // Use the finite predecessor at the largest representable coordinate.
    let ulp = if max_coord == f32::MAX {
        max_coord as f64 - f32::from_bits(max_coord.to_bits() - 1) as f64
    } else {
        f32::from_bits(max_coord.to_bits() + 1) as f64 - max_coord as f64
    };
    if area2 <= 256. * ulp * ulp * longest2 {
        return None;
    }
    let inv = 1. / area2.sqrt();
    Some(w.map(|x| x * inv))
}
pub(super) fn across(a: Point, b: Point, c: Point, d: Point) -> bool {
    let (Some(n), Some(m)) = (normal(a, b, c), normal(a, b, d)) else {
        return false;
    };
    n[0] * m[0] + n[1] * m[1] + n[2] * m[2] < -0.999991
}
