//! Main-view extension for the original mixed city page. The outer A1
//! package binds these derived records to the unmodified page 00 mesh.
//! Replacing that page also discards its Rim. No shadow, RT or mirror state.
use super::geometry::{Geometry, SURVEY_STRIDE};
use crate::world::{Mesh, Tile};
use glam::{Mat4, Vec3};
use metal::{
    Buffer, DeviceRef, MTLIndexType, MTLPrimitiveType, RenderCommandEncoderRef,
    RenderPipelineStateRef,
};
use std::ops::Range;

mod codec;
#[cfg(all(feature = "a1-bake", target_os = "macos"))]
mod source;

#[cfg(all(feature = "a1-bake", target_os = "macos"))]
pub(super) fn bake(m: &Mesh) -> Result<Vec<u8>, String> {
    let (schedule, packed, clip) = source::prepare(m)?;
    codec::encode(m, &schedule, &packed, &clip)
}

const MAX: usize = 8192;
const SHORT: f32 = 2500.;
fn finite(p: Vec3) -> bool {
    p.is_finite() && p.abs().max_element() < 65536.
}
fn bounded(t: &Tile, m: &Mesh) -> bool {
    t.reach.is_finite() && m.casters.contains(&t.far.start) && t.far.end <= m.casters.end
}

fn valid_page(m: &Mesh) -> bool {
    if !m.tiles.is_empty()
        || m.atlas.is_none()
        || m.casters.is_empty()
        || m.scenery.len() > MAX
        || m.indices.len() > u32::MAX as usize
        || m.casters.end as usize > m.indices.len()
    {
        return false;
    }
    let mut end = 0;
    for t in &m.scenery {
        if t.far.start < end
            || t.far.is_empty()
            || t.far.end as usize > m.indices.len()
            || t.far.start % 3 != 0
            || t.far.end % 3 != 0
            || !t.center.is_finite()
            || !t.radius.is_finite()
            || t.radius <= 0.
            || !(matches!(t.reach, 2500. | 5000. | 10000.) || t.reach == f32::INFINITY)
        {
            return false;
        }
        end = t.far.end;
    }

    true
}

#[derive(Debug)]
struct Piece {
    id: usize,
    ix: Range<u32>,
    paired: Range<u32>,
}
#[derive(Clone, Copy)]
struct Gate {
    c: Vec3,
    r2: f32,
}
struct Schedule {
    pieces: Vec<Piece>,
    offsets: Vec<usize>,
    gates: Vec<Gate>,
}
// Bit 31 is unused by the bounded (<= 8192 entries) gate table. It is set
// only by the offline classifier. A v2 package with no certified pieces
// keeps the original schedule. v1 is rejected by the generation and magic
// checks. Rebuild the package whenever the classifier contract changes.
const PAIRED: usize = 1 << 31;

struct GateMask {
    ordinary: [u64; MAX / 64],
    continuous: bool,
}

impl Schedule {
    // Keep the original index prefix and reconstruct its original pieces.
    // Append certified pairs in the exact same order. Compact once, rather
    // than splitting a draw around each rejected trim on every flight frame.
    fn compact(&mut self, bytes: &[u8]) -> Result<Option<Vec<u8>>, String> {
        let added = self
            .pieces
            .iter()
            .filter(|p| p.id & PAIRED != 0)
            .map(|p| p.ix.len())
            .sum::<usize>();
        if added == 0 {
            return Ok(None);
        }
        if bytes.len() / 4 + added > u32::MAX as usize {
            return Err("rim294 paired index extent".into());
        }
        let mut joined = Vec::new();
        joined
            .try_reserve_exact(bytes.len() + added * 4)
            .map_err(|_| "rim294 paired index allocation")?;
        joined.extend_from_slice(bytes);
        let mut pieces = Vec::<Piece>::new();
        let mut offsets = Vec::new();
        offsets
            .try_reserve_exact(self.offsets.len())
            .map_err(|_| "rim294 paired offset allocation")?;
        for span in self.offsets.windows(2) {
            let base = pieces.len();
            offsets.push(base);
            for raw in &self.pieces[span[0]..span[1]] {
                let id = raw.id & !PAIRED;
                let first = (joined.len() / 4) as u32;
                if raw.id & PAIRED != 0 {
                    let src = &bytes[raw.ix.start as usize * 4..raw.ix.end as usize * 4];
                    for pair in src.chunks_exact(24) {
                        if pair[..4] != pair[12..16]
                            || pair[8..12] != pair[16..20]
                            || pair[4..8] == pair[20..24]
                        {
                            return Err("rim294 incomplete paired quad".into());
                        }
                    }
                    joined.extend_from_slice(src);
                }
                let end = (joined.len() / 4) as u32;
                if pieces.len() > base {
                    let old = pieces.last_mut().unwrap();
                    if old.id == id && old.ix.end == raw.ix.start {
                        old.ix.end = raw.ix.end;
                        old.paired.end = end;
                        continue;
                    }
                }
                pieces
                    .try_reserve(1)
                    .map_err(|_| "rim294 paired runs allocation")?;
                pieces.push(Piece {
                    id,
                    ix: raw.ix.clone(),
                    paired: first..end,
                });
            }
        }
        offsets.push(pieces.len());
        self.offsets = offsets;
        self.pieces = pieces;
        Ok(Some(joined))
    }
}

