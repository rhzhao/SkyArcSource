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
    assert!(matches!(mode,"F"|"TILE"|"HLP"|"P1A"|"P1B"));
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
                "F"|"TILE"=>false,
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
            emit(ix);
        }
        assert_eq!(r.pages,22);
        assert!(r.switches<=2);
        if !measured {r.uses=0;r.switches=0;r.pages=0;}
        true
    })
}
