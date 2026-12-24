#![allow(dead_code,unused_variables)]
use metal::*;
use std::ops::Range;

struct Programs { facade: RenderPipelineState, option231: Option<(&'static str, u8, &'static str, RenderPipelineState)> }
struct Tile { far: Range<u32> }
mod v3 {
    pub(super) fn observe_draw(_: &super::Geometry, _: u64, _: &std::ops::Range<u32>) {}
}
mod render {
    use metal::*;
    pub(super) fn shared(_d: &DeviceRef, _n:u64) -> Result<Buffer,String> { unreachable!() }
}
mod gp219 {
    pub(super) fn crc(data:&[u8]) -> u32 {unreachable!()}
}
mod geometry {
    use super::*;
    pub(super) struct Geometry {
        pub(super) v: Buffer, i: Buffer, pub(super) len: u32, pub(super) facade: bool,
        index_type: MTLIndexType, generation219: u64, witness219: Option<Buffer>,
        cuts219: Option<Box<()>>, pub(super) scenery: Vec<Tile>,
    }
    impl Geometry {
            #[cfg(all(test, target_os="macos"))]
    pub(super) fn d3_main231(&self) -> &Buffer {
        assert!(self.facade && self.len == 1497126 && self.index_type == MTLIndexType::UInt32);
        assert!(self.witness219.is_none() && self.cuts219.is_none() && self.generation219 == 0);
        &self.i
    }


