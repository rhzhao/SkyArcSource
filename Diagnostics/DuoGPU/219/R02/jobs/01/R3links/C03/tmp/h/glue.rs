//! C03 R3links · `--dynamic219` wiring for the separate 220 diagnostic
//! package. C05 (`crate::world::dyn219`) revises K06-340 in the Kovik record
//! stream before paging; C01 (`super::dyn219_evidence`) digests the arrays
//! at the real upload sites. This file only makes the calls.
//!
//! Off (no valid `--dynamic219` in an active `--duo photos|nora-photos`
//! trial): every entry point returns after one OnceLock read. No save,
//! setting or file is touched; output is prefixed console lines only:
//! `DYN219 ` (C05 and C03 events) and `PUB219 ` (C01 evidence).
use super::dyn219_evidence::{Channel, Collector, Region};
use crate::world::{dyn219 as c05, Mesh, Vertex};
use std::sync::atomic::{AtomicU32, AtomicUsize, Ordering};
use std::sync::{Mutex, OnceLock};

static MODE: OnceLock<Option<c05::Mode>> = OnceLock::new();
static COL: Mutex<Option<Collector>> = Mutex::new(None);
static PRINTED: AtomicUsize = AtomicUsize::new(0);
static SEQ: AtomicU32 = AtomicU32::new(0);
static PAGE: AtomicU32 = AtomicU32::new(0);
static VIEWS: AtomicU32 = AtomicU32::new(0);
static LAST_VIEW: Mutex<u64> = Mutex::new(0);
/// C01's offline comparison needs every PUB219 line once, contiguous seq,
/// and exactly one `end` line last: stored lines stream out as they come,
/// the `end` line only when the trial finishes (or before a rebuild).
static SEALED: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
/// View/stream lines per scene build (photos change camera per shot).
const MAX_VIEWS: u32 = 96;
const BUILD: u32 = 220;

fn mode() -> Option<c05::Mode> {
    MODE.get().copied().flatten()
}
pub(super) fn on() -> bool {
    mode().is_some()
}

fn esc(s: &str) -> String {
    let mut o = String::with_capacity(s.len() + 2);
    o.push('"');
    for c in s.chars() {
        match c {
            '"' => o.push_str("\\\""),
            '\\' => o.push_str("\\\\"),
            c if (c as u32) < 0x20 || c == '\u{7f}' => o.push_str(&format!("\\u{:04x}", c as u32)),
            c => o.push(c),
        }
    }
    o.push('"');
    o
}

/// One C03 event line: `DYN219 {"src":"C03","seq":n,"case":"..","event":"..",...}`.
fn say(event: &str, body: &str) {
    let seq = SEQ.fetch_add(1, Ordering::Relaxed);
    let case = mode().map_or("off", c05::Mode::name);
    let sep = if body.is_empty() { "" } else { "," };
    eprintln!("DYN219 {{\"src\":\"C03\",\"seq\":{seq},\"case\":\"{case}\",\"event\":{}{sep}{body}}}", esc(event));
}

/// Next to `lab218::init`. Decides once per process.
pub(super) fn init(args: &[String], trial: bool) {
    let (parsed, why) = c05::Mode::parse(args);
    let gp = args.windows(2).any(|w| w[0] == "--experiment219" && w[1] == "GP");
    let chosen = match (parsed, why) {
        (Some(_), _) if !trial => {
            eprintln!("{}", c05::ignored_line("photo trial not active (Trial::new refused)"));
            None
        }
        (Some(_), _) if gp => {
            eprintln!("{}", c05::ignored_line("GP219 diagnostic plane excluded"));
            None
        }
        (Some(m), _) => Some(m),
        (None, Some(w)) => {
            eprintln!("{}", c05::ignored_line(&w));
            None
        }
        (None, None) => None,
    };
    let _ = MODE.set(chosen);
    if chosen.is_some() {
        say("armed", "\"rebuild\":\"whole scene per build\",\"saves\":\"untouched\"");
    }
}

/// Scene::build start: every build revises from the pristine source again.
pub(super) fn begin_build() {
    let Some(m) = mode() else { return };
    if COL.lock().map(|g| g.is_some()).unwrap_or(false) {
        seal("scene rebuilt in the same process; next build starts a new log section");
    }
    SEALED.store(false, Ordering::Relaxed);
    c05::arm(m);
    *COL.lock().unwrap_or_else(|e| e.into_inner()) = None;
    PRINTED.store(0, Ordering::Relaxed);
    PAGE.store(0, Ordering::Relaxed);
    VIEWS.store(0, Ordering::Relaxed);
    *LAST_VIEW.lock().unwrap_or_else(|e| e.into_inner()) = 0;
    say("build_start", "");
}

