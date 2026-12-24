// Process-local flight diagnostics. No persistent settings and no changes to ordinary flights.
use super::{phase242, pick240::Pick};
use std::{cell::Cell, sync::{OnceLock, atomic::{AtomicBool, Ordering}}};
#[derive(Clone, Copy, Debug, PartialEq)]
enum Arm { A, S, M, SM, SR }
#[derive(Clone, Copy, Debug)]
struct Config { name: &'static str, arm: Arm, library: Pick, phase: Option<u8>, route: u8, burst: u8, nora: bool }
const OFF: Config = Config {name:"A", arm:Arm::A, library:Pick::A, phase:None, route:0, burst:0, nora:false};
// Launch name, what the arm does to shadows and mirrors, material library. S is the held tree shadow.
// FM pairs facade split F with M4 mirror tile culling while keeping original tree shadows and no phase switch.
const ARMS: [(&str, Arm, Pick); 12] = [
    ("A",Arm::A,Pick::A), ("S",Arm::S,Pick::A), ("M",Arm::M,Pick::A), ("SM",Arm::SM,Pick::A), ("SR",Arm::SR,Pick::A),
    ("F",Arm::A,Pick::F), ("FM",Arm::M,Pick::F), ("D",Arm::A,Pick::D), ("FD",Arm::A,Pick::Fd),
    ("SF",Arm::S,Pick::F), ("SD",Arm::S,Pick::D), ("SFD",Arm::S,Pick::Fd),
];
impl Config {
    /// The set to build beside A. None for ordinary launches and for A S M SM SR without a phase.
    fn second(self)->Option<Pick> {(self.library!=Pick::A || self.phase.is_some()).then_some(self.library)}
    /// Whether a frame draws it. `side` only counts with a phase.
    fn drawn(self,side:bool)->bool {self.second().is_some() && (self.phase.is_none() || side)}
}
static TRIAL: OnceLock<Config> = OnceLock::new();
static LIVE: AtomicBool = AtomicBool::new(false);
static SIDE: AtomicBool = AtomicBool::new(false);
fn parse(args:&[String], trial:bool)->Option<Config>{
    if !trial || args.iter().any(|s|matches!(s.as_str(),"--experiment218"|"--arc49"|"--rt-off"|"--verify"|"--verify-tour"|"--drone")){return None}
    if args.iter().any(|s|s.starts_with("--") && (s.contains("240") || s.contains("242")) && !matches!(s.as_str(),"--route240"|"--arm240"|"--burst240"|"--phase242")){return None}
    let value=|key:&str|->Option<&str>{
        let mut it=args.iter().enumerate().filter(|(_,s)|s.as_str()==key);
        let (i,_)=it.next()?;
        if it.next().is_some() {return None}
        args.get(i+1).map(String::as_str)
    };
    let mode=value("--duo")?;
    if !matches!(mode,"nora"|"nora-fixed"|"nora-photos"|"nora-stages"|"timing"|"photos"|"stages"){return None}
    let wanted=value("--arm240")?;
    let &(name,arm,library)=ARMS.iter().find(|a|a.0==wanted)?;
    let route=match value("--route240")? {"0"=>0,"1"=>1,"2"=>2,"3"=>3,_=>return None};
    if route!=0 && !mode.starts_with("nora"){return None}
    let burst=if args.iter().any(|s|s=="--burst240") {
        if mode!="nora-photos" {return None}
        match value("--burst240")? {"4"=>4,"8"=>8,_=>return None}
    } else {0};
    let phase=if args.iter().any(|s|s=="--phase242") {
        // S, SF, SD and SFD: both sides share one shadow cache and differ in the library only.
        if mode!="nora-fixed" || arm!=Arm::S {return None}
        match value("--phase242")? {"0"=>Some(0),"1"=>Some(1),_=>return None}
    } else {None};
    Some(Config{name,arm,library,phase,route,burst,nora:mode.starts_with("nora")})
}
pub(super) fn init(args:&[String], trial:bool)->bool {
    if !args.iter().any(|s|s.starts_with("--") && (s.contains("240") || s.contains("242"))) {return true}
    match parse(args,trial) {
        Some(c) if TRIAL.set(c).is_ok() => {
            LIVE.store(true,Ordering::Release);
            eprintln!("Duo240 arm={} route={} burst={}", c.name,c.route,c.burst);
            if let Some(p)=c.phase {eprintln!("Duo242 phase={p} original=A candidate={}",c.library.name());}
            true
        },
        _=>{ stop(); eprintln!("Duo240 refused");false }
    }
}
pub(super) fn enabled()->bool{LIVE.load(Ordering::Relaxed)}
pub(super) fn stop(){LIVE.store(false,Ordering::Release);}
fn cfg()->Config{
    if LIVE.load(Ordering::Acquire) {TRIAL.get().copied().unwrap_or(OFF)} else {OFF}
}
/// The library the arm names. The scene always keeps A and builds this one beside it.
pub(super) fn library()->Pick{cfg().library}
/// Read once by `Scene::build`.
pub(super) fn second()->Option<Pick>{cfg().second()}
pub(super) fn phase()->Option<u8>{cfg().phase}
/// Called by `Trial::advance` with the number of committed frames, before anything is drawn.
pub(super) fn frame(n:usize){
    if let Some(p)=phase() {SIDE.store(phase242::candidate(n,p),Ordering::Relaxed);}
}
/// Asked in every frame. After `stop` it is false and the same scene draws A again.
pub(super) fn candidate()->bool{cfg().drawn(SIDE.load(Ordering::Relaxed))}
/// The library this frame should use.
pub(super) fn asked()->Pick{if candidate() {library()} else {Pick::A}}
pub(super) fn shadow()->bool{matches!(cfg().arm,Arm::S|Arm::SR|Arm::SM)}
pub(super) fn force()->bool{cfg().arm==Arm::SR}
/// M4 tile culling is enabled only on the 4 Nora/Stress240 Arc07 test routes.
pub(super) fn mirror()->bool{cfg().nora && matches!(cfg().arm,Arm::M|Arm::SM)}
pub(super) fn route()->u8{cfg().route}
pub(super) fn burst()->usize{cfg().burst as usize}
pub(super) fn label(i:usize)->&'static str{
    match route() { r @ 1..=3 => super::route::stress240::LABELS[r as usize-1][i], _=>super::route::nora::LABELS[i] }
}
#[derive(Clone,Copy,Default)]
pub(super) struct Sample {pub arm:&'static str,pub route:u8,pub redraw:u32,pub reflected:u64,pub skipped:u64,pub main:u64}
thread_local!{static FRAME:Cell<Sample>=Cell::new(Sample::default());}
pub(super) fn clear(){
 let c=cfg();
 FRAME.set(Sample{arm:c.name,route:c.route,..Default::default()});
}
pub(super) fn redrawn(){FRAME.set(Sample{redraw:FRAME.get().redraw.saturating_add(1),..FRAME.get()});}
pub(super) fn reflect(total:u64,cut:u64){let f=FRAME.get();FRAME.set(Sample{reflected:f.reflected.saturating_add(total),skipped:f.skipped.saturating_add(cut),..f});}
pub(super) fn main_pass(n:u64){let f=FRAME.get();FRAME.set(Sample{main:f.main.saturating_add(n),..f});}
pub(super) fn sample()->Sample{FRAME.get()}
#[cfg(test)]
mod tests {
    use super::*;
    fn get(s:&str,t:bool)->Option<Config>{parse(&s.split_whitespace().map(String::from).collect::<Vec<_>>(),t)}
    #[test]fn rejects_mixed_and_invalid(){
        let s="--duo nora --arm240 SM --route240 2";
        assert!(get(s,false).is_none());
        for a in ["--ghost240 x","--duo nora","--arm240 A","--route240 0","--arc49","--experiment218 FT","--burst240 4","--rt-off"] {
            assert!(get(&format!("{s} {a}"),true).is_none());
        }
        for invalid in ["--duo timing --arm240 S --route240 2","--duo nora --arm240 L --route240 1","--duo photos --arm240 A","--duo nora --arm240 M --route240 4"]{
            assert!(get(invalid,true).is_none());
        }
        assert_eq!(get(s,true).unwrap().arm,Arm::SM);
        assert_eq!(get("--duo nora-photos --arm240 SR --route240 0 --burst240 8",true).unwrap().burst,8);
    }
    #[test]fn grid(){assert!(get("--duo nora-fixed --arm240 S --route240 1",true).is_some());}
    #[test]fn arms_keep_their_meaning(){
        let run=|a:&str|get(&format!("--duo nora --arm240 {a} --route240 0"),true);
        for (name,arm,library) in ARMS {
            let c=run(name).unwrap();
            assert_eq!((c.name,c.arm,c.library,c.phase),(name,arm,library,None));
            let own=library!=Pick::A;
            assert_eq!(c.second(),own.then_some(library));
            assert_eq!((c.drawn(false),c.drawn(true)),(own,own));
            assert_eq!(name.starts_with('S'),matches!(arm,Arm::S|Arm::SM|Arm::SR));
            assert_eq!(name.ends_with('M'),matches!(arm,Arm::M|Arm::SM));
            assert_eq!(name.trim_start_matches('S').trim_end_matches('M')==library.name(),library!=Pick::A || name=="A");
            assert_eq!(ARMS.iter().filter(|a|a.0==name).count(),1);
        }
        for a in ["","a","f","Fd","DF","FS","SA","SB","SDF","SFM","MF","SRF","SFDS"] {assert!(run(a).is_none(),"{a}");}
        // Ordinary launches build nothing, and `stop` leaves no side behind.
        assert_eq!((OFF.name,OFF.library,OFF.nora,OFF.second(),OFF.drawn(false),OFF.drawn(true)),("A",Pick::A,false,None,false,false));
    }
    #[test]fn libraries_work_in_photo_and_live_runs(){
        for mode in ["nora","nora-photos","nora-fixed","nora-stages"] {
            for (a,p) in [("F",Pick::F),("FM",Pick::F),("SF",Pick::F),("SD",Pick::D),("SFD",Pick::Fd)] {
                assert_eq!(get(&format!("--duo {mode} --arm240 {a} --route240 1"),true).unwrap().second(),Some(p));
            }
        }
    }
    #[test]fn m4_arms_keep_shadow_off_reject_sb_and_forbid_phase_switch(){
        for mode in ["nora","nora-fixed","nora-photos","nora-stages"] {
            assert!(get(&format!("--duo {mode} --arm240 SB --route240 0"),true).is_none());
            for route in 0..4 {
                for (name,arm,library,want_mirror) in [
                    ("A",Arm::A,Pick::A,false),
                    ("M",Arm::M,Pick::A,true),
                    ("F",Arm::A,Pick::F,false),
                    ("FM",Arm::M,Pick::F,true),
                ] {
                    let c=get(&format!("--duo {mode} --arm240 {name} --route240 {route}"),true).unwrap();
                    assert_eq!((c.arm,c.library,c.phase,c.nora),(arm,library,None,true));
                    assert!(!matches!(c.arm,Arm::S|Arm::SR|Arm::SM));
                    assert_eq!(c.nora && matches!(c.arm,Arm::M|Arm::SM),want_mirror);
                }
            }
        }
        for arm in ["M","FM"] {
            for bad in ["--phase242 0","--phase242 1","--rt-off","--arc49","--drone"] {
                assert!(get(&format!("--duo nora-fixed --arm240 {arm} --route240 0 {bad}"),true).is_none(),"{arm} {bad}");
            }
            for mode in ["timing","photos","stages"] {
                let c=get(&format!("--duo {mode} --arm240 {arm} --route240 0"),true).unwrap();
                assert!(!c.nora);
            }
        }
        assert!(get("--duo timing --arm240 SB --route240 0",true).is_none());
    }
    #[test]fn phase_is_closed(){
        let s="--duo nora-fixed --arm240 SF --route240 1 --phase242 0";
        for (name,arm,library) in ARMS {
            for p in 0..2 {
                let c=get(&s.replace("SF",name).replace("242 0",&format!("242 {p}")),true);
                assert_eq!(c.is_some(),arm==Arm::S,"{name}");
                if let Some(c)=c {assert_eq!((c.phase,c.second(),c.drawn(false),c.drawn(true)),(Some(p),Some(library),false,true));}
            }
        }
        assert!(get(s,false).is_none());
        for (a,b) in [("242 0","242 2"),("242 0","242"),("242 0","242 00"),("242 0","242 -1"),("--phase242 0","--phase242=0"),
            ("242 0","242 0 --phase242 0"),("242 0","242 0 --phase242 1"),("242 0","242 0 --lib242 F"),("--phase242","--phase240"),
            ("nora-fixed","nora"),("nora-fixed","nora-photos"),("nora-fixed","nora-stages"),("nora-fixed","timing"),
            ("--arm240 SF ",""),("--route240 1 ","")] {
            assert!(get(&s.replace(a,b),true).is_none(),"{b}");
        }
        // Alone it reaches `parse` too, and is refused there.
        assert!(get("--duo nora-fixed --phase242 0",true).is_none());
        assert!(!init(&["--phase242".to_string(),"0".into()],false));
    }
    #[test]fn frame_isolated(){clear();redrawn();reflect(123,34);reflect(20,12);main_pass(1);let f=sample();assert_eq!((f.redraw,f.reflected,f.skipped,f.main),(1,143,46,1));clear();assert_eq!(sample().reflected,0);}
}
