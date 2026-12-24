//! CPU-only string/branch model of the generated pipeline methods.
//! No Metal framework, external crates, GPU objects or timers.
#![allow(dead_code)]
use std::cell::Cell;
thread_local! {
    static TEST: Cell<usize> = const { Cell::new(0) };
    static COUNTS: Cell<(u32,u32,u32)> = const { Cell::new((0,0,0)) };
}
mod lab218 {
    use super::*;
    #[derive(Clone,Copy,Debug,PartialEq)]
    pub enum Lib { Raster, Hardware, Daylight, ClearDusk, Nocturnal, Night }
    #[derive(Clone,Copy,Debug,PartialEq)]
    pub enum Arm { A, FS, F }
    #[derive(Clone,Copy,Debug)]
    pub struct Pick {pub src:&'static str, pub origin:&'static str, pub note:&'static str, pub sha:&'static str}
    pub fn arm()->Arm { match TEST.get(){0=>Arm::A,1=>Arm::FS,_=>Arm::F} }
    pub fn pick(lib:Lib, a:&'static str)->Pick {
        let mut p=match arm() {
            Arm::A => Pick{note:"",..fallback(lib,a)},
            Arm::FS => Pick{src:"x\ny\n// duo219 JF1-01 split\n",origin:"FS",note:"",sha:super::pipeline::JF1_SPLIT.0},
            Arm::F => Pick{src:"x\ny\n// duo219 JF1-01 on\n",origin:"F",note:"",sha:super::pipeline::JF1_ON.0}
        };
        match TEST.get(){
            3=>p.src=a,
            4=>p.sha="wrong",
            5=>p.origin="FS",
            6=>p.src="x\ny\n// duo219 F1 split",
            9=>p=Pick{note:"missing",..fallback(lib,a)},
            _=>{}
        }
        p
    }
    pub fn fallback(_:Lib,a:&'static str)->Pick { Pick{src:a,origin:"A",note:"compile",sha:"A"} }
    pub fn freeze(lib:Lib,p:Pick)->bool {
        let chosen=lib as u8==super::pipeline::JF1_LIB && super::pipeline::JF1_QUALITY!=0;
        assert_eq!(p.origin!="A",chosen && matches!(TEST.get(),1|2));
        true
    }
    pub fn compile_error(_:Lib,_:&str){}
    pub fn diag_clock(){}
    pub fn diag_lib(_:Lib,_:&str,_:&str,_:()){}
}
mod pipeline {
    use super::*;
    pub(super) const JF1_QUALITY: u8 = 2;
pub(super) const JF1_LIB: u8 = 1;
pub(super) const JF1_SPLIT: (&str,&str,&str) = ("68d11244ac55ca7574cf5c9d434ae67450e9355c34a3fa74d0c7e465af82665f", "dc838ccf9f68834459359c852be97ae5066bb2ffa8d116f1be51b82d02b1cc51", include_str!("jf1_split.metal"));
pub(super) const JF1_ON: (&str,&str,&str) = ("86faeaae050014db25d3a8e2ea036db9ce0de739aceb90f7a2ae71e7bb0aec4e", "2f2210efad3f72f286a276156cbbbb2a1d6d5cf14276c02b8878afd22138fc04", include_str!("jf1_on.metal"));

