//! Duo219 R5 · C01 · allocation leases, submission tickets and physical reclamation.
//!
//! std only, no Metal types. This module never publishes a world: versions
//! come from C05's `Publisher` as plain integers in a `Snap`. Modules ask
//! before they allocate, open a ticket for every command buffer they encode,
//! tell the ledger what the ticket binds, and free a GPU object only after
//! `collect` returns its lease.
//!
//! The ledger never asks anyone to give up the snapshot that frames are
//! using, or the last snapshot a completed frame has proven.
//!
//! One thread only. Call from the render thread, never from a Metal
//! completion handler. A normal launch (`Limits::normal`) refuses every
//! allocation, so the shipped A path keeps zero candidate bytes.
#![allow(dead_code)]

use std::fmt;
use std::sync::atomic::{AtomicU32, AtomicU64, Ordering};

/// Every ledger gets a number no other ledger of this process has.
static INSTANCES: AtomicU64 = AtomicU64::new(1);
/// Lease numbers are drawn from one counter for the whole process, so a
/// handle issued by one ledger never names a lease of another (C06-R9-03).
static LEASES: AtomicU32 = AtomicU32::new(1);

pub type Bytes = u64;

/// Integer mirror of C05's committed `Snapshot`.
/// `vv` is `[geom, light, resident]`. `parts[Part as usize]` is the commit
/// number that delivered the part, 0 when the snapshot has no such part.
#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
pub struct Snap {
    pub gen: u64,
    pub vv: [u64; 3],
    pub parts: [u64; 8],
}

/// C05 `Part` has discriminants 0..=6.
pub const PARTS: usize = 7;

/// 0..=2 name a version-vector domain, 8..=14 name a part.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Key(pub u8);

impl Key {
    pub const GEOM: Key = Key(0);
    pub const LIGHT: Key = Key(1);
    pub const RESIDENT: Key = Key(2);
    pub fn part(part: u8) -> Key {
        Key(8u8.saturating_add(part))
    }
    fn valid(self) -> bool {
        matches!(self.0, 0..=2 | 8..=14)
    }
}

impl Snap {
    fn get(&self, key: Key) -> Option<u64> {
        match key.0 {
            0..=2 => Some(self.vv[key.0 as usize]),
            8..=14 => Some(self.parts[key.0 as usize - 8]),
            _ => None,
        }
    }
}

/// The versions a lease or a candidate depends on. At most four; a fifth
/// makes the whole binding invalid instead of silently dropping one.
#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
pub struct Bind {
    items: [Option<(Key, u64)>; 4],
    overflow: bool,
}

impl Bind {
    pub const NONE: Bind = Bind {
        items: [None; 4],
        overflow: false,
    };
    pub fn part(part: u8, gen: u64) -> Bind {
        Bind {
            items: [Some((Key::part(part), gen)), None, None, None],
            overflow: false,
        }
    }
    pub fn domain(domain: u8, version: u64) -> Bind {
        Bind {
            items: [Some((Key(domain), version)), None, None, None],
            overflow: false,
        }
    }
    /// Everything in `self` and everything in `other`.
    pub fn and(mut self, other: Bind) -> Bind {
        self.overflow |= other.overflow;
        for item in other.items.into_iter().flatten() {
            match self.items.iter_mut().find(|slot| slot.is_none()) {
                Some(slot) => *slot = Some(item),
                None => self.overflow = true,
            }
        }
        self
    }
    fn iter(self) -> impl Iterator<Item = (Key, u64)> {
        self.items.into_iter().flatten()
    }
    fn bound(self) -> bool {
        self.iter().next().is_some()
    }
    fn valid(self) -> bool {
        !self.overflow && self.iter().all(|(k, v)| k.valid() && v != 0)
    }
    fn has_part(self) -> bool {
        self.iter().any(|(k, _)| k.0 >= 8)
    }
    fn names(self, part: u8, gen: u64) -> bool {
        self.iter().any(|item| item == (Key::part(part), gen))
    }
    fn matches(self, s: &Snap) -> bool {
        self.iter().all(|(k, v)| s.get(k) == Some(v))
    }
    /// No snapshot from `s` onward can reference this binding again.
    fn dead(self, s: &Snap) -> bool {
        self.iter().any(|(k, v)| match k.0 {
            0..=2 => s.get(k).is_some_and(|now| v < now),
            _ => v <= s.gen && s.get(k) != Some(v),
        })
    }
    fn within(self, outer: Bind) -> bool {
        self.iter().all(|i| outer.iter().any(|o| o == i))
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Debug, Hash)]
pub struct Owner(pub &'static str);

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Class {
    /// Lives as long as the scene: libraries, pipeline states.
    Resident,
    /// A core part published by C05 (geometry, BLAS, surface table, ...).
    /// Bound to its part version. Never shed while a snapshot uses it.
    Snapshot,
    /// An optional candidate's versioned resource: sun table, Hi-Z, masks.
    Generation,
    /// Exists only while the meter is open.
    OnDemand,
    /// Build scratch, staging and upload space. Zero once settled.
    Transient,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Phase {
    Launch,
    Flight,
    Meter,
    Background,
    /// Low-memory fallback for a core edit: no new frames, clear everything
    /// that is not a snapshot, then build. Never entered on the normal path.
    Quiesce,
}

/// GPU work that is not a presented frame.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Job {
    Build,
    Meter,
}

/// How a committed command buffer ended.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Outcome {
    Completed,
    /// iOS refused background work (Metal error code 7). Not a fault.
    Suspended,
    GpuError,
}

/// What the caller must do after `end`.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Verdict {
    Done,
    /// First completed frame on this snapshot: it is now the last good one.
    /// C05 confirms and may hand out what the previous snapshot retired.
    Confirmed,
    /// A probation frame failed on the GPU. C05 rolls back to its last good
    /// snapshot. Only candidates armed with the failed snapshot were dropped.
    Rollback,
    /// A frame on a confirmed snapshot failed. Its candidates are off for
    /// the rest of the process.
    Sticky,
    /// A frame of a commit that is no longer in use failed. Counted, and
    /// nothing else: no rollback, no candidate is switched off.
    Late,
    /// A build or meter job failed on the GPU. Do not deliver its output.
    JobFailed,
    /// A frame that bound its whole snapshot completed, and other frames of
    /// the same commit opened before that moment are still out (JC-R9-02).
    /// Keep the standby: `Confirmed` follows when they have all completed,
    /// `Rollback` if one of them fails.
    Passed,
    /// A completed frame of a commit nothing has proven yet did not itself
    /// bind every lease of every part of its snapshot. Settled; it
    /// confirms nothing and the kept snapshot stays.
    Unproven,
    /// A build or meter job was refused by the system (background): its
    /// references are settled and no GPU error is counted, but it produced
    /// nothing. Do not deliver; keep the dirty domain and retry.
    NotProduced,
    /// A frame of a commit that was never proven failed and there is no
    /// proven snapshot to go back to. The commit is sealed: its other frames
    /// settle as `Late`, no new frame may open on it, it can never be
    /// confirmed or become a rollback target. Stop drawing and rebuild.
    RebuildRequired,
}

/// How a lease is released after `retire`.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Track {
    /// The owner calls `touch` for every submission that binds the resource.
    Touch,
    /// No such guarantee. Wait for every submission begun before the retire.
    Whole,
}

/// Why `advance_with` is called.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum How {
    /// A new commit. Parts are new, inherited from the snapshot in use, or
    /// removed (C05 `change_parts`). It is on probation like any commit.
    Publish,
    /// C05 re-issued its last good snapshot under a new commit number.
    Rollback,
}

#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Debug)]
pub enum Level {
    Normal,
    /// Give back idle scratch. Running candidates are untouched.
    Trim,
    /// Drop candidates, cheapest loss first, until under `Limits::shed_to`.
    Shed,
    /// Drop every candidate and refuse new memory.
    Emergency,
}

#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Debug)]
pub enum Priority {
    Speculative,
    Normal,
    High,
    Critical,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Cause {
    Budget,
    Alloc,
    Compile,
    Stale,
    Bounds,
    NoRt,
    GpuError,
    MemoryWarning,
    Cancelled,
    Incomplete,
    /// The snapshot the candidate was armed with was rolled back.
    RolledBack,
}

impl Cause {
    /// Causes that cannot heal inside one process.
    pub fn sticky(self) -> bool {
        matches!(self, Self::Compile | Self::NoRt | Self::GpuError)
    }
}

#[derive(Clone, PartialEq, Eq, Debug)]
pub enum Fault {
    Normal,
    Pressure(Level),
    Cooling {
        frames: u32,
    },
    WrongPhase {
        phase: Phase,
    },
    WrongClass(Class),
    NotStarved,
    /// A frame of this commit failed in probation; advance to the rollback
    /// snapshot before drawing again.
    RollbackPending {
        gen: u64,
    },
    /// A frame of this never-proven commit failed with nothing to roll back
    /// to. Publish a fully rebuilt snapshot before drawing again.
    RebuildPending {
        gen: u64,
    },
    OverOwner {
        owner: Owner,
        held: Bytes,
        want: Bytes,
        cap: Bytes,
    },
    OverPeak {
        held: Bytes,
        want: Bytes,
        cap: Bytes,
    },
    Overflow,
    Unbound,
    BadBind,
    BadSnapshot(&'static str),
    NoSnapshot,
    NotAdvanced {
        have: u64,
        seen: u64,
    },
    Stale {
        bind: Bind,
        gen: u64,
    },
    StaleSnapshot {
        have: u64,
        seen: u64,
    },
    /// The lease backs the snapshot in use or the last good snapshot.
    Active,
    TooManyFrames,
    TooManyTickets,
    Busy {
        bytes: Bytes,
        frames: usize,
        jobs: usize,
    },
    UnknownLease,
    UnknownTicket,
    /// The ticket was opened by another ledger. Nothing here was changed.
    ForeignTicket,
    /// The publisher did not commit its side of a forfeit. Nothing changed.
    HandoverRefused,
    Retired,
    NotArmed,
    Sticky(Cause),
    TooManyFeatures,
    Unsettled {
        transient: Bytes,
        retiring: Bytes,
        behind: Bytes,
        on_demand: Bytes,
    },
    LibraryId(u8),
    LibraryLate {
        id: u8,
        phase: Phase,
    },
    LibraryOrigin {
        id: u8,
    },
    LibraryRetry {
        id: u8,
    },
    LibraryDrift {
        id: u8,
    },
}

impl fmt::Display for Fault {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{self:?}")
    }
}

/// Read-only handle to a lease.
#[derive(Clone, Copy, PartialEq, Eq, Debug, Hash)]
pub struct LeaseId(u32);

/// Permission to hold bytes. Not `Clone`.
#[derive(Debug)]
pub struct Lease {
    id: u32,
}

impl Lease {
    pub fn id(&self) -> LeaseId {
        LeaseId(self.id)
    }
}

#[derive(Clone, PartialEq, Eq, Debug)]
pub struct Released {
    pub id: LeaseId,
    pub owner: Owner,
    pub bytes: Bytes,
}

/// Result of `retire_part`.
#[derive(Clone, PartialEq, Eq, Debug, Default)]
pub struct Retire {
    pub retired: Vec<LeaseId>,
    /// Still referenced by the snapshot in use or the kept one.
    pub refused: Vec<LeaseId>,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct FeatureId(u8);

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum State {
    Off,
    On(Bind),
    Failed(Cause),
}

/// A candidate's new binding and leases for the snapshot being switched to.
#[derive(Debug)]
pub struct Rearm {
    pub feature: FeatureId,
    pub bind: Bind,
    pub leases: Vec<Lease>,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum Kind {
    Frame,
    Build,
    Meter,
}

/// A command buffer that is being encoded. Every pass reads the same
/// snapshot and the same candidate switches from this value.
#[derive(Debug)]
pub struct Ticket {
    ledger: u64,
    serial: u64,
    slot: u8,
    kind: Kind,
    snap: Snap,
    epoch: u64,
    on: u32,
    probation: bool,
}

impl Ticket {
    pub fn snap(&self) -> &Snap {
        &self.snap
    }
    pub fn candidate(&self, f: FeatureId) -> bool {
        self.on >> f.0 & 1 == 1
    }
}

/// A committed command buffer. It can only be ended.
#[derive(Debug)]
pub struct Pending {
    ledger: u64,
    serial: u64,
    slot: u8,
    kind: Kind,
    gen: u64,
    on: u32,
    probation: bool,
}

pub struct Limits {
    /// Not a trial, arm A, meter closed. Every allocation is refused.
    pub normal: bool,
    /// The arm selected for this process ("A", "G", ...).
    pub arm: &'static str,
    /// The arm ships its own ray-tracing libraries (G GS FS F F2 GP).
    pub variant: bool,
    /// Cap on all bytes on the books at once, live and retiring.
    pub peak: Bytes,
    /// `Level::Shed` drops candidates until the books are at or under this.
    pub shed_to: Bytes,
    /// Per-owner caps. An owner that is not listed has cap 0.
    pub owners: Vec<(Owner, Bytes)>,
    /// Frame command buffers allowed in flight (render.rs IN_FLIGHT = 3).
    pub in_flight: usize,
    /// Release by per-submission touch records. Off: every lease is `Whole`.
    pub touch_reclaim: bool,
    /// Completed frames required before `relax` steps down one level.
    pub cooldown: u32,
}

const MAX_TICKETS: usize = 8;
const MAX_FRAMES: usize = 4;
const MAX_FEATURES: usize = 32;
const LIBRARIES: usize = 6;

struct Slot {
    id: u32,
    owner: Owner,
    class: Class,
    bytes: Bytes,
    bind: Bind,
    track: Track,
    /// Bit i: the ticket in slot i bound this resource and has not ended.
    touched: u8,
    /// `Some(serial)`: retired when `serial` was the newest ticket.
    retiring: Option<u64>,
    /// Feature index and the epoch at which it was armed with this lease.
    feature: Option<(u8, u64)>,
}

#[derive(Clone, Copy)]
struct Live {
    serial: u64,
    kind: Kind,
    tag: u64,
    submitted: bool,
    /// Commit and part versions of the snapshot this ticket froze.
    gen: u64,
    parts: [u64; 8],
}

struct Switch {
    name: &'static str,
    priority: Priority,
    state: State,
    sticky: Option<Cause>,
    /// Commit number of the snapshot this candidate was last armed with.
    armed_gen: u64,
    falls: u32,
}

#[derive(Default, Clone)]
struct Library {
    tried: Vec<String>,
    failed: u8,
    frozen: Option<(String, String)>,
}

#[derive(Clone, PartialEq, Eq, Debug)]
pub struct Report {
    pub held: Bytes,
    pub peak: Bytes,
    pub launch_resident: Bytes,
    pub transient: Bytes,
    pub retiring: Bytes,
    pub behind: Bytes,
    pub denied: u32,
    pub stale_rejected: u32,
    pub level: Level,
    /// Candidates switched off by a new snapshot. Normal during edits.
    pub stale_drops: u32,
    /// Candidates switched off by a fault while they were running.
    pub fault_fallbacks: u32,
    /// Command buffers of any kind that ended in a GPU error.
    pub gpu_errors: u32,
    pub owners: Vec<(&'static str, Bytes, Bytes)>,
    pub features: Vec<(&'static str, State, u32)>,
    pub libraries: Vec<(u8, String, u8)>,
    /// Ray-tracing libraries do not all come from the selected arm.
    pub mixed: bool,
    pub failed_compiles: u32,
    /// False: the run cannot be used for timing.
    pub run_valid: bool,
}

impl fmt::Display for Report {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(
            f,
            "Duo219 budget held={} peak={} launch_resident={} transient={} retiring={} behind={} denied={} stale={} level={:?} stale_drops={} fault_fallbacks={} gpu_errors={} mixed={} failed_compiles={} run_valid={}",
            self.held, self.peak, self.launch_resident, self.transient, self.retiring, self.behind,
            self.denied, self.stale_rejected, self.level, self.stale_drops, self.fault_fallbacks,
            self.gpu_errors, self.mixed, self.failed_compiles, self.run_valid
        )?;
        for (name, held, peak) in &self.owners {
            write!(f, " {name}={held}/{peak}")?;
        }
        for (name, state, falls) in &self.features {
            let state = match state {
                State::Off => "off".to_owned(),
                State::On(_) => "on".to_owned(),
                State::Failed(cause) => format!("{cause:?}"),
            };
            write!(f, " {name}={state}x{falls}")?;
        }
        for (id, origin, attempts) in &self.libraries {
            write!(f, " lib{id}={origin}x{attempts}")?;
        }
        Ok(())
    }
}

pub struct Ledger {
    limits: Limits,
    phase: Phase,
    level: Level,
    cooling: u32,
    starved: bool,
    /// The snapshot frames use now. May still be on probation.
    seen: Option<Snap>,
    /// The snapshot to keep besides the one in use: the last proven one, a
    /// rollback target, a drop, or the one in use after a forfeit.
    good: Option<Snap>,
    /// Commit number whose first completed frame has been reported.
    proven: Option<u64>,
    /// A frame of this commit asked for a rollback that has not happened yet.
    /// Its other frames settle as `Late`, whatever their outcome.
    rollback_pending: Option<u64>,
    /// A never-proven commit that failed with no proven snapshot behind it.
    must_rebuild: Option<u64>,
    /// `(commit, w)`: a covering frame of this unproven commit completed when
    /// `w` was the newest ticket. Proven once no frame up to `w` is out.
    settling: Option<(u64, u64)>,
    /// Frames whose caller-declared probation flag disagreed with the ledger.
    probation_mismatch: u64,
    /// Unique in this process; tickets carry it.
    instance: u64,
    /// A frame confirms only if it bound every part of its snapshot.
    coverage: bool,
    uncovered: u64,
    slots: Vec<Slot>,
    next_id: u32,
    tickets: [Option<Live>; MAX_TICKETS],
    serial: u64,
    epoch: u64,
    features: Vec<Switch>,
    libraries: [Library; LIBRARIES],
    peak: Bytes,
    owner_peak: Vec<(Owner, Bytes)>,
    launch_resident: Bytes,
    denied: u32,
    stale_rejected: u32,
    stale_drops: u32,
    fault_fallbacks: u32,
    gpu_errors: u32,
}

impl Ledger {
    pub fn new(mut limits: Limits) -> Self {
        limits.in_flight = limits.in_flight.clamp(1, MAX_FRAMES);
        Self {
            limits,
            phase: Phase::Launch,
            level: Level::Normal,
            cooling: 0,
            starved: false,
            seen: None,
            good: None,
            proven: None,
            rollback_pending: None,
            must_rebuild: None,
            settling: None,
            probation_mismatch: 0,
            instance: INSTANCES.fetch_add(1, Ordering::Relaxed),
            coverage: true,
            uncovered: 0,
            slots: Vec::new(),
            next_id: 1,
            tickets: [None; MAX_TICKETS],
            serial: 0,
            epoch: 0,
            features: Vec::new(),
            libraries: Default::default(),
            peak: 0,
            owner_peak: Vec::new(),
            launch_resident: 0,
            denied: 0,
            stale_rejected: 0,
            stale_drops: 0,
            fault_fallbacks: 0,
            gpu_errors: 0,
        }
    }

