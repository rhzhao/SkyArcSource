#![allow(dead_code)]
use std::{env,cell::RefCell,ops::Range};
type RenderPipelineStateRef=u8;
struct Tile {far:Range<u32>,active:bool}
struct Geometry {page:usize,facade:bool,scenery:Vec<Tile>,width:u32,len:u32}
struct Programs {facade:u8,option231:Option<(&'static str,u8,&'static str,u8)>}
type Command=(usize,u32,u32,u32,bool);
#[derive(Default)]
struct Encoder {psos:RefCell<Vec<u8>>,draws:RefCell<Vec<Command>>}
impl Encoder{fn set_render_pipeline_state(&self,p:&u8){self.psos.borrow_mut().push(*p)}}
impl Geometry{
 fn main_index_bytes219(&self)->u32{self.width}
 fn draw(&self,e:&Encoder,r:Range<u32>){
    if r.is_empty(){return}
    assert_eq!(self.facade,self.page>0);
    assert_eq!(*e.psos.borrow().last().unwrap(),self.facade as u8);
    assert!(r.start%3==0&&r.end%3==0&&r.end<=self.len);
    e.draws.borrow_mut().push((self.page,r.start,r.end,self.width,false));
 }
}
fn subset(m:&Geometry,e:&Encoder,t:&[Tile],select:impl Fn(&Tile)->bool){
  assert_eq!(m.page,0);
  for tile in t.iter().filter(|t|select(t)){m.draw(e,tile.far.clone())}
}
mod lab{
    use super::*;
    // Entire file is confined to a non-shipping, offline, unit-test copy.
#[cfg(all(test, target_os="macos"))]
pub(super) struct Lab231 {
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
pub(super) fn arm231(mode:&str,capture:bool) {
    assert!(matches!(mode,"F"|"D3CUT"|"TILE"|"HLP"|"P1A"|"P1B"));
    LAB.with(|a|{
        assert!(a.borrow().is_none());
        *a.borrow_mut()=Some(Lab231{mode:mode.to_string(),capture,uses:0,switches:0,pages:0,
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
                m.draw(e,ix.clone());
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

    pub(super) fn invoke(c:&[Geometry],e:&Encoder,p:&Programs,measured:bool)->bool{
        lab231(c,e,p,&0,|t|t.active,true,measured)
    }
}
fn data(path:&str)->Vec<Vec<usize>>{
    std::fs::read_to_string(path).unwrap().lines().skip(1)
      .map(|r|r.split(',').take(5).map(|c|c.parse().unwrap_or(0)).collect()).collect()
}
fn stream(path:&str)->Vec<Command>{
    data(path).into_iter().filter(|x|x[0]==490).map(|x|(x[1],x[2] as u32,x[3] as u32,x[4] as u32,false)).collect()
}
fn main(){
    let case=env::args().nth(1).unwrap();
    let mode=match case.as_str(){"F"|"prime"|"TILE"=>case.as_str(),_=>"D3CUT"};
    let mode=if mode=="prime" {"D3CUT"}else{mode};
    let pts=vec![if case=="camera"{325}else{490}];let period=0;let warm=1;let reps=1;let capture=true;
        if mode == "D3CUT" {
        assert!(pts == [490] && period == 0 && warm == 1 && reps == 1 && capture);
        assert!(env::var_os("SKYARC_MOBILE_BUDGET").is_some());
        assert!(["ATLAS_REFERENCE", "ATLAS_DISTRICTS", "ATLAS_CLAY"]
            .iter().all(|k| env::var_os(k).is_none()));
    }

    let tile=stream("../../r2/expected_tile.csv");
    let f=stream("../../r2/expected_f.csv");
    let cut=stream("../D3CUT.csv");
    let mut city:Vec<_>=(0..23).map(|j|Geometry{page:j,facade:j!=0,scenery:vec![],width:if j==3{2}else{4},len:0}).collect();
    city[0].len=6;city[0].scenery.push(Tile{far:0..6,active:true});
    for x in data("../../r2/replay1/decoded_tiles.csv"){
        let (p,a,b)=(x[0],x[2] as u32,x[3] as u32);
        let active=tile.contains(&(p,a,b,city[p].width,false));
        city[p].len=b;city[p].scenery.push(Tile{far:a..b,active});
    }
    let mut pipes=Programs{facade:1,option231:None};
    match case.as_str(){
        "width"=>city[7].width=2,
        "bounds"=>city[7].scenery[1].far.end+=3,
        "coverage"=>city[7].scenery[4].active=false,
        "tag"=>city[7].facade=false,
        "variant"=>pipes.option231=Some(("HLP",2,"bad",2)),
        "order"=>city[6].scenery[1].active=false,
        _=>{}
    }
    let measured=case!="prime";let read=case!="warm";
    let e=Encoder::default();
    if case=="off"{assert!(!lab::invoke(&city,&e,&pipes,true));println!("original fallthrough");return}
    lab::arm231(mode,read);
    assert!(lab::invoke(&city,&e,&pipes,measured));
    let r=lab::retire231();
    let actual=e.draws.borrow();
    assert_eq!(actual[0],(0,0,6,4,false));
    assert_eq!(*e.psos.borrow(),(0..23).map(|j|u8::from(j!=0)).collect::<Vec<_>>());
    let expected=match case.as_str(){"F"|"prime"=>f,"TILE"=>tile,_=>cut};
    assert_eq!(actual[1..],expected);
    if read&&measured{assert_eq!(r.trace,expected)}else{assert!(r.trace.is_empty())}
    assert_eq!((r.switches,r.uses,r.frames),(0,0,measured as usize));
    println!("full ordered match {} measured={} read={}",expected.len(),measured,read)
}
