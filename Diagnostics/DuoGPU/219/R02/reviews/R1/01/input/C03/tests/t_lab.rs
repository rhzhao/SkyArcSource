#![allow(dead_code)]
mod apple {
pub(super) mod lab218 {
//! Read once before renderer construction. No preferences, assets or session data are changed.
//! Trials run one arm per process. The normal application always uses A.
//! 219 (C03): `--experiment219` picks one arm; every 218 arm is closed.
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
pub(super) fn init(args:&[String], trial:bool) {
    let (arm, raw) = Arm::from_args(args, trial);
    let arm = *ACTIVE.get_or_init(|| arm);
    REQUESTED.get_or_init(|| raw);
    TRIAL.get_or_init(|| trial);
    RT_OFF.get_or_init(|| args.iter().any(|s| s == "--rt-off"));
    if trial {
        eprintln!("Duo219 arm={arm:?} requested={} libraries={} table={}",
            requested(), arm.library_dir().unwrap_or("A"), table::STATE);
    }
}
pub(super) fn arm()->Arm { ACTIVE.get().copied().unwrap_or_default() }

// ---------------------------------------------------------------------------
// 219 (C03) · library choice, frozen fingerprints and device RT log.
// The table and every hash are produced by graphics/lab219_build.rs at build
// time; the app only reads constants. A never touches a variant source.
#[allow(dead_code)]
mod table {
    include!("table.rs");
}

/// Ids equal 218 `Stats.library` (0 = raster library).
#[allow(dead_code)] // Nocturnal/Night are iOS-only call sites
#[derive(Debug, PartialEq, Eq, Clone, Copy)]
pub(super) enum Lib { Raster = 0, Hardware = 1, Daylight = 2, ClearDusk = 3, Nocturnal = 4, Night = 5 }
const LIB_NAMES: [&str; 6] = ["apple", "hardware", "daylight", "clear_dusk", "nocturnal", "night"];

#[derive(Debug, Clone, Copy)]
pub(super) struct Pick {
    pub src: &'static str,
    pub origin: &'static str,
    pub sha: &'static str,
    /// "" | "missing" (arm has no valid variant for this lib) | "compile" (variant failed, A used)
    pub note: &'static str,
}
impl Pick {
    fn same(&self, o: &Pick) -> bool {
        std::ptr::eq(self.src, o.src) && self.origin == o.origin && self.note == o.note
    }
}
static FROZEN: [OnceLock<Pick>; 6] =
    [OnceLock::new(), OnceLock::new(), OnceLock::new(), OnceLock::new(), OnceLock::new(), OnceLock::new()];

fn a_pick(lib: Lib, a: &'static str, note: &'static str) -> Pick {
    Pick { src: a, origin: "A", sha: table::A_SHA[lib as usize], note }
}

/// Source to compile for `lib`. A frozen choice always wins, so every later
/// compile of the same library (main view, shadow, mirror and RT share one
/// `Programs`) stays on the first snapshot.
pub(super) fn pick(lib: Lib, a: &'static str) -> Pick {
    if let Some(p) = FROZEN[lib as usize].get() {
        return *p;
    }
    let Some(dir) = arm().library_dir() else { return a_pick(lib, a, "") };
    if lib == Lib::Raster {
        return a_pick(lib, a, "");
    }
    match table::VARIANTS.iter().find(|v| v.0 == dir && v.1 == lib as u8) {
        Some(v) => Pick { src: v.2, origin: v.0, sha: v.3, note: "" },
        None => a_pick(lib, a, "missing"),
    }
}
/// A after a failed variant compile.
pub(super) fn fallback(lib: Lib, a: &'static str) -> Pick { a_pick(lib, a, "compile") }

/// Records the library that actually compiled. Returns false and keeps the
/// first record if a different choice arrives later (stale request).
pub(super) fn freeze(lib: Lib, p: Pick) -> bool {
    let f = FROZEN[lib as usize].get_or_init(|| p);
    let ok = f.same(&p);
    if !ok {
        eprintln!("Duo219 stale {lib:?} rejected={}:{} frozen={}:{}", p.origin, p.note, f.origin, f.note);
    }
    ok
}

pub(super) fn requested() -> &'static str { REQUESTED.get().map_or("A", String::as_str) }
pub(super) fn lib_sha(id: u8) -> &'static str {
    FROZEN.get(id as usize).and_then(OnceLock::get).map_or("", |p| p.sha)
}
pub(super) fn lib_origin(id: u8) -> &'static str {
    FROZEN.get(id as usize).and_then(OnceLock::get).map_or("-", |p| p.origin)
}
/// Arm in effect: the arm name when every loaded RT library came from the
/// expected source, "A" when a library arm runs none of its variants, and
/// "<arm>*" when only some libraries were swapped.
pub(super) fn actual() -> String {
    let a = arm();
    let want = a.library_dir().unwrap_or("A");
    let loaded: Vec<&Pick> = FROZEN[1..].iter().filter_map(OnceLock::get).collect();
    if want != "A" && loaded.iter().all(|p| p.origin == "A") {
        return "A".into();
    }
    if loaded.iter().all(|p| p.origin == want) {
        a.name().into()
    } else {
        format!("{}*", a.name())
    }
}

// --- resources -------------------------------------------------------------
static RESOURCES: OnceLock<String> = OnceLock::new();
/// FNV-1a over the scene's built counts; frozen on the first successful build.
pub(super) fn freeze_resources(counts: [u64; 5]) {
    let mut h: u64 = 0xcbf29ce484222325;
    for c in counts {
        for b in c.to_le_bytes() {
            h ^= u64::from(b);
            h = h.wrapping_mul(0x100000001b3);
        }
    }
    let fp = format!("{h:016x}");
    let f = RESOURCES.get_or_init(|| fp.clone());
    if *f != fp {
        eprintln!("Duo219 stale resources rejected={fp} frozen={f}");
    }
    if TRIAL.get().copied().unwrap_or(false) {
        eprintln!("{}", summary());
    }
}
pub(super) fn resources() -> &'static str { RESOURCES.get().map_or("", String::as_str) }

// --- device RT capability ----------------------------------------------------
static RT_CAPS: OnceLock<String> = OnceLock::new();
pub(super) fn rt_caps() -> &'static str { RT_CAPS.get().map_or("", String::as_str) }

// --- read-back -----------------------------------------------------------------
pub(super) fn summary() -> String {
    let mut s = format!("Duo219 requested={} actual={}", requested(), actual());
    for id in 1..6u8 {
        let note = FROZEN[id as usize].get().map_or("", |p| p.note);
        s += &format!(" {}={}:{}{}{}", LIB_NAMES[id as usize], lib_origin(id),
            if lib_sha(id).is_empty() { "-" } else { lib_sha(id) },
            if note.is_empty() { "" } else { "/" }, note);
    }
    s += &format!(" apple={} post={} res={} table={} rt=[{}]",
        if lib_sha(0).is_empty() { "-" } else { lib_sha(0) }, table::A_SHA[6],
        if resources().is_empty() { "-" } else { resources() }, table::STATE, rt_caps());
    s
}
#[allow(dead_code)] // read by I1/I2 hooks
pub(super) fn meta_json() -> String {
    let esc = |s: &str| s.replace('\\', "\\\\").replace('"', "\\\"");
    let mut libs = String::new();
    for id in 0..6u8 {
        let p = FROZEN[id as usize].get();
        if !libs.is_empty() { libs.push(','); }
        libs += &format!("\"{}\":{{\"id\":{id},\"loaded\":{},\"origin\":\"{}\",\"sha256\":\"{}\",\"note\":\"{}\"}}",
            LIB_NAMES[id as usize], p.is_some(), lib_origin(id), lib_sha(id), p.map_or("", |p| p.note));
    }
    format!("{{\"schema\":1,\"requested\":\"{}\",\"actual\":\"{}\",\"libs\":{{{libs}}},\"post\":\"{}\",\"resources\":\"{}\",\"table\":\"{}\",\"rt\":\"{}\"}}",
        esc(requested()), esc(&actual()), table::A_SHA[6], resources(), table::STATE, esc(rt_caps()))
}
#[cfg(test)] mod tests { use super::*;
    #[test]
    fn normal_launch_cannot_override() {
        let args = |name:&str| vec!["--experiment219".to_string(), name.to_string()];
        for x in ARMS {
            let a = args(x.name());
            assert_eq!(Arm::from_args(&a,false).0, Arm::A);
            assert_eq!(Arm::from_args(&a,true), (x, x.name().to_string()));
            assert!(!x.terrain() && !x.sea() && !x.city());
            assert_eq!(Arm::from_args(&[a.clone(),a].concat(),true).0, Arm::A);
        }
        for bad in [vec!["--experiment219".to_string()], args("??"), args("g"),
            vec!["--experiment218".to_string(), "BC".to_string()]] {
            assert_eq!(Arm::from_args(&bad,true).0, Arm::A);
        }
        assert_eq!(Arm::from_args(&args("??"),true).1, "??");
        assert_eq!(ARMS.iter().filter(|a| a.library_dir().is_some()).count(), 6);
        assert_eq!(Arm::from_args(&[],true), (Arm::A, "A".to_string()));
        assert_eq!(Arm::from_args(&["--experiment218".to_string(),"B".to_string()],true).1, "experiment218-closed");
    }
}
}
pub(super) fn run() {
    use self::lab218::*;
    let mode = std::env::args().nth(1).unwrap();
    let hw = "HW_A"; let dl = "DL_A"; let cd="CD_A"; let nc="NC_A";
    let args: Vec<String> = match mode.as_str() {
        "G" => vec!["app".into(),"--experiment219".into(),"G".into()],
        "VS" => vec!["app".into(),"--experiment219".into(),"VS".into()],
        "normal" => vec!["app".into(),"--experiment219".into(),"G".into()],
        _ => vec!["app".into()],
    };
    init(&args, mode != "normal");
    let p = pick(Lib::Hardware, hw);
    println!("pick hw origin={} sha={} note={:?} isA={}", p.origin, &p.sha[..12], p.note, std::ptr::eq(p.src, hw));
    assert!(freeze(Lib::Hardware, p));
    let q = pick(Lib::Hardware, hw); assert!(std::ptr::eq(q.src,p.src) && q.origin==p.origin && q.note==p.note);
    // stale: a different choice for a frozen lib is rejected
    assert!(!freeze(Lib::Hardware, fallback(Lib::Hardware, hw)) || p.note=="compile" );
    let d = pick(Lib::Daylight, dl); freeze(Lib::Daylight, d);
    let c = pick(Lib::ClearDusk, cd); freeze(Lib::ClearDusk, c);
    let n = pick(Lib::Nocturnal, nc); freeze(Lib::Nocturnal, n);
    freeze(Lib::Raster, pick(Lib::Raster, "AP"));
    freeze_resources([1,2,3,4,1]);
    freeze_resources([1,2,3,4,0]);
    println!("actual={} requested={} raster={}", actual(), requested(), lib_origin(0));
    println!("{}", summary());
    println!("{}", meta_json());
    match mode.as_str() {
        "G" => { assert_eq!(p.origin,"G"); assert_eq!(d.note,"missing"); assert_eq!(actual(),"G*"); assert_eq!(lib_origin(0),"A"); }
        "VS"|"A" => { assert_eq!(actual(), if mode=="VS" {"VS"} else {"A"}); assert!(std::ptr::eq(p.src,hw)); }
        "normal" => { assert_eq!(arm(), Arm::A); assert_eq!(actual(),"A"); assert_eq!(requested(),"G(untrialled)"); }
        _ => {}
    }
    println!("MODE {mode} OK");
}

}
fn main(){ apple::run() }