    pub fn phase(&self) -> Phase {
        self.phase
    }
    pub fn level(&self) -> Level {
        self.level
    }
    pub fn last_good(&self) -> Option<Snap> {
        self.good
    }
    /// The kept snapshot has been proven by a completed frame (or is a
    /// re-issue of one that was). Only then can a failed commit roll back.
    /// After a forfeit the kept snapshot is merely the one in use.
    /// False between a `Rollback` verdict and the `How::Rollback` advance
    /// that carries it out. Ask before `Publisher::pressure`.
    fn can_forfeit(&self) -> bool {
        self.rollback_pending.is_none()
    }

    /// The commit in use has failed in a way that cannot be pinned on a
    /// candidate (a `Sticky` frame of a proven commit). It is sealed like a
    /// commit that asked for a rebuild: its frames in flight settle `Late`,
    /// no frame opens on it, it stops being a rollback target. Its leases
    /// stay protected until the rebuilt commit is proven. Returns its number.
    pub fn condemn(&mut self) -> Result<u64, Fault> {
        let Some(seen) = self.seen else {
            return Err(Fault::NoSnapshot);
        };
        if let Some(gen) = self.rollback_pending {
            return Err(Fault::RollbackPending { gen });
        }
        self.must_rebuild = Some(seen.gen);
        self.settling = None;
        if self.proven == Some(seen.gen) {
            self.proven = None;
        }
        Ok(seen.gen)
    }

    /// The never-proven commit that failed with nothing to roll back to.
    pub fn rebuild_required(&self) -> Option<u64> {
        self.must_rebuild
    }

    /// Frames whose declared probation flag disagreed with what the ledger
    /// derives from its own state. The derived value is the one used.
    pub fn probation_mismatches(&self) -> u64 {
        self.probation_mismatch
    }

    pub fn kept_is_proven(&self) -> bool {
        self.good.is_some_and(|g| self.proven == Some(g.gen))
    }
    /// C05 gave up its hot standby under pressure: there is no older
    /// snapshot to return to. The snapshot in use becomes the one to keep,
    /// and the parts it replaced can be retired.
    ///
    /// `retired` is what `Publisher::pressure` returned, as (part, version)
    /// pairs. Forfeiting and retiring are one call so the order cannot be
    /// wrong: the old snapshot stops being protected first, then its parts
    /// are retired. Anything in `refused` is still in use and stays live.
    ///
    /// The snapshot in use is now the one to keep. If no frame has proven it
    /// yet, the first completed frame still reports `Confirmed`. A GPU error
    /// on it is `Sticky`: there is nothing to roll back to.
    fn forfeit_rollback(&mut self, retired: &[(u8, u64)]) -> Retire {
        // A rollback has been asked for and not carried out yet: the kept
        // snapshot is exactly what it needs. Nothing is given up.
        if !self.can_forfeit() {
            return Retire::default();
        }
        self.good = self.seen;
        let mut out = Retire::default();
        for &(part, gen) in retired {
            let one = self.retire_part(part, gen);
            out.retired.extend(one.retired);
            out.refused.extend(one.refused);
        }
        out
    }

    fn cap(&self, owner: Owner) -> Bytes {
        self.limits
            .owners
            .iter()
            .find(|o| o.0 == owner)
            .map_or(0, |o| o.1)
    }
    fn held(&self, pick: impl Fn(&Slot) -> bool) -> Bytes {
        self.slots
            .iter()
            .filter(|s| pick(s))
            .fold(0, |sum, s| sum.saturating_add(s.bytes))
    }
    fn count(&self, pick: impl Fn(Kind) -> bool) -> usize {
        self.tickets
            .iter()
            .flatten()
            .filter(|l| pick(l.kind))
            .count()
    }
    fn deny<T>(&mut self, fault: Fault) -> Result<T, Fault> {
        self.denied += 1;
        Err(fault)
    }
    /// The lease backs the snapshot in use or the last good one.
    fn active(&self, s: &Slot) -> bool {
        s.class == Class::Snapshot
            && s.retiring.is_none()
            && [self.seen, self.good]
                .iter()
                .flatten()
                .any(|snap| s.bind.matches(snap))
    }
    fn is_behind(&self, s: &Slot) -> bool {
        s.retiring.is_none()
            && !self.active(s)
            && self.seen.as_ref().is_some_and(|seen| s.bind.dead(seen))
    }

    /// Ask before allocating. A refusal means: take the original path, or
    /// for a core part, keep the current snapshot.
    pub fn admit(
        &mut self,
        owner: Owner,
        class: Class,
        bytes: Bytes,
        bind: Bind,
        track: Track,
    ) -> Result<Lease, Fault> {
        if self.limits.normal {
            return self.deny(Fault::Normal);
        }
        let phase = self.phase;
        let core = class == Class::Snapshot;
        let allowed = match class {
            Class::Resident => phase == Phase::Launch,
            Class::OnDemand => phase == Phase::Meter,
            Class::Generation => matches!(phase, Phase::Launch | Phase::Flight),
            Class::Snapshot | Class::Transient => {
                matches!(phase, Phase::Launch | Phase::Flight | Phase::Quiesce)
            }
        };
        if !allowed {
            return self.deny(Fault::WrongPhase { phase });
        }
        // Under pressure only the quiesced core edit may still allocate.
        let quiesced = phase == Phase::Quiesce && self.level < Level::Emergency;
        if self.level >= Level::Shed && !quiesced {
            self.starved |= core;
            return self.deny(Fault::Pressure(self.level));
        }
        if !bind.valid() {
            return self.deny(Fault::BadBind);
        }
        if class == Class::Generation && !bind.bound() || core && !bind.has_part() {
            return self.deny(Fault::Unbound);
        }
        if let Some(seen) = self.seen.filter(|seen| bind.dead(seen)) {
            self.stale_rejected += 1;
            return self.deny(Fault::Stale {
                bind,
                gen: seen.gen,
            });
        }
        let cap = self.cap(owner);
        let own = self.held(|s| s.owner == owner);
        let all = self.held(|_| true);
        let (Some(own_after), Some(all_after)) = (own.checked_add(bytes), all.checked_add(bytes))
        else {
            return self.deny(Fault::Overflow);
        };
        if own_after > cap {
            self.starved |= core;
            return self.deny(Fault::OverOwner {
                owner,
                held: own,
                want: bytes,
                cap,
            });
        }
        if all_after > self.limits.peak {
            self.starved |= core;
            return self.deny(Fault::OverPeak {
                held: all,
                want: bytes,
                cap: self.limits.peak,
            });
        }
        let id = LEASES.fetch_add(1, Ordering::Relaxed);
        self.next_id = id.wrapping_add(1);
        self.slots.push(Slot {
            id,
            owner,
            class,
            bytes,
            bind,
            track,
            touched: 0,
            retiring: None,
            feature: None,
        });
        self.peak = self.peak.max(all_after);
        match self.owner_peak.iter_mut().find(|o| o.0 == owner) {
            Some(o) => o.1 = o.1.max(own_after),
            None => self.owner_peak.push((owner, own_after)),
        }
        if class == Class::Resident {
            self.launch_resident += bytes;
        }
        Ok(Lease { id })
    }

    fn mark_retiring(&mut self, id: u32) {
        let after = self.serial;
        if let Some(s) = self.slots.iter_mut().find(|s| s.id == id) {
            s.retiring.get_or_insert(after);
        }
    }

    /// Logical release by handle. Refused for a core part that the snapshot
    /// in use or the last good snapshot still references. A lease that
    /// belongs to a running candidate switches the candidate off first.
    pub fn retire_id(&mut self, id: LeaseId) -> Result<(), Fault> {
        let Some(s) = self.slots.iter().find(|s| s.id == id.0) else {
            return Err(Fault::UnknownLease);
        };
        if self.active(s) {
            return Err(Fault::Active);
        }
        if let Some((f, _)) = s.feature.filter(|_| s.retiring.is_none()) {
            if matches!(self.features[f as usize].state, State::On(_)) {
                self.drop_feature(f as usize, Cause::Stale);
            }
        }
        self.mark_retiring(id.0);
        Ok(())
    }

    /// Logical release by ownership. On `Fault::Active` the lease stays live
    /// and can be retired later through its id or its part version.
    pub fn retire(&mut self, lease: Lease) -> Result<(), Fault> {
        self.retire_id(lease.id())
    }

    /// `retire_part` for every (part, version) pair of a `take_retired` list.
    pub fn retire_parts(&mut self, retired: &[(u8, u64)]) -> Retire {
        let mut out = Retire::default();
        for &(part, gen) in retired {
            let one = self.retire_part(part, gen);
            out.retired.extend(one.retired);
            out.refused.extend(one.refused);
        }
        out
    }

    /// C05 `Retired { part, gen }`: retire every live lease bound to that
    /// part version. Leases of a part version that a kept snapshot still
    /// references are left alone and listed in `refused`, so a caller that
    /// has already emptied `take_retired` can see that nothing was lost.
    pub fn retire_part(&mut self, part: u8, gen: u64) -> Retire {
        let ids: Vec<LeaseId> = self
            .slots
            .iter()
            .filter(|s| s.retiring.is_none() && s.bind.names(part, gen))
            .map(|s| LeaseId(s.id))
            .collect();
        let mut out = Retire::default();
        for id in ids {
            match self.retire_id(id) {
                Ok(()) => out.retired.push(id),
                Err(_) => out.refused.push(id),
            }
        }
        out
    }

    fn slot_busy(&self, s: &Slot) -> bool {
        let after = s.retiring.unwrap_or(u64::MAX);
        let meter = s.class == Class::OnDemand;
        let mut earlier = self.tickets.iter().flatten().filter(|l| l.serial <= after);
        if self.limits.touch_reclaim && s.track == Track::Touch {
            s.touched != 0 || earlier.any(|l| !l.submitted && (l.kind == Kind::Meter) == meter)
        } else {
            earlier.next().is_some()
        }
    }

    /// A submission in flight has bound this lease, or still may.
    pub fn lease_in_flight(&self, id: LeaseId) -> bool {
        self.slots
            .iter()
            .find(|s| s.id == id.0)
            .is_some_and(|s| self.slot_busy(s))
    }

    /// Leases whose GPU objects may be dropped now.
    ///
    /// `Track::Touch`: every submission that bound the lease has ended, and no
    /// ticket that began before the retire is still being encoded.
    /// `Track::Whole`, or `touch_reclaim` off: every ticket that began before
    /// the retire has ended.
    pub fn collect(&mut self) -> Vec<Released> {
        let free: Vec<u32> = self
            .slots
            .iter()
            .filter(|s| s.retiring.is_some() && !self.slot_busy(s))
            .map(|s| s.id)
            .collect();
        let mut out = Vec::new();
        self.slots.retain(|s| {
            let gone = free.contains(&s.id);
            if gone {
                out.push(Released {
                    id: LeaseId(s.id),
                    owner: s.owner,
                    bytes: s.bytes,
                });
            }
            !gone
        });
        out
    }

    fn check(&mut self, snap: &Snap, how: How) -> Result<bool, Fault> {
        if snap.gen == 0 {
            return Err(Fault::BadSnapshot("commit number 0 is never issued"));
        }
        if snap.parts[PARTS..].iter().any(|v| *v != 0) {
            return Err(Fault::BadSnapshot("part index beyond the published parts"));
        }
        if snap.parts.iter().any(|v| *v > snap.gen) {
            return Err(Fault::BadSnapshot("part newer than its snapshot"));
        }
        // C05 parts: 1 is Rt, 5 is GlassMask. The mask is meaningless without Rt.
        if snap.parts[5] != 0 && snap.parts[1] == 0 {
            return Err(Fault::BadSnapshot("GlassMask without Rt"));
        }
        if snap.parts.iter().all(|v| *v == 0) {
            return Err(Fault::BadSnapshot("snapshot with no parts"));
        }
        if snap.vv.iter().all(|v| *v == 0) {
            return Err(Fault::BadSnapshot("snapshot with no domain version"));
        }
        // A rollback is owed: only the rollback itself may advance.
        if how == How::Publish {
            if let Some(gen) = self.rollback_pending {
                return Err(Fault::RollbackPending { gen });
            }
        }
        let Some(seen) = self.seen else {
            if how != How::Publish || snap.parts.iter().any(|v| *v != 0 && *v != snap.gen) {
                return Err(Fault::BadSnapshot("first snapshot inherits from nothing"));
            }
            return Ok(false);
        };
        if snap.gen < seen.gen || snap.vv.iter().zip(seen.vv).any(|(new, old)| *new < old) {
            self.stale_rejected += 1;
            return Err(Fault::StaleSnapshot {
                have: snap.gen,
                seen: seen.gen,
            });
        }
        if snap.gen == seen.gen {
            // Only a plain re-statement is idempotent. A rollback or a drop
            // under the commit number in use would promote it unproven.
            return match (how, *snap == seen) {
                (How::Publish, true) => Ok(true),
                (How::Publish, false) => {
                    Err(Fault::BadSnapshot("same commit number, different content"))
                }
                _ => Err(Fault::BadSnapshot("a rollback needs a new commit number")),
            };
        }
        let good = self.good;
        let ok = match how {
            // New parts, or inherited from the snapshot in use. Nothing else.
            How::Publish => snap
                .parts
                .iter()
                .zip(seen.parts)
                .all(|(v, used)| *v == 0 || *v == snap.gen || *v == used),
            // Exactly the kept snapshot, which must differ from the one in use.
            // It must also be proven: a forfeited, never-completed commit is kept
            // but is not something to roll back to.
            How::Rollback => good.is_some_and(|g| {
                g.gen != seen.gen && g.parts == snap.parts && self.proven == Some(g.gen)
            }),
        };
        if !ok {
            return Err(Fault::BadSnapshot(match how {
                How::Publish => "part version is not new and not in use",
                How::Rollback => "not the kept snapshot, or nothing to roll back",
            }));
        }
        Ok(false)
    }

