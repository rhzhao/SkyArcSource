// Process-local flight diagnostics. No persistent settings and no changes to ordinary flights.
use super::{phase242, pick240::Pick};
use std::{cell::Cell, sync::{OnceLock, atomic::{AtomicBool, Ordering}}};
#[derive(Clone, Copy, Debug, PartialEq)]
enum Arm { A, S, M, SM, SR, K, KR, KM, KRM, Z, ZR, ZM, ZHM }
#[derive(Clone, Copy, Debug)]
struct Config { name: &'static str, arm: Arm, library: Pick, phase: Option<u8>, route: u8, burst: u8, nora: bool }
const OFF: Config = Config {name:"A", arm:Arm::A, library:Pick::A, phase:None, route:0, burst:0, nora:false};
// Launch name, what the arm does to shadows and mirrors, material library. S is the legacy held tree shadow.
// K/KR/KM/KFM/KFRM add the shared `< 4 m` body+shadow hub (clear day only; never wraps S as K).
// KFRM is the canonical forced-redraw control for KFM (no phase switching on M/FM/K* arms).
const ARMS: [(&str, Arm, Pick); 17] = [
    ("A",Arm::A,Pick::A), ("S",Arm::S,Pick::A), ("M",Arm::M,Pick::A), ("SM",Arm::SM,Pick::A), ("SR",Arm::SR,Pick::A),
    ("F",Arm::A,Pick::F), ("FM",Arm::M,Pick::F), ("D",Arm::A,Pick::D), ("FD",Arm::A,Pick::Fd),
    ("SF",Arm::S,Pick::F), ("SD",Arm::S,Pick::D), ("SFD",Arm::S,Pick::Fd),
    ("K",Arm::K,Pick::A), ("KR",Arm::KR,Pick::A), ("KM",Arm::KM,Pick::A),
    ("KFM",Arm::KM,Pick::F), ("KFRM",Arm::KRM,Pick::F),
];
// 246: standalone H / HF / HFM (4-query helper skip; fresh library codes 42/43 and 52/53; no phase242).
const HELPER_ARMS: [(&str, Arm, Pick); 3] = [
    ("H",Arm::A,Pick::H), ("HF",Arm::A,Pick::Hf), ("HFM",Arm::M,Pick::Hf),
];
// 246g: standalone G (62/63) and GFM (72/73 + M4 mirror culling); no phase242.
const TERRAIN_ARMS: [(&str, Arm, Pick); 2] = [
    ("G",Arm::A,Pick::G), ("GFM",Arm::M,Pick::Gf),
];
// 247: conservative sun-space scissor on Original A LeafKey (pure Rust; no phase242).
// 250: ZHFM adds clear-day-only RT Arc07 Nora 0..3 arm (Z scissor + M4 mirror + existing HFM library 52).
const SCISSOR_ARMS: [(&str, Arm, Pick); 4] = [
    ("Z",Arm::Z,Pick::A), ("ZR",Arm::ZR,Pick::A), ("ZFM",Arm::ZM,Pick::F), ("ZHFM",Arm::ZHM,Pick::Hf),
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
    if let Some(&(name,arm,library))=HELPER_ARMS.iter().find(|a|a.0==wanted) {
        if arm==Arm::M && !mode.starts_with("nora"){return None}
        let route=match value("--route240")? {"0"=>0,"1"=>1,"2"=>2,"3"=>3,_=>return None};
        if route!=0 && !mode.starts_with("nora"){return None}
        let burst=if args.iter().any(|s|s=="--burst240") {
            if mode!="nora-photos" {return None}
            match value("--burst240")? {"4"=>4,"8"=>8,_=>return None}
        } else {0};
        if args.iter().any(|s|s=="--phase242") {return None}
        return Some(Config{name,arm,library,phase:None,route,burst,nora:mode.starts_with("nora")});
    }
    if let Some(&(name,arm,library))=TERRAIN_ARMS.iter().find(|a|a.0==wanted) {
        if arm==Arm::M && !mode.starts_with("nora"){return None}
        let route=match value("--route240")? {"0"=>0,"1"=>1,"2"=>2,"3"=>3,_=>return None};
        if route!=0 && !mode.starts_with("nora"){return None}
        let burst=if args.iter().any(|s|s=="--burst240") {
            if mode!="nora-photos" {return None}
            match value("--burst240")? {"4"=>4,"8"=>8,_=>return None}
        } else {0};
        if args.iter().any(|s|s=="--phase242") {return None}
        return Some(Config{name,arm,library,phase:None,route,burst,nora:mode.starts_with("nora")});
    }
    if let Some(&(name,arm,library))=SCISSOR_ARMS.iter().find(|a|a.0==wanted) {
        if matches!(arm,Arm::ZM|Arm::ZHM) && !mode.starts_with("nora"){return None}
        let route=match value("--route240")? {"0"=>0,"1"=>1,"2"=>2,"3"=>3,_=>return None};
        if route!=0 && !mode.starts_with("nora"){return None}
        let burst=if args.iter().any(|s|s=="--burst240") {
            if mode!="nora-photos" {return None}
            match value("--burst240")? {"4"=>4,"8"=>8,_=>return None}
        } else {0};
        if args.iter().any(|s|s=="--phase242") {return None}
        if arm==Arm::ZHM {
            // ZHFM is strictly clear-day RT Arc07 Nora 0..3: require explicit --only-period 0
            // (Trial::new defaults omitted --only-period to dusk=1) and reject degraded overrides.
            if value("--only-period")!=Some("0") {return None}
            if args.iter().any(|s|matches!(s.as_str(),"--only-shot"|"--photo-weather"|"--mist-test"|"--full-mirror")) {return None}
            if args.iter().any(|s|s=="--quality") && value("--quality")!=Some("1") {return None}
            if args.iter().any(|s|s=="--period") && value("--period")!=Some("0") {return None}
        }
        return Some(Config{name,arm,library,phase:None,route,burst,nora:mode.starts_with("nora")});
    }
    let &(name,arm,library)=ARMS.iter().find(|a|a.0==wanted)?;
    if matches!(arm,Arm::KM|Arm::KRM) && !mode.starts_with("nora"){return None}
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
/// K: `< 4 m` low plants and foliage shadows share one conservative hub (clear day only;
/// abnormal K falls back atomically to A, never S). Disjoint from legacy `shadow()`.
pub(super) fn shared_low()->bool{matches!(cfg().arm,Arm::K|Arm::KR|Arm::KM|Arm::KRM)}
pub(super) fn shadow()->bool{matches!(cfg().arm,Arm::S|Arm::SR|Arm::SM)}
pub(super) fn force()->bool{matches!(cfg().arm,Arm::SR|Arm::KR|Arm::KRM)}
/// M4 tile culling is enabled only on the 4 Nora/Stress240 Arc07 test routes.
/// Z / ZR / ZFM / ZHFM: conservative sun-space scissor on Original A's LeafKey (disjoint from S/K).
pub(super) fn scissor()->bool{matches!(cfg().arm,Arm::Z|Arm::ZR|Arm::ZM|Arm::ZHM)}
/// ZHFM only: clear-day-only RT Arc07 gate using existing HFM library 52 (`Pick::Hf`).
pub(super) fn scissor_day_only()->bool{matches!(cfg().arm,Arm::ZHM)}
pub(super) fn scissor_force()->bool{matches!(cfg().arm,Arm::ZR)}
pub(super) fn mirror()->bool{cfg().nora && matches!(cfg().arm,Arm::M|Arm::SM|Arm::KM|Arm::KRM|Arm::ZM|Arm::ZHM)}
#[cfg(all(test, target_os = "macos"))]
pub(super) fn accepts(args:&[String], trial:bool)->bool{parse(args,trial).is_some()}
pub(super) fn route()->u8{cfg().route}
pub(super) fn burst()->usize{cfg().burst as usize}
pub(super) fn label(i:usize)->&'static str{
    match route() { r @ 1..=3 => super::route::stress240::LABELS[r as usize-1][i], _=>super::route::nora::LABELS[i] }
}
/// Per-frame execution receipt for Z / ZR / ZFM conservative foliage scissor (248).
/// Always `Off` (0) on A and all non-Z arms.
#[derive(Clone,Copy,Debug,Default,PartialEq,Eq)]
#[repr(u8)]
pub(super) enum ZMode { #[default] Off = 0, NoUpdate = 1, CacheHit = 2, Clipped = 3, FullFallback = 4 }
#[derive(Clone,Copy,Default)]
pub(super) struct Sample {pub arm:&'static str,pub route:u8,pub redraw:u32,pub reflected:u64,pub skipped:u64,pub main:u64,pub shared_k:bool,pub mirror_m:bool,pub z_used:bool,pub z_mode:ZMode,pub z_area:u32,pub z_bad:bool}
thread_local!{static FRAME:Cell<Sample>=Cell::new(Sample::default());}
pub(super) fn clear(){
 let c=cfg();
 FRAME.set(Sample{arm:c.name,route:c.route,..Default::default()});
}
pub(super) fn redrawn(){FRAME.set(Sample{redraw:FRAME.get().redraw.saturating_add(1),..FRAME.get()});}
pub(super) fn shared_used(){FRAME.set(Sample{shared_k:true,..FRAME.get()});}
pub(super) fn mirror_used(){FRAME.set(Sample{mirror_m:true,..FRAME.get()});}
pub(super) fn scissor_receipt(used:bool,mode:ZMode,area:u32,bad:bool){let f=FRAME.get();FRAME.set(Sample{z_used:used,z_mode:mode,z_area:area,z_bad:bad,..f});}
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
            assert_eq!(name.starts_with('K'),matches!(arm,Arm::K|Arm::KR|Arm::KM|Arm::KRM));
            assert_eq!(name.ends_with('M'),matches!(arm,Arm::M|Arm::SM|Arm::KM|Arm::KRM));
            assert_eq!(name.contains('R'),matches!(arm,Arm::SR|Arm::KR|Arm::KRM));
            let base=name.trim_start_matches('S').trim_start_matches('K').trim_end_matches('M').trim_end_matches('R');
            assert_eq!(base==library.name(),library!=Pick::A || name=="A");
            assert_eq!(ARMS.iter().filter(|a|a.0==name).count(),1);
        }
        for a in ["","a","f","k","kr","km","kfm","kfrm","Krfm","KRMF","KF","KRM","KMF","FKM","KS","SK","Fd","DF","FS","SA","SB","SDF","SFM","MF","SRF","SFDS"] {assert!(run(a).is_none(),"{a}");}
        // Ordinary launches build nothing, and `stop` leaves no side behind.
        assert_eq!((OFF.name,OFF.library,OFF.nora,OFF.second(),OFF.drawn(false),OFF.drawn(true)),("A",Pick::A,false,None,false,false));
    }
    #[test]fn libraries_work_in_photo_and_live_runs(){
        for mode in ["nora","nora-photos","nora-fixed","nora-stages"] {
            for (a,p) in [("F",Pick::F),("FM",Pick::F),("KFM",Pick::F),("KFRM",Pick::F),("SF",Pick::F),("SD",Pick::D),("SFD",Pick::Fd)] {
                assert_eq!(get(&format!("--duo {mode} --arm240 {a} --route240 1"),true).unwrap().second(),Some(p));
            }
        }
    }
    #[test]fn blend246_k_arms_keep_semantics_disjoint_from_s_and_reject_degraded_modes(){
        for mode in ["nora","nora-fixed","nora-photos","nora-stages"] {
            for route in 0..4 {
                for (name,arm,library,want_force,want_mirror) in [
                    ("K",Arm::K,Pick::A,false,false),
                    ("KR",Arm::KR,Pick::A,true,false),
                    ("KM",Arm::KM,Pick::A,false,true),
                    ("KFM",Arm::KM,Pick::F,false,true),
                    ("KFRM",Arm::KRM,Pick::F,true,true),
                ] {
                    let c=get(&format!("--duo {mode} --arm240 {name} --route240 {route}"),true).unwrap();
                    assert_eq!((c.arm,c.library,c.phase,c.nora),(arm,library,None,true));
                    assert!(matches!(c.arm,Arm::K|Arm::KR|Arm::KM|Arm::KRM));
                    assert!(!matches!(c.arm,Arm::S|Arm::SR|Arm::SM));
                    assert_eq!(matches!(c.arm,Arm::SR|Arm::KR|Arm::KRM),want_force);
                    assert_eq!(c.nora && matches!(c.arm,Arm::M|Arm::SM|Arm::KM|Arm::KRM),want_mirror);
                }
            }
        }
        for arm in ["K","KR","KM","KFM","KFRM"] {
            for bad in ["--phase242 0","--phase242 1","--rt-off","--arc49","--drone"] {
                assert!(get(&format!("--duo nora-fixed --arm240 {arm} --route240 0 {bad}"),true).is_none(),"{arm} {bad}");
            }
        }
        // KM / KFM / KFRM reject non-nora modes so M cannot be silently dropped.
        for arm in ["KM","KFM","KFRM"] {
            for mode in ["timing","photos","stages"] {
                assert!(get(&format!("--duo {mode} --arm240 {arm} --route240 0"),true).is_none(),"{mode} {arm}");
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
    #[test]fn helper246_arms_are_isolated_and_forbid_phase_switch(){
        for mode in ["nora","nora-fixed","nora-photos","nora-stages"] {
            for route in 0..4 {
                for (name,arm,library,want_mirror) in [
                    ("H",Arm::A,Pick::H,false),
                    ("HF",Arm::A,Pick::Hf,false),
                    ("HFM",Arm::M,Pick::Hf,true),
                ] {
                    let c=get(&format!("--duo {mode} --arm240 {name} --route240 {route}"),true).unwrap();
                    assert_eq!((c.name,c.arm,c.library,c.phase,c.nora),(name,arm,library,None,true));
                    assert_eq!(c.second(),Some(library));
                    assert_eq!((c.drawn(false),c.drawn(true)),(true,true));
                    assert!(!matches!(c.arm,Arm::S|Arm::SR|Arm::SM));
                    assert_eq!(c.nora && matches!(c.arm,Arm::M|Arm::SM),want_mirror);
                }
            }
        }
        assert_eq!(get("--duo nora-photos --arm240 H --route240 1 --burst240 4",true).unwrap().burst,4);
        assert!(get("--duo nora-fixed --arm240 H --route240 1 --burst240 4",true).is_none());
        // H and HF work on non-nora route 0 (same as F); HFM rejects non-nora so M4 is never silently dropped.
        for mode in ["timing","photos","stages"] {
            for (name,library) in [("H",Pick::H),("HF",Pick::Hf)] {
                let c=get(&format!("--duo {mode} --arm240 {name} --route240 0"),true).unwrap();
                assert_eq!((c.arm,c.library,c.phase,c.nora),(Arm::A,library,None,false));
                assert!(get(&format!("--duo {mode} --arm240 {name} --route240 1"),true).is_none());
            }
            assert!(get(&format!("--duo {mode} --arm240 HFM --route240 0"),true).is_none());
        }
        // No phase switch, no non-trial launch, no invalid combos or case drift.
        for arm in ["H","HF","HFM"] {
            assert!(get(&format!("--duo nora-fixed --arm240 {arm} --route240 0"),false).is_none());
            for bad in ["--phase242 0","--phase242 1","--rt-off","--arc49","--drone","--experiment218 C"] {
                assert!(get(&format!("--duo nora-fixed --arm240 {arm} --route240 0 {bad}"),true).is_none(),"{arm} {bad}");
            }
        }
        for bad in ["h","hf","hfm","FH","FHM","HM","SH","SHF","HD","HFD","KH","KHF","KHFM"] {
            assert!(get(&format!("--duo nora-fixed --arm240 {bad} --route240 0"),true).is_none(),"{bad}");
        }
    }
    #[test]fn terrain246_arms_are_isolated_and_forbid_phase_switch(){
        for mode in ["nora","nora-fixed","nora-photos","nora-stages"] {
            for route in 0..4 {
                for (name,arm,library,want_mirror) in [
                    ("G",Arm::A,Pick::G,false),
                    ("GFM",Arm::M,Pick::Gf,true),
                ] {
                    let c=get(&format!("--duo {mode} --arm240 {name} --route240 {route}"),true).unwrap();
                    assert_eq!((c.name,c.arm,c.library,c.phase,c.nora),(name,arm,library,None,true));
                    assert_eq!(c.second(),Some(library));
                    assert_eq!((c.drawn(false),c.drawn(true)),(true,true));
                    assert!(!matches!(c.arm,Arm::S|Arm::SR|Arm::SM|Arm::K|Arm::KR|Arm::KM|Arm::KRM));
                    assert_eq!(c.nora && matches!(c.arm,Arm::M|Arm::SM|Arm::KM|Arm::KRM),want_mirror);
                }
            }
        }
        assert_eq!(get("--duo nora-photos --arm240 G --route240 1 --burst240 4",true).unwrap().burst,4);
        assert!(get("--duo nora-fixed --arm240 G --route240 1 --burst240 4",true).is_none());
        // G works on non-nora route 0 (same as F/H); GFM rejects non-nora so M4 is never silently dropped.
        for mode in ["timing","photos","stages"] {
            let c=get(&format!("--duo {mode} --arm240 G --route240 0"),true).unwrap();
            assert_eq!((c.arm,c.library,c.phase,c.nora),(Arm::A,Pick::G,None,false));
            assert!(get(&format!("--duo {mode} --arm240 G --route240 1"),true).is_none());
            assert!(get(&format!("--duo {mode} --arm240 GFM --route240 0"),true).is_none());
        }
        for arm in ["G","GFM"] {
            assert!(get(&format!("--duo nora-fixed --arm240 {arm} --route240 0"),false).is_none());
            for bad in ["--phase242 0","--phase242 1","--rt-off","--arc49","--drone","--experiment218 C"] {
                assert!(get(&format!("--duo nora-fixed --arm240 {arm} --route240 0 {bad}"),true).is_none(),"{arm} {bad}");
            }
        }
        for bad in ["g","gf","GF","gfm","GM","FG","FGM","SG","SGF","KG","KGFM","HG","HGFM","GD","GFD"] {
            assert!(get(&format!("--duo nora-fixed --arm240 {bad} --route240 0"),true).is_none(),"{bad}");
        }
    }
    #[test]fn scissor247_arms_are_isolated_and_forbid_phase_switch(){
        for mode in ["nora","nora-fixed","nora-photos","nora-stages"] {
            for route in 0..4 {
                for (name,arm,library,want_force,want_mirror) in [
                    ("Z",Arm::Z,Pick::A,false,false),
                    ("ZR",Arm::ZR,Pick::A,true,false),
                    ("ZFM",Arm::ZM,Pick::F,false,true),
                ] {
                    let c=get(&format!("--duo {mode} --arm240 {name} --route240 {route}"),true).unwrap();
                    assert_eq!((c.name,c.arm,c.library,c.phase,c.nora),(name,arm,library,None,true));
                    assert!(matches!(c.arm,Arm::Z|Arm::ZR|Arm::ZM));
                    assert!(!matches!(c.arm,Arm::S|Arm::SR|Arm::SM|Arm::K|Arm::KR|Arm::KM|Arm::KRM));
                    assert_eq!(matches!(c.arm,Arm::ZR),want_force);
                    assert_eq!(c.nora && matches!(c.arm,Arm::ZM),want_mirror);
                }
            }
        }
        assert_eq!(get("--duo nora-photos --arm240 Z --route240 1 --burst240 4",true).unwrap().burst,4);
        assert!(get("--duo nora-fixed --arm240 Z --route240 1 --burst240 4",true).is_none());
        for mode in ["timing","photos","stages"] {
            for (name,arm) in [("Z",Arm::Z),("ZR",Arm::ZR)] {
                let c=get(&format!("--duo {mode} --arm240 {name} --route240 0"),true).unwrap();
                assert_eq!((c.arm,c.library,c.phase,c.nora),(arm,Pick::A,None,false));
                assert!(get(&format!("--duo {mode} --arm240 {name} --route240 1"),true).is_none());
            }
            assert!(get(&format!("--duo {mode} --arm240 ZFM --route240 0"),true).is_none());
        }
        for arm in ["Z","ZR","ZFM"] {
            assert!(get(&format!("--duo nora-fixed --arm240 {arm} --route240 0"),false).is_none());
            for bad in ["--phase242 0","--phase242 1","--rt-off","--arc49","--drone","--experiment218 C"] {
                assert!(get(&format!("--duo nora-fixed --arm240 {arm} --route240 0 {bad}"),true).is_none(),"{arm} {bad}");
            }
        }
        for bad in ["z","zr","zfm","ZF","ZM","ZRFM","SZ","KZ","ZH","ZG","FZ"] {
            assert!(get(&format!("--duo nora-fixed --arm240 {bad} --route240 0"),true).is_none(),"{bad}");
        }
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
    #[test]fn frame_isolated(){clear();redrawn();shared_used();mirror_used();reflect(123,34);reflect(20,12);main_pass(1);let f=sample();assert_eq!((f.redraw,f.reflected,f.skipped,f.main,f.shared_k,f.mirror_m,f.z_used,f.z_mode,f.z_area,f.z_bad),(1,143,46,1,true,true,false,ZMode::Off,0,false));scissor_receipt(true,ZMode::Clipped,1_867_776,false);let s=sample();assert_eq!((s.z_used,s.z_mode as u8,s.z_area,s.z_bad),(true,3,1_867_776,false));clear();let z=sample();assert_eq!((z.reflected,z.shared_k,z.mirror_m,z.z_used,z.z_mode,z.z_area,z.z_bad),(0,false,false,false,ZMode::Off,0,false));}
    #[test]fn zreceipt_modes_and_three_arms_never_collide(){
        assert_eq!([ZMode::Off as u8,ZMode::NoUpdate as u8,ZMode::CacheHit as u8,ZMode::Clipped as u8,ZMode::FullFallback as u8],[0,1,2,3,4]);
        let sig=|name:&str|{
            let c=get(&format!("--duo nora-fixed --arm240 {name} --route240 0"),true).unwrap();
            (c.arm,c.library,matches!(c.arm,Arm::Z|Arm::ZR|Arm::ZM|Arm::ZHM),matches!(c.arm,Arm::ZR),c.nora && matches!(c.arm,Arm::M|Arm::SM|Arm::KM|Arm::KRM|Arm::ZM|Arm::ZHM))
        };
        let (sz,szr,szfm)=(sig("Z"),sig("ZR"),sig("ZFM"));
        assert_eq!(sz,(Arm::Z,Pick::A,true,false,false));
        assert_eq!(szr,(Arm::ZR,Pick::A,true,true,false));
        assert_eq!(szfm,(Arm::ZM,Pick::F,true,false,true));
        assert!(sz!=szr && sz!=szfm && szr!=szfm);
        for &(name,_,_) in ARMS.iter().chain(HELPER_ARMS.iter()).chain(TERRAIN_ARMS.iter()) {
            let (_,_,is_z,is_zr,_)=sig(name);
            assert!(!is_z && !is_zr,"non-Z arm {name} leaked into scissor");
        }
    }
    #[test]fn zhfm_clear_day_only_entries_isolation_and_library_52(){
        for mode in ["nora","nora-fixed","nora-photos","nora-stages"] {
            for route in 0..4u8 {
                let c=get(&format!("--quality 1 --duo {mode} --only-period 0 --arm240 ZHFM --route240 {route}"),true).unwrap();
                assert_eq!((c.name,c.arm,c.library,c.phase,c.route,c.burst,c.nora),("ZHFM",Arm::ZHM,Pick::Hf,None,route,0,true));
                assert_eq!(c.second(),Some(Pick::Hf));
                assert_eq!((c.drawn(false),c.drawn(true)),(true,true));
                assert_eq!(phase242::number(c.library,false),52);
                assert!(matches!(c.arm,Arm::Z|Arm::ZR|Arm::ZM|Arm::ZHM));
                assert!(c.arm==Arm::ZHM);
                assert!(!matches!(c.arm,Arm::ZR|Arm::S|Arm::SR|Arm::SM|Arm::K|Arm::KR|Arm::KM|Arm::KRM));
                assert!(c.nora && matches!(c.arm,Arm::M|Arm::SM|Arm::KM|Arm::KRM|Arm::ZM|Arm::ZHM));
            }
        }
        assert_eq!(get("--duo nora-photos --only-period 0 --arm240 ZHFM --route240 2 --burst240 4",true).unwrap().burst,4);
        assert_eq!(get("--duo nora-photos --only-period 0 --arm240 ZHFM --route240 3 --burst240 8",true).unwrap().burst,8);
        assert!(get("--duo nora-fixed --only-period 0 --arm240 ZHFM --route240 0 --burst240 4",true).is_none());
        assert!(get("--duo nora-photos --only-period 0 --arm240 ZHFM --route240 0 --burst240 2",true).is_none());
        // Non-trial / ordinary launch must be rejected.
        assert!(get("--duo nora-fixed --only-period 0 --arm240 ZHFM --route240 0",false).is_none());
        // Missing --only-period (Trial::new defaults to dusk=1) and non-day periods must be rejected.
        assert!(get("--duo nora-fixed --arm240 ZHFM --route240 0",true).is_none());
        for bad_period in ["--only-period 1","--only-period 2","--only-period 3","--only-period 00","--only-period -1","--only-period=0","--only-period 0 --only-period 0","--only-period 0 --only-period 1"] {
            assert!(get(&format!("--duo nora-fixed --arm240 ZHFM --route240 0 {bad_period}"),true).is_none(),"{bad_period}");
        }
        // Non-nora modes and out-of-range routes must be rejected.
        for mode in ["timing","photos","stages","city","check","shock","airframe"] {
            assert!(get(&format!("--duo {mode} --only-period 0 --arm240 ZHFM --route240 0"),true).is_none(),"{mode}");
        }
        for bad_route in ["4","-1","00"] {
            assert!(get(&format!("--duo nora-fixed --only-period 0 --arm240 ZHFM --route240 {bad_route}"),true).is_none(),"{bad_route}");
        }
        // Phase mixing, non-RT, non-Arc07, and degraded overrides must be rejected.
        for bad in ["--phase242 0","--phase242 1","--rt-off","--arc49","--drone","--experiment218 C","--verify","--verify-tour","--quality 0","--quality 2","--quality 1 --quality 1","--period 1","--period 2","--period 3","--only-shot 1","--photo-weather 1","--mist-test clear","--full-mirror","--ghost240 x","--lib242 HF"] {
            assert!(get(&format!("--duo nora-fixed --only-period 0 --arm240 ZHFM --route240 0 {bad}"),true).is_none(),"{bad}");
        }
        // Wrong-case, wrong-generation, or cross-library arm names must be rejected.
        for bad in ["zhfm","Zhfm","ZHF","ZHR","ZH","ZHM","ZHRM","ZHFMR","ZRHF","ZRHFM","ZFHM","HZFM","HZM","ZGFM","ZG","ZKFM","KZHFM","SZHFM","ZHFM2","ZFMH"] {
            assert!(get(&format!("--duo nora-fixed --only-period 0 --arm240 {bad} --route240 0"),true).is_none(),"{bad}");
        }
        // All 4 Z-family arms stay pairwise distinct and existing control arms stay intact.
        let szhfm=get("--duo nora-fixed --only-period 0 --arm240 ZHFM --route240 0",true).unwrap();
        let szfm=get("--duo nora-fixed --arm240 ZFM --route240 0",true).unwrap();
        let shfm=get("--duo nora-fixed --arm240 HFM --route240 0",true).unwrap();
        assert_eq!((szfm.arm,szfm.library),(Arm::ZM,Pick::F));
        assert_eq!((shfm.arm,shfm.library),(Arm::M,Pick::Hf));
        assert_ne!(szhfm.arm,szfm.arm);
        assert_ne!(szhfm.library,szfm.library);
        assert_ne!(szhfm.arm,shfm.arm);
        assert_eq!(szhfm.library,shfm.library);
    }
}
