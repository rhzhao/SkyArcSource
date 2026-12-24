#![allow(dead_code)]
//! Standalone CPU tests. The driver inserts the unmodified 218 mirror_runs.
use std::ops::Range;

mod world {
    use super::*;
    #[derive(Clone)]
    pub struct Tile {
        pub id: usize,
        pub far: Range<u32>,
    }
    #[derive(Clone, Copy)]
    pub struct Vertex {
        pub p: [f32; 3],
        pub n: [f32; 3],
        pub paint: [f32; 4],
        pub part: f32,
    }
}
use world::{Tile, Vertex};
mod jf1_caps;
use jf1_caps::Page;

pub(crate) fn mirror_runs(
    tiles: &[Tile],
    flags: &[bool],
    mut visible: impl FnMut(&Tile) -> bool,
    mut draw: impl FnMut(bool, Range<u32>),
) {
    assert_eq!(tiles.len(), flags.len());
    let mut pending: Option<(bool, Range<u32>)> = None;
    for (tile, &dry) in tiles.iter().zip(flags) {
        if tile.far.is_empty() || !visible(tile) {
            continue;
        }
        if let Some((mode, ix)) = &mut pending {
            if *mode == dry && ix.end == tile.far.start {
                ix.end = tile.far.end;
                continue;
            }
        }
        if let Some((prev, ix)) = pending.replace((dry, tile.far.clone())) {
            draw(prev, ix);
        }
    }
    if let Some((mode, ix)) = pending {
        draw(mode, ix);
    }
}



fn vertex(k: f32) -> Vertex {
    Vertex {
        p: [1484., 58., -2975.],
        n: [0.6, -0.8, 0.],
        paint: [0.24, 0.32, 0.57, k],
        part: 3.5,
    }
}

fn test_caps() {
    let tiles: Vec<_> = (0..5)
        .map(|i| Tile {
            id: i,
            far: (6 * i as u32)..(6 * i as u32 + 6),
        })
        .collect();
    let ix: Vec<u32> = (0..30).collect();
    let mut v = vec![vertex(0.); 30];
    let ok = [
        0, 33, 34, 35, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 53, 61, 64, 65, 66, 67,
    ];
    for k in -128..=127 {
        v[..6].fill(vertex(k as f32));
        let p = Page::build(1, &v, &ix, &tiles).unwrap();
        assert_eq!(p.flags_cpu(1, &tiles, 30).unwrap()[0], ok.contains(&k));
    }
    for k in [
        -0.,
        32.25,
        38.01,
        -1.,
        48.5,
        f32::NAN,
        f32::INFINITY,
        f32::NEG_INFINITY,
    ] {
        v[..6].fill(vertex(k));
        assert!(
            !Page::build(1, &v, &ix, &tiles)
                .unwrap()
                .flags_cpu(1, &tiles, 30)
                .unwrap()[0]
        );
    }
    for bad in [
        Vertex {
            part: 3.51,
            ..vertex(0.)
        },
        Vertex {
            n: [0., 1., 0.],
            ..vertex(0.)
        },
        Vertex {
            p: [0., f32::NAN, 1.],
            ..vertex(0.)
        },
        Vertex {
            paint: [0., f32::INFINITY, 1., 0.],
            ..vertex(0.)
        },
        vertex(37.),
        vertex(35.), // safe corners but heterogeneous triangle
    ] {
        v[..6].fill(vertex(38.));
        for j in 0..6 {
            v[j] = bad;
            let p = Page::build(1, &v, &ix, &tiles).unwrap();
            assert_eq!(
                p.flags_cpu(1, &tiles, 30).unwrap(),
                &[false, true, true, true, true]
            );
            v[j] = vertex(38.);
        }
    }
    // An immutable page retains its original flags across a replacement.
    let old = Page::build(1, &v, &ix, &tiles).unwrap();
    v[6..12].fill(vertex(37.));
    v[18..24].fill(vertex(59.));
    let new = Page::build(1, &v, &ix, &tiles).unwrap();
    assert_eq!(old.flags_cpu(1, &tiles, 30).unwrap(), &[true; 5]);
    assert_eq!(
        new.flags_cpu(1, &tiles, 30).unwrap(),
        &[true, false, true, false, true]
    );
    assert!(new.flags_cpu(1, &tiles[..4], 30).is_none());
    assert!(new.flags_cpu(1, &tiles, 33).is_none());
    for changed in [0, 1, 2, 3, 4] {
        let mut wrong = tiles.clone();
        wrong[changed].id = 99;
        assert!(
            new.flags_cpu(1, &wrong, 30).is_none() && Page::build(1, &v, &ix, &wrong).is_none()
        );
        wrong[changed].id = changed;
        wrong[changed].far.end -= 1;
        assert!(
            new.flags_cpu(1, &wrong, 30).is_none() && Page::build(1, &v, &ix, &wrong).is_none()
        );
    }
    let odd = [Tile { id: 0, far: 0..3 }, Tile { id: 1, far: 3..6 }];
    let g = jf1_caps::generation();
    assert!(g > 0 && jf1_caps::generation() > g);
    assert!(old.flags_cpu(0, &tiles, 30).is_none() && old.flags_cpu(2, &tiles, 30).is_none());
    assert!(Page::build(0, &v, &ix, &tiles).is_none());
    let good = Page::build(g, &v, &ix[..6], &odd).unwrap();
    assert_eq!(good.flags_cpu(g, &odd, 6).unwrap(), &[true, true]);
    let mut changed = v.clone();
    changed[3] = vertex(37.);
    assert_eq!(
        Page::build(g, &changed, &ix[..6], &odd)
            .unwrap()
            .flags_cpu(g, &odd, 6)
            .unwrap(),
        &[false; 2]
    );
    let joined = [odd[0].clone(), odd[1].clone(), Tile { id: 2, far: 6..12 }];
    changed[6..12].fill(vertex(0.));
    let joined_page = Page::build(g, &changed, &ix[..12], &joined).unwrap();
    assert_eq!(
        joined_page.flags_cpu(g, &joined, 12).unwrap(),
        &[false, false, true]
    );
    for mask in 0..256 {
        let mut vertices = vec![vertex(0.); 24];
        let pair_tiles: Vec<_> = (0..8)
            .map(|i| Tile {
                id: i,
                far: (i as u32 * 3)..(i as u32 * 3 + 3),
            })
            .collect();
        for i in 0..8 {
            if mask & (1 << i) == 0 {
                vertices[i * 3] = vertex(37.);
            }
        }
        if let Some(page) = Page::build(g, &vertices, &ix[..24], &pair_tiles) {
            let flags = page.flags_cpu(g, &pair_tiles, 24).unwrap();
            for i in 0..8 {
                assert_eq!(flags[i], flags[i ^ 1]);
                assert_eq!(flags[i], (mask >> (i & !1)) & 3 == 3);
            }
        }
    }
    assert!(Page::build(1, &v, &ix[..29], &tiles).is_none());
    assert!(Page::build(1, &v, &ix, &tiles[..4]).is_none());
    assert!(Page::build(1, &v[..29], &ix, &tiles).is_none());
    assert!(Page::build(1, &[], &[], &[]).is_none());
    assert_eq!(
        Page::build(1, &[vertex(59.); 30], &ix, &tiles)
            .unwrap()
            .flags_cpu(1, &tiles, 30)
            .unwrap(),
        &[false; 5]
    );
    let mut runs = 0;
    for mask in 0..32 {
        let mut v = vec![vertex(33.); 30];
        for i in 0..5 {
            if mask & (1 << i) == 0 {
                v[(i * 6)..(i * 6 + 6)].fill(vertex(32.));
            }
        }
        let page = Page::build(1, &v, &ix, &tiles);
        for vis in 0..32 {
            let flags = page
                .as_ref()
                .and_then(|p| p.flags_cpu(1, &tiles, 30))
                .unwrap_or(&[false; 5]);
            let visible = |t: &Tile| vis & (1 << t.id) != 0;
            let expected: Vec<_> = tiles
                .iter()
                .filter(|t| visible(t))
                .flat_map(|t| t.far.clone().map(move |i| (i, mask & (1 << t.id) != 0)))
                .collect();
            let mut order = Vec::new();
            let mut prev = None;
            mirror_runs(&tiles, flags, visible, |short, r| {
                assert_ne!(prev, Some((short, r.start)));
                prev = Some((short, r.end));
                order.extend(r.map(|i| (i, short)));
                runs += 1;
            });
            assert_eq!(order, expected);
            let mut receipt = jf1_caps::Frame {
                quality: 2,
                library: 1,
                companion_sha: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                ..Default::default()
            };
            let mut got = Vec::new();
            let mut segments = Vec::new();
            receipt.encode(
                &tiles,
                page.as_ref().and_then(|p| p.flags_cpu(1, &tiles, 30)),
                visible,
                |short, r| {
                    segments.push((short, r.clone()));
                    got.extend(r.map(|i| (i, short)));
                },
            );
            assert_eq!(got, expected);
            assert_eq!(receipt.counts_valid(), mask & vis != 0);
            assert_eq!(receipt.visible_tiles, expected.len() as u64 / 6);
            assert_eq!(
                receipt.short_tiles,
                expected.iter().filter(|p| p.1).count() as u64 / 6
            );
            assert_eq!(receipt.visible_triangles, receipt.visible_tiles * 2);
            assert_eq!(receipt.short_triangles, receipt.short_tiles * 2);
            assert_eq!(receipt.runs, segments.len() as u64);
            assert_eq!(
                receipt.short_runs,
                segments.iter().filter(|p| p.0).count() as u64
            );
            assert_eq!(
                receipt.baseline_runs,
                (0..5)
                    .filter(|i| vis & (1 << i) != 0 && (i == &0 || vis & (1 << (i - 1)) == 0))
                    .count() as u64
            );
            receipt.quality = 1;
            receipt.library = 3;
            assert_eq!(receipt.counts_valid(), mask & vis != 0);
            receipt.quality = 2;
            assert_eq!(receipt.counts_valid(), mask & vis != 0);
            receipt.quality = 1;
            receipt.library = 1;
            assert!(!receipt.counts_valid());
            receipt.quality = 1;
            receipt.library = 4;
            assert!(!receipt.counts_valid());
        }
    }
    println!("PASS 256 integer tags, 8 noncanonical, edits, invalid evidence, odd UInt16, 1024 visibility x material masks, {runs} runs");
}

