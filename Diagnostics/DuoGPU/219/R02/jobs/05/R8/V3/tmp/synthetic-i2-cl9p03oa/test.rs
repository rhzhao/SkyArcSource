#![allow(unused)]
mod lab218{pub fn seal()->String{String::from("ba0e52b31be6b285")}}
mod geometry {pub mod v219 {use std::io;const FRAMES: usize = 690;
const HEADER: &str = "serial,arm,pages,compact,parents,draws,batches,candidates,tris,candidate_tris,uploads,parent_hash,a_hash,merged_hash,valid";
use std::os::unix::fs::MetadataExt;
use std::path::{Component, Path};
const MAX_FILE: u64 = 4 * 1024 * 1024;

fn directory(dir: &Path) -> io::Result<()> {
    if !dir.is_absolute() || dir.components().any(|x| x == Component::ParentDir) {
        return Err(io::Error::other("V1 unsafe path"));
    }
    for p in dir.ancestors() {
        if !p.symlink_metadata()?.is_dir() {
            return Err(io::Error::other("V1 linked directory"));
        }
    }
    Ok(())
}

fn same_file(path: &Path, opened: &std::fs::Metadata) -> io::Result<()> {
    let current = path.symlink_metadata()?;
    if !current.is_file() || current.dev() != opened.dev() || current.ino() != opened.ino() {
        return Err(io::Error::other("V1 evidence replaced"));
    }
    Ok(())
}

fn publish_new(
    dir: &Path,
    write: impl FnOnce(&mut std::fs::File) -> io::Result<()>,
) -> io::Result<()> {
    use std::io::Write;
    directory(dir)?;
    let tmp = dir.join("v1.frames.csv.part");
    let dst = dir.join("v1.frames.csv");
    // A pre-existing file, directory or symlink is never ours to remove.
    let mut file = std::fs::File::create_new(&tmp)?;
    let result = (|| {
        write(&mut file)?;
        file.flush()?;
        file.sync_all()?;
        directory(dir)?;
        same_file(&tmp, &file.metadata()?)?;
        std::fs::hard_link(&tmp, &dst)?;
        same_file(&dst, &file.metadata()?)
    })();
    // Catch every ordinary write/flush/sync/link failure and fail closed on
    // cleanup errors. Keep the handle live while checking ownership.
    directory(dir)?;
    same_file(&tmp, &file.metadata()?)?;
    std::fs::remove_file(tmp)?;
    result
}

struct Snapshot<'a> {
    dir: &'a Path,
    mode: &'a str,
    arm: &'a str,
}
impl Snapshot<'_> {
    fn read(&self, name: &str) -> io::Result<Vec<u8>> {
        use std::io::Read;
        directory(self.dir)?;
        let path = self.dir.join(name);
        let meta = path.symlink_metadata()?;
        if !meta.is_file() || meta.len() > MAX_FILE {
            return Err(io::Error::other("V1 bad evidence file"));
        }
        let file = std::fs::File::open(&path)?;
        let opened = file.metadata()?;
        same_file(&path, &opened)?;
        if opened.dev() != meta.dev() || opened.ino() != meta.ino() {
            return Err(io::Error::other("V1 stale file"));
        }
        let mut bytes = Vec::new();
        file.take(MAX_FILE + 1).read_to_end(&mut bytes)?;
        same_file(&path, &opened)?;
        if bytes.len() as u64 != meta.len() {
            return Err(io::Error::other("V1 file changed size"));
        }
        Ok(bytes)
    }
    fn csv(&self, meta: &serde_json::Value, name: &str, header: &str) -> io::Result<String> {
        let bytes = self.read(name)?;
        let mut crc = flate2::Crc::new();
        crc.update(&bytes);
        if meta["files_crc32"][name] != format!("{:08x}", crc.sum()) {
            return Err(io::Error::other(format!("V1 CRC {name}")));
        }
        let text = String::from_utf8(bytes).map_err(io::Error::other)?;
        let mut lines = text.lines();
        if lines.next() != Some(header) || lines.count() != FRAMES || !text.ends_with('\n') {
            return Err(io::Error::other(format!("V1 incomplete {name}")));
        }
        Ok(text)
    }
    fn joined(&self, body: &[u8]) -> io::Result<()> {
        for name in ["nora219.json.part", "v1.frames.csv.part", "v3.invalid"] {
            match self.dir.join(name).symlink_metadata() {
                Err(e) if e.kind() == io::ErrorKind::NotFound => (),
                _ => return Err(io::Error::other("V1 pending or invalid")),
            }
        }
        let arm = self.arm;
        let ledger = std::str::from_utf8(body).map_err(io::Error::other)?;
        let mut lines = ledger.lines();
        if !matches!(self.mode, "nora-stages" | "nora-photos")
            || !matches!(arm, "VS" | "VO")
            || !self.dir.file_name().and_then(|v| v.to_str()).is_some_and(valid_label)
            || body.len() as u64 > MAX_FILE
            || !ledger.ends_with('\n')
            || lines.next() != Some(HEADER)
            || lines.clone().count() != FRAMES
        {
            return Err(io::Error::other("V1 invalid final ledger"));
        }
        let meta: serde_json::Value =
            serde_json::from_slice(&self.read("nora219.json")?).map_err(io::Error::other)?;
        if meta["run"].as_str() != self.dir.file_name().and_then(|v| v.to_str())
            || meta["mode"] != self.mode
            || meta["rows"] != FRAMES
            || meta["interrupted"] != false
            || meta["lab"]["partial"] != ""
            || meta["lab"]["actual"] != arm
            || meta["lab"]["requested"] != arm
        {
            return Err(io::Error::other("V1 I2 identity or interruption"));
        }
        let route = self.csv(&meta,"route218.csv","serial,arm,library,uploads,charged,planar,hidden_sea,batches,candidates,tris,candidate_tris,requested,actual,library_sha256,resources,library_origin")?;
        let flight = self.csv(&meta,"flight.csv","id,period,scene,city,t,x,y,z,speed,mach,bank,yaw,pitch,cpu_ms,hud_ms,encode_ms,drawable_ms,thermal,low_power,allocated_bytes,streaming,skips,quality,rt,fx,w,h,out_w,out_h,present_s,gpu_start_s,gpu_end_s,status,interrupted,mist_test,full_mirror,weather")?;
        let nora = self.csv(&meta,"nora.csv","serial,id,t,uploads,charged_bytes,planar,cx,cy,cz,agl,gear,shot,aircraft,throttle,submit_s,in_flight,battery_state,footprint_bytes,process_peak_bytes,vm_age_ms,present_seen,displayed")?;
        let rows = route
            .lines()
            .skip(1)
            .zip(flight.lines().skip(1))
            .zip(nora.lines().skip(1));
        let mut generation = None;
        let (mut submit, mut start, mut present) = (0.0, 0.0, 0.0);
        for (i, ((route, flight), nora)) in rows.enumerate() {
            let bad = || io::Error::other(format!("V1 I2 mismatch at {}", i + 1));
            let r: Vec<_> = route.split(',').collect();
            let f: Vec<_> = flight.split(',').collect();
            let n: Vec<_> = nora.split(',').collect();
            let v: Vec<_> = lines.next().ok_or_else(bad)?.split(',').collect();
            if r.len() != 16 || f.len() != 37 || n.len() != 22 || v.len() != 15 {
                return Err(bad());
            }
            let count = |s: &str| {
                s.parse::<u64>()
                    .ok()
                    .filter(|x| x.to_string() == s)
                    .ok_or_else(bad)
            };
            let (parents, draws) = (count(v[4])?, count(v[5])?);
            let (total, proposed, tris, removed) =
                (count(v[6])?, count(v[7])?, count(v[8])?, count(v[9])?);
            if v[0] != (i + 1).to_string()
                || v[1] != arm
                || v[2] != "23"
                || v[3] != "22"
                || v[14] != "1"
                || v[10..14].iter().any(|h| {
                    h.len() != 16
                        || !h
                            .bytes()
                            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
                })
                || v[12] != v[13]
                || *generation.get_or_insert(v[10]) != v[10]
                || draws > parents
                || (parents == 0) != (draws == 0)
                || (total > 0 && draws == 0)
                || proposed > total
                || total > tris
                || proposed > removed
                || removed > tris
                || total > u64::from(u32::MAX)
                || proposed >= u64::from(u32::MAX)
                || (total == 0) != (tris == 0)
                || (proposed == 0) != (removed == 0)
                || arm == "VS" && proposed != 0
                || r[0] != v[0]
                || n[0] != v[0]
                || r[1] != arm
                || r[11] != arm
                || r[12] != arm
                || r[15] != "A"
                || count(r[3])? > u64::from(u32::MAX)
                || count(r[4]).is_err()
                || !matches!(r[5], "0" | "1")
                || r[6] != "0"
                || r[7..11] != v[6..10]
                || n[1] != f[0]
                || n[2] != f[4]
                || n[3] != r[3]
                || n[4] != r[4]
                || n[5] != r[5]
                || f[32] != "4"
                || f[33] != "0"
            {
                return Err(bad());
            }
            if n[20] != "1" {
                let reason = if i + 1 == FRAMES {
                    "V1 missing final presentation callback"
                } else {
                    "V1 missing presentation callback"
                };
                return Err(io::Error::other(format!("{reason} at {}", i + 1)));
            }
            let number = |s: &str| {
                s.parse::<f64>()
                    .ok()
                    .filter(|x| x.is_finite())
                    .ok_or_else(bad)
            };
            let (sent, a, b, p) = (
                number(n[14])?,
                number(f[30])?,
                number(f[31])?,
                number(f[29])?,
            );
            if (number(n[2])? - (i as f64 - 60.) / 30.).abs() > 0.00001 {
                return Err(bad());
            }
            // Fixed capture is not a display benchmark. An explicit zero is
            // a delivered callback with no displayed frame. -1 means absent.
            if !(sent > submit && a >= sent && a > start && b > a && p >= 0.)
                || n[21] != if p > 0. { "1" } else { "0" }
                || p > 0. && (p < b || p <= present)
            {
                return Err(bad());
            }
            (submit, start) = (sent, a);
            if p > 0. {
                present = p;
            }
        }
        Ok(())
    }
}