/// Old site = C05 BOX with its margin; new site = the same box moved by the
/// offset C05 reports through its views (new target − old target).
fn regions() -> Vec<Region> {
    let b = c05::BOX;
    let m = c05::MARGIN;
    let old_lo = [b[0] - m, b[1] - m, b[2] - m];
    let old_hi = [b[3] + m, b[4] + m, b[5] + m];
    let mut r = vec![Region { name: "old", lo: old_lo, hi: old_hi }];
    let views = c05::with(|d| d.views()).unwrap_or_default();
    let old = views.iter().find(|v| v.name == "old_front").map(|v| v.target);
    let new = views.iter().find(|v| v.name == "new_front").map(|v| v.target);
    if let (Some(o), Some(n)) = (old, new) {
        let d = [n[0] - o[0], n[1] - o[1], n[2] - o[2]];
        r.push(Region {
            name: "new",
            lo: [old_lo[0] + d[0], old_lo[1] + d[1], old_lo[2] + d[2]],
            hi: [old_hi[0] + d[0], old_hi[1] + d[1], old_hi[2] + d[2]],
        });
    }
    r
}

/// Runs `f` on the build's collector, creating it on first use (after
/// C05's prescan has fixed the plan, i.e. inside districts()).
fn collect(f: impl FnOnce(&mut Collector)) {
    let Some(m) = mode() else { return };
    let mut g = COL.lock().unwrap_or_else(|e| e.into_inner());
    if g.is_none() {
        match Collector::new(m.name(), BUILD, &regions()) {
            Ok(c) => *g = Some(c),
            Err(e) => {
                drop(g);
                say("collector_error", &format!("\"why\":{}", esc(&e)));
                return;
            }
        }
    }
    if let Some(c) = g.as_mut() {
        f(c);
    }
}

/// Prints stored C01 lines not yet printed (never the computed `end` line).
fn flush() {
    let g = COL.lock().unwrap_or_else(|e| e.into_inner());
    if let Some(c) = g.as_ref() {
        let lines = c.lines();
        let stored = lines.len().saturating_sub(1);
        let from = PRINTED.swap(stored, Ordering::Relaxed).min(stored);
        for l in &lines[from..stored] {
            eprintln!("{l}");
        }
    }
}

/// Prints the remaining stored lines and C01's single `end` line. Called
/// when the trial finishes; later frames add nothing.
pub(super) fn seal(reason: &str) {
    if !on() || SEALED.swap(true, Ordering::Relaxed) {
        return;
    }
    flush();
    let g = COL.lock().unwrap_or_else(|e| e.into_inner());
    let end = g.as_ref().and_then(|c| c.lines().pop());
    drop(g);
    if let Some(end) = end {
        eprintln!("{end}");
    }
    say("sealed", &format!("\"why\":{}", esc(reason)));
}

fn positions(v: &[Vertex]) -> Vec<[f32; 3]> {
    v.iter().map(|v| v.p).collect()
}
/// Material key per triangle: the Kovik `k` carried in paint.w of its first vertex.
fn classes(m: &Mesh) -> Vec<u8> {
    m.indices
        .chunks_exact(3)
        .map(|t| m.vertices.get(t[0] as usize).map_or(255, |v| v.paint[3].clamp(0., 255.) as u8))
        .collect()
}
fn rows<T: crate::bytemuck::Pod>(v: &[T]) -> &[u8] {
    crate::bytemuck::cast_slice(v)
}

/// One mesh exactly as it is handed to `TraceBuilder::add` and uploaded.
/// Main and mirror draw this same upload; shadow draws its caster range.
fn mesh(name: &str, m: &Mesh, class: bool) {
    collect(|c| {
        let pos = positions(&m.vertices);
        let cls = class.then(|| classes(m));
        c.triangles(Channel::Main, name, &pos, &m.indices, cls.as_deref());
        c.triangles(Channel::Mirror, name, &pos, &m.indices, None);
        let (a, b) = (m.casters.start as usize, m.casters.end as usize);
        let casters = m.indices.get(a.min(b)..b.min(m.indices.len())).unwrap_or(&[]);
        c.triangles(Channel::Shadow, name, &pos, casters, None);
        let paint: Vec<[f32; 4]> = m.vertices.iter().map(|v| v.paint).collect();
        c.table(Channel::Material, &format!("{name}/paint"), rows(&paint), 16);
    });
}

/// districts() callback, before builder.add and Geometry::district.
pub(super) fn page(m: &Mesh) {
    if !on() {
        return;
    }
    let i = PAGE.fetch_add(1, Ordering::Relaxed);
    mesh(&format!("district/{i}"), m, true);
}

