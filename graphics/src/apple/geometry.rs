//! Geometry and predictive terrain streaming on Metal, with the same vertex
//! layouts, level of detail and budget as the Dev renderer. One worker expands
//! immutable survey data into foreground tiles. During the first fill it also
//! writes their shared buffers. It never owns a queue or submits GPU work, and
//! only the caller of [`Stream::advance`] decides which pages are drawn.
use super::render::buffer;
use crate::world::{self, Mesh, Tile, Vertex};
use bytemuck::Pod;
use glam::Vec3;
use metal::{Buffer, DeviceRef, MTLIndexType, MTLPrimitiveType, RenderCommandEncoderRef};
use std::ops::Range;
use world::stream::{small_indices, Page};
pub(super) use world::stream::{DETAIL, SLOTS};
pub(super) type Stream = world::stream::Stream<Geometry>;
// Every fused district, as in Dev. Forest clearings depend on this mask.
pub(super) const ATLAS: Option<u8> = Some(127);
const STRIDE: u64 = std::mem::size_of::<Vertex>() as u64;

use crate::world::survey::{FacadeVertex, MirrorFlags, SurveyVertex};
pub(super) use crate::world::survey::{FACADE_STRIDE, SURVEY_STRIDE};
// An empty page is legal and never drawn, but Metal has no empty buffers.
fn store<T: Pod>(d: &DeviceRef, data: &[T]) -> Result<Buffer, String> {
    let bytes: &[u8] = if data.is_empty() {
        &[0; 4]
    } else {
        bytemuck::cast_slice(data)
    };
    buffer(d, bytes)
        .ok_or_else(|| format!("Metal geometry allocation failed ({} bytes)", bytes.len()))
}

// Write the final representation directly into a fresh shared Metal
// allocation. The GPU cannot observe it until upload has returned.
fn pack<S, T: Pod>(
    d: &DeviceRef,
    input: &[S],
    convert: impl Fn(&S) -> T,
) -> Result<Buffer, String> {
    let bytes = input
        .len()
        .checked_mul(std::mem::size_of::<T>())
        .filter(|&n| n <= isize::MAX as usize)
        .ok_or("survey size overflow")?;
    if bytes == 0 {
        return store(d, &[0_u32]);
    }
    let dst = super::render::shared(d, bytes as u64)?;
    let ptr = dst.contents().cast::<T>();
    if ptr.is_null() {
        return Err("unmapped Metal buffer".into());
    }
    // SAFETY: one private-to-the-CPU writer, exactly input.len() elements.
    // write_unaligned does not read uninitialized memory or assume alignment.
    for (i, v) in input.iter().enumerate() {
        unsafe {
            ptr.add(i).write_unaligned(convert(v));
        }
    }
    Ok(dst)
}