    fn check_rearm(&self, r: &Rearm, snap: &Snap) -> Option<Fault> {
        let i = r.feature.0 as usize;
        if self.limits.normal {
            return Some(Fault::Normal);
        }
        if self.level >= Level::Shed {
            return Some(Fault::Pressure(self.level));
        }
        if self.level == Level::Trim && self.features[i].priority == Priority::Speculative {
            return Some(Fault::Pressure(self.level));
        }
        if !matches!(self.phase, Phase::Launch | Phase::Flight | Phase::Quiesce) {
            return Some(Fault::WrongPhase { phase: self.phase });
        }
        if let Some(cause) = self.features[i].sticky {
            return Some(Fault::Sticky(cause));
        }
        if !r.bind.valid() {
            return Some(Fault::BadBind);
        }
        if !r.bind.matches(snap) {
            return Some(Fault::Stale {
                bind: r.bind,
                gen: snap.gen,
            });
        }
        r.leases
            .iter()
            .find_map(|l| match self.slots.iter().find(|s| s.id == l.id) {
                None => Some(Fault::UnknownLease),
                Some(s) if s.retiring.is_some() || s.feature.is_some() => Some(Fault::Retired),
                Some(s) if !matches!(s.class, Class::Generation | Class::Resident) => {
                    Some(Fault::WrongClass(s.class))
                }
                Some(s) if !s.bind.within(r.bind) => Some(Fault::Stale {
                    bind: s.bind,
                    gen: snap.gen,
                }),
                _ => None,
            })
    }

    fn bind_feature(&mut self, r: Rearm, gen: u64) {
        let i = r.feature.0 as usize;
        self.retire_feature_leases(i);
        self.epoch += 1;
        for l in r.leases {
            if let Some(s) = self.slots.iter_mut().find(|s| s.id == l.id) {
                s.feature = Some((r.feature.0, self.epoch));
            }
        }
        self.features[i].state = State::On(r.bind);
        self.features[i].armed_gen = gen;
    }

    /// The one way to change snapshot. Everything is checked first; on any
    /// error nothing changes and the leases passed in are retired.
    ///
    /// Candidates listed in `rearm` move to their new binding and leases in
    /// the same step, with no fault recorded. Running candidates that are not
    /// listed and no longer match are switched off as `Stale`. Calling again
    /// with the snapshot already in use and no `rearm` does nothing.
    pub fn advance_with(&mut self, snap: &Snap, how: How, rearm: Vec<Rearm>) -> Result<(), Fault> {
        let fault = match self.check(snap, how) {
            Err(fault) => Some(fault),
            Ok(_) => {
                let twice = (0..rearm.len())
                    .any(|i| rearm[..i].iter().any(|r| r.feature == rearm[i].feature));
                match twice {
                    true => Some(Fault::BadBind),
                    false => rearm.iter().find_map(|r| self.check_rearm(r, snap)),
                }
            }
        };
        if let Some(fault) = fault {
            // Give up only what was offered and is nobody else's: never a
            // part a kept snapshot uses, never a running candidate's lease.
            let offered: Vec<u32> = rearm.iter().flat_map(|r| &r.leases).map(|l| l.id).collect();
            self.give_up(&offered);
            return Err(fault);
        }
        if self.seen.is_some_and(|s| s.gen != snap.gen) {
            self.rollback_pending = None;
            self.must_rebuild = None;
            self.settling = None;
        }
        self.seen = Some(*snap);
        if how == How::Rollback {
            // Re-issued proven content: nothing to confirm.
            self.good = Some(*snap);
            self.proven = Some(snap.gen);
        }
        let listed: Vec<u8> = rearm.iter().map(|r| r.feature.0).collect();
        for r in rearm {
            self.bind_feature(r, snap.gen);
        }
        for i in 0..self.features.len() {
            let stale = matches!(self.features[i].state, State::On(bind) if !bind.matches(snap));
            if stale && !listed.contains(&(i as u8)) {
                self.drop_feature(i, Cause::Stale);
            }
        }
        Ok(())
    }

    /// A refused offer retires only candidate tables that are nobody else's:
    /// never a core part, never a resident object, never a lease a kept
    /// snapshot or a running candidate uses. Those stay live under their id.
    fn give_up(&mut self, offered: &[u32]) {
        let mine: Vec<u32> = self
            .slots
            .iter()
            .filter(|s| offered.contains(&s.id))
            .filter(|s| s.class == Class::Generation && !self.active(s) && s.feature.is_none())
            .map(|s| s.id)
            .collect();
        for id in mine {
            self.mark_retiring(id);
        }
    }

    /// `advance_with(snap, How::Publish, vec![])`.
    pub fn advance(&mut self, snap: &Snap) -> Result<(), Fault> {
        self.advance_with(snap, How::Publish, Vec::new())
    }

    /// Arm or re-arm one candidate on the snapshot in use.
    pub fn arm(&mut self, f: FeatureId, bind: Bind, leases: Vec<Lease>) -> Result<(), Fault> {
        let Some(seen) = self.seen else {
            let offered: Vec<u32> = leases.iter().map(|l| l.id).collect();
            self.give_up(&offered);
            return Err(Fault::NoSnapshot);
        };
        self.advance_with(
            &seen,
            How::Publish,
            vec![Rearm {
                feature: f,
                bind,
                leases,
            }],
        )
    }

    fn open(&mut self, kind: Kind, tag: u64, t: (Snap, u32, bool)) -> Result<Ticket, Fault> {
        let slot = self
            .tickets
            .iter()
            .position(Option::is_none)
            .ok_or(Fault::TooManyTickets)?;
        self.serial += 1;
        let serial = self.serial;
        self.tickets[slot] = Some(Live {
            serial,
            kind,
            tag,
            submitted: false,
            gen: t.0.gen,
            parts: t.0.parts,
        });
        let (snap, on, probation) = t;
        Ok(Ticket {
            ledger: self.instance,
            serial,
            slot: slot as u8,
            kind,
            snap,
            epoch: self.epoch,
            on,
            probation,
        })
    }

    /// Freeze the snapshot and the candidate switches for one frame. The
    /// snapshot must be the one last given to `advance_with`.
    pub fn begin_frame(&mut self, snap: &Snap, probation: bool) -> Result<Ticket, Fault> {
        if !matches!(self.phase, Phase::Launch | Phase::Flight) {
            return Err(Fault::WrongPhase { phase: self.phase });
        }
        if self.rollback_pending == Some(snap.gen) {
            return Err(Fault::RollbackPending { gen: snap.gen });
        }
        if self.must_rebuild == Some(snap.gen) {
            return Err(Fault::RebuildPending { gen: snap.gen });
        }
        match self.seen {
            None => return Err(Fault::NoSnapshot),
            Some(seen) if seen != *snap => {
                self.stale_rejected += u32::from(snap.gen < seen.gen);
                return Err(Fault::NotAdvanced {
                    have: snap.gen,
                    seen: seen.gen,
                });
            }
            Some(_) => {}
        }
        if self.count(|k| k == Kind::Frame) >= self.limits.in_flight {
            return Err(Fault::TooManyFrames);
        }
        let mut on = 0;
        for (i, s) in self.features.iter().enumerate() {
            if matches!(s.state, State::On(_)) {
                on |= 1 << i;
            }
        }
        self.open(Kind::Frame, snap.gen, (*snap, on, probation))
    }

    /// A build, upload or meter command buffer. Builds pass the commit
    /// number under construction as `tag`.
    pub fn begin_job(&mut self, job: Job, tag: u64) -> Result<Ticket, Fault> {
        let scene = matches!(self.phase, Phase::Launch | Phase::Flight | Phase::Quiesce);
        let (kind, allowed) = match job {
            Job::Build => (Kind::Build, scene),
            Job::Meter => (Kind::Meter, self.phase == Phase::Meter),
        };
        if !allowed {
            return Err(Fault::WrongPhase { phase: self.phase });
        }
        // Frames always keep their slots.
        if self.count(|k| k != Kind::Frame) >= MAX_TICKETS - self.limits.in_flight {
            return Err(Fault::TooManyTickets);
        }
        self.open(kind, tag, (Snap::default(), 0, false))
    }

    fn live(&self, ledger: u64, slot: u8, serial: u64) -> Result<usize, Fault> {
        // Ownership first: two ledgers both start at slot 0, serial 1.
        if ledger != self.instance {
            return Err(Fault::ForeignTicket);
        }
        match self.tickets.get(slot as usize) {
            Some(Some(l)) if l.serial == serial => Ok(slot as usize),
            _ => Err(Fault::UnknownTicket),
        }
    }

    /// The ticket is about to bind this part of its snapshot: the lease
    /// bound to exactly the version the snapshot names is touched.
    pub fn touch_part(&mut self, t: &Ticket, part: u8) -> Result<(), Fault> {
        self.live(t.ledger, t.slot, t.serial)?;
        let version = *t.snap.parts.get(part as usize).ok_or(Fault::Unbound)?;
        let want = (Key::part(part), version);
        // A part can be several allocations (JC-R8-01): all of them, not the first.
        let ids: Vec<u32> = self
            .slots
            .iter()
            .filter(|s| version != 0 && s.bind.items.iter().flatten().any(|item| *item == want))
            .map(|s| s.id)
            .collect();
        if ids.is_empty() {
            return Err(Fault::Unbound);
        }
        for id in ids {
            self.touch(t, LeaseId(id))?;
        }
        Ok(())
    }

    /// A completed frame proves its commit only if the ticket itself
    /// touched every lease of every part of the snapshot at the snapshot's
    /// version. Always on outside tests; unit tests of other rules that draw
    /// frames without resources switch it off here, and nothing else can.
    #[cfg(test)]
    pub(crate) fn without_coverage(&mut self) {
        self.coverage = false;
    }

    /// Completed frames that settled as `Unproven`.
    pub fn uncovered_frames(&self) -> u64 {
        self.uncovered
    }

    fn covers(&self, i: usize) -> bool {
        let Some(live) = self.tickets[i] else {
            return false;
        };
        (0..8).all(|part| {
            let version = live.parts[part];
            // Only a snapshot lease is the part. A transient or candidate
            // lease with the same key neither stands in for it nor blocks it.
            let mut leases = self.slots.iter().filter(|s| {
                s.class == Class::Snapshot
                    && s.bind
                        .items
                        .iter()
                        .flatten()
                        .any(|item| *item == (Key::part(part as u8), version))
            });
            // At least one allocation, and every one of them bound by this ticket.
            version == 0
                || (leases.clone().next().is_some() && leases.all(|s| s.touched >> i & 1 == 1))
        })
    }

    /// The only way the kept snapshot is given up (C06-R9-01). One exclusive
    /// access to this ledger does the check and the handover: nothing can be
    /// decided in between, and there is no permit to keep, lend or forge.
    ///   1. refused here, and `apply` is not called, while a rollback is owed;
    ///   2. `apply` is the publisher committing its own proposal
    ///      (`apply_forfeit`); if it says no, this ledger is unchanged;
    ///   3. only then the kept snapshot moves and `items` are retired.
    pub fn forfeit_handover(
        &mut self,
        items: &[(u8, u64)],
        apply: impl FnOnce() -> bool,
    ) -> Result<Retire, Fault> {
        if let Some(gen) = self.rollback_pending {
            return Err(Fault::RollbackPending { gen });
        }
        if self.seen.is_none() {
            return Err(Fault::NoSnapshot);
        }
        if !apply() {
            return Err(Fault::HandoverRefused);
        }
        Ok(self.forfeit_rollback(items))
    }

    /// The ticket is about to bind the resource behind `id`.
    pub fn touch(&mut self, t: &Ticket, id: LeaseId) -> Result<(), Fault> {
        self.live(t.ledger, t.slot, t.serial)?;
        let s = self
            .slots
            .iter_mut()
            .find(|s| s.id == id.0)
            .ok_or(Fault::UnknownLease)?;
        // Retired before this ticket began: the owner may already have dropped it.
        if s.retiring.is_some_and(|after| after < t.serial) {
            return Err(Fault::Retired);
        }
        // Meter work and scene work never share resources.
        if (s.class == Class::OnDemand) != (t.kind == Kind::Meter) {
            return Err(Fault::WrongClass(s.class));
        }
        if t.kind == Kind::Frame && !s.bind.matches(&t.snap) {
            let bind = s.bind;
            self.stale_rejected += 1;
            return Err(Fault::Stale {
                bind,
                gen: t.snap.gen,
            });
        }
        s.touched |= 1 << t.slot;
        Ok(())
    }

    /// Bind every lease the candidate was armed with when the ticket began.
    pub fn touch_feature(&mut self, t: &Ticket, f: FeatureId) -> Result<(), Fault> {
        self.live(t.ledger, t.slot, t.serial)?;
        if !t.candidate(f) {
            return Err(Fault::NotArmed);
        }
        let mut stale = None;
        for s in &mut self.slots {
            let Some((feature, armed)) = s.feature else {
                continue;
            };
            if feature != f.0 || armed > t.epoch || s.retiring.is_some_and(|a| a < t.serial) {
                continue;
            }
            if !s.bind.matches(&t.snap) {
                stale = Some(s.bind);
                break;
            }
            s.touched |= 1 << t.slot;
        }
        match stale {
            Some(bind) => {
                self.stale_rejected += 1;
                Err(Fault::Stale {
                    bind,
                    gen: t.snap.gen,
                })
            }
            None => Ok(()),
        }
    }

    /// The command buffer was committed. It can no longer bind anything.
    pub fn submit(&mut self, t: Ticket) -> Result<Pending, Fault> {
        let i = self.live(t.ledger, t.slot, t.serial)?;
        if let Some(l) = &mut self.tickets[i] {
            l.submitted = true;
        }
        Ok(Pending {
            ledger: t.ledger,
            serial: t.serial,
            slot: t.slot,
            kind: t.kind,
            gen: t.snap.gen,
            on: t.on,
            probation: t.probation,
        })
    }

    fn close(&mut self, i: usize) {
        self.tickets[i] = None;
        for s in &mut self.slots {
            s.touched &= !(1 << i);
        }
    }

    /// The command buffer was never committed (no drawable). Not a fault.
    pub fn cancel(&mut self, t: Ticket) -> Result<(), Fault> {
        let i = self.live(t.ledger, t.slot, t.serial)?;
        self.close(i);
        Ok(())
    }

    /// The committed command buffer reached Completed or Error. A ticket this
    /// ledger does not know changes nothing.
    pub fn end(&mut self, p: Pending, outcome: Outcome) -> Result<Verdict, Fault> {
        let i = self.live(p.ledger, p.slot, p.serial)?;
        let covered = !self.coverage || self.covers(i);
        self.close(i);
        if outcome == Outcome::GpuError {
            self.gpu_errors += 1;
        }
        let current = self.seen.is_some_and(|s| s.gen == p.gen);
        let condemned = p.kind == Kind::Frame
            && (self.rollback_pending == Some(p.gen) || self.must_rebuild == Some(p.gen));
        // Probation is what the ledger knows, not what the caller declared.
        let unproven = self.proven != Some(p.gen);
        if p.kind == Kind::Frame && p.probation != unproven {
            self.probation_mismatch += 1;
        }
        Ok(match (p.kind, outcome) {
            (Kind::Frame, Outcome::Suspended) => Verdict::Done,
            (_, Outcome::Suspended) => Verdict::NotProduced,
            // This commit is already being rolled back. Neither a late
            // success nor a second failure of it decides anything.
            _ if condemned => Verdict::Late,
            (Kind::Frame, Outcome::Completed) => {
                self.cooling = self.cooling.saturating_sub(1);
                let first =
                    current && unproven && covered && self.settling.map(|s| s.0) != Some(p.gen);
                if first {
                    self.settling = Some((p.gen, self.serial));
                }
                let window = self
                    .settling
                    .filter(|s| current && unproven && s.0 == p.gen);
                let out = window.is_some_and(|(gen, w)| {
                    self.tickets
                        .iter()
                        .flatten()
                        .any(|l| l.kind == Kind::Frame && l.gen == gen && l.serial <= w)
                });
                if current && unproven && window.is_none() {
                    self.uncovered += 1;
                    Verdict::Unproven
                } else if out && first {
                    Verdict::Passed
                } else if out {
                    Verdict::Done
                } else if current && unproven {
                    self.settling = None;
                    self.proven = Some(p.gen);
                    self.good = self.seen;
                    Verdict::Confirmed
                } else {
                    Verdict::Done
                }
            }
            (_, Outcome::Completed) => Verdict::Done,
            // The commit this frame drew is no longer in use. Its failure
            // says nothing about what is in use now.
            (Kind::Frame, Outcome::GpuError) if !current => Verdict::Late,
            (Kind::Frame, Outcome::GpuError)
                if unproven
                    && self
                        .good
                        .is_some_and(|g| g.gen != p.gen && self.proven == Some(g.gen)) =>
            {
                self.rollback_pending = Some(p.gen);
                self.settling = None;
                // Only what came in with the failed snapshot is suspect.
                for f in 0..self.features.len() {
                    if p.on >> f & 1 == 1 && self.features[f].armed_gen == p.gen {
                        self.drop_feature(f, Cause::RolledBack);
                    }
                }
                Verdict::Rollback
            }
            (Kind::Frame, Outcome::GpuError) => {
                // The error cannot be attributed, so every candidate that ran goes.
                for f in 0..self.features.len() {
                    if p.on >> f & 1 == 1 {
                        self.drop_feature(f, Cause::GpuError);
                    }
                }
                if unproven {
                    // Never proven and nothing proven behind it: seal it.
                    self.must_rebuild = Some(p.gen);
                    self.settling = None;
                    Verdict::RebuildRequired
                } else {
                    Verdict::Sticky
                }
            }
            (_, Outcome::GpuError) => Verdict::JobFailed,
        })
    }

