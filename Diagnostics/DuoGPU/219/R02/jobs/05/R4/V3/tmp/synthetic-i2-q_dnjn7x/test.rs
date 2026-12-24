#![allow(unused)]
mod lab218{pub fn seal()->String{String::from("ba0e52b31be6b285")}}
mod v3 {
use std::{fs::File,io::{Write,BufWriter},path::PathBuf,sync::{atomic::{AtomicBool,Ordering},OnceLock}};
const FRAMES:u32=690;
type Page=();
type Pending=();
pub(super) struct DeviceRef;
mod audit{#[derive(Default)] pub struct Evidence; impl Evidence{pub fn complete(&self)->bool{true}}} #[path="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/05/R4/V3/v3_close.rs"] mod close;
#[derive(PartialEq)]
enum Arm{A,VO}
fn arm()->Arm { if std::env::args().any(|x|x=="VO"){Arm::VO}else{Arm::A} }
mod vb{
    pub(super) struct State;
    impl State{
        pub(super) fn new(_:&super::DeviceRef,dir:&std::path::Path)->Result<Self,String>{
            std::fs::File::create_new(dir.join("v3.vb.csv")).map_err(super::io)?;
            Ok(Self)
        }
        pub(super) fn flush(&mut self){}
    }
}
pub(super) struct Probe {
    pub(super) pending: Option<Result<Pending, String>>,
    serial: u32,
    seal: String,
    dir: PathBuf,
    label: String,
    evidence: audit::Evidence,
    uploads: Vec<Page>,
    frames: BufWriter<File>,
    pages: BufWriter<File>,
    rows: BufWriter<File>,
    groups: BufWriter<File>,
    controls: BufWriter<File>,
    // VB device
}

fn io(e: std::io::Error) -> String {
    e.to_string()
}

struct Run {
    label: String,
    dir: PathBuf,
    hiz: usize,
}
static RUN: OnceLock<Run> = OnceLock::new();
static CLOSED: AtomicBool = AtomicBool::new(false);
const HAS_VB: bool = false;

fn invalid(dir: &std::path::Path, why: &str) {
    eprintln!("V3 INVALID {why}");
    if let Err(e) = File::create_new(dir.join("v3.invalid")).and_then(|mut f| writeln!(f, "{why}"))
    {
        eprintln!("V3 invalidation: {e}");
    }
}

pub(super) fn init(args: &[String], trial: bool) -> bool {
    let count = |flag: &str| args.iter().filter(|s| s.as_str() == flag).count();
    let value = |flag: &str| {
        args.windows(2)
            .find(|p| p[0] == flag)
            .map(|p| p[1].as_str())
    };
    let hiz = count("--v3-hiz");
    if count("--v3-proof") == 0 && hiz == 0 {
        return true;
    }
    let Some(label) = value("--run").filter(|s| {
        count("--run") == 1
            && !s.is_empty()
            && s.len() <= 48
            && s.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'-')
    }) else {
        eprintln!("V3 INVALID need unique --run");
        return false;
    };
    let Some(home) = std::env::var_os("HOME") else {
        return false;
    };
    let dir = PathBuf::from(home).join("Documents/SkyTrials").join(label);
    // Only touch a fresh directory just created by Trial. Never invalidate a previous run.
    if !trial || dir.is_symlink() || !std::fs::read_dir(&dir).is_ok_and(|mut d| d.next().is_none())
    {
        eprintln!("V3 INVALID missing trial or reused run directory");
        return false;
    }
    if arm() != Arm::VO
        || count("--experiment219") != 1
        || value("--experiment219") != Some("VO")
        || count("--duo") != 1
        || value("--duo") != Some("nora-stages")
        || count("--v3-proof") != 1
        || hiz > usize::from(HAS_VB)
    {
        invalid(
            &dir,
            "need VO nora-stages --v3-proof, optional --v3-hiz on V-B build only",
        );
        return false;
    }
    RUN.set(Run {
        label: label.to_owned(),
        dir,
        hiz,
    })
    .is_ok()
}
pub(super) fn launched() -> bool {
    RUN.get().is_some()
}
pub(super) fn requested() -> bool {
    RUN.get().is_some() && !CLOSED.load(Ordering::Acquire)
}
pub(super) fn abort(why: &str) {
    if let Some(run) = RUN.get() {
        if !CLOSED.swap(true, Ordering::AcqRel) {
            invalid(&run.dir, why);
        }
    }
}

impl Drop for Probe {
    fn drop(&mut self) {
        if requested() {
            self.fail("probe dropped before seal");
        }
    }
}

impl Probe {
    pub(super) fn open(d: &DeviceRef) -> Option<Self> {
        if !requested() {
            return None;
        }
        let run = RUN.get()?;
        let open = || -> Result<Self, String> {
            let dir = run.dir.clone();
            let label = &run.label;
            let hiz = run.hiz;
            let _ = d;
            if hiz != 0 {
                return Err("V-B not installed".into());
            }
            let mut frames =
                BufWriter::new(File::create_new(dir.join("v3.frames.csv")).map_err(io)?);
            writeln!(
                frames,
                "serial,pages,parents,draws,uploads,parent_hash,a_hash"
            )
            .map_err(io)?;
            let mut pages = BufWriter::new(File::create_new(dir.join("v3.pages.csv")).map_err(io)?);
            writeln!(
                pages,
                "serial,page,generation,parents,indices,width,main_width,selected,draws"
            )
            .map_err(io)?;
            let mut rows = BufWriter::new(File::create_new(dir.join("v3.rows.csv")).map_err(io)?);
            let mut groups =
                BufWriter::new(File::create_new(dir.join("v3.groups.csv")).map_err(io)?);
            writeln!(
                rows,
                "serial,slot,page,tile,parent,end,first,count,plane,samples,generation"
            )
            .map_err(io)?;
            writeln!(
                groups,
                "serial,period,w,h,library,group,first,len,head,tail"
            )
            .map_err(io)?;
            let mut controls =
                BufWriter::new(File::create_new(dir.join("v3.controls.csv")).map_err(io)?);
            writeln!(controls, "serial,lane,group,first,len,head,indexed,tail").map_err(io)?;
            Ok(Self {
                controls,
                pending: None,
                serial: 0,
                seal: super::lab218::seal(),
                dir,
                label: label.to_owned(),
                evidence: Default::default(),
                uploads: Vec::new(),
                frames,
                pages,
                rows,
                groups, /* VB init */
            })
        };
        open().map_err(|e| abort(&format!("setup: {e}"))).ok()
    }

