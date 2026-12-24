
// ---------------------------------------------------------------------------
// 219 (C03) · library choice, frozen fingerprints and device RT log.
// The table and every hash are produced by graphics/lab219_build.rs at build
// time; the app only reads constants. A never touches a variant source.
#[allow(dead_code)]
mod table {
    include!(concat!(env!("OUT_DIR"), "/lab219_table.rs"));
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
/// Logs the device RT capability once (every launch, loader thread only) and
/// passes the gate result through unchanged.
pub(super) fn log_rt(d: &metal::DeviceRef, gate: Result<(), String>) -> bool {
    use objc::runtime::{Object, BOOL, NO};
    use objc::{msg_send, sel, sel_impl};
    let caps = RT_CAPS.get_or_init(|| {
        let obj = d as *const metal::DeviceRef as *mut Object;
        let responds = |s: objc::runtime::Sel| -> bool {
            let r: BOOL = unsafe { msg_send![obj, respondsToSelector: s] };
            r != NO
        };
        let rt = responds(sel!(supportsRaytracing)) && d.supports_raytracing();
        let rt_render = responds(sel!(supportsRaytracingFromRender)) && {
            let r: BOOL = unsafe { msg_send![obj, supportsRaytracingFromRender] };
            r != NO
        };
        let name = d.name().replace(['"', '\\', '\n'], "_");
        format!(
            "name=\"{name}\" chip=unverified apple9={} rt={rt} rt_render={rt_render} requested={} active={} reason=\"{}\"",
            d.supports_family(metal::MTLGPUFamily::Apple9),
            !RT_OFF.get().copied().unwrap_or(false),
            gate.is_ok(),
            gate.as_ref().err().map_or("ok".into(), |e| e.replace(['"', '\\', '\n'], "_")),
        )
    });
    eprintln!("SkyArc219 device {caps}");
    mark("rt_gate", if gate.is_ok() { "ok" } else { "off" });
    gate.is_ok()
}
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
    format!("{{\"schema\":1,\"requested\":\"{}\",\"actual\":\"{}\",\"partial\":\"{}\",\"seal\":\"{}\",\"seal_version\":{},\"content\":\"{}\",\"libs\":{{{libs}}},\"post\":\"{}\",\"resources\":\"{}\",\"table\":\"{}\",\"build_scope\":\"{}\",\"build_manifest\":\"{}\",\"rt\":\"{}\"}}",
        esc(requested()), esc(&actual()), partial(), seal(), SEAL_VERSION, content(), table::A_SHA[6], resources(), table::STATE, table::SCOPE, table::MANIFEST, esc(rt_caps()))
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
        bytemuck::cast_slice(&m.vertices),
        bytemuck::cast_slice(&m.indices),
        bytemuck::cast_slice(&m.lights),
        bytemuck::cast_slice(&m.street_trees),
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
    // time inside digest_mesh), a separate reference only: never subtract it from
    // FPS, frame times or load wall time (phases overlap; N01-R4-06c).
    let hm = hash_ms().map_or("unmeasured".to_string(), |m| format!("{m:.3}"));
    mark("content_digest", &format!("meshes={n} bytes={bytes} content={v} hash_ms={hm}"));
}
/// 16 hex of every source mesh, "" when not computed (normal launch).
pub(super) fn content() -> &'static str { CONTENT.get().map_or("", String::as_str) }

// --- trial close (N05-R4-01, hardened N01-R4-02) ------------------------------
// One public write point after `Duo done` and every finalizer: the last
// statement of the trial-finished block in mod.rs. Exactly one
// `Duo219 closed` line per process. It is valid only if the lock is sound,
// every expected part registered exactly once before the close, none came
// late and all registered parts are ok. Expected parts are the declared ones
// plus those implied by the launch: VS/VO -> V1; --v3-proof/--v3-hiz -> V3.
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