    /// Build jobs, encoding or committed, opened with this tag. Frames are
    /// not counted: a frame on a later commit can still use an inherited
    /// part, so ask `lease_in_flight` about resources.
    pub fn jobs_in_flight(&self, tag: u64) -> usize {
        self.tickets
            .iter()
            .flatten()
            .filter(|l| l.kind == Kind::Build && l.tag == tag)
            .count()
    }

    pub fn feature_with(
        &mut self,
        name: &'static str,
        priority: Priority,
    ) -> Result<FeatureId, Fault> {
        if let Some(i) = self.features.iter().position(|s| s.name == name) {
            return Ok(FeatureId(i as u8));
        }
        if self.features.len() >= MAX_FEATURES {
            return Err(Fault::TooManyFeatures);
        }
        self.features.push(Switch {
            name,
            priority,
            state: State::Off,
            sticky: None,
            armed_gen: 0,
            falls: 0,
        });
        Ok(FeatureId(self.features.len() as u8 - 1))
    }

    pub fn feature(&mut self, name: &'static str) -> Result<FeatureId, Fault> {
        self.feature_with(name, Priority::Normal)
    }

    pub fn state(&self, f: FeatureId) -> State {
        self.features[f.0 as usize].state
    }

    fn retire_feature_leases(&mut self, i: usize) {
        let after = self.serial;
        for s in &mut self.slots {
            if s.feature.is_some_and(|f| f.0 as usize == i) {
                s.retiring.get_or_insert(after);
            }
        }
    }

    fn drop_feature(&mut self, i: usize, cause: Cause) {
        self.retire_feature_leases(i);
        let s = &mut self.features[i];
        if matches!(s.state, State::On(_)) {
            self.epoch += 1;
            if cause == Cause::Stale {
                self.stale_drops += 1;
            } else {
                s.falls += 1;
                self.fault_fallbacks += 1;
            }
        }
        s.state = State::Failed(cause);
        if cause.sticky() {
            s.sticky = Some(cause);
        }
    }

    /// The candidate cannot be trusted. Tickets already begun keep what they
    /// froze. The next frame takes the original path.
    pub fn fail(&mut self, f: FeatureId, cause: Cause) {
        self.drop_feature(f.0 as usize, cause);
    }

    fn feature_bytes(&self, i: usize) -> Bytes {
        self.held(|s| s.retiring.is_none() && s.feature.is_some_and(|f| f.0 as usize == i))
    }

    /// Memory pressure, by level. The level only rises here; `relax` lowers
    /// it. Returns leases the caller must cancel and retire.
    ///
    /// No level ever returns a core part that the snapshot in use or the
    /// last good snapshot references.
    ///
    /// * `Trim`: idle scratch only. Nothing running is touched.
    /// * `Shed`: also drops running candidates, lowest priority first and
    ///   largest first within a priority, until the books are at or under
    ///   `Limits::shed_to`. `Critical` candidates stay. Unarmed candidate
    ///   tables and all scratch are returned.
    /// * `Emergency`: drops every candidate and returns everything that is
    ///   not resident and not an active core part.
    pub fn pressure(&mut self, level: Level) -> Vec<LeaseId> {
        self.level = self.level.max(level);
        self.cooling = self.limits.cooldown;
        // Act at the level now in force, not at the one just asked for.
        let level = self.level;
        if level >= Level::Shed {
            let mut order: Vec<usize> = (0..self.features.len())
                .filter(|&i| matches!(self.features[i].state, State::On(_)))
                .filter(|&i| {
                    level == Level::Emergency || self.features[i].priority < Priority::Critical
                })
                .collect();
            order.sort_by_key(|&i| {
                (
                    self.features[i].priority,
                    std::cmp::Reverse(self.feature_bytes(i)),
                )
            });
            for i in order {
                let live = self.held(|s| s.retiring.is_none());
                if level == Level::Shed && live <= self.limits.shed_to {
                    break;
                }
                self.drop_feature(i, Cause::MemoryWarning);
            }
        }
        self.slots
            .iter()
            .filter(|s| s.retiring.is_none() && !self.active(s))
            .filter(|s| match (level, s.class) {
                (_, Class::Resident) => false,
                (Level::Normal, _) => false,
                (Level::Trim, class) => class == Class::Transient && s.touched == 0,
                (Level::Shed, Class::Snapshot) => false,
                (Level::Shed, Class::Generation) => s.feature.is_none(),
                _ => true,
            })
            .map(|s| LeaseId(s.id))
            .collect()
    }

    /// Step down one level. Refused until `Limits::cooldown` frames have
    /// completed since the last `pressure` call or the last step.
    pub fn relax(&mut self) -> Result<Level, Fault> {
        if self.cooling > 0 {
            return Err(Fault::Cooling {
                frames: self.cooling,
            });
        }
        self.level = match self.level {
            Level::Emergency => Level::Shed,
            Level::Shed => Level::Trim,
            _ => Level::Normal,
        };
        if self.level > Level::Normal {
            self.cooling = self.limits.cooldown;
        }
        Ok(self.level)
    }

    /// Phase change. `Launch` cannot be re-entered. Flight cannot start while
    /// meter bytes or meter jobs exist. The meter cannot open while frames or
    /// builds are in flight. `Quiesce` is only for a core edit that was
    /// refused memory, and only once no frame is in flight.
    pub fn enter(&mut self, to: Phase) -> Result<(), Fault> {
        let bytes = self.held(|s| s.class == Class::OnDemand);
        let frames = self.count(|k| k == Kind::Frame);
        let builds = self.count(|k| k == Kind::Build);
        let meters = self.count(|k| k == Kind::Meter);
        let busy = |jobs| {
            Err(Fault::Busy {
                bytes,
                frames,
                jobs,
            })
        };
        match to {
            Phase::Launch if self.phase != Phase::Launch => {
                return Err(Fault::WrongPhase { phase: self.phase });
            }
            Phase::Flight | Phase::Launch if bytes > 0 || meters > 0 => return busy(meters),
            Phase::Meter if self.limits.normal => return Err(Fault::Normal),
            Phase::Meter if frames > 0 || builds > 0 => return busy(builds),
            Phase::Quiesce if self.phase != Phase::Flight => {
                return Err(Fault::WrongPhase { phase: self.phase });
            }
            Phase::Quiesce if !self.starved => return Err(Fault::NotStarved),
            Phase::Quiesce if frames > 0 => return busy(builds),
            _ => {}
        }
        if self.phase == Phase::Quiesce || to == Phase::Quiesce {
            self.starved = false;
        }
        self.phase = to;
        Ok(())
    }

    /// A core edit was refused memory since the last `Quiesce`.
    pub fn starved(&self) -> bool {
        self.starved
    }

    /// Record one `new_library_with_source` result for an application library
    /// (0 raster, 1 hardware, 2 daylight, 3 clear_dusk, 4 nocturnal, 5 night).
    /// One attempt per origin: the arm's variant first if it has one, then A.
    pub fn library(&mut self, id: u8, origin: &str, sha: &str, ok: bool) -> Result<(), Fault> {
        let i = id as usize;
        if i >= LIBRARIES {
            return Err(Fault::LibraryId(id));
        }
        if self.phase != Phase::Launch {
            return Err(Fault::LibraryLate {
                id,
                phase: self.phase,
            });
        }
        let variant = origin != "A";
        let legal = !self.limits.normal && self.limits.variant && origin == self.limits.arm;
        if variant && (!legal || id == 0) {
            return Err(Fault::LibraryOrigin { id });
        }
        let lib = &mut self.libraries[i];
        if lib
            .frozen
            .as_ref()
            .is_some_and(|f| f.0 != origin || f.1 != sha)
        {
            return Err(Fault::LibraryDrift { id });
        }
        let repeated = lib.tried.iter().any(|o| o == origin);
        if lib.frozen.is_some() || repeated || (variant && !lib.tried.is_empty()) {
            return Err(Fault::LibraryRetry { id });
        }
        lib.tried.push(origin.to_owned());
        if ok {
            lib.frozen = Some((origin.to_owned(), sha.to_owned()));
        } else {
            lib.failed += 1;
        }
        Ok(())
    }

    /// Live leases that no current or future snapshot can reference.
    pub fn behind(&self) -> Vec<LeaseId> {
        self.slots
            .iter()
            .filter(|s| self.is_behind(s))
            .map(|s| LeaseId(s.id))
            .collect()
    }

    /// Steady state: no scratch, nothing waiting to be freed, nothing left
    /// from an older snapshot, no meter memory outside the meter.
    pub fn settled(&self) -> Result<(), Fault> {
        let transient = self.held(|s| s.class == Class::Transient && s.retiring.is_none());
        let retiring = self.held(|s| s.retiring.is_some());
        let behind = self.held(|s| self.is_behind(s));
        let on_demand = match self.phase {
            Phase::Meter => 0,
            _ => self.held(|s| s.class == Class::OnDemand),
        };
        if transient > 0 || retiring > 0 || behind > 0 || on_demand > 0 {
            return Err(Fault::Unsettled {
                transient,
                retiring,
                behind,
                on_demand,
            });
        }
        Ok(())
    }

