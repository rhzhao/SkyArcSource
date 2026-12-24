// CPU-only model. Public C03 stays A. There is no application-facing switch.
#[cfg(not(test))]
compile_error!("R5 does not install JF1-01");
use super::lab218 as lab;
use lab::{Lib, Pick};
use std::sync::OnceLock;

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
    pub ordinary_sha: &'static str,
    pub origin: &'static str,
    pub full_sha: &'static str,
    pub companion_sha: &'static str,
}
impl Binding {
    fn from_row(p: &Pair) -> Self {
        let library = lib_id(p.lib);
        Self {
            library,
            ordinary_sha: A_INPUT[library as usize].1,
            origin: p.origin,
            full_sha: p.full_sha,
            companion_sha: p.companion_sha,
        }
    }
}

// Independent seal is an exact ordered tuple of successful sidecar builds.
// Full page text is provenance only. It never enters either build callback.
#[derive(Debug, PartialEq, Eq)]
struct Programs {
    ordinary_seal: OnceLock<String>,
    mode: Mode,
    companion_seal: [Option<Binding>; 3],
    available: [bool; 6],
}
static PROGRAMS: OnceLock<Result<Programs, String>> = OnceLock::new();

fn boot(
    mode: Mode,
    mut build: impl FnMut(Kind, Lib, &str) -> Result<(), String>,
) -> Result<&'static Programs, String> {
    let result = PROGRAMS.get_or_init(|| {
        for lib in ALL {
            ordinary(lib, A_INPUT[lib_id(lib) as usize].0)?;
        }
        let mut loaded = [false; 6];
        let mut load = |lib| {
            let id = lib_id(lib) as usize;
            let a = A_INPUT[id].0;
            let result = picked(lib, a, |src| build(Kind::Ordinary, lib, src));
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
        // Mirror 218 mobile boot order. Night town is a fallback for
        // Nocturnal, not an additional mandatory companion target.
        if load(Lib::Nocturnal).is_err() {
            let _ = load(Lib::Night);
        }
        if load(Lib::Daylight).is_ok() {
            let _ = load(Lib::ClearDusk);
        }
        for (i, lib) in ALL.into_iter().enumerate() {
            if (loaded[i] && !frozen_a(lib)) || (!loaded[i] && lab::actual_for(i as u8) != "-") {
                return Err("incompatible ordinary snapshot".into());
            }
        }
        if lab::actual() != "A" || !lab::partial().is_empty() {
            return Err("partial ordinary libraries".into());
        }
        let ordinary_seal = lab::seal();
        let mut slots = [None; 3];
        if mode != Mode::Off {
            for lib in [Lib::Hardware, Lib::Daylight, Lib::ClearDusk] {
                let id = lib_id(lib) as usize;
                if loaded[id] {
                    let row = pair(lib, mode).ok_or("unbound companion")?;
                    if build(Kind::Companion, lib, row.companion).is_ok() {
                        slots[id - 1] = Some(Binding::from_row(row));
                    }
                }
            }
        }
        if lab::seal() != ordinary_seal {
            return Err("ordinary state changed during companion build".into());
        }
        Ok(Programs {
            ordinary_seal: OnceLock::new(),
            mode,
            companion_seal: slots,
            available: loaded,
        })
    });
    match result {
        Ok(p) if p.mode == mode => Ok(p),
        Ok(_) => Err("process mode already sealed".into()),
        Err(e) => Err(e.clone()),
    }
}

// C03 seal includes scene resource/content records published after library
// preparation. Capture it once at scene-ready, never from a render request.
fn seal_scene(p: &Programs) -> bool {
    if lab::resources().is_empty() || lab::actual() != "A" || !lab::partial().is_empty() {
        return false;
    }
    let now = lab::seal();
    p.ordinary_seal.get_or_init(|| now.clone()) == &now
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
        let p = PROGRAMS.get()?.as_ref().ok()?;
        let entry = p.companion_seal[self.selected as usize - 1]?;
        bound(entry).then_some(entry)
    }
}

pub(super) fn bound(b: Binding) -> bool {
    let Some(Ok(p)) = PROGRAMS.get() else {
        return false;
    };
    let Some(&lib) = ALL.get(b.library as usize) else {
        return false;
    };
    let Some(row) = pair(lib, p.mode) else {
        return false;
    };
    // Ordinary and full-page SHA are deliberately distinct. Check the
    // former against real FROZEN and the latter against the sidecar table.
    frozen_a(lib)
        && lab::lib_sha(b.library) == b.ordinary_sha
        && lab::partial().is_empty()
        && lab::actual() == "A"
        && p.ordinary_seal.get() == Some(&lab::seal())
        && p.available[b.library as usize]
        && Binding::from_row(row) == b
        && p.companion_seal[b.library as usize - 1] == Some(b)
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

// Absence of any service or a rejected plan means a full ordinary draw.
// No action escapes from this check before the complete plan exists.
enum Decision {
    A,
    Short(super::jf1_caps::Plan),
}

impl Request {
    fn route(
        &self,
        publication: Option<&std::sync::Arc<super::jf1_caps::Publication>>,
        command: Option<super::jf1_caps::Command>,
        visible: impl FnMut(super::jf1_caps::PageKey, &super::world::Tile) -> bool,
    ) -> Decision {
        let (Some(world), Some(token), Some(permit)) = (publication, command, self.permit()) else {
            return Decision::A;
        };
        world
            .stage(permit, token, visible)
            .map_or(Decision::A, Decision::Short)
    }
}