    struct CompileOptions;
    impl CompileOptions { fn new()->Self { Self } }
    struct DeviceRef;
    impl DeviceRef {
        fn new_library_with_source(&self,src:&str,_:&CompileOptions)->Result<(),String>{
            assert_eq!(src.lines().nth(2),Some(if TEST.get()==1 {"// duo219 JF1-01 split"}else{"// duo219 JF1-01 on"}));
            let (a,b,c)=COUNTS.get(); assert_eq!(a,0); COUNTS.set((a,b+1,c));
            if TEST.get()==7 {Err("injected source rejection".into())} else {Ok(())}
        }
    }
    fn make(_:&DeviceRef,_:&(),v:&str,f:&str,alpha:bool)->Result<(),String>{
        assert_eq!((v,f,alpha),("facade_vs","facade_fs",false));
        let (a,b,c)=COUNTS.get(); assert_eq!(a,0); COUNTS.set((a,b,c+1));
        if TEST.get()==8 {Err("injected PSO rejection".into())} else {Ok(())}
    }
    struct Programs { jf1: Option<((),&'static str,u8)> }
    impl Programs {
        fn compile(_:&DeviceRef,_:bool,s:&str)->Result<Self,String>{
            assert_eq!(s,"ORIGINAL");
            let (a,b,c)=COUNTS.get(); COUNTS.set((a+1,b,c));
            Ok(Self{jf1:None})
        }
            fn picked<T>(
        lib: super::lab218::Lib,
        a: &'static str,
        mut build: impl FnMut(super::lab218::Pick) -> Result<T, String>,
    ) -> Result<T, String> {
        use super::lab218 as lab;
        let clock = lab::diag_clock();
        let p = if matches!(lab::arm(), lab::Arm::FS | lab::Arm::F)
            && (JF1_QUALITY == 0 || lib as u8 != JF1_LIB || matches!(lib, lab::Lib::Nocturnal | lab::Lib::Night))
        {
            lab::Pick { note: "", ..lab::fallback(lib, a) }
        } else {
            lab::pick(lib, a)
        };
        let (t, used) = match build(p) {
            Ok(t) => (t, p),
            Err(e) if p.origin != "A" => {
                eprintln!("Duo219 {lib:?} {} compile failed, using A: {e}", p.origin);
                lab::compile_error(lib, &e);
                (build(lab::fallback(lib, a))?, lab::fallback(lib, a))
            }
            Err(e) => return Err(e),
        };
        // A different record froze first (another thread or an earlier
        // fallback): discard this build and compile the frozen source, so a
        // library never has two generations in one process (N01-R1-11).
        let t = if lab::freeze(lib, used) { t } else {
            let f = lab::pick(lib, a);
            lab::diag_lib(lib, f.origin, "refrozen", clock);
            return build(f);
        };
        lab::diag_lib(lib, used.origin, used.note, clock);
        Ok(t)
    }

    fn library(d: &DeviceRef, rt: bool, lib: super::lab218::Lib, a: &'static str) -> Result<Self, String> {
        use super::lab218::{arm, Arm, Lib};
        if !matches!(arm(), Arm::FS | Arm::F) {
            return Self::picked(lib, a, |p| Self::compile(d, rt, p.src));
        }
        // Compile a single two-entry companion first. A failed companion
        // returns None through the owner's normal fallback and freeze path.
        let extra = Self::picked(lib, a, |p| {
            if p.origin == "A" {
                return Ok(None);
            }
            if !rt || JF1_QUALITY == 0 || lib as u8 != JF1_LIB
                || !matches!(lib, Lib::Hardware | Lib::Daylight | Lib::ClearDusk)
            {
                return Err("JF1-01 invalid companion target".into());
            }
            let (tag, (expected, shader_sha, source)) = match (arm(), p.origin) {
                (Arm::FS, "FS") => ("// duo219 JF1-01 split", JF1_SPLIT),
                (Arm::F, "F") => ("// duo219 JF1-01 on", JF1_ON),
                _ => return Err("JF1-01 wrong origin".into()),
            };
            if std::ptr::eq(p.src, a) || p.sha != expected || source.is_empty()
                || p.src.lines().nth(2) != Some(tag) || source.lines().nth(2) != Some(tag)
            {
                return Err("JF1-01 missing or mismatched pair".into());
            }
            let companion = d.new_library_with_source(source, &CompileOptions::new())?;
            let pipe = make(d, &companion, "facade_vs", "facade_fs", false)?;
            Ok(Some((pipe, shader_sha, lib as u8)))
        })?;
        let mut programs = Self::compile(d, rt, a)?;
        programs.jf1 = extra;
        Ok(programs)
    }


    }
    pub fn run(){
        use lab218::Lib::*;
        for case in 0..=9 {
            TEST.set(case);
            for lib in [Raster,Hardware,Daylight,ClearDusk,Nocturnal,Night] {
                COUNTS.set((0,0,0));
                let x=Programs::library(&DeviceRef,lib!=Raster,lib,"ORIGINAL").unwrap();
                let target=lib as u8==JF1_LIB && JF1_QUALITY!=0;
                assert_eq!(x.jf1.is_some(),target && matches!(case,1|2));
                let expected=(1,u32::from(target&&matches!(case,1|2|7|8)),u32::from(target&&matches!(case,1|2|8)));
                assert_eq!(COUNTS.get(),expected);
            }
        }
    }
}
#[derive(PartialEq,Clone,Copy)]
enum TimeOfDay {Day,Dusk,Night,Sunset}
impl TimeOfDay {fn sun(self)->Vec3 {Vec3([0.,1.,0.])}}
#[derive(PartialEq)]
struct Vec3([f32;3]);
impl Vec3 {fn from_slice(v:&[f32])->Self {Self([v[0],v[1],v[2]])}}
struct View {quality:u8,map:bool,preview:bool,rays:bool}
struct Uniforms {origin:[f32;4],sun:[f32;4],optics:[f32;4],canopy_origin:[f32;4]}
fn jf1_daylight(time: TimeOfDay, v: &View, flight: bool, hw: bool, u: &Uniforms) -> bool {
    let gain = match time {
        TimeOfDay::Day => 1.,
        TimeOfDay::Dusk => 0.24,
        _ => return false,
    };
    flight && !v.map && !v.preview && v.rays && matches!(v.quality, 1 | 2) && hw
        && u.origin[3] == 0. && u.sun[3] == gain && u.sun[1] > 0.
        && u.optics[0] == 1. && u.canopy_origin[3] == 0.
        && Vec3::from_slice(&u.sun) == time.sun()
}
fn main(){
    pipeline::run();
    for quality in 0..=3 {
        for time in [TimeOfDay::Day,TimeOfDay::Dusk,TimeOfDay::Night,TimeOfDay::Sunset] {
            for mask in 0..1024 {
                let bit=|k:usize| (mask & (1i32<<k))!=0;
                let view=View{quality,map:bit(0),preview:bit(1),rays:!bit(2)};
                let mut u=Uniforms{origin:[0.;4],sun:[0.,1.,0.,if time==TimeOfDay::Day{1.}else{0.24}],
                    optics:[1.;4],canopy_origin:[0.;4]};
                if bit(3){u.sun[3]=f32::NAN;}
                if bit(4){u.origin[3]=1.;}
                if bit(5){u.optics[0]=0.;}
                if bit(6){u.canopy_origin[3]=1.;}
                if bit(7){u.sun[0]=0.000001;}
                assert_eq!(jf1_daylight(time,&view,!bit(8),!bit(9),&u),mask==0 && matches!(quality,1|2) && matches!(time,TimeOfDay::Day|TimeOfDay::Dusk));
            }
        }
    }
    println!("PASS 60 simulated source selections, 16384 gate combinations");
}
