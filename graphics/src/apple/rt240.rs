// Process-local flight diagnostics. No persistent settings and no changes to ordinary flights.
use std::{cell::Cell, sync::{OnceLock, atomic::{AtomicBool, Ordering}}};
#[derive(Clone, Copy, Debug, PartialEq)]
enum Arm { A, S, M, SM, SR, C, CR, CN }
#[derive(Clone, Copy, Debug)]
struct Config { arm: Arm, route: u8, burst: u8 }
const OFF: Config = Config {arm:Arm::A, route:0, burst:0};
static TRIAL: OnceLock<Config> = OnceLock::new();
static LIVE: AtomicBool = AtomicBool::new(false);
fn parse(args:&[String], trial:bool)->Option<Config>{
    if !trial || args.iter().any(|s|matches!(s.as_str(),"--experiment218"|"--arc49"|"--rt-off"|"--verify"|"--verify-tour"|"--drone")){return None}
    if args.iter().any(|s|s.starts_with("--") && s.contains("240") && !matches!(s.as_str(),"--route240"|"--arm240"|"--burst240")){return None}
    let value=|key:&str|->Option<&str>{
        let mut it=args.iter().enumerate().filter(|(_,s)|s.as_str()==key);
        let (i,_)=it.next()?;
        if it.next().is_some() {return None}
        args.get(i+1).map(String::as_str)
    };
    let mode=value("--duo")?;
    if !matches!(mode,"nora"|"nora-fixed"|"nora-photos"|"nora-stages"|"timing"|"photos"|"stages"){return None}
    let arm=match value("--arm240")? {"A"=>Arm::A,"S"=>Arm::S,"M"=>Arm::M,"SM"=>Arm::SM,"SR"=>Arm::SR,"C"=>Arm::C,"CR"=>Arm::CR,"CN"=>Arm::CN,_=>return None};
    let route=match value("--route240")? {"0"=>0,"1"=>1,"2"=>2,"3"=>3,_=>return None};
    if route!=0 && !mode.starts_with("nora"){return None}
    let burst=if args.iter().any(|s|s=="--burst240") {
        if mode!="nora-photos" {return None}
        match value("--burst240")? {"4"=>4,"8"=>8,_=>return None}
    } else {0};
    Some(Config{arm,route,burst})
}
pub(super) fn init(args:&[String], trial:bool)->bool {
    if !args.iter().any(|s|s.contains("240") && s.starts_with("--")) {return true}
    match parse(args,trial) {
        Some(c) if TRIAL.set(c).is_ok() => {
            LIVE.store(true,Ordering::Release);
            eprintln!("Duo240 arm={:?} route={} burst={}", c.arm,c.route,c.burst);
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
pub(super) fn shadow()->bool{matches!(cfg().arm,Arm::S|Arm::SR|Arm::SM)||layers()}
pub(super) fn force()->bool{matches!(cfg().arm,Arm::SR|Arm::CR)}
// C: S, with low plants redrawn over a copy of the crowns. CR: both, every frame.
// CN: S without any low plant. WRONG image, to price C and to test the comparison.
pub(super) fn layers()->bool{matches!(cfg().arm,Arm::C|Arm::CR|Arm::CN)}
pub(super) fn bare()->bool{cfg().arm==Arm::CN}
pub(super) fn mirror()->bool{matches!(cfg().arm,Arm::M|Arm::SM)}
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
 let arm=match c.arm{Arm::A=>"A",Arm::S=>"S",Arm::M=>"M",Arm::SM=>"SM",Arm::SR=>"SR",Arm::C=>"C",Arm::CR=>"CR",Arm::CN=>"CN"};
 FRAME.set(Sample{arm,route:c.route,..Default::default()});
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
    #[test]fn layer_arms_follow_s(){
        for (a,arm) in [("C",Arm::C),("CR",Arm::CR),("CN",Arm::CN)] {
            assert_eq!(get(&format!("--duo nora-fixed --arm240 {a} --route240 1"),true).unwrap().arm,arm);
            assert!(get(&format!("--duo nora-fixed --arm240 {a} --route240 1"),false).is_none());
        }
        assert!(!layers() && !bare() && !shadow() && !force());
    }
    #[test]fn grid(){assert!(get("--duo nora-fixed --arm240 S --route240 1",true).is_some());}
    #[test]fn frame_isolated(){clear();redrawn();reflect(123,34);reflect(20,12);main_pass(1);let f=sample();assert_eq!((f.redraw,f.reflected,f.skipped,f.main),(1,143,46,1));clear();assert_eq!(sample().reflected,0);}
}
