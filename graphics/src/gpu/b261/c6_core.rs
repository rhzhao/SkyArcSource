//! SKY261_C6: clusters of B1, shared vertices and order-safe locality.
//! Standard library only. The search is that of round one: eight tries.
use super::order::{self, Opt, Tally};
use std::ops::Range;

/// How far vertices of different faces may become one.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Share {
    /// As loaded.
    None,
    /// Equal bytes, and only triangles of one plane that look the same way,
    /// with their sign. No new common corner across a fold.
    Plane,
    /// Equal bytes.
    Bytes,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Mode {
    pub share: Share,
    pub order: bool,
}
impl Mode {
    /// SKY261_C6. Anything else means: stay as loaded.
    pub fn parse(s: &str) -> Option<Self> {
        let m = |share, order| Some(Self { share, order });
        match s {
            "order" => m(Share::None, true),
            "plane" => m(Share::Plane, false),
            "plane-order" => m(Share::Plane, true),
            "weld" => m(Share::Bytes, false),
            "weld-order" => m(Share::Bytes, true),
            _ => None,
        }
    }
}
pub const STRIDE: usize = 24;
const OPT: Opt = Opt { cache: 16, window: 512, gap: 0.05, free: false, tries: 8 };
fn word(v: &[u8], i: u32) -> Option<[u32; 6]> {
    let b = v.get(i as usize * STRIDE..(i as usize + 1) * STRIDE)?;
    Some(std::array::from_fn(|k| u32::from_le_bytes([b[k * 4], b[k * 4 + 1], b[k * 4 + 2], b[k * 4 + 3]])))
}
fn xyz(v: &[u8], i: u32) -> Option<[f32; 3]> {
    word(v, i).map(|w| [w[0], w[1], w[2]].map(f32::from_bits))
}
/// Index stream in which equal vertices have one number, the first one used.
pub fn share(v: &[u8], ix: &[u32], how: Share) -> Result<Vec<u32>, String> {
    let nv = v.len() / STRIDE;
    if v.len() % STRIDE != 0 || ix.len() % 3 != 0 || nv >= u32::MAX as usize || ix.iter().any(|&i| i as usize >= nv) {
        return Err("not triangles of 24 byte vertices".into());
    }
    if how == Share::None {
        return Ok(ix.to_vec());
    }
    let mut out = ix.to_vec();
    let key = |i: u32| word(v, i);
    if how == Share::Bytes {
        order::share(nv, &mut out, key, |_, _| true);
        return Ok(out);
    }
    let place = |i: u32| xyz(v, i).map(|p| [p, p]);
    let around = order::Around::new(nv, ix, &place);
    order::share(nv, &mut out, key, |a, i| around.fits(a, i, true));
    Ok(out)
}
#[derive(Clone, Copy, Debug, Default)]
pub struct Report {
    pub vertices: [usize; 2],
    pub order: Tally,
    pub swapped: u64,
}
/// Vertices and indices of one page of clusters. `clusters`: index ranges.
/// `original`: the index stream of the page as Dev draws it in the shadow, the
/// mirror and wherever clusters stand back, if B1 lets it use the same vertices
/// (B_MEMORY=share). Its triangles stay where they are, only its numbers follow.
/// Checked before anything is replaced: on error the page is as it was.
/// Call before upload and before anyone else keeps a vertex number.
pub fn overlay(vertices: &mut Vec<u8>, indices: &mut Vec<u32>, original: Option<&mut Vec<u32>>, clusters: &[Range<u32>], mode: Mode, threads: usize) -> Result<Report, String> {
    order::whole(clusters, indices.len())?;
    // One list for both, so that one number means one vertex in both, and
    // `plane` knows of the triangles of either.
    let own = indices.len();
    let mut before = indices.clone();
    before.extend(original.iter().flat_map(|o| o.iter()));
    if before.len() >= u32::MAX as usize {
        return Err("too many corners".into());
    }
    let shared = share(vertices, &before, mode.share)?;
    // Every corner reads the same 24 bytes as before.
    if before.iter().zip(&shared).any(|(&a, &b)| word(vertices, a) != word(vertices, b)) {
        return Err("a corner would read other bytes".into());
    }
    let mut report = Report { vertices: [vertices.len() / STRIDE, 0], ..Report::default() };
    let mut ix = shared.clone();
    if mode.order {
        let place = |i: u32| xyz(vertices, i).map(|p| [p, p]);
        report.order = order::reorder(&place, &mut ix, clusters, OPT, threads)?;
        // Also finds any change outside of `clusters`, so of `original`.
        report.swapped = order::verify(&place, &shared, &ix, clusters, OPT.gap)?;
    }
    let was = ix.clone();
    let source = order::renumber(vertices.len() / STRIDE, &mut ix)?;
    let mut out = Vec::with_capacity(source.len() * STRIDE);
    for &s in &source {
        out.extend_from_slice(&vertices[s as usize * STRIDE..(s as usize + 1) * STRIDE]);
    }
    if was.iter().zip(&ix).any(|(&a, &b)| word(vertices, a) != word(&out, b)) {
        return Err("numbers and vertices disagree".into());
    }
    report.vertices[1] = source.len();
    if let Some(o) = original {
        *o = ix.split_off(own);
    }
    *vertices = out;
    *indices = ix;
    Ok(report)
}
