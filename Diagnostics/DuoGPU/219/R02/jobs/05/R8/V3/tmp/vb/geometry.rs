use std::ops::Range; use metal::*;use crate::world::Tile;
#[path = "v219.rs"]
pub(super) mod v219;

pub(super) struct Geometry {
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
    hiz_solid219: super::hiz219::Targets219,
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
        self.hiz_solid219 = Default::default();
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


    pub(super) fn hiz_ready219(&self) -> bool {
        self.facade && self.cuts219().is_some()
            && self.hiz_solid219.widths_valid([self.main_index_bytes219(), self.index_bytes219()])
            && self.hiz_solid219.matches(self.generation219(), self.len)
    }

    pub(super) fn hiz_query219(&self, first: u32, count: u32, bounds: [f32;6])
        -> super::hiz219::Query {
        self.hiz_solid219.query(if self.facade { self.generation219() } else { 0 },
            self.len, [self.main_index_bytes219(), self.index_bytes219()], first, count, bounds)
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
            if args.contents().is_null() || args.length()%20!=0
                || (slot as u64).checked_mul(20)!=Some(at)
                || at.checked_add(20).is_none_or(|end|end>args.length()) {
                return Err("invalid static argument binding")
            }
            // SAFETY: private immutable CPU-written full/control buffer only.
            // The GPU-written proposal buffer never enters this interface.
            let words=unsafe{args.contents().cast::<[u32;5]>().add(slot).read_unaligned()};
            if words != [ix.end-ix.start,1,ix.start,0,0] {
                return Err("static argument differs from expected index range")
            }
            e.draw_indexed_primitives_indirect(MTLPrimitiveType::Triangle,ty,buf,0,args,at);
        }else{
            e.draw_indexed_primitives(MTLPrimitiveType::Triangle,ix.len() as u64,ty,buf,offset);
        }
        Ok(())
    }

    pub(super) fn v3_indirect(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>, args:&metal::BufferRef,slot:usize,at:u64)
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
        Self::v3_emit(enc,&self.v,ty,buf,ix,Some((args,slot,at)))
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
