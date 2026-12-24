//! C03 R4dynB · `--duo photos --dynamic219 <mode>` wiring for the separate 222
//! diagnostic package (base: dev221c proof source). C05 (`crate::world::dyn219`)
//! revises K06-340 in the Kovik record stream before paging; C01
//! (`super::dyn219_evidence`) digests the arrays at the real upload sites and
//! one `shot` line per saved image. This file only makes the calls.
//!
//! Off (no valid flag in an active `--duo photos` trial): every entry point
//! returns after one OnceLock read; nothing is allocated, no thread, buffer,
//! camera or file name changes. On: the photos order becomes C05's six
//! frozen views, saved as DYN-01.png..DYN-06.png, one committed frame each.
//! Console output: `DYN219 ` (C05, C03), `PUB219 ` (C01), one
//! `DYNPHOTO219 ` closing line; file: `<run>/dynamic219.json`.
use super::dyn219_evidence::{Channel, Collector, Obs, Region, Shot};
use crate::world::{dyn219 as c05, Mesh, Vertex};
use glam::{Mat4, Vec3};
use std::sync::atomic::{AtomicBool, AtomicU32, AtomicUsize, Ordering};
use std::sync::{Mutex, OnceLock};
use std::{fs, io, path::Path, path::PathBuf};

pub(super) const SHOTS: usize = 6;
const BUILD: u32 = 222;

static MODE: OnceLock<Option<c05::Mode>> = OnceLock::new();
static COL: Mutex<Option<Collector>> = Mutex::new(None);
static VIEWS: Mutex<Vec<c05::View>> = Mutex::new(Vec::new());
static PRINTED: AtomicUsize = AtomicUsize::new(0);
static SEQ: AtomicU32 = AtomicU32::new(0);
static PAGE: AtomicU32 = AtomicU32::new(0);
static SEALED: AtomicBool = AtomicBool::new(false);
static RT_TRIS: Mutex<Option<u64>> = Mutex::new(None);
/// Last encoded frame: uniforms and pass states (encode_snapshot).
static FRAME: Mutex<Option<FrameState>> = Mutex::new(None);
/// Captured frame per shot, waiting for its PNG (observe -> save_photo).
static PENDING: Mutex<Option<Pending>> = Mutex::new(None);
static ROWS: Mutex<Vec<String>> = Mutex::new(Vec::new());

/// Set inside the "Foliage sunlight" branch of this frame, consumed by frame_state.
static FOLIAGE_DRAWN: AtomicBool = AtomicBool::new(false);

#[derive(Clone)]
struct FrameState {
    uniforms: Vec<f32>,
    mirror: bool,
    rt: bool,
    direct: bool,
    district_cached: bool,
    district_drawn: bool,
    leaves: bool,
    foliage_drawn: bool,
    /// "Articulated aircraft sunlight" encoded (`!map && direct`).
    aircraft: bool,
    /// (cars, avenues, beacons) instance counts drawn this frame, read at the
    /// main pass right before their draw branches; None until reached.
    lights: Option<(Option<u64>, Option<u64>, Option<u64>)>,
}
struct Pending {
    shot: usize,
    serial: usize,
    pose: Vec<f32>,
    origin: [f32; 3],
    eye: [f32; 3],
    camera: u8,
    period: u8,
    quality: u8,
    rays: bool,
    fx: bool,
    library: u8,
    frame: Option<FrameState>,
}

fn mode() -> Option<c05::Mode> {
    MODE.get().copied().flatten()
}
/// True only for a valid `--duo photos --dynamic219 <mode>` trial.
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
fn floats(v: &[f32]) -> String {
    let s: Vec<String> = v.iter().map(|x| if x.is_finite() { format!("{x}") } else { "null".into() }).collect();
    format!("[{}]", s.join(","))
}

/// `DYN219 {"src":"C03","seq":n,"case":"..","event":"..",...}`.
fn say(event: &str, body: &str) {
    let seq = SEQ.fetch_add(1, Ordering::Relaxed);
    let case = mode().map_or("off", c05::Mode::name);
    let sep = if body.is_empty() { "" } else { "," };
    eprintln!("DYN219 {{\"src\":\"C03\",\"seq\":{seq},\"case\":\"{case}\",\"event\":{}{sep}{body}}}", esc(event));
}