/// After districts(): C05 report lines verbatim, then C01 lines so far.
pub(super) fn after_districts() {
    if !on() {
        return;
    }
    let pages = PAGE.load(Ordering::Relaxed);
    match c05::disarm() {
        Some(mut d) => {
            let views = d.views();
            let report = d.finish();
            for l in &report.lines {
                eprintln!("{l}");
            }
            let names: Vec<String> = views.iter().map(|v| esc(v.name)).collect();
            say("revision", &format!("\"ok\":{},\"pages\":{pages},\"views\":[{}]", report.ok, names.join(",")));
            for v in views {
                collect(|c| c.view(&format!("site/{}", v.name), &[v.eye, v.target].concat()));
            }
        }
        None => say("revision_missing", &format!("\"pages\":{pages}")),
    }
    flush();
}

/// City mesh (shells and lamps already revised by C05), before its upload.
pub(super) fn city(m: &Mesh) {
    if !on() {
        return;
    }
    mesh("city", m, true);
    collect(|c| {
        c.table(Channel::Light, "city/lights", rows(&m.lights), 16);
        c.table(Channel::Light, "city/street_trees", rows(&m.street_trees), std::mem::size_of::<Vertex>());
        c.unavailable(Channel::Main, "city/shells", "Mesh.shells is private to world; C05 reports shell 340");
    });
    flush();
}

/// Shell-derived reflection grid after sun_bounds, exactly as uploaded to
/// Inputs (glass and water reflections read it): the shell 340 evidence.
pub(super) fn blocks(grid: &[[f32; 4]]) {
    if !on() {
        return;
    }
    collect(|c| c.table(Channel::Mirror, "shell_grid", rows(grid), 16));
}

/// Terrain: the unchanged control for "everything else".
pub(super) fn terrain(m: &Mesh) {
    if !on() {
        return;
    }
    collect(|c| {
        c.triangles(Channel::Main, "terrain", &positions(&m.vertices), &m.indices, None);
    });
}

/// Inside TraceBuilder::finish_fleet after fit(), before concatenate: the
/// exact build input of the city and terrain acceleration structures.
pub(super) fn blas(classes: &[(&[[f32; 3]], &[[f32; 4]])], terrain: &[[f32; 3]], indices: &[u32]) {
    if !on() {
        return;
    }
    collect(|c| {
        for (i, (points, surfaces)) in classes.iter().enumerate() {
            c.soup(Channel::Blas, &format!("class/{i}"), points, None);
            c.table(Channel::Material, &format!("surfaces/{i}"), rows(surfaces), 16);
        }
        if indices.is_empty() {
            c.unavailable(Channel::Blas, "terrain", "mobile path builds terrain from survey vertices");
        } else {
            c.triangles(Channel::Blas, "terrain", terrain, indices, None);
        }
    });
}

/// End of Scene::build: GPU object facts only (no read-back).
pub(super) fn built(rt_triangles: Option<u64>) {
    if !on() {
        return;
    }
    collect(|c| {
        match rt_triangles {
            Some(n) => c.gpu(Channel::Blas, "city+terrain", "triangles", n, [0, 0]),
            None => c.unavailable(Channel::Blas, "structure", "RT off on this device"),
        }
        c.unavailable(Channel::Blas, "structure/contents", "acceleration structure is not read back");
        c.unavailable(Channel::Shadow, "district depth texels", "shadow textures are not read back");
        c.unavailable(Channel::Mirror, "mirror texels", "mirror targets are not read back");
    });
    say("built", "");
    flush();
}

/// Scene::encode entry. One view line and one stream line whenever the
/// camera matrix changes (each photo shot), at most MAX_VIEWS per build.
pub(super) fn frame(vp: &[f32; 16], eye: [f32; 3], active: &[(u32, u64)], pending: bool, uploaded: (u32, u64)) {
    if !on() || SEALED.load(Ordering::Relaxed) || VIEWS.load(Ordering::Relaxed) >= MAX_VIEWS {
        return;
    }
    let mut h: u64 = 0xcbf29ce484222325;
    for x in vp.iter().chain(eye.iter()) {
        h = (h ^ u64::from(x.to_bits())).wrapping_mul(0x100000001b3);
    }
    {
        let mut last = LAST_VIEW.lock().unwrap_or_else(|e| e.into_inner());
        if *last == h {
            return;
        }
        *last = h;
    }
    let n = VIEWS.fetch_add(1, Ordering::Relaxed);
    let mut sorted = active.to_vec();
    sorted.sort_unstable();
    collect(|c| {
        c.view(&format!("frame/{n}"), &[&vp[..], &eye[..]].concat());
        c.stream(&sorted, pending, uploaded);
    });
    flush();
}