    pub(super) fn publish(&mut self, v1_ok: bool) -> Result<(), String> {
        if !requested()
            || !v1_ok
            || self.pending.is_some()
            || self.serial != FRAMES
            || !self.evidence.complete()
            || super::lab218::seal() != self.seal
            || self.dir.join("v3.invalid").exists()
            || self.dir.join("v3.seal").exists()
        {
            return Err("unclosed V1/V3 or stale scene".into());
        }
        let meta: serde_json::Value =
            serde_json::from_slice(&std::fs::read(self.dir.join("nora219.json")).map_err(io)?)
                .map_err(|e| e.to_string())?;
        if meta["mode"] != "nora-stages"
            || meta["run"] != self.label.as_str()
            || meta["interrupted"] != false
            || meta["rows"] != FRAMES
            || meta["lab"]["seal"] != self.seal.as_str()
            || meta["lab"]["partial"] != ""
            || meta["lab"]["actual"] != "VO"
        {
            return Err("I2 did not close this VO run".into());
        }
        close::join(&self.dir)?;
        let serial = self.serial;
        let tmp = self.dir.join("v3.seal.part");
        let mut file = File::create_new(&tmp).map_err(io)?;
        let mode = "VO";
        writeln!(file, "{mode},{serial},{}", self.label).map_err(io)?;
        file.sync_all().map_err(io)?;
        drop(file);
        std::fs::rename(tmp, self.dir.join("v3.seal")).map_err(io)?;
        CLOSED.store(true, Ordering::Release);
        Ok(())
    }

    pub(super) fn fail(&mut self, why: &str) {
        let _ = self.frames.flush();
        let _ = self.pages.flush();
        let _ = self.rows.flush();
        let _ = self.groups.flush();
        let _ = self.controls.flush();
        abort(&format!("after={} {why}", self.serial));
        self.pending = None;
    }
}

fn record_controls(
    w: &mut impl Write,
    serial: u32,
    lane: &str,
    g: usize,
    len: usize,
    words: &[u64],
) -> Result<(), String> {
    audit::controls(words, len)?;
    writeln!(
        w,
        "{serial},{lane},{g},{},{len},{},{},{}",
        g * GROUP,
        words[0],
        words[len + 1],
        words[len + 2]
    )
    .map_err(io)
}


pub(super) fn exercise(){
        let mut probe=Probe::open(&DeviceRef).unwrap();
        let scenario=std::env::args().nth(1).unwrap();
        std::fs::copy("saved.csv","v3.frames.csv").unwrap();
        probe.serial=if scenario=="early"{689}else{690};
        if scenario=="pending" {probe.pending=Some(Ok(()));}
        let result=probe.publish(scenario!="v1failed");
        if let Err(why)=result {probe.fail(&why);}
    }
}
fn main(){
 let args:Vec<_>=std::env::args().collect();
 assert!(v3::init(&args,true));
 let source=std::path::Path::new(&args[2]);
 for name in ["nora.csv","flight.csv","route218.csv","nora219.json","v1.frames.csv","saved.csv"] {
    let p=source.join(if name=="saved.csv"{"v3.frames.csv"}else{name});
    if p.exists(){std::fs::copy(p,name).unwrap();}
 }
 v3::exercise();
}
