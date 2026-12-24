#![allow(dead_code)]
mod world { #[derive(Default)] pub struct Mesh { pub vertices: Vec<[f32; 11]>, pub indices: Vec<u32>, pub lights: Vec<[f32; 4]>, pub street_trees: Vec<[f32; 11]> } }
mod bytemuck { pub fn cast_slice<T: Copy>(v: &[T]) -> &[u8] { unsafe { std::slice::from_raw_parts(v.as_ptr() as *const u8, std::mem::size_of_val(v)) } } }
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
static RECOVER: OnceLock<bool> = OnceLock::new();
pub(super) fn init(args:&[String], trial:bool) {
    let (arm, raw) = Arm::from_args(args, trial);
    let arm = *ACTIVE.get_or_init(|| arm);
    REQUESTED.get_or_init(|| raw);
    TRIAL.get_or_init(|| trial);
    RT_OFF.get_or_init(|| args.iter().any(|s| s == "--rt-off"));
    RECOVER.get_or_init(|| args.iter().any(|s| s == "--meter-recover"));
    diag_init(args);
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
    /// Content identity (build-time sha), not string addresses (N01-R1-11).
    fn same(&self, o: &Pick) -> bool {
        self.sha == o.sha && self.origin == o.origin && self.note == o.note
    }
}
/// First compile error of a rejected variant, per library (M4-R2-06..08 triage).
static ERRORS: [OnceLock<String>; 6] =
    [OnceLock::new(), OnceLock::new(), OnceLock::new(), OnceLock::new(), OnceLock::new(), OnceLock::new()];
pub(super) fn compile_error(lib: Lib, e: &str) {
    let mut t: String = e.chars().take(240).collect();
    if t.len() < e.len() { t.push('…'); }
    let _ = ERRORS[lib as usize].set(t);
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
#[allow(dead_code)] // read by I1/I2 and recovery paths when present
pub(super) fn lib_note(id: u8) -> &'static str {
    FROZEN.get(id as usize).and_then(OnceLock::get).map_or("", |p| p.note)
}
#[allow(dead_code)] // read by I1/I2 and recovery paths when present
/// One library: its origin, "A!missing" / "A!compile" for a fallback, "-" if not loaded.
pub(super) fn actual_for(id: u8) -> &'static str {
    match FROZEN.get(id as usize).and_then(OnceLock::get) {
        None => "-",
        Some(p) if p.note == "missing" => "A!missing",
        Some(p) if p.note == "compile" => "A!compile",
        Some(p) => p.origin,
    }
}
/// Why loaded RT libraries differ from the arm: "" none, "missing" only
/// deliberately absent variants, "compile" if any variant failed to compile.
pub(super) fn partial() -> &'static str {
    let want = arm().library_dir().unwrap_or("A");
    let off: Vec<&Pick> = FROZEN[1..].iter().filter_map(OnceLock::get).filter(|p| p.origin != want).collect();
    if off.iter().any(|p| p.note == "compile") {
        "compile"
    } else if off.is_empty() {
        ""
    } else {
        "missing"
    }
}
fn fnv(h: &mut u64, s: &str) {
    for b in s.bytes().chain([0xff]) {
        *h ^= u64::from(b);
        *h = h.wrapping_mul(0x100000001b3);
    }
}
/// Generation seal v2 for recovery checks: identical before and after a
/// meter run only if no library, resource or content record changed.
/// FNV-1a 64 over each field's UTF-8 bytes followed by 0xff, in order:
/// requested, actual, then for id 0..=5 origin, sha256, note, then resources,
/// then content only when content() is non-empty. With no content (normal
/// launch) v2 equals v1 byte for byte.
pub(super) const SEAL_VERSION: u32 = 2;
pub(super) fn seal() -> String {
    let mut h: u64 = 0xcbf29ce484222325;
    fnv(&mut h, requested());
    fnv(&mut h, &actual());
    for id in 0..6u8 {
        fnv(&mut h, lib_origin(id));
        fnv(&mut h, lib_sha(id));
        fnv(&mut h, lib_note(id));
    }
    fnv(&mut h, resources());
    if !content().is_empty() {
        fnv(&mut h, content());
    }
    format!("{h:016x}")
}
#[allow(dead_code)] // read by I1/I2 and recovery paths when present
/// Unconditional summary line (meter recovery runs with TRIAL=false).
pub(super) fn announce() { eprintln!("{}", summary()); }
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
    freeze_content();
    mark("scene_build_end", &format!("res={} content={}", resources(), content()));
    if TRIAL.get().copied().unwrap_or(false) || RECOVER.get().copied().unwrap_or(false) {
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
    let esc = json_escape;
    let mut libs = String::new();
    for id in 0..6u8 {
        let p = FROZEN[id as usize].get();
        if !libs.is_empty() { libs.push(','); }
        libs += &format!("\"{}\":{{\"id\":{id},\"loaded\":{},\"origin\":\"{}\",\"sha256\":\"{}\",\"note\":\"{}\",\"error\":\"{}\"}}",
            LIB_NAMES[id as usize], p.is_some(), lib_origin(id), lib_sha(id), p.map_or("", |p| p.note),
            esc(ERRORS[id as usize].get().map_or("", String::as_str)));
    }
    format!("{{\"schema\":1,\"requested\":\"{}\",\"actual\":\"{}\",\"partial\":\"{}\",\"seal\":\"{}\",\"seal_version\":{},\"content\":\"{}\",\"libs\":{{{libs}}},\"post\":\"{}\",\"resources\":\"{}\",\"table\":\"{}\",\"rt\":\"{}\"}}",
        esc(requested()), esc(&actual()), partial(), seal(), SEAL_VERSION, content(), table::A_SHA[6], resources(), table::STATE, esc(rt_caps()))
}

