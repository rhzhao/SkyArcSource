// CPU-only trace of the unchanged 218 submission methods and a local model.
// Metal API names here are stand-ins which only store the effective arguments.
use std::{cell::{Cell, RefCell}, io::{self,BufRead}, ops::Range};
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum MTLIndexType { UInt16, UInt32 }
enum MTLPrimitiveType { Triangle }
type RenderPipelineStateRef = u32;
type RenderCommandEncoderRef = Encoder;
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Buffer { page:u64, generation:u64, label:u64 }
#[derive(Debug, PartialEq, Eq)]
struct Call {
    pass:u64, encoder:u64, pipeline:u32, slot:Option<(Buffer,u64)>,
    indices:Buffer, width:MTLIndexType, count:u64, byte_offset:u64,
}
#[derive(Default)]
struct Encoder {
    pass:u64, id:u64, pipeline:Cell<u32>, slot:Cell<Option<(Buffer,u64)>>,
    bindings:Cell<u64>, draws:RefCell<Vec<Call>>, switches:RefCell<Vec<u32>>,
}
impl Encoder {
    fn set_render_pipeline_state(&self,p:&u32) {
        self.pipeline.set(*p);
        self.switches.borrow_mut().push(*p);
    }
    fn set_vertex_buffer(&self,n:u32,b:Option<&Buffer>,offset:u64) {
        assert_eq!(n,0);
        self.slot.set(b.map(|b|(*b,offset)));
        self.bindings.set(self.bindings.get()+1);
    }
    fn draw_indexed_primitives(&self,_:MTLPrimitiveType,count:u64,width:MTLIndexType,i:&Buffer,byte_offset:u64) {
        assert!(count>0 && count%3==0);
        self.draws.borrow_mut().push(Call{pass:self.pass,encoder:self.id,pipeline:self.pipeline.get(),
            slot:self.slot.get(),indices:*i,width,count,byte_offset});
    }
}
#[derive(Default)]
struct Scope { bound:bool }
impl Scope {
    // Deliberately has no global, cross-page, pass or frame key.
    fn end(&mut self) {self.bound=false;}
}
struct Tile { far:Range<u32>, selected:bool }
struct Geometry { v:Buffer, i:Buffer, index_type:MTLIndexType }
impl Geometry {
    fn page(page:u64,generation:u64,width:u64)->Self {
        assert!(generation>0);
        Self{v:Buffer{page,generation,label:1},i:Buffer{page,generation,label:2},
            index_type:match width{2=>MTLIndexType::UInt16,4=>MTLIndexType::UInt32,_=>panic!()}}
    }
    // ORIGINAL_DRAW
    // DELAYED_DRAW
}
mod world {
    pub(crate) mod survey {
        use crate::{Range,Tile};
        // MIRROR_RUNS
    }
}
// ORIGINAL_SUBSET
// DELAYED_SUBSET
// ORIGINAL_REFLECT
// DELAYED_REFLECT