pub(super) struct Geometry {
    pub v: Buffer,
    i: Buffer,
    index_type: MTLIndexType,
    /// Records from `glass_start` to the end: the tree instances of a near tile.
    tail: u32,
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    pub(super) leaf_bounds: super::j_leaf::Bounds,
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    pub(super) still: super::j_still::Tall,
    pub len: u32,
    pub cut: u32,
    pub glass_start: u32,
    pub casters: Range<u32>,
    pub tiles: Vec<Tile>,
    pub scenery: Vec<Tile>,
    pub above_water: MirrorFlags,
    /// Per scenery tile of a mixed page: every indexed vertex has part 3.5.
    pub pure35: Box<[bool]>,
    pub facade: bool,
    /// Bounds of this immutable page, allocated only for a city experiment.
    pub occ: Vec<[f32; 6]>,
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    pub ga3: Option<super::ga3::Page>,
}
impl Geometry {
    pub fn upload(d: &DeviceRef, m: Mesh) -> Result<Self, String> {
        Self::page(d, m, false, false, #[cfg(all(skyarc_t2, feature = "jitter-lab"))] false)
    }
    pub fn district(d: &DeviceRef, m: Mesh) -> Result<Self, String> {
        let compact = FacadeVertex::supports(&m);
        Self::page(d, m, compact, true, #[cfg(all(skyarc_t2, feature = "jitter-lab"))] false)
    }
    // The remapped stream keeps every original triangle and its range, so
    // all offscreen passes use the original topology. No extra district VBO.
    pub(super) fn pooled(
        m: Mesh, v: Buffer, i: Buffer,
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        capture: bool,
    )->Result<Self,String>{
        if !FacadeVertex::supports(&m) || i.length()!=m.indices.len() as u64 * 4 || v.length()%FACADE_STRIDE!=0 {
            return Err("unexpected A1 district layout".into())
        }
        // Only after city294::storage::Reader::verify and authenticated i{id}.
        // city294::bake::corners preserves XYZ for every remapped source index.
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        let ga3 = capture.then(|| super::ga3::Page::capture(&m));
        let above_water=MirrorFlags::new(&m,true);
        let occ=super::lab218::tile_boxes(&m.vertices,&m.indices,&m.scenery,true);
        Ok(Self{v,i,index_type:MTLIndexType::UInt32,tail:0,len:m.indices.len() as u32,
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            leaf_bounds: Default::default(),
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            still: Default::default(),
            cut:m.cut,glass_start:m.glass_start,casters:m.casters,tiles:m.tiles,
            scenery:m.scenery,above_water,pure35:Default::default(),facade:true,occ,
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            ga3,
        })
    }
    /// The city base page also carries roads and vessels and cannot use the compact layout.
    pub fn city_base(d: &DeviceRef, m: Mesh) -> Result<Self, String> {
        Self::page(d, m, false, true, #[cfg(all(skyarc_t2, feature = "jitter-lab"))] false)
    }
    fn page(d: &DeviceRef, m: Mesh, facade: bool, city: bool,
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))] streamed: bool,
    ) -> Result<Self, String> {
        let count = m.vertices.len();
        let small = small_indices(&m);
        let above_water = MirrorFlags::new(&m, facade);
        // Only the source vertices still tell 3.5 from its neighbours.
        let pure35 = if facade || !city {
            Default::default()
        } else {
            super::mixsets::classify_scenery(&m)
        };
        let occ = super::lab218::tile_boxes(&m.vertices, &m.indices, &m.scenery, facade);
        let v = if facade {
            pack(d, &m.vertices, FacadeVertex::encode)?
        } else if !m.tiles.is_empty() || !m.scenery.is_empty() {
            pack(d, &m.vertices, SurveyVertex::quantize)?
        } else {
            store(d, &m.vertices)?
        };
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        let leaf_bounds = if !super::j_leaf::enabled() || city || facade {
            Default::default()
        } else if m.tiles.is_empty() && m.scenery.is_empty() {
            m.vertices.get(m.glass_start as usize..).map(|tail| super::j_leaf::Bounds::scan(
                tail.iter().map(|v| (v.p, v.n, v.paint[0], v.part))
            )).unwrap_or_else(super::j_leaf::Bounds::unsupported)
        } else { super::j_leaf::Bounds::unsupported() };
        // Publish the page stamp with the same immutable records as the VBO.
        #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
        let still = if !streamed || city || facade {
            Default::default()
        } else if !super::j_still::enabled() {
            // A and L also need a distinct stamp for an immutable upload.
            // No new bounds scan and no change to their draw decisions.
            if super::j_al7::arm().is_some_and(|a| !a.still()) {
                super::j_still::Tall::unsupported()
            } else { Default::default() }
        } else if m.tiles.is_empty() && m.scenery.is_empty() {
            m.vertices.get(m.glass_start as usize..).map(|stems| super::j_still::Tall::scan(
                crate::period::TimeOfDay::Day.sun().into(),
                if stems.is_empty() { 0 } else { m.casters.end as usize },
                stems.iter().map(|v| (v.p, v.n)),
            )).unwrap_or_else(super::j_still::Tall::unsupported)
        } else { super::j_still::Tall::unsupported() };
        drop(m.vertices);
        let (i, index_type) = if small {
            (pack(d, &m.indices, |&i| i as u16)?, MTLIndexType::UInt16)
        } else {
            (store(d, &m.indices)?, MTLIndexType::UInt32)
        };
        Ok(Self {
            v,
            i,
            index_type,
            tail: (count as u32).saturating_sub(m.glass_start),
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            leaf_bounds,
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            still,
            len: m.indices.len() as u32,
            cut: m.cut,
            glass_start: m.glass_start,
            casters: m.casters,
            tiles: m.tiles,
            scenery: m.scenery,
            above_water,
            pure35,
            facade,
            occ,
            #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
            ga3: None,
        })
    }
    pub fn draw(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>) {
        if ix.is_empty() {
            return;
        }
        let width = match self.index_type {
            MTLIndexType::UInt16 => 2,
            MTLIndexType::UInt32 => 4,
        };
        enc.set_vertex_buffer(0, Some(&self.v), 0);
        enc.draw_indexed_primitives(
            MTLPrimitiveType::Triangle,
            ix.len() as u64,
            self.index_type,
            &self.i,
            u64::from(ix.start) * width,
        );
    }
    /// Select the vessel's depth tile with Metal's base instance.
    /// Vertex and index buffers are the colour pass survey itself.
    pub(super) fn draw_vessel(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>, slot: u64) {
        let width = match self.index_type {
            MTLIndexType::UInt16 => 2,
            MTLIndexType::UInt32 => 4,
        };
        enc.set_vertex_buffer(0, Some(&self.v), 0);
        enc.draw_indexed_primitives_instanced_base_instance(
            MTLPrimitiveType::Triangle,
            ix.len() as u64,
            self.index_type,
            &self.i,
            u64::from(ix.start) * width,
            1,
            0,
            slot,
        );
    }
    #[cfg(skyarc_dusk_study)]
    pub(super) fn caster_instances(&self) -> u32 { self.tail }
    pub(super) fn has_trees(&self) -> bool {
        self.tail != 0
    }
    pub fn shadow_grove(&self, enc: &RenderCommandEncoderRef) {
        if self.tail == 0 {
            return;
        }
        enc.set_vertex_buffer(0, Some(&self.v), u64::from(self.glass_start) * STRIDE);
        enc.draw_primitives_instanced(MTLPrimitiveType::Triangle, 0, 12, self.tail.into());
    }
    /// The leading 4 m and taller stems of a scanned page, or the rest.
    #[cfg(all(skyarc_t2, feature = "jitter-lab"))]
    pub(super) fn shadow_stems(&self, enc: &RenderCommandEncoderRef, tall: bool) {
        let split = match self.still {
            super::j_still::Tall::Cards { count, .. } => count.min(self.tail),
            _ => 0,
        };
        let stems = if tall { 0..split } else { split..self.tail };
        if stems.is_empty() {
            return;
        }
        enc.set_vertex_buffer(0, Some(&self.v), u64::from(self.glass_start + stems.start) * STRIDE);
        enc.draw_primitives_instanced(MTLPrimitiveType::Triangle, 0, 12, stems.len() as u64);
    }
    /// Trees of a streamed tile. Vertex buffer 0 holds one 44 B `Vertex` per
    /// instance. `eye` is the absolute world position of the camera.
    pub fn grove(&self, enc: &RenderCommandEncoderRef, tile: &Tile, eye: Vec3, trees: Option<&super::trees294::Trees>) -> u64 {
        let (vertices, instances) = world::grove::ranges(
            self.tail,
            self.casters.clone(),
            tile.center - eye,
            tile.radius,
        );
        if vertices.is_empty() || instances.is_empty() {
            return 0;
        }
        enc.set_vertex_buffer(0, Some(&self.v), u64::from(self.glass_start) * STRIDE);
        let count = instances.len() as u64;
        if let Some(trees) = trees {
            trees.draw(enc, vertices, count);
            return count;
        }
        enc.draw_primitives_instanced(
            MTLPrimitiveType::Triangle,
            u64::from(vertices.start),
            vertices.len() as u64,
            count,
        );
        count
    }
}