// Optional V3 recheck after V1 publication. Both phases use exactly the same
// bounded reader, final row validation and per-file CRCs. I2 owns the rest
// of the image/stage set and the end-to-end package validation.
#[allow(dead_code)]
pub(crate) fn verify_final219(dir: &Path, mode: &str, arm: &str) -> Result<(), String> {
    let snapshot = Snapshot { dir, mode, arm };
    let read = || {
        directory(dir)?;
        snapshot.joined(&snapshot.read("v1.frames.csv")?)
    };
    read().map_err(|e| e.to_string())
}

fn valid_label(s: &str) -> bool {
    (1..=48).contains(&s.len()) && s.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'-')
}

}}
mod v3 {
use std::{fs::File,io::{Write,BufWriter},path::PathBuf,sync::{atomic::{AtomicBool,Ordering},OnceLock}};
const FRAMES:u32=690;
type Page=();
type Pending=();
pub(super) struct DeviceRef;
#[path="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/05/R8/V3/v3_core.rs"] mod audit; #[path="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/05/R8/V3/v3_close.rs"] mod close;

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
    if close::tail::directory(dir).is_err() {
        return;
    }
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
    if !trial
        || close::tail::directory(&dir).is_err()
        || !std::fs::read_dir(&dir).is_ok_and(|mut d| d.next().is_none())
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
            close::tail::directory(&dir).map_err(io)?;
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
            /* VB complete */
            || super::lab218::seal() != self.seal
            || self.dir.join("v3.invalid").exists()
            || self.dir.join("v3.seal").exists()
        {
            return Err("unclosed V1/V3 or stale scene".into());
        }
        let meta: serde_json::Value =
            serde_json::from_slice(&close::tail::small(&self.dir, "nora219.json").map_err(io)?)
                .map_err(|e| e.to_string())?;
        if meta["mode"] != "nora-stages"
            || meta["run"] != self.label.as_str()
            || meta["interrupted"] != false
            || meta["rows"] != FRAMES
            || meta["lab"]["seal_version"].as_u64() != Some(2)
            || meta["lab"]["seal"] != self.seal.as_str()
            || meta["lab"]["partial"] != ""
            || meta["lab"]["actual"] != "VO"
            || meta["lab"]["requested"] != "VO"
        {
            return Err("I2 did not close this VO run".into());
        }
        super::geometry::v219::verify_final219(&self.dir,"nora-stages","VO")?;
        close::join(&self.dir, &meta)?;
        let serial = self.serial;
        let mode = "VO";
        close::tail::publish(&self.dir, |file| {
            writeln!(file, "{mode},{serial},{}", self.label)
        })
        .map_err(io)?;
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


pub(super) fn exercise(){
        let mut probe=Probe::open(&DeviceRef).unwrap();
        let scenario=std::env::args().nth(1).unwrap();
        std::fs::copy("saved.csv","v3.frames.csv").unwrap();
        probe.serial=if scenario=="early"{689}else{690};
        if scenario=="pending" {probe.pending=Some(Ok(()));}
        if scenario!="no_positive" {probe.evidence.note(247,false,2);}
        if scenario!="no_candidate" {probe.evidence.note(247,true,0);}
        if scenario=="callback-0-0" || scenario=="callback--1-0" {
            let meta=serde_json::from_slice(&std::fs::read("nora219.json").unwrap()).unwrap();
            let why=close::join(&probe.dir,&meta).unwrap_err();
            assert_eq!(why,if scenario=="callback-0-0" {"missing presentation callback 1"}
                        else {"missing final presentation callback 690"});
        }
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
