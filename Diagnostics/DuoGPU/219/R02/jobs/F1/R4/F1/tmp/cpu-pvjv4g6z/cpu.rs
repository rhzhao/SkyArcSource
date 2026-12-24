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
        assert!(new.flags_cpu(1, &wrong, 30).is_none() && Page::build(1, &v, &ix, &wrong).is_none());
        wrong[changed].id = changed;
        wrong[changed].far.end -= 1;
        assert!(new.flags_cpu(1, &wrong, 30).is_none() && Page::build(1, &v, &ix, &wrong).is_none());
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
    assert!(Page::build(g, &changed, &ix[..6], &odd).is_none());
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
    assert!(Page::build(1, &[vertex(59.); 30], &ix, &tiles).is_none());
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
pub const A_SHA:[&str;6]=["37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd","20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9","390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d","ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877","89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896","231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6"];
pub static VARIANTS:&[(&str,u8,&str,&str)]=&[
("F",1,include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R4/F1/page/on/hardware.metal"#),"9abaf778155ce94c07f65b2bb096d5568c2b7117561fd16d4a72c30d65504683"),
("FS",1,include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R4/F1/page/split/hardware.metal"#),"68d11244ac55ca7574cf5c9d434ae67450e9355c34a3fa74d0c7e465af82665f"),
("F",2,include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R4/F1/page/on/daylight.metal"#),"f8c3a3e5d37ec8a549cda1668608f6ba4a1db6321fb74b91c8f2235c6a992e2d"),
("FS",2,include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R4/F1/page/split/daylight.metal"#),"4c24f49a5f0933e99b204d9665e4692d4c49e2e0b382651e97b2f6fe86c1988b"),
("F",3,include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R4/F1/page/on/clear_dusk.metal"#),"e6562bdd82d8e9647e90f1426d23105a2cb4481a89629636273ef6be546eb300"),
("FS",3,include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R4/F1/page/split/clear_dusk.metal"#),"e1832fa49744ff6091b5a9a82df0033dd151ae4cfca83d7f668af63a803e4c86"),
("F",4,include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R4/F1/page/on/nocturnal.metal"#),"1231503e51cac876d166c5dff43d784f19e3e26e64e7deeb27fb5641c5fd8ccb"),
("FS",4,include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R4/F1/page/split/nocturnal.metal"#),"ace0e3c84fc79caa6da76b6914316ee1980937879314d9795f51bab62d369f43"),
("F",5,include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R4/F1/page/on/night.metal"#),"474b2516401ec9454926955d3e82dbf8903bde23e7572b8440c53c030efb1539"),
("FS",5,include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R4/F1/page/split/night.metal"#),"b0653aae32108ce6b9ba57a738b87883db324f14ed68a4cebf1e876655bda5a1")];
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

fn diag_init(_: &[String]) {}
pub(super) fn diag_clock() {}
pub(super) fn diag_lib(_:Lib,_:&str,_:&str,_:()) {}
}
mod route {
// Offline C03 model only. This module cannot be built into the application.
#[cfg(not(test))]
compile_error!("No live JF1-01 pipeline in R4");
use super::lab218 as lab;
use lab::{Lib, Pick};
use super::jf1_caps::Publication;

#[derive(Clone,Copy)]
struct Pair {
    lib: Lib,
    origin: &'static str,
    full: &'static str,
    full_sha: &'static str,
    companion: &'static str,
    companion_sha: &'static str,
}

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

#[derive(Clone,Copy)]
struct Request {
    // Measured by pointer identity after the final period selection.
    selected: u8,
    quality: u8,
    main_day_or_dusk: bool,
    proof: Option<Publication>,
}

impl Request {
    fn allows(&self, lib: Lib) -> bool {
        self.selected == lib_id(lib)
            && self.main_day_or_dusk
            && matches!((self.quality, lib),
                    (1, Lib::Daylight | Lib::ClearDusk)
                    | (2, Lib::Hardware | Lib::Daylight | Lib::ClearDusk))
            && self.proof.is_some_and(|x| x.ready())
    }
}

// PAIRS and A_INPUT are frozen by the fixture generator after hashing actual
// text. The full library is provenance only. A stays the ordinary program.
// No runtime directory fallback and no matching by name or addresses alone.
fn matching(lib: Lib, p: Pick, r: &Request) -> Option<&'static Pair> {
    if !r.allows(lib) || !p.note.is_empty() || p.origin != lab::arm().library_dir()? {
        return None;
    }
    let marker = match p.origin {
        "FS" => "// duo219 JF1-01 split",
        "F" => "// duo219 JF1-01 on",
        _ => return None,
    };
    let mut rows = PAIRS.iter().filter(|row| row.lib == lib && row.origin == p.origin);
    let row = rows.next()?;
    (rows.next().is_none() && row.full_sha == p.sha && row.full == p.src
        && row.full_sha != A_INPUT[lib_id(lib) as usize].1
        && row.full.lines().nth(2) == Some(marker)
        && row.companion.lines().nth(2) == Some(marker)
        && row.companion_sha != row.full_sha
        && row.companion_sha.len() == 64).then_some(row)
}

fn checked_pick(lib: Lib, a: &'static str, request: &Request) -> Result<Pick, String> {
    let id = lib_id(lib);
    let (src, sha) = A_INPUT[id as usize];
    if src != a {
        return Err("wrong baseline; discard this sample".into());
    }
    let raw = lab::pick(lib, a);
    if raw.origin == "A" {
        if raw.src == a && raw.sha == sha && matches!(raw.note, "" | "missing" | "compile") {
            return Ok(raw);
        }
        return Err("untrusted baseline receipt".into());
    }
    if matching(lib, raw, request).is_some() {
        return Ok(raw);
    }
    if !lab::lib_sha(id).is_empty() {
        // An incompatible full variant won the race. Never compile it or
        // claim that A matched it. Quarantine the sample; fresh A required.
        return Err("incompatible frozen owner; restart A".into());
    }
    Ok(Pick { src:a, origin:"A", sha, note:"missing" })
}

static A_INPUT:[(&str,&str);6]=[
(include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline/A1/apple.metal"#),"37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd"),
(include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline/A1/hardware.metal"#),"20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9"),
(include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline/A1/daylight.metal"#),"390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d"),
(include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline/A1/clear_dusk.metal"#),"ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877"),
(include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline/A1/nocturnal.metal"#),"89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896"),
(include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline/A1/night.metal"#),"231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6")];
static PAIRS:[Pair;6]=[
Pair{lib:Lib::ClearDusk,origin:"F",full:include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R4/F1/page/on/clear_dusk.metal"#),full_sha:"e6562bdd82d8e9647e90f1426d23105a2cb4481a89629636273ef6be546eb300",companion:include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R4/F1/page/companion/on/clear_dusk.metal"#),companion_sha:"8eed059114fc3ac57902aec2e214ce280101be37a07771db1a77a664d6f34e5f"},
Pair{lib:Lib::ClearDusk,origin:"FS",full:include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R4/F1/page/split/clear_dusk.metal"#),full_sha:"e1832fa49744ff6091b5a9a82df0033dd151ae4cfca83d7f668af63a803e4c86",companion:include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R4/F1/page/companion/split/clear_dusk.metal"#),companion_sha:"38b726771d8ce0ca27d9d14da574fd9889e99b8290d9abb032e155ecd7264e24"},
Pair{lib:Lib::Daylight,origin:"F",full:include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R4/F1/page/on/daylight.metal"#),full_sha:"f8c3a3e5d37ec8a549cda1668608f6ba4a1db6321fb74b91c8f2235c6a992e2d",companion:include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R4/F1/page/companion/on/daylight.metal"#),companion_sha:"ee0bfc24a89686425dea681e87bc48ffa6f13e1e13602002535ef0803d83afeb"},
Pair{lib:Lib::Daylight,origin:"FS",full:include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R4/F1/page/split/daylight.metal"#),full_sha:"4c24f49a5f0933e99b204d9665e4692d4c49e2e0b382651e97b2f6fe86c1988b",companion:include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R4/F1/page/companion/split/daylight.metal"#),companion_sha:"e48162c92ed42ac0523cf120d18854dc66f8c89b1cffefbf3a541d75f7467a30"},
Pair{lib:Lib::Hardware,origin:"F",full:include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R4/F1/page/on/hardware.metal"#),full_sha:"9abaf778155ce94c07f65b2bb096d5568c2b7117561fd16d4a72c30d65504683",companion:include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R4/F1/page/companion/on/hardware.metal"#),companion_sha:"ba86afd6dd87e9a377e683b94365643ba16553e314bde9edf33d7dbe8d73a3ea"},
Pair{lib:Lib::Hardware,origin:"FS",full:include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R4/F1/page/split/hardware.metal"#),full_sha:"68d11244ac55ca7574cf5c9d434ae67450e9355c34a3fa74d0c7e465af82665f",companion:include_str!(r#"/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/F1/R4/F1/page/companion/split/hardware.metal"#),companion_sha:"dc838ccf9f68834459359c852be97ae5066bb2ffa8d116f1be51b82d02b1cc51"}];
    fn picked<T>(request: &Request,
        lib: super::lab218::Lib,
        a: &'static str,
        mut build: impl FnMut(lab::Pick) -> Result<T, String>,
    ) -> Result<T, String> {
        use super::lab218 as lab;
        let clock = lab::diag_clock();
        let p = checked_pick(lib, a, request)?;
        let (t, used) = match build(p) {
            Ok(t) => (t, p),
            Err(e) if p.origin != "A" => {
                eprintln!("Duo219 {lib:?} {} compile failed, using A: {e}", p.origin);
                lab::compile_error(lib, &e);
                (build(lab::fallback(lib, a))?, lab::fallback(lib, a))
            }
            Err(e) => return Err(e),
        };
        // A different record froze first (another thread or an earlier
        // fallback): discard this build and compile the frozen source, so a
        // library never has two generations in one process (N01-R1-11).
        let t = if lab::freeze(lib, used) { t } else {
            let f = checked_pick(lib, a, request)?;
            let id = lib_id(lib);
            if lab::lib_origin(id) != f.origin || lab::lib_sha(id) != f.sha
                || lab::lib_note(id) != f.note || (used.note == "compile" && f.origin != "A") {
                return Err("incompatible refreeze; restart A".into());
            }
            lab::diag_lib(lib, f.origin, "refrozen", clock);
            return build(f);
        };
        lab::diag_lib(lib, used.origin, used.note, clock);
        let frozen = checked_pick(lib, a, request)?;
        if (used.origin, used.sha, used.src, used.note) !=
           (frozen.origin, frozen.sha, frozen.src, frozen.note) {
            return Err("incompatible winner; restart A".into());
        }
        Ok(t)
    }

// CPU-only. host_check.py injects the original 218 selector and C03 picked()
// function with its two source reads mediated by checked_pick().
use super::jf1_caps::{Frame,Key,Pending,Page};
use super::world::{Tile,Vertex};

#[derive(PartialEq,Clone,Copy,Debug)]
enum TimeOfDay {Day,Dusk,Night,Sunset}
impl TimeOfDay {fn sun(self)->Vec3 {Vec3([0.,1.,0.])}}
#[derive(PartialEq)]
struct Vec3([f32;3]);
impl Vec3 {fn from_slice(v:&[f32])->Self {Self([v[0],v[1],v[2]])}}
#[derive(Clone,Copy)]
struct View {quality:u8,map:bool,preview:bool,rays:bool}
#[derive(Clone,Copy,Default)]
struct Uniforms {
    origin:[f32;4], sun:[f32;4], optics:[f32;4], canopy_origin:[f32;4],
    climate:[f32;4], atmosphere:[f32;4],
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


struct Stats { library: u8 }
struct Scene {
    rt: Option<(u8,())>, raster:u8, daylight:Option<u8>, clear_dusk:Option<u8>,
    nocturnal:Option<u8>, experiment218:Stats,
}
impl Scene {
    fn select(&mut self, v:&View, time:TimeOfDay, map:bool, u:Uniforms, simulated_i2:bool,
              finite_vp:bool) -> Request {
        let hardware = self
            .rt
            .as_ref()
            .filter(|_| v.rays && v.quality != 0 && !v.preview);
        let pipes = hardware.map_or(&self.raster, |(p, _)| p);

        // This copy only asks the 218 predicate if period inputs are canonical.
        // Original v and actual 218 program selection are unmodified.
        let valid = use_daylight(time,&View{quality:1,..*v},!map,hardware.is_some(),&u);
        let specialized = self.daylight.is_some() && use_daylight(time, v, !map, hardware.is_some(), &u);

        // A hypothetical wider selector, enabled only in the CPU fixture.
        let specialized = specialized || (simulated_i2 && v.quality == 2 && valid && self.daylight.is_some());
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

        assert_eq!(*pipes,self.experiment218.library);
        Request {
            selected:self.experiment218.library,quality:v.quality,
            main_day_or_dusk:valid && finite_vp,proof:Some(proof()),
        }
    }
}

fn proof() -> Publication {
    Publication { world:7, resources:[7;14], page:19, command:41, sealed:true,
                  current:true, callback_registered:true }
}

fn matrix() {
    use TimeOfDay::*;
    let mut count=0;
    let mut hits=[[0usize;6];4];
    for mask in 0..2048usize {
        let bit=|k:usize| mask & (1<<k) != 0;
        let mut scene=Scene {
            rt:(!bit(4)).then_some((1,())),raster:0,daylight:(!bit(5)).then_some(2),
            clear_dusk:(!bit(6)).then_some(3),nocturnal:Some(4),experiment218:Stats{library:0},
        };
        for quality in 0..=3 {
            for time in [Day,Dusk,Night,Sunset] {
                let v=View{quality,map:bit(0),preview:bit(1),rays:!bit(2)};
                let mut u=Uniforms{sun:[0.,1.,0.,match time {Day=>1.,Dusk=>0.24,_=>0.}],
                        optics:[1.,1.,0.,0.],..Uniforms::default()};
                if bit(7) { u.origin[3]=1.; }
                if bit(8) { u.climate[0]=1.; }
                if bit(9) { u.canopy_origin[3]=1.; }
                let i2=bit(10);
                let r=scene.select(&v,time,bit(3),u,i2,true);
                let valid=mask & 31 == 0 && matches!(time,Day|Dusk) && !bit(7) && !bit(9);
                let expected = if !valid || !matches!(quality,1|2) { 0 }
                    else if bit(5) || (quality==2 && !i2) { if quality==2 {1} else {0} }
                    else if time==Dusk && !bit(8) && !bit(6) {3} else {2};
                for lib in ALL {
                    let allow=r.allows(lib);
                    assert_eq!(allow,expected!=0 && lib_id(lib)==expected,"{mask} {quality} {time:?}");
                    if allow {
                        hits[quality as usize][expected as usize]+=1;
                        assert!(!scene.select(&v,time,bit(3),u,i2,false).allows(lib));
                        for bad in 0..5 {
                            let mut x=u;
                            match bad {
                                0=>x.sun[0]=1.,1=>x.sun[3]=f32::NAN,2=>x.sun[1]=-1.,
                                3=>x.optics[0]=0.,_=>x.origin[3]=f32::INFINITY,
                            }
                            assert!(!scene.select(&v,time,bit(3),x,i2,true).allows(lib));
                        }
                    }
                    count+=1;
                }
            }
        }
    }
    assert_eq!(hits[1][1],0);
    assert!(hits[1][2..=3].iter().chain(&hits[2][1..=3]).all(|n| *n>0));
    println!("CPU gates {count}, synthetic accepted counts by actual library {hits:?}");
}

fn receipts(request: Request, row:&Pair) {
    let key=Key{publication:proof(),quality:request.quality,library:request.selected,
        origin:row.origin,full_sha:row.full_sha,companion_sha:row.companion_sha};
    let tiles=[Tile{id:0,far:0..6}];
    let v=Vertex{p:[0.;3],n:[0.6,-0.8,0.],paint:[1.,1.,1.,33.],part:3.5};
    let page=Page::build(19,&[v;3],&[0,1,2,0,1,2],&tiles).unwrap();
    let frame=|| {
        let mut f=Frame{quality:key.quality,library:key.library,companion_sha:key.companion_sha,
                        ..Default::default()};
        f.encode(&tiles,page.verified(&proof(),&tiles,6),|_|true,|s,ix|{assert!(s);assert_eq!(ix,0..6)});
        f
    };
    assert!(!Request{proof:None,..request}.allows(row.lib));
    for bad in 0..20 {
        let mut pubn=proof();
        match bad {
            0..=13 => pubn.resources[bad]=6,
            14=>pubn.page=0,15=>pubn.command=0,16=>pubn.sealed=false,17=>pubn.current=false,
            18=>pubn.callback_registered=false,_=>pubn.world=0,
        }
        assert!(!Request{proof:Some(pubn),..request}.allows(row.lib));
        assert!(page.verified(&pubn,&tiles,6).is_none());
        assert!(Pending::submit(Key{publication:pubn,..key},frame()).is_none());
    }
    assert!(page.verified(&Publication{page:18,..proof()},&tiles,6).is_none());
    for bad in 0..11 {
        let mut ticket=Pending::submit(key,frame());
        assert!(ticket.is_some());
        let mut actual=key;
        match bad {
            0=>actual.publication.command+=1,1=>actual.publication.current=false,
            2=>actual.publication.resources[4]-=1,3=>actual.quality=0,4=>actual.library=0,
            5=>actual.origin="A",6=>actual.full_sha="foreign",7=>actual.companion_sha="foreign",
            8=>actual.publication.page+=1,_=>{},
        }
        let f=Pending::complete(&mut ticket,actual,bad!=9);
        assert_eq!(f.is_some(),bad==10);
        assert!(Pending::complete(&mut ticket,key,true).is_none());
    }
    let mut f=frame(); f.no_table=1;
    assert!(Pending::submit(key,f).is_none());
    let mut f=frame(); f.companion_sha=""; assert!(Pending::submit(key,f).is_none());
}

const ALL: [Lib;6]=[Lib::Raster,Lib::Hardware,Lib::Daylight,Lib::ClearDusk,Lib::Nocturnal,Lib::Night];

pub(super) fn exercise(case:usize) {
    if case==0 {matrix();}
    let arm=match case {1=>"FS",8=>"A",9=>"G",_=>"F"};
    lab::init(&["--experiment219".into(),arm.into()],true);
    for (i,lib) in ALL.into_iter().enumerate() {
        assert_eq!(lib_id(lib) as usize,i);
        let (a,sha)=A_INPUT[i];
        let mut r=Request{quality:if i==1 {2} else {1},selected:lib_id(lib),
                          main_day_or_dusk:true, proof:Some(proof())};
        let raw=lab::pick(lib,a);
        if case==2 {r.proof=None;}
        if case==10 {r.selected=0;}
        let allowed=(1..=3).contains(&i) && !matches!(case,2|8|9|10);
        assert_eq!(matching(lib,raw,&r).is_some(),allowed);
        assert!(checked_pick(lib,"wrong",&r).is_err());
        let bad=Pick{origin:"F",src:"foreign",sha:"foreign",note:""};
        if case==6 {assert!(lab::freeze(lib,bad));}
        let mut attempts=Vec::new();
        let result = picked(&r,lib,a,|p|{
            let valid=matching(lib,p,&r);
            if p.origin=="A" {assert_eq!((p.src,p.sha),(a,sha));}
            else {assert!(allowed && valid.is_some());}
            attempts.push(p.origin);
            if attempts.len()==1 {
                match case {
                    4 => assert!(lab::freeze(lib,lab::fallback(lib,a))),
                    5 => assert!(lab::freeze(lib,bad)),
                    7 => assert!(lab::freeze(lib,Pick{sha:"wrong",..raw})),
                    12 => assert!(lab::freeze(lib,Pick{src:"different",sha:"different",..raw})),
                    13 => assert!(lab::freeze(lib,raw)),
                    14 => assert!(lab::freeze(lib,Pick{note:"stale",..raw})),
                    16 => assert!(lab::freeze(lib,Pick{src:"foreign-with-same-claimed-hash",..raw})),
                    15 => assert!(lab::freeze(lib,Pick{sha:"",..bad})),
                    _=>(),
                }
            }
            if case==11 || (matches!(case,3|13) && p.origin!="A") {
                return Err("injected CPU error".into());
            }
            Ok(p)
        });
        let must_fail = matches!(case,5|6|7|11|12|14|15|16) || (case==13 && i>0);
        assert_eq!(result.is_err(),must_fail,"case {case}, {lib:?}, {attempts:?}");
        if let Ok(p)=result {
            assert_eq!((p.origin,p.sha,p.note),
                       (lab::lib_origin(i as u8),lab::lib_sha(i as u8),lab::lib_note(i as u8)));
            let is_trial=allowed && !matches!(case,3|4);
            assert_eq!(p.origin!="A",is_trial);
            if is_trial {
                receipts(r,matching(lib,p,&r).unwrap());
            }
            if case==4 {assert_eq!(p.note,"compile");assert_eq!(attempts.len(),2);}
            if case==3 && allowed {assert_eq!(attempts,["F","A"]);}
        }
        if case==6 {assert!(attempts.is_empty());}
        assert!(attempts.len()<=2);
        assert!(matching(lib,Pick{src:"other",..raw},&r).is_none());
        assert!(matching(lib,Pick{sha:"",..raw},&r).is_none());
        assert!(matching(lib,Pick{note:"missing",..raw},&r).is_none());
    }
    println!("CPU selection case {case} x six real C03 Lib values ok");
}

}

fn main(){
    let case=std::env::args().nth(1).unwrap().parse().unwrap();
    if case==0 { test_caps(); }
    route::exercise(case);
}