/// The terrain queue of one scene, writing its first fill off the render thread.
pub(super) fn stream(d: &DeviceRef, bake: world::lighting::Bake) -> Stream {
    let d = d.to_owned();
    Stream::cold(bake, ATLAS, move |m| {
        objc::rc::autoreleasepool(|| <Geometry as Page>::load(&d, m))
    })
}

impl Page for Geometry {
    type Device = DeviceRef;
    fn load(d: &DeviceRef, m: Mesh) -> Result<Self, String> {
        Self::page(d, m, false, false, #[cfg(all(skyarc_t2, feature = "jitter-lab"))] true)
    }
    fn bytes(&self) -> u64 {
        self.v.length() + self.i.length()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use world::TILE_COUNT;
    #[test]
    #[ignore = "native Metal device"]
    fn settling_fills_the_budget_and_leaves_nothing_queued() {
        objc::rc::autoreleasepool(|| {
            let d = metal::Device::system_default().unwrap();
            let tiles: Vec<_> = (0..TILE_COUNT)
                .map(|id| Tile {
                    id,
                    center: Vec3::new(
                        (id % world::SIDE) as f32 * 1024. + 512. - world::SPAN,
                        0.,
                        (id / world::SIDE) as f32 * 1024. + 512. - world::SPAN,
                    ),
                    radius: 760.,
                    reach: 0.,
                    far: 0..0,
                })
                .collect();
            let mut s = stream(&d, Default::default());
            s.advance(&d, &tiles, Vec3::ZERO, Vec3::ZERO, false);
            assert!(s.pending());
            for x in [0., 9000.] {
                s.advance(&d, &tiles, Vec3::X * x, Vec3::ZERO, true);
                assert!(!s.pending() && !s.active.is_empty());
                let (charged, accounted, limit, _) = s.accounting();
                let resident: u64 = (s.active.values())
                    .map(Page::bytes)
                    .sum();
                assert!(charged == accounted && charged <= limit && resident <= charged);
                eprintln!("{} tiles, {resident} of {charged} B", s.active.len());
            }
            // Losing a worker must leave a stable fallback, not an
            // exception or a never-ending stream of redraw requests.
            let last = s.active.len();
            s.simulate_disconnect();
            s.advance(&d, &tiles, Vec3::X * 9000., Vec3::ZERO, true);
            assert!(s.accounting().3 && !s.pending() && s.active.len() == last);
        });
    }
}
