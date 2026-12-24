"""Fault injection against actual generated draw functions with an integer counter."""
import static_check as sc
import subprocess
FAKE=r'''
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
    // WITNESS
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
'''
if __name__=='__main__':
    g=sc.plan(True)['geometry.rs']
    methods=g[g.index('    pub(super) fn witness_indices219'):g.index('    /// Invalidate before any')]+g[g.index('    pub(super) fn v3_emit'):g.index('    pub fn draw(')]
    out=sc.OUT
    (out/'witness.rs').write_text(FAKE.replace('// WITNESS',methods.replace('pub(super) ','')))
    subprocess.run(['rustc','--edition','2021','witness.rs','-o','witness'],cwd=out,check=True)
    subprocess.run([str(out/'witness')],cwd=out,check=True)
    print('Generated direct and indirect witnesses: 3 expected calls, 26 rejected inputs, no fake draw')