impl Schedule {
    fn mask(&self, origin: Vec3, offset: Vec3, continuous: bool) -> GateMask {
        let mut ordinary = [0u64; MAX / 64];
        for (i, g) in self.gates.iter().enumerate() {
            let d = g.c - (origin + offset);
            if g.r2 > 0. && d.length_squared() <= g.r2 {
                ordinary[i / 64] |= 1u64 << (i % 64);
            }
        }
        GateMask {
            ordinary,
            continuous,
        }
    }
    fn runs(
        &self,
        tiles: &[Tile],
        pure: &[bool],
        mask: &GateMask,
        visible: impl Fn(&Tile) -> bool,
        near: impl Fn(&Tile) -> bool,
        mut draw: impl FnMut(bool, bool, Range<u32>),
    ) -> (u64, u64) {
        let mut pending: Option<(bool, bool, Range<u32>)> = None;
        let mut n = 0;
        let mut add = 0;
        let mut accept = |extra: bool, fast: bool, ix: Range<u32>| {
            n += ix.len() as u64;
            if extra {
                add += ix.len() as u64;
            }
            if let Some((old, all, r)) = &mut pending {
                if extra == *old && r.end == ix.start {
                    r.end = ix.end;
                    *all &= fast;
                    return;
                }
            }
            if let Some((old, all, r)) = pending.replace((extra, fast, ix)) {
                draw(old, all, r);
            }
        };
        for (i, t) in tiles.iter().enumerate() {
            if !visible(t) {
                continue;
            }
            if near(t) {
                accept(false, pure[i], t.far.clone());
                continue;
            }
            for p in &self.pieces[self.offsets[i]..self.offsets[i + 1]] {
                // The file format uses the high bit as a certification flag.
                // Only the gate index belongs in the visibility mask.
                let gate = p.id & !PAIRED;
                if mask.ordinary[gate / 64] & (1u64 << (gate % 64)) != 0 {
                    accept(true, true, p.ix.clone());
                } else if mask.continuous && !p.paired.is_empty() {
                    accept(true, true, p.paired.clone());
                }
            }
        }
        if let Some((old, all, r)) = pending {
            draw(old, all, r);
        }
        (n, add)
    }
}

// A main-view refinement of the original ordered draw list. No occlusion,
// temporal state, mesh substitution, vertex remapping or added GPU buffers.
const CLIP_INDICES: usize = 384 * 3;
const CLIP_MIN_SPLIT: usize = 6144 * 3;