mod lab218 {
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

mod table {
pub const STATE:&str="CPU_F1_ONLY";
pub const A_SHA:[&str;6]=["37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd","20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9","390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d",if cfg!(drift) {"bad-A-SHA"} else {"ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877"},"89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896","231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6"];
pub static VARIANTS:&[(&str,u8,&str,&str)]=&[];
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


fn diag_init(_: &[String]) {}
pub(super) fn diag_clock() {}
pub(super) fn diag_lib(_:Lib,_:&str,_:&str,_:()) {}
fn summary()->String {String::new()}
fn mark(_: &str,_: &str) {}
fn freeze_content() {}
fn content()->&'static str {"cpu_frozen_content"}
}
mod route {
// CPU-only model. Public C03 stays A. There is no application-facing switch.
#[cfg(not(test))]
compile_error!("R8 does not install JF1-01");
use super::lab218 as lab;
use lab::{Lib, Pick};
use std::sync::{Mutex, OnceLock};

const ALL: [Lib; 6] = [
    Lib::Raster,
    Lib::Hardware,
    Lib::Daylight,
    Lib::ClearDusk,
    Lib::Nocturnal,
    Lib::Night,
];

fn lib_id(lib: Lib) -> u8 {
    match lib {
        Lib::Raster => 0,
        Lib::Hardware => 1,
        Lib::Daylight => 2,
        Lib::ClearDusk => 3,
        Lib::Nocturnal => 4,
        Lib::Night => 5,
    }
}

// Validate *before* entering the ordinary build closure or FROZEN. Even the
// never-taken (A-only) compile fallback is checked against a second source.
fn validate_a(lib: Lib, a: &'static str, p: Pick, note: &str) -> Result<Pick, String> {
    let expected = A_INPUT[lib_id(lib) as usize];
    if lab::arm() != lab::Arm::A
        || lab::requested() != "A"
        || a != expected.0
        || p.src != a
        || p.origin != "A"
        || p.sha != expected.1
        || p.note != note
    {
        return Err("A identity mismatch".into());
    }
    Ok(p)
}

fn checked_fallback(lib: Lib, a: &'static str) -> Result<Pick, String> {
    validate_a(lib, a, lab::fallback(lib, a), "compile")
}

fn ordinary(lib: Lib, a: &'static str) -> Result<Pick, String> {
    checked_fallback(lib, a)?;
    validate_a(lib, a, lab::pick(lib, a), "")
}

fn frozen_a(lib: Lib) -> bool {
    let id = lib_id(lib);
    let (src, sha) = A_INPUT[id as usize];
    lab::lib_origin(id) == "A"
        && lab::lib_sha(id) == sha
        && lab::lib_note(id).is_empty()
        && lab::actual_for(id) == "A"
        && ordinary(lib, src).is_ok()
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Pair {
    lib: Lib,
    origin: &'static str,
    full: &'static str,
    full_sha: &'static str,
    companion: &'static str,
    companion_sha: &'static str,
}

// Separate offline dimension. "F"/"FS" are PAIRS labels, never passed
// to the ordinary lab218::init or represented as a normal C03 library.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Mode {
    Off,
    Split,
    On,
}
impl Mode {
    fn label(self) -> Option<&'static str> {
        match self {
            Self::Off => None,
            Self::Split => Some("FS"),
            Self::On => Some("F"),
        }
    }
}

fn pair(lib: Lib, mode: Mode) -> Option<&'static Pair> {
    let label = mode.label()?;
    if !matches!(lib, Lib::Hardware | Lib::Daylight | Lib::ClearDusk) {
        return None;
    }
    let mut rows = PAIRS.iter().filter(|r| r.lib == lib && r.origin == label);
    let row = rows.next()?;
    let marker = if mode == Mode::Split {
        "// duo219 JF1-01 split"
    } else {
        "// duo219 JF1-01 on"
    };
    (rows.next().is_none()
        && row.full.lines().nth(2) == Some(marker)
        && row.companion.lines().nth(2) == Some(marker)
        && row.full_sha != row.companion_sha
        && row.full != row.companion
        && row.full_sha != A_INPUT[lib_id(lib) as usize].1)
        .then_some(row)
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Kind {
    Ordinary,
    Companion,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) struct Binding {
    pub library: u8,
    pub resource: (u64, u64),
    pub ordinary_sha: &'static str,
    pub origin: &'static str,
    pub full_sha: &'static str,
    pub companion_sha: &'static str,
}
impl Binding {
    fn from_row(p: &Pair, resource: Epoch) -> Self {
        let library = lib_id(p.lib);
        Self {
            library,
            resource,
            ordinary_sha: A_INPUT[library as usize].1,
            origin: p.origin,
            full_sha: p.full_sha,
            companion_sha: p.companion_sha,
        }
    }
}

// Only a verified A build lives for the process. A companion failure or a
// temporary loader error is never installed as a process-wide Result::Err.
struct Ordinary {
    mode: Mode,
    available: [bool; 6],
    scene_seal: OnceLock<String>,
}
static ORDINARY: OnceLock<Ordinary> = OnceLock::new();
static START: Mutex<()> = Mutex::new(());

type Epoch = (u64, u64); // immutable world and table versions, never A's count digest
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Programs {
    available: [bool; 6],
    resource: Epoch,
    companion_seal: [Option<Binding>; 3],
}
impl Programs {
    fn plain(a: &Ordinary, resource: Epoch) -> Self {
        Self {
            available: a.available,
            resource,
            companion_seal: [None; 3],
        }
    }
}

// One attempt per verified resource generation. A reservation exposes only A
// while the build runs. No callbacks or compilation under this state lock.
#[derive(Clone, Copy)]
struct Attempt {
    view: Programs,
    claimed: bool,
}
static ACTIVE: Mutex<Option<Attempt>> = Mutex::new(None);

fn healthy(a: &Ordinary) -> Result<(), String> {
    for (i, lib) in ALL.into_iter().enumerate() {
        if (a.available[i] && !frozen_a(lib))
            || (!a.available[i] && lab::actual_for(i as u8) != "-")
        {
            return Err("incompatible ordinary snapshot".into());
        }
    }
    if lab::actual() != "A" || !lab::partial().is_empty() {
        return Err("partial ordinary libraries".into());
    }
    if a.scene_seal.get().is_some_and(|s| s != &lab::seal()) {
        return Err("ordinary seal drift".into());
    }
    Ok(())
}

fn start(
    mode: Mode,
    build: &mut impl FnMut(Kind, Lib, &str) -> Result<(), String>,
) -> Result<&'static Ordinary, String> {
    if let Some(a) = ORDINARY.get() {
        healthy(a)?;
        return Ok(a);
    }
    let _start = START.try_lock().map_err(|_| "ordinary A not ready")?;
    if let Some(a) = ORDINARY.get() {
        healthy(a)?;
        return Ok(a);
    }
    for lib in ALL {
        ordinary(lib, A_INPUT[lib_id(lib) as usize].0)?;
    }
    let mut loaded = [false; 6];
    let mut load = |lib| {
        let id = lib_id(lib) as usize;
        let src = A_INPUT[id].0;
        let result = picked(lib, src, |s| build(Kind::Ordinary, lib, s));
        if result.is_ok() {
            if !frozen_a(lib) {
                return Err("invalid ordinary record".into());
            }
            loaded[id] = true;
        } else if !lab::lib_sha(id as u8).is_empty() {
            return Err("unexpected frozen winner".into());
        }
        result
    };
    load(Lib::Raster)?;
    load(Lib::Hardware)?;
    if load(Lib::Nocturnal).is_err() {
        let _ = load(Lib::Night);
    }
    if load(Lib::Daylight).is_ok() {
        let _ = load(Lib::ClearDusk);
    }
    let a = Ordinary {
        mode,
        available: loaded,
        scene_seal: OnceLock::new(),
    };
    healthy(&a)?;
    ORDINARY.set(a).map_err(|_| "ordinary collision")?;
    Ok(ORDINARY.get().unwrap())
}

fn boot(
    mode: Mode,
    scene: Option<&Publication>,
    build: impl FnMut(Kind, Lib, &str) -> Result<(), String>,
) -> Result<Programs, String> {
    prepare(mode, scene, pair, build)
}

fn prepare(
    mode: Mode,
    scene: Option<&Publication>,
    mut lookup: impl FnMut(Lib, Mode) -> Option<&'static Pair>,
    mut build: impl FnMut(Kind, Lib, &str) -> Result<(), String>,
) -> Result<Programs, String> {
    let a = start(mode, &mut build)?;
    let Some((scene, resource)) = scene.and_then(|s| s.epoch().map(|e| (s, e))) else {
        return Ok(Programs::plain(a, (0, 0)));
    };
    let plain = Programs::plain(a, resource);
    if lab::resources().is_empty() {
        return Ok(Programs::plain(a, (0, 0)));
    }
    let sealed = a.scene_seal.get_or_init(lab::seal);
    healthy(a)?;
    {
        let Ok(mut current) = ACTIVE.lock() else {
            return Ok(plain);
        };
        if let Some(x) = *current {
            if resource < x.view.resource {
                return Ok(plain);
            }
            if resource == x.view.resource {
                if mode != a.mode {
                    return Ok(plain);
                }
                if x.claimed {
                    return Ok(x.view);
                }
            }
        }
        // Invalidate older bindings even if this caller asked for the wrong
        // mode. A mismatch never claims the attempt for the configured mode.
        *current = Some(Attempt {
            view: plain,
            claimed: mode == a.mode,
        });
        if mode != a.mode || mode == Mode::Off {
            return Ok(plain);
        }
    }
    let still_ours = || {
        scene.epoch() == Some(resource)
            && ACTIVE
                .lock()
                .is_ok_and(|state| state.is_some_and(|x| x.claimed && x.view == plain))
    };
    let mut next = plain;
    for lib in [Lib::Hardware, Lib::Daylight, Lib::ClearDusk] {
        let id = lib_id(lib) as usize;
        if !a.available[id] {
            continue;
        }
        // Treat unavailable rows, wrong source/label and build errors alike.
        // A partly assembled set is never advertised to the consumer.
        let Some(row) = lookup(lib, mode).filter(|r| Some(*r) == pair(lib, mode)) else {
            healthy(a)?;
            return Ok(plain);
        };
        healthy(a)?;
        if !still_ours() {
            return Ok(plain);
        }
        let result = build(Kind::Companion, lib, row.companion);
        healthy(a)?;
        if result.is_err() || !still_ours() {
            return Ok(plain);
        }
        next.companion_seal[id - 1] = Some(Binding::from_row(row, resource));
    }
    healthy(a)?;
    if *sealed != lab::seal() {
        return Err("ordinary changed during companion build".into());
    }
    let Ok(mut current) = ACTIVE.lock() else {
        return Ok(plain);
    };
    let Some(x) = current.as_mut() else {
        return Ok(plain);
    };
    // A later generation may have finished during a callback. No late writes.
    if x.view != plain || !x.claimed || scene.epoch() != Some(resource) {
        return Ok(plain);
    }
    x.view = next;
    Ok(next)
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Pass {
    Main,
    Dry,
    Wet,
    Shadow,
}

#[derive(Clone, Copy)]
struct Request {
    view: Option<Programs>,
    selected: u8,
    quality: u8,
    main_day_or_dusk: bool,
    pass: Pass,
}
impl Request {
    fn allows(&self, lib: Lib) -> bool {
        self.pass == Pass::Main
            && self.selected == lib_id(lib)
            && self.main_day_or_dusk
            && matches!(
                (self.quality, lib),
                (1, Lib::Daylight | Lib::ClearDusk)
                    | (2, Lib::Hardware | Lib::Daylight | Lib::ClearDusk)
            )
    }

    fn binding(&self) -> Option<Binding> {
        let lib = *ALL.get(self.selected as usize)?;
        if !self.allows(lib) {
            return None;
        }
        let p = self.view?;
        let entry = p.companion_seal[self.selected as usize - 1]?;
        if entry.library != self.selected || entry.resource != p.resource || !bound(entry) {
            return None;
        }
        // A valid binding in the wrong view/slot is still a broken group.
        ACTIVE
            .lock()
            .ok()?
            .as_ref()
            .is_some_and(|x| x.view == p)
            .then_some(entry)
    }
}

pub(super) fn bound(b: Binding) -> bool {
    let Some(a) = ORDINARY.get() else {
        return false;
    };
    let Some(&lib) = ALL.get(b.library as usize) else {
        return false;
    };
    let Some(row) = pair(lib, a.mode) else {
        return false;
    };
    if healthy(a).is_err()
        || a.scene_seal.get().is_none()
        || !a.available[b.library as usize]
        || lab::lib_sha(b.library) != b.ordinary_sha
        || Binding::from_row(row, b.resource) != b
    {
        return false;
    }
    let Ok(current) = ACTIVE.lock() else {
        return false;
    };
    current.is_some_and(|c| {
        c.claimed
            && c.view.resource == b.resource
            && c.view.companion_seal[b.library as usize - 1] == Some(b)
    })
}

// Only a validated main-view request can issue a frame permit. A permit is
// insufficient on its own: stage, submit and completion recheck the snapshot.
pub(super) struct Permit {
    binding: Binding,
    quality: u8,
}
impl Permit {
    pub(super) fn binding(&self) -> Binding {
        self.binding
    }
    pub(super) fn quality(&self) -> u8 {
        self.quality
    }
}
impl Request {
    fn permit(&self) -> Option<Permit> {
        Some(Permit {
            binding: self.binding()?,
            quality: self.quality,
        })
    }
}

// Only a verified, available ordinary selection can back either draw plan.
// A missing companion is recoverable. Loss of ordinary trust is not.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(super) struct OrdinaryUse {
    resource: Epoch,
    library: u8,
    sha: &'static str,
    pass: Pass,
    quality: u8,
}
impl OrdinaryUse {
    pub(super) fn matches(&self, permit: &Permit) -> bool {
        self.pass == Pass::Main
            && self.quality == permit.quality
            && self.library == permit.binding.library
            && self.resource == permit.binding.resource
            && self.sha == permit.binding.ordinary_sha
    }

