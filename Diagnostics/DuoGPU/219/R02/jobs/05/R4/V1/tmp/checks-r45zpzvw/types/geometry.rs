//! Geometry and predictive terrain streaming on Metal, with the same vertex
//! layouts, level of detail and budget as the Dev renderer. One worker expands
//! immutable survey data into foreground tiles. Only the caller of
//! [`Stream::advance`] touches the device.
use super::render::buffer;
use crate::world::{self, Mesh, Tile, Vertex, TILE_COUNT};
use bytemuck::Pod;
use glam::Vec3;
use metal::{Buffer, DeviceRef, MTLIndexType, MTLPrimitiveType, RenderCommandEncoderRef};
use std::{
    collections::{HashMap, HashSet},
    ops::Range,
    sync::mpsc::{sync_channel, Receiver, SyncSender, TryRecvError, TrySendError},
};

pub(super) const SLOTS: usize = 168;
pub(super) const DETAIL: f32 = 6400.;
// Every fused district, as in Dev. Forest clearings depend on this mask.
const ATLAS: Option<u8> = Some(127);
const LIMIT: u64 = 112 * 1024 * 1024;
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

#[path = "v219.rs"]
pub(super) mod v219;

pub(super) struct Geometry {
    pub v: Buffer,
    i: Buffer,
    index_type: MTLIndexType,
    /// Records from `glass_start` to the end: the tree instances of a near tile.
    tail: u32,
    pub len: u32,
    pub cut: u32,
    pub glass_start: u32,
    pub casters: Range<u32>,
    pub tiles: Vec<Tile>,
    pub scenery: Vec<Tile>,
    pub above_water: MirrorFlags,
    pub facade: bool,
    // Owned by the same immutable GPU upload. No detached or reusable cache.
    generation219: u64,
    witness219: Option<Buffer>,
    cuts219: Option<Box<([usize; 3], v219::Page)>>,
}
impl Geometry {
    pub fn upload(d: &DeviceRef, m: Mesh) -> Result<Self, String> {
        Self::page(d, m, false)
    }
    pub fn district(d: &DeviceRef, m: Mesh) -> Result<Self, String> {
        let compact = FacadeVertex::supports(&m);
        Self::page(d, m, compact)
    }
    fn page(d: &DeviceRef, m: Mesh, facade: bool) -> Result<Self, String> {
        let count = m.vertices.len();
        use super::lab218::Arm;
        let arm219 = super::lab218::arm();
        let split219 = facade && (matches!(arm219, Arm::VS | Arm::VO)
            || (matches!(arm219, Arm::V) && v219::EDGE_ENABLED));
        let generation219 = if split219 { v219::next_generation() } else { 0 };
        // Witness-only alignment repair. Main, mirror and shadows use the
        // exact same index type, buffer contents and offsets as A.
        let wide_witness219 = facade && matches!(arm219, Arm::VO) && count <= 65536
            && m.scenery.iter().any(|t| t.far.start % 2 != 0);
        let witness219 = if wide_witness219 { store(d, &m.indices).ok() } else { None };
        let above_water = MirrorFlags::new(&m, facade);
        let cuts219 = if split219 && (!wide_witness219 || witness219.is_some()) {
            v219::Page::build(&m.vertices, &m.indices, &m.scenery, generation219, count <= 65536, v219::shore)
        } else {
            None
        };
        let v = if facade {
            pack(d, &m.vertices, FacadeVertex::encode)?
        } else if !m.tiles.is_empty() || !m.scenery.is_empty() {
            pack(d, &m.vertices, SurveyVertex::quantize)?
        } else {
            store(d, &m.vertices)?
        };
        drop(m.vertices);
        let (i, index_type) = if count <= 65536 {
            (pack(d, &m.indices, |&i| i as u16)?, MTLIndexType::UInt16)
        } else {
            (store(d, &m.indices)?, MTLIndexType::UInt32)
        };
        let cuts219 = cuts219.map(|table| {
            let witness = witness219.as_ref().unwrap_or(&i);
            Box::new(([v.contents() as usize, i.contents() as usize, witness.contents() as usize], table))
        });
        Ok(Self {
            v,
            i,
            index_type,
            tail: (count as u32).saturating_sub(m.glass_start),
            len: m.indices.len() as u32,
            cut: m.cut,
            glass_start: m.glass_start,
            casters: m.casters,
            tiles: m.tiles,
            scenery: m.scenery,
            above_water,
            facade,
            generation219,
            witness219,
            cuts219,
        })
    }
    pub(super) fn cuts219(&self) -> Option<&v219::Page> {
        let (buffers, table) = self.cuts219.as_deref()?;
        (self.facade
            && *buffers == [self.v.contents() as usize, self.i.contents() as usize,
                            self.witness_indices219().1.contents() as usize]
            && self.witness_indices219().1.length() == u64::from(self.len) * u64::from(self.index_bytes219())
            && !buffers.contains(&0)
            && table.matches(&self.scenery, self.len, self.generation219, self.main_index_bytes219(),
                             [self.v.length(), self.i.length()]))
            .then_some(table)
    }

