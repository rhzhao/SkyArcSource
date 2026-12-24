
#![allow(dead_code)]
fn arg(i:usize)->String { std::env::args().nth(i).unwrap() }
fn yes(k:&str)->bool {arg(4)==k}
mod lab218 {
    #[derive(Clone,Copy)]
    pub enum Arm {A,VS,VO}
    pub fn arm()->Arm {match requested(){"VS"=>Arm::VS,"VO"=>Arm::VO,_=>Arm::A}}
    fn requested()->&'static str {match super::arg(1).as_str(){"VS"=>"VS","VO"=>"VO",_=>"A"}}
    fn actual()->String {if super::yes("mixed"){"A".into()}else{requested().into()}}
    fn seal()->String {"7777777777777777".into()}
    pub static V3_ARGS:std::sync::OnceLock<bool>=std::sync::OnceLock::new();
    fn json_escape(s: &str) -> String {
    let mut o = String::with_capacity(s.len());
    for c in s.chars() {
        match c {
            '"' => o.push_str("\\\""),
            '\\' => o.push_str("\\\\"),
            c if (c as u32) < 0x20 || c == '\u{7f}' => o.push_str(&format!("\\u{:04x}", c as u32)),
            c => o.push(c),
        }
    }
    o
}


    type Artifact = (String, u64, u32);
struct Close {
    closed: bool,
    parts: Vec<(&'static str, bool, Vec<Artifact>)>,
    expected: Vec<&'static str>,
    late: Vec<&'static str>,
}
// N01-R6-03: the closed flag, registrations, declarations and the snapshot
// all live under this one lock, so no registration can slip between the
// check and the close.
static CLOSE: std::sync::Mutex<Close> = std::sync::Mutex::new(Close { closed: false, parts: Vec::new(), expected: Vec::new(), late: Vec::new() });

fn register(name: &'static str, ok: bool, files: Vec<Artifact>) {
    match CLOSE.lock() {
        Ok(mut c) if c.closed => {
            c.late.push(name);
            eprintln!("Duo219 stale close_part name={name} ok={ok} after close");
        }
        Ok(mut c) => c.parts.push((name, ok, files)),
        Err(_) => eprintln!("Duo219 stale close_part name={name} ok={ok} lock poisoned"),
    }
}
/// A finalizer's own verdict (e.g. "V1", "V3"), before trial_closed().
#[allow(dead_code)] // called by V1/V3 finalizers when they adopt it
pub(super) fn close_part(name: &'static str, ok: bool) {
    register(name, ok, Vec::new());
}
/// J01-R4-03 (parallel trial): the same, with the part's published files as
/// (file, bytes, crc32). Only extends the closed line; no new file is written.
#[allow(dead_code)]
pub(super) fn close_part_artifacts(name: &'static str, ok: bool, files: &[(&str, u64, u32)]) {
    register(name, ok, files.iter().map(|(f, b, c)| (f.to_string(), *b, *c)).collect());
}
/// A part declares that it must register before the close.
#[allow(dead_code)]
pub(super) fn expect_part(name: &'static str) {
    match CLOSE.lock() {
        Ok(c) if c.closed => eprintln!("Duo219 stale expect_part name={name} after close"),
        Ok(mut c) => {
            if !c.expected.contains(&name) {
                c.expected.push(name);
            }
        }
        Err(_) => eprintln!("Duo219 stale expect_part name={name} lock poisoned"),
    }
}
fn implied_parts() -> Vec<&'static str> {
    let mut v = Vec::new();
    if matches!(arm(), Arm::VS | Arm::VO) {
        v.push("V1");
    }
    if V3_ARGS.get().copied().unwrap_or(false) {
        v.push("V3");
    }
    v
}
pub(super) fn trial_closed() {
    // Close and snapshot in one critical section; a poisoned lock still
    // closes once (valid=false) and later calls print nothing.
    let line = match CLOSE.lock() {
        Ok(mut c) => (!std::mem::replace(&mut c.closed, true)).then(|| verdict_of(Some(&c)).1),
        Err(_) => (!POISON_CLOSED.swap(true, std::sync::atomic::Ordering::AcqRel)).then(|| verdict_of(None).1),
    };
    if let Some(line) = line {
        eprintln!("{line}");
    }
}
static POISON_CLOSED: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
/// (valid, `Duo219 closed {...}` line) from the current registry; pure apart
/// from reading it, so the poisoned/missing/late rules are unit-testable.
fn close_verdict() -> (bool, String) {
    match CLOSE.lock() {
        Ok(c) => verdict_of(Some(&c)),
        Err(_) => verdict_of(None),
    }
}
/// Verdict from a registry snapshot taken under the lock (None = poisoned).
fn verdict_of(c: Option<&Close>) -> (bool, String) {
    let (lock, parts, mut expected, late) = match c {
        Some(c) => ("ok", c.parts.iter().map(|(n, ok, f)| (*n, *ok, f.clone())).collect::<Vec<_>>(), c.expected.clone(), c.late.clone()),
        None => ("poisoned", Vec::new(), Vec::new(), Vec::new()),
    };
    for n in implied_parts() {
        if !expected.contains(&n) {
            expected.push(n);
        }
    }
    let names: Vec<&str> = parts.iter().map(|p| p.0).collect();
    let missing: Vec<&str> = expected.iter().copied().filter(|e| !names.contains(e)).collect();
    // R6 "unknown means reject": a registered part nobody expected.
    let unexpected: Vec<&str> = names.iter().copied().filter(|n| !expected.contains(n)).collect();
    let mut duplicate: Vec<&str> = names.iter().copied().filter(|n| names.iter().filter(|m| *m == n).count() > 1).collect();
    duplicate.dedup();
    let valid = lock == "ok" && missing.is_empty() && unexpected.is_empty() && duplicate.is_empty() && late.is_empty() && parts.iter().all(|p| p.1);
    let q = |v: &[&str]| v.iter().map(|n| format!("\"{}\"", json_escape(n))).collect::<Vec<_>>().join(",");
    let list: Vec<String> = parts.iter().map(|(n, ok, files)| {
        let f: Vec<String> = files.iter().map(|(file, bytes, crc)| format!("{{\"file\":\"{}\",\"bytes\":{bytes},\"crc32\":\"{crc:08x}\"}}", json_escape(file))).collect();
        format!("{{\"name\":\"{}\",\"ok\":{ok},\"artifacts\":[{}]}}", json_escape(n), f.join(","))
    }).collect();
    (valid, format!("Duo219 closed {{\"schema\":2,\"valid\":{valid},\"lock\":\"{lock}\",\"registered\":{},\"expected\":[{}],\"missing\":[{}],\"unexpected\":[{}],\"duplicate\":[{}],\"late\":[{}],\"parts\":[{}],\"requested\":\"{}\",\"actual\":\"{}\",\"seal\":\"{}\"}}",
        parts.len(), q(&expected), q(&missing), q(&unexpected), q(&duplicate), q(&late), list.join(","), json_escape(requested()), json_escape(&actual()), seal()))
}


}
mod geometry {pub mod v219 { pub fn finish()->bool {!crate::yes("v1bad")} }}
mod v3 {
    pub fn launched()->bool {super::arg(3)=="yes"}
    pub fn requested()->bool {launched()}
    pub fn abort(_: &str) {}
}
mod render {
    pub struct Mock {pub scene:Option<Scene>}
    pub struct Scene {pub v3_probe:Option<Probe>}
    impl Scene {fn v3_close(&mut self,_:&str){}}
    pub struct Probe;
    impl Probe {
        fn publish(&mut self,ok:bool)->Result<(),String>{
            if ok && !crate::yes("v3bad"){Ok(())}else{Err("fake failure".into())}
        }
        fn fail(&mut self,_:&str){}
    }
    impl Mock {
            pub(super) fn finalize_v3(&mut self,v1_ok:bool) {
        use super::lab218::{arm, Arm};
        if !matches!(arm(),Arm::VO|Arm::VS){return;}
        let mut valid=v1_ok && !super::v3::launched();
        if super::v3::requested() {
            if let Some(scene)=self.scene.as_mut() {
                if let Some(mut probe)=scene.v3_probe.take() {
                    match probe.publish(v1_ok) {
                        Ok(())=>valid=true,
                        Err(why)=>probe.fail(&why),
                    }
                }
                scene.v3_close("missing final proof");
            }else{super::v3::abort("no scene at finalization");}
        }
        eprintln!("V219 closed valid={valid}");
        if super::v3::launched() {
            super::lab218::close_part("V3", valid);
        }
    }

    }
}
struct Harness {trial:Option<()>,gpu:render::Mock}
impl Harness {
    fn archived(&mut self) {
        
                    if matches!(lab218::arm(), lab218::Arm::VS | lab218::Arm::VO) {
                        let valid = geometry::v219::finish();
                        eprintln!("V219 closed valid={valid}");
                    }
                    self.trial = None;
                    lab218::trial_closed(); // C03 R4: last statement after all finalizers

    }
    fn standalone(&mut self) {
        
                    if matches!(lab218::arm(), lab218::Arm::VS | lab218::Arm::VO) {
                        let v1_ok = geometry::v219::finish();
                        lab218::close_part("V1", v1_ok);
                        eprintln!("V219 closed valid={v1_ok}");
                    }
                    self.trial = None;
                    lab218::trial_closed(); // C03 R4: last statement after all finalizers

    }
    fn joint(&mut self) {
        
                    if matches!(lab218::arm(), lab218::Arm::VS | lab218::Arm::VO) {
                        let v1_ok = geometry::v219::finish();
                        lab218::close_part("V1", v1_ok);
                        self.gpu.finalize_v3(v1_ok);
                    }
                    self.trial = None;
                    lab218::trial_closed(); // C03 R4: last statement after all finalizers

    }
}
fn main(){
    lab218::V3_ARGS.set(v3::launched()).unwrap();
    let probe=(!yes("no-probe")).then_some(render::Probe);
    let mut h=Harness{trial:Some(()),gpu:render::Mock{scene:Some(render::Scene{v3_probe:probe})}};
    if yes("extra"){lab218::close_part("foreign",true);}
    if yes("duplicate"){lab218::close_part("V1",true);}
    if yes("prior"){lab218::trial_closed();}
    if yes("missing"){lab218::expect_part("other");}
    if yes("unregistered"){h.archived()}else if arg(2)=="joint"{h.joint()}else{h.standalone()}
    assert!(h.trial.is_none());
    if yes("late_expect"){lab218::expect_part("too-late");}
    if yes("late_files"){lab218::close_part_artifacts("V3",true,&[("late",1,0)]);}
    if yes("late"){lab218::close_part("V1",true);}
    lab218::trial_closed(); // exact-once C03 guard
}