    pub(super) fn valid_for(&self, scene: &super::jf1_caps::Publication) -> bool {
        let Some(a) = ORDINARY.get() else {
            return false;
        };
        let id = self.library as usize;
        if a.available.get(id) != Some(&true)
            || self.sha != A_INPUT[id].1
            || a.scene_seal.get().is_none()
            || lab::resources().is_empty()
            || healthy(a).is_err()
        {
            return false;
        }
        ACTIVE.lock().is_ok_and(|state| {
            state.is_some_and(|x| x.view.resource == self.resource)
                && scene.epoch() == Some(self.resource)
        })
    }
}

#[must_use]
pub(super) enum Decision {
    Reject,
    A(super::jf1_caps::PlainPlan),
    Short(super::jf1_caps::Plan),
}

impl Request {
    fn route(
        &self,
        publication: Option<&std::sync::Arc<super::jf1_caps::Publication>>,
        command: Option<super::jf1_caps::Command>,
        visible: impl FnMut(super::jf1_caps::PageKey, &super::world::Tile) -> bool,
    ) -> Decision {
        let (Some(world), Some(token), Some(view), Some(a)) =
            (publication, command, self.view, ORDINARY.get())
        else {
            return Decision::Reject;
        };
        if view.available != a.available || a.available.get(self.selected as usize) != Some(&true) {
            return Decision::Reject;
        }
        let ordinary = OrdinaryUse {
            resource: view.resource,
            library: self.selected,
            sha: lab::lib_sha(self.selected),
            pass: self.pass,
            quality: self.quality,
        };
        world.choose(ordinary, self.permit(), token, visible)
    }
}