/// Full JSON string escape, control characters as \u00XX (N01-R1-11).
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

// --- opt-in load diagnostics (`--diag219 load`) ------------------------------
// Off by default: no clock reads, no allocation, no output.
static DIAG: OnceLock<std::time::Instant> = OnceLock::new();
static LOAD: std::sync::Mutex<Vec<String>> = std::sync::Mutex::new(Vec::new());
fn diag_init(args: &[String]) {
    if args.windows(2).any(|w| w[0] == "--diag219" && w[1] == "load") {
        DIAG.get_or_init(std::time::Instant::now);
        mark("init", "");
    }
}
pub(super) fn diag_on() -> bool { DIAG.get().is_some() }
pub(super) fn mark(phase: &str, extra: &str) {
    let Some(t0) = DIAG.get() else { return };
    let ms = t0.elapsed().as_secs_f64() * 1e3;
    let line = format!("{{\"phase\":\"{}\",\"ms\":{ms:.3},\"extra\":\"{}\"}}", json_escape(phase), json_escape(extra));
    eprintln!("Duo219 load phase={phase} ms={ms:.3} {extra}");
    if let Ok(mut v) = LOAD.lock() { v.push(line); }
}
/// Starts a library compile timer only when diagnostics are on.
pub(super) fn diag_clock() -> Option<std::time::Instant> {
    diag_on().then(std::time::Instant::now)
}
pub(super) fn diag_lib(lib: Lib, origin: &str, note: &str, t: Option<std::time::Instant>) {
    if let Some(t) = t {
        mark(&format!("lib_{}", LIB_NAMES[lib as usize]),
            &format!("origin={origin} note={note} compile_ms={:.3}", t.elapsed().as_secs_f64() * 1e3));
    }
}
#[allow(dead_code)] // read by I2 exports when present
pub(super) fn load_json() -> String {
    let v = LOAD.lock().map(|v| v.join(",")).unwrap_or_default();
    format!("{{\"schema\":1,\"enabled\":{},\"phases\":[{v}]}}", diag_on())
}

