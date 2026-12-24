#![allow(unused)]
mod lab218 {
mod table {pub const STATE:&str="fixture";}
fn diag_init(_: &[String]){}
fn actual()->String{arm().name().to_owned()}
fn seal()->String{"7777777777777777".into()}
use std::sync::OnceLock;

#[derive(Debug, PartialEq, Eq, Clone, Copy, Default)]
pub(super) enum Arm {
    #[default]
    A,
    VS,
    VO,
    V,
    G,
    GS,
    FS,
    F,
    F2,
    GP,
}
pub(super) const ARMS: [Arm; 10] =
    [Arm::A, Arm::VS, Arm::VO, Arm::V, Arm::G, Arm::GS, Arm::FS, Arm::F, Arm::F2, Arm::GP];
impl Arm {
    // 218 experiments are closed. Kept so former call sites stay A.
    pub(super) const fn terrain(self) -> bool { false }
    pub(super) const fn sea(self) -> bool { false }
    pub(super) const fn city(self) -> bool { false }
    pub(super) const fn name(self) -> &'static str {
        match self {
            Self::A => "A", Self::VS => "VS", Self::VO => "VO", Self::V => "V",
            Self::G => "G", Self::GS => "GS", Self::FS => "FS", Self::F => "F",
            Self::F2 => "F2", Self::GP => "GP",
        }
    }
    /// Arms that swap MSL libraries. VS/VO/V are Rust-side (V1) and use A libraries.
    pub(super) const fn library_dir(self) -> Option<&'static str> {
        match self {
            Self::G | Self::GS | Self::FS | Self::F | Self::F2 | Self::GP => Some(self.name()),
            Self::A | Self::VS | Self::VO | Self::V => None,
        }
    }
    fn from_args(args: &[String], trial: bool) -> (Self, String) {
        let mut a = args.iter().enumerate().filter(|(_, v)| v.as_str() == "--experiment219");
        let Some((i, _)) = a.next() else {
            // A leftover 218 flag must read back as a mismatch, never as a valid A.
            let old = args.iter().any(|v| v == "--experiment218");
            return (Self::A, if old { "experiment218-closed" } else { "A" }.into());
        };
        let raw = args.get(i + 1).cloned().unwrap_or_else(|| "?".into());
        if a.next().is_some() {
            return (Self::A, "duplicate".into());
        }
        if !trial {
            return (Self::A, format!("{raw}(untrialled)"));
        }
        (ARMS.into_iter().find(|x| x.name() == raw).unwrap_or(Self::A), raw)
    }
}
static ACTIVE: OnceLock<Arm> = OnceLock::new();
static REQUESTED: OnceLock<String> = OnceLock::new();
static TRIAL: OnceLock<bool> = OnceLock::new();
static RT_OFF: OnceLock<bool> = OnceLock::new();
static RECOVER: OnceLock<bool> = OnceLock::new();
/// `--v3-proof` / `--v3-hiz`: the V3 finalizer must register at close.
static V3_ARGS: OnceLock<bool> = OnceLock::new();
pub(super) fn init(args:&[String], trial:bool) {
    let (arm, raw) = Arm::from_args(args, trial);
    let arm = *ACTIVE.get_or_init(|| arm);
    REQUESTED.get_or_init(|| raw);
    TRIAL.get_or_init(|| trial);
    RT_OFF.get_or_init(|| args.iter().any(|s| s == "--rt-off"));
    RECOVER.get_or_init(|| args.iter().any(|s| s == "--meter-recover"));
    V3_ARGS.get_or_init(|| args.iter().any(|s| s == "--v3-proof" || s == "--v3-hiz"));
    diag_init(args);
    if trial {
        eprintln!("Duo219 arm={arm:?} requested={} libraries={} table={}",
            requested(), arm.library_dir().unwrap_or("A"), table::STATE);
    }
}
pub(super) fn arm()->Arm { ACTIVE.get().copied().unwrap_or_default() }
pub(super) fn requested() -> &'static str { REQUESTED.get().map_or("A", String::as_str) }fn json_escape(s: &str) -> String {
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
fn has(key:&str)->bool{std::env::args().any(|s|s==key)}
mod geometry {pub mod v219 {pub fn finish()->bool{!crate::has("bad1")}}}
mod v3 {
    pub fn launched()->bool{crate::has("--v3-proof") || crate::has("--v3-hiz")}
    pub fn requested()->bool{launched()&&!crate::has("aborted")}
    pub fn abort(_:&str){}
}
mod render {
    struct Probe;
    impl Probe{
        fn publish(&mut self,v1_ok:bool)->Result<(),String>{
            if v1_ok&&!crate::has("bad3"){Ok(())}else{Err("bad".into())}
        }
        fn fail(&mut self,_:&str){}
    }
    struct Scene{v3_probe:Option<Probe>}
    impl Scene{fn v3_close(&mut self,_:&str){}}
    pub struct Renderer{scene:Option<Scene>}
    impl Renderer{
    pub fn new()->Self{Self{scene:(!crate::has("lost")).then_some(Scene{v3_probe:(!crate::has("absent")).then_some(Probe)})}}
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
enum Action{Home}
struct Trial;
impl Trial{
 fn finished(&self,_:())->bool{
  eprintln!("Duo start mode=nora-stages run=fixture legs=1");
  eprintln!("Duo done rows=690 interrupted=false"); true
 }
}
struct App{gpu:render::Renderer,trial:Option<Trial>}
impl App{
 fn action(&mut self,_:Action){}
 fn tick(&mut self){
 let now=(); let t=self.trial.as_ref().unwrap();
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
 lab218::init(&std::env::args().collect::<Vec<_>>(),true);
 if has("duplicate"){lab218::close_part("V1",true)}
 if has("extra"){lab218::close_part("X",true)}
 App{gpu:render::Renderer::new(),trial:Some(Trial)}.tick();
 if has("late"){lab218::close_part("V3",true)}
 if has("late-expect"){lab218::expect_part("V1")}
 if has("late-artifacts"){lab218::close_part_artifacts("V3",true,&[])}
 lab218::trial_closed();
}