    pub(super) fn witness_indices219(&self) -> (MTLIndexType, &Buffer) {
        match &self.witness219 {
            Some(i) => (MTLIndexType::UInt32, i),
            None => (self.index_type, &self.i),
        }
    }

    #[allow(dead_code)]
    #[must_use = "a failed witness is not a zero-sample result"]
    pub(super) fn witness_draw219(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>)
        -> Result<(), &'static str> {
        let (ty, buf) = self.witness_indices219();
        let offset = u64::from(ix.start) * u64::from(self.index_bytes219());
        if ix.is_empty() || ix.start % 3 != 0 || ix.end % 3 != 0
            || ix.end > self.len || offset % 4 != 0 {
            return Err("V1 invalid witness range or alignment");
        }
        let (ids, table) = self.cuts219.as_deref().ok_or("V1 missing witness page")?;
        let width = match ty { MTLIndexType::UInt16 => 2u64, MTLIndexType::UInt32 => 4u64 };
        // The caller preflights all parents once. Recheck the actual immutable
        // bindings here in O(1), including the widened short-page companion.
        if !self.facade || width != u64::from(self.index_bytes219())
            || buf.length() != width * u64::from(self.len)
            || ids.contains(&0)
            || *ids != [self.v.contents() as usize, self.i.contents() as usize, buf.contents() as usize]
            || !table.matches_upload(self.len, self.generation219, self.main_index_bytes219(),
                                     [self.v.length(), self.i.length()]) {
            return Err("V1 stale witness binding or length");
        }
        enc.set_vertex_buffer(0, Some(&self.v), 0);
        enc.draw_indexed_primitives(MTLPrimitiveType::Triangle, ix.len() as u64, ty, buf, offset);
        Ok(())
    }

    pub(super) fn index_bytes219(&self) -> u32 {
        if self.witness219.is_some() { 4 } else { self.main_index_bytes219() }
    }

    pub(super) fn main_index_bytes219(&self) -> u32 {
        match self.index_type {
            MTLIndexType::UInt16 => 2,
            MTLIndexType::UInt32 => 4,
        }
    }

    pub(super) fn generation219(&self) -> u64 {
        self.generation219
    }

    /// Invalidate before any future in-place editor writes any vertex,
    /// index or material. Only a fresh upload can enable culling again.
    #[allow(dead_code)]
    pub(super) fn invalidate219(&mut self) {
        self.generation219 = 0;
        self.cuts219 = None;
        self.witness219 = None;
    }

    /// Optional VO replay. Identical page, uniform, parent and plane tests.
    #[allow(dead_code)]
    pub(super) fn visit219(
        &self,
        page: usize,
        vp: &[f32; 16],
        origin: &[f32; 4],
        selected: impl FnMut(&Tile) -> bool,
        emit: impl FnMut(Range<u32>, v219::Record),
    ) -> bool {
        if let (Some(table), Some(view)) = (self.cuts219(), v219::View::new(vp, origin)) {
            table.visit(page, &self.scenery, Some(&view), selected, emit)
        } else {
            false
        }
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
}
