//! Four tagged captures of the same diagnostic build. The recorder observes
//! the key and its actual immutable page versions. It never selects geometry.
use std::sync::OnceLock;
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
#[repr(u8)]
pub(super) enum Arm {
    A = 1,
    L = 2,
    S = 3,
    LS = 4,
}

impl Arm {
    pub(super) fn town(self) -> bool {
        matches!(self, Self::L | Self::LS)
    }
    pub(super) fn still(self) -> bool {
        matches!(self, Self::S | Self::LS)
    }
}

pub(super) fn route(args: &[String]) -> Option<Arm> {
    let has = |k: &str| args.iter().any(|a| a == k);
    let live = has("--j-live");
    #[cfg(target_os = "ios")]
    if has("--j-slot") {
        // Keep the ordinary A/L receipt path identical to the off control.
        // dedicated rejects strips, AQ, other city arms and mixed scripts.
        super::slot305::Arm::dedicated(args)?;
        return (has("--j-stick") && has("--scene-display-link"))
            .then_some(if has("--townleaf305") { Arm::L } else { Arm::A });
    }
    let label = |s: &str| {
        !s.is_empty()
            && s.len() <= 48
            && !s.starts_with('-')
            && s.bytes()
                .all(|b| b.is_ascii_alphanumeric() || b == b'-' || (live && b == b'_'))
    };
    let mut it = args.iter().map(String::as_str).peekable();
    if it.peek().is_some_and(|a| !a.starts_with('-')) {
        if it.next()?.is_empty() {
            return None;
        }
    }
    while let Some(k) = it.next() {
        if args.iter().filter(|a| a.as_str() == k).count() != 1 {
            return None;
        }
        match k {
            "--quality" if it.next()? == "1" => {}
            "--only-period" if it.next()? == "0" => {}
            "--duo" if !live && it.next()? == "nora" => {}
            "--run" if !live && label(it.next()?) => {}
            "--fly" | "--j-stick" | "--j-track" if live => {}
            "--j-live" if live && label(it.next()?) => {}
            "--j-clock" if live && it.next()? == "conserved" => {}
            "--scene-display-link" | "--townleaf305" => {}
            // The same timed L recorder as the control. No new clock or slot.
            "--foam305" if cfg!(all(target_os = "ios", target_arch = "aarch64", not(target_abi = "sim")))
                && live && has("--townleaf305") && has("--j-clock") && has("--j-track")
                && !has("--j-slot") && !has("--j-still") => {}
            "--j-still" if it.next()? == "strips" => {}
            _ => return None,
        }
    }
    if !has("--quality")
        || !has("--scene-display-link")
        || !has("--only-period")
        || has("--j-track") != has("--j-clock")
        || !(if live {
            has("--fly") && has("--j-stick")
        } else {
            has("--duo") && has("--run")
        })
    {
        return None;
    }
    Some(match (has("--townleaf305"), has("--j-still")) {
        (false, false) => Arm::A,
        (true, false) => Arm::L,
        (false, true) => Arm::S,
        (true, true) => Arm::LS,
    })
}

// Set by the same iOS plist preflight that accepts the launch.
pub(super) static PLAIN_LAB: OnceLock<()> = OnceLock::new();
static ARM: OnceLock<Option<Arm>> = OnceLock::new();
pub(super) fn init(
    args: &[String],
    live: bool,
    nora: bool,
    configured: bool,
    town: bool,
    still: bool,
) {
    let requested = route(args);
    let accepted = requested.filter(|a| {
        configured
            && live != nora
            && live == args.iter().any(|s| s == "--j-live")
            && a.town() == town
            && a.still() == still
    });
    let chosen = ARM.get_or_init(|| accepted);
    if let Some(a) = chosen {
        eprintln!("SkyArc AL7 arm={a:?} live={live} town={town} still={still}");
    } else if args.iter().any(|s| s == "--townleaf305") && args.iter().any(|s| s == "--j-still") {
        eprintln!("SkyArc AL7 invalid combination");
    }
}
pub(super) fn arm() -> Option<Arm> {
    ARM.get().copied().flatten()
}

// 1 hit (including the valid warm-up result), 2 original redraw,
// 3 full rebuild, 4 partial rebuild, 5 resolve with unchanged torus.
#[derive(Clone, Copy, Debug, Default)]
pub(super) struct Receipt {
    pub arm: u8,
    pub epoch: u64,
    pub publication: u64,
    pub center: [i32; 3],
    pub pages: u32,
    pub added: u32,
    pub removed: u32,
    pub reloaded: u32,
    pub raw: bool,
    pub light: bool,
    pub event: u8,
    pub path: u8,
    pub ready: bool,
    pub valid: bool,
    pub private: bool,
    pub restore: bool,
    pub clear_only: bool,
    pub invalidated: u64,
    pub dropped: u64,
    pub pre: u64,
    pub shaded: u64,
    pub mask_tiles: usize,
    pub shade_tiles: usize,
    pub same: bool,
    pub mixed_draw: bool,
    pub primary: bool,
    pub mirror: bool,
    pub crowns: bool,
    #[cfg(target_os = "ios")]
    pub foam_bound: bool,
    #[cfg(target_os = "ios")]
    pub foam_drawn: bool,
}

pub(super) struct Tracker {
    versions: Vec<u64>,
    light: Option<[f32; 4]>,
    published: u64,
}
impl Tracker {
    pub(super) fn new(tiles: usize) -> Self {
        Self {
            versions: vec![0; tiles],
            light: None,
            published: 0,
        }
    }

    // The prior mask belongs to the actual attachment. A cancelled command
    // invalidates it, so its uncommitted generation can never earn a hit.
    pub(super) fn observe(
        &mut self,
        r: &mut Receipt,
        old: Option<&[u64]>,
        mask: &[u64],
        center: [f32; 4],
        sun: [f32; 4],
        raw: bool,
        redraw: bool,
        event: u8,
        epoch: u64,
        mut serial: impl FnMut(usize) -> u64,
    ) {
        r.epoch = epoch;
        r.center = [center[0] as i32, center[1] as i32, center[2] as i32];
        r.raw = raw;
        r.event = event;
        r.light = old.is_some() && self.light.is_some_and(|l| l != sun);
        let mut known = true;
        for (word, &now) in mask.iter().enumerate() {
            let prior = old.map_or(0, |v| v[word]);
            r.pages += now.count_ones();
            r.added += (now & !prior).count_ones();
            r.removed += (prior & !now).count_ones();
            let mut bits = now;
            while bits != 0 {
                let bit = bits.trailing_zeros() as usize;
                let id = word * 64 + bit;
                let next = serial(id);
                known &= next != u64::MAX;
                if prior & (1u64 << bit) != 0 && self.versions[id] != next {
                    r.reloaded += 1;
                }
                if redraw {
                    self.versions[id] = next;
                }
                bits &= bits - 1;
            }
        }
        r.valid = known
            && (!raw || redraw)
            && (raw || r.added + r.removed == 0)
            && (r.reloaded == 0 && !r.light || redraw && event == 4)
            && (redraw == (event != 0))
            && (redraw || old.is_some() && self.published != 0);
        if redraw {
            self.published += 1;
            self.light = Some(sun);
        }
        r.publication = self.published;
        r.path = if redraw { 2 } else { 1 };
    }
}
