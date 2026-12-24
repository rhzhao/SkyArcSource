// Runs the patched lab231 and review rows on the CPU with recorded pages and draws.
// `--cfg real` swaps in the metal crate types, for type checking only.
// @NAME@ lines are replaced by text cut from the patched host files.
#![allow(dead_code, unused_imports, unused_variables, unexpected_cfgs)]
#[cfg(real)]
#[macro_use]
extern crate objc;
mod metal_types {
    #[cfg(real)]
    pub use metal::{Buffer, MTLIndexType, RenderCommandEncoderRef, RenderPipelineState, RenderPipelineStateRef};
    #[cfg(not(real))]
    pub use fake::*;
    #[cfg(not(real))]
    mod fake {
        #[derive(Clone, Copy, PartialEq)]
        pub enum MTLIndexType { UInt16, UInt32 }
        pub struct Buffer(pub Vec<u8>);
        impl Buffer {
            pub fn contents(&self) -> *mut std::ffi::c_void { self.0.as_ptr() as *mut _ }
            pub fn length(&self) -> u64 { self.0.len() as u64 }
        }
        /// Numbers 10 to 89 stand for pipelines that were compiled safe.
        #[derive(Clone)]
        pub struct RenderPipelineState(pub u8);
        impl RenderPipelineState { pub fn label(&self) -> &str { if (10..90).contains(&self.0) { "facade_vs + facade_fs [safe]" } else { "facade_vs + facade_fs" } } }
        pub type RenderPipelineStateRef = RenderPipelineState;
        /// (bound pipeline, first index, end index) per draw, and every bind.
        #[derive(Default)]
        pub struct RenderCommandEncoderRef { pub draws: std::cell::RefCell<Vec<(u8, u32, u32)>>, pub binds: std::cell::RefCell<Vec<u8>> }
        impl RenderCommandEncoderRef { pub fn set_render_pipeline_state(&self, p: &RenderPipelineState) { self.binds.borrow_mut().push(p.0); } }
    }
}
mod geometry {
    use crate::metal_types::*;
    use std::ops::Range;
    #[path = "/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2/jobs/E1/r3/tmp/selftest-gz7_4v48/host/graphics/src/apple/mac_clean.rs"]
    pub(crate) mod mac_clean;
    pub struct Tile { pub far: Range<u32> }
    pub struct Mesh { pub indices: Vec<u32> }
    pub struct Geometry {
        pub facade: bool, pub len: u32, pub width: u32, pub scenery: Vec<Tile>,
        pub packed231: (usize, usize, u32, u32, u128, bool, usize, usize),
        pub clean231: Option<mac_clean::Choice>,
    }
    impl Geometry {
        pub fn main_index_bytes219(&self) -> u32 { self.width }
        #[cfg(not(real))]
        pub fn draw(&self, e: &RenderCommandEncoderRef, ix: Range<u32>) {
            if ix.is_empty() { return; }
            e.draws.borrow_mut().push((*e.binds.borrow().last().unwrap(), ix.start, ix.end));
        }
        #[cfg(real)]
        pub fn draw(&self, _: &RenderCommandEncoderRef, _: Range<u32>) {}
    }
    pub struct Upload { pub clean231: Option<mac_clean::Choice> }
    pub fn upload(facade: bool, v: Buffer, i: Buffer, index_type: MTLIndexType, count: usize, m: Mesh) -> Upload {
        Upload {
            clean231: (facade && mac_clean::requested()).then(|| {
                // The same immutable bytes, whose lengths packed231 just checked.
                let nb=if index_type==MTLIndexType::UInt16 {2}else{4};
                let vert=unsafe {std::slice::from_raw_parts(v.contents().cast::<u8>(),count*24)};
                let idx=unsafe {std::slice::from_raw_parts(i.contents().cast::<u8>(),nb*m.indices.len())};
                let choice=mac_clean::choose(vert,idx,nb);
                let (label,ns)=mac_clean::Choice::label(Some(choice));
                eprintln!("MAC_CLEAN,{count},{},{label},{ns}",m.indices.len());
                choice
            }),

        }
    }
}
mod pipeline {
    #[path = "/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2/jobs/E1/r3/tmp/selftest-gz7_4v48/host/graphics/src/apple/mac_multi.rs"]
    pub(crate) mod mac_multi;
    #[path = "/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2/jobs/E1/r3/tmp/selftest-gz7_4v48/host/graphics/src/apple/mac_period.rs"]
    pub(crate) mod mac_period;
    use crate::metal_types::RenderPipelineState as Pipe;
    #[cfg(not(real))]
    #[derive(Clone)]
    pub struct Multi231 { pub profile: u8, pub text: &'static str, pub digest: &'static str, pub rules: Vec<mac_multi::Rule>, pub pipes: Vec<Pipe> }
    pub type Extra = (&'static str, u8, &'static str, Pipe);
    pub(crate) struct Programs { pub option231: Option<Extra>, pub multi231: Option<Multi231>, pub safe231: Option<Pipe>, pub facade: Pipe }
    #[cfg(not(real))]
    pub(crate) const SAFE231: &str = " [safe]";
    #[cfg(not(real))]
    pub(crate) fn safe231() -> bool { mac_period::math(std::env::var_os("MAC_MATH"), std::env::var_os("SKYARC_READ")).unwrap_or_else(|e| panic!("{e}")) }
    #[cfg(real)]
    pub(crate) use real::{Multi231, safe231, SAFE231};
    #[cfg(real)]
    mod real {
        use metal::*;
        use super::{mac_multi, mac_period};
        type Pipe = RenderPipelineState;
        use crate::pipeline_host as host;
        const COLOR: MTLPixelFormat = MTLPixelFormat::BGRA8Unorm_sRGB;
        const DEPTH: MTLPixelFormat = MTLPixelFormat::Depth32Float;
        const CLOUD: MTLPixelFormat = MTLPixelFormat::RGBA16Float;
        fn descriptors(_: &str) -> Option<&VertexDescriptorRef> { None }
pub(crate) const SAFE231:&str=" [safe]";
#[cfg(all())]
pub(crate) fn safe231()->bool {
    use std::env::var_os;
    mac_period::math(var_os("MAC_MATH"),var_os("SKYARC_READ")).unwrap_or_else(|e|panic!("{e}"))
}
/// mathMode (0 safe, 1 relaxed, 2 fast) and mathFloatingPointFunctions (0 fast, 1 precise), read back
/// from the options. metal 0.31 has no wrapper. Needs macOS 15, older systems stop here.
#[cfg(all())]
fn record231(name:&str,want:&str,sha:&str,o:&CompileOptionsRef)->(isize,isize){
    use objc::{msg_send,sel,sel_impl};
    let has:[objc::runtime::BOOL;2]=unsafe{[msg_send![o,respondsToSelector:sel!(setMathMode:)],
        msg_send![o,respondsToSelector:sel!(setMathFloatingPointFunctions:)]]};
    assert!(has.iter().all(|&b|b!=objc::runtime::NO),"MAC_MATH: this Metal has no mathMode");
    if want=="safe" {
        let _:()=unsafe{msg_send![o,setMathMode:0isize]};
        let _:()=unsafe{msg_send![o,setMathFloatingPointFunctions:1isize]};
    }
    let got:(isize,isize)=unsafe{(msg_send![o,mathMode],msg_send![o,mathFloatingPointFunctions])};
    eprintln!("MAC_MATH,{name},{want},{sha},{},{}",got.0,got.1);
    got
}
/// Unchanged default options, unless safe math was requested.
#[cfg(all())]
fn options231(safe:bool,name:&str,sha:&str)->CompileOptions {
    let o=CompileOptions::new();
    if safe {assert_eq!(record231(name,"safe",sha,&o),(0,1),"MAC_MATH: options were not accepted");}
    o
}
/// The F fragment again, compiled safe, with the vertex function of the original library.
#[cfg(all())]
fn base231(d:&DeviceRef,base:&LibraryRef,src:&str,rt:bool)->Result<Option<Pipe>,String>{
    if !safe231() || !rt || src!=F231[usize::from(period231())] {return Ok(None)}
    let sha=source_digest::sha256_hex(src.as_bytes());
    // What the original library was compiled with: the same untouched options.
    record231("original","default",&sha,&CompileOptions::new());
    let lib=d.new_library_with_source(src,&options231(true,"F",&sha))?;
    Ok(Some(make231(&lib,None,d,base,"facade_vs","facade_fs",false,false,true)?))
}
#[cfg(all())]
fn make231(other:&LibraryRef, fc:Option<FunctionConstantValues>, d: &DeviceRef, lib: &LibraryRef, vs: &str, fs: &str, alpha: bool, probe: bool, safe: bool)
    -> Result<Pipe, String> {
    let p = RenderPipelineDescriptor::new();
    p.set_label(&format!("{vs} + {fs}{}",if safe {SAFE231} else {""}));
    p.set_vertex_function(Some(&*lib.get_function(vs, None)?));
    p.set_vertex_descriptor(descriptors(vs));
    if !matches!(fs, "cloud_fs" | "shock_fs" | "fs" | "compose_fs") {
        p.set_depth_attachment_pixel_format(DEPTH);
    }
    if !fs.is_empty() {
        p.set_fragment_function(Some(&*other.get_function(fs, fc)?));
    }
    if !fs.is_empty() && !matches!(fs, "leaf_fs" | "solar_depth") {
        let a = p.color_attachments().object_at(0).unwrap();
        a.set_pixel_format(if probe {
            crate::gp219::FORMAT
        } else if matches!(fs, "cloud_fs" | "shock_fs") {
            CLOUD
        } else {
            COLOR
        });
        if alpha {
            use MTLBlendFactor::*;
            a.set_blending_enabled(true);
            a.set_source_rgb_blend_factor(
                if matches!(fs, "plume_fs" | "glass_fs" | "windscreen_fs") {
                    One
                } else {
                    SourceAlpha
                },
            );
            a.set_destination_rgb_blend_factor(if fs == "plume_fs" {
                One
            } else {
                OneMinusSourceAlpha
            });
            a.set_source_alpha_blend_factor(One);
            a.set_destination_alpha_blend_factor(OneMinusSourceAlpha);
        }
    }
    d.new_render_pipeline_state(&p)
        .map_err(|e| format!("{vs} + {fs}: {e}"))
}
#[cfg(all())]
const F231:[&str;2]=[include_str!("bench219/F/daylight.metal"),include_str!("bench219/F/clear_dusk.metal")];
/// Never defaulted: a missing or misspelled period stops the test.
#[cfg(all())]
pub(crate) fn period231()->u8 {
    mac_period::period(std::env::var_os("SKYARC_PERIOD")).unwrap_or_else(|e|panic!("{e}"))
}
/// Refuses a facade library of the wrong or an unknown period before Metal compiles it.
#[cfg(all())]
fn admit231(name:&str,text:&str,sha:&str,period:u8){
    let path=std::env::var("MAC_LINEAGE").unwrap_or_else(|e|panic!("MAC_PERIOD {name}: MAC_LINEAGE: {e}"));
    assert!(path.starts_with('/'),"MAC_PERIOD {name}: MAC_LINEAGE must be absolute");
    let list=std::fs::read_to_string(&path).unwrap_or_else(|e|panic!("MAC_PERIOD {name}: {path}: {e}"));
    let found=mac_period::admit(text,sha,period,F231[0],F231[1],&list,source_digest::sha256_hex)
        .unwrap_or_else(|e|panic!("MAC_PERIOD {name}: {e}"));
    let [a,b,c]=found.live;
    eprintln!("MAC_PERIOD,{name},{period},{sha},{},{a},{b},{c},{},{}",source_digest::sha256_hex(list.as_bytes()),found.kept,found.sites);
}
#[cfg(all())]
#[test]
fn mac_period_real_sources(){
    let hex=source_digest::sha256_hex;
    let [day,dusk]=F231;
    assert_eq!(mac_period::dusk_of(day),dusk);
    let line=|p:u8,text:&str|format!("{p}\t{}\t{}\t{}\t/x.metal",hex(F231[usize::from(p)].as_bytes()),hex(text.as_bytes()),hex(mac_period::dusk_of(text).as_bytes()));
    let go=|text:&str,p:u8,rows:&[String]|{
        let list=format!("{}\n{}\n",mac_period::HEADER,rows.join("\n"));
        mac_period::admit(text,&hex(text.as_bytes()),p,day,dusk,&list,hex)
    };
    for (p,text,other) in [(0u8,day,dusk),(1,dusk,day)] {
        let both=[line(p,text),line(1-p,other)];
        let found=go(text,p,&both).unwrap();
        assert!(found.sites>0 && found.kept==found.sites);
        assert_eq!(found.live.iter().all(|&n|n>0),p==0);
        // The other period's library: honest row, false row, no row, two rows.
        assert!(go(other,p,&both).unwrap_err().contains("registered for period"));
        assert!(go(other,p,&[line(p,other)]).unwrap_err().contains("live globals"));
        assert!(go(text,p,&both[1..]).unwrap_err().contains("not registered"));
        assert!(go(text,p,&[line(p,text),line(p,text)]).unwrap_err().contains("repeated"));
    }
    // One line of a daylight library frozen, and one line of a dusk library live.
    let site=day.lines().map(str::trim).find(|l|l.ends_with("= g.sun.w;")).expect("site");
    let half=day.replace(site,&mac_period::dusk_of(site));
    assert!(half!=day && go(&half,0,&[line(0,&half)]).unwrap_err().contains("frozen line"));
    // The original stays, only a private copy of any one site is frozen.
    let mut sites=0;
    for live in day.lines().map(str::trim).filter(|l|!l.starts_with("//") && mac_period::dusk_of(l)!=**l) {
        let copy=format!("{day}\nfloat qh_private() {{\n{}\n}}\n",mac_period::dusk_of(live));
        assert!(go(&copy,0,&[line(0,&copy)]).unwrap_err().contains("frozen line"),"{live}");
        sites+=1;
    }
    assert!(sites>=77,"{sites}");
    let half=format!("{dusk}\n{site}\n");
    assert!(go(&half,1,&[line(1,&half)]).unwrap_err().contains("live globals"));
}
/// Every library in MAC_LINEAGE passes in its period and is refused in the other. No GPU.
#[cfg(all())]
#[test]
#[ignore = "reads the files listed in MAC_LINEAGE"]
fn mac_lineage_files(){
    let hex=source_digest::sha256_hex;
    let list=std::fs::read_to_string(std::env::var("MAC_LINEAGE").unwrap()).unwrap();
    let mut seen=[0;2];
    for row in list.lines().skip(1){
        let c:Vec<&str>=row.split('\t').collect();
        let text=std::fs::read_to_string(c[4]).unwrap();
        assert_eq!(hex(text.as_bytes()),c[2],"{}",c[4]);
        let p:u8=c[0].parse().unwrap();
        for q in 0..2u8 {
            let r=mac_period::admit(&text,c[2],q,F231[0],F231[1],&list,hex);
            assert_eq!(r.is_ok(),p==q,"{} in period {q}: {r:?}",c[4]);
            // The code alone decides the same.
            assert_eq!(mac_period::content(&text,q,F231[0],F231[1]).is_ok(),p==q,"{}",c[4]);
        }
        seen[usize::from(p)]+=1;
    }
    assert!(seen[0]>0 && seen[1]>0);
    eprintln!("MAC_LINEAGE_OK,{},{}",seen[0],seen[1]);
}
/// Every daylight library in MAC_LINEAGE, with each live line frozen alone. No GPU.
#[cfg(all())]
#[test]
#[ignore = "reads the files listed in MAC_LINEAGE"]
fn mac_chain_files(){
    let hex=source_digest::sha256_hex;
    let list=std::fs::read_to_string(std::env::var("MAC_LINEAGE").unwrap()).unwrap();
    let (mut files,mut cases,mut hidden)=(0,0,0);
    for row in list.lines().skip(1).filter(|r|r.starts_with("0\t")){
        let path=row.split('\t').nth(4).unwrap();
        let text=std::fs::read_to_string(path).unwrap();
        let lines:Vec<&str>=text.lines().collect();
        for (i,live) in lines.iter().enumerate(){
            let frozen=mac_period::dusk_of(live);
            if frozen==**live || live.trim().starts_with("//") {continue}
            let mut bad=lines.clone();
            bad[i]=&frozen;
            hidden+=usize::from(bad.iter().any(|l|l.trim()==live.trim()));
            let bad=bad.join("\n");
            let own=format!("{}\n0\t{}\t{}\t{}\t/x.metal",mac_period::HEADER,hex(F231[0].as_bytes()),hex(bad.as_bytes()),hex(mac_period::dusk_of(&bad).as_bytes()));
            let e=mac_period::admit(&bad,&hex(bad.as_bytes()),0,F231[0],F231[1],&own,hex).expect_err(path);
            assert!(e.contains("frozen line"),"{path}: {e}");
            cases+=1;
        }
        files+=1;
    }
    assert!(files>0 && cases>files && hidden>0);
    eprintln!("MAC_CHAIN_OK,{files},{cases},{hidden}");
}
#[cfg(all())]
type Extra231=(&'static str,u8,&'static str,Pipe);
#[cfg(all())]
fn extra231(d:&DeviceRef,base:&LibraryRef,src:&str,rt:bool)->Result<Option<Extra231>,String>{
    use std::env::var_os;
    let Some((mode,choice))=request5(var_os("SKYARC_LAB_GATE"), var_os("SKYARC_CONTROL"))? else{return Ok(None)};
    if !rt || mode=="F" {return Ok(None)}
    let period=period231();
    let (base_src,profile)=(F231[usize::from(period)],2+period);
    if src!=base_src {return Ok(None)}
    if var_os("MAC_MULTI").is_some() {return Ok(None)} // see multi231
    // Here, not at the first page, so a run without any candidate page fails too.
    let rule=std::env::var("MAC_RULE").unwrap();
    assert!(crate::scene::material_rule(&rule,false).is_some(),"MAC_RULE must be set or cleanfb, not {rule:?}");
    let path=std::env::var("MAC_SOURCE").unwrap();
    let txt=std::fs::read_to_string(path).map_err(|e|e.to_string())?;
    let sha=source_digest::sha256_hex(txt.as_bytes());
    assert_eq!(std::env::var("MAC_DIGEST").unwrap(),sha);
    admit231("single",&txt,&sha,period);
    let hex:&'static str=Box::leak(sha.into_boxed_str());
    let name=std::env::var("MAC_ENTRY").unwrap();
    assert!(matches!(name.as_str(),"facade_fs"|"n01_facade_fs"));
    let arg=std::env::var("MAC_FUNC").unwrap();
    let keeper=match arg.as_str(){
      "none"=>None,
      "true"|"false"=>{
        let values=FunctionConstantValues::new();
        let keep=arg=="true";
        values.set_constant_value_at_index((&keep as *const bool).cast(),MTLDataType::Bool,231);
        Some(values)
      },
      _=>panic!("invalid constant")
    };
    let begin=std::time::Instant::now();
    let safe=safe231();
    let lib=d.new_library_with_source(&txt,&options231(safe,"single",hex))?;
    let ps=make231(&lib,keeper,d,base,"facade_vs",&name,false,false,safe)?;
    eprintln!("MAC_LINK,{mode},{profile},{hex},{name},{choice},{arg},{}",begin.elapsed().as_micros());
    Ok(Some(("NEUTRAL",profile,hex,ps)))
}

#[cfg(all())]
#[derive(Clone)]
pub(crate) struct Multi231 {
    pub profile: u8,
    pub text: &'static str,
    pub digest: &'static str,
    pub rules: Vec<mac_multi::Rule>,
    /// One main-view facade PSO per rule, in the same order.
    pub pipes: Vec<Pipe>,
}
/// Up to three exclusive libraries. The vertex function always comes from the
/// frozen F library, like the single alternative. Any defect stops the test.
#[cfg(all())]
fn multi231(d:&DeviceRef,base:&LibraryRef,src:&str,rt:bool)->Result<Option<Multi231>,String>{
    use std::env::var_os;
    let Some(path)=var_os("MAC_MULTI") else{return Ok(None)};
    let Some((mode,choice))=request5(var_os("SKYARC_LAB_GATE"), var_os("SKYARC_CONTROL"))? else{return Ok(None)};
    if !rt || mode=="F" {return Ok(None)}
    let period=period231();
    let (base_src,profile)=(F231[usize::from(period)],2+period);
    if src!=base_src {return Ok(None)}
    assert_eq!(choice,"ALT","MAC_MULTI needs SKYARC_CONTROL=ALT");
    for key in mac_multi::SINGLE {assert!(var_os(key).is_none(),"{key} must be unset with MAC_MULTI");}
    let path=path.into_string().expect("MAC_MULTI is not UTF-8");
    let plan=mac_multi::open(&path,source_digest::sha256_hex).unwrap_or_else(|e|panic!("MAC_MULTI: {e}"));
    // All libraries are admitted before the first one is compiled.
    for (i,text) in plan.libraries.iter().enumerate(){
        let r=plan.rules.iter().find(|r|r.library==i).unwrap();
        admit231(r.name,text,r.sha,period);
    }
    let safe=safe231();
    let first=|i:usize|plan.rules.iter().find(|r|r.library==i).unwrap();
    let libraries:Vec<Library>=plan.libraries.iter().enumerate().map(|(i,text)|
        d.new_library_with_source(text,&options231(safe,first(i).name,first(i).sha))
            .unwrap_or_else(|e|panic!("MAC_MULTI library {i}: {e}"))).collect();
    let mut pipes=Vec::with_capacity(plan.rules.len());
    for (i,r) in plan.rules.iter().enumerate(){
        let begin=std::time::Instant::now();
        pipes.push(make231(&libraries[r.library],None,d,base,"facade_vs",mac_multi::ENTRY,false,false,safe)
            .unwrap_or_else(|e|panic!("MAC_MULTI {}: {e}",r.name)));
        eprintln!("MAC_MULTI_LINK,{},{},{profile},{},{},{:x},{:x},{}",i+1,r.name,r.sha,r.library,r.allow,r.any,begin.elapsed().as_micros());
    }
    for (a,b) in mac_multi::overlaps(&plan.rules){eprintln!("MAC_MULTI_OVERLAP,{a},{b},shared pages use F");}
    Ok(Some(Multi231{profile,text:plan.text,digest:plan.digest,rules:plan.rules,pipes}))
}

#[cfg(all())]
pub(crate) fn request5(m:Option<std::ffi::OsString>,c:Option<std::ffi::OsString>)
    ->Result<Option<(String,String)>,String>{
    if m.is_none() && c.is_none(){return Ok(None)}
    let decode=|s:Option<std::ffi::OsString>|s.and_then(|v|v.into_string().ok()).ok_or("invalid label");
    let mode=decode(m)?; let ctl=decode(c)?;
    if !crate::review::valid_pair4(&mode,&ctl){return Err("mismatched control".into())}
    Ok(Some((mode,ctl)))
}

#[path="/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2/jobs/E1/r3/tmp/selftest-gz7_4v48/digest.rs"] mod source_digest;

    }
}
#[cfg(real)]
mod pipeline_host {}
mod gp219 { #[cfg(real)] pub const FORMAT: metal::MTLPixelFormat = metal::MTLPixelFormat::RGBA16Float; }
mod review {
    pub fn valid_pair4(mode: &str, control: &str) -> bool { matches!((mode, control), ("F", "F") | ("P1B", "TRUE" | "COPY" | "FC" | "ALT")) }
}
mod scene {
    use super::{geometry::{self, Geometry, Tile}, metal_types::*, pipeline::Programs};
    use std::ops::Range;
    type Encoder = RenderCommandEncoderRef;
    fn subset<'a>(m: &Geometry, e: &Encoder, tiles: &'a [Tile], mut visible: impl FnMut(&'a Tile) -> bool) {
        for t in tiles.iter().filter(|t| visible(t)) { m.draw(e, t.far.clone()); }
    }
    pub(crate) fn frame(city: &[Geometry], e: &Encoder, p: &Programs, town: &RenderPipelineStateRef, measured: bool) {
        assert!(lab231(city, e, p, town, |_| true, true, measured));
    }
// Entire file is confined to a non-shipping, offline, unit-test copy.
#[cfg(all())]
pub(super) struct Lab231 {
    mode: String,
    capture: bool,
    /// MAC_DEFER=1: a facade page binds at its first real draw, not before.
    pub defer: bool,
    /// MAC_MATH=safe: every facade page must use a pipeline that was compiled safe.
    safe: bool,
    pub uses: usize,
    pub switches: usize,
    pub drawn_switches: usize,
    /// The two above only see F or not F. These two see every change of library.
    pub slot_switches: usize,
    pub slot_drawn: usize,
    pub bindings: usize,
    pub pages: usize,
    pub frames: usize,
    /// Page, first and end index, index bytes, slot.
    pub trace: Vec<(usize,u32,u32,u32,u8)>,
    pub source: &'static str,
    pub profile: u8,
    /// Exact MAC_MULTI text, empty for F and the single alternative.
    pub plan: &'static str,
    pub rows: Vec<super::pipeline::mac_multi::Row>,
}
#[cfg(all())]
thread_local! {
    static LAB: std::cell::RefCell<Option<Lab231>> = const { std::cell::RefCell::new(None) };
}
#[cfg(all())]
pub(super) fn arm231(mode:&str,capture:bool) {
    assert!(matches!(mode,"F"|"P1B"));
    LAB.with(|a|{
        assert!(a.borrow().is_none());
        *a.borrow_mut()=Some(Lab231{mode:mode.to_string(),capture,
            defer:super::pipeline::mac_period::flag("MAC_DEFER",std::env::var_os("MAC_DEFER")).unwrap_or_else(|e|panic!("{e}")),
            safe:super::pipeline::safe231(),uses:0,bindings:0,switches:0,drawn_switches:0,slot_switches:0,slot_drawn:0,pages:0,
            frames:0,trace:Vec::with_capacity(1024),source:"",profile:0,plan:"",rows:Vec::with_capacity(22)});
    });
}
#[cfg(all())]
pub(super) fn retire231()->Lab231 {LAB.with(|a|a.borrow_mut().take().unwrap())}
#[cfg(all())]
fn lab231(city:&[Geometry], e:&Encoder, pipes:&Programs, town:&RenderPipelineStateRef,
          select:impl Fn(&Tile)->bool, enabled:bool,measured:bool)->bool {
    LAB.with(|cell|{
        let mut borrow=cell.borrow_mut();
        let Some(r)=borrow.as_mut() else {return false};
        assert!(enabled && city.len()==23);
        if measured {assert_eq!(r.frames,0); r.frames+=1;}
        // First-use initialization uses the same PSO, but no initialization sample enters the trace.
        if !measured {assert_eq!(r.frames,0);}
        let extra=r.mode=="P1B";
        let multi=pipes.multi231.as_ref();
        assert!(multi.is_none() || pipes.option231.is_none());
        assert_eq!(extra,pipes.option231.is_some() || multi.is_some());
        assert_eq!(r.safe,pipes.safe231.is_some(),"MAC_MATH");
        if let Some(p)=multi {
            r.source=p.digest;r.profile=p.profile;r.plan=p.text;
        }
        if let Some((tag,lib,src,_))=pipes.option231.as_ref(){
            assert_eq!(*tag, "NEUTRAL");
            r.source=src;r.profile=*lib;
        }
        let mut prev=None;
        let mut last_draw=None;
        // Slot changes, including one dedicated library to another.
        let (mut bound,mut drawn)=(None::<u8>,None::<u8>);
        for (page,m) in city.iter().enumerate() {
            assert_eq!(m.facade,page!=0);
            if page==0 {
                e.set_render_pipeline_state(town);
                subset(m,e,&m.scenery,&select);continue
            }
            let (nv,n31,vc,ic,mask,same,panes,walls)=m.packed231;
            assert!(nv>0);
            use super::{geometry::mac_clean::Choice,pipeline::mac_multi::{pick,Row}};
            let (slot,reason)=match multi {
                Some(p)=>pick(&p.rules,mask,same),
                None if !extra=>(0,"base"),
                None if route_mac(mask,same,m.clean231.map_or(true,|c|c.fb!=Some(false)))=>(1,"single"),
                None=>(0,"rule"),
            };
            let alt=slot!=0;
            if measured && r.capture {
                eprintln!("MAC_PAGE,{page},{nv},{n31},{vc},{ic},{mask:x},{same},{panes},{walls},{}",u8::from(alt));
            }
            if measured && r.capture {
                eprintln!("LAB_ROUTE,{page},{nv},{n31},{vc},{ic},{},{},{}",m.len,m.main_index_bytes219(),u8::from(alt));
            }
            r.pages+=1;
            let (chosen,name,digest)=match (slot,multi) {
                (0,_)=>(pipes.safe231.as_ref().unwrap_or(&pipes.facade),"F",""),
                (n,Some(p))=>{let n=usize::from(n)-1;(&p.pipes[n],p.rules[n].name,p.rules[n].sha)},
                (_,None)=>{let o=pipes.option231.as_ref().unwrap();(&o.3,"single",o.2)},
            };
            if r.safe {assert!(chosen.label().ends_with(super::pipeline::SAFE231),"MAC_MATH: page {page} {name}");}
            let mut bound_here=!r.defer;
            if bound_here {
                e.set_render_pipeline_state(chosen);
                r.binding5(&mut prev,slot);
            }
            let split=false;
            let (mut draws,mut indices)=(0usize,0u64);
            let mut emit=|ix:Range<u32>| {
                if ix.is_empty(){return}
                assert!(ix.start%3==0 && ix.end%3==0 && ix.end<=m.len);
                if !bound_here {
                    e.set_render_pipeline_state(chosen);
                    r.binding5(&mut prev,slot);
                    bound_here=true;
                }
                m.draw(e,ix.clone());
                draws+=1;indices+=ix.len() as u64;
                r.draw5(&mut last_draw,slot);
                if measured { r.trace.push((page,ix.start,ix.end,m.main_index_bytes219(),slot)); }
            };
            let mut ix=0..0;
            for t in m.scenery.iter().filter(|t|select(t)) {
                if split {emit(t.far.clone());continue}
                if ix.end != t.far.start {
                    emit(ix);ix=t.far.clone()
                } else {ix.end=t.far.end;}
            }
            emit(ix);
            let bind_switch=bound_here && bound.replace(slot).is_some_and(|s|s!=slot);
            let draw_switch=draws>0 && drawn.replace(slot).is_some_and(|s|s!=slot);
            if measured {
                let (clean,clean_ns)=Choice::label(m.clean231);
                r.rows.push(Row{page,slot,name,digest,reason,mask,uniform:same,draws,indices,bind_switch,draw_switch,clean,clean_ns,bound:bound_here});
            }
        }
        assert_eq!(r.pages,22);
        assert!(r.switches<22);
        assert!(r.drawn_switches<=r.switches);
        assert!(r.slot_drawn<=r.slot_switches && r.switches<=r.slot_switches && r.slot_switches<22);
        if !measured {r.reset5();}
        true
    })
}

#[cfg(all())]
impl Lab231 {
    /// Every facade page binds once. With MAC_DEFER=1 only the drawn ones do.
    pub(super) fn expected_binds(&self)->usize {
        if self.defer {self.rows.iter().filter(|r|r.draws>0).count()} else {22}
    }
    pub(super) fn reset5(&mut self){
        self.uses=0; self.bindings=0; self.switches=0; self.drawn_switches=0;
        self.slot_switches=0; self.slot_drawn=0;
        self.pages=0; self.profile=0; self.source=""; self.trace.clear();
        self.plan=""; self.rows.clear();
    }
    pub(super) fn binding5(&mut self,prev:&mut Option<u8>,slot:u8){
        self.bindings+=1;
        let (any,alt)=flip231(prev.replace(slot),slot);
        self.slot_switches+=any;self.switches+=alt;
    }
    pub(super) fn draw5(&mut self,prev:&mut Option<u8>,slot:u8){
        let (any,alt)=flip231(prev.replace(slot),slot);
        self.slot_drawn+=any;self.drawn_switches+=alt;
        self.uses+=usize::from(slot!=0);
    }
}
/// Another library, and a change between F and any candidate.
#[cfg(all())]
fn flip231(old:Option<u8>,slot:u8)->(usize,usize){
    old.map_or((0,0),|p|(usize::from(p!=slot),usize::from((p!=0)!=(slot!=0))))
}
#[cfg(all())]
#[test]
fn mac_slot_switches(){
    let count=|slots:&[u8]|{
        arm231("P1B",true);
        let mut s=retire231();
        let (mut bind,mut draw)=(None,None);
        for &x in slots {s.binding5(&mut bind,x);s.draw5(&mut draw,x);s.draw5(&mut draw,x);}
        assert_eq!((s.bindings,s.uses),(slots.len(),2*slots.iter().filter(|&&x|x!=0).count()));
        assert_eq!((s.slot_drawn,s.drawn_switches),(s.slot_switches,s.switches));
        let out=(s.slot_switches,s.switches);
        s.reset5();
        assert_eq!((s.slot_switches,s.slot_drawn),(0,0));
        out
    };
    // Page 5 is one library and page 6 another: the old count sees one change, there are two.
    assert_eq!(count(&[0,0,0,0,1,2,2]),(2,1));
    assert_eq!(count(&[1,2,3,1]),(3,0));
    assert_eq!(count(&[0,1,0,2,0]),(4,4));
    assert_eq!((count(&[]),count(&[3]),count(&[2,2])),((0,0),(0,0),(0,0)));
    for n in 0..1024u32 {
        let v:Vec<u8>=(0..5u32).map(|i|(n>>(2*i)&3) as u8).collect();
        let any=(1..5).filter(|&i|v[i]!=v[i-1]).count();
        let alt=(1..5).filter(|&i|v[i].min(1)!=v[i-1].min(1)).count();
        assert_eq!(count(&v),(any,alt),"{v:?}");
    }
}

/// None refuses the name, extra231 checks it once. lowglass, wall and noglass were removed: they read the
/// wall count as glass and the count of material 37 as walls.
#[cfg(all())]
pub(super) fn material_rule(rule:&str,clean:bool)->Option<bool> {
    match rule {"set"=>Some(true),"cleanfb"=>Some(clean),_=>None}
}
#[cfg(all())]
#[test]
fn mac_rule_names(){
    for clean in [false,true] {
        assert_eq!((material_rule("set",clean),material_rule("cleanfb",clean)),(Some(true),Some(clean)));
        for bad in ["lowglass","wall","noglass","","SET","set ","cleanfb2"] {assert_eq!(material_rule(bad,clean),None,"{bad}");}
    }
}
#[cfg(all())]
fn route_mac(mask:u128,same:bool,clean:bool)->bool {
    static RULE:std::sync::OnceLock<(String,u128,u128)>=std::sync::OnceLock::new();
    let (rule,allow,include)=RULE.get_or_init(||{
        let get=|key|u128::from_str_radix(&std::env::var(key).unwrap(),16).unwrap();
        (std::env::var("MAC_RULE").unwrap(),get("MAC_ALLOW"),get("MAC_ANY"))
    });
    if !same || mask==0 || (mask & !*allow)!=0 || (*include!=0 && (mask & *include)==0) {return false}
    material_rule(rule,clean).expect("MAC_RULE")
}

}
mod lab { pub fn lib_sha(_: u8) -> &'static str { "FFFF" } }
/// The row checks and CSV text of review.rs, unchanged: multi.csv, draws.csv, routes.csv.
fn rows(state: scene::Lab231, dir: &std::path::Path, serial: usize, rep: usize, role: &str, mode: &str, control: &str) -> [String; 3] {
    use std::{fmt::Write, fs};
    let id = 2u8;
    let (mut multi, mut enc, mut active) = (String::new(), String::new(), String::new());
    let (defer, sequence) = (state.defer, false);
    assert_eq!((state.pages, state.bindings, state.frames), (22, state.expected_binds(), 1));
                    {
                        assert_eq!(state.drawn_switches,state.trace.windows(2).filter(|w|(w[0].4!=0)!=(w[1].4!=0)).count());
                        assert_eq!(state.slot_drawn,state.trace.windows(2).filter(|w|w[0].4!=w[1].4).count());
                        assert_eq!(state.uses,state.trace.iter().filter(|row|row.4!=0).count());
                    }
                    let key=if state.profile==0 {lab::lib_sha(id)} else {state.source};
                    writeln!(active,"{serial},{rep},{role},{mode},{id},{key},{},{},{},{},{control},{},{},{}",state.pages,state.uses,state.switches,state.drawn_switches,state.bindings,state.slot_switches,state.slot_drawn).unwrap();
                    // Per page: the bound library agrees with every recorded draw.
                    assert_eq!(state.rows.len(),22);
                    for r in &state.rows {
                        let mine=state.trace.iter().filter(|t|t.0==r.page);
                        assert!(mine.clone().all(|t|t.4==r.slot));
                        assert_eq!(mine.count(),r.draws);
                        assert_eq!(r.bound,!defer || r.draws>0);
                    }
                    // For every layout, also with two candidates side by side.
                    assert_eq!(state.rows.iter().filter(|r|r.bind_switch).count(),state.slot_switches);
                    assert_eq!(state.rows.iter().filter(|r|r.draw_switch).count(),state.slot_drawn);
                    if state.plan.is_empty() {
                        assert_eq!((state.switches,state.drawn_switches),(state.slot_switches,state.slot_drawn));
                    } else if !dir.join("multi-plan.tsv").exists() {
                        fs::write(dir.join("multi-plan.tsv"),state.plan).unwrap();
                    }
                    for r in &state.rows {
                        let digest=if r.slot==0 {lab::lib_sha(id)} else {r.digest};
                        writeln!(multi,"{serial},{rep},{},{},{},{digest},{:x},{},{},{role},{},{},{},{},{},{},{}",r.page,r.slot,r.name,r.mask,r.draws,r.indices,
                            r.reason,u8::from(r.uniform),u8::from(r.bind_switch),u8::from(r.draw_switch),r.clean,r.clean_ns,u8::from(r.bound)).unwrap();
                    }
                    for (page,lo,hi,bytes,slot) in state.trace{
                        writeln!(enc,"{serial},{rep},{page},{lo},{hi},{bytes},{},{role}",u8::from(slot!=0)).unwrap();
                    }

    [multi, enc, active]
}
#[cfg(real)]
fn main() {}
#[cfg(not(real))]
fn main() {
    use geometry::{mac_clean::Choice, *};
    use metal_types::*;
    use pipeline::{mac_multi::{self, Rule}, *};
    let a: Vec<String> = std::env::args().collect();
    let (mode, pages, draws, dir) = (&*a[1], &a[2], &a[3], std::path::Path::new(&a[4]));
    // page nv n31 vc ic mask same panes walls
    let pages: Vec<Vec<String>> = std::fs::read_to_string(pages).unwrap().lines().map(|l| l.split(',').map(str::to_owned).collect()).collect();
    let base = std::fs::read_to_string(draws).unwrap();
    let recorded: Vec<Vec<u32>> = base.lines().skip(1).map(|l| l.split(',').map(|x| x.parse().unwrap()).collect()).collect();
    let mask = |p: usize| u128::from_str_radix(&pages[p - 1][5], 16).unwrap();
    let town = mask(13);
    let all = (1..=22).filter(|&p| p != 19).fold(0, |x, p| x | mask(p));
    let (glass, no19) = (0x3fc0000000u128, all & !(1 << 31));
    let rule = |name: &'static str, allow: u128, any: u128, sha: &'static str| Rule { name, allow, any, sha, path: "/".into(), library: 0 };
    let rules = match mode {
        "multi" => vec![rule("town", town, 0, "AAAA"), rule("wide", no19, no19 & !town, "BBBB")],
        "three" => vec![rule("a", mask(1), 0, "AAAA"), rule("b", mask(7), 0, "AAAA"), rule("c", town, 1 << 33, "CCCC")],
        "overlap" => vec![rule("town", town, 0, "AAAA"), rule("wide", no19, 0, "BBBB")],
        _ => vec![],
    };
    let safe = pipeline::safe231();
    let shift = if safe { 10 } else { 0 };
    let gate = if mode == "f" { "F" } else { "P1B" };
    let programs = Programs {
        facade: RenderPipelineState(0),
        safe231: safe.then(|| RenderPipelineState(10)),
        option231: matches!(mode, "single" | "cleanfb").then(|| ("NEUTRAL", 2, "SSSS", RenderPipelineState(1 + shift))),
        multi231: (!rules.is_empty()).then(|| Multi231 { profile: 2, text: "plan text\n", digest: "PLAN",
            pipes: (0..rules.len()).map(|i| RenderPipelineState(i as u8 + 1 + shift)).collect(), rules: rules.clone() }),
    };
    let mut serials: Vec<u32> = recorded.iter().map(|r| r[0]).collect();
    serials.dedup();
    let mut out = [String::new(), String::new(), String::new()];
    for &s in &serials {
        // The unmeasured initialization runs the same path and must leave no rows.
        let city = |edit: usize| -> Vec<Geometry> { (0..23).map(|p| {
            let c = if p == 0 { vec![] } else { pages[p - 1].clone() };
            let mut packed = if p == 0 { (0, 0, 0, 0, 0, false, 0, 0) } else {
                let n = |k: usize| c[k].parse::<usize>().unwrap();
                (n(1), n(2), n(3) as u32, n(4) as u32, mask(p), c[6] == "true", n(7), n(8)) };
            if edit == 1 && p == 13 { packed.5 = false; }
            if edit == 1 && p == 14 { packed.4 = 0; packed.5 = false; }
            if edit == 1 && p == 15 { packed.4 |= 1 << 31; }
            Geometry { facade: p != 0, len: u32::MAX / 3 * 3, width: if packed.0 <= 65536 { 2 } else { 4 }, packed231: packed,
                clean231: (mode == "cleanfb" && p != 0).then(|| Choice { fb: if p == 15 { None } else { Some((12..=17).contains(&p)) }, ns: 5 }),
                scenery: recorded.iter().filter(|r| r[0] == s && r[1] == 1 && r[2] as usize == p).map(|r| Tile { far: r[3]..r[4] }).collect() }
        }).collect() };
        for edit in 0..2 {
            scene::arm231(gate, false);
            let pages = city(edit);
            let e = RenderCommandEncoderRef::default();
            scene::frame(&pages, &e, &programs, &RenderPipelineState(99), false);
            let e = RenderCommandEncoderRef::default();
            scene::frame(&pages, &e, &programs, &RenderPipelineState(99), true);
            let state = scene::retire231();
            assert_eq!(state.source, match mode { "f" => "", "single" | "cleanfb" => "SSSS", _ => "PLAN" });
            // Expected slots come from this table, not from the code under test.
            let want = |p: usize| -> u8 {
                let dead = edit == 1 && (p == 13 || p == 14);
                let has31 = p == 19 || edit == 1 && p == 15;
                match mode {
                    "f" => 0,
                    _ if dead => 0,
                    "single" => u8::from(!has31),
                    "cleanfb" => u8::from((12..=17).contains(&p) && p != 15),
                    "multi" => if has31 { 0 } else if (13..=17).contains(&p) { 1 } else { 2 },
                    "three" => match p { 1 | 3 => 1, 7..=9 => 2, _ => if has31 { 0 } else if (13..=17).contains(&p) { 3 } else { 0 } },
                    "overlap" => if has31 || (13..=17).contains(&p) { 0 } else { 2 },
                    _ => unreachable!(),
                }
            };
            // What the encoder really saw, not what the rows claim.
            let defer = std::env::var_os("MAC_DEFER").is_some_and(|v| v == "1");
            let has = |p: usize| recorded.iter().any(|r| r[0] == s && r[1] == 1 && r[2] as usize == p);
            let bound: Vec<usize> = (1..=22).filter(|&p| !defer || has(p)).collect();
            let binds: Vec<u8> = std::iter::once(99).chain(bound.iter().map(|&p| want(p) + shift)).collect();
            assert_eq!(*e.binds.borrow(), binds, "{mode}");
            assert_eq!((state.defer, state.bindings), (defer, bound.len()));
            assert_eq!(state.rows.iter().map(|r| r.page).collect::<Vec<_>>(), (1..=22).collect::<Vec<_>>());
            for r in &state.rows { assert_eq!((r.slot, r.bound), (want(r.page), bound.contains(&r.page)), "{mode} page {}", r.page); }
            let mut seen = e.draws.borrow().iter().copied().collect::<Vec<_>>();
            let named: Vec<_> = state.trace.iter().map(|t| (want(t.0) + shift, t.1, t.2)).collect();
            assert_eq!(seen, named);
            assert!(state.trace.iter().all(|t| t.4 == want(t.0)));
            let flips = |v: Vec<u8>| v.windows(2).filter(|w| w[0] != w[1]).count();
            assert_eq!(state.rows.iter().filter(|r| r.bind_switch).count(), flips(binds[1..].to_vec()));
            assert_eq!(state.rows.iter().filter(|r| r.draw_switch).count(), flips(named.iter().map(|n| n.0).collect()));
            // The old columns see F or not F, the new ones every library.
            let alt = |v: &[u8]| flips(v.iter().map(|x| u8::from(*x != shift)).collect());
            let drew: Vec<u8> = named.iter().map(|n| n.0).collect();
            assert_eq!((state.slot_switches, state.switches), (flips(binds[1..].to_vec()), alt(&binds[1..])));
            assert_eq!((state.slot_drawn, state.drawn_switches), (flips(drew.clone()), alt(&drew)));
            // Slots 2 2 .. 1 1 .. 2 0 2 2 2: two libraries side by side, which the old count cannot see.
            if mode == "multi" && !defer && edit == 0 { assert_eq!((state.slot_switches, state.switches), (4, 2)); }
            seen.clear();
            let rows = rows(state, dir, s as usize, edit, "read", gate, if gate == "F" { "F" } else { "ALT" });
            let trace = &rows[1];
            // Every recorded draw stays, in order, with the same range.
            let old: Vec<_> = base.lines().skip(1).filter(|l| l.starts_with(&format!("{s},1,"))).map(|l| l.splitn(3, ',').nth(2).unwrap().rsplit_once(',').unwrap().0).collect();
            let new: Vec<_> = trace.lines().map(|l| l.splitn(3, ',').nth(2).unwrap().rsplitn(3, ',').nth(2).unwrap()).collect();
            assert_eq!(old, new);
            if edit == 0 { for (o, r) in out.iter_mut().zip(&rows) { *o += r; } }
        }
    }
    assert_eq!(dir.join("multi-plan.tsv").exists(), !rules.is_empty());
    // Upload hook: real bytes, both widths, and nothing for a non-facade page.
    let mut v = vec![0u8; 2400 * 24];
    for k in 0..2400 { v[k * 24 + 15] = if k / 3 % 2 == 0 { 0 } else { 40 }; v[k * 24 + 4 * (k % 3)..][..4].copy_from_slice(&0.3f32.to_le_bytes()); }
    for (w, facade) in [(2, true), (4, true), (4, false)] {
        let ix: Vec<u32> = (0..2400).collect();
        let raw = if w == 2 { ix.iter().flat_map(|&x| (x as u16).to_le_bytes()).collect() } else { ix.iter().flat_map(|x| x.to_le_bytes()).collect() };
        let up = upload(facade, Buffer(v.clone()), Buffer(raw), if w == 2 { MTLIndexType::UInt16 } else { MTLIndexType::UInt32 }, 2400, Mesh { indices: ix });
        assert_eq!(up.clean231.and_then(|c| c.fb), (facade && mode == "cleanfb").then_some(true));
    }
    for (n, t) in ["multi", "draws", "routes"].iter().zip(&out) { std::fs::write(dir.join(format!("{n}.body")), t).unwrap(); }
    print!("{}", out[0]);
}
