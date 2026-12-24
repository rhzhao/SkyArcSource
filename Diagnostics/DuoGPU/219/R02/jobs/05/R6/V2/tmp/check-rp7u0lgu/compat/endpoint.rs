// CPU-only harness. Registry and completion blocks come from the assembled texts.
// Stub successful flush, probe publication and fixed arm metadata, never encode.
#![allow(dead_code)]
fn arg(v:&str)->bool {std::env::args().any(|s|s==v)}
mod lab218 {
    pub(super) enum Arm { A, VS, VO }
    pub(super) fn arm()->Arm {match requested() {"VS"=>Arm::VS,"VO"=>Arm::VO,_=>Arm::A}}
    fn requested()->&'static str {if super::arg("VS"){"VS"}else if super::arg("VO"){"VO"}else{"A"}}
    fn actual()->String {requested().into()}
    fn seal()->String {"0123456789abcdef".into()}
    fn json_escape(s:&str)->String {s.into()} // fixed ASCII fixture names only
    pub(super) static V3_ARGS:std::sync::OnceLock<bool>=std::sync::OnceLock::new();
    type Artifact = (String, u64, u32);
struct Close {
    parts: Vec<(&'static str, bool, Vec<Artifact>)>,
    expected: Vec<&'static str>,
    late: Vec<&'static str>,
}
static CLOSE: std::sync::Mutex<Close> = std::sync::Mutex::new(Close { parts: Vec::new(), expected: Vec::new(), late: Vec::new() });
static CLOSED: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

fn register(name: &'static str, ok: bool, files: Vec<Artifact>) {
    let late = CLOSED.load(std::sync::atomic::Ordering::Acquire);
    match CLOSE.lock() {
        Ok(mut c) if late => {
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
    if let Ok(mut c) = CLOSE.lock() {
        if !c.expected.contains(&name) {
            c.expected.push(name);
        }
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
    if CLOSED.swap(true, std::sync::atomic::Ordering::AcqRel) {
        return;
    }
    eprintln!("{}", close_verdict().1);
}
/// (valid, `Duo219 closed {...}` line) from the current registry; pure apart
/// from reading it, so the poisoned/missing/late rules are unit-testable.
fn close_verdict() -> (bool, String) {
    let (lock, parts, mut expected, late) = match CLOSE.lock() {
        Ok(c) => ("ok", c.parts.iter().map(|(n, ok, f)| (*n, *ok, f.clone())).collect::<Vec<_>>(), c.expected.clone(), c.late.clone()),
        Err(_) => ("poisoned", Vec::new(), Vec::new(), Vec::new()),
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
mod geometry {pub mod v219 {pub fn finish()->bool{!crate::arg("bad1")}}}
mod v3 {
    pub fn launched()->bool{crate::arg("proof")}
    pub fn requested()->bool{launched()}
    pub fn abort(_why:&str){}
}
mod render {
    pub struct Probe;
    impl Probe {
        fn publish(&mut self,v1_ok:bool)->Result<(),String>{
            if v1_ok && !crate::arg("bad3"){Ok(())}else{Err("failed".into())}
        }
        fn fail(&mut self,_why:&str){}
    }
    pub struct Scene {pub v3_probe:Option<Probe>}
    impl Scene {fn v3_close(&mut self,_why:&str){}}
    pub struct Dummy {pub scene:Option<Scene>}
    impl Dummy {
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
enum Action {Home}
struct Trial;
impl Trial {
    fn finished(&self,_now:())->bool {eprintln!("Duo done rows=690 interrupted=false");true}
}
struct Client {gpu:render::Dummy,trial:Option<Trial>}
impl Client {
    fn action(&self,_a:Action){}
    fn single(&mut self,t:&Trial,now:()){
                        if t.finished(now) {
                    if matches!(lab218::arm(), lab218::Arm::VS | lab218::Arm::VO) {
                        let v1_ok = geometry::v219::finish();
                        lab218::close_part("V1", v1_ok);
                        eprintln!("V219 closed valid={v1_ok}");
                    }
                    self.trial = None;
                    lab218::trial_closed(); // C03 R4: last statement after all finalizers
                    self.action(Action::Home);
                }
    }
    fn joint(&mut self,t:&Trial,now:()){
                        if t.finished(now) {
                    if matches!(lab218::arm(), lab218::Arm::VS | lab218::Arm::VO) {
                        let v1_ok = geometry::v219::finish();
                        lab218::close_part("V1", v1_ok);
                        self.gpu.finalize_v3(v1_ok);
                    }
                    self.trial = None;
                    lab218::trial_closed(); // C03 R4: last statement after all finalizers
                    self.action(Action::Home);
                }
    }
}
fn main(){
    lab218::V3_ARGS.set(arg("proof")).unwrap();
    let mut client=Client{trial:Some(Trial),gpu:render::Dummy{scene:Some(render::Scene{
        v3_probe:if arg("missing"){None}else{Some(render::Probe)}
    })}};
    eprintln!("Duo start mode=nora-stages run=cpu6 legs=1");
    if arg("other"){lab218::close_part("X",true);}
    if arg("duplicate"){lab218::close_part("V1",true);}
    if arg("joint"){client.joint(&Trial,());}else{client.single(&Trial,());}
    if arg("late"){lab218::close_part("V1",true);}
}
