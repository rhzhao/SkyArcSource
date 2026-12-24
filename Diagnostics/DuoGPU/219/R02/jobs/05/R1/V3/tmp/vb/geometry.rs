use std::ops::Range; use metal::*;use crate::world::Tile;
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

    pub facade: bool,
    hiz_solid219: Vec<bool>,
    // Owned by the same immutable GPU upload. No detached or reusable cache.
    cuts219: Option<Box<([usize; 2], v219::Page)>>,
}
impl Geometry {
    pub(super) fn cuts219(&self) -> Option<&v219::Page> {
        let (buffers, table) = self.cuts219.as_deref()?;
        (self.facade
            && *buffers == [self.v.contents() as usize, self.i.contents() as usize]
            && !buffers.contains(&0)
            && table.matches(&self.scenery, self.len))
            .then_some(table)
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
    ) {
        if let (Some(table), Some(view)) = (self.cuts219(), v219::View::new(vp, origin)) {
            table.visit(page, &self.scenery, Some(&view), selected, emit);
        }
    }


    pub(super) fn hiz_query219(&self, first: u32, count: u32, bounds: [f32;6])
        -> super::hiz219::Query {
        super::hiz219::Query {
            bounds,
            opaque_static: self.facade && super::hiz219::trusted(&self.hiz_solid219, first, count),
        }
    }
    // V3 diagnostic only. IndexStart is an element offset in the 20-byte command.
    pub(super) fn v3_indirect(&self,e:&RenderCommandEncoderRef,args:&metal::BufferRef,offset:u64) {
        e.set_vertex_buffer(0, Some(&self.v), 0);
        e.draw_indexed_primitives_indirect(MTLPrimitiveType::Triangle,self.index_type,
            &self.i,0,args,offset);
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