            pub(super) fn main_index_bytes219(&self) -> u32 {
        match self.index_type {
            MTLIndexType::UInt16 => 2,
            MTLIndexType::UInt32 => 4,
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
        super::v3::observe_draw(self,width,&ix);
    }

    }
}
use geometry::Geometry;
mod scene {
    use super::*;
    type Encoder = RenderCommandEncoderRef;
    fn subset(_m: &Geometry, _e: &Encoder, _t:&[Tile],_select:impl Fn(&Tile)->bool) {}
    // Entire file is confined to a non-shipping, offline, unit-test copy.
#[cfg(all(test, target_os="macos"))]
pub(super) struct Lab231 {
    pub index231: Option<D3Index231>,
    mode: String,
    capture: bool,
    pub uses: usize,
    pub switches: usize,
    pub pages: usize,
    pub frames: usize,
    pub trace: Vec<(usize,u32,u32,u32,bool)>,
    pub source: &'static str,
    pub profile: u8,
}
#[cfg(all(test, target_os="macos"))]
thread_local! {
    static LAB: std::cell::RefCell<Option<Lab231>> = const { std::cell::RefCell::new(None) };
}
#[cfg(all(test, target_os="macos"))]
pub(super) fn arm231(mode:&str,capture:bool,index231:Option<D3Index231>) {
    assert!(index231.is_none() || (mode == "D3CUT" && capture));
    assert!(matches!(mode,"F"|"D3CUT"|"TILE"|"HLP"|"P1A"|"P1B"));
    LAB.with(|a|{
        assert!(a.borrow().is_none());
        *a.borrow_mut()=Some(Lab231{index231,mode:mode.to_string(),capture,uses:0,switches:0,pages:0,
            frames:0,trace:Vec::with_capacity(1024),source:"",profile:0});
    });
}
#[cfg(all(test, target_os="macos"))]
pub(super) fn retire231()->Lab231 {LAB.with(|a|a.borrow_mut().take().unwrap())}
#[cfg(all(test, target_os="macos"))]
fn lab231(city:&[Geometry], e:&Encoder, pipes:&Programs, town:&RenderPipelineStateRef,
          select:impl Fn(&Tile)->bool, enabled:bool,measured:bool)->bool {
    LAB.with(|cell|{
        let mut borrow=cell.borrow_mut();
        let Some(r)=borrow.as_mut() else {return false};
        assert!(enabled && city.len()==23);
        if measured {assert_eq!(r.frames,0); r.frames+=1;}
        // First-use initialization uses the same PSO, but no initialization sample enters the trace.
        if !measured {assert_eq!(r.frames,0);}
        let extra=matches!(r.mode.as_str(),"HLP"|"P1A"|"P1B");
        assert_eq!(extra,pipes.option231.is_some());
        if let Some((tag,lib,src,_))=pipes.option231.as_ref(){
            assert_eq!(*tag, if r.mode=="HLP" {"HLP"} else {"FC"});
            r.source=src;r.profile=*lib;
        }
        let d3cut = measured && r.mode == "D3CUT";
        if d3cut {
            let source = &city[7];
            assert!(source.facade && source.len == 1497126 && source.main_index_bytes219() == 4);
            assert_eq!(source.scenery.len(), 15);
            assert_eq!(source.scenery[1].far, 170763..379401);
            assert_eq!(source.scenery[2].far, 379401..565695);
            assert!(source.scenery.iter().all(&select));
        }
        let mut prev=None;
        for (page,m) in city.iter().enumerate() {
            assert_eq!(m.facade,page!=0);
            if page==0 {
                e.set_render_pipeline_state(town);
                subset(m,e,&m.scenery,&select);continue
            }
            let alt=match r.mode.as_str() {
                "P1A"=>(13..=17).contains(&page),
                "P1B"=>page!=19,
                "HLP"=>true,
                "F"|"D3CUT"|"TILE"=>false,
                _=>unreachable!(),
            };
            r.pages+=1;
            if prev.is_some_and(|v|v!=alt){r.switches+=1;}
            prev=Some(alt);
            let chosen=if alt {&pipes.option231.as_ref().unwrap().3} else {&pipes.facade};
            e.set_render_pipeline_state(chosen);
            let split=r.mode=="TILE";
            let mut emit=|ix:Range<u32>| {
                if ix.is_empty(){return}
                assert!(ix.start%3==0 && ix.end%3==0 && ix.end<=m.len);
                if d3cut && page == 7 && ix.start == 379401 && r.index231.is_some() {
                    assert!(r.capture && !alt);
                    let ordinal = r.trace.len();
                    r.index231.as_mut().unwrap().issue(m,e,&ix,ordinal);
                } else {
                    m.draw(e,ix.clone());
                }
                if alt {r.uses+=1}
                if measured && r.capture { r.trace.push((page,ix.start,ix.end,m.main_index_bytes219(),alt)); }
            };
            let mut ix=0..0;
            for t in m.scenery.iter().filter(|t|select(t)) {
                if split {emit(t.far.clone());continue}
                if ix.end != t.far.start {
                    emit(ix);ix=t.far.clone()
                } else {ix.end=t.far.end;}
            }
            if d3cut && page == 7 {
                assert_eq!(ix, 0..1497126);
                emit(0..379401);
                emit(379401..1497126);
            } else {
                emit(ix);
            }
        }
        if d3cut && r.capture {
            assert_eq!(r.trace.len(), 22);
            assert_eq!(r.trace[7], (7, 0, 379401, 4, false));
            assert_eq!(r.trace[8], (7, 379401, 1497126, 4, false));
        }
        assert_eq!(r.pages,22);
        assert!(r.switches<=2);
        if !measured {r.uses=0;r.switches=0;r.pages=0;}
        true
    })
}

// D3/R4. Reuse one dedicated shared allocation after every preceding command completed.
// The original upload, all vertex data and all non-target draws remain untouched.
#[cfg(all(test, target_os="macos"))]
pub(super) struct D3Index231 {
    original: Buffer,
    vertex: Buffer,
    scratch: Buffer,
    rep: usize,
    issued: Option<(bool, u64)>,
}
#[cfg(all(test, target_os="macos"))]
impl D3Index231 {
    const OFF: usize = 379401 * 4;
    const SIZE: usize = 1497126 * 4;
    const VERT: usize = 1000002 * 24;
    const SEQ: [char; 6] = ['O','S','Z','Z','S','O'];