static A_INPUT:[(&str,&str);6]=[
(include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline/A1/apple.metal"#),"37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd"),
(include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline/A1/hardware.metal"#),"20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9"),
(include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline/A1/daylight.metal"#),"390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d"),
(include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline/A1/clear_dusk.metal"#),"ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877"),
(include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline/A1/nocturnal.metal"#),"89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896"),
(include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline/A1/night.metal"#),"231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6")];
static PAIRS:[Pair;6]=[
Pair{lib:Lib::ClearDusk,origin:"F",full:include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R8/F1/page/on/clear_dusk.metal"#),full_sha:"e6562bdd82d8e9647e90f1426d23105a2cb4481a89629636273ef6be546eb300",companion:include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R8/F1/page/companion/on/clear_dusk.metal"#),companion_sha:"8eed059114fc3ac57902aec2e214ce280101be37a07771db1a77a664d6f34e5f"},
Pair{lib:Lib::ClearDusk,origin:"FS",full:include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R8/F1/page/split/clear_dusk.metal"#),full_sha:"e1832fa49744ff6091b5a9a82df0033dd151ae4cfca83d7f668af63a803e4c86",companion:include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R8/F1/page/companion/split/clear_dusk.metal"#),companion_sha:"38b726771d8ce0ca27d9d14da574fd9889e99b8290d9abb032e155ecd7264e24"},
Pair{lib:Lib::Daylight,origin:"F",full:include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R8/F1/page/on/daylight.metal"#),full_sha:"f8c3a3e5d37ec8a549cda1668608f6ba4a1db6321fb74b91c8f2235c6a992e2d",companion:include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R8/F1/page/companion/on/daylight.metal"#),companion_sha:"ee0bfc24a89686425dea681e87bc48ffa6f13e1e13602002535ef0803d83afeb"},
Pair{lib:Lib::Daylight,origin:"FS",full:include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R8/F1/page/split/daylight.metal"#),full_sha:"4c24f49a5f0933e99b204d9665e4692d4c49e2e0b382651e97b2f6fe86c1988b",companion:include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R8/F1/page/companion/split/daylight.metal"#),companion_sha:"e48162c92ed42ac0523cf120d18854dc66f8c89b1cffefbf3a541d75f7467a30"},
Pair{lib:Lib::Hardware,origin:"F",full:include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R8/F1/page/on/hardware.metal"#),full_sha:"9abaf778155ce94c07f65b2bb096d5568c2b7117561fd16d4a72c30d65504683",companion:include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R8/F1/page/companion/on/hardware.metal"#),companion_sha:"ba86afd6dd87e9a377e683b94365643ba16553e314bde9edf33d7dbe8d73a3ea"},
Pair{lib:Lib::Hardware,origin:"FS",full:include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R8/F1/page/split/hardware.metal"#),full_sha:"68d11244ac55ca7574cf5c9d434ae67450e9355c34a3fa74d0c7e465af82665f",companion:include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R8/F1/page/companion/split/hardware.metal"#),companion_sha:"dc838ccf9f68834459359c852be97ae5066bb2ffa8d116f1be51b82d02b1cc51"}];
static TILES:&[(u8,u32,usize,u32,u32,bool)]=&[(1,0,0,0,36,true),(1,0,1,36,88473,false),(1,0,2,88473,165738,false),(1,0,3,165738,167112,true),(1,0,4,167112,181593,false),(1,0,5,181593,225957,false),(1,0,6,225957,230148,false),(1,0,7,230148,231690,true),(1,0,8,231690,235944,true),(1,0,9,235944,244416,true),(1,0,10,244416,249162,true),(1,0,11,249162,253410,true),(1,0,12,253410,255306,true),(1,0,13,255306,255492,true),(1,0,14,255492,278442,false),(1,0,15,278442,291258,false),(1,0,16,291258,296208,true),(1,0,17,296208,301152,false),(1,0,18,301152,316080,false),(1,0,19,316080,318234,true),(1,0,20,318234,331200,true),(1,0,21,331200,365976,true),(1,0,22,365976,423216,true),(1,0,23,423216,477336,true),(1,0,24,477336,491010,true),(1,0,25,491010,512484,true),(1,0,26,512484,512514,true),(1,0,27,512514,520206,true),(1,0,28,520206,549348,false),(1,0,29,549348,549966,true),(1,0,30,549966,559014,true),(1,0,31,559014,583632,true),(1,0,32,583632,586452,true),(1,0,33,586452,587082,true),(1,0,34,587082,588906,true),(1,0,35,588906,591006,true),(1,0,36,591006,593010,true),(1,0,37,593010,593496,true),(1,0,38,593496,594294,true),(2,1,0,0,9051,false),(2,1,1,9051,35595,false),(2,1,2,35595,115839,false),(2,1,3,115839,176472,false),(2,1,4,176472,176496,false),(2,1,5,176496,282378,false),(2,1,6,282378,407592,false),(2,1,7,407592,409626,false),(2,1,8,409626,410382,false),(2,1,9,410382,419466,true),(2,1,10,419466,449940,true),(2,1,11,449940,538230,true),(2,1,12,538230,605046,true),(2,1,13,605046,745224,true),(2,1,14,745224,913992,true),(2,1,15,913992,924744,true),(2,1,16,924744,967164,true),(2,1,17,967164,1079490,true),(2,1,18,1079490,1170918,true),(2,1,19,1170918,1316604,true),(2,1,20,1316604,1492548,true),(2,2,0,0,1092,true),(2,2,1,1092,2538,true),(2,2,2,2538,12582,true),(2,2,3,12582,20724,true),(2,2,4,20724,20748,true),(2,2,5,20748,31584,true),(2,2,6,31584,44313,true),(2,2,7,44313,48639,true),(2,2,8,48639,52464,true),(2,2,9,52464,53136,true),(2,2,10,53136,53904,true),(2,2,11,53904,55536,true),(2,2,12,55536,57168,true),(2,2,13,57168,58032,true),(2,2,14,58032,58242,true),(2,2,15,58242,58482,true),(2,2,16,58482,58992,true),(2,2,17,58992,59502,true),(2,2,18,59502,59772,true),(3,3,0,0,84,true),(3,3,1,84,28221,false),(3,3,2,28221,53934,false),(3,3,3,53934,76599,false),(3,3,4,76599,80457,false),(3,3,5,80457,80487,true),(3,3,6,80487,137334,false),(3,3,7,137334,150585,false),(3,3,8,150585,212031,false),(3,3,9,212031,213369,true),(3,3,10,213369,213399,true),(3,3,11,213399,240123,false),(3,3,12,240123,251973,true),(3,3,13,251973,270381,false),(3,3,14,270381,273075,true),(3,3,15,273075,345873,true),(3,3,16,345873,359445,true),(3,3,17,359445,372105,true),(3,3,18,372105,372507,true),(4,4,0,0,394743,false),(4,4,1,394743,449076,false),(4,4,2,449076,563559,false),(4,4,3,563559,625818,false),(4,4,4,625818,1151070,false),(4,4,5,1151070,1222914,false),(4,4,6,1222914,1367016,false),(4,4,7,1367016,1450494,false),(4,4,8,1450494,1482096,true),(4,4,9,1482096,1485006,true),(4,4,10,1485006,1495500,true),(4,4,11,1495500,1499892,true),(4,5,0,0,4506,true),(4,5,1,4506,9147,true),(4,5,2,9147,15342,true),(4,5,3,15342,306372,false),(4,5,4,306372,407037,false),(4,5,5,407037,411321,true),(4,5,6,411321,411327,true),(4,5,7,411327,412005,false),(4,5,8,412005,710340,false),(4,5,9,710340,723543,false),(4,5,10,723543,732054,false),(4,5,11,732054,734292,false),(4,5,12,734292,737244,false),(4,5,13,737244,737778,false),(4,5,14,737778,738498,true),(4,5,15,738498,740088,true),(4,5,16,740088,741828,true),(4,5,17,741828,983154,false),(4,5,18,983154,1112166,false),(4,5,19,1112166,1113456,true),(4,5,20,1113456,1345590,false),(4,5,21,1345590,1349226,true),(4,5,22,1349226,1350492,true),(4,5,23,1350492,1350612,true),(4,5,24,1350612,1350882,true),(4,5,25,1350882,1352190,true),(4,5,26,1352190,1395972,true),(4,5,27,1395972,1404336,true),(4,5,28,1404336,1404546,true),(4,5,29,1404546,1405914,true),(4,5,30,1405914,1464582,true),(4,5,31,1464582,1472556,true),(4,5,32,1472556,1483014,true),(4,5,33,1483014,1487238,true),(4,5,34,1487238,1493034,true),(4,5,35,1493034,1493970,true),(4,6,0,0,170763,false),(4,6,1,170763,379401,false),(4,6,2,379401,565695,false),(4,6,3,565695,638124,false),(4,6,4,638124,745392,false),(4,6,5,745392,908268,true),(4,6,6,908268,1106400,true),(4,6,7,1106400,1291764,true),(4,6,8,1291764,1359882,true),(4,6,9,1359882,1467156,true),(4,6,10,1467156,1478226,true),(4,6,11,1478226,1481136,true),(4,6,12,1481136,1487556,true),(4,6,13,1487556,1490646,true),(4,6,14,1490646,1497126,true),(4,7,0,0,27135,false),(4,7,1,27135,243168,false),(4,7,2,243168,408204,false),(4,7,3,408204,551160,false),(4,7,4,551160,741552,false),(4,7,5,741552,757068,false),(4,7,6,757068,782226,true),(4,7,7,782226,976128,true),(4,7,8,976128,1134714,true),(4,7,9,1134714,1270998,true),(4,7,10,1270998,1440648,true),(4,7,11,1440648,1456578,true),(4,7,12,1456578,1458768,true),(4,7,13,1458768,1470738,true),(4,7,14,1470738,1475658,true),(4,7,15,1475658,1486218,true),(4,7,16,1486218,1495908,true),(4,7,17,1495908,1497288,true),(4,8,0,0,28710,false),(4,8,1,28710,366003,false),(4,8,2,366003,456519,false),(4,8,3,456519,594282,false),(4,8,4,594282,691170,false),(4,8,5,691170,740079,false),(4,8,6,740079,759660,false),(4,8,7,759660,786456,true),(4,8,8,786456,1077654,true),(4,8,9,1077654,1157586,true),(4,8,10,1157586,1286736,true),(4,8,11,1286736,1369362,true),(4,8,12,1369362,1411368,true),(4,8,13,1411368,1427358,true),(4,8,14,1427358,1428708,true),(4,8,15,1428708,1470108,true),(4,8,16,1470108,1474278,true),(4,8,17,1474278,1480878,true),(4,8,18,1480878,1490358,true),(4,8,19,1490358,1497768,true),(4,9,0,0,3147,false),(4,9,1,3147,3579,true),(4,9,2,3579,4221,true),(4,9,3,4221,22629,false),(4,9,4,22629,62337,false),(4,9,5,62337,106824,false),(4,9,6,106824,107910,false),(4,9,7,107910,121830,false),(4,9,8,121830,146757,false),(4,9,9,146757,169824,false),(4,9,10,169824,176748,false),(4,9,11,176748,177822,false),(4,9,12,177822,213279,false),(4,9,13,213279,257298,false),(4,9,14,257298,264699,false),(4,9,15,264699,265659,true),(4,9,16,265659,265809,true),(4,9,17,265809,270033,true),(4,9,18,270033,271485,true),(4,9,19,271485,318333,false),(4,9,20,318333,318525,true),(4,9,21,318525,320733,true),(4,9,22,320733,336555,true),(4,9,23,336555,339375,true),(4,9,24,339375,341565,true),(4,9,25,341565,363291,true),(4,9,26,363291,393867,true),(4,9,27,393867,395595,true),(4,9,28,395595,395895,true),(4,9,29,395895,396903,true),(4,9,30,396903,398223,true),(4,9,31,398223,400257,true),(4,9,32,400257,412419,true),(4,9,33,412419,412479,true),(4,9,34,412479,413169,true),(4,9,35,413169,415179,true),(4,9,36,415179,417627,true),(4,9,37,417627,418617,true),(4,9,38,418617,420633,true),(4,9,39,420633,424053,true),(4,9,40,424053,428793,true),(4,9,41,428793,429333,true),(5,10,0,0,123,true),(5,10,1,123,42486,true),(5,10,2,42486,151911,false),(5,10,3,151911,160686,true),(5,10,4,160686,177015,false),(5,10,5,177015,191805,true),(5,10,6,191805,252297,false),(5,10,7,252297,272007,true),(5,10,8,272007,296379,true),(5,10,9,296379,341049,true),(5,10,10,341049,439527,true),(5,10,11,439527,445935,true),(5,10,12,445935,454611,true),(6,11,0,0,9846,false),(6,11,1,9846,19479,false),(6,11,2,19479,23319,false),(6,11,3,23319,296385,false),(6,11,4,296385,300369,true),(6,11,5,300369,387786,false),(6,11,6,387786,413448,true),(6,11,7,413448,435546,true),(6,11,8,435546,445680,true),(6,11,9,445680,1176318,true),(6,11,10,1176318,1190310,true),(6,11,11,1190310,1407162,true),(6,11,12,1407162,1409190,false),(6,11,13,1409190,1410870,false),(6,11,14,1410870,1412028,false),(6,11,15,1412028,1457625,false),(6,11,16,1457625,1465137,true),(6,11,17,1465137,1496943,false),(6,12,0,0,131052,false),(6,12,1,131052,200604,false),(6,12,2,200604,225948,false),(6,12,3,225948,284433,false),(6,12,4,284433,342423,false),(6,12,5,342423,391083,false),(6,12,6,391083,394035,false),(6,12,7,394035,735561,true),(6,12,8,735561,914715,true),(6,12,9,914715,972603,true),(6,12,10,972603,1121583,true),(6,12,11,1121583,1270965,true),(6,12,12,1270965,1386267,true),(6,12,13,1386267,1393347,true),(6,12,14,1393347,1426458,false),(6,12,15,1426458,1441680,false),(6,12,16,1441680,1447878,false),(6,12,17,1447878,1462842,false),(6,12,18,1462842,1483836,false),(6,12,19,1483836,1496463,false),(6,12,20,1496463,1497147,false),(6,13,0,0,30720,false),(6,13,1,30720,394944,false),(6,13,2,394944,472446,true),(6,13,3,472446,1387266,true),(6,13,4,1387266,1394511,false),(6,13,5,1394511,1497219,false),(6,14,0,0,429,false),(6,14,1,429,33036,false),(6,14,2,33036,33579,false),(6,14,3,33579,74550,false),(6,14,4,74550,358221,false),(6,14,5,358221,391992,false),(6,14,6,391992,395055,false),(6,14,7,395055,396309,true),(6,14,8,396309,476607,true),(6,14,9,476607,477831,true),(6,14,10,477831,582447,true),(6,14,11,582447,1284732,true),(6,14,12,1284732,1368045,true),(6,14,13,1368045,1376043,true),(6,14,14,1376043,1376145,true),(6,14,15,1376145,1384125,false),(6,14,16,1384125,1384203,true),(6,14,17,1384203,1395342,false),(6,14,18,1395342,1484256,false),(6,14,19,1484256,1495764,false),(6,14,20,1495764,1496796,false),(6,15,0,0,308031,false),(6,15,1,308031,367872,false),(6,15,2,367872,375810,false),(6,15,3,375810,1233786,true),(6,15,4,1233786,1379238,true),(6,15,5,1379238,1399056,true),(6,15,6,1399056,1473603,false),(6,15,7,1473603,1494102,false),(6,15,8,1494102,1497534,false),(6,16,0,0,281028,false),(6,16,1,281028,370320,false),(6,16,2,370320,1167138,true),(6,16,3,1167138,1411914,true),(6,16,4,1411914,1472970,false),(6,16,5,1472970,1498164,false),(6,17,0,0,1356,true),(6,17,1,1356,1770,true),(6,17,2,1770,2787,true),(6,17,3,2787,225813,false),(6,17,4,225813,411462,false),(6,17,5,411462,439779,true),(6,17,6,439779,637986,false),(6,17,7,637986,672207,true),(6,17,8,672207,673776,true),(6,17,9,673776,679017,true),(6,17,10,679017,684771,false),(6,17,11,684771,684879,true),(6,17,12,684879,685053,true),(6,17,13,685053,685557,true),(6,17,14,685557,985989,true),(6,17,15,985989,1027023,false),(6,17,16,1027023,1033899,true),(6,17,17,1033899,1299795,true),(6,17,18,1299795,1305735,true),(6,17,19,1305735,1306341,true),(6,17,20,1306341,1309209,true),(6,17,21,1309209,1347285,false),(6,17,22,1347285,1403187,true),(6,17,23,1403187,1404669,true),(6,17,24,1404669,1428057,false),(6,17,25,1428057,1428537,true),(7,18,0,0,1986,false),(7,18,1,1986,7968,false),(7,18,2,7968,13632,false),(7,18,3,13632,19959,false),(7,18,4,19959,21561,false),(7,18,5,21561,22125,true),(7,18,6,22125,24087,false),(7,18,7,24087,26547,false),(7,18,8,26547,417651,false),(7,18,9,417651,427869,false),(7,18,10,427869,427977,true),(7,18,11,427977,431262,true),(7,18,12,431262,436164,true),(7,18,13,436164,458322,true),(7,18,14,458322,483594,true),(7,18,15,483594,565920,false),(7,18,16,565920,573750,true),(7,18,17,573750,689892,false),(7,18,18,689892,701376,true),(7,18,19,701376,1265430,false),(7,18,20,1265430,1310634,false),(7,18,21,1310634,1312296,true),(7,18,22,1312296,1453986,false),(7,18,23,1453986,1459056,false),(7,18,24,1459056,1468164,false),(7,18,25,1468164,1479630,false),(7,18,26,1479630,1479996,true),(7,18,27,1479996,1487742,true),(7,18,28,1487742,1487976,false),(7,18,29,1487976,1488906,false),(7,18,30,1488906,1490634,false),(7,18,31,1490634,1492560,false),(7,19,0,0,19869,false),(7,19,1,19869,64548,false),(7,19,2,64548,125967,false),(7,19,3,125967,219141,false),(7,19,4,219141,507858,false),(7,19,5,507858,548604,false),(7,19,6,548604,640482,true),(7,19,7,640482,721698,true),(7,19,8,721698,826020,true),(7,19,9,826020,985716,true),(7,19,10,985716,1423590,false),(7,19,11,1423590,1485768,false),(7,19,12,1485768,1486326,true),(7,19,13,1486326,1489896,true),(7,20,0,0,23889,false),(7,20,1,23889,68445,false),(7,20,2,68445,185133,true),(7,20,3,185133,412869,true),(8,21,0,0,8514,false),(8,21,1,8514,68547,false),(8,21,2,68547,134862,false),(8,21,3,134862,134976,true),(8,21,4,134976,159312,false),(8,21,5,159312,174966,true),(8,21,6,174966,182763,false),(8,21,7,182763,182880,false),(8,21,8,182880,183969,false),(8,21,9,183969,188007,false),(8,21,10,188007,196365,false),(8,21,11,196365,203748,false),(8,21,12,203748,210768,false),(8,21,13,210768,246312,false),(8,21,14,246312,256029,false),(8,21,15,256029,260544,false),(8,21,16,260544,267369,false),(8,21,17,267369,269232,false),(8,21,18,269232,269973,false),(8,21,19,269973,271542,false),(8,21,20,271542,271968,false),(8,21,21,271968,273390,false),(8,21,22,273390,279864,false),(8,21,23,279864,311124,false),(8,21,24,311124,346848,false),(8,21,25,346848,347112,true),(8,21,26,347112,354690,true),(8,21,27,354690,354990,true),(8,21,28,354990,355560,true),(8,21,29,355560,355980,true),(8,21,30,355980,363870,false),(8,21,31,363870,393882,false),(8,21,32,393882,394746,true),(8,21,33,394746,394890,true),(8,21,34,394890,395226,true),(8,21,35,395226,395322,true),(8,21,36,395322,395610,true),(8,21,37,395610,396000,true),(8,21,38,396000,396480,true),(8,21,39,396480,400386,true),(8,21,40,400386,400686,true),(8,21,41,400686,401256,true),(8,21,42,401256,401676,true),(8,21,43,401676,401946,true)];
    fn picked<T>(
        lib: super::lab218::Lib,
        a: &'static str,
        mut build: impl FnMut(&str) -> Result<T, String>,
    ) -> Result<T, String> {
        use super::lab218 as lab;
        let clock = lab::diag_clock();
        let p = ordinary(lib, a)?;
        let (t, used) = match build(p.src) {
            Ok(t) => (t, p),
            Err(e) if p.origin != "A" => {
                eprintln!("Duo219 {lib:?} {} compile failed, using A: {e}", p.origin);
                lab::compile_error(lib, &e);
                let fallback = checked_fallback(lib, a)?;
                (build(fallback.src)?, fallback)
            }
            Err(e) => return Err(e),
        };
        // A different record froze first (another thread or an earlier
        // fallback): discard this build and compile the frozen source, so a
        // library never has two generations in one process (N01-R1-11).
        let t = if lab::freeze(lib, used) { t } else {
            let f = ordinary(lib, a)?;
            lab::diag_lib(lib, f.origin, "refrozen", clock);
            return build(f.src);
        };
        lab::diag_lib(lib, used.origin, used.note, clock);
        let winner = ordinary(lib, a)?;
        if (used.origin, used.sha, used.src, used.note) !=
           (winner.origin, winner.sha, winner.src, winner.note) {
            return Err("unexpected frozen ordinary owner".into());
        }
        Ok(t)
    }

// CPU-only. host_check.py injects the original 218 selector and C03 picked()
// function with its two source reads mediated by ordinary().
use super::jf1_caps::{Command, PageKey, Pending, Plan, Publication, Upload};
use super::world::Tile;
use std::sync::Arc;

#[derive(PartialEq, Clone, Copy, Debug)]
enum TimeOfDay {
    Day,
    Dusk,
    Night,
    Sunset,
}
impl TimeOfDay {
    fn sun(self) -> Vec3 {
        Vec3([0., 1., 0.])
    }
}
#[derive(PartialEq)]
struct Vec3([f32; 3]);
impl Vec3 {
    fn from_slice(v: &[f32]) -> Self {
        Self([v[0], v[1], v[2]])
    }
}
#[derive(Clone, Copy)]
struct View {
    quality: u8,
    map: bool,
    preview: bool,
    rays: bool,
}
#[derive(Clone, Copy, Default)]
struct Uniforms {
    origin: [f32; 4],
    sun: [f32; 4],
    optics: [f32; 4],
    canopy_origin: [f32; 4],
    climate: [f32; 4],
    atmosphere: [f32; 4],
}

fn use_daylight(time: TimeOfDay, v: &View, flight: bool, hw: bool, u: &Uniforms) -> bool {
    let gain = match time {
        TimeOfDay::Day => 1.,
        TimeOfDay::Dusk => 0.24,
        _ => return false,
    };
    flight && !v.map && !v.preview && v.rays && v.quality == 1 && hw
        && u.origin[3] == 0. && u.sun[3] == gain && u.sun[1] > 0.
        && u.optics[0] == 1. && u.canopy_origin[3] == 0.
        && Vec3::from_slice(&u.sun) == time.sun()
}

fn use_clear_dusk(daylight: bool, time: TimeOfDay, u: &Uniforms) -> bool {
    daylight && time == TimeOfDay::Dusk && u.climate[0] == 0. && u.atmosphere[0] == 0.
}

fn use_night_town(
    time: TimeOfDay,
    quality: u8,
    flight: bool,
    hardware: bool,
    frame: &Uniforms,
) -> bool {
    time == TimeOfDay::Night
        && quality == 1
        && flight
        && hardware
        && frame.sun[3] == 0.
        && Vec3::from_slice(&frame.sun) == time.sun()
        && frame.canopy_origin[3] == 0.
        && frame.optics[..2] == [1., 1.]
        && frame.origin[3] == 0.
}


struct Stats {
    library: u8,
}
struct Scene {
    view: Option<Programs>,
    rt: Option<(u8, ())>,
    raster: u8,
    daylight: Option<u8>,
    clear_dusk: Option<u8>,
    nocturnal: Option<u8>,
    experiment218: Stats,
}
impl Scene {
    fn select(
        &mut self,
        v: &View,
        time: TimeOfDay,
        map: bool,
        u: Uniforms,
        simulated_i2: bool,
        finite_vp: bool,
    ) -> Request {
        let hardware = self
            .rt
            .as_ref()
            .filter(|_| v.rays && v.quality != 0 && !v.preview);
        let pipes = hardware.map_or(&self.raster, |(p, _)| p);

        // This copy only asks the 218 predicate if period inputs are canonical.
        // Original v and actual 218 program selection are unmodified.
        let valid = use_daylight(
            time,
            &View { quality: 1, ..*v },
            !map,
            hardware.is_some(),
            &u,
        );
        let specialized = self.daylight.is_some() && use_daylight(time, v, !map, hardware.is_some(), &u);

        // A hypothetical wider selector, enabled only in the CPU fixture.
        let specialized =
            specialized || (simulated_i2 && v.quality == 2 && valid && self.daylight.is_some());
        let pipes = self.daylight.as_ref().filter(|_| specialized).unwrap_or(pipes);
        let clear = self.clear_dusk.is_some() && use_clear_dusk(specialized, time, &u);
        let pipes = self.clear_dusk.as_ref().filter(|_| clear).unwrap_or(pipes);

        let eligible_night = use_night_town(time, v.quality, !map && !v.map, hardware.is_some(), &u);
        #[cfg(any(target_os = "ios", test))]
        let pipes = self.nocturnal.as_ref().filter(|_| eligible_night).unwrap_or(pipes);

        self.experiment218.library = if self.rt.as_ref().is_some_and(|(p,_)|std::ptr::eq(p,pipes)) {1}
            else if self.daylight.as_ref().is_some_and(|p|std::ptr::eq(p,pipes)) {2}
            else if self.clear_dusk.as_ref().is_some_and(|p|std::ptr::eq(p,pipes)) {3} else {0};
        #[cfg(any(target_os = "ios", test))]
        if self.nocturnal.as_ref().is_some_and(|p|std::ptr::eq(p,pipes)) { self.experiment218.library=4; }

        assert_eq!(*pipes, self.experiment218.library);
        Request {
            view: self.view,
            selected: self.experiment218.library,
            quality: v.quality,
            main_day_or_dusk: valid
                && finite_vp
                && [
                    u.origin,
                    u.sun,
                    u.optics,
                    u.canopy_origin,
                    u.climate,
                    u.atmosphere,
                ]
                .iter()
                .flatten()
                .all(|v| v.is_finite()),
            pass: Pass::Main,
        }
    }
}

fn matrix() {
    use TimeOfDay::*;
    let mut count = 0;
    let mut hits = [[0usize; 6]; 4];
    for mask in 0..8192usize {
        let bit = |k: usize| mask & (1 << k) != 0;
        let mut scene = Scene {
            view: None,
            rt: (!bit(4)).then_some((1, ())),
            raster: 0,
            daylight: (!bit(5)).then_some(2),
            clear_dusk: (!bit(6)).then_some(3),
            nocturnal: (!bit(12)).then_some(4),
            experiment218: Stats { library: 0 },
        };
        for quality in 0..=3 {
            for time in [Day, Dusk, Night, Sunset] {
                let v = View {
                    quality,
                    map: bit(0),
                    preview: bit(1),
                    rays: !bit(2),
                };
                let mut u = Uniforms {
                    sun: [
                        0.,
                        1.,
                        0.,
                        match time {
                            Day => 1.,
                            Dusk => 0.24,
                            _ => 0.,
                        },
                    ],
                    optics: [1., 1., 0., 0.],
                    ..Uniforms::default()
                };
                if bit(7) {
                    u.origin[3] = 1.;
                }
                if bit(8) {
                    u.climate[0] = 1.;
                }
                if bit(9) {
                    u.canopy_origin[3] = 1.;
                }
                if bit(11) {
                    u.atmosphere[0] = 16000.;
                }
                let i2 = bit(10);
                let r = scene.select(&v, time, bit(3), u, i2, true);
                let valid = mask & 31 == 0 && matches!(time, Day | Dusk) && !bit(7) && !bit(9);
                let expected = if !valid || !matches!(quality, 1 | 2) {
                    0
                } else if bit(5) || (quality == 2 && !i2) {
                    if quality == 2 {
                        1
                    } else {
                        0
                    }
                } else if time == Dusk && !bit(8) && !bit(6) && !bit(11) {
                    3
                } else {
                    2
                };
                for lib in ALL {
                    let allow = r.allows(lib);
                    assert_eq!(
                        allow,
                        expected != 0 && lib_id(lib) == expected,
                        "{mask} {quality} {time:?}"
                    );
                    if allow {
                        hits[quality as usize][expected as usize] += 1;
                        assert!(!scene.select(&v, time, bit(3), u, i2, false).allows(lib));
                        for bad in 0..7 {
                            let mut x = u;
                            match bad {
                                0 => x.sun[0] = 1.,
                                1 => x.sun[3] = f32::NAN,
                                2 => x.sun[1] = -1.,
                                3 => x.optics[0] = 0.,
                                4 => x.origin[3] = f32::INFINITY,
                                5 => x.atmosphere[0] = f32::NAN,
                                _ => x.climate[0] = f32::INFINITY,
                            }
                            let invalid = scene.select(&v, time, bit(3), x, i2, true);
                            assert!(ALL.into_iter().all(|other| !invalid.allows(other)));
                        }
                    }
                    count += 1;
                }
            }
        }
    }
    assert_eq!(hits[1][1], 0);
    assert!(hits[1][2..=3].iter().chain(&hits[2][1..=3]).all(|n| *n > 0));
    println!("CPU gates {count}, synthetic accepted counts by actual library {hits:?}");
}

fn inventory() -> Vec<PageKey> {
    TILES
        .iter()
        .filter(|&&(_, _, i, _, _, _)| i == 0)
        .map(|&(district, slot, _, _, _, _)| PageKey {
            district,
            slot,
            upload: 1000 + slot as u64,
        })
        .collect()
}

fn city(ids: &[PageKey], zero: Option<u32>) -> Vec<Upload> {
    ids.iter()
        .map(|&id| {
            let mut tiles = Vec::new();
            let mut flags = Vec::new();
            let mut start = 0;
            for &(d, s, i, a, b, ok) in TILES {
                if (d, s) == (id.district, id.slot) {
                    assert_eq!(start, a);
                    assert_eq!(tiles.len(), i);
                    assert!(b > a && (b - a) % 3 == 0);
                    tiles.push(Tile { id: i, far: a..b });
                    flags.push(ok && zero != Some(s));
                    start = b;
                }
            }
            Upload::fixture(7, 23, id, tiles, flags)
        })
        .collect()
}

fn publish(zero: Option<u32>) -> Arc<Publication> {
    let ids = inventory();
    Publication::publish(7, 23, [7; 14], true, &ids, city(&ids, zero)).unwrap()
}

fn plan(p: &Arc<Publication>, r: Request) -> Plan {
    p.stage(
        r.permit().unwrap(),
        Command::register(true).unwrap(),
        |_, _| true,
    )
    .unwrap()
}

// Independent of the frozen flag replay. Small 22-page meshes exercise
// Page::build, including a real all-false proof after a material edit.
// Two synthetic triangles per tile. No claim about full-scene geometry.
fn material_edit(r: Request) {
    use super::jf1_caps::{Frame, Page};
    let mut prior: Option<(Arc<Publication>, Option<Pending>, super::jf1_caps::Key)> = None;
    for (world, glass) in [(8u64, false), (9, true), (10, false)] {
        let mut ids = inventory();
        let mut uploads = Vec::new();
        for id in &mut ids {
            id.upload = super::jf1_caps::generation();
            let mut tiles = Vec::new();
            let mut vertices = Vec::new();
            for &(d, s, i, _, _, _) in TILES {
                if (d, s) != (id.district, id.slot) {
                    continue;
                }
                let lo = vertices.len() as u32;
                tiles.push(Tile {
                    id: i,
                    far: lo..lo + 6,
                });
                let k = if glass && id.slot == 0 { 37. } else { 33. };
                vertices.extend([super::vertex(k); 6]);
            }
            let count = vertices.len() as u32;
            let ix: Vec<u32> = (0..count).collect();
            let table = Page::build(id.upload, &vertices, &ix, &tiles).unwrap();
            let flags = table.flags_cpu(id.upload, &tiles, count).unwrap();
            assert!(flags.iter().all(|&f| f == (!glass || id.slot != 0)));
            for visible in [false, true] {
                let mut a = Frame::default();
                a.encode(&tiles, None, |_| visible, |short, _| assert!(!short));
                assert_eq!(
                    (a.hidden_pages, a.zero_capability_pages, a.no_table),
                    (u64::from(!visible), 0, u64::from(visible))
                );
                assert!(!a.counts_valid());
            }
            uploads.push(Upload {
                world,
                table_generation: world + 21,
                key: *id,
                table: Some(table),
                tiles,
                count,
            });
        }
        let p = Publication::publish(world, world + 21, [world; 14], true, &ids, uploads).unwrap();
        if let Some((old, mut late, k)) = prior.take() {
            old.revoke();
            assert!(Pending::complete(&mut late, k.command, true, Some((k, &p))).is_none());
        }
        let reloaded = boot(Mode::On, Some(&p), |kind, _, _| {
            assert_eq!(kind, Kind::Companion);
            Ok(())
        })
        .unwrap();
        assert!(r.permit().is_none());
        let r = Request {
            view: Some(reloaded),
            ..r
        };
        let staged = plan(&p, r);
        let k = staged.key();
        let mut receipt = Pending::submit(staged, k, &p);
        let f = Pending::complete(&mut receipt, k.command, true, Some((k, &p))).unwrap();
        assert_eq!(
            (f.pages, f.visible_tiles, f.visible_triangles, f.no_table),
            (22, 455, 910, 0)
        );
        assert_eq!(
            (f.short_tiles, f.zero_capability_pages),
            if glass { (416, 1) } else { (455, 0) }
        );
        let delayed = plan(&p, r);
        let delayed_key = delayed.key();
        let mut pending = Pending::submit(delayed, delayed_key, &p);
        assert!(pending.is_some());
        if world < 10 {
            prior = Some((p, pending, delayed_key));
        } else {
            assert!(Pending::complete(
                &mut pending,
                delayed_key.command,
                false,
                Some((delayed_key, &p))
            )
            .is_none());
        }
    }
    println!("PASS synthetic meshes 22 pages x 3 generations, 33 -> 37 -> 33, 455 -> 416 -> 455 short tiles, stale receipts rejected");
}

fn multi_page(r: Request) {
    let ids = inventory();
    assert_eq!(ids.len(), 22);
    assert!(Command::register(false).is_none());
    for i in 0..ids.len() {
        for attack in 0..9 {
            let mut data = city(&ids, None);
            match attack {
                0 => {
                    data.remove(i);
                }
                1 => data[i].table = None,
                2 => data[i].key.upload += 1,
                3 => data[i].world -= 1,
                4 => data[i].table_generation -= 1,
                5 => data[i].count += 3,
                6 => data[i].tiles[0].id += 1,
                7 => data.swap(i, (i + 1) % ids.len()),
                _ => data[i].table = city(&ids, None).remove((i + 1) % ids.len()).table,
            }
            assert!(Publication::publish(7, 23, [7; 14], true, &ids, data).is_none());
        }
    }
    for i in 0..14 {
        let mut e = [7; 14];
        e[i] = 6;
        assert!(Publication::publish(7, 23, e, true, &ids, city(&ids, None)).is_none());
    }
    for ill in 0..6 {
        let mut x = inventory();
        let mut data = city(&x, None);
        match ill {
            0 => {
                x[1].upload = x[0].upload;
                data = city(&x, None);
            }
            1 => {
                x[0].upload = 0;
                data = city(&x, None);
            }
            2 => {
                x[0] = x[1];
                data = city(&x, None);
            }
            3 => {
                data.push(city(&x, None).remove(0));
            }
            4 => {
                data.truncate(1);
            }
            _ => (),
        }
        assert!(Publication::publish(7, 23, [7; 14], ill != 5, &x, data).is_none());
    }
    // Exact ordered ranges from all 22 pages, without allocating millions
    // of actual vertices. Check every Tile against the emitted run list.
    let p = publish(None);
    assert!(matches!(
        r.route(None, Command::register(true), |_, _| true),
        Decision::Reject
    ));
    assert!(matches!(
        r.route(Some(&p), Command::register(false), |_, _| true),
        Decision::Reject
    ));
    for pass in [Pass::Dry, Pass::Wet, Pass::Shadow] {
        let other = Request { pass, ..r };
        assert!(matches!(
            other.route(Some(&p), Command::register(true), |_, _| panic!(
                "ineligible pass"
            )),
            Decision::A(_)
        ));
    }
    assert!(matches!(
        r.route(Some(&p), Command::register(true), |_, _| false),
        Decision::A(_)
    ));
    let revoked = publish(None);
    assert!(matches!(
        r.route(Some(&revoked), Command::register(true), |_, _| {
            revoked.revoke();
            true
        }),
        Decision::Reject
    ));
    let Decision::Short(valid) = r.route(Some(&p), Command::register(true), |_, _| true) else {
        panic!("expected short plan");
    };
    let mut it = valid.draws().iter();
    let mut current = None;
    for &(d, s, _, lo, hi, eligible) in TILES {
        if current.is_none() {
            current = it.next();
            assert_eq!(current.unwrap().2.start, lo);
        }
        let (id, short, range) = current.unwrap();
        assert_eq!((id.district, id.slot, *short), (d, s, eligible));
        assert!(range.end >= hi);
        if range.end == hi {
            current = None;
        }
    }
    assert!(it.next().is_none() && current.is_none());
    let key = valid.key();
    let mut ticket = Pending::submit(valid, key, &p);
    let f = Pending::complete(&mut ticket, key.command, true, Some((key, &p))).unwrap();
    assert_eq!(
        (f.pages, f.hidden_pages, f.zero_capability_pages, f.no_table),
        (22, 0, 0, 0)
    );
    assert_eq!(
        (
            f.visible_tiles,
            f.short_tiles,
            f.visible_triangles,
            f.short_triangles
        ),
        (455, 259, 8366240, 4021377)
    );
    assert!(Pending::complete(&mut ticket, key.command, true, Some((key, &p))).is_none());
    println!("22-page CPU all-visible model: {} tiles, {} short, {} runs, {} ordinary runs before splitting",
             f.visible_tiles,f.short_tiles,f.runs,f.baseline_runs);
    let mixed = publish(Some(0));
    for hide in [false, true] {
        let x = mixed
            .stage(
                r.permit().unwrap(),
                Command::register(true).unwrap(),
                |id, _| !hide || id.slot != 0,
            )
            .unwrap();
        assert!(x
            .draws()
            .iter()
            .all(|(id, short, _)| id.slot != 0 || !short));
        let k = x.key();
        let mut slot = Pending::submit(x, k, &mixed);
        let f = Pending::complete(&mut slot, k.command, true, Some((k, &mixed))).unwrap();
        assert_eq!(
            (f.pages, f.hidden_pages, f.zero_capability_pages, f.no_table),
            (22, u64::from(hide), 1, 0)
        );
        assert_eq!(f.visible_tiles, if hide { 416 } else { 455 });
    }
    assert!(mixed
        .stage(
            r.permit().unwrap(),
            Command::register(true).unwrap(),
            |_, _| false
        )
        .is_none());
    assert!(mixed
        .stage(
            r.permit().unwrap(),
            Command::register(true).unwrap(),
            |id, _| id.slot == 0
        )
        .is_none());
    // All credentials below look well formed. Binding to the actual ordinary
    // record, chosen companion and sealed full-source row must still reject them.
    for attack in 0..13 {
        let x = plan(&p, r);
        let mut k = x.key();
        let foreign = pair(Lib::Hardware, Mode::Split).unwrap();
        match attack {
            0 => k.binding.full_sha = foreign.full_sha,
            1 => k.binding.companion_sha = foreign.companion_sha,
            2 => k.binding.ordinary_sha = foreign.full_sha,
            3 => k.binding.origin = "other",
            4 => k.binding.library = 4,
            5 => k.quality = 0,
            6 => k.command = Command::register(true).unwrap().id(),
            7 => k.table += 1,
            8 => k.world += 1,
            9 => k.serial += 1,
            10 => k.binding = Binding::from_row(foreign, k.binding.resource),
            11 => k.binding.resource.0 += 1,
            _ => k.binding.resource.1 += 1,
        }
        if attack < 5 || attack >= 10 {
            assert!(!bound(k.binding));
        }
        assert!(Pending::submit(x, k, &p).is_none());
    }
    let x = plan(&p, r);
    let k = x.key();
    assert!(Pending::submit(x, k, &mixed).is_none());
    for failure in 0..7 {
        let current = publish(None);
        let plan = plan(&current, r);
        let original = plan.key();
        let mut k = original;
        if failure == 0 {
            current.revoke();
        }
        let mut ticket = Pending::submit(plan, k, &current);
        assert_eq!(ticket.is_none(), failure == 0);
        if failure == 1 {
            current.revoke();
        }
        if failure == 2 {
            k.command = Command::register(true).unwrap().id();
        }
        if failure == 3 {
            k.binding.companion_sha = "wrong";
        }
        let now = if failure == 4 { &mixed } else { &current };
        let got = Pending::complete(&mut ticket, k.command, failure != 5, Some((k, now)));
        assert_eq!(got.is_some(), failure == 6);
        assert_eq!(ticket.is_some(), failure == 2);
        if failure == 2 {
            assert!(Pending::complete(
                &mut ticket,
                original.command,
                true,
                Some((original, &current))
            )
            .is_some());
        }
        assert!(Pending::complete(
            &mut ticket,
            original.command,
            true,
            Some((original, &current))
        )
        .is_none());
    }
    let old = publish(None);
    let new = publish(None);
    let a = plan(&old, r);
    let b = plan(&new, r);
    let (ka, kb) = (a.key(), b.key());
    let mut ta = Pending::submit(a, ka, &old);
    let mut tb = Pending::submit(b, kb, &new);
    let held = Arc::downgrade(&old);
    old.revoke();
    drop(old);
    assert!(held.upgrade().is_some());
    assert!(Pending::complete(&mut tb, kb.command, true, Some((kb, &new))).is_some());
    assert!(Pending::complete(&mut ta, ka.command, true, Some((ka, &new))).is_none());
    assert!(held.upgrade().is_none());
    material_edit(r);
    println!("PASS 22 x 9 page faults, 14 dependency epochs, zero and hidden pages, 13 bad credentials, revocation and out-of-order completion");
}

fn frame_switches(programs: &Programs, case: usize) {
    let mut scene = Scene {
        view: Some(*programs),
        rt: Some((1, ())),
        raster: 0,
        daylight: programs.available[2].then_some(2),
        clear_dusk: programs.available[3].then_some(3),
        nocturnal: programs.available[4].then_some(4),
        experiment218: Stats { library: 0 },
    };
    let mut view = View {
        quality: 1,
        map: false,
        preview: true,
        rays: true,
    };
    let mut u = Uniforms {
        sun: [0., 1., 0., 1.],
        optics: [1., 1., 0., 0.],
        ..Uniforms::default()
    };
    let before = lab::seal();
    let distinct = programs.companion_seal;
    assert!(scene
        .select(&view, TimeOfDay::Day, true, u, false, true)
        .permit()
        .is_none());
    view.preview = false;
    for (time, q, i2, haze) in [
        (TimeOfDay::Day, 1, false, false),
        (TimeOfDay::Dusk, 1, false, false),
        (TimeOfDay::Dusk, 1, false, true),
        (TimeOfDay::Night, 1, false, false),
        (TimeOfDay::Day, 2, false, false),
        (TimeOfDay::Day, 2, true, false),
        (TimeOfDay::Dusk, 2, true, false),
        (TimeOfDay::Day, 1, false, false),
    ] {
        view.quality = q;
        u.sun[3] = match time {
            TimeOfDay::Day => 1.,
            TimeOfDay::Dusk => 0.24,
            _ => 0.,
        };
        u.atmosphere[0] = if haze { 16000. } else { 0. };
        let main = scene.select(&view, time, false, u, i2, true);
        if time == TimeOfDay::Night {
            assert_eq!(main.selected, if programs.available[4] { 4 } else { 1 });
        }
        let mut rev = u;
        rev.origin[3] = 1.;
        // Real sequence uses the same chosen pipes and rev before main.
        for pass in [Pass::Dry, Pass::Wet, Pass::Shadow] {
            assert!(Request { pass, ..main }.permit().is_none());
        }
        assert!(scene
            .select(&view, time, false, rev, i2, true)
            .permit()
            .is_none());
        let permit = main.permit();
        let should = matches!(time, TimeOfDay::Day | TimeOfDay::Dusk)
            && matches!((q, main.selected), (1, 2 | 3) | (2, 1..=3))
            && distinct[main.selected as usize - 1].is_some();
        assert_eq!(permit.is_some(), should);
        if let Some(t) = permit {
            let p = publish(None);
            let x = p
                .stage(t, Command::register(true).unwrap(), |_, _| true)
                .unwrap();
            let k = x.key();
            let mut pending = Pending::submit(x, k, &p);
            assert!(Pending::complete(&mut pending, k.command, true, Some((k, &p))).is_some());
        }
        assert_eq!(lab::actual(), "A");
        assert_eq!(lab::partial(), "");
        assert_eq!(lab::seal(), before);
        assert_eq!(programs.companion_seal, distinct);
    }
    if case == 0 {
        multi_page(scene.select(&view, TimeOfDay::Day, false, u, false, true));
    }
}

pub(super) fn exercise(case: usize) {
    if case == 0 {
        matrix();
    }
    let mode = match case {
        1 => Mode::Split,
        2 => Mode::Off,
        _ => Mode::On,
    };
    lab::init(
        &[
            "--experiment219".into(),
            if case == 12 { "F" } else { "A" }.into(),
        ],
        true,
    );
    if case == 12 {
        // Reproduce R4's mixed-origin metadata bug only in this throw-away
        // process. The new boot must reject the ordinary variant request.
        assert!(boot(mode, None, |_, _, _| panic!("no build")).is_err());
        let d = pair(Lib::Daylight, Mode::On).unwrap();
        assert!(lab::freeze(
            Lib::Daylight,
            Pick {
                src: d.full,
                origin: "F",
                sha: d.full_sha,
                note: ""
            }
        ));
        assert!(lab::freeze(
            Lib::Nocturnal,
            Pick {
                src: A_INPUT[4].0,
                origin: "A",
                sha: A_INPUT[4].1,
                note: "missing"
            }
        ));
        assert_eq!(lab::actual(), "F*");
        assert_eq!(lab::partial(), "missing");
        println!(
            "case 12 historical negative only: mixed origins -> F* / missing; new boot rejected"
        );
        return;
    }
    if case == 13 {
        assert!(lab::freeze(
            Lib::Hardware,
            Pick {
                src: "bad",
                origin: "A",
                sha: A_INPUT[1].1,
                note: ""
            }
        ));
    }
    let mut events = Vec::new();
    let result = boot(mode, None, |kind, lib, src| {
        events.push((kind, lib));
        let id = lib_id(lib) as usize;
        if kind == Kind::Ordinary {
            assert_eq!(src, A_INPUT[id].0);
            if case == 10 && id == 1 {
                assert!(lab::freeze(
                    lib,
                    Pick {
                        src: "bad",
                        origin: "F",
                        sha: "bad",
                        note: ""
                    }
                ));
            }
            if case == 11 && id == 1 {
                assert!(lab::freeze(
                    lib,
                    Pick {
                        src: "bad",
                        origin: "A",
                        sha: A_INPUT[id].1,
                        note: ""
                    }
                ));
            }
            if matches!(
                (case, id),
                (3 | 37, 4) | (4, 4 | 5) | (5, 2) | (6, 3) | (9, 1)
            ) {
                return Err("CPU ordinary refusal".into());
            }
        } else {
            panic!("companion built before resources");
        }
        Ok(())
    });
    if matches!(case, 9..=11 | 13 | 14) {
        assert!(result.is_err());
        if case == 14 {
            assert!(checked_fallback(Lib::ClearDusk, A_INPUT[3].0).is_err());
            assert!(events.is_empty() && ALL.iter().all(|&l| lab::lib_sha(lib_id(l)).is_empty()));
        }
        if case == 13 {
            assert!(events.is_empty());
        }
        println!(
            "case {case} refused safely, build attempts {}",
            events.len()
        );
        return;
    }

    let ordinary = result.unwrap();
    let city = publish(None);
    assert_eq!(ordinary.companion_seal, [None; 3]);
    assert_eq!(
        boot(mode, Some(&city), never).unwrap().companion_seal,
        [None; 3]
    );
    let pre = lab::seal();
    lab::freeze_resources([22, 455, 259, 8366240, 4021377]);
    let before = lab::seal();
    assert_ne!(pre, before);
    let mismatched = if mode == Mode::Off {
        Mode::On
    } else {
        Mode::Off
    };
    let wrong = boot(mismatched, Some(&city), never).unwrap();
    assert_plain(wrong, &city);
    if case >= 24 {
        closing_cases(case, city, wrong, ordinary);
        return;
    }
    if case >= 15 {
        generation_cases(case, &city, before);
        return;
    }
    let p = boot(mode, Some(&city), |kind, lib, src| {
        assert_eq!(kind, Kind::Companion);
        events.push((kind, lib));
        let row = pair(lib, mode).unwrap();
        assert_eq!(src, row.companion);
        assert_ne!(src, row.full);
        assert_eq!(src.matches("fragment ").count(), 1);
        if (case == 7 && lib == Lib::Daylight) || case == 8 {
            return Err("CPU companion refusal".into());
        }
        Ok(())
    })
    .unwrap();
    assert_eq!(lab::actual(), "A");
    assert_eq!(lab::partial(), "");
    for (i, lib) in ALL.into_iter().enumerate() {
        assert_eq!(lib_id(lib) as usize, i);
        assert_eq!(
            lab::actual_for(i as u8),
            if p.available[i] { "A" } else { "-" }
        );
        if (1..=3).contains(&i) {
            assert_eq!(
                p.companion_seal[i - 1].is_some(),
                p.available[i] && mode != Mode::Off && !matches!(case, 7 | 8)
            );
        }
    }
    match case {
        3 => assert!(!p.available[4] && p.available[5]),
        4 => assert!(!p.available[4] && !p.available[5]),
        5 => assert!(!p.available[2] && !p.available[3]),
        6 => assert!(p.available[2] && !p.available[3]),
        7 | 8 => assert_plain(p, &city),
        _ => (),
    }
    assert_eq!(boot(mode, Some(&city), never).unwrap(), p);
    let other = boot(mismatched, Some(&city), never).unwrap();
    assert_plain(other, &city);
    assert_eq!(boot(mode, Some(&city), never).unwrap(), p);
    frame_switches(&p, case);
    assert_eq!(lab::seal(), before);
    let loaded: Vec<u8> = p
        .companion_seal
        .iter()
        .flatten()
        .map(|b| b.library)
        .collect();
    println!("case {case} mode {mode:?} actual A partial empty ordinary_seal {before} companion_ids {loaded:?}");
}

fn never(_: Kind, _: Lib, _: &str) -> Result<(), String> {
    panic!("unexpected rebuild")
}
fn side_only(kind: Kind, _: Lib, _: &str) -> Result<(), String> {
    assert_eq!(kind, Kind::Companion);
    Ok(())
}
fn request(p: Programs) -> Request {
    Request {
        view: Some(p),
        selected: 2,
        quality: 1,
        main_day_or_dusk: true,
        pass: Pass::Main,
    }
}
fn plain_request(p: Programs) -> Request {
    if p.available[2] {
        request(p)
    } else {
        Request {
            selected: 1,
            quality: 2,
            ..request(p)
        }
    }
}
fn plain_plan(r: Request, scene: &Arc<Publication>) -> super::jf1_caps::PlainPlan {
    let Decision::A(plan) = r.route(Some(scene), Command::register(true), |_, _| {
        panic!("unexpected short path")
    }) else {
        panic!("expected verified A plan");
    };
    plan
}
fn rejected(r: Request, scene: &Arc<Publication>) {
    assert!(matches!(
        r.route(Some(scene), Command::register(true), |_, _| panic!(
            "rejected input must not stage"
        )),
        Decision::Reject
    ));
}
fn assert_plain(p: Programs, scene: &Arc<Publication>) {
    assert_eq!(p.companion_seal, [None; 3]);
    assert_eq!(lab::actual(), "A");
    assert_eq!(lab::partial(), "");
    assert!(p.available[0] && p.available[1]);
    let r = plain_request(p);
    assert!(r.permit().is_none());
    let plan = plain_plan(r, scene);
    let key = plan.key();
    let mut pending = plan.submit(key, scene);
    assert!(Pending::complete_plain(
        &mut pending,
        key.command,
        true,
        Some((key, scene))
    ));
    assert!(pending.is_none());
}
fn inert(p: Programs, scene: &Arc<Publication>) {
    assert_eq!(p.companion_seal, [None; 3]);
    rejected(plain_request(p), scene);
}
fn next_epoch(world: u64, table: u64) -> Arc<Publication> {
    let ids = inventory();
    let mut uploads = city(&ids, None);
    for page in &mut uploads {
        page.world = world;
        page.table_generation = table;
    }
    Publication::publish(world, table, [world; 14], true, &ids, uploads).unwrap()
}
fn generation_cases(case: usize, old: &Arc<Publication>, before: String) {
    let newer = next_epoch(7, 24);
    let newest = next_epoch(8, 25);
    let mut calls = 0;
    let trial = prepare(
        Mode::On,
        Some(old),
        |lib, m| match (case, lib) {
            (15, _) | (16, Lib::Daylight) => None,
            (17, Lib::Daylight) => pair(lib, Mode::Split),
            (18, Lib::ClearDusk) => pair(Lib::Hardware, m),
            _ => pair(lib, m),
        },
        |kind, lib, src| {
            assert_eq!(kind, Kind::Companion);
            assert_eq!(src, pair(lib, Mode::On).unwrap().companion);
            calls += 1;
            match (case, calls) {
                (19, 3) => return Err("last slot failed".into()),
                (20, 1) => old.revoke(),
                (21, 1) => {
                    // A reservation is ordinary-only, and a later completion wins.
                    assert_plain(boot(Mode::On, Some(old), never).unwrap(), old);
                    let next = boot(Mode::On, Some(&newer), side_only).unwrap();
                    assert!(request(next).permit().is_some());
                }
                (22, 1) => {
                    // A seal drift is not a missing sidecar. Do not accept A.
                    assert!(lab::freeze(
                        Lib::Night,
                        Pick {
                            src: A_INPUT[5].0,
                            origin: "A",
                            sha: A_INPUT[5].1,
                            note: ""
                        }
                    ));
                }
                _ => (),
            }
            Ok(())
        },
    );
    if case == 22 {
        assert!(trial.is_err());
        assert_ne!(lab::seal(), before);
        assert!(boot(Mode::On, Some(&newer), never).is_err());
        println!("case 22 PASS integrity drift stops ordinary and companion");
        return;
    }
    let first = trial.unwrap();
    if case == 23 {
        // Do not let a revoked A/companion receipt through on a new resource
        // merely because the process SHA, counts and library are unchanged.
        let r = request(first);
        let staged = plan(old, r);
        let key = staged.key();
        let mut pending = Pending::submit(staged, key, old);
        assert!(pending.is_some());
        let unsubmitted = plan(old, r);
        let k = unsubmitted.key();
        let old_permit = r.permit().unwrap();
        assert!(newer
            .stage(
                r.permit().unwrap(),
                Command::register(true).unwrap(),
                |_, _| true
            )
            .is_none());
        let mut changed = false;
        assert!(old
            .stage(old_permit, Command::register(true).unwrap(), |_, _| {
                if !changed {
                    changed = true;
                    assert_plain(boot(Mode::Split, Some(&newer), never).unwrap(), &newer);
                }
                true
            })
            .is_none());
        assert!(changed);
        assert!(r.permit().is_none());
        assert!(Pending::submit(unsubmitted, k, old).is_none());
        assert!(Pending::complete(&mut pending, key.command, true, Some((key, old))).is_none());
        assert!(pending.is_none());
    } else {
        if matches!(case, 20 | 21) {
            inert(first, old);
        } else {
            assert_plain(first, old);
        }
        assert_eq!(calls, [0, 1, 1, 2, 3, 1, 1][case - 15]);
    }
    let old_view = boot(Mode::On, Some(old), never).unwrap();
    if matches!(case, 20 | 21 | 23) {
        inert(old_view, old);
    } else {
        assert_plain(old_view, old);
    }
    // A new serial alone never authorizes retry or revives a stale request.
    let same_generation = next_epoch(7, 23);
    let same_view = boot(Mode::On, Some(&same_generation), never).unwrap();
    if matches!(case, 21 | 23) {
        inert(same_view, &same_generation);
    } else {
        assert_plain(same_view, &same_generation);
    }
    let mut retried = 0;
    let next = boot(Mode::On, Some(&newer), |kind, l, s| {
        retried += 1;
        side_only(kind, l, s)
    })
    .unwrap();
    assert_eq!(retried, if case == 21 { 0 } else { 3 });
    assert!(next.companion_seal.iter().all(Option::is_some));
    assert_eq!(boot(Mode::On, Some(&newer), never).unwrap(), next);
    assert_plain(boot(Mode::Off, Some(&newer), never).unwrap(), &newer);
    assert!(request(next).permit().is_some());
    let short = plan(&newer, request(next));
    let k = short.key();
    let mut receipt = Pending::submit(short, k, &newer);
    assert!(Pending::complete(&mut receipt, k.command, true, Some((k, &newer))).is_some());
    inert(boot(Mode::On, Some(old), never).unwrap(), old);
    let last = boot(Mode::On, Some(&newest), side_only).unwrap();
    assert!(request(last).permit().is_some());
    assert!(request(next).permit().is_none());
    inert(boot(Mode::On, Some(&newer), never).unwrap(), &newer);
    assert_eq!(lab::seal(), before);
    assert_eq!(lab::actual(), "A");
    assert_eq!(lab::partial(), "");
    println!("case {case} PASS attempts {calls} retry {retried} epochs 7/23 7/24 8/25, A unchanged, stale refused");
}

// Ordinary drift cancels any not-yet-submitted work, even after a successful
// sidecar build. Actual and partial alone still appear healthy in this case.
fn drift() {
    let before = lab::seal();
    assert!(lab::freeze(
        Lib::Night,
        Pick {
            src: A_INPUT[5].0,
            origin: "A",
            sha: A_INPUT[5].1,
            note: "",
        }
    ));
    assert_ne!(lab::seal(), before);
    assert_eq!(lab::actual(), "A");
    assert_eq!(lab::partial(), "");
    assert!(healthy(ORDINARY.get().unwrap()).is_err());
}

fn closing_cases(case: usize, scene: Arc<Publication>, plain: Programs, early: Programs) {
    let good = boot(Mode::On, Some(&scene), side_only).unwrap();
    let short = request(good);
    let fallback = request(plain);
    let cmd = || Command::register(true);
    let other = || cmd().unwrap().id();
    let alternate = publish(None);
    assert_plain(plain, &scene);
    let outcome = match case {
        24 => {
            assert!(short.permit().is_some());
            drift();
            rejected(short, &scene);
            "prepared view lost A before route"
        }
        25 => {
            let mut first = true;
            let d = short.route(Some(&scene), cmd(), |_, _| {
                if first {
                    first = false;
                    drift();
                }
                true
            });
            assert!(!first && matches!(d, Decision::Reject));
            "A drift inside visibility callback"
        }
        26 => {
            drift();
            rejected(fallback, &scene);
            for pass in [Pass::Dry, Pass::Wet, Pass::Shadow] {
                rejected(Request { pass, ..short }, &scene);
            }
            "empty slot and non-main passes lose A"
        }
        27 => {
            let a = plain_plan(fallback, &scene);
            let b = plan(&scene, short);
            let (ka, kb) = (a.key(), b.key());
            drift();
            assert!(a.submit(ka, &scene).is_none());
            assert!(Pending::submit(b, kb, &scene).is_none());
            "A and short rejected at submit"
        }
        28 => {
            let a = plain_plan(fallback, &scene);
            let b = plan(&scene, short);
            let (ka, kb) = (a.key(), b.key());
            let mut ta = a.submit(ka, &scene);
            let mut tb = Pending::submit(b, kb, &scene);
            assert!(ta.is_some() && tb.is_some());
            drift();
            assert!(!Pending::complete_plain(
                &mut ta,
                ka.command,
                true,
                Some((ka, &scene))
            ));
            assert!(Pending::complete(&mut tb, kb.command, true, Some((kb, &scene))).is_none());
            assert!(ta.is_none() && tb.is_none());
            "drift after submit discards both results"
        }
        29 => {
            rejected(request(early), &scene);
            rejected(
                Request {
                    view: None,
                    ..fallback
                },
                &scene,
            );
            rejected(
                Request {
                    selected: 5,
                    ..fallback
                },
                &scene,
            );
            rejected(
                Request {
                    selected: u8::MAX,
                    ..fallback
                },
                &scene,
            );
            let mut modified = plain;
            modified.available[1] = false;
            rejected(request(modified), &scene);
            let a = plain_plan(fallback, &scene);
            let k = a.key();
            assert!(a.submit(k, &alternate).is_none());
            let a = plain_plan(fallback, &scene);
            let k = a.key();
            let newer = next_epoch(7, 24);
            assert_plain(boot(Mode::Off, Some(&newer), never).unwrap(), &newer);
            assert!(a.submit(k, &scene).is_none());
            rejected(fallback, &scene);
            rejected(fallback, &newer);
            rejected(short, &scene);
            "missing view library unsealed early view and stale epoch"
        }
        30 => {
            let a = plain_plan(fallback, &scene);
            let k = a.key();
            scene.revoke();
            assert!(a.submit(k, &scene).is_none());
            rejected(fallback, &scene);
            rejected(short, &scene);
            assert!(matches!(
                fallback.route(None, cmd(), |_, _| false),
                Decision::Reject
            ));
            assert!(matches!(
                fallback.route(Some(&alternate), None, |_, _| false),
                Decision::Reject
            ));
            "scene revoked or no registered terminal"
        }
        31 => {
            let a = plan(&scene, short);
            let b = plan(&alternate, short);
            let (ka, kb) = (a.key(), b.key());
            assert_ne!(ka.command, kb.command);
            let mut ta = Pending::submit(a, ka, &scene);
            let mut tb = Pending::submit(b, kb, &alternate);
            let weak = Arc::downgrade(&scene);
            scene.revoke();
            drop(scene);
            assert_eq!(weak.strong_count(), 1);
            // Wrong callback, even with superficially matching data.
            assert!(Pending::complete(&mut ta, kb.command, true, Some((ka, &alternate))).is_none());
            assert!(Pending::complete(&mut tb, ka.command, false, None).is_none());
            assert!(ta.is_some() && tb.is_some() && weak.upgrade().is_some());
            assert!(Pending::complete(&mut tb, kb.command, true, Some((kb, &alternate))).is_some());
            assert!(Pending::complete(&mut tb, kb.command, true, Some((kb, &alternate))).is_none());
            assert!(Pending::complete(&mut ta, kb.command, true, Some((kb, &alternate))).is_none());
            assert!(weak.upgrade().is_some());
            assert!(Pending::complete(&mut ta, ka.command, true, Some((ka, &alternate))).is_none());
            assert!(weak.upgrade().is_none() && ta.is_none());
            assert!(Pending::complete(&mut ta, ka.command, false, None).is_none());
            "two commands reversed wrong duplicate revoked Weak 1->1->0"
        }
        32 => {
            let a = plan(&scene, short);
            let k = a.key();
            let mut t = Pending::submit(a, k, &scene);
            for success in [false, true] {
                assert!(Pending::complete(&mut t, other(), success, Some((k, &scene))).is_none());
                assert!(t.is_some());
            }
            assert!(Pending::complete(&mut t, k.command, true, Some((k, &scene))).is_some());
            assert!(Pending::complete(&mut t, k.command, true, Some((k, &scene))).is_none());
            "foreign failure and success keep valid slot for exactly one result"
        }
        33 => {
            for fault in 0..4 {
                let owner = publish(None);
                let a = plan(&owner, short);
                let k = a.key();
                let mut t = Pending::submit(a, k, &owner);
                let weak = Arc::downgrade(&owner);
                drop(owner);
                assert!(Pending::complete(&mut t, other(), false, None).is_none());
                assert_eq!(weak.strong_count(), 1);
                let mut observed = k;
                if fault == 2 {
                    observed.command = other();
                }
                if fault == 3 {
                    observed.binding.origin = "bad";
                }
                let live = weak.upgrade().unwrap();
                let data = (fault != 1).then_some((observed, &*live));
                assert!(Pending::complete(&mut t, k.command, fault != 0, data).is_none());
                drop(live);
                assert!(weak.upgrade().is_none() && t.is_none());
            }
            "matching terminal retires failed absent or corrupt readback without output"
        }
        34 => {
            let a = plain_plan(fallback, &scene);
            let k = a.key();
            let mut t = a.submit(k, &scene);
            let weak = Arc::downgrade(&scene);
            let next = next_epoch(8, 25);
            assert_plain(boot(Mode::Off, Some(&next), never).unwrap(), &next);
            drop(scene);
            assert!(!Pending::complete_plain(&mut t, other(), false, None));
            assert!(t.is_some() && weak.upgrade().is_some());
            let live = weak.upgrade().unwrap();
            assert!(!Pending::complete_plain(
                &mut t,
                k.command,
                true,
                Some((k, &live))
            ));
            drop(live);
            assert!(weak.upgrade().is_none() && t.is_none());
            assert!(!Pending::complete_plain(
                &mut t,
                k.command,
                true,
                Some((k, &next))
            ));
            "ordinary wrong terminal held stale epoch retires without writeback"
        }
        35 => {
            let a = plain_plan(fallback, &scene);
            let b = plan(&scene, short);
            let (ka, kb) = (a.key(), b.key());
            let mut ta = a.submit(ka, &scene);
            let mut tb = Pending::submit(b, kb, &scene);
            let weak = Arc::downgrade(&scene);
            drop(scene);
            assert_eq!(weak.strong_count(), 2);
            assert!(!Pending::complete_plain(&mut ta, kb.command, false, None));
            assert!(Pending::complete(&mut tb, ka.command, true, None).is_none());
            assert_eq!(weak.strong_count(), 2);
            assert!(Pending::complete(&mut tb, kb.command, false, None).is_none());
            assert_eq!(weak.strong_count(), 1);
            assert!(Pending::complete(&mut tb, kb.command, false, None).is_none());
            let live = weak.upgrade().unwrap();
            assert!(Pending::complete_plain(
                &mut ta,
                ka.command,
                true,
                Some((ka, &live))
            ));
            drop(live);
            assert!(weak.upgrade().is_none());
            "shared publication failed short plus live ordinary Weak 2->2->1->0"
        }
        36 | 37 => {
            for lib in [Lib::Night, Lib::Nocturnal] {
                for mode in [Mode::On, Mode::Split, Mode::Off] {
                    assert!(pair(lib, mode).is_none());
                }
                let id = lib_id(lib);
                assert_eq!(
                    good.available[id as usize],
                    id == if case == 36 { 4 } else { 5 }
                );
                for pass in [Pass::Main, Pass::Dry, Pass::Wet, Pass::Shadow] {
                    for daylight in [false, true] {
                        let night = Request {
                            selected: id,
                            main_day_or_dusk: daylight,
                            pass,
                            ..short
                        };
                        assert!(night.permit().is_none());
                        if good.available[id as usize] {
                            let plan = plain_plan(night, &scene);
                            let key = plan.key();
                            let mut t = plan.submit(key, &scene);
                            assert!(Pending::complete_plain(
                                &mut t,
                                key.command,
                                true,
                                Some((key, &scene))
                            ));
                        } else {
                            rejected(night, &scene);
                        }
                    }
                }
            }
            let dynamic = Request {
                selected: 1,
                quality: 2,
                main_day_or_dusk: false,
                ..short
            };
            assert!(dynamic.permit().is_none());
            let _ordinary = plain_plan(dynamic, &scene);
            if case == 36 {
                "Nocturnal ordinary only no night pair"
            } else {
                "Night fallback ordinary only no night pair"
            }
        }
        38 => {
            for r in [
                Request {
                    pass: Pass::Wet,
                    ..fallback
                },
                Request {
                    quality: 2,
                    ..fallback
                },
                Request {
                    selected: 1,
                    ..fallback
                },
            ] {
                let p = plain_plan(fallback, &scene);
                let mut forged = plain_plan(r, &scene).key();
                forged.command = p.key().command;
                assert!(p.submit(forged, &scene).is_none());
            }
            let p = plain_plan(fallback, &scene);
            let k = p.key();
            let mut t = p.submit(k, &scene);
            assert!(t.is_some());
            assert!(!Pending::complete_plain(
                &mut t,
                k.command,
                true,
                Some((k, &alternate))
            ));
            assert!(t.is_none());
            "A pass quality selected library and same epoch different serial rejected"
        }
        39 => {
            let next = next_epoch(8, 25);
            let mut changed = false;
            let d = short.route(Some(&scene), cmd(), |_, _| {
                if !changed {
                    changed = true;
                    let newer = boot(Mode::On, Some(&next), side_only).unwrap();
                    assert!(request(newer).permit().is_some());
                }
                true
            });
            assert!(changed && matches!(d, Decision::Reject));
            rejected(short, &scene);
            rejected(fallback, &scene);
            let current = boot(Mode::Off, Some(&next), never).unwrap();
            assert_plain(current, &next);
            "overtaken visibility callback cannot fall back to stale A"
        }
        40 => {
            for slot in 0..3 {
                let mut changed = good;
                changed.companion_seal[slot] = good.companion_seal[(slot + 1) % 3];
                for selected in 1..=3 {
                    let r = Request {
                        view: Some(changed),
                        selected,
                        quality: 2,
                        ..short
                    };
                    assert!(r.permit().is_none());
                    let a = plain_plan(r, &scene);
                    let k = a.key();
                    let mut t = a.submit(k, &scene);
                    assert!(Pending::complete_plain(
                        &mut t,
                        k.command,
                        true,
                        Some((k, &scene))
                    ));
                }
            }
            "wrong live companion in one slot invalidates all three without losing A"
        }
        _ => unreachable!(),
    };
    println!("case {case} PASS {outcome}");
}

}

fn main(){
    let case=std::env::args().nth(1).unwrap().parse().unwrap();
    if case==0 { test_caps(); }
    route::exercise(case);
}
