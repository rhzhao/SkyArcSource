//! Classify actual isolated windows of the live mixed page. No retained table
//! or stale vertex identities. A quarter material tag marks ordinary glazing.
//! The raw tag is needed by several CPU tools: do not alter their input.
use crate::world::{Mesh, Vertex};
use std::collections::HashMap;

type Point = [f32; 3];
type Cell = [i32; 3];
const WIDTH: f32 = 8.;
const BUDGET: usize = 1_500_000;
const HALO: f32 = 3.5; // 7 x 7 m envelope around an individual pane
const GAP: f32 = 0.62;
const DEPTH: f32 = 1.0;
const ROW_LIMIT: f32 = 0.65;

fn sub(a: Point, b: Point) -> Point {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}
fn dot(a: Point, b: Point) -> f32 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
fn cell(x: Point) -> Cell {
    x.map(|v| (v / WIDTH).floor() as i32)
}
fn range(p: &[Point; 3]) -> (Cell, Cell) {
    let lo = std::array::from_fn(|i| p[0][i].min(p[1][i]).min(p[2][i]));
    let hi = std::array::from_fn(|i| p[0][i].max(p[1][i]).max(p[2][i]));
    (cell(lo), cell(hi))
}
fn cells(lo: Cell, hi: Cell) -> impl Iterator<Item = Cell> {
    (lo[0]..=hi[0]).flat_map(move |x| {
        (lo[1]..=hi[1]).flat_map(move |y| (lo[2]..=hi[2]).map(move |z| [x, y, z]))
    })
}
// Include the procedural facade families as blockers in the same bins.
// panel() still accepts only original, quarter-tag 32/37 rectangles.
fn glass(v: &Vertex) -> bool {
    // A2 encodes its profile key above the fractional material. Mirror the
    // vertex decoder for blockers only. Never rewrite the tagged material.
    let mut tag = v.paint[3];
    if tag < -8192. {
        let code = -8192. - tag;
        tag = code - 64. * (code / 64.).floor();
    }
    v.part == 3.5 && matches!(tag.round() as i32,1..=5|32|37|49|54..=59|63)
}

#[derive(Clone, Copy)]
struct Pane {
    ids: [u32; 4],
    center: Point,
    t: Point,
    normal: Point,
    half_w: f32,
    half_h: f32,
    tag: f32,
}

// Candidate only for a private a,b,c + a,c,d front-facing rectangle. Reject
// shared indices, other diagonals, skew, non-vertical and ambiguous grouping.
fn panel(ids: &[u32], verts: &[Vertex], refs: &[u8]) -> Option<Pane> {
    let [a, b, c, x, y, d]: [u32; 6] = ids.try_into().ok()?;
    if a != x || c != y || a == c || b == d {
        return None;
    }
    let ids = [a, b, c, d];
    if ids.map(|j| refs[j as usize]) != [2, 1, 2, 1] {
        return None;
    }
    let tag = verts[a as usize].paint[3];
    if !matches!(tag, 32.25 | 37.25)
        || ids.iter().any(|&j| {
            let v = &verts[j as usize];
            v.part != 3.5 || v.paint != verts[a as usize].paint || v.n != [0.6, -0.8, 0.]
        })
    {
        return None;
    }
    let [a, b, c, d] = ids.map(|j| verts[j as usize].p);
    let e = sub(b, a);
    let h = sub(d, a);
    let w = e[0].hypot(e[2]);
    let height = h[1].abs();
    if !(0.48..=3.20).contains(&w)
        || !(0.55..=2.5).contains(&height)
        || height * w > 5.5
        || height > w * 3.
        || w > height * 3.
        || e[1].abs() > 0.025
        || h[0].hypot(h[2]) > 0.01
        || sub(sub(c, b), h).iter().any(|v| v.abs() > 0.015)
    {
        return None;
    }
    let t = [e[0] / w, 0., e[2] / w];
    let center = std::array::from_fn(|i| (a[i] + b[i] + c[i] + d[i]) * 0.25);
    Some(Pane {
        ids,
        center,
        t,
        normal: [-t[2], 0., t[0]],
        half_w: w * 0.5,
        half_h: height * 0.5,
        tag,
    })
}

fn extent(x: [f32; 3]) -> [f32; 2] {
    [x[0].min(x[1]).min(x[2]), x[0].max(x[1]).max(x[2])]
}
fn overlap([lo, hi]: [f32; 2], r: f32) -> f32 {
    (hi.min(r) - lo.max(-r)).max(0.)
}

