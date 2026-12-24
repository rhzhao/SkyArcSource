//! Conservative side-plane culling inside the already visible runs of a
//! pure facade district page (every vertex part 3.5, as `Geometry::district`
//! selects). Part 3.5 has no vertex displacement in `place`, and its
//! positions are stored as exact f32, so a world box of the source vertices
//! plus a small margin bounds what the rasteriser receives.
//!
//! Parent visibility, range, mirror grouping, pipelines, triangle order and
//! LOD remain with the caller. This only removes whole ~512 triangle blocks
//! of one scenery tile that lie entirely outside one of the four side planes,
//! and leaves every index it does not cover untouched. Any doubt about the
//! input (non-facade page, malformed or overlapping ranges, non-finite data)
//! disables culling for the whole page.
use glam::{Vec3, Vec4};
use std::ops::Range;

const BLOCK: u32 = 512 * 3;
const MARGIN: f32 = 0.25;

struct Block {
    ix: Range<u32>,
    lo: Vec3,
    hi: Vec3,
}

pub(super) struct Frustum {
    /// Sorted by start, disjoint. Empty means draw every run unchanged.
    blocks: Vec<Block>,
}

impl Frustum {
    /// Must be called on the mesh before `Geometry::district` consumes it.
    pub fn new(m: &crate::world::Mesh) -> Self {
        Self {
            blocks: Self::build(m).unwrap_or_default(),
        }
    }

    fn build(m: &crate::world::Mesh) -> Option<Vec<Block>> {
        if !crate::world::survey::FacadeVertex::supports(m) {
            return None;
        }
        let mut blocks = Vec::new();
        for t in &m.scenery {
            let far = t.far.clone();
            if far.start > far.end
                || far.start % 3 != 0
                || far.end % 3 != 0
                || far.end as usize > m.indices.len()
            {
                return None;
            }
            let mut start = far.start;
            while start < far.end {
                let end = (start + BLOCK).min(far.end);
                let mut lo = Vec3::splat(f32::INFINITY);
                let mut hi = Vec3::splat(f32::NEG_INFINITY);
                for &i in &m.indices[start as usize..end as usize] {
                    let v = m.vertices.get(i as usize)?;
                    if v.part != 3.5 {
                        return None;
                    }
                    let p = Vec3::from_array(v.p);
                    if !p.is_finite() {
                        return None;
                    }
                    lo = lo.min(p);
                    hi = hi.max(p);
                }
                blocks.push(Block {
                    ix: start..end,
                    lo: lo - MARGIN,
                    hi: hi + MARGIN,
                });
                start = end;
            }
        }
        blocks.sort_by_key(|b| b.ix.start);
        if blocks.windows(2).any(|w| w[0].ix.end > w[1].ix.start) {
            return None;
        }
        Some(blocks)
    }

    /// `ix` is one merged run of visible tiles whose ends lie on tile
    /// boundaries. `sides` are the normalised planes of the matrix applied to
    /// `world - origin`. Emits non-empty, ascending, merged sub-ranges.
    pub fn runs(
        &self,
        ix: Range<u32>,
        origin: Vec3,
        sides: &[Vec4; 4],
        mut draw: impl FnMut(Range<u32>),
    ) {
        if ix.is_empty() {
            return;
        }
        let reliable = origin.is_finite() && sides.iter().all(|s| s.is_finite());
        if self.blocks.is_empty() || !reliable {
            draw(ix);
            return;
        }
        let mut run: Range<u32> = ix.start..ix.start;
        let first = self.blocks.partition_point(|b| b.ix.end <= ix.start);
        for b in &self.blocks[first..] {
            if b.ix.start >= ix.end {
                break;
            }
            // A partly covered block is still bounded by the block's box.
            let piece = b.ix.start.max(ix.start)..b.ix.end.min(ix.end);
            if Self::inside(b, origin, sides) {
                run.end = piece.end;
            } else {
                // Keep the uncovered gap before this block.
                run.end = piece.start;
                if !run.is_empty() {
                    draw(run);
                }
                run = piece.end..piece.end;
            }
        }
        run.end = ix.end;
        if !run.is_empty() {
            draw(run);
        }
    }

