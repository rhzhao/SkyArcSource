//! Immutable facade-page proof. No screen-space, visibility or lighting cache.
//! Installed under apple::geometry only if C03 chooses the JF1-01 package.
use crate::world::{Tile, Vertex};
use std::ops::Range;

pub(super) struct Page {
    // Ranges identify exactly what was proved, not merely how many tiles.
    ranges: Box<[Range<u32>]>,
    core: Box<[bool]>,
}

fn opaque(v: &Vertex) -> Option<u8> {
    // A strict subset of FacadeVertex::supports. Do not rely on lossy float
    // casts. In particular a fractional mixed-page tag must never pass.
    let k = v.paint[3] as u8;
    if v.part != 3.5
        || v.n != [0.6, -0.8, 0.]
        || v.paint[3].to_bits() != f32::from(k).to_bits()
        || !matches!(k, 0 | 33..=35 | 38..=48 | 53 | 61 | 64..=67)
        || !v.p.iter().chain(&v.paint).all(|x| x.is_finite())
    {
        return None;
    }
    Some(k)
}

impl Page {
    // Build once from the same Mesh that is about to be packed and uploaded.
    // A malformed range invalidates the table before any draws are encoded.
    pub(super) fn build(vertices: &[Vertex], indices: &[u32], tiles: &[Tile]) -> Option<Self> {
        if tiles.is_empty() || vertices.is_empty() || indices.is_empty() {
            return None;
        }
        let mut ranges = Vec::new();
        let mut core = Vec::new();
        ranges.try_reserve_exact(tiles.len()).ok()?;
        core.try_reserve_exact(tiles.len()).ok()?;
        let mut end = 0;
        for (id, tile) in tiles.iter().enumerate() {
            let ix = &tile.far;
            if tile.id != id || ix.start != end || ix.is_empty() || ix.len() % 3 != 0 {
                return None;
            }
            // Do not introduce any odd UInt16 start when splitting a draw.
            // Keep the original index representation and reject this page.
            if vertices.len() <= 65536 && ix.start % 2 != 0 {
                return None;
            }
            let data = indices.get(ix.start as usize..ix.end as usize)?;
            // Equal material at all three corners matters. E.g. interpolating
            // a triangle with tags 35 and 38 could select reflective 37.
            let mut safe = true;
            for tri in data.chunks_exact(3) {
                let a = vertices.get(tri[0] as usize)?;
                let b = vertices.get(tri[1] as usize)?;
                let c = vertices.get(tri[2] as usize)?;
                if safe {
                    safe = opaque(a).is_some_and(|k| opaque(b) == Some(k) && opaque(c) == Some(k));
                }
            }
            ranges.push(ix.clone());
            core.push(safe);
            end = ix.end;
        }
        if end as usize != indices.len() || !core.contains(&true) {
            return None;
        }
        Some(Self {
            ranges: ranges.into_boxed_slice(),
            core: core.into_boxed_slice(),
        })
    }

    pub(super) fn flags(&self, tiles: &[Tile], count: u32) -> Option<&[bool]> {
        (self.ranges.len() == tiles.len()
            && self.core.len() == tiles.len()
            && self.ranges.last()?.end == count
            && tiles
                .iter()
                .enumerate()
                .all(|(i, t)| t.id == i && t.far == self.ranges[i]))
        .then_some(&self.core)
    }
}