    pub fn report(&self) -> Report {
        let rt = &self.libraries[1..];
        let mut origins: Vec<&str> = rt
            .iter()
            .filter_map(|l| l.frozen.as_ref())
            .map(|f| f.0.as_str())
            .collect();
        let off_arm = self.limits.variant && origins.iter().any(|o| *o != self.limits.arm);
        let unregistered = self.limits.variant && origins.is_empty();
        origins.sort_unstable();
        origins.dedup();
        let mixed = origins.len() > 1 || off_arm;
        let failed_compiles = self.libraries.iter().map(|l| u32::from(l.failed)).sum();
        Report {
            held: self.held(|_| true),
            peak: self.peak,
            launch_resident: self.launch_resident,
            transient: self.held(|s| s.class == Class::Transient && s.retiring.is_none()),
            retiring: self.held(|s| s.retiring.is_some()),
            behind: self.held(|s| self.is_behind(s)),
            denied: self.denied,
            stale_rejected: self.stale_rejected,
            level: self.level,
            stale_drops: self.stale_drops,
            fault_fallbacks: self.fault_fallbacks,
            gpu_errors: self.gpu_errors,
            owners: self
                .owner_peak
                .iter()
                .map(|&(o, peak)| (o.0, self.held(|s| s.owner == o), peak))
                .collect(),
            features: self
                .features
                .iter()
                .map(|s| (s.name, s.state, s.falls))
                .collect(),
            libraries: self
                .libraries
                .iter()
                .enumerate()
                .filter(|(_, l)| !l.tried.is_empty())
                .map(|(i, l)| {
                    let origin = l.frozen.as_ref().map_or("-", |f| f.0.as_str());
                    (i as u8, origin.to_owned(), l.tried.len() as u8)
                })
                .collect(),
            mixed,
            failed_compiles,
            run_valid: !mixed
                && !unregistered
                && failed_compiles == 0
                && self.gpu_errors == 0
                && self.fault_fallbacks == 0,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const MIB: Bytes = 1 << 20;
    const SCENE: Owner = Owner("scene");
    const DIR: Owner = Owner("solar07.dir");
    const BUILD: Owner = Owner("solar07.build");
    const METER: Owner = Owner("meter");
    // C05 `Part as u8` and `Domain as u8`.
    const GEOMETRY: u8 = 0;
    const RT: u8 = 1;
    const SHADOW: u8 = 3;
    const SEGMENTS: u8 = 6;
    const LIGHT: u8 = 1;
    const RESIDENT: u8 = 2;

    fn limits(arm: &'static str) -> Limits {
        Limits {
            normal: false,
            arm,
            variant: matches!(arm, "G" | "GS" | "FS" | "F" | "F2" | "GP"),
            peak: 64 * MIB,
            shed_to: 40 * MIB,
            owners: vec![
                (SCENE, 56 * MIB),
                (DIR, 8 * MIB),
                (BUILD, 16 * MIB),
                (METER, 24 * MIB),
            ],
            in_flight: 3,
            touch_reclaim: true,
            cooldown: 0,
        }
    }
    /// Commit `gen`. Geometry-dependent parts were delivered by commit `geom`,
    /// light-dependent parts by commit `light`.
    fn snap(gen: u64, geom: u64, light: u64) -> Snap {
        Snap {
            gen,
            vv: [geom, light, 1],
            parts: [geom, geom, geom, light, light, geom, geom, 0],
        }
    }
    /// The shipped configuration: a frame proves a commit only by binding it.
    fn strict(arm: &'static str) -> Ledger {
        let mut l = Ledger::new(limits(arm));
        l.advance(&snap(1, 1, 1)).unwrap();
        l.enter(Phase::Flight).unwrap();
        l
    }
    /// For the tests of other rules, whose frames bind no resources.
    fn flying(arm: &'static str) -> Ledger {
        let mut l = strict(arm);
        l.without_coverage();
        l
    }
    fn sun_table(geom: u64, light: u64) -> Bind {
        Bind::part(RT, geom).and(Bind::domain(LIGHT, light))
    }
    fn ids(released: Vec<Released>) -> Vec<LeaseId> {
        released.into_iter().map(|r| r.id).collect()
    }
    /// One completed frame on `s`.
    fn frame(l: &mut Ledger, s: &Snap, probation: bool, outcome: Outcome) -> Verdict {
        let t = l.begin_frame(s, probation).unwrap();
        let p = l.submit(t).unwrap();
        l.end(p, outcome).unwrap()
    }
    fn core(l: &mut Ledger, part: u8, gen: u64, mib: u64) -> Lease {
        l.admit(
            SCENE,
            Class::Snapshot,
            mib * MIB,
            Bind::part(part, gen),
            Track::Touch,
        )
        .unwrap()
    }
    fn table(l: &mut Ledger, bind: Bind) -> Lease {
        l.admit(DIR, Class::Generation, MIB, bind, Track::Touch)
            .unwrap()
    }

    #[test]
    fn normal_launch_holds_nothing() {
        let mut l = Ledger::new(Limits {
            normal: true,
            ..limits("A")
        });
        for class in [
            Class::Resident,
            Class::Snapshot,
            Class::Generation,
            Class::Transient,
        ] {
            let refused = l.admit(DIR, class, 1, Bind::part(RT, 1), Track::Touch);
            assert_eq!(refused.unwrap_err(), Fault::Normal);
        }
        assert_eq!(l.enter(Phase::Meter), Err(Fault::Normal));
        l.library(1, "A", "x", true).unwrap();
        let f = l.feature("solar07.day").unwrap();
        let s = snap(1, 1, 1);
        l.advance(&s).unwrap();
        assert_eq!(l.arm(f, Bind::NONE, Vec::new()), Err(Fault::Normal));
        assert!(!l.begin_frame(&s, false).unwrap().candidate(f));
        let r = l.report();
        assert_eq!(
            (r.held, r.peak, r.launch_resident, r.run_valid),
            (0, 0, 0, true)
        );
    }

    #[test]
    fn caps_classes_and_phases() {
        let mut l = flying("G");
        assert!(matches!(
            l.admit(Owner("hiz"), Class::Transient, 1, Bind::NONE, Track::Touch),
            Err(Fault::OverOwner { cap: 0, .. })
        ));
        let unbound = l.admit(DIR, Class::Generation, MIB, Bind::NONE, Track::Touch);
        assert_eq!(unbound.unwrap_err(), Fault::Unbound);
        // A core part names its part version, not just a domain.
        let loose = l.admit(
            SCENE,
            Class::Snapshot,
            MIB,
            Bind::domain(LIGHT, 1),
            Track::Touch,
        );
        assert_eq!(loose.unwrap_err(), Fault::Unbound);
        assert_eq!(
            l.enter(Phase::Launch),
            Err(Fault::WrongPhase {
                phase: Phase::Flight
            })
        );
        let mut big = Ledger::new(Limits {
            peak: u64::MAX,
            owners: vec![(DIR, u64::MAX)],
            ..limits("G")
        });
        let _kept = big
            .admit(DIR, Class::Generation, 100, Bind::part(RT, 1), Track::Touch)
            .unwrap();
        let huge = big.admit(
            DIR,
            Class::Generation,
            u64::MAX,
            Bind::part(RT, 1),
            Track::Touch,
        );
        assert_eq!(huge.unwrap_err(), Fault::Overflow);
        let s = snap(1, 1, 1);
        let frames: Vec<_> = (0..3).map(|_| l.begin_frame(&s, false).unwrap()).collect();
        assert_eq!(l.begin_frame(&s, false).unwrap_err(), Fault::TooManyFrames);
        let jobs: Vec<_> = (0..5)
            .map(|_| l.begin_job(Job::Build, 9).unwrap())
            .collect();
        assert_eq!(
            l.begin_job(Job::Build, 9).unwrap_err(),
            Fault::TooManyTickets
        );
        assert_eq!(l.jobs_in_flight(9), 5);
        for t in frames.into_iter().chain(jobs) {
            l.cancel(t).unwrap();
        }
    }

    #[test]
    fn c06_r2_02_pressure_never_asks_for_the_snapshot_in_use() {
        let mut l = flying("G");
        let s1 = snap(1, 1, 1);
        let rt1 = core(&mut l, RT, 1, 20);
        let geo1 = core(&mut l, GEOMETRY, 1, 10);
        let sun = l.feature_with("solar07.dusk", Priority::Normal).unwrap();
        let seg = l.feature_with("segments", Priority::Critical).unwrap();
        let spec = l.feature_with("hiz", Priority::Speculative).unwrap();
        let big = l
            .admit(
                DIR,
                Class::Generation,
                6 * MIB,
                sun_table(1, 1),
                Track::Touch,
            )
            .unwrap();
        l.arm(sun, sun_table(1, 1), vec![big]).unwrap();
        let small = table(&mut l, Bind::part(SEGMENTS, 1));
        let small_id = small.id();
        l.arm(seg, Bind::part(SEGMENTS, 1), vec![small]).unwrap();
        l.arm(spec, Bind::NONE, Vec::new()).unwrap();
        // Commit 2 is being built next to the live snapshot.
        let rt2 = core(&mut l, RT, 2, 20);
        let scratch = l
            .admit(BUILD, Class::Transient, 4 * MIB, Bind::NONE, Track::Touch)
            .unwrap();
        let unarmed = table(&mut l, sun_table(2, 2));
        assert_eq!(l.report().held, 62 * MIB);

        // Trim: idle scratch only, nothing running changes.
        assert_eq!(l.pressure(Level::Trim), vec![scratch.id()]);
        assert_eq!(l.state(sun), State::On(sun_table(1, 1)));
        assert_eq!(
            l.arm(spec, Bind::NONE, Vec::new()),
            Err(Fault::Pressure(Level::Trim))
        );

        // Shed: lowest priority first, then largest, until under shed_to.
        // The zero-byte speculative one goes, then the 6 MiB table. Critical stays.
        assert_eq!(l.pressure(Level::Shed), vec![scratch.id(), unarmed.id()]);
        assert_eq!(l.state(spec), State::Failed(Cause::MemoryWarning));
        assert_eq!(l.state(sun), State::Failed(Cause::MemoryWarning));
        assert_eq!(l.state(seg), State::On(Bind::part(SEGMENTS, 1)));

        // Emergency: every candidate, and the half-built commit. Never the
        // parts frames are drawing with.
        assert_eq!(
            l.pressure(Level::Emergency),
            vec![rt2.id(), scratch.id(), unarmed.id()]
        );
        assert_eq!(l.state(seg), State::Failed(Cause::MemoryWarning));
        assert_eq!(l.retire_id(rt1.id()), Err(Fault::Active));
        assert_eq!(l.retire(geo1), Err(Fault::Active));
        for lease in [rt2, scratch, unarmed] {
            l.retire(lease).unwrap();
        }
        // The frame after the warning still draws the whole old snapshot.
        let t = l.begin_frame(&s1, false).unwrap();
        l.touch(&t, rt1.id()).unwrap();
        assert_eq!(l.touch(&t, small_id), Err(Fault::Retired));
        l.cancel(t).unwrap();
        l.collect();
        assert_eq!(l.report().held, 30 * MIB);
        let refused = l.admit(BUILD, Class::Transient, MIB, Bind::NONE, Track::Touch);
        assert_eq!(refused.unwrap_err(), Fault::Pressure(Level::Emergency));
        assert_eq!(l.report().fault_fallbacks, 3);
    }

    #[test]
    fn c06_r2_03_one_transaction_switches_snapshot_and_candidates() {
        let mut l = Ledger::new(limits("VS"));
        let f = l.feature("solar07.dusk").unwrap();
        let g = l.feature("hiz").unwrap();
        // Before the first snapshot nothing can be armed.
        let early = table(&mut l, sun_table(1, 1));
        assert_eq!(
            l.arm(f, sun_table(1, 1), vec![early]),
            Err(Fault::NoSnapshot)
        );
        let (s1, s2) = (snap(1, 1, 1), snap(2, 2, 2));
        l.advance(&s1).unwrap();
        l.enter(Phase::Flight).unwrap();
        let t1 = table(&mut l, sun_table(1, 1));
        l.arm(f, sun_table(1, 1), vec![t1]).unwrap();
        l.arm(g, Bind::part(RT, 1), Vec::new()).unwrap();
        // A frame cannot run ahead of the transaction.
        assert_eq!(
            l.begin_frame(&s2, false).unwrap_err(),
            Fault::NotAdvanced { have: 2, seen: 1 }
        );

        // A bad entry fails the whole transaction: snapshot and candidates stay.
        let t2 = table(&mut l, sun_table(2, 2));
        let wrong = vec![Rearm {
            feature: f,
            bind: sun_table(1, 1),
            leases: vec![t2],
        }];
        assert!(matches!(
            l.advance_with(&s2, How::Publish, wrong),
            Err(Fault::Stale { .. })
        ));
        assert_eq!(l.state(f), State::On(sun_table(1, 1)));
        assert!(l.begin_frame(&s1, false).is_ok_and(|t| l.cancel(t).is_ok()));

        // The edit: new snapshot and the rebuilt table in one step.
        let t2 = table(&mut l, sun_table(2, 2));
        let t2_id = t2.id();
        let rearm = vec![Rearm {
            feature: f,
            bind: sun_table(2, 2),
            leases: vec![t2],
        }];
        l.advance_with(&s2, How::Publish, rearm).unwrap();
        assert_eq!(l.state(f), State::On(sun_table(2, 2)));
        // The one that brought nothing new is off, and that is not a fault.
        assert_eq!(l.state(g), State::Failed(Cause::Stale));
        let r = l.report();
        assert_eq!(
            (r.stale_drops, r.fault_fallbacks, r.features[0].2),
            (1, 0, 0)
        );
        // Saying it again changes nothing.
        l.advance(&s2).unwrap();
        l.advance_with(&s2, How::Publish, Vec::new()).unwrap();
        assert_eq!(l.report(), r);
        let t = l.begin_frame(&s2, false).unwrap();
        assert!(t.candidate(f) && !t.candidate(g));
        l.touch(&t, t2_id).unwrap();
        l.touch_feature(&t, f).unwrap();
        l.cancel(t).unwrap();
        assert_eq!(l.collect().len(), 3);
        // A late arm on the same snapshot is the same transaction.
        l.arm(g, Bind::part(RT, 2), Vec::new()).unwrap();
        assert!(l.report().run_valid);
    }

    #[test]
    fn c06_r2_04_retire_by_handle_and_by_part_version() {
        let mut l = flying("G");
        let s1 = snap(1, 1, 1);
        let rt1 = core(&mut l, RT, 1, 20);
        let shadow1 = core(&mut l, SHADOW, 1, 2);
        let seg = l.feature("segments").unwrap();
        let mask = table(&mut l, Bind::part(SEGMENTS, 1));
        let mask_id = mask.id();
        // `arm` keeps the lease; the id is enough to retire it later.
        l.arm(seg, Bind::part(SEGMENTS, 1), vec![mask]).unwrap();
        assert_eq!(
            frame(&mut l, &s1, false, Outcome::Completed),
            Verdict::Confirmed
        );

        // Relight: commit 2 inherits BLAS and segments from commit 1.
        let s2 = snap(2, 1, 2);
        let shadow2 = core(&mut l, SHADOW, 2, 2);
        let build = l.begin_job(Job::Build, 2).unwrap();
        l.touch(&build, shadow2.id()).unwrap();
        let build = l.submit(build).unwrap();
        assert_eq!(l.jobs_in_flight(2), 1);
        assert_eq!(l.end(build, Outcome::Completed), Ok(Verdict::Done));
        l.advance(&s2).unwrap();
        assert_eq!(l.state(seg), State::On(Bind::part(SEGMENTS, 1)));
        let b = l.begin_frame(&s2, true).unwrap();
        l.touch(&b, rt1.id()).unwrap();
        let b = l.submit(b).unwrap();
        // The frame carries commit 2, yet it is tracing the commit-1 BLAS.
        assert_eq!(l.jobs_in_flight(1), 0);
        assert!(l.lease_in_flight(rt1.id()));
        // Until a frame proves commit 2, commit 1 is the last good snapshot.
        assert!(l.retire_part(SHADOW, 1).retired.is_empty());
        assert_eq!(l.end(b, Outcome::Completed), Ok(Verdict::Confirmed));
        // C05 take_retired() -> Retired { Shadow, 1 }.
        assert_eq!(l.retire_part(SHADOW, 1).retired, vec![shadow1.id()]);
        assert!(
            l.retire_part(RT, 1).retired.is_empty(),
            "inherited, still in use"
        );
        assert_eq!(ids(l.collect()), vec![shadow1.id()]);
        // Retiring a running candidate's part switches the candidate off.
        assert_eq!(l.retire_part(SEGMENTS, 1).retired, vec![mask_id]);
        assert_eq!(l.state(seg), State::Failed(Cause::Stale));
        assert_eq!(l.collect().len(), 1);
        assert!(!l.lease_in_flight(rt1.id()));
        l.settled().unwrap();
    }

    #[test]
    fn c06_r2_05_a_fallback_or_a_gpu_error_invalidates_the_run() {
        // A candidate falls back in mid flight.
        let mut l = flying("VS");
        for id in 0..=4 {
            assert_eq!(
                l.library(id, "A", "s", true),
                Err(Fault::LibraryLate {
                    id,
                    phase: Phase::Flight
                })
            );
        }
        let f = l.feature("segments").unwrap();
        l.arm(f, Bind::NONE, Vec::new()).unwrap();
        assert!(l.report().run_valid);
        l.fail(f, Cause::Bounds);
        let r = l.report();
        assert_eq!((r.fault_fallbacks, r.run_valid), (1, false));
        // A build job fails on the GPU.
        let mut l = flying("VS");
        let job = l.begin_job(Job::Build, 2).unwrap();
        let job = l.submit(job).unwrap();
        assert_eq!(l.end(job, Outcome::GpuError), Ok(Verdict::JobFailed));
        let r = l.report();
        assert_eq!((r.gpu_errors, r.run_valid), (1, false));
        // A variant arm that never registered a library proves nothing.
        assert!(!Ledger::new(limits("G")).report().run_valid);
        // Libraries: one attempt per origin, partial fallback is mixed.
        let mut g = Ledger::new(limits("G"));
        g.library(0, "A", "r", true).unwrap();
        g.library(1, "G", "h", true).unwrap();
        assert!(g.report().run_valid);
        assert_eq!(
            g.library(1, "A", "h0", true),
            Err(Fault::LibraryDrift { id: 1 })
        );
        g.library(2, "G", "d", false).unwrap();
        assert_eq!(
            g.library(2, "G", "d", true),
            Err(Fault::LibraryRetry { id: 2 })
        );
        g.library(2, "A", "d0", true).unwrap();
        let r = g.report();
        assert_eq!((r.mixed, r.failed_compiles, r.run_valid), (true, 1, false));
        assert!(r.to_string().ends_with("lib0=Ax1 lib1=Gx1 lib2=Ax2"), "{r}");
        let mut a = Ledger::new(limits("A"));
        a.library(1, "A", "h", false).unwrap();
        assert_eq!(
            a.library(1, "A", "h", true),
            Err(Fault::LibraryRetry { id: 1 })
        );
        assert_eq!(
            a.library(2, "G", "d", true),
            Err(Fault::LibraryOrigin { id: 2 })
        );
    }

    #[test]
    fn c06_r2_07_a_snapshot_must_be_well_formed_and_built_from_published_parts() {
        let mut l = Ledger::new(limits("G"));
        assert!(matches!(
            l.advance(&Snap::default()),
            Err(Fault::BadSnapshot(_))
        ));
        // The first snapshot cannot inherit.
        assert!(matches!(
            l.advance(&snap(2, 1, 2)),
            Err(Fault::BadSnapshot(_))
        ));
        let s2 = Snap {
            gen: 2,
            vv: [1, 1, 1],
            parts: [2, 2, 2, 2, 2, 2, 2, 0],
        };
        l.advance(&s2).unwrap();
        // Same commit number with the BLAS quietly dropped.
        let mut dropped = s2;
        dropped.parts[RT as usize] = 0;
        assert!(matches!(l.advance(&dropped), Err(Fault::BadSnapshot(_))));
        // A part version nobody published, a part from the future, an eighth part.
        let mut bad = Snap {
            gen: 3,
            vv: [1, 1, 1],
            parts: [2, 1, 2, 2, 2, 2, 2, 0],
        };
        assert!(matches!(l.advance(&bad), Err(Fault::BadSnapshot(_))));
        bad.parts[RT as usize] = 4;
        assert!(matches!(l.advance(&bad), Err(Fault::BadSnapshot(_))));
        bad.parts = [2, 2, 2, 2, 2, 2, 2, 3];
        assert!(matches!(l.advance(&bad), Err(Fault::BadSnapshot(_))));
        assert_eq!(
            l.advance(&snap(1, 1, 1)),
            Err(Fault::StaleSnapshot { have: 1, seen: 2 })
        );
        // Dropping a part in a new commit is a legal publication.
        let no_rt = Snap {
            gen: 3,
            vv: [1, 1, 1],
            parts: [2, 0, 2, 2, 2, 0, 2, 0],
        };
        l.advance(&no_rt).unwrap();

        // Keys and bindings.
        assert!(
            Bind::part(6, 1).valid() && !Bind::part(7, 1).valid() && !Bind::part(255, 1).valid()
        );
        assert!(!Bind::domain(3, 1).valid() && !Bind::part(RT, 0).valid());
        let three = Bind::part(RT, 2)
            .and(Bind::domain(LIGHT, 1))
            .and(Bind::domain(RESIDENT, 1));
        // C06-R2-09: the third item is kept, and it is checked.
        assert!(three.valid() && three.matches(&s2));
        let mut moved = s2;
        moved.vv[RESIDENT as usize] = 2;
        assert!(!three.matches(&moved));
        let four = three.and(Bind::part(SHADOW, 2));
        assert!(four.valid() && !four.and(Bind::part(GEOMETRY, 2)).valid());
        let mut l = flying("G");
        let over = four.and(Bind::part(GEOMETRY, 2));
        let refused = l.admit(DIR, Class::Generation, MIB, over, Track::Touch);
        assert_eq!(refused.unwrap_err(), Fault::BadBind);
    }

    #[test]
    fn jc_r2_02_probation_confirms_or_rolls_back_without_killing_the_innocent() {
        let mut l = flying("G");
        let s1 = snap(1, 1, 1);
        let rt1 = core(&mut l, RT, 1, 20);
        let steady = l.feature("segments").unwrap();
        l.arm(steady, Bind::NONE, Vec::new()).unwrap();
        let sun = l.feature("solar07.dusk").unwrap();
        assert_eq!(
            frame(&mut l, &s1, true, Outcome::Completed),
            Verdict::Confirmed
        );
        assert_eq!(frame(&mut l, &s1, false, Outcome::Completed), Verdict::Done);
        assert_eq!(l.last_good(), Some(s1));

        // Edit: commit 2 with a new BLAS and a sun table built for it.
        let s2 = snap(2, 2, 2);
        let rt2 = core(&mut l, RT, 2, 20);
        let t2 = table(&mut l, sun_table(2, 2));
        let rearm = vec![Rearm {
            feature: sun,
            bind: sun_table(2, 2),
            leases: vec![t2],
        }];
        l.advance_with(&s2, How::Publish, rearm).unwrap();
        // The old BLAS is the way back. It cannot be retired yet.
        assert_eq!(l.retire_id(rt1.id()), Err(Fault::Active));
        assert!(l.pressure(Level::Trim).is_empty());
        // Background error on the probation frame decides nothing.
        assert_eq!(frame(&mut l, &s2, true, Outcome::Suspended), Verdict::Done);
        assert_eq!(l.last_good(), Some(s1));
        // The first real frame on commit 2 fails on the GPU.
        assert_eq!(
            frame(&mut l, &s2, true, Outcome::GpuError),
            Verdict::Rollback
        );
        assert_eq!(l.state(sun), State::Failed(Cause::RolledBack));
        assert_eq!(l.state(steady), State::On(Bind::NONE));

        // C05 re-issues the last good parts as commit 3.
        let s3 = Snap {
            gen: 3,
            vv: [3, 3, 1],
            parts: s1.parts,
        };
        let forged = Snap {
            parts: s2.parts,
            ..s3
        };
        assert!(matches!(
            l.advance_with(&forged, How::Rollback, Vec::new()),
            Err(Fault::BadSnapshot(_))
        ));
        l.advance_with(&s3, How::Rollback, Vec::new()).unwrap();
        assert_eq!(l.last_good(), Some(s3));
        // The failed commit's BLAS can go. The restored one cannot.
        assert_eq!(l.retire_part(RT, 2).retired, vec![rt2.id()]);
        assert_eq!(l.retire_id(rt1.id()), Err(Fault::Active));
        let t = l.begin_frame(&s3, false).unwrap();
        assert!(t.candidate(steady) && !t.candidate(sun));
        l.touch(&t, rt1.id()).unwrap();
        let p = l.submit(t).unwrap();
        assert_eq!(l.end(p, Outcome::Completed), Ok(Verdict::Done));
        assert_eq!(l.collect().len(), 2);
        // The rolled-back candidate may try again on a later commit.
        l.arm(sun, sun_table(1, 3), Vec::new()).unwrap();
        // A GPU error on a confirmed snapshot is not the edit's fault.
        assert_eq!(
            frame(&mut l, &s3, false, Outcome::GpuError),
            Verdict::Sticky
        );
        assert_eq!(
            l.arm(steady, Bind::NONE, Vec::new()),
            Err(Fault::Sticky(Cause::GpuError))
        );
        let r = l.report();
        assert_eq!(
            (r.gpu_errors, r.fault_fallbacks, r.run_valid),
            (2, 3, false)
        );
    }

    #[test]
    fn jc_r2_03_quiesce_is_a_low_memory_fallback_that_keeps_the_snapshot() {
        let limits_low = Limits {
            peak: 50 * MIB,
            shed_to: 30 * MIB,
            cooldown: 2,
            ..limits("G")
        };
        let mut l = Ledger::new(limits_low);
        l.without_coverage();
        let s1 = snap(1, 1, 1);
        l.advance(&s1).unwrap();
        l.enter(Phase::Flight).unwrap();
        let rt1 = core(&mut l, RT, 1, 20);
        let sun = l.feature("solar07.dusk").unwrap();
        let big = l
            .admit(
                DIR,
                Class::Generation,
                8 * MIB,
                sun_table(1, 1),
                Track::Touch,
            )
            .unwrap();
        l.arm(sun, sun_table(1, 1), vec![big]).unwrap();
        let scratch = l
            .admit(BUILD, Class::Transient, 8 * MIB, Bind::NONE, Track::Touch)
            .unwrap();
        assert_eq!(
            frame(&mut l, &s1, false, Outcome::Completed),
            Verdict::Confirmed
        );
        // The normal path never waits.
        assert_eq!(l.enter(Phase::Quiesce), Err(Fault::NotStarved));
        // A core edit does not fit next to the old snapshot.
        let rt2 = l.admit(
            SCENE,
            Class::Snapshot,
            20 * MIB,
            Bind::part(RT, 2),
            Track::Touch,
        );
        assert!(matches!(rt2, Err(Fault::OverPeak { .. })) && l.starved());
        let t = l.begin_frame(&s1, false).unwrap();
        assert!(matches!(
            l.enter(Phase::Quiesce),
            Err(Fault::Busy { frames: 1, .. })
        ));
        l.cancel(t).unwrap();
        l.enter(Phase::Quiesce).unwrap();
        assert!(l.begin_frame(&s1, false).is_err());
        // Clear what is not a snapshot. The snapshot itself stays.
        assert_eq!(l.pressure(Level::Shed), vec![scratch.id()]);
        assert_eq!(l.retire_id(rt1.id()), Err(Fault::Active));
        l.retire(scratch).unwrap();
        assert_eq!(l.collect().len(), 2);
        let rt2 = l
            .admit(
                SCENE,
                Class::Snapshot,
                20 * MIB,
                Bind::part(RT, 2),
                Track::Touch,
            )
            .unwrap();
        let build = l.begin_job(Job::Build, 2).unwrap();
        l.touch(&build, rt2.id()).unwrap();
        let build = l.submit(build).unwrap();
        l.end(build, Outcome::Completed).unwrap();
        let s2 = snap(2, 2, 2);
        l.advance(&s2).unwrap();
        l.enter(Phase::Flight).unwrap();
        assert!(!l.starved());
        // Stepping down waits for completed frames, one level at a time.
        assert_eq!(l.relax(), Err(Fault::Cooling { frames: 2 }));
        assert_eq!(
            frame(&mut l, &s2, true, Outcome::Completed),
            Verdict::Confirmed
        );
        frame(&mut l, &s2, false, Outcome::Completed);
        assert_eq!(l.relax(), Ok(Level::Trim));
        assert_eq!(l.relax(), Err(Fault::Cooling { frames: 2 }));
        frame(&mut l, &s2, false, Outcome::Completed);
        frame(&mut l, &s2, false, Outcome::Completed);
        assert_eq!(l.relax(), Ok(Level::Normal));
        assert_eq!(l.retire_part(RT, 1).retired, vec![rt1.id()]);
        assert_eq!(l.collect().len(), 1);
        l.settled().unwrap();

        // If even the quiesced build does not fit, the edit is refused and
        // the old snapshot is what remains.
        let mut small = Ledger::new(Limits {
            peak: 30 * MIB,
            ..limits("G")
        });
        small.advance(&s1).unwrap();
        small.enter(Phase::Flight).unwrap();
        let old = core(&mut small, RT, 1, 20);
        assert!(small
            .admit(
                SCENE,
                Class::Snapshot,
                20 * MIB,
                Bind::part(RT, 2),
                Track::Touch
            )
            .is_err());
        small.enter(Phase::Quiesce).unwrap();
        assert!(small
            .admit(
                SCENE,
                Class::Snapshot,
                20 * MIB,
                Bind::part(RT, 2),
                Track::Touch
            )
            .is_err());
        small.enter(Phase::Flight).unwrap();
        let t = small.begin_frame(&s1, false).unwrap();
        small.touch(&t, old.id()).unwrap();
    }

    #[test]
    fn meter_and_build_jobs_hold_what_they_bound() {
        let mut l = flying("G");
        let scene = table(&mut l, sun_table(1, 1));
        assert_eq!(
            l.begin_job(Job::Meter, 0).unwrap_err(),
            Fault::WrongPhase {
                phase: Phase::Flight
            }
        );
        l.enter(Phase::Meter).unwrap();
        let buffers = l
            .admit(METER, Class::OnDemand, 12 * MIB, Bind::NONE, Track::Touch)
            .unwrap();
        let blas = l
            .admit(METER, Class::OnDemand, 4 * MIB, Bind::NONE, Track::Whole)
            .unwrap();
        let job = l.begin_job(Job::Meter, 0).unwrap();
        l.touch(&job, buffers.id()).unwrap();
        l.touch(&job, blas.id()).unwrap();
        assert_eq!(
            l.touch(&job, scene.id()),
            Err(Fault::WrongClass(Class::Generation))
        );
        let job = l.submit(job).unwrap();
        assert_eq!(
            l.pressure(Level::Emergency),
            vec![scene.id(), buffers.id(), blas.id()]
        );
        l.retire(buffers).unwrap();
        l.retire(blas).unwrap();
        assert!(l.collect().is_empty());
        l.enter(Phase::Background).unwrap();
        assert_eq!(
            l.enter(Phase::Flight),
            Err(Fault::Busy {
                bytes: 16 * MIB,
                frames: 0,
                jobs: 1
            })
        );
        assert_eq!(l.end(job, Outcome::Suspended), Ok(Verdict::NotProduced));
        assert_eq!(l.collect().len(), 2);
        l.enter(Phase::Flight).unwrap();
        assert_eq!(l.relax(), Ok(Level::Shed));
        assert_eq!((l.relax(), l.relax()), (Ok(Level::Trim), Ok(Level::Normal)));
        let stage = l
            .admit(BUILD, Class::Transient, MIB, Bind::NONE, Track::Touch)
            .unwrap();
        let build = l.begin_job(Job::Build, 2).unwrap();
        l.touch(&build, stage.id()).unwrap();
        let build = l.submit(build).unwrap();
        l.retire(stage).unwrap();
        assert!(l.collect().is_empty());
        assert_eq!(
            l.enter(Phase::Meter),
            Err(Fault::Busy {
                bytes: 0,
                frames: 0,
                jobs: 1
            })
        );
        l.end(build, Outcome::Completed).unwrap();
        assert_eq!(l.collect().len(), 1);
        l.retire(scene).unwrap();
        l.collect();
        l.settled().unwrap();
    }

    #[test]
    fn a_lease_waits_only_for_the_submissions_that_bound_it() {
        for by_touch in [true, false] {
            let mut l = Ledger::new(Limits {
                touch_reclaim: by_touch,
                ..limits("G")
            });
            let s = snap(1, 1, 1);
            l.advance(&s).unwrap();
            let bound = table(&mut l, sun_table(1, 1));
            let unused = l
                .admit(BUILD, Class::Transient, MIB, Bind::NONE, Track::Touch)
                .unwrap();
            let (bound_id, unused_id) = (bound.id(), unused.id());
            let a = l.begin_frame(&s, false).unwrap();
            l.touch(&a, bound_id).unwrap();
            let a = l.submit(a).unwrap();
            let b = l.begin_frame(&s, false).unwrap();
            let b = l.submit(b).unwrap();
            l.retire(bound).unwrap();
            l.retire(unused).unwrap();
            let c = l.begin_frame(&s, false).unwrap();
            let first = ids(l.collect());
            l.end(a, Outcome::Completed).unwrap();
            let second = ids(l.collect());
            l.end(b, Outcome::Completed).unwrap();
            let third = ids(l.collect());
            if by_touch {
                // Never bound: at once. Bound by a: when a completes.
                assert_eq!(
                    (first, second, third),
                    (vec![unused_id], vec![bound_id], vec![])
                );
            } else {
                // Without proof, every earlier submission must end.
                assert_eq!(
                    (first, second, third),
                    (vec![], vec![], vec![bound_id, unused_id])
                );
            }
            assert_eq!(l.touch(&c, bound_id), Err(Fault::UnknownLease));
            l.cancel(c).unwrap();
        }
    }

    #[test]
    fn a_failure_never_changes_a_ticket_that_already_began() {
        let mut l = flying("G");
        let s = snap(1, 1, 1);
        let f = l.feature("solar07.dusk").unwrap();
        let t1 = table(&mut l, sun_table(1, 1));
        l.arm(f, sun_table(1, 1), vec![t1]).unwrap();
        // No drawable five times in a row: nothing leaks, nothing is disabled.
        for _ in 0..5 {
            let t = l.begin_frame(&s, false).unwrap();
            assert!(t.candidate(f));
            l.cancel(t).unwrap();
        }
        let a = l.begin_frame(&s, false).unwrap();
        // The main pass finds a bad index. Shadow and mirror of this frame
        // still use the table; the next frame does not.
        l.fail(f, Cause::Bounds);
        assert!(a.candidate(f));
        l.touch_feature(&a, f).unwrap();
        let b = l.begin_frame(&s, false).unwrap();
        assert!(!b.candidate(f));
        assert_eq!(l.touch_feature(&b, f), Err(Fault::NotArmed));
        assert_eq!(a.snap(), b.snap());
        let a = l.submit(a).unwrap();
        l.cancel(b).unwrap();
        assert!(l.collect().is_empty());
        // A ticket from another ledger changes nothing here.
        let mut other = flying("G");
        let foreign = other.begin_frame(&s, false).unwrap();
        let foreign = other.submit(foreign).unwrap();
        assert_eq!(l.end(foreign, Outcome::GpuError), Err(Fault::ForeignTicket));
        assert_eq!(l.report().gpu_errors, 0);
        l.end(a, Outcome::Completed).unwrap();
        assert_eq!(l.collect().len(), 1);
        let t2 = table(&mut l, sun_table(1, 1));
        l.arm(f, sun_table(1, 1), vec![t2]).unwrap();
        assert_eq!(
            l.report().features[0],
            ("solar07.dusk", State::On(sun_table(1, 1)), 1)
        );
    }

    #[test]
    fn c06_r3_01_under_pressure_forfeit_comes_before_retire_and_nothing_is_lost() {
        let mut l = flying("VS");
        let (s1, s2) = (snap(1, 1, 1), snap(2, 1, 2));
        let shadow1 = core(&mut l, SHADOW, 1, 2);
        assert_eq!(
            frame(&mut l, &s1, true, Outcome::Completed),
            Verdict::Confirmed
        );
        let shadow2 = core(&mut l, SHADOW, 2, 2);
        l.advance(&s2).unwrap();
        // Wrong order, retire first: nothing is retired and the caller is told.
        let early = l.retire_part(SHADOW, 1);
        assert_eq!(
            (early.retired.len(), early.refused),
            (0, vec![shadow1.id()])
        );
        // One call does both in the right order: forfeit, then retire.
        let now = l.forfeit_rollback(&[(SHADOW, 1)]);
        assert_eq!((now.retired, now.refused.len()), (vec![shadow1.id()], 0));
        assert_eq!(l.last_good(), Some(s2));
        assert_eq!(l.collect().len(), 1);
        // Commit 2 is kept already, proven or not. Its first completed frame
        // is still reported once, and a GPU error has nowhere to roll back to.
        assert_eq!(
            frame(&mut l, &s2, true, Outcome::Completed),
            Verdict::Confirmed
        );
        assert_eq!(frame(&mut l, &s2, true, Outcome::Completed), Verdict::Done);
        assert_eq!(frame(&mut l, &s2, true, Outcome::GpuError), Verdict::Sticky);
        assert_eq!(l.retire_id(shadow2.id()), Err(Fault::Active));
        // The next edit is not blocked.
        l.advance(&snap(3, 3, 3)).unwrap();
    }

    #[test]
    fn c06_r3_02_a_late_failure_of_an_old_commit_rolls_nothing_back() {
        let mut l = flying("VS");
        let (s1, s2) = (snap(1, 1, 1), snap(2, 2, 2));
        assert_eq!(
            frame(&mut l, &s1, true, Outcome::Completed),
            Verdict::Confirmed
        );
        l.advance(&s2).unwrap();
        // Two probation frames of commit 2 are in flight.
        let a = l.begin_frame(&s2, true).unwrap();
        let a = l.submit(a).unwrap();
        let b = l.begin_frame(&s2, true).unwrap();
        let b = l.submit(b).unwrap();
        assert_eq!(l.end(a, Outcome::GpuError), Ok(Verdict::Rollback));
        let s3 = Snap {
            gen: 3,
            vv: [3, 3, 1],
            parts: s1.parts,
        };
        l.advance_with(&s3, How::Rollback, Vec::new()).unwrap();
        // A new edit starts, with a candidate armed for it.
        let s4 = snap(4, 4, 4);
        let f = l.feature("segments").unwrap();
        let rearm = vec![Rearm {
            feature: f,
            bind: Bind::part(RT, 4),
            leases: Vec::new(),
        }];
        l.advance_with(&s4, How::Publish, rearm).unwrap();
        // The second frame of commit 2 fails only now.
        assert_eq!(l.end(b, Outcome::GpuError), Ok(Verdict::Late));
        assert_eq!(l.state(f), State::On(Bind::part(RT, 4)));
        assert_eq!(l.last_good(), Some(s3));
        // Variant: one of two frames of commit 4 completes (R10: that is
        // `Passed`, the other is still out), commit 5 replaces it and is
        // confirmed, then the other frame of commit 4 fails.
        let c = l.begin_frame(&s4, true).unwrap();
        let c = l.submit(c).unwrap();
        let d = l.begin_frame(&s4, true).unwrap();
        let d = l.submit(d).unwrap();
        assert_eq!(l.end(c, Outcome::Completed), Ok(Verdict::Passed));
        let s5 = snap(5, 5, 5);
        l.advance(&s5).unwrap();
        assert_eq!(
            frame(&mut l, &s5, true, Outcome::Completed),
            Verdict::Confirmed
        );
        assert_eq!(l.end(d, Outcome::GpuError), Ok(Verdict::Late));
        assert_eq!(l.last_good(), Some(s5));
        let r = l.report();
        assert_eq!(
            (r.gpu_errors, r.fault_fallbacks, r.run_valid),
            (3, 0, false)
        );
    }

    #[test]
    fn c06_r3_03_removed_parts_are_held_until_the_new_snapshot_is_proven() {
        let mut l = flying("VS");
        let s1 = snap(1, 1, 1);
        let rt1 = core(&mut l, RT, 1, 20);
        let geo1 = core(&mut l, GEOMETRY, 1, 4);
        assert_eq!(
            frame(&mut l, &s1, true, Outcome::Completed),
            Verdict::Confirmed
        );
        // RT is switched off: commit 2 is commit 1 without Rt and GlassMask,
        // published like any other commit.
        let mut s2 = Snap { gen: 2, ..s1 };
        (s2.parts[RT as usize], s2.parts[5]) = (0, 0);
        l.advance(&s2).unwrap();
        // Until a frame proves commit 2 the BLAS is the way back. Asking to
        // retire it is refused, and the refusal is visible.
        let early = l.retire_part(RT, 1);
        assert_eq!((early.retired.len(), early.refused), (0, vec![rt1.id()]));
        assert_eq!(
            frame(&mut l, &s2, true, Outcome::Completed),
            Verdict::Confirmed
        );
        let gone = l.retire_part(RT, 1);
        assert_eq!((gone.retired, gone.refused.len()), (vec![rt1.id()], 0));
        assert_eq!(l.collect().len(), 1);
        assert_eq!(l.retire_id(geo1.id()), Err(Fault::Active));
        l.settled().unwrap();
        // A removed part cannot come back under its old version.
        let revived = Snap { gen: 3, ..s1 };
        assert!(matches!(l.advance(&revived), Err(Fault::BadSnapshot(_))));
    }

    #[test]
    fn c06_r3_06_a_refused_transaction_gives_up_nothing_that_is_protected() {
        let mut l = flying("VS");
        let s1 = snap(1, 1, 1);
        let rt1 = core(&mut l, RT, 1, 20);
        let rt_id = rt1.id();
        let f = l.feature("solar07.dusk").unwrap();
        let g = l.feature("hiz").unwrap();
        let t1 = table(&mut l, sun_table(1, 1));
        l.arm(f, sun_table(1, 1), vec![t1]).unwrap();
        // A core part of the snapshot in use is offered by mistake.
        let offered = l.arm(g, Bind::part(RT, 1), vec![rt1]);
        assert_eq!(offered, Err(Fault::WrongClass(Class::Snapshot)));
        let t = l.begin_frame(&s1, false).unwrap();
        l.touch(&t, rt_id).unwrap();
        l.touch_feature(&t, f).unwrap();
        l.cancel(t).unwrap();
        assert!(l.collect().is_empty());
        assert_eq!(l.retire_id(rt_id), Err(Fault::Active));
        assert_eq!(
            frame(&mut l, &s1, true, Outcome::Completed),
            Verdict::Confirmed
        );
        let s2 = snap(2, 2, 2);
        l.advance(&s2).unwrap();
        // A rollback under the commit number in use would promote commit 2
        // without a single completed frame.
        let same = l.advance_with(&s2, How::Rollback, Vec::new());
        assert!(matches!(same, Err(Fault::BadSnapshot(_))));
        assert_eq!(l.last_good(), Some(s1));
        // A publish cannot bring back a part only the kept snapshot has.
        let revived = Snap {
            gen: 3,
            vv: [2, 2, 1],
            parts: [3, 1, 3, 3, 3, 3, 3, 0],
        };
        assert!(matches!(l.advance(&revived), Err(Fault::BadSnapshot(_))));
        // Nor can a rollback name anything but the kept snapshot, or run twice.
        let s3 = Snap {
            gen: 3,
            vv: [3, 3, 1],
            parts: s1.parts,
        };
        l.advance_with(&s3, How::Rollback, Vec::new()).unwrap();
        let again = Snap {
            gen: 4,
            vv: [4, 4, 1],
            parts: s1.parts,
        };
        assert!(matches!(
            l.advance_with(&again, How::Rollback, Vec::new()),
            Err(Fault::BadSnapshot(_))
        ));
    }

    #[test]
    fn c06_r3_09_pressure_acts_at_the_level_in_force() {
        let mut l = flying("VS");
        let rt2 = core(&mut l, RT, 2, 20);
        assert_eq!(l.pressure(Level::Emergency), vec![rt2.id()]);
        // A later, milder call does not shrink what must be given up.
        assert_eq!(l.pressure(Level::Trim), vec![rt2.id()]);
        assert_eq!(l.level(), Level::Emergency);
    }

    #[test]
    fn c06_r4_01_a_forfeited_commit_is_kept_but_is_not_a_rollback_target() {
        let mut l = flying("VS");
        let (s1, s2, s3) = (snap(1, 1, 1), snap(2, 1, 2), snap(3, 3, 3));
        let shadow1 = core(&mut l, SHADOW, 1, 2);
        assert_eq!(
            frame(&mut l, &s1, true, Outcome::Completed),
            Verdict::Confirmed
        );
        assert!(l.kept_is_proven());
        l.advance(&s2).unwrap();
        // Pressure during probation: commit 2 is kept, and it is not proven.
        let r = l.forfeit_rollback(&[(SHADOW, 1)]);
        assert_eq!((r.retired, r.refused.len()), (vec![shadow1.id()], 0));
        assert_eq!(l.last_good(), Some(s2));
        assert!(!l.kept_is_proven());
        // It cannot be rolled back to, by any route.
        let reissue = Snap {
            gen: 4,
            vv: [4, 4, 1],
            parts: s2.parts,
        };
        // (first move on, so that it is not the snapshot in use)
        l.advance(&s3).unwrap();
        assert!(matches!(
            l.advance_with(&reissue, How::Rollback, Vec::new()),
            Err(Fault::BadSnapshot(_))
        ));
        // A failure of the next commit has no proven snapshot behind it.
        // R6: it is sealed, and only a rebuilt commit can be drawn.
        assert_eq!(
            frame(&mut l, &s3, true, Outcome::GpuError),
            Verdict::RebuildRequired
        );
        assert_eq!(
            l.begin_frame(&s3, true).unwrap_err(),
            Fault::RebuildPending { gen: 3 }
        );
        let s4 = snap(4, 4, 4);
        l.advance(&s4).unwrap();
        // Once a frame proves a commit, rollback works again.
        assert_eq!(
            frame(&mut l, &s4, true, Outcome::Completed),
            Verdict::Confirmed
        );
        assert!(l.kept_is_proven());
        let s5 = snap(5, 5, 5);
        l.advance(&s5).unwrap();
        assert_eq!(
            frame(&mut l, &s5, true, Outcome::GpuError),
            Verdict::Rollback
        );
    }

    #[test]
    fn c06_r4_03_one_failed_frame_settles_its_commit_for_every_other_frame() {
        let mut l = flying("VS");
        let (s1, s2) = (snap(1, 1, 1), snap(2, 2, 2));
        assert_eq!(
            frame(&mut l, &s1, true, Outcome::Completed),
            Verdict::Confirmed
        );
        l.advance(&s2).unwrap();
        let tickets: Vec<_> = (0..3).map(|_| l.begin_frame(&s2, true).unwrap()).collect();
        let mut pending: Vec<_> = tickets.into_iter().map(|t| l.submit(t).unwrap()).collect();
        // The first of three frames fails. The batch is settled before the
        // caller gets to roll back.
        assert_eq!(
            l.end(pending.remove(0), Outcome::GpuError),
            Ok(Verdict::Rollback)
        );
        assert_eq!(
            l.end(pending.remove(0), Outcome::Completed),
            Ok(Verdict::Late)
        );
        assert_eq!(
            l.end(pending.remove(0), Outcome::GpuError),
            Ok(Verdict::Late)
        );
        // Commit 2 was not confirmed by its late success, and nothing draws
        // on it any more.
        assert_eq!(l.last_good(), Some(s1));
        assert_eq!(
            l.begin_frame(&s2, true).unwrap_err(),
            Fault::RollbackPending { gen: 2 }
        );
        let s3 = Snap {
            gen: 3,
            vv: [3, 3, 1],
            parts: s1.parts,
        };
        l.advance_with(&s3, How::Rollback, Vec::new()).unwrap();
        assert_eq!(frame(&mut l, &s3, false, Outcome::Completed), Verdict::Done);
        assert_eq!(l.report().gpu_errors, 2);
    }

    #[test]
    fn c06_r4_07_a_refused_offer_before_the_first_snapshot_and_a_mask_without_rt() {
        let mut l = Ledger::new(limits("VS"));
        let f = l.feature("hiz").unwrap();
        let rt = core(&mut l, RT, 1, 20);
        let table1 = table(&mut l, sun_table(1, 1));
        let (rt_id, table_id) = (rt.id(), table1.id());
        // Nothing can be armed before the first snapshot. The core part that
        // was offered by mistake stays; the candidate table is given up.
        assert_eq!(
            l.arm(f, Bind::NONE, vec![rt, table1]),
            Err(Fault::NoSnapshot)
        );
        assert_eq!(ids(l.collect()), vec![table_id]);
        let s1 = snap(1, 1, 1);
        l.advance(&s1).unwrap();
        let t = l.begin_frame(&s1, false).unwrap();
        l.touch(&t, rt_id).unwrap();
        l.cancel(t).unwrap();
        // A first snapshot must be whole on its own terms.
        let mut fresh = Ledger::new(limits("VS"));
        let mut no_rt = s1;
        no_rt.parts[RT as usize] = 0;
        assert!(matches!(
            fresh.advance(&no_rt),
            Err(Fault::BadSnapshot("GlassMask without Rt"))
        ));
        no_rt.parts[5] = 0;
        fresh.advance(&no_rt).unwrap();
    }

    #[test]
    fn c06_r5_01_a_late_success_never_confirms_a_commit_that_failed_with_no_backup() {
        // First commit, two frames in flight, nothing proven behind it.
        let mut l = flying("VS");
        let s1 = snap(1, 1, 1);
        let a = l.begin_frame(&s1, true).unwrap();
        let b = l.begin_frame(&s1, true).unwrap();
        let (a, b) = (l.submit(a).unwrap(), l.submit(b).unwrap());
        assert_eq!(l.end(a, Outcome::GpuError), Ok(Verdict::RebuildRequired));
        assert_eq!(l.rebuild_required(), Some(1));
        // The late success of the same commit decides nothing.
        assert_eq!(l.end(b, Outcome::Completed), Ok(Verdict::Late));
        assert!(!l.kept_is_proven());
        assert_eq!(
            l.begin_frame(&s1, true).unwrap_err(),
            Fault::RebuildPending { gen: 1 }
        );
        // The rebuild fails as well: sealed again, still nothing to go back to.
        let s2 = snap(2, 2, 2);
        l.advance(&s2).unwrap();
        let c = l.begin_frame(&s2, true).unwrap();
        let d = l.begin_frame(&s2, true).unwrap();
        let (c, d) = (l.submit(c).unwrap(), l.submit(d).unwrap());
        assert_eq!(l.end(c, Outcome::GpuError), Ok(Verdict::RebuildRequired));
        assert_eq!(l.end(d, Outcome::Completed), Ok(Verdict::Late));
        let reissue = Snap {
            gen: 3,
            vv: [3, 3, 1],
            parts: s1.parts,
        };
        assert!(l.advance_with(&reissue, How::Rollback, Vec::new()).is_err());
        // A second rebuild that draws is the first proven commit.
        let s3 = snap(3, 3, 3);
        l.advance(&s3).unwrap();
        assert_eq!(l.rebuild_required(), None);
        assert_eq!(
            frame(&mut l, &s3, true, Outcome::Completed),
            Verdict::Confirmed
        );
    }

    #[test]
    fn c06_r5_03_a_pending_rollback_keeps_its_target_and_blocks_a_publish() {
        let mut l = flying("VS");
        let (s1, s2) = (snap(1, 1, 1), snap(2, 2, 2));
        let shadow1 = core(&mut l, SHADOW, 1, 2);
        assert_eq!(
            frame(&mut l, &s1, true, Outcome::Completed),
            Verdict::Confirmed
        );
        l.advance(&s2).unwrap();
        assert_eq!(
            frame(&mut l, &s2, true, Outcome::GpuError),
            Verdict::Rollback
        );
        // Pressure arrives before the rollback is carried out.
        assert!(!l.can_forfeit());
        let r = l.forfeit_rollback(&[(SHADOW, 1)]);
        assert!(r.retired.is_empty() && r.refused.is_empty());
        assert_eq!(l.last_good(), Some(s1));
        assert!(l.kept_is_proven());
        let _ = shadow1;
        assert_eq!(
            l.advance(&snap(3, 3, 3)).unwrap_err(),
            Fault::RollbackPending { gen: 2 }
        );
        let reissue = Snap {
            gen: 3,
            vv: [3, 3, 1],
            parts: s1.parts,
        };
        l.advance_with(&reissue, How::Rollback, Vec::new()).unwrap();
        assert!(l.can_forfeit());
    }

    #[test]
    fn jc_r5_02_probation_is_derived_and_an_empty_snapshot_is_refused() {
        let mut l = flying("VS");
        let (s1, s2) = (snap(1, 1, 1), snap(2, 2, 2));
        assert_eq!(
            frame(&mut l, &s1, true, Outcome::Completed),
            Verdict::Confirmed
        );
        l.advance(&s2).unwrap();
        // The caller says "not in probation" about a commit nothing has proven.
        assert_eq!(
            frame(&mut l, &s2, false, Outcome::GpuError),
            Verdict::Rollback
        );
        assert_eq!(l.probation_mismatches(), 1);
        let mut fresh = Ledger::new(limits("VS"));
        for bad in [
            Snap {
                gen: 1,
                vv: [0, 0, 0],
                parts: [0; 8],
            },
            Snap {
                gen: 1,
                vv: [0, 0, 0],
                parts: [1, 1, 1, 1, 1, 1, 1, 0],
            },
            Snap {
                gen: 1,
                vv: [1, 1, 1],
                parts: [0; 8],
            },
        ] {
            assert!(matches!(fresh.advance(&bad), Err(Fault::BadSnapshot(_))));
        }
    }

    #[test]
    fn c06_r6_01_a_forfeit_is_refused_out_loud_while_a_rollback_is_owed() {
        let mut l = flying("VS");
        let (s1, s2) = (snap(1, 1, 1), snap(2, 2, 2));
        let shadow1 = core(&mut l, SHADOW, 1, 2);
        assert_eq!(
            frame(&mut l, &s1, true, Outcome::Completed),
            Verdict::Confirmed
        );
        l.advance(&s2).unwrap();
        assert_eq!(
            frame(&mut l, &s2, true, Outcome::GpuError),
            Verdict::Rollback
        );
        // Refused while the rollback is owed, and the publisher is not even asked.
        let mut asked = false;
        let refused = l.forfeit_handover(&[(SHADOW, 1)], || {
            asked = true;
            true
        });
        assert_eq!(refused.unwrap_err(), Fault::RollbackPending { gen: 2 });
        assert!(!asked);
        assert_eq!(l.last_good(), Some(s1));
        let reissue = Snap {
            gen: 3,
            vv: [3, 3, 1],
            parts: s1.parts,
        };
        l.advance_with(&reissue, How::Rollback, Vec::new()).unwrap();
        // The rollback is done. Its target is the commit in use, so a
        // forfeit now retires nothing that is still drawn.
        let r = l.forfeit_handover(&[(SHADOW, 1)], || true).unwrap();
        assert_eq!((r.retired.len(), r.refused), (0, vec![shadow1.id()]));
    }

    #[test]
    fn jc_r6_03_a_proven_commit_that_fails_is_condemned_and_rebuilt() {
        let mut l = flying("VS");
        let (s1, s2) = (snap(1, 1, 1), snap(2, 2, 2));
        assert_eq!(
            frame(&mut l, &s1, true, Outcome::Completed),
            Verdict::Confirmed
        );
        // Success first, failure second, with a third frame still in flight.
        let late = l.begin_frame(&s1, false).unwrap();
        let late = l.submit(late).unwrap();
        assert_eq!(
            frame(&mut l, &s1, false, Outcome::GpuError),
            Verdict::Sticky
        );
        assert_eq!(l.condemn(), Ok(1));
        assert!(!l.kept_is_proven());
        assert_eq!(
            l.begin_frame(&s1, false).unwrap_err(),
            Fault::RebuildPending { gen: 1 }
        );
        assert_eq!(l.end(late, Outcome::Completed), Ok(Verdict::Late));
        assert!(!l.kept_is_proven());
        let reissue = Snap {
            gen: 2,
            vv: [2, 2, 1],
            parts: s1.parts,
        };
        assert!(l.advance_with(&reissue, How::Rollback, Vec::new()).is_err());
        l.advance(&s2).unwrap();
        // The rebuild fails too: there is still nothing to go back to.
        assert_eq!(
            frame(&mut l, &s2, true, Outcome::GpuError),
            Verdict::RebuildRequired
        );
        let s3 = snap(3, 3, 3);
        l.advance(&s3).unwrap();
        assert_eq!(
            frame(&mut l, &s3, true, Outcome::Completed),
            Verdict::Confirmed
        );
        assert!(l.kept_is_proven());
    }

    #[test]
    fn c06_r7_01_two_ledgers_with_the_same_slot_and_serial_never_settle_each_other() {
        for same_commit in [true, false] {
            let (mut old, mut new) = (flying("VS"), flying("VS"));
            let s1 = snap(1, 1, 1);
            let other = snap(2, 2, 2);
            if !same_commit {
                old.advance(&other).unwrap();
            }
            let theirs = if same_commit { s1 } else { other };
            let table = core(&mut new, SHADOW, 1, 2);
            // First ticket of each: slot 0, serial 1 on both.
            let stray = old.begin_frame(&theirs, true).unwrap();
            let mine = new.begin_frame(&s1, true).unwrap();
            new.touch(&mine, table.id()).unwrap();
            assert_eq!(new.touch(&stray, table.id()), Err(Fault::ForeignTicket));
            assert_eq!(new.touch_part(&stray, SHADOW), Err(Fault::ForeignTicket));
            let stray = old.submit(stray).unwrap();
            let mine = new.submit(mine).unwrap();
            // The resource is retired while the new ledger's frame is out.
            new.advance(&snap(3, 3, 3)).unwrap();
            assert_eq!(new.retire_part(SHADOW, 1).retired, vec![table.id()]);
            let before = new.report().gpu_errors;
            // The old ledger's late receipt is handed to the new one.
            assert_eq!(
                new.end(stray, Outcome::Completed),
                Err(Fault::ForeignTicket)
            );
            assert!(!new.kept_is_proven());
            assert_eq!(new.report().gpu_errors, before);
            assert!(
                new.collect().is_empty(),
                "still bound by the frame in flight"
            );
            // The real receipt still finds its ticket, and frees it once.
            new.end(mine, Outcome::Completed).unwrap();
            assert_eq!(new.collect().len(), 1);
            assert!(new.collect().is_empty());
            // Foreign tickets are refused by every entry.
            let a = old.begin_frame(&theirs, true).unwrap();
            assert_eq!(new.submit(a).unwrap_err(), Fault::ForeignTicket);
            let b = old.begin_frame(&theirs, true).unwrap();
            assert_eq!(new.cancel(b).unwrap_err(), Fault::ForeignTicket);
        }
    }

    #[test]
    fn c06_r7_03_only_a_frame_that_bound_every_part_proves_its_commit() {
        let mut l = strict("VS");
        let s1 = snap(1, 1, 1);
        let ids: Vec<_> = (0..7u8).map(|part| core(&mut l, part, 1, 1).id()).collect();
        // Nothing bound.
        assert_eq!(
            frame(&mut l, &s1, true, Outcome::Completed),
            Verdict::Unproven
        );
        // Everything but the main geometry.
        let t = l.begin_frame(&s1, true).unwrap();
        for part in 1..7u8 {
            l.touch_part(&t, part).unwrap();
        }
        let p = l.submit(t).unwrap();
        assert_eq!(l.end(p, Outcome::Completed), Ok(Verdict::Unproven));
        // GlassMask (5) without Rt (1).
        let t = l.begin_frame(&s1, true).unwrap();
        for part in [0u8, 2, 3, 4, 5, 6] {
            l.touch_part(&t, part).unwrap();
        }
        let p = l.submit(t).unwrap();
        assert_eq!(l.end(p, Outcome::Completed), Ok(Verdict::Unproven));
        // Two frames that cover the snapshot only between them.
        let (a, b) = (
            l.begin_frame(&s1, true).unwrap(),
            l.begin_frame(&s1, true).unwrap(),
        );
        for part in 0..4u8 {
            l.touch_part(&a, part).unwrap();
        }
        for part in 4..7u8 {
            l.touch_part(&b, part).unwrap();
        }
        let (a, b) = (l.submit(a).unwrap(), l.submit(b).unwrap());
        assert_eq!(l.end(a, Outcome::Completed), Ok(Verdict::Unproven));
        assert_eq!(l.end(b, Outcome::Completed), Ok(Verdict::Unproven));
        assert!(!l.kept_is_proven());
        assert_eq!(l.uncovered_frames(), 5);
        // One frame, every part.
        let t = l.begin_frame(&s1, true).unwrap();
        for part in 0..7u8 {
            l.touch_part(&t, part).unwrap();
        }
        let p = l.submit(t).unwrap();
        assert_eq!(l.end(p, Outcome::Completed), Ok(Verdict::Confirmed));
        // RT off is a snapshot without Rt and GlassMask, fully bound.
        let mut off = snap(2, 1, 1);
        off.vv = [1, 1, 2];
        off.parts[1] = 0;
        off.parts[5] = 0;
        l.advance(&off).unwrap();
        let t = l.begin_frame(&off, true).unwrap();
        for part in [0u8, 2, 3, 4, 6] {
            l.touch_part(&t, part).unwrap();
        }
        assert_eq!(l.touch_part(&t, 1), Err(Fault::Unbound));
        let p = l.submit(t).unwrap();
        assert_eq!(l.end(p, Outcome::Completed), Ok(Verdict::Confirmed));
        let _ = ids;
    }

    #[test]
    fn c06_r9_01_one_exclusive_handover_and_nothing_to_keep_lend_or_forge() {
        let mut l = flying("VS");
        let (s1, s2) = (snap(1, 1, 1), snap(2, 2, 2));
        let shadow1 = core(&mut l, SHADOW, 1, 2);
        assert_eq!(
            frame(&mut l, &s1, true, Outcome::Completed),
            Verdict::Confirmed
        );
        l.advance(&s2).unwrap();
        // The publisher does not commit its side: this ledger is unchanged.
        assert_eq!(
            l.forfeit_handover(&[(SHADOW, 1)], || false).unwrap_err(),
            Fault::HandoverRefused
        );
        assert!(l.kept_is_proven() && l.last_good() == Some(s1));
        assert!(l.collect().is_empty());
        // A rollback becomes owed: refused before the publisher is asked, so
        // neither side gives anything up and the rollback still works.
        assert_eq!(
            frame(&mut l, &s2, true, Outcome::GpuError),
            Verdict::Rollback
        );
        let mut asked = false;
        assert!(l
            .forfeit_handover(&[(SHADOW, 1)], || {
                asked = true;
                true
            })
            .is_err());
        assert!(!asked && l.last_good() == Some(s1) && l.collect().is_empty());
        let reissue = Snap {
            gen: 3,
            vv: [3, 3, 1],
            parts: s1.parts,
        };
        l.advance_with(&reissue, How::Rollback, Vec::new()).unwrap();
        // A handover both sides agree to: the kept snapshot moves, once.
        let s4 = snap(4, 4, 4);
        l.advance(&s4).unwrap();
        let r = l.forfeit_handover(&[(SHADOW, 1)], || true).unwrap();
        assert_eq!((r.retired, r.refused.len()), (vec![shadow1.id()], 0));
        assert_eq!(l.last_good(), Some(s4));
        assert!(!l.kept_is_proven());
    }

    #[test]
    fn c06_r8_02_in_the_default_configuration_an_empty_frame_proves_nothing() {
        // Nothing is switched on or off here: this is `Ledger::new`.
        let mut l = Ledger::new(limits("VS"));
        let s1 = snap(1, 1, 1);
        l.advance(&s1).unwrap();
        l.enter(Phase::Flight).unwrap();
        // No resources at all, then resources that the frame does not bind.
        assert_eq!(
            frame(&mut l, &s1, true, Outcome::Completed),
            Verdict::Unproven
        );
        for part in 0..7u8 {
            core(&mut l, part, 1, 1);
        }
        assert_eq!(
            frame(&mut l, &s1, true, Outcome::Completed),
            Verdict::Unproven
        );
        assert!(!l.kept_is_proven() && l.uncovered_frames() == 2);
        // A second commit: the empty frame leaves the kept one alone.
        let t = l.begin_frame(&s1, true).unwrap();
        for part in 0..7u8 {
            l.touch_part(&t, part).unwrap();
        }
        let p = l.submit(t).unwrap();
        assert_eq!(l.end(p, Outcome::Completed), Ok(Verdict::Confirmed));
        let s2 = snap(2, 2, 2);
        l.advance(&s2).unwrap();
        assert_eq!(
            frame(&mut l, &s2, true, Outcome::Completed),
            Verdict::Unproven
        );
        assert_eq!(l.last_good(), Some(s1));
        assert!(l.kept_is_proven());
    }

    #[test]
    fn jc_r8_01_every_allocation_of_a_part_must_be_bound_and_an_old_one_does_not_count() {
        let mut l = strict("VS");
        // The hit table of the first commit stays allocated after the edit.
        let old_table = core(&mut l, RT, 1, 1);
        let s1 = snap(2, 2, 2);
        l.advance(&s1).unwrap();
        for part in 0..7u8 {
            core(&mut l, part, 2, 1);
        }
        // Rt is two allocations of the same part and version: BLAS and hit table.
        let hit_table = core(&mut l, RT, 2, 1);
        let bind_but = |l: &mut Ledger, t: &Ticket, skip: u8| {
            for part in (0..7u8).filter(|p| *p != skip) {
                l.touch_part(t, part).unwrap();
            }
        };
        // The frame binds one of the two.
        let t = l.begin_frame(&s1, true).unwrap();
        bind_but(&mut l, &t, RT);
        let blas = l
            .slots
            .iter()
            .find(|s| s.bind.items[0] == Some((Key::part(RT), 2)) && s.id != hit_table.id().0)
            .map(|s| LeaseId(s.id))
            .unwrap();
        l.touch(&t, blas).unwrap();
        let p = l.submit(t).unwrap();
        assert_eq!(l.end(p, Outcome::Completed), Ok(Verdict::Unproven));
        // An older hit table is bound in place of the current one.
        let t = l.begin_frame(&s1, true).unwrap();
        bind_but(&mut l, &t, RT);
        l.touch(&t, blas).unwrap();
        // The ledger refuses the bind itself: the table belongs to another version.
        assert!(matches!(
            l.touch(&t, old_table.id()),
            Err(Fault::Stale { .. })
        ));
        let p = l.submit(t).unwrap();
        assert_eq!(l.end(p, Outcome::Completed), Ok(Verdict::Unproven));
        assert!(!l.kept_is_proven());
        // Both current allocations bound, by part: proven, and both are held
        // while the frame is out.
        let t = l.begin_frame(&s1, true).unwrap();
        bind_but(&mut l, &t, 99);
        let p = l.submit(t).unwrap();
        l.advance(&snap(3, 3, 3)).unwrap();
        assert_eq!(l.retire_part(RT, 2).retired.len(), 2);
        assert!(l.collect().is_empty(), "both Rt allocations are in flight");
        assert_eq!(l.end(p, Outcome::Completed), Ok(Verdict::Done));
        assert_eq!(l.collect().len(), 2);
    }

    #[test]
    fn c06_r9_02_a_transient_lease_neither_stands_in_for_a_core_part_nor_blocks_it() {
        let mut l = strict("VS");
        let s1 = snap(1, 1, 1);
        for part in 1..7u8 {
            core(&mut l, part, 1, 1);
        }
        // The main geometry exists only as a transient lease with the same key.
        let stand_in = l
            .admit(SCENE, Class::Transient, MIB, Bind::part(0, 1), Track::Touch)
            .unwrap();
        let t = l.begin_frame(&s1, true).unwrap();
        for part in 0..7u8 {
            l.touch_part(&t, part).unwrap();
        }
        let p = l.submit(t).unwrap();
        assert_eq!(l.end(p, Outcome::Completed), Ok(Verdict::Unproven));
        assert!(!l.kept_is_proven());
        // The real one arrives. The transient with the same key is not bound
        // by the next frame, and that does not block a frame that binds the
        // whole snapshot.
        let geometry = core(&mut l, 0, 1, 1);
        let t = l.begin_frame(&s1, true).unwrap();
        l.touch(&t, geometry.id()).unwrap();
        for part in 1..7u8 {
            l.touch_part(&t, part).unwrap();
        }
        let p = l.submit(t).unwrap();
        assert_eq!(l.end(p, Outcome::Completed), Ok(Verdict::Confirmed));
        let _ = stand_in;
    }

    #[test]
    fn c06_r9_03_a_lease_handle_of_another_ledger_names_nothing_here() {
        let (mut a, mut b) = (strict("VS"), strict("VS"));
        let s1 = snap(1, 1, 1);
        // First lease of each ledger: the numbers differ.
        let theirs = core(&mut a, SHADOW, 1, 1);
        let mine = core(&mut b, SHADOW, 1, 1);
        assert_ne!(theirs.id(), mine.id());
        // Used and retired through the wrong ledger: unknown, and nothing moves.
        let t = b.begin_frame(&s1, true).unwrap();
        assert_eq!(b.touch(&t, theirs.id()), Err(Fault::UnknownLease));
        assert!(b.retire_id(theirs.id()).is_err());
        // The frame bound nothing of its own, so it proves nothing.
        let p = b.submit(t).unwrap();
        assert_eq!(b.end(p, Outcome::Completed), Ok(Verdict::Unproven));
        assert!(b.collect().is_empty() && a.collect().is_empty());
        // Each ledger still knows its own handle.
        let t = b.begin_frame(&s1, true).unwrap();
        b.touch(&t, mine.id()).unwrap();
        b.cancel(t).unwrap();
        let t = a.begin_frame(&s1, true).unwrap();
        a.touch(&t, theirs.id()).unwrap();
        a.cancel(t).unwrap();
    }

    #[test]
    fn jc_r9_01_a_commit_is_proven_only_when_every_frame_opened_before_its_first_success_is_back() {
        let bound = |l: &mut Ledger, s: &Snap| {
            let t = l.begin_frame(s, true).unwrap();
            for part in 0..7u8 {
                l.touch_part(&t, part).unwrap();
            }
            l.submit(t).unwrap()
        };
        let stage = || {
            let mut l = strict("VS");
            let (s1, s2) = (snap(1, 1, 1), snap(2, 2, 2));
            let old: Vec<LeaseId> = (0..7u8).map(|part| core(&mut l, part, 1, 1).id()).collect();
            let p = bound(&mut l, &s1);
            assert_eq!(l.end(p, Outcome::Completed), Ok(Verdict::Confirmed));
            l.advance(&s2).unwrap();
            for part in 0..7u8 {
                core(&mut l, part, 2, 1);
            }
            (l, s1, s2, old)
        };
        // The reviewer's sequence: F2 and F3 both draw S2. F2 completes, F3 fails.
        let (mut l, s1, s2, old) = stage();
        let (f2, f3) = (bound(&mut l, &s2), bound(&mut l, &s2));
        assert_eq!(l.end(f2, Outcome::Completed), Ok(Verdict::Passed));
        // Not proven yet: the standby is still the kept snapshot and nothing of it can go.
        assert!(l.kept_is_proven() && l.last_good() == Some(s1));
        assert_eq!(l.retire_parts(&[(0, 1), (1, 1)]).retired.len(), 0);
        assert_eq!(l.end(f3, Outcome::GpuError), Ok(Verdict::Rollback));
        assert_eq!(l.last_good(), Some(s1));
        assert!(l.collect().iter().all(|r| !old.contains(&r.id)));
        // Both complete: proven by the last one of the window.
        let (mut l, _, s2, _) = stage();
        let (f2, f3) = (bound(&mut l, &s2), bound(&mut l, &s2));
        assert_eq!(l.end(f2, Outcome::Completed), Ok(Verdict::Passed));
        // A frame opened after the first success is not waited for.
        let f4 = bound(&mut l, &s2);
        assert_eq!(l.end(f3, Outcome::Completed), Ok(Verdict::Confirmed));
        assert_eq!(l.last_good(), Some(s2));
        // Its late failure is the explicit case: Sticky, then condemn and rebuild.
        assert_eq!(l.end(f4, Outcome::GpuError), Ok(Verdict::Sticky));
        assert_eq!(l.condemn(), Ok(2));
        assert!(l.begin_frame(&s2, false).is_err());
    }
}