// Projected ranges of a column. A pane is usually two triangles covering
// the same vertical extent. Counting both would falsely reject most isolated
// storeys. Keep a small exact interval union, declining ambiguous busy cells.
struct Column {
    spans: [[f32; 2]; 8],
    count: usize,
}
impl Column {
    fn new(half_h: f32) -> Self {
        let mut spans = [[0.; 2]; 8];
        spans[0] = [-half_h, half_h];
        Self { spans, count: 1 }
    }
    fn include(&mut self, [a, b]: [f32; 2]) -> Option<()> {
        let (mut lo, mut hi) = (a.max(-HALO), b.min(HALO));
        if hi <= lo {
            return Some(());
        }
        let mut i = 0;
        while i < self.count {
            let [start, end] = self.spans[i];
            if lo > end || hi < start {
                i += 1;
                continue;
            }
            lo = lo.min(start);
            hi = hi.max(end);
            self.count -= 1;
            self.spans[i] = self.spans[self.count];
        }
        *self.spans.get_mut(self.count)? = [lo, hi];
        self.count += 1;
        let covered = self.spans[..self.count]
            .iter()
            .map(|r| r[1] - r[0])
            .sum::<f32>();
        (covered <= 2. * HALO * ROW_LIMIT).then_some(())
    }
}

// Conservative projected AABBs. Deliberately count both triangles of a nearby
// rectangle, overestimating fill. Test every glass patch on the mixed page,
// not just quarter-tag candidates or visible surfaces.
fn isolated(
    p: Pane,
    own: usize,
    bins: &HashMap<Cell, Vec<usize>>,
    tris: &[[Point; 3]],
    seen: &mut [usize],
) -> Option<f32> {
    let low = cell(p.center.map(|v| v - HALO - DEPTH));
    let high = cell(p.center.map(|v| v + HALO + DEPTH));
    let area = 4. * p.half_w * p.half_h;
    let mut total = area;
    let mut row = 2. * p.half_w;
    let mut column = Column::new(p.half_h);
    for k in cells(low, high) {
        let Some(group) = bins.get(&k) else { continue };
        for &idx in group {
            if idx == own || idx == own + 1 || seen[idx] == own {
                continue;
            }
            seen[idx] = own;
            let q = tris[idx].map(|v| sub(v, p.center));
            let depth = extent(q.map(|v| dot(v, p.normal)));
            if depth[1] < -DEPTH || depth[0] > DEPTH {
                continue;
            }
            let u = extent(q.map(|v| dot(v, p.t)));
            let y = extent(q.map(|v| v[1]));
            if u[0] <= p.half_w + GAP
                && u[1] >= -p.half_w - GAP
                && y[0] <= p.half_h + GAP
                && y[1] >= -p.half_h - GAP
            {
                return None;
            }
            // Retain single-row ribbon windows even when the two-dimensional
            // density is low. Conservatively count intersecting triangles twice.
            if overlap(y, p.half_h) >= p.half_h {
                row += overlap(u, HALO);
                if row > 2. * HALO * ROW_LIMIT {
                    return None;
                }
            }
            // A tall stripe has the same continuity risk as a ribbon.
            if overlap(u, p.half_w) > 0. {
                column.include(y)?;
            }
            total += overlap(u, HALO) * overlap(y, HALO);
            if total > 4. * HALO * HALO * 0.48 {
                return None;
            }
        }
    }
    Some(total / (4. * HALO * HALO))
}

#[derive(Default)]
pub(super) struct Plan {
    pub(super) stamps: Vec<([u32; 4], f32)>,
    pub(super) candidates: usize,
    pub(super) clear: usize,
}