struct ClipBlock {
    ix: Range<u32>,
    center: Vec3,
    half: Vec3,
}
struct ClipView {
    origin: Vec3,
    sides: [(Vec3, Vec3, f32); 4],
}
impl ClipView {
    fn new(vp: Mat4, origin: Vec3) -> Option<Self> {
        if !vp.is_finite() || !finite(origin) {
            return None;
        }
        let r = vp.transpose();
        let mut sides = [(Vec3::ZERO, Vec3::ZERO, 0.); 4];
        for (side, axis) in sides
            .iter_mut()
            .zip([r.x_axis, -r.x_axis, r.y_axis, -r.y_axis])
        {
            // The shader evaluates w and x/y separately. Allow for their
            // individual rounding, even for a highly asymmetric projection.
            let plane = r.w_axis + axis;
            let normal = plane.truncate();
            let len = normal.length();
            if !plane.is_finite() || !len.is_finite() || len < 1e-5 {
                return None;
            }
            let bound = (r.w_axis.abs() + axis.abs()).dot(Vec3::splat(131072.).extend(1.));
            let guard = len + 64. * f32::EPSILON * bound;
            if !guard.is_finite() || !(plane.w + guard).is_finite() {
                return None;
            }
            *side = (normal, normal.abs(), plane.w + guard);
        }
        Some(Self { origin, sides })
    }
    #[inline]
    fn outside(&self, b: &ClipBlock) -> bool {
        let delta = b.center - self.origin;
        self.sides
            .iter()
            .any(|&(n, an, w)| n.dot(delta) + an.dot(b.half) + w < 0.)
    }
}
struct ClipList {
    ordinary: Vec<ClipBlock>,
    extra: Vec<ClipBlock>,
}
impl ClipList {
    #[inline]
    fn submit(
        &self,
        extra: bool,
        mut ix: Range<u32>,
        view: &ClipView,
        mut emit: impl FnMut(Range<u32>),
    ) {
        // Paired suffix ranges have no baked clip blocks. The original
        // prefix keeps its precise block tests. An uncovered suffix stays.
        let blocks = if extra { &self.extra } else { &self.ordinary };
        let start = blocks.partition_point(|v| v.ix.end <= ix.start);
        let mut best = 0..0;
        let mut gap = 0..0;
        for b in &blocks[start..] {
            if b.ix.start >= ix.end {
                break;
            }
            if !view.outside(b) {
                continue;
            }
            let first = b.ix.start.max(ix.start);
            let end = b.ix.end.min(ix.end);
            if first == ix.start {
                ix.start = end;
            } else if first == gap.end {
                gap.end = end;
            } else {
                if gap.len() > best.len() {
                    best = gap;
                }
                gap = first..end;
            }
        }
        // Prefix and suffix cost no additional submission. Pay for a single
        // interior split only when a sufficiently large contiguous span goes.
        if gap.end == ix.end {
            ix.end = gap.start;
        } else if gap.len() > best.len() {
            best = gap;
        }
        if best.len() >= CLIP_MIN_SPLIT {
            emit(ix.start..best.start);
            ix.start = best.end;
        }
        if !ix.is_empty() {
            emit(ix);
        }
    }
}

// A merged extra draw can straddle the end of the original index prefix.
// Only its emitted suffix contains the additional paired triangles.
#[cfg(any(target_os = "ios", test))]
fn paired_triangles(ix: Range<u32>, original_end: u32) -> usize {
    ix.end.saturating_sub(ix.start.max(original_end)) as usize / 3
}

#[test]
fn paired_count_excludes_the_original_prefix_and_counts_merged_ranges_once() {
    assert_eq!(paired_triangles(0..18, 24), 0);
    assert_eq!(paired_triangles(6..24, 24), 0);
    assert_eq!(paired_triangles(18..36, 24), 4);
    assert_eq!(paired_triangles(24..36, 24), 4);
    assert_eq!(paired_triangles(30..36, 24), 2);
}

pub(super) struct Rim {
    #[cfg(any(target_os = "ios", all(test, skyarc_t2)))]
    original_end: u32,
    #[cfg(any(target_os = "ios", all(test, skyarc_t2)))]
    pub(super) paired_submitted: std::cell::Cell<usize>,
    has_pairs: bool,
    schedule: Schedule,
    clip: ClipList,
    packed: Buffer,
    scenery: usize,
    vertex_bytes: u64,
    indices: u32,
    casters: Range<u32>,
}