    pub(super) fn new(d: &DeviceRef, m: &Geometry) -> Self {
        Self {
            original: m.d3_main231().clone(),
            vertex: m.v.clone(),
            scratch: super::render::shared(d, Self::SIZE as u64).expect("D3 shared scratch"),
            rep: 0,
            issued: None,
        }
    }
    fn ptr(buf: &Buffer, n: usize) -> *mut u8 {
        assert_eq!(buf.storage_mode(), MTLStorageMode::Shared);
        assert_eq!(buf.length(), n as u64);
        let p = buf.contents().cast::<u8>();
        assert!(!p.is_null());
        p
    }
    fn owner(&self, m: &Geometry) {
        assert!(std::ptr::eq(&*self.original, &**m.d3_main231()));
        assert!(std::ptr::eq(&*self.vertex, &*m.v));
    }
    fn arm(&self) -> char { Self::SEQ[self.rep - 1] }
    pub(super) fn stage(&mut self, m: &Geometry, rep: usize) {
        assert!(rep == self.rep + 1 && rep <= 6 && self.issued.is_none());
        self.owner(m);
        self.rep = rep;
        let src = Self::ptr(&self.original, Self::SIZE);
        let dst = Self::ptr(&self.scratch, Self::SIZE);
        let vb = Self::ptr(&self.vertex, Self::VERT);
        let outside = |p: *mut u8, n: usize| {
            (p as usize).checked_add(n).unwrap() <= dst as usize
                || (dst as usize).checked_add(Self::SIZE).unwrap() <= p as usize
        };
        assert!(outside(src, Self::SIZE) && outside(vb, Self::VERT));
        let z = self.arm() == 'Z';
        let (head, tail) = if z { (Self::SIZE-Self::OFF, 0) } else { (0, Self::OFF) };
        // SAFETY: shared immutable source, fresh nonaliasing destination, exact sizes
        // checked above. Prior user waited for completion. Both parts are initialized.
        unsafe {
            std::ptr::copy_nonoverlapping(src, dst.add(head), Self::OFF);
            std::ptr::copy_nonoverlapping(src.add(Self::OFF), dst.add(tail), Self::SIZE-Self::OFF);
        }
        self.check_bytes();
    }
    fn check_bytes(&self) -> [u32; 4] {
        use super::gp219::crc;
        let n = Self::SIZE - Self::OFF;
        // SAFETY: only called after full initialization and outside in-flight work.
        let (src, copy, v) = unsafe {
            (std::slice::from_raw_parts(Self::ptr(&self.original, Self::SIZE), Self::SIZE),
             std::slice::from_raw_parts(Self::ptr(&self.scratch, Self::SIZE), Self::SIZE),
             std::slice::from_raw_parts(Self::ptr(&self.vertex, Self::VERT), Self::VERT))
        };
        let z = self.arm() == 'Z';
        let (h, t) = if z { (n, 0) } else { (0, Self::OFF) };
        assert!(copy[h..h+Self::OFF] == src[..Self::OFF]);
        assert!(copy[t..t+n] == src[Self::OFF..]);
        let sums = [crc(src), crc(&src[Self::OFF..]), crc(copy), crc(v)];
        assert_eq!(sums, [749304532, 1680489433, if z { 3502568216 } else { 749304532 }, 4167147352]);
        sums
    }
    fn issue(&mut self, m: &Geometry, e: &Encoder, ix: &Range<u32>, ordinal: usize) {
        assert!(self.issued.is_none() && ordinal == 8 && *ix == (379401..1497126));
        self.owner(m);
        let use_copy = self.arm() != 'O';
        let index = if use_copy { &self.scratch } else { m.d3_main231() };
        let offset = if self.arm() == 'Z' { 0 } else { Self::OFF as u64 };
        assert_eq!(ix.len(), 1117725);
        assert!(offset + ix.len() as u64 * 4 <= index.length() && offset % 4 == 0);
        e.set_vertex_buffer(0, Some(&m.v), 0);
        e.draw_indexed_primitives(MTLPrimitiveType::Triangle, ix.len() as u64,
            MTLIndexType::UInt32, index, offset);
        super::v3::observe_draw(m, 4, ix);
        self.issued = Some((std::ptr::eq(&**index, &*self.scratch), offset));
    }
    pub(super) fn finish(&mut self, m: &Geometry, rep: usize, out: &mut impl std::io::Write) {
        self.owner(m);
        assert_eq!(self.rep, rep);
        let arm = self.arm();
        let (copy, off) = self.issued.take().expect("missing D3 binding");
        assert_eq!((copy,off), (arm!='O', if arm=='Z' {0} else {1517604}));
        let [src, suffix, scratch, vb] = self.check_bytes();
        writeln!(out,"490,{rep},{arm},7,8,379401,1497126,1117725,4,{},0,{off},5988504,{src},{suffix},{scratch},{vb}",u8::from(copy)).unwrap();
    }
}

}
struct Scene { planar_encoded: bool }
impl Scene {
    fn uploaded(&self) -> (u32,u64) { unreachable!() }
    fn v3_city(&self) -> &[Geometry] { unreachable!() }
}
mod review {
    use std::{env,fs,io::Write};
    use super::*;
    fn check(s:&mut Scene,d:Device,dir: &std::path::Path, pts:Vec<usize>, period:u8, warm:usize, reps:usize, capture:bool) {
            let mode=env::var("SKYARC_LAB_GATE").unwrap_or_else(|_|String::from("F"));
    let relocate = match env::var_os("SKYARC_D3_RELOC") {
        None => false,
        Some(key) => {
            assert!(key == "1" && mode == "D3CUT");
            assert!(env::var("SKYARC_MOBILE_BUDGET").as_deref() == Ok("1"));
            true
        }
    };
    if mode == "D3CUT" {
        assert!(pts == [490] && period == 0 && warm == 1 && reps == (if relocate {6} else {1}) && capture);
        assert!(env::var_os("SKYARC_MOBILE_BUDGET").is_some());
        assert!(["ATLAS_REFERENCE", "ATLAS_DISTRICTS", "ATLAS_CLAY"]
            .iter().all(|k| env::var_os(k).is_none()));
    }
    let mut bindings = relocate.then(|| {
        let mut f = fs::File::create_new(dir.join("d3binding.csv")).unwrap();
        writeln!(f,"serial,rep,arm,page,draw0,first_index,end_index,index_count,index_bytes,copy,vb_offset,ib_offset,staged_bytes,ib_crc32,rear_crc32,scratch_crc32,vb_crc32").unwrap();
        f
    });

                    let mut job: Option<super::scene::D3Index231> = None;

        for rep in 0..(warm+reps) {
            let mut block=||{
                                    if relocate && rep >= warm {
                        let page = &s.v3_city()[7];
                        if rep == warm { job = Some(super::scene::D3Index231::new(&d, page)); }
                        job.as_mut().unwrap().stage(page, rep);
                    }
                    super::scene::arm231(&mode,capture && rep>=warm,job.take());

                                    let mut state=super::scene::retire231();
                    if relocate && rep >= warm {
                        assert!(state.trace.len()==22 && state.pages==22 && state.uses==0 && state.switches==0);
                        assert!(s.planar_encoded && s.uploaded() == (0,0));
                        let mut done = state.index231.take().unwrap();
                        done.finish(&s.v3_city()[7], rep, bindings.as_mut().unwrap());
                        job = Some(done);
                    } else {
                        assert!(state.index231.is_none());
                    }
                    assert_eq!(state.frames,1);

                for (page,lo,hi,bytes,alt) in state.trace {assert!(page>0);}
            };
            block();
        }
    }
}