pub(super) fn plan(m: &Mesh) -> Option<Plan> {
    if !m.indices.len().is_multiple_of(3) || m.vertices.is_empty() {
        return None;
    }
    let mut refs = vec![0u8; m.vertices.len()];
    let mut tris = Vec::new();
    let mut offsets = Vec::new();
    let mut bins: HashMap<Cell, Vec<usize>> = HashMap::new();
    let mut budget = BUDGET;
    for (tri, s) in m.indices.chunks_exact(3).enumerate() {
        let ids = [s[0] as usize, s[1] as usize, s[2] as usize];
        for j in ids {
            let r = refs.get_mut(j)?;
            *r = r.saturating_add(1);
        }
        let first = &m.vertices[ids[0]];
        if first.part != 3.5 {
            continue;
        }
        // Interpolating distinct material numbers can synthesize the
        // reserved code without a stamped vertex. Reject such triangles
        // even when neither endpoint itself is a glazing material.
        // Verified A2 boxes are homogeneous per triangle. An A2-style negative
        // value shared with a wall would violate that contract, so reject the
        // whole plan before a vertex can be written. Do not ignore the range.
        let tag = first.paint[3];
        let b = m.vertices[ids[1]].paint[3];
        let c = m.vertices[ids[2]].paint[3];
        if b != tag || c != tag {
            let lo = tag.min(b).min(c);
            let hi = tag.max(b).max(c);
            if !tag.is_finite()
                || !b.is_finite()
                || !c.is_finite()
                || (lo <= 32.39 && hi >= 32.26)
                || (lo <= 37.39 && hi >= 37.26)
                || ids.iter().any(|&j| glass(&m.vertices[j]))
            {
                return None;
            }
        }
        if !glass(first) {
            continue;
        }
        if ids.iter().any(|&j| {
            let v = &m.vertices[j];
            let w = v.paint[3];
            !glass(v) || (matches!(w.round(), 32. | 37.) && w - w.round() > 0.26)
        }) {
            return None;
        }
        let pos = ids.map(|j| m.vertices[j].p);
        if pos
            .iter()
            .flatten()
            .any(|v| !v.is_finite() || v.abs() > 100_000.)
        {
            return None;
        }
        let (lo, hi) = range(&pos);
        let count = (0..3).try_fold(1usize, |n, i| n.checked_mul((hi[i] - lo[i] + 1) as usize))?;
        budget = budget.checked_sub(count)?;
        for k in cells(lo, hi) {
            bins.entry(k).or_default().push(tris.len());
        }
        tris.push(pos);
        offsets.push(3 * tri);
    }
    let mut seen = vec![usize::MAX; tris.len()];
    let mut result = Plan::default();
    for (i, pair) in offsets.windows(2).enumerate() {
        let off = pair[0];
        if pair[1] != off + 3 {
            continue;
        }
        let Some(p) = panel(&m.indices[off..off + 6], &m.vertices, &refs) else {
            continue;
        };
        result.candidates += 1;
        let Some(fill) = isolated(p, i, &bins, &tris, &mut seen) else {
            continue;
        };
        // Encode an upward area bin of 0.125 m² and fill bin of 1/16.
        // The tag stays >0.125 and <0.5 from its integer, preserving round()
        // and the night ordinary-window predicate without vertex code edits.
        let area = (32. * p.half_w * p.half_h).ceil();
        let code = (fill * 16.).ceil() * 64. + area;
        result.stamps.push((p.ids, p.tag + code / 4096.));
        result.clear += usize::from(p.tag == 32.25);
    }
    Some(result)
}

