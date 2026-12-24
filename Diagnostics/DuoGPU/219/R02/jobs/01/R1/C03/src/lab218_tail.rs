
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