// --- content seal (J01-R2-02) --------------------------------------------------
// Counts alone miss in-place geometry/material/id swaps. In trial, recovery
// and --diag219 launches every CPU source mesh is hashed once on the loader
// thread before upload; the same meshes feed main, shadow, mirror and BLAS.
// Normal launches skip it entirely (no clock read, no hashing).
static CONTENT_ON: OnceLock<bool> = OnceLock::new();
static DIGEST: std::sync::Mutex<(u64, u64, u32)> = std::sync::Mutex::new((0, 0, 0)); // hash, bytes, meshes
/// N01-R3-06a / J01-R3-03: hashing time of this build, nanoseconds, measured
/// only under --diag219 (otherwise no clock read); u64::MAX = not measured.
static HASH_NS: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(u64::MAX);
static CONTENT: OnceLock<String> = OnceLock::new();
fn content_on() -> bool {
    *CONTENT_ON.get_or_init(|| {
        TRIAL.get().copied().unwrap_or(false) || RECOVER.get().copied().unwrap_or(false) || diag_on()
    })
}
fn mix(h: u64, w: u64) -> u64 {
    let x = (h ^ w).wrapping_mul(0x9e3779b97f4a7c15);
    x ^ (x >> 29)
}
pub(super) fn digest_bytes(mut h: u64, b: &[u8]) -> u64 {
    let mut c = b.chunks_exact(8);
    for w in &mut c {
        h = mix(h, u64::from_le_bytes(w.try_into().unwrap()));
    }
    let mut tail = [0u8; 8];
    tail[..c.remainder().len()].copy_from_slice(c.remainder());
    mix(mix(h, u64::from_le_bytes(tail)), b.len() as u64)
}
pub(super) fn digest_begin() {
    if content_on() {
        if let Ok(mut d) = DIGEST.lock() { *d = (0x243f6a8885a308d3, 0, 0); }
        HASH_NS.store(if diag_on() { 0 } else { u64::MAX }, std::sync::atomic::Ordering::Relaxed);
    }
}
/// `tag` separates roles (1 district page, 2 city, 3 terrain).
pub(super) fn digest_mesh(tag: u8, m: &crate::world::Mesh) {
    if !content_on() { return; }
    let clock = diag_on().then(std::time::Instant::now);
    let parts: [&[u8]; 4] = [
        crate::bytemuck::cast_slice(&m.vertices),
        crate::bytemuck::cast_slice(&m.indices),
        crate::bytemuck::cast_slice(&m.lights),
        crate::bytemuck::cast_slice(&m.street_trees),
    ];
    if let Ok(mut d) = DIGEST.lock() {
        let mut h = mix(d.0, u64::from(tag));
        for b in parts {
            h = digest_bytes(h, b);
            d.1 += b.len() as u64;
        }
        d.0 = h;
        d.2 += 1;
    }
    if let Some(t) = clock {
        let ns = u64::try_from(t.elapsed().as_nanos()).unwrap_or(u64::MAX - 1);
        // Only the scene loader thread writes HASH_NS.
        let v = HASH_NS.load(std::sync::atomic::Ordering::Relaxed);
        if v != u64::MAX {
            HASH_NS.store(v.saturating_add(ns).min(u64::MAX - 1), std::sync::atomic::Ordering::Relaxed);
        }
    }
}
/// Summed digest_mesh time of this build in ms, None when not measured.
pub(super) fn hash_ms() -> Option<f64> {
    let ns = HASH_NS.load(std::sync::atomic::Ordering::Relaxed);
    (ns != u64::MAX).then(|| ns as f64 / 1e6)
}
/// Called by freeze_resources: freezes the digest of this build.
fn freeze_content() {
    if !content_on() { return; }
    let (h, bytes, n) = DIGEST.lock().map(|d| *d).unwrap_or_default();
    let v = format!("{h:016x}");
    let f = CONTENT.get_or_init(|| v.clone());
    if *f != v {
        eprintln!("Duo219 stale content rejected={v} frozen={f}");
    }
    // `ms=` of this mark is a timestamp; the hashing cost is hash_ms (summed
    // time inside digest_mesh), the only part a load breakdown may subtract.
    let hm = hash_ms().map_or("unmeasured".to_string(), |m| format!("{m:.3}"));
    mark("content_digest", &format!("meshes={n} bytes={bytes} content={v} hash_ms={hm}"));
}
/// 16 hex of every source mesh, "" when not computed (normal launch).
pub(super) fn content() -> &'static str { CONTENT.get().map_or("", String::as_str) }