impl Rim {
    pub(super) fn load(d: &DeviceRef, m: &Mesh, data: &[u8]) -> Result<Self, String> {
        if crate::world::stream::small_indices(m) {
            return Err("rim294 expected a wide mixed page".into());
        }
        let (mut schedule, clip, bytes) = codec::decode(m, data)?;
        #[cfg(any(target_os = "ios", all(test, skyarc_t2)))]
        let original_end = (bytes.len() / 4) as u32;
        let joined = schedule.compact(bytes)?;
        let bytes = joined.as_deref().unwrap_or(bytes);
        if bytes.len() as u64 > d.max_buffer_length() {
            return Err("rim294 index stream exceeds device limit".into());
        }
        let packed = super::render::buffer(d, bytes).ok_or("rim294 Metal allocation failed")?;
        Ok(Self {
            #[cfg(any(target_os = "ios", all(test, skyarc_t2)))]
            original_end,
            #[cfg(any(target_os = "ios", all(test, skyarc_t2)))]
            paired_submitted: std::cell::Cell::new(0),
            has_pairs: joined.is_some(),
            schedule,
            clip,
            packed,
            // Geometry::city_base moves this same immutable Vec into page.scenery.
            // This address is for identity only and is never dereferenced.
            scenery: m.scenery.as_ptr() as usize,
            vertex_bytes: m.vertices.len() as u64 * SURVEY_STRIDE,
            indices: m.indices.len() as u32,
            casters: m.casters.clone(),
        })
    }

    pub(super) fn has_pairs(&self) -> bool {
        self.has_pairs
    }

    #[allow(clippy::too_many_arguments)]
    pub(super) fn draw(
        &self,
        e: &RenderCommandEncoderRef,
        page: &Geometry,
        town: &RenderPipelineStateRef,
        pure: Option<&RenderPipelineStateRef>,
        vp: Mat4,
        dim: [u32; 2],
        origin: Vec3,
        offset: Vec3,
        continuous: bool,
        visible: impl Fn(&Tile) -> bool,
        near: impl Fn(&Tile) -> bool,
    ) -> bool {
        #[cfg(any(target_os = "ios", all(test, skyarc_t2)))]
        self.paired_submitted.set(0);
        // A refusal must leave the encoder untouched for the ordinary pass.
        if page.facade
            || page.scenery.as_ptr() as usize != self.scenery
            || page.scenery.len() + 1 != self.schedule.offsets.len()
            || page.pure35.len() != page.scenery.len()
            || page.len != self.indices
            || page.casters != self.casters
            || page.v.length() != self.vertex_bytes
            || !(origin + offset).is_finite()
        {
            return false;
        }
        let rows = vp.transpose();
        let f = (0.5 * dim[0] as f32 * rows.x_axis.truncate().length())
            .max(0.5 * dim[1] as f32 * rows.y_axis.truncate().length());
        if !vp.is_finite()
            || dim.contains(&0)
            || !f.is_finite()
            || f <= 0.
            || (rows.w_axis.truncate().length_squared() - 1.).abs() > 1e-3
        {
            return false;
        }

        let mask = self.schedule.mask(origin, offset, continuous);
        let view = ClipView::new(vp, origin);
        let mut fast = false;
        #[cfg(any(target_os = "ios", all(test, skyarc_t2)))]
        let mut paired = 0usize;
        e.set_render_pipeline_state(town);
        self.schedule.runs(
            &page.scenery,
            &page.pure35,
            &mask,
            visible,
            near,
            |extra, is_pure, ix| {
                let mut emit = |ix: Range<u32>| {
                    if let Some(fixed) = pure {
                        if is_pure != fast {
                            e.set_render_pipeline_state(if is_pure { fixed } else { town });
                            fast = is_pure;
                        }
                    }
                    if extra {
                        e.set_vertex_buffer(0, Some(&page.v), 0);
                        e.draw_indexed_primitives(
                            MTLPrimitiveType::Triangle,
                            ix.len() as u64,
                            MTLIndexType::UInt32,
                            &self.packed,
                            u64::from(ix.start) * 4,
                        );
                        #[cfg(any(target_os = "ios", all(test, skyarc_t2)))]
                        {
                            paired += paired_triangles(ix, self.original_end);
                        }
                    } else {
                        page.draw(e, ix);
                    }
                };
                if let Some(view) = &view {
                    self.clip.submit(extra, ix, view, &mut emit);
                } else {
                    emit(ix);
                }
            },
        );
        #[cfg(any(target_os = "ios", all(test, skyarc_t2)))]
        self.paired_submitted.set(paired);
        true
    }
}

#[cfg(all(test, feature = "a1-bake", target_os = "macos"))]
mod tests;