// --- map settle hand-off (J01-R4-02, for I2; zero cost unless called) --------
// A settle is confirmed only by a presented-time > 0 callback of the current
// epoch. A zero presentedTime never confirms; after the timeout the state is
// "unconfirmed", never "idle".
static SETTLE_EPOCH: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
static SETTLE_ACK: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
static SETTLE_AT: std::sync::Mutex<Option<std::time::Instant>> = std::sync::Mutex::new(None);
#[allow(dead_code)]
pub(super) fn settle_begin() -> u64 {
    let e = SETTLE_EPOCH.fetch_add(1, std::sync::atomic::Ordering::AcqRel) + 1;
    if let Ok(mut t) = SETTLE_AT.lock() {
        *t = Some(std::time::Instant::now());
    }
    e
}
#[allow(dead_code)]
pub(super) fn settle_presented(epoch: u64, presented_time: f64) {
    if presented_time > 0.0 && presented_time.is_finite() && epoch == SETTLE_EPOCH.load(std::sync::atomic::Ordering::Acquire) {
        SETTLE_ACK.fetch_max(epoch, std::sync::atomic::Ordering::AcqRel);
    }
}
#[allow(dead_code)]
pub(super) fn settle_state(timeout_ms: u64) -> &'static str {
    let e = SETTLE_EPOCH.load(std::sync::atomic::Ordering::Acquire);
    if e != 0 && SETTLE_ACK.load(std::sync::atomic::Ordering::Acquire) == e {
        return "confirmed";
    }
    let elapsed = SETTLE_AT.lock().ok().and_then(|t| *t).map(|t| t.elapsed().as_millis() as u64);
    match elapsed {
        Some(ms) if ms >= timeout_ms => "unconfirmed",
        Some(_) => "pending",
        None => "unconfirmed",
    }
}