// --- trial close (N05-R4-01) ----------------------------------------------------
// One public write point after `Duo done` and every finalizer (V1, V3, ...):
// the last statement of the trial-finished block in mod.rs. Collectors wait
// for exactly one `Duo219 closed` line (with a short deadline) instead of
// pulling at `Duo done`. Finalizers report with close_part() beforehand.
static CLOSE_PARTS: std::sync::Mutex<Vec<(&'static str, bool)>> = std::sync::Mutex::new(Vec::new());
static CLOSED: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
/// A finalizer's own verdict (e.g. "V1", "V3"), before trial_closed().
#[allow(dead_code)] // called by V1/V3 finalizers when they adopt it
pub(super) fn close_part(name: &'static str, ok: bool) {
    if let Ok(mut v) = CLOSE_PARTS.lock() {
        v.push((name, ok));
    }
}
/// Prints `Duo219 closed {...}` once per process. `valid` is the AND of the
/// registered parts (true with none); `registered` lets a collector require
/// the parts it expects (e.g. V1 for VS/VO) instead of trusting `valid`.
pub(super) fn trial_closed() {
    if CLOSED.swap(true, std::sync::atomic::Ordering::Relaxed) {
        return;
    }
    let parts = CLOSE_PARTS.lock().map(|v| v.clone()).unwrap_or_default();
    let valid = parts.iter().all(|(_, ok)| *ok);
    let list: Vec<String> = parts.iter().map(|(n, ok)| format!("{{\"name\":\"{}\",\"ok\":{ok}}}", json_escape(n))).collect();
    eprintln!("Duo219 closed {{\"schema\":1,\"valid\":{valid},\"registered\":{},\"parts\":[{}],\"requested\":\"{}\",\"actual\":\"{}\",\"seal\":\"{}\"}}",
        parts.len(), list.join(","), json_escape(requested()), json_escape(&actual()), seal());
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
        "ctrl" => vec!["app".into(),"--experiment219".into(),"G\n\t\u{1}".into(),"--diag219".into(),"load".into()],
        "recover" => vec!["app".into(),"--meter-recover".into(),"nora".into()],
        _ => vec!["app".into()],
    };
    init(&args, !matches!(mode.as_str(), "normal" | "recover"));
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
    digest_begin();
    let mut m = crate::world::Mesh::default(); m.indices = vec![1,2,3]; digest_mesh(1, &m);
    freeze_resources([1,2,3,4,1]);
    let c1 = content().to_string();
    if mode != "A" && mode != "VS" && mode != "G" && mode != "normal" { assert_eq!(c1.len(), 16, "content computed in trial/recover/diag"); }
    if mode == "normal" { assert_eq!(c1, "", "normal launch must not hash"); }
    // in-place change with identical counts must change the digest (fresh process emulated by recompute)
    { let mut h = 0x243f6a8885a308d3u64; let a = digest_bytes(h, &[1,0,0,0,2,0,0,0]); h = 0x243f6a8885a308d3; let b = digest_bytes(h, &[1,0,0,0,3,0,0,0]); assert_ne!(a, b); }
    compile_error(Lib::Daylight, "error: x\ny");
    // N01-R3-06a: hashing time is measured only under --diag219
    if mode == "ctrl" { assert!(hash_ms().is_some(), "diag measures hash_ms"); } else { assert!(hash_ms().is_none(), "no clock without diag"); }
    // N05-R4-01: one close line, AND of registered parts
    if mode == "G" { close_part("V1", true); close_part("V3", false); }
    trial_closed(); trial_closed();
    freeze_resources([1,2,3,4,0]);
    println!("actual={} requested={} raster={}", actual(), requested(), lib_origin(0));
    println!("{}", summary());
    println!("{}", meta_json());
    let seal1 = seal(); assert_eq!(seal1, seal()); assert_eq!(seal1.len(), 16);
    println!("partial={:?} actual_for1={} actual_for2={} seal={seal1}", partial(), actual_for(1), actual_for(2));
    println!("{}", load_json());
    match mode.as_str() {
        "ctrl" => { assert!(meta_json().contains("\\u000a") && meta_json().contains("\\u0001")); assert!(diag_on()); assert!(load_json().contains("\"phase\":\"init\"")); assert!(meta_json().contains("\"error\":\"error: x\\u000ay\""), "{}", meta_json()); assert!(load_json().contains("content_digest")); assert_eq!(actual(),"A"); }
        "recover" => { assert!(!diag_on()); assert_eq!(load_json(), "{\"schema\":1,\"enabled\":false,\"phases\":[]}"); }
        "G" => { assert_eq!(p.origin,"G"); assert_eq!(d.note,"missing"); assert_eq!(actual(),"G*"); assert_eq!(lib_origin(0),"A");
            assert_eq!(partial(),"missing"); assert_eq!(actual_for(1),"G"); assert_eq!(actual_for(2),"A!missing"); assert_eq!(actual_for(5),"-"); }
        "VS"|"A" => { assert_eq!(partial(),""); assert_eq!(actual(), if mode=="VS" {"VS"} else {"A"}); assert!(std::ptr::eq(p.src,hw)); }
        "normal" => { assert_eq!(arm(), Arm::A); assert_eq!(actual(),"A"); assert_eq!(requested(),"G(untrialled)"); }
        _ => {}
    }
    println!("MODE {mode} OK");
}

}
fn main(){ apple::run() }
