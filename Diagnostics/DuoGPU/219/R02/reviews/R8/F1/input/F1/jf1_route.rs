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
