use std::ops::Range; use metal::*;use crate::world::Tile;
#[path = "v219.rs"]
pub(super) mod v219;

pub struct MirrorFlags{pub scenery:Box<[bool]>}
pub(super) struct Geometry {pub above_water:MirrorFlags,
    pub(super) gp219_input: [u32; 3],
    pub(super) gp219_packed: [u64; 6],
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

    pub facade: bool,
    // Owned by the same immutable GPU upload. No detached or reusable cache.
    generation219: u64,
    witness219: Option<Buffer>,
    cuts219: Option<Box<([usize; 3], v219::Page)>>,
}
impl Geometry {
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
        Self::v3_emit(enc,&self.v,ty,buf,ix,None)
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

    pub(super) fn v3_emit(e:&RenderCommandEncoderRef,v:&metal::BufferRef,ty:MTLIndexType,
        buf:&metal::BufferRef,ix:Range<u32>,indirect:Option<(&metal::BufferRef,usize,u64)>)->Result<(),&'static str> {
        let width=match ty {MTLIndexType::UInt32=>4u64,MTLIndexType::UInt16=>2u64};
        let offset=u64::from(ix.start)*width;
        if ix.is_empty() || ix.start%3!=0 || ix.end%3!=0 || offset%4!=0
            || u64::from(ix.end)*width>buf.length() || v.length()<24 {
            return Err("invalid indexed witness");
        }
        e.set_vertex_buffer(0,Some(v),0);
        if let Some((args,slot,at))=indirect {
            let _=(args,slot,at);return Err("indirect disabled");
        }else{
            e.draw_indexed_primitives(MTLPrimitiveType::Triangle,ix.len() as u64,ty,buf,offset);
        }
        Ok(())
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
        super::v3::observe_draw(self,width,&ix);
    }
}
// Standalone fixture only. Include inside geometry, independent of VO.
impl Geometry {
    pub(super) fn mirror_original(&self) -> (u32, &metal::BufferRef) {
        let width = match self.index_type {
            metal::MTLIndexType::UInt16 => 2,
            metal::MTLIndexType::UInt32 => 4,
        };
        (width, &self.i)
    }
}