/// Pure argument check shared by Trial::new (before a Trial exists) and
/// init: a known mode, `--duo photos` exactly, no GP plane.
fn requested(args: &[String]) -> (Option<c05::Mode>, Option<String>) {
    let (m, why) = c05::Mode::parse(args);
    let duo: Vec<&String> = args.windows(2).filter(|w| w[0] == "--duo").map(|w| &w[1]).collect();
    match m {
        Some(_) if duo.len() != 1 || duo[0] != "photos" => (None, Some("--dynamic219 needs exactly --duo photos".into())),
        Some(_) if args.windows(2).any(|w| w[0] == "--experiment219" && w[1] == "GP") => {
            (None, Some("GP219 diagnostic plane excluded".into()))
        }
        other => (other, why),
    }
}

/// Trial::new: a dynamic photos run (explicit unique --run, exclusive directory).
pub(super) fn photos_requested(args: &[String], mode: &str) -> bool {
    mode == "photos" && requested(args).0.is_some()
}

/// Trial::new: the six DYN entries replace the photos order. Every entry is
/// the same route pose (the leg whose photo pose lies farthest from K06-340,
/// so the aircraft stays out of the six frames); `cursor` selects the view.
pub(super) fn photo_order(args: &[String], mode: &str, legs: usize, at: impl Fn(usize) -> [f32; 3]) -> Option<Vec<usize>> {
    if mode != "photos" || legs == 0 {
        return None;
    }
    requested(args).0?;
    let period = args
        .windows(2)
        .find(|w| w[0] == "--only-period")
        .and_then(|w| w[1].parse::<usize>().ok())
        .filter(|&p| p < 4)
        .unwrap_or(1);
    let b = c05::BOX;
    let c = Vec3::new((b[0] + b[3]) / 2., (b[1] + b[4]) / 2., (b[2] + b[5]) / 2.);
    let leg = (0..legs)
        .max_by(|&i, &j| {
            let d = |k: usize| Vec3::from_array(at(k)).distance_squared(c);
            d(i).total_cmp(&d(j))
        })
        .unwrap_or(0);
    Some(vec![period * legs + leg; SHOTS])
}

/// Trial id of DYN shot `cursor` (1..=6): each shot is its own row id and
/// a fresh session at the same route pose. None when off.
pub(super) fn shot_id(cursor: usize) -> Option<usize> {
    on().then_some(cursor.min(SHOTS - 1) + 1)
}