fn check_controls() {
    let m=Geometry::page(3,7,2);
    let always=|_:&Tile|true;
    let a=Encoder::default();
    let b=Encoder::default();
    let tiles=[Tile{far:0..3,selected:true},Tile{far:3..6,selected:false},Tile{far:6..9,selected:true}];
    delayed_subset(&m,&b,&[],always);
    delayed_subset(&m,&b,&tiles,|_|false);
    assert_eq!(b.bindings.get(),0);
    // A nonempty separated subset binds once, each independent visit starts over.
    for _ in 0..2 {
        subset(&m,&a,&tiles,|t|t.selected);
        delayed_subset(&m,&b,&tiles,|t|t.selected);
    }
    assert_eq!(*a.draws.borrow(),*b.draws.borrow());
    assert_eq!((a.bindings.get(),b.bindings.get()),(4,2));
    assert_eq!(b.draws.borrow()[1].byte_offset,12);
    // Synthetic mirror only. Each dry/wet change starts a fresh binding scope.
    let a=Encoder::default();
    let b=Encoder::default();
    reflected_runs(&m,&a,&tiles,&[true,false,true],&11,&22,always);
    delayed_reflected_runs(&m,&b,&tiles,&[true,false,true],&11,&22,always);
    assert_eq!(*a.draws.borrow(),*b.draws.borrow());
    assert_eq!(*b.switches.borrow(),vec![11,22,11]);
    assert_eq!(b.bindings.get(),3);
    assert_eq!(b.draws.borrow()[1].byte_offset,6);
    println!("empty visits=0 binds; two visits=2 binds/4 draws; synthetic dry-wet-dry=3 binds, pipeline 11/22/11, u16 byte offset 6");
    // Unknown ownership before encoding: preserve the original path in full.
    // Failure after the first draw: appending the original would double-draw
    // an already emitted prefix. Drop the private attempt and use a fresh pass.
    let base=Encoder::default();
    subset(&m,&base,&tiles,|t|t.selected);
    let interrupted=Encoder::default();
    m.delayed(&interrupted,&mut Scope::default(),0..3);
    subset(&m,&interrupted,&tiles,|t|t.selected);
    assert_ne!(*interrupted.draws.borrow(),*base.draws.borrow());
    assert_eq!(interrupted.draws.borrow().len(),3);
    let fresh=Encoder::default();
    subset(&m,&fresh,&tiles,|t|t.selected);
    assert_eq!(*fresh.draws.borrow(),*base.draws.borrow());
    assert_eq!(fresh.bindings.get(),2);
    println!("partial + A tail duplicates prefix, only fresh A replay matches; no reuse of discarded bindings");
    for hazard in ["cover-bytes","aircraft","offset","new-page","new-generation","encoder","pass","pipeline","unknown"] {
        for safe in [false,true] {
            let e=Encoder::default();
            let mut scope=Scope::default();
            m.delayed(&e,&mut scope,0..3);
            let other=Geometry::page(if hazard=="new-page"{4}else{3},
                if hazard=="new-generation"{8}else{7},2);
            let e2=Encoder{pass:u64::from(hazard=="pass"),id:u64::from(hazard=="encoder"),..Default::default()};
            let next=if matches!(hazard,"pass"|"encoder") {&e2} else {&e};
            match hazard {
                "cover-bytes"=>next.slot.set(None),
                "aircraft"|"unknown"=>next.set_vertex_buffer(0,Some(&Buffer{page:999,generation:1,label:3}),0),
                "offset"=>next.set_vertex_buffer(0,Some(&m.v),32),
                "pipeline"=>next.set_render_pipeline_state(&27),
                _=>()
            }
            let previous=next.bindings.get();
            if safe {scope.end();}
            if safe && hazard=="unknown" { other.draw(next,3..6) }
            else {other.delayed(next,&mut scope,3..6)}
            let trace=next.draws.borrow();
            let last=trace.last().unwrap();
            let same=last.slot==Some((other.v,0));
            assert_eq!(same,safe || hazard=="pipeline");
            assert_eq!(next.bindings.get()-previous,u64::from(safe));
            assert_eq!((last.indices,last.byte_offset,last.count),(other.i,6,3));
        }
        if hazard=="pipeline" {
            println!("pipeline: no observed slot drift, still rebind at each mode switch");
        } else {
            println!("{}: stale-scope counterexample detected, boundary reset or fallback restores original",hazard);
        }
    }
}
fn main() {
    if std::env::args().nth(1).as_deref()==Some("controls"){return check_controls()}
    let mut pages=0;
    let mut previous=None;
    for row in io::stdin().lock().lines() {
        let row=row.unwrap();
        let mut fields=row.split_ascii_whitespace();
        let mut number=|| fields.next().unwrap().parse::<u64>().unwrap();
        let serial=number();
        let page=number();
        let generation=number();
        let width=number();
        let mask=number();
        let mut cursor=0;
        let tiles=fields.enumerate().map(|(j,x)| {
            let end=x.parse::<u32>().unwrap();
            assert!(end>cursor && end%3==0 && j<64);
            let tile=Tile{far:cursor..end,selected:mask&(1u64<<j)!=0};
            cursor=end;
            tile
        }).collect::<Vec<_>>();
        assert!(tiles.len()<64 && mask>>tiles.len()==0);
        assert_eq!((serial,page),(pages/22+1,pages%22+1));
        if page==1 { previous=None; }
        let m=Geometry::page(page,generation,width);
        let fresh=||Encoder {id:serial,pass:1,..Default::default()};
        let (a,b)=(fresh(),fresh());
        // Carry the last effective slot across calls on this frame's encoder.
        // Each visit must create its *own* fresh binding scope even if empty.
        a.slot.set(previous);
        b.slot.set(previous);
        a.set_render_pipeline_state(&1);
        b.set_render_pipeline_state(&1);
        subset(&m,&a,&tiles,|t|t.selected);
        delayed_subset(&m,&b,&tiles,|t|t.selected);
        assert_eq!(a.slot.get(),b.slot.get());
        if mask==0 {assert_eq!(b.slot.get(),previous);}
        previous=b.slot.get();
        let draws=a.draws.borrow();
        assert_eq!(*draws,*b.draws.borrow());
        assert_eq!(a.bindings.get(),draws.len() as u64);
        assert_eq!(b.bindings.get(),u64::from(!draws.is_empty()));
        print!("{serial} {page} {} {}",a.bindings.get(),b.bindings.get());
        for d in draws.iter(){
            assert_eq!(d.slot,Some((m.v,0)));
            assert_eq!(d.indices,m.i);
            assert_eq!(d.width,m.index_type);
            assert_eq!(d.byte_offset%width,0);
            print!(" {}:{}",d.byte_offset/width,d.count);
        }
        println!();
        pages+=1;
    }
    assert_eq!(pages,690*22);
}
