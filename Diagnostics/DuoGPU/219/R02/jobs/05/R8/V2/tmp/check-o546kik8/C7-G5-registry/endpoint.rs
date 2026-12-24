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
// Single-row V3 callback criterion. The numeric strings are synthetic.
fn callback(i:usize, seen:&str, displayed:&str, show:&str, gpu_end:&str)->Result<(),String>{
    let (submit,gpu,presented)=(0.,0.,0.);
    let mut t=vec![String::new();22]; let mut f=vec![String::new();37]; let r=vec![String::new();16];
    t[0]=(i+1).to_string(); t[14]="1".into(); t[20]=seen.into(); t[21]=displayed.into();
    f[30]="2".into(); f[31]=gpu_end.into(); f[29]=show.into(); f[32]="4".into(); f[33]="0".into();
            let serial = (i + 1).to_string();
        let number = |v: &String| {
            v.parse::<f64>()
                .ok()
                .filter(|v| v.is_finite())
                .ok_or_else(|| format!("invalid stamp {serial}"))
        };
        let (sub, start, end, show) = (
            number(&t[14])?,
            number(&f[30])?,
            number(&f[31])?,
            number(&f[29])?,
        );
        if t[0] == serial && t[20] != "1" {
            return Err(if i == 689 {
                "missing final presentation callback 690".to_owned()
            } else {
                format!("missing presentation callback {serial}")
            });
        }
        if t[0] != serial
            || t[1] != f[0]
            || t[2] != f[4]
            || t[3..6] != r[3..6]
            || f[32] != "4"
            || f[33] != "0"
            || !(submit < sub && sub <= start && gpu < start && start < end)
            || !((show == 0. && t[21] == "0") || (t[21] == "1" && show >= end && show > presented))
        {
            return Err(format!(
                "missing submit, completion or presentation callback {serial}"
            ));
        }

    Ok(())
}
fn main(){
    if arg("callbacks"){
        assert!(callback(689,"1","1","4","3").is_ok());
        assert!(callback(689,"1","0","0","3").is_ok());
        assert_eq!(callback(689,"0","0","-1","3").unwrap_err(),"missing final presentation callback 690");
        assert_eq!(callback(30,"0","0","-1","3").unwrap_err(),"missing presentation callback 31");
        for (seen,displayed,show,end) in [("1","0","-1","3"),("1","1","4","NaN"),
             ("1","1","4","2"),("1","1","1","3"),("1","0","4","3")] {
            assert!(callback(689,seen,displayed,show,end).is_err());
        }
        return;
    }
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
