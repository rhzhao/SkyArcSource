//! 219 · C04 R5 · J05-R4-02 independent CPU model, NOT wired to any package.
//! Order-preserving first-use vertex reorder and its upper-bound locality
//! statistics. Never changes triangle order, index count, parent ranges,
//! primitive numbering or the bytes any triangle reads; it only permutes the
//! vertex array and renames indices. Decision R4/05: model only, no change
//! to a real package.
use crate::world::{Tile, Vertex};
use std::collections::VecDeque;

#[derive(Clone, Debug, Default, PartialEq)]
pub(crate) struct Spans {
    /// Parents whose referenced vertex index range v_max - v_min + 1 <= 65536.
    pub parents_u16: usize,
    pub parents: usize,
    /// Largest referenced span over all parents.
    pub max_span: u32,
}

/// Referenced vertex span per parent.
pub(crate) fn spans(indices: &[u32], tiles: &[Tile]) -> Option<Spans> {
    let mut s = Spans::default();
    for t in tiles {
        let ix = indices.get(t.far.start as usize..t.far.end as usize)?;
        let (lo, hi) = ix
            .iter()
            .fold((u32::MAX, 0), |(a, b), &i| (a.min(i), b.max(i)));
        if ix.is_empty() {
            continue;
        }
        let span = hi - lo + 1;
        s.parents += 1;
        s.parents_u16 += usize::from(span <= 65536);
        s.max_span = s.max_span.max(span);
    }
    Some(s)
}

fn same(a: &Vertex, b: &Vertex) -> bool {
    a.p.map(f32::to_bits) == b.p.map(f32::to_bits)
        && a.n.map(f32::to_bits) == b.n.map(f32::to_bits)
        && a.paint.map(f32::to_bits) == b.paint.map(f32::to_bits)
        && a.part.to_bits() == b.part.to_bits()
}

/// First-use reorder. Vertices never referenced keep their relative order
/// after the referenced ones (so the vertex count is unchanged). Returns
/// None if any index is out of range or the self-check fails: every
/// triangle must read bit-identical vertices in the same corner order.
pub(crate) fn reorder_first_use(
    vertices: &[Vertex],
    indices: &[u32],
) -> Option<(Vec<Vertex>, Vec<u32>)> {
    let mut remap = vec![u32::MAX; vertices.len()];
    let mut order: Vec<u32> = Vec::with_capacity(vertices.len());
    let mut out_ix = Vec::with_capacity(indices.len());
    for &i in indices {
        let slot = remap.get_mut(i as usize)?;
        if *slot == u32::MAX {
            *slot = u32::try_from(order.len()).ok()?;
            order.push(i);
        }
        out_ix.push(*slot);
    }
    for (i, slot) in remap.iter_mut().enumerate() {
        if *slot == u32::MAX {
            *slot = u32::try_from(order.len()).ok()?;
            order.push(i as u32);
        }
    }
    let out_v: Vec<Vertex> = order.iter().map(|&i| vertices[i as usize]).collect();
    // Self-check, corner by corner.
    if out_ix.len() != indices.len() || out_v.len() != vertices.len() {
        return None;
    }
    for (a, b) in indices.iter().zip(&out_ix) {
        if !same(&vertices[*a as usize], &out_v[*b as usize]) {
            return None;
        }
    }
    Some((out_v, out_ix))
}

/// Fully associative LRU over cache lines of `line` bytes holding `lines`
/// entries; vertices of `stride` bytes; counts line fetches (misses) for the
/// index stream in submission order. A model upper bound, not the GPU.
pub(crate) fn lru_misses(indices: &[u32], stride: u64, line: u64, lines: usize) -> u64 {
    let mut q: VecDeque<u64> = VecDeque::with_capacity(lines + 1);
    let mut misses = 0;
    for &i in indices {
        let first = u64::from(i) * stride / line;
        let last = (u64::from(i) * stride + stride - 1) / line;
        for l in first..=last {
            if let Some(pos) = q.iter().position(|&x| x == l) {
                q.remove(pos);
            } else {
                misses += 1;
                if q.len() == lines {
                    q.pop_back();
                }
            }
            q.push_front(l);
        }
    }
    misses
}

#[cfg(test)]
mod tests {
    use super::*;
    use glam::Vec3;

    fn v(x: f32, k: f32) -> Vertex {
        Vertex {
            p: [x, 1., 2.],
            n: [0.6, -0.8, 0.],
            paint: [0.1, 0.2, 0.3, k],
            part: 3.5,
        }
    }
    fn tile(far: std::ops::Range<u32>) -> Tile {
        Tile {
            center: Vec3::ZERO,
            radius: 1.,
            reach: f32::INFINITY,
            id: 0,
            far,
        }
    }

    #[test]
    fn reorder_preserves_every_triangle_and_range() {
        // Faces with private vertices, indices shuffled into two bins as
        // Mesh::cluster does (vertices are not moved).
        let vs: Vec<Vertex> = (0..12).map(|i| v(i as f32, (i % 3) as f32)).collect();
        let ix = vec![6, 7, 8, 0, 1, 2, 9, 10, 11, 3, 4, 5];
        let tiles = vec![tile(0..6), tile(6..12)];
        let (nv, ni) = reorder_first_use(&vs, &ix).unwrap();
        assert_eq!(ni, (0..12).collect::<Vec<u32>>());
        assert_eq!(ni.len(), ix.len());
        for (a, b) in ix.iter().zip(&ni) {
            assert!(same(&vs[*a as usize], &nv[*b as usize]));
        }
        let before = spans(&ix, &tiles).unwrap();
        let after = spans(&ni, &tiles).unwrap();
        assert_eq!(before.max_span, 9);
        assert_eq!(after.max_span, 6);
        assert_eq!(after.parents_u16, 2);
    }

    #[test]
    fn unreferenced_vertices_are_kept_and_bad_indices_refused() {
        let vs: Vec<Vertex> = (0..5).map(|i| v(i as f32, 0.)).collect();
        let (nv, ni) = reorder_first_use(&vs, &[4, 2, 3]).unwrap();
        assert_eq!(nv.len(), 5);
        assert_eq!(ni, vec![0, 1, 2]);
        assert!(same(&nv[3], &vs[0]) && same(&nv[4], &vs[1]));
        assert!(reorder_first_use(&vs, &[0, 1, 9]).is_none());
    }

    #[test]
    fn lru_model_rewards_sequential_streams() {
        let seq: Vec<u32> = (0..3000).collect();
        let mut jump = Vec::new();
        for i in 0..1000u32 {
            jump.extend([i, 100_000 + i, 200_000 + i]);
        }
        let a = lru_misses(&seq, 24, 128, 64);
        let b = lru_misses(&jump, 24, 128, 64);
        assert!(a < b, "{a} {b}");
        assert_eq!(a, (3000 * 24 + 127) / 128);
    }
}