// --- actual-use credentials (J01-R5-01, parallel trial) -------------------------
// Each successfully constructed Programs gets a process-unique sequence and
// the scene build generation; a failed construction gets none. The encode
// point copies the instance it really used into Stats (seq, gen) next to
// Stats.library, never derived from requested arguments. `--diag219 use`
// prints one line per first use / switch; without it nothing is printed.
static PROGRAMS_SEQ: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
static BUILD_GEN: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
static LAST_USE: std::sync::Mutex<(u64, u64, u8)> = std::sync::Mutex::new((0, 0, 255));
static USE_ON: OnceLock<bool> = OnceLock::new();
pub(super) fn next_programs_seq() -> u64 {
    PROGRAMS_SEQ.fetch_add(1, std::sync::atomic::Ordering::AcqRel) + 1
}
thread_local! {
    /// N01-R6-02: the generation taken at this thread's Scene::build entry,
    /// 0 outside a build (N01-R7-03).
    static THIS_GEN: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
    /// Generation of the last build that finished on this thread.
    static LAST_GEN: std::cell::Cell<u64> = const { std::cell::Cell::new(0) };
}
/// Scope of one Scene::build. Dropping it (build returned or failed) clears
/// the in-build generation and keeps it as this thread's last finished one.
#[must_use]
pub(super) struct BuildScope(u64);
impl BuildScope {
    #[allow(dead_code)]
    pub(super) fn gen(&self) -> u64 {
        self.0
    }
}
impl Drop for BuildScope {
    fn drop(&mut self) {
        THIS_GEN.with(|c| c.set(0));
        LAST_GEN.with(|c| c.set(self.0));
    }
}
/// Scene::build entry: an immutable generation for this build, kept on the
/// building thread so an interleaved build cannot relabel it. Bind the
/// returned scope for the whole build.
pub(super) fn build_begin() -> BuildScope {
    let g = BUILD_GEN.fetch_add(1, std::sync::atomic::Ordering::AcqRel) + 1;
    THIS_GEN.with(|c| c.set(g));
    BuildScope(g)
}
/// Strict: the build running on this thread, 0 outside any build. Used where
/// an instance is constructed (N01-R7-03).
pub(super) fn building_gen() -> u64 {
    THIS_GEN.with(|c| c.get())
}
/// Compatible with I2's worker hand-off (called right after Scene::build
/// returns on the same thread): the running build, else the last one that
/// finished on this thread.
pub(super) fn build_gen() -> u64 {
    match building_gen() {
        0 => LAST_GEN.with(|c| c.get()),
        g => g,
    }
}
/// Latest generation started by any thread.
pub(super) fn latest_started() -> u64 {
    BUILD_GEN.load(std::sync::atomic::Ordering::Acquire)
}
/// J01-R7-01/02 (parallel trial): instances constructed per build, for the
/// host's parent links. (gen, seq, library id, sha).
static ROSTER: std::sync::Mutex<Vec<(u64, u64, u8, &'static str)>> = std::sync::Mutex::new(Vec::new());
/// Programs::library after a successful construction. A construction outside
/// any build is "unbound" and logged for the host to reject.
pub(super) fn constructed(lib: Lib, seq: u64) -> u64 {
    let g = building_gen();
    if g == 0 {
        if use_on() {
            eprintln!("Duo219 unbound {{\"seq\":{seq},\"library\":{}}}", lib as u8);
        }
    } else if let Ok(mut r) = ROSTER.lock() {
        r.push((g, seq, lib as u8, FROZEN[lib as usize].get().map_or("", |p| p.sha)));
    }
    g
}
#[allow(dead_code)]
pub(super) fn roster_json(gen: u64) -> String {
    let r = ROSTER.lock().map(|r| r.iter().filter(|e| e.0 == gen).map(|e|
        format!("{{\"seq\":{},\"library\":{},\"sha\":\"{}\"}}", e.1, e.2, e.3)).collect::<Vec<_>>().join(",")).unwrap_or_default();
    format!("{{\"gen\":{gen},\"instances\":[{r}]}}")
}
fn use_on() -> bool {
    *USE_ON.get_or_init(|| std::env::args().collect::<Vec<_>>().windows(2).any(|w| w[0] == "--diag219" && w[1] == "use"))
}
static LAST_ENCODED: std::sync::Mutex<(u64, u64, u8)> = std::sync::Mutex::new((0, 0, 255));
fn use_line(kind: &str, s: &Stats, extra: &str) -> String {
    format!("Duo219 {kind} {{\"gen\":{},\"seq\":{},\"library\":{},\"sha\":\"{}\"{extra}}}", s.gen, s.seq, s.library, lib_sha(s.library))
}
/// Encode point (N01-R6-02): an encode observation only, never a use. Does
/// not touch the submitted-use de-duplication.
pub(super) fn note_use(s: &Stats) {
    if !use_on() {
        return;
    }
    if let Ok(mut last) = LAST_ENCODED.lock() {
        let now = (s.gen, s.seq, s.library);
        if *last != now {
            *last = now;
            eprintln!("{}", use_line("encoded", s, ""));
        }
    }
}
// N01-R7-01: three separate facts. Only a GPU-completed submission takes the
// `use` slot and only a presentedTime > 0 takes the `presented` slot; errors,
// zero presents and anything after the close never do.
static USED: std::sync::Mutex<Vec<(u64, u64, u8)>> = std::sync::Mutex::new(Vec::new());
static LAST_PRESENTED: std::sync::Mutex<(u64, u64, u8)> = std::sync::Mutex::new((0, 0, 255));
fn closed_now() -> bool {
    CLOSE.lock().map(|c| c.closed).unwrap_or(true)
}
/// After cmd.commit(): a submission observation, printed until that instance
/// has a completed use (never de-duplicated against failures).
#[allow(dead_code)]
pub(super) fn use_submitted(s: &Stats) {
    if !use_on() {
        return;
    }
    let key = (s.gen, s.seq, s.library);
    if USED.lock().map(|u| !u.contains(&key)).unwrap_or(true) {
        eprintln!("{}", use_line("submitted", s, ""));
    }
}
/// Command-buffer completed handler (I2): `ok` is status == Completed.
#[allow(dead_code)]
pub(super) fn use_completed(s: &Stats, ok: bool) {
    if !use_on() {
        return;
    }
    if closed_now() {
        eprintln!("Duo219 stale use gen={} seq={} library={} after close", s.gen, s.seq, s.library);
        return;
    }
    if !ok {
        eprintln!("{}", use_line("attempt", s, ",\"gpu\":\"failed\""));
        return;
    }
    let key = (s.gen, s.seq, s.library);
    if let Ok(mut used) = USED.lock() {
        if !used.contains(&key) {
            used.push(key);
            if let Ok(mut last) = LAST_USE.lock() {
                *last = key;
            }
            eprintln!("{}", use_line("use", s, ",\"gpu\":\"completed\""));
        }
    }
}
/// Drawable presented handler (I2): presentedTime from Core Animation.
#[allow(dead_code)]
pub(super) fn use_presented(s: &Stats, presented_time: f64) {
    if !use_on() {
        return;
    }
    if closed_now() {
        eprintln!("Duo219 stale presented gen={} seq={} library={} after close", s.gen, s.seq, s.library);
        return;
    }
    if !(presented_time > 0.0 && presented_time.is_finite()) {
        eprintln!("{}", use_line("attempt", s, ",\"presented\":0"));
        return;
    }
    if let Ok(mut last) = LAST_PRESENTED.lock() {
        let key = (s.gen, s.seq, s.library);
        if *last != key {
            *last = key;
            eprintln!("{}", use_line("presented", s, &format!(",\"presented_s\":{presented_time}")));
        }
    }
}
/// An attempt that never reached the GPU (no drawable, cancelled upload):
/// logged on its own, never occupies the use slot.
#[allow(dead_code)]
pub(super) fn use_dropped(s: &Stats) {
    if use_on() {
        eprintln!("{}", use_line("attempt", s, ",\"submitted\":false"));
    }
}
/// For the display queue owner (I2): the generation actually installed.
#[allow(dead_code)]
pub(super) fn installed(gen: u64) {
    if use_on() {
        // N01-R7-02: the receiving thread has no build of its own; report the
        // latest generation started by any thread.
        eprintln!("Duo219 installed {{\"gen\":{gen},\"latest_started\":{}}}", latest_started());
    }
}
