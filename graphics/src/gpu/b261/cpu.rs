//! CPU reference for the same per-page cut as compute.wgsl.
//! Call only with a page whose triangle ranges have been checked on attach.
use super::{Cluster, Cut};

#[inline]
fn distance2(a: &[f32; 4], b: &[f32; 4]) -> f32 {
    let x = a[0] - b[0];
    let y = a[1] - b[1];
    let z = a[2] - b[2];
    x * x + y * y + z * z
}

#[inline]
fn visible(bounds: &[f32; 4], cut: &Cut) -> bool {
    let r = bounds[3];
    if cut.extra[0] <= 1.0e18 {
        let far = cut.extra[0] + r;
        if distance2(bounds, &cut.eye) > far * far {
            return false;
        }
    }
    // Plane offsets are local to the floating origin, unlike the LOD eye.
    let x = bounds[0] - cut.origin[0];
    let y = bounds[1] - cut.origin[1];
    let z = bounds[2] - cut.origin[2];
    cut.side
        .iter()
        .all(|p| p[0] * x + p[1] * y + p[2] * z + p[3] >= -r)
}

#[inline]
fn fits(sphere: &[f32; 4], error: f32, cut: &Cut) -> bool {
    // A zero tolerance requires leaves. A root's parent is never selectable.
    if error == 0.0 {
        return true;
    }
    let gain = cut.eye[3];
    if gain > 1.0e29 || error >= 1.0e29 {
        return false;
    }
    let depth = distance2(sphere, &cut.eye).sqrt() - sphere[3];
    error * gain <= depth.max(cut.origin[3])
}

/// Append a stable sequence of complete clusters to the page scratch vector.
/// Neighbouring draws can be merged only for contiguous *source* indices.
pub(super) fn select(clusters: &[Cluster], indices: &[u32], cut: &Cut, out: &mut Vec<u32>) {
    let (mut start, mut end) = (0, 0);
    for c in clusters {
        // Use exactly the same predicate on both sides of a group switch.
        // A tie chooses the coarser geometry for the entire group.
        if !visible(&c.bounds, cut)
            || !fits(&c.own, c.error, cut)
            || fits(&c.parent, c.parent_error, cut)
        {
            continue;
        }
        let from = c.first as usize * 3;
        if from != end {
            out.extend_from_slice(&indices[start..end]);
            start = from;
        }
        end = from + c.count as usize * 3;
    }
    out.extend_from_slice(&indices[start..end]);
}