    fn inside(b: &Block, origin: Vec3, sides: &[Vec4; 4]) -> bool {
        let lo = b.lo - origin;
        let hi = b.hi - origin;
        sides.iter().all(|s| {
            let n = s.truncate();
            let far = Vec3::select(n.cmpge(Vec3::ZERO), hi, lo);
            n.dot(far) + s.w >= 0.
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::world::{Mesh, Tile, Vertex};

    fn vertex(p: Vec3) -> Vertex {
        Vertex {
            p: p.to_array(),
            n: [0., 1., 0.],
            paint: [0., 0., 0., 1.],
            part: 3.5,
        }
    }
    fn tile(far: Range<u32>) -> Tile {
        Tile {
            center: Vec3::ZERO,
            radius: 1.,
            reach: 1.,
            id: 0,
            far,
        }
    }
    /// `count` triangles per x position, one triangle per unit along x.
    fn strip(xs: &[(f32, u32)]) -> (Mesh, Vec<Range<u32>>) {
        let mut m = Mesh::default();
        let mut tiles = Vec::new();
        for &(x0, count) in xs {
            let start = m.indices.len() as u32;
            for k in 0..count {
                let x = x0 + k as f32 * 0.01;
                let b = m.vertices.len() as u32;
                for p in [Vec3::new(x, 0., 0.), Vec3::new(x, 1., 0.), Vec3::new(x, 0., 1.)] {
                    m.vertices.push(vertex(p));
                }
                m.indices.extend([b, b + 1, b + 2]);
            }
            tiles.push(start..m.indices.len() as u32);
        }
        m.scenery = tiles.iter().cloned().map(tile).collect();
        (m, tiles)
    }
    /// Keep x >= cut and nothing else (other three planes always pass).
    fn half(cut: f32) -> [Vec4; 4] {
        let open = Vec4::new(0., 0., 0., 1e9);
        [Vec4::new(1., 0., 0., -cut), open, open, open]
    }
    fn collect(f: &Frustum, ix: Range<u32>, origin: Vec3, sides: &[Vec4; 4]) -> Vec<Range<u32>> {
        let mut out = Vec::new();
        f.runs(ix, origin, sides, |r| out.push(r));
        out
    }

    #[test]
    fn all_visible_merges_into_the_parent_run() {
        let (m, t) = strip(&[(0., 1200), (100., 700)]);
        let f = Frustum::new(&m);
        assert_eq!(f.blocks.len(), 3 + 2);
        let ix = t[0].start..t[1].end;
        assert_eq!(collect(&f, ix.clone(), Vec3::ZERO, &half(-1e6)), vec![ix]);
    }

    #[test]
    fn culled_blocks_split_and_gaps_survive() {
        // Tile 0 at x≈0 (culled), uncovered gap indices, tile 1 at x≈100.
        let (mut m, mut t) = strip(&[(0., 600), (100., 600)]);
        let gap = m.indices.len() as u32;
        m.indices.extend([0, 1, 2, 0, 1, 2]);
        let (extra, _) = strip(&[(200., 10)]);
        let base = m.vertices.len() as u32;
        let s = m.indices.len() as u32;
        m.vertices.extend(extra.vertices);
        m.indices.extend(extra.indices.iter().map(|i| i + base));
        t.push(s..m.indices.len() as u32);
        m.scenery.push(tile(t[2].clone()));
        let f = Frustum::new(&m);
        let ix = 0..m.indices.len() as u32;
        let out = collect(&f, ix.clone(), Vec3::ZERO, &half(50.));
        assert_eq!(out, vec![t[1].start..ix.end]);
        // Cull tile 1 only: the gap between tiles 1 and 2 stays drawn.
        let mid = [Vec4::new(-1., 0., 0., 50.), half(0.)[1], half(0.)[1], half(0.)[1]];
        let out = collect(&f, ix.clone(), Vec3::ZERO, &mid);
        assert_eq!(out, vec![0..t[0].end, gap..t[2].start]);
    }

    #[test]
    fn origin_is_relative_and_margin_is_conservative() {
        let (m, t) = strip(&[(1000., 10)]);
        let f = Frustum::new(&m);
        let origin = Vec3::new(1000., 0., 0.);
        // Box max x is 1000.09 + 0.25: keep at cut 0.3, drop at 0.4.
        assert_eq!(collect(&f, t[0].clone(), origin, &half(0.3)), vec![t[0].clone()]);
        assert!(collect(&f, t[0].clone(), origin, &half(0.4)).is_empty());
    }

    #[test]
    fn never_drops_a_triangle_with_a_vertex_inside() {
        let mut seed = 0x2545_f491_u32;
        let mut rnd = || {
            seed ^= seed << 13;
            seed ^= seed >> 17;
            seed ^= seed << 5;
            seed as f32 / u32::MAX as f32
        };
        let mut m = Mesh::default();
        let mut start = 0;
        for _ in 0..6 {
            let c = Vec3::new(rnd(), rnd(), rnd()) * 400. - 200.;
            for _ in 0..900 {
                let b = m.vertices.len() as u32;
                for _ in 0..3 {
                    let p = c + Vec3::new(rnd(), rnd(), rnd()) * 40.;
                    m.vertices.push(vertex(p));
                }
                m.indices.extend([b, b + 1, b + 2]);
            }
            let end = m.indices.len() as u32;
            m.scenery.push(tile(start..end));
            start = end;
        }
        let f = Frustum::new(&m);
        for _ in 0..200 {
            let origin = Vec3::new(rnd(), rnd(), rnd()) * 100.;
            let sides = [0; 4].map(|_| {
                let n = (Vec3::new(rnd(), rnd(), rnd()) * 2. - 1.).normalize_or(Vec3::X);
                n.extend(rnd() * 100. - 50.)
            });
            let out = collect(&f, 0..start, origin, &sides);
            assert!(out.windows(2).all(|w| w[0].end < w[1].start));
            let drawn = |i: u32| out.iter().any(|r| r.contains(&i));
            for (k, tri) in m.indices.chunks_exact(3).enumerate() {
                let seen = tri.iter().any(|&i| {
                    let p = Vec3::from_array(m.vertices[i as usize].p) - origin;
                    sides.iter().all(|s| s.truncate().dot(p) + s.w >= 0.)
                });
                if seen {
                    assert!(drawn(k as u32 * 3));
                }
            }
        }
    }

    #[test]
    fn unreliable_input_draws_everything() {
        let (mut m, t) = strip(&[(0., 600)]);
        let ix = t[0].clone();
        let mut bad = m.vertices.clone();
        bad[0].part = 3.0;
        std::mem::swap(&mut m.vertices, &mut bad);
        assert_eq!(collect(&Frustum::new(&m), ix.clone(), Vec3::ZERO, &half(50.)), vec![ix.clone()]);
        std::mem::swap(&mut m.vertices, &mut bad);
        m.scenery.push(tile(3..6));
        assert_eq!(collect(&Frustum::new(&m), ix.clone(), Vec3::ZERO, &half(50.)), vec![ix.clone()]);
        m.scenery.pop();
        let f = Frustum::new(&m);
        let mut nan = half(50.);
        nan[2].x = f32::NAN;
        assert_eq!(collect(&f, ix.clone(), Vec3::ZERO, &nan), vec![ix.clone()]);
        assert!(collect(&f, 0..0, Vec3::ZERO, &half(50.)).is_empty());
    }
}