#[cfg(test)]
mod tests {
    use super::*;
    fn rect(m: &mut Mesh, origin: [f32; 3], size: [f32; 2], tag: f32) {
        let [x, y, z] = origin;
        let [w, h] = size;
        let start = m.vertices.len() as u32;
        for p in [[x, y, z], [x + w, y, z], [x + w, y + h, z], [x, y + h, z]] {
            m.vertices.push(Vertex {
                p,
                n: [0.6, -0.8, 0.],
                paint: [0.1, 0.1, 0.1, tag],
                part: 3.5,
            });
        }
        m.indices.extend([0, 1, 2, 0, 2, 3].map(|j| j + start));
    }
    fn solo() -> Mesh {
        let mut m = Mesh::default();
        rect(&mut m, [0., 0., 0.], [1.6, 1.5], 37.25);
        m
    }
    #[test]
    fn f1_area_and_stable_material() {
        let mut m = solo();
        rect(&mut m, [7., 0., 0.], [2., 2.], 32.25);
        let mut scene = super::super::stamp(super::super::PENDING.into(), &mut m);
        assert_eq!(scene, super::super::ENABLED);
        for (i, v) in m.vertices.iter().enumerate() {
            let w = v.paint[3];
            let tag = w.round();
            assert_eq!(tag, if i < 4 { 37. } else { 32. });
            assert!((0.26..0.4).contains(&(w - tag)));
            let code = ((w - tag - 0.25) * 4096.) as i32;
            let area = (code % 64) as f32 / 8.;
            let fill = (code / 64) as f32 / 16.;
            let actual = if i < 4 { 2.4 } else { 4. };
            assert!((actual..actual + 0.125).contains(&area));
            assert!(fill >= actual / 49. && fill <= 0.5);
            assert_eq!(&v.paint[..3], &[0.1, 0.1, 0.1]);
        }
        assert!(plan(&m).is_none(), "never decode stale labels twice");
        let mut m = solo();
        let queued = format!("const F1_CAN_PANES:bool=true;{}", super::super::PENDING);
        scene = super::super::prepare(queued.clone().into(), &mut m, true);
        assert_eq!(scene, queued);
        assert_eq!(m.vertices[0].paint[3], 37.25);
    }
    #[test]
    fn f1_adjacent_glass_and_mullions() {
        for tag in [
            1., 2.25, 3., 4., 5.25, 32., 32.25, 37., 37.25, 49., 54., 55., 56., 57., 58., 59., 63.,
        ] {
            for at in [
                [1.61, 0., 0.],
                [-1.9, 0., 0.],
                [0., 1.92, 0.4],
                [1.99, 1.9, -0.4],
            ] {
                let mut m = solo();
                rect(&mut m, at, [1.6, 1.5], tag);
                assert!(plan(&m).unwrap().stamps.is_empty(), "{at:?} {tag}");
            }
        }
        let mut m = solo();
        // A large surface at a gap > GAP still saturates local density.
        rect(&mut m, [-3., 2.15, 0.], [8., 4.], 32.);
        assert!(plan(&m).unwrap().stamps.is_empty());
        let mut m = solo();
        rect(&mut m, [0., 0., 3.], [1.6, 1.5], 37.25);
        assert_eq!(plan(&m).unwrap().stamps.len(), 2);
    }
    #[test]
    fn f1_column_union_single_turn() {
        let mut c = Column::new(0.7);
        for _ in 0..10 {
            c.include([2.25, 4.]).unwrap();
            c.include([-4., -2.25]).unwrap();
        }
        assert_eq!(c.count, 3);
        assert!(c.include([-4., 4.]).is_none());
    }
    #[test]
    fn f1_vertical_ribbon_and_procedural_facades() {
        let mut m = Mesh::default();
        for level in -1..=1 {
            rect(&mut m, [0., 2.97 * level as f32, 0.], [2.38, 2.22], 37.25);
        }
        let plan0 = plan(&m).unwrap();
        assert_eq!(plan0.candidates, 3);
        assert!(!plan0.stamps.iter().any(|(ids, _)| ids[0] == 4));
        for wall in [2.25, 5.25, 54., 58.] {
            let mut m = solo();
            rect(&mut m, [1.8, 0., 0.8], [9., 6.], wall);
            let p = plan(&m).unwrap();
            assert_eq!(p.candidates, 1);
            assert!(p.stamps.is_empty());
            for v in &mut m.vertices[4..] {
                v.p[2] = 1.2;
            }
            assert_eq!(plan(&m).unwrap().stamps.len(), 1);
        }
    }
    #[test]
    fn f1_recessed_ribbon_and_a2_boundary() {
        for z in [-0.5, 0.5] {
            let mut m = solo();
            rect(&mut m, [1.61, -1., z], [10., 10.], 32.);
            assert!(plan(&m).unwrap().stamps.is_empty());
        }
        for gap in [0.50, 0.72, 1.0] {
            let mut m = Mesh::default();
            for col in -3..=3 {
                rect(&mut m, [(3. + gap) * col as f32, 0., 0.], [3., 1.8], 37.25);
            }
            let accepted = plan(&m).unwrap();
            assert!(accepted.stamps.is_empty(), "{gap} m gap");
        }
        let mut m = solo();
        rect(&mut m, [2., 0., 0.], [1., 1.], -8257.25);
        assert!(plan(&m).unwrap().stamps.is_empty());
        assert_eq!(m.vertices[4].paint[3], -8257.25);
        m.vertices[6].paint[3] = 39.;
        assert!(plan(&m).is_none());
        assert_eq!(m.vertices[0].paint[3], 37.25);
    }
    #[test]
    fn f1_protect_unknown_shape_stale_state_and_shared_vertices() {
        for dims in [[4., 1.], [1., 4.], [3., 2.], [0.49, 2.], [16., 16.]] {
            let mut m = Mesh::default();
            rect(&mut m, [0., 0., 0.], dims, 37.25);
            assert!(plan(&m).unwrap().stamps.is_empty());
        }
        let mut m = solo();
        m.indices.extend([0, 1, 2]);
        assert!(plan(&m).unwrap().stamps.is_empty());
        let mut m = solo();
        m.vertices[1].p[1] = 0.5;
        assert!(plan(&m).unwrap().stamps.is_empty());
        let mut m = solo();
        m.indices[3] = 97;
        assert!(plan(&m).is_none());
        let mut m = solo();
        m.vertices[2].p[2] = f32::NAN;
        assert!(plan(&m).is_none());
        let mut m = solo();
        rect(&mut m, [20., 0., 0.], [1.6, 1.5], 31.);
        m.vertices[6].paint[3] = 33.;
        assert!(plan(&m).is_none(), "a gradient cannot impersonate a stamp");
        let mut m = solo();
        rect(&mut m, [20., 0., 0.], [1.6, 1.5], 37.375);
        assert!(plan(&m).is_none());
        assert_eq!(m.vertices[0].paint[3], 37.25);
    }
}