/// Next to `lab218::init`. Decides once per process.
pub(super) fn init(args: &[String], trial: bool) {
    let (parsed, why) = requested(args);
    let chosen = match (parsed, why) {
        (Some(_), _) if !trial => {
            eprintln!("{}", c05::ignored_line("photo trial not active (Trial::new refused)"));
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
        say("armed", "\"shots\":6,\"rebuild\":\"whole scene per build\",\"saves\":\"untouched\"");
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
    say("build_start", "");
}

/// Regions straight from C05 (old first, new second), valid after prescan.
fn regions() -> Vec<Region> {
    c05::with(|d| d.regions())
        .unwrap_or_default()
        .into_iter()
        .map(|(name, lo, hi)| Region { name, lo, hi })
        .collect()
}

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

/// Stored C01 lines not yet printed (never the computed `end` line).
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

/// Remaining stored lines and C01's single `end` line, once.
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
fn classes(m: &Mesh) -> Vec<u8> {
    m.indices
        .chunks_exact(3)
        .map(|t| m.vertices.get(t[0] as usize).map_or(255, |v| v.paint[3].clamp(0., 255.) as u8))
        .collect()
}
fn rows<T: bytemuck::Pod>(v: &[T]) -> &[u8] {
    bytemuck::cast_slice(v)
}

/// One mesh exactly as handed to TraceBuilder::add and uploaded. Main and
/// mirror draw this upload; shadow draws its caster range.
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

/// After districts(): expectations, views and C05 report lines verbatim.
pub(super) fn after_districts() {
    if !on() {
        return;
    }
    let pages = PAGE.load(Ordering::Relaxed);
    match c05::disarm() {
        Some(mut d) => {
            let views = d.views();
            let expect = d.expectations();
            let report = d.finish();
            for l in &report.lines {
                eprintln!("{l}");
            }
            let names: Vec<String> = views.iter().map(|v| esc(v.name)).collect();
            say("revision", &format!("\"ok\":{},\"pages\":{pages},\"views\":[{}]", report.ok, names.join(",")));
            collect(|c| {
                for (region, delta) in &expect {
                    for ch in [Channel::Main, Channel::Mirror, Channel::Shadow] {
                        c.expect(ch, region, *delta);
                    }
                    // C03 R4links (C06-R3-05.4): TraceBuilder keeps only solid
                    // building surfaces, maps tiers by cap and fit() may drop
                    // classes, so C05's raster count is not a BLAS count.
                    c.unavailable(Channel::Blas, &format!("expect/{region}"),
                        "BLAS count not derivable from the raster expectation; judge old/destination symmetry");
                }
                for v in &views {
                    c.view(&format!("site/{}", v.label), &[v.eye, v.target].concat());
                }
            });
            if views.len() != SHOTS {
                say("views_count", &format!("\"got\":{},\"need\":{SHOTS}", views.len()));
            }
            *VIEWS.lock().unwrap_or_else(|e| e.into_inner()) = views;
        }
        None => say("revision_missing", &format!("\"pages\":{pages}")),
    }
    flush();
}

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

pub(super) fn blocks(grid: &[[f32; 4]]) {
    if !on() {
        return;
    }
    collect(|c| c.table(Channel::Mirror, "shell_grid", rows(grid), 16));
}

pub(super) fn terrain(m: &Mesh) {
    if !on() {
        return;
    }
    collect(|c| c.triangles(Channel::Main, "terrain", &positions(&m.vertices), &m.indices, None));
}

/// TraceBuilder::finish_fleet after fit(), before concatenate.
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

pub(super) fn built(rt_triangles: Option<u64>) {
    if !on() {
        return;
    }
    *RT_TRIS.lock().unwrap_or_else(|e| e.into_inner()) = rt_triangles;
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

/// Trial::camera for DYN shot `cursor`: world eye E and target T from C05,
/// relative to the session origin P (I2 recipe). Camera 8 makes streaming
/// focus on P + e with zero drift. None before the views exist.
pub(super) fn camera(cursor: usize, p: Vec3, aspect: f32) -> Option<(Vec3, Mat4, u8)> {
    if !on() {
        return None;
    }
    let views = VIEWS.lock().unwrap_or_else(|e| e.into_inner());
    let v = views.get(cursor)?;
    let e = Vec3::from_array(v.eye) - p;
    let t = Vec3::from_array(v.target) - p;
    let vp = Mat4::perspective_infinite_reverse_rh(43f32.to_radians(), aspect, 0.55) * Mat4::look_at_rh(e, t, Vec3::Y);
    Some((e, vp, 8))
}

/// encode_snapshot, once per encoded frame (only when on): the uniform
/// block really sent and the pass states of this frame.
#[allow(clippy::too_many_arguments)]
pub(super) fn frame_state(uniforms: &[f32], mirror: bool, rt: bool, direct: bool, district_cached: bool, district_drawn: bool, leaves: bool, aircraft: bool) {
    if !on() {
        return;
    }
    let foliage_drawn = FOLIAGE_DRAWN.swap(false, Ordering::Relaxed);
    *FRAME.lock().unwrap_or_else(|e| e.into_inner()) = Some(FrameState {
        uniforms: uniforms.to_vec(),
        mirror,
        rt,
        direct,
        district_cached,
        district_drawn,
        leaves,
        foliage_drawn,
        aircraft,
        lights: None,
    });
}

/// Inside `if self.leaves.as_ref() != Some(&key)` ("Foliage sunlight" redrawn).
pub(super) fn foliage_drawn() {
    if on() {
        FOLIAGE_DRAWN.store(true, Ordering::Relaxed);
    }
}

/// Main pass, immediately before the headlights / avenues / beacons draw
/// branches: exactly the values those branches test, nothing inferred.
pub(super) fn lights(cars: Option<u64>, avenues: Option<u64>, beacons: Option<u64>) {
    if !on() {
        return;
    }
    if let Some(f) = FRAME.lock().unwrap_or_else(|e| e.into_inner()).as_mut() {
        f.lights = Some((cars, avenues, beacons));
    }
}

/// Info.plist string of the running bundle ("unavailable" if absent).
#[cfg(not(dyn219_harness))]
fn bundle(key: &'static std::ffi::CStr) -> String {
    use objc::runtime::Object;
    use objc::{class, msg_send, sel, sel_impl};
    unsafe {
        let bundle: *mut Object = msg_send![class!(NSBundle), mainBundle];
        let k: *mut Object = msg_send![class!(NSString), stringWithUTF8String: key.as_ptr()];
        let v: *mut Object = msg_send![bundle, objectForInfoDictionaryKey: k];
        if v.is_null() {
            return "unavailable".into();
        }
        let s: *const std::os::raw::c_char = msg_send![v, UTF8String];
        if s.is_null() {
            return "unavailable".into();
        }
        std::ffi::CStr::from_ptr(s).to_string_lossy().into_owned()
    }
}
#[cfg(dyn219_harness)]
fn bundle(_: &'static std::ffi::CStr) -> String {
    "unavailable".into()
}

/// Trial::observe when it captures shot `cursor` (frame `serial` = row index).
#[allow(clippy::too_many_arguments)]
pub(super) fn photo_frame(cursor: usize, serial: usize, vp: &Mat4, eye: Vec3, origin: Vec3, camera: u8, period: u8, quality: u8, rays: bool, fx: bool, library: u8) {
    if !on() {
        return;
    }
    let frame = FRAME.lock().unwrap_or_else(|e| e.into_inner()).clone();
    let mut pose = vp.to_cols_array().to_vec();
    pose.extend_from_slice(&eye.to_array());
    *PENDING.lock().unwrap_or_else(|e| e.into_inner()) = Some(Pending {
        shot: cursor,
        serial,
        pose,
        origin: origin.to_array(),
        eye: eye.to_array(),
        camera,
        period,
        quality,
        rays,
        fx,
        library,
        frame,
    });
}

/// save_photo destination: `DYN-0k.png` in the run directory; an error if
/// the view for this shot does not exist (the trial is then interrupted).
pub(super) fn photo_path(dir: &Path, cursor: usize) -> io::Result<Option<PathBuf>> {
    if !on() {
        return Ok(None);
    }
    if cursor >= SHOTS || VIEWS.lock().map(|v| v.len() <= cursor).unwrap_or(true) {
        say("shot_missing", &format!("\"shot\":{}", cursor + 1));
        return Err(io::Error::other(format!("DYN-{:02} has no C05 view", cursor + 1)));
    }
    Ok(Some(dir.join(format!("DYN-{:02}.png", cursor + 1))))
}

/// The four frustum side planes (scene.rs `planes`) plus near/far
/// (lab218::depth_planes), in the camera-origin frame.
fn frustum(vp: &Mat4) -> Vec<[f32; 4]> {
    let m = vp.transpose();
    let w = m.w_axis;
    let mut v: Vec<[f32; 4]> = [w + m.x_axis, w - m.x_axis, w + m.y_axis, w - m.y_axis]
        .map(|p| (p / p.truncate().length().max(1e-5)).to_array())
        .to_vec();
    v.extend(super::lab218::depth_planes(*vp).map(|p| p.to_array()));
    v
}

fn crc32(bytes: &[u8]) -> u32 {
    let mut c = flate2::Crc::new();
    c.update(bytes);
    c.sum()
}

/// save_photo after the PNG is flushed: one C01 `shot`, one DYN219 line and
/// one row of dynamic219.json; after the sixth, the file and DYNPHOTO219.
pub(super) fn photo_written(cursor: usize, dest: &Path) {
    if !on() {
        return;
    }
    let Some(p) = PENDING.lock().unwrap_or_else(|e| e.into_inner()).take() else {
        say("shot_unpaired", &format!("\"shot\":{}", cursor + 1));
        return;
    };
    let png = fs::read(dest).unwrap_or_default();
    let crc = (!png.is_empty()).then(|| crc32(&png));
    // PUB219 shot.view and json name: C05 label (old_front..rebuild_back);
    // image id: C05 name (DYN-01..06). One index, never mixed.
    let name = VIEWS.lock().ok().and_then(|v| v.get(p.shot).map(|v| v.label)).unwrap_or("missing");
    let image = VIEWS.lock().ok().and_then(|v| v.get(p.shot).map(|v| v.name)).unwrap_or("missing");
    let target = VIEWS.lock().ok().and_then(|v| v.get(p.shot).map(|v| v.target)).unwrap_or([f32::NAN; 3]);
    let rt_tris = *RT_TRIS.lock().unwrap_or_else(|e| e.into_inner());
    let f = p.frame.clone();
    let yes = |b: bool, n: u64| if b { Obs::Yes(n) } else { Obs::No };
    // Keys and rules from C01 R4dyn hooks.md §3. Anything not read is Unknown.
    let count = |n: Option<u64>| n.map_or(Obs::No, Obs::Yes);
    let tris = rt_tris.unwrap_or(0);
    let mut states: Vec<(&str, Obs)> = match &f {
        Some(f) => vec![
            ("rt", yes(f.rt, tris)),
            ("light/sun", yes(f.direct, 0)),
            ("shadow/rt", yes(f.rt && f.direct, tris)),
            ("shadow/district", yes(!f.rt && f.direct, 0)),
            ("shadow/district_drawn", yes(f.district_drawn, 0)),
            ("shadow/foliage", yes(f.direct && f.leaves, 0)),
            ("shadow/foliage_drawn", yes(f.foliage_drawn, 0)),
            ("shadow/aircraft", yes(f.aircraft, 0)),
            ("mirror/planar", yes(f.mirror, 0)),
        ],
        None => vec![],
    };
    match f.as_ref().and_then(|f| f.lights) {
        Some((cars, avenues, beacons)) => states.extend([
            ("light/cars", count(cars)),
            ("light/avenues", count(avenues)),
            ("light/beacons", count(beacons)),
        ]),
        None => states.extend([("light/cars", Obs::Unknown), ("light/avenues", Obs::Unknown), ("light/beacons", Obs::Unknown)]),
    }
    states.extend([
        ("light/flame", Obs::Unknown),
        ("light/lightning", Obs::Unknown),
        ("library", Obs::Yes(u64::from(p.library))),
        ("fx", yes(p.fx, 0)),
    ]);
    let planes = Mat4::from_cols_slice(&p.pose[..16]);
    let fr = frustum(&planes);
    let uniforms = f.as_ref().map(|f| f.uniforms.clone()).unwrap_or_default();
    collect(|c| {
        c.shot(&Shot {
            image: (p.shot + 1) as u32,
            view: name,
            serial: p.serial as u64,
            uniforms: &uniforms,
            crc32: crc,
            pose: &p.pose,
            planes: &fr,
            origin: p.origin,
            states: &states,
        });
    });
    flush();
    let file = dest.file_name().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default();
    let crc_s = crc.map_or("null".to_string(), |c| format!("\"{c:08x}\""));
    let row = format!(
        "{{\"serial\":{},\"row\":{},\"image\":{},\"name\":{},\"file\":{},\"origin\":{},\"eye\":{},\"target\":{},\"vp\":{},\"camera\":{},\"period\":{},\"q\":{},\"rt\":{},\"fx\":{},\"library\":{},\"resources\":{},\"content\":{},\"seal\":{},\"mirror\":{},\"crc32\":{crc_s}}}",
        p.shot + 1, p.serial, esc(image), esc(name), esc(&file), floats(&p.origin), floats(&p.eye), floats(&target),
        floats(&p.pose[..16]), p.camera, p.period, p.quality, p.rays, p.fx, p.library,
        esc(super::lab218::resources()), esc(super::lab218::content()), esc(&super::lab218::seal()),
        f.as_ref().is_some_and(|f| f.mirror),
    );
    say("shot", &row[1..row.len() - 1]);
    let done = {
        let mut r = ROWS.lock().unwrap_or_else(|e| e.into_inner());
        r.push(row);
        r.len() == SHOTS
    };
    if done {
        if let Some(dir) = dest.parent() {
            write_json(dir);
        }
        seal("six DYN photos written");
    }
}

/// `<run>/dynamic219.json` once, then one DYNPHOTO219 line with its CRC.
fn write_json(dir: &Path) {
    let rows = ROWS.lock().unwrap_or_else(|e| e.into_inner()).clone();
    let run = dir.file_name().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default();
    let case = mode().map_or("off", c05::Mode::name);
    let first = rows.first().cloned().unwrap_or_default();
    let pick = |key: &str| -> String {
        first.split(&format!("\"{key}\":")).nth(1).and_then(|s| s.split(',').next()).unwrap_or("null").to_string()
    };
    let body = format!(
        "{{\"schema\":1,\"run\":{},\"mode\":{},\"period\":{},\"q\":{},\"build\":{BUILD},\"version\":{},\"bundle_build\":{},\"model\":\"unavailable\",\"os\":\"unavailable\",\"gpu\":\"unavailable\",\"lab\":{},\"frames\":[{}]}}\n",
        esc(&run), esc(case), pick("period"), pick("q"),
        esc(&bundle(c"CFBundleShortVersionString")), esc(&bundle(c"CFBundleVersion")),
        super::lab218::meta_json(), rows.join(",")
    );
    let path = dir.join("dynamic219.json");
    match fs::OpenOptions::new().write(true).create_new(true).open(&path).and_then(|mut f| {
        use std::io::Write;
        f.write_all(body.as_bytes())?;
        f.sync_all()
    }) {
        Ok(()) => eprintln!(
            "DYNPHOTO219 {{\"run\":{},\"mode\":{},\"period\":{},\"q\":{},\"seal\":{},\"rows\":{},\"crc32\":\"{:08x}\"}}",
            esc(&run), esc(case), pick("period"), pick("q"), esc(&super::lab218::seal()), rows.len(), crc32(body.as_bytes())
        ),
        Err(e) => say("json_error", &format!("\"why\":{}", esc(&e.to_string()))),
    }
}
