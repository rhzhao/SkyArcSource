
#![allow(unused)]
use std::{cell::Cell,ops::Range};
mod metal{pub(super) type BufferRef=super::Buffer;}
#[derive(Clone,Copy)]enum MTLIndexType{UInt16,UInt32}
enum MTLPrimitiveType{Triangle}
struct Buffer(usize,u64);
impl Buffer{ fn contents(&self)->*mut std::ffi::c_void{self.0 as *mut _} fn length(&self)->u64{self.1} }
struct RenderCommandEncoderRef(Cell<usize>);
impl RenderCommandEncoderRef{
    fn set_vertex_buffer(&self,_:u64,_:Option<&Buffer>,_:u64){}
    fn hit(&self){self.0.set(self.0.get()+1)}
    fn draw_indexed_primitives(&self,_:MTLPrimitiveType,_:u64,_:MTLIndexType,_:&Buffer,_:u64){self.hit()}
    fn draw_indexed_primitives_indirect(&self,_:MTLPrimitiveType,_:MTLIndexType,_:&Buffer,_:u64,_:&Buffer,_:u64){self.hit()}
}
struct Table;
impl Table{
    fn matches_upload(&self,len:u32,g:u64,w:u32,sizes:[u64;2])->bool{
        g==7 && sizes==[72,len as u64*w as u64]
    }
}
struct Geometry {v:Buffer,i:Buffer,index_type:MTLIndexType,len:u32,witness219:Option<Buffer>,
    generation219:u64,cuts219:Option<Box<([usize;3],Table)>>,facade:bool}
impl Geometry{
        fn witness_indices219(&self) -> (MTLIndexType, &Buffer) {
        match &self.witness219 {
            Some(i) => (MTLIndexType::UInt32, i),
            None => (self.index_type, &self.i),
        }
    }

    #[allow(dead_code)]
    #[must_use = "a failed witness is not a zero-sample result"]
    fn witness_draw219(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>)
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

    fn index_bytes219(&self) -> u32 {
        if self.witness219.is_some() { 4 } else { self.main_index_bytes219() }
    }

    fn main_index_bytes219(&self) -> u32 {
        match self.index_type {
            MTLIndexType::UInt16 => 2,
            MTLIndexType::UInt32 => 4,
        }
    }

    fn generation219(&self) -> u64 {
        self.generation219
    }

    fn v3_emit(e:&RenderCommandEncoderRef,v:&metal::BufferRef,ty:MTLIndexType,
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

    fn v3_indirect(&self, enc: &RenderCommandEncoderRef, ix: Range<u32>, args:&metal::BufferRef,slot:usize,at:u64)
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

}
fn main(){
    let e=RenderCommandEncoderRef(Cell::new(0));
    let storage=[[3u32,1,0,0,0],[3,1,3,0,0]];let args=Buffer(storage.as_ptr() as usize,40);
    let mut m=Geometry{v:Buffer(1,72),i:Buffer(2,12),index_type:MTLIndexType::UInt16,len:6,
        witness219:None,generation219:7,cuts219:Some(Box::new(([1,2,2],Table))),facade:true};
    for range in [0..0,1..3,0..4,0..9,3..6]{
        assert!(m.witness_draw219(&e,range.clone()).is_err());
        assert!(m.v3_indirect(&e,range,&args,0,0).is_err());
    }
    assert_eq!(e.0.get(),0);
    m.witness_draw219(&e,0..6).unwrap();
    m.witness219=Some(Buffer(3,24));
    assert!(m.witness_draw219(&e,3..6).is_err());
    m.cuts219.as_mut().unwrap().0[2]=3;
    m.witness_draw219(&e,3..6).unwrap();
    m.v3_indirect(&e,3..6,&args,1,20).unwrap();
    assert_eq!(e.0.get(),3);
    for offset in [1u64,4,40,u64::MAX-15]{
        assert!(m.v3_indirect(&e,3..6,&args,1,offset).is_err());
    }
    assert!(m.v3_indirect(&e,3..6,&args,1,0).is_err());
    assert!(m.v3_indirect(&e,3..6,&args,0,0).is_err());
    assert!(m.v3_indirect(&e,3..6,&Buffer(0,40),1,20).is_err());
    for col in 0..5 {
        let mut values=storage;
        values[1][col]+=1;
        assert!(m.v3_indirect(&e,3..6,&Buffer(values.as_ptr() as usize,40),1,20).is_err());
    }
    m.generation219=0;
    assert!(m.v3_indirect(&e,3..6,&args,0,0).is_err());
    m.generation219=7;
    m.witness219=Some(Buffer(3,20));
    assert!(m.witness_draw219(&e,0..3).is_err());
    m.cuts219=None;
    assert!(m.v3_indirect(&e,0..3,&args,0,0).is_err());
    assert_eq!(e.0.get(),3);
}
