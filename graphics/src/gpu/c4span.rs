//! Zero vertex relocation for dense page-local draws. Each draw selects
//! an existing interval of the same vertex buffer, with a u16 relative index.
use super::c5_local_index::IndexPartition;
const LIMIT: u32 = u16::MAX as u32;
pub(crate) const MAX_PARTS: usize = 128;
// A real KOVIK005 quad decodes as a,b,c,a,c,d. Keep every matching pair
// together, even if new shared edges make a false positive possible.
#[inline(always)]
pub(crate) fn diagonal(ix: &[u32], end: usize) -> bool {
    end >= 3 && end + 1 < ix.len() && ix[end - 3] == ix[end] && ix[end - 1] == ix[end + 1]
}
pub(crate) fn plan(ix: &[u32], vertices: usize, limit: usize) -> Option<Vec<IndexPartition>> {
    if vertices == 0
        || vertices > i32::MAX as usize
        || ix.is_empty()
        || ix.len() % 3 != 0
        || ix.len() > u32::MAX as usize
        || limit == 0
    {
        return None;
    }
    let limit = limit.min(MAX_PARTS);
    let mut parts = Vec::with_capacity(limit.min(24));
    let (mut start, mut pos) = (0, 0);
    let (mut low, mut high) = (u32::MAX, 0);
    while pos < ix.len() {
        let mut end = (pos + 3 * 32).min(ix.len());
        while diagonal(ix, end) {
            end += 3;
        }
        let (mut lo, mut hi) = bounds(&ix[pos..end]);
        if hi >= vertices as u32 {
            return None;
        }
        if hi - lo >= LIMIT {
            end = pos + 3;
            while diagonal(ix, end) {
                end += 3;
            }
            (lo, hi) = bounds(&ix[pos..end]);
            if hi - lo >= LIMIT {
                return None;
            }
        }
        let (a, b) = (low.min(lo), high.max(hi));
        if b - a >= LIMIT {
            if parts.len() + 1 >= limit {
                return None;
            }
            parts.push(IndexPartition {
                indices: start as u32..pos as u32,
                base_vertex: low as i32,
                vertex_count: high - low + 1,
            });
            start = pos;
            low = lo;
            high = hi;
        } else {
            low = a;
            high = b;
        }
        pos = end;
    }
    parts.push(IndexPartition {
        indices: start as u32..pos as u32,
        base_vertex: low as i32,
        vertex_count: high - low + 1,
    });
    Some(parts)
}
#[inline(always)]
fn bounds(ix: &[u32]) -> (u32, u32) {
    ix.iter()
        .fold((u32::MAX, 0), |(l, h), &i| (l.min(i), h.max(i)))
}
pub(crate) fn encode(ix: &[u32], parts: &[IndexPartition], output: &mut [u16]) {
    assert_eq!(ix.len(), output.len());
    for part in parts {
        let r = part.indices.start as usize..part.indices.end as usize;
        let base = part.base_vertex as u32;
        for (&i, out) in ix[r.clone()].iter().zip(&mut output[r]) {
            debug_assert!(i >= base && i - base < LIMIT);
            *out = (i - base) as u16;
        }
    }
}
pub(crate) struct Packed {
    pub(crate) parts: Vec<IndexPartition>,
    pub(crate) source: Vec<u32>,
    pub(crate) indices: Vec<u16>,
}
/// Reorder by first reference in draw order. A source ID can reappear
/// in a different segment, in which case it is copied once more. The map
/// is temporary, four bytes per decoded vertex with no vertex equality
/// checks or per-page cache entries. Never split an atomic diagonal.
pub(crate) fn pack(ix: &[u32], vertices: usize, tile_ends: &[u32]) -> Option<Packed> {
    pack_bounded(ix, vertices, tile_ends, MAX_PARTS)
}
fn pack_bounded(ix: &[u32], vertices: usize, tile_ends: &[u32], limit: usize) -> Option<Packed> {
    if limit == 0 || limit > MAX_PARTS {
        return None;
    }

    if vertices == 0
        || vertices > 1_000_003
        || ix.is_empty()
        || ix.len() % 3 != 0
        || ix.len() > 1_500_006
    {
        return None;
    }
    let mut prev = 0;
    for &end in tile_ends {
        if end <= prev || end % 3 != 0 || end as usize > ix.len() {
            return None;
        }
        prev = end;
    }
    if prev != 0 && prev as usize != ix.len() {
        return None;
    }
    let mut tiles = tile_ends.iter();
    let mut stop = 0;
    let mut remap = Vec::new();
    remap.try_reserve_exact(vertices).ok()?;
    remap.resize(vertices, u32::MAX);
    let mut source = Vec::new();
    let allowance = vertices / 24 + 512;
    source.try_reserve_exact(vertices + allowance).ok()?;
    let mut indices = Vec::new();
    indices.try_reserve_exact(ix.len()).ok()?;
    let mut parts = Vec::with_capacity(24);
    let (mut first, mut base, mut pos) = (0, 0, 0);
    while pos < ix.len() {
        let mut align = false;
        if pos >= stop {
            while stop <= pos {
                stop = tiles.next().map_or(ix.len(), |&x| x as usize);
            }
            // Estimate the next tile's cost from this page. A bad estimate
            // changes only draw boundaries. The hard bound below always wins.
            let fill = source.len() - base;
            let expected =
                (((stop - pos) as u64 * vertices as u64 * 11) / (ix.len() as u64 * 10)) as usize;
            align = fill >= LIMIT as usize / 2 && fill + expected > LIMIT as usize;
        }
        let mut end = (pos + 96).min(stop);
        while diagonal(ix, end) {
            end += 3;
        }
        let max_new = end - pos;
        if max_new > LIMIT as usize {
            return None;
        }
        if align || source.len() - base + max_new > LIMIT as usize {
            // Retire this segment only if the next one can be emitted too.
            if parts.len() + 1 >= limit || first == pos || base == source.len() {
                return None;
            }
            parts.push(IndexPartition {
                indices: first as u32..pos as u32,
                base_vertex: base as i32,
                vertex_count: (source.len() - base) as u32,
            });
            first = pos;
            base = source.len();
        }
        for &id in &ix[pos..end] {
            let slot = remap.get_mut(id as usize)?;
            let mut local = slot.wrapping_sub(base as u32);
            if local >= LIMIT {
                if source.len() >= vertices + allowance {
                    return None;
                }
                *slot = source.len() as u32;
                local = *slot - base as u32;
                source.push(id);
            }
            indices.push(local as u16);
        }
        pos = end;
    }
    parts.push(IndexPartition {
        indices: first as u32..pos as u32,
        base_vertex: base as i32,
        vertex_count: (source.len() - base) as u32,
    });
    Some(Packed {
        parts,
        source,
        indices,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn pack_proves_cap_before_starting_next_segment() {
        let ix: Vec<u32> = (0..65_538).collect();
        assert!(pack_bounded(&ix, ix.len(), &[], 0).is_none());
        assert!(pack_bounded(&ix, ix.len(), &[], 1).is_none());
        assert!(pack_bounded(&ix, ix.len(), &[], MAX_PARTS + 1).is_none());
        let p = pack_bounded(&ix, ix.len(), &[], 2).unwrap();
        assert_eq!(p.parts.len(), 2);
        assert_eq!(p.parts[1].indices.end as usize, ix.len());
        for part in p.parts {
            for i in part.indices {
                let local = p.indices[i as usize];
                assert!(local < u16::MAX);
                assert_eq!(
                    p.source[part.base_vertex as usize + local as usize],
                    ix[i as usize]
                );
            }
        }
    }
    #[test]
    fn span_hard_cap_even_if_the_caller_requests_more() {
        let mut ix = Vec::new();
        for i in 0..129 {
            let a = if i % 2 == 0 { 0 } else { 65_536 };
            for _ in 0..32 {
                ix.extend([a, a + 1, a + 2]);
            }
        }
        assert_eq!(plan(&ix[..128 * 96], 65_539, 200).unwrap().len(), 128);
        assert!(plan(&ix, 65_539, 200).is_none());
    }
}
