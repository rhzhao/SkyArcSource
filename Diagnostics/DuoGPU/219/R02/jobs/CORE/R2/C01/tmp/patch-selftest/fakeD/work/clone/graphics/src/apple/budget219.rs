//! Duo219 R2 · C01 · allocation leases, submission tickets and physical reclamation.
//!
//! std only, no Metal types. This module never publishes a world: versions
//! come from C05's `Publisher` as plain integers in a `Snap`. Modules ask
//! before they allocate, open a ticket for every command buffer they encode,
//! tell the ledger what the ticket binds, and free a GPU object only after
//! `collect` returns its lease.
//!
//! One thread only. Call from the render thread, never from a Metal
//! completion handler. A normal launch (`Limits::normal`) refuses every
//! allocation, so the shipped A path keeps zero candidate bytes.
#![allow(dead_code)]

use std::fmt;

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

/// 0..=2 name a version-vector domain, 8..=15 name a part.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Key(pub u8);

impl Key {
    pub const GEOM: Key = Key(0);
    pub const LIGHT: Key = Key(1);
    pub const RESIDENT: Key = Key(2);
    pub fn part(part: u8) -> Key {
        Key(8 + part)
    }
}

impl Snap {
    fn get(&self, key: Key) -> Option<u64> {
        match key.0 {
            0..=2 => Some(self.vv[key.0 as usize]),
            8..=15 => Some(self.parts[key.0 as usize - 8]),
            _ => None,
        }
    }
}

/// The versions a lease or a candidate depends on. At most two.
#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
pub struct Bind([Option<(Key, u64)>; 2]);

impl Bind {
    pub const NONE: Bind = Bind([None, None]);
    pub fn part(part: u8, gen: u64) -> Bind {
        Bind([Some((Key::part(part), gen)), None])
    }
    pub fn domain(domain: u8, version: u64) -> Bind {
        Bind([Some((Key(domain), version)), None])
    }
    /// Both this binding and the first item of `other`.
    pub fn and(self, other: Bind) -> Bind {
        Bind([self.0[0], other.0[0]])
    }
    fn items(self) -> impl Iterator<Item = (Key, u64)> {
        self.0.into_iter().flatten()
    }
    fn bound(self) -> bool {
        self.items().next().is_some()
    }
    fn valid(self) -> bool {
        self.items()
            .all(|(k, v)| matches!(k.0, 0..=2 | 8..=15) && v != 0)
    }
    fn matches(self, s: &Snap) -> bool {
        self.items().all(|(k, v)| s.get(k) == Some(v))
    }
    /// No snapshot from `s` onward can reference this binding again.
    fn dead(self, s: &Snap) -> bool {
        self.items().any(|(k, v)| match k.0 {
            0..=2 => s.get(k).is_some_and(|now| v < now),
            _ => v <= s.gen && s.get(k) != Some(v),
        })
    }
    fn within(self, outer: Bind) -> bool {
        self.items().all(|i| outer.items().any(|o| o == i))
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Debug, Hash)]
pub struct Owner(pub &'static str);

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Class {
    /// Lives as long as the scene: libraries, pipeline states.
    Resident,
    /// Bound to versions: acceleration structures, sun tables, hit tables.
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

/// How a lease is released after `retire`.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Track {
    /// The owner calls `touch` for every submission that binds the resource.
    Touch,
    /// No such guarantee. Wait for every submission begun before the retire.
    Whole,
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
    Pressure,
    WrongPhase {
        phase: Phase,
    },
    WrongClass(Class),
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
    Stale {
        bind: Bind,
        gen: u64,
    },
    StaleSnapshot {
        have: u64,
        seen: u64,
    },
    TooManyFrames,
    TooManyTickets,
    Busy {
        bytes: Bytes,
        frames: usize,
        jobs: usize,
    },
    UnknownLease,
    UnknownTicket,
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

/// Permission to hold bytes. Not `Clone`; hand it back with `retire`.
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

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct FeatureId(u8);

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum State {
    Off,
    On(Bind),
    Failed(Cause),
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
    serial: u64,
    slot: u8,
    kind: Kind,
    snap: Snap,
    epoch: u64,
    on: u32,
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
    serial: u64,
    slot: u8,
    on: u32,
}

pub struct Limits {
    /// Not a trial, arm A, meter closed. Every allocation is refused.
    pub normal: bool,
    /// The arm selected for this process ("A", "G", ...).
    pub arm: &'static str,
    /// The arm ships its own ray-tracing libraries (G GS FS F F2 GP).
    pub variant: bool,
    /// Cap on all candidate bytes held at once, live and retiring.
    pub peak: Bytes,
    /// Per-owner caps. An owner that is not listed has cap 0.
    pub owners: Vec<(Owner, Bytes)>,
    /// Frame command buffers allowed in flight (render.rs IN_FLIGHT = 3).
    pub in_flight: usize,
    /// Release by per-submission touch records. Off: every lease is `Whole`.
    pub touch_reclaim: bool,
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
}

struct Switch {
    name: &'static str,
    state: State,
    sticky: Option<Cause>,
    falls: u32,
}

#[derive(Default, Clone)]
struct Library {
    tried: Vec<String>,
    failed: u8,
    frozen: Option<(String, String)>,
}

#[derive(Clone, PartialEq, Eq, Debug, Default)]
pub struct Report {
    pub held: Bytes,
    pub peak: Bytes,
    pub launch_resident: Bytes,
    pub transient: Bytes,
    pub retiring: Bytes,
    pub behind: Bytes,
    pub denied: u32,
    pub stale_rejected: u32,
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
            "Duo219 budget held={} peak={} launch_resident={} transient={} retiring={} behind={} denied={} stale={} mixed={} failed_compiles={} run_valid={}",
            self.held, self.peak, self.launch_resident, self.transient, self.retiring, self.behind,
            self.denied, self.stale_rejected, self.mixed, self.failed_compiles, self.run_valid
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
    tight: bool,
    seen: Option<Snap>,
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
}

impl Ledger {
    pub fn new(mut limits: Limits) -> Self {
        limits.in_flight = limits.in_flight.clamp(1, MAX_FRAMES);
        Self {
            limits,
            phase: Phase::Launch,
            tight: false,
            seen: None,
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
        }
    }

    pub fn phase(&self) -> Phase {
        self.phase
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
    fn is_behind(&self, s: &Slot) -> bool {
        s.retiring.is_none() && self.seen.as_ref().is_some_and(|seen| s.bind.dead(seen))
    }

    /// Ask before allocating. A refusal means: take the original path.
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
        if self.tight {
            return self.deny(Fault::Pressure);
        }
        let phase = self.phase;
        let allowed = match class {
            Class::Resident => phase == Phase::Launch,
            Class::OnDemand => phase == Phase::Meter,
            Class::Generation | Class::Transient => {
                matches!(phase, Phase::Launch | Phase::Flight)
            }
        };
        if !allowed {
            return self.deny(Fault::WrongPhase { phase });
        }
        if !bind.valid() {
            return self.deny(Fault::BadBind);
        }
        if class == Class::Generation && !bind.bound() {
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
            return self.deny(Fault::OverOwner {
                owner,
                held: own,
                want: bytes,
                cap,
            });
        }
        if all_after > self.limits.peak {
            return self.deny(Fault::OverPeak {
                held: all,
                want: bytes,
                cap: self.limits.peak,
            });
        }
        let id = self.next_id;
        self.next_id += 1;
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

    fn retire_id(&mut self, id: u32) {
        let after = self.serial;
        if let Some(s) = self.slots.iter_mut().find(|s| s.id == id) {
            s.retiring.get_or_insert(after);
        }
    }

    /// Logical release. The bytes stay on the books until `collect` returns
    /// the lease.
    pub fn retire(&mut self, lease: Lease) {
        self.retire_id(lease.id);
    }

    /// Leases whose GPU objects may be dropped now.
    ///
    /// `Track::Touch`: every submission that bound the lease has ended, and no
    /// ticket that began before the retire is still being encoded.
    /// `Track::Whole`, or `touch_reclaim` off: every ticket that began before
    /// the retire has ended.
    pub fn collect(&mut self) -> Vec<Released> {
        let tickets = self.tickets;
        let by_touch = self.limits.touch_reclaim;
        let mut out = Vec::new();
        self.slots.retain(|s| {
            let Some(after) = s.retiring else {
                return true;
            };
            let meter = s.class == Class::OnDemand;
            let mut earlier = tickets.iter().flatten().filter(|l| l.serial <= after);
            let busy = if by_touch && s.track == Track::Touch {
                s.touched != 0 || earlier.any(|l| !l.submitted && (l.kind == Kind::Meter) == meter)
            } else {
                earlier.next().is_some()
            };
            if !busy {
                out.push(Released {
                    id: LeaseId(s.id),
                    owner: s.owner,
                    bytes: s.bytes,
                });
            }
            busy
        });
        out
    }

    /// The snapshot the next frame will use. Rejects anything older than what
    /// was already seen and drops candidates that no longer match.
    pub fn advance(&mut self, snap: &Snap) -> Result<(), Fault> {
        if let Some(seen) = &self.seen {
            if snap.gen < seen.gen || snap.vv.iter().zip(seen.vv).any(|(new, old)| *new < old) {
                self.stale_rejected += 1;
                return Err(Fault::StaleSnapshot {
                    have: snap.gen,
                    seen: seen.gen,
                });
            }
        }
        self.seen = Some(*snap);
        for i in 0..self.features.len() {
            if matches!(self.features[i].state, State::On(bind) if !bind.matches(snap)) {
                self.drop_feature(i, Cause::Stale);
            }
        }
        Ok(())
    }

    fn open(&mut self, kind: Kind, tag: u64, snap: Snap, on: u32) -> Result<Ticket, Fault> {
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
        });
        Ok(Ticket {
            serial,
            slot: slot as u8,
            kind,
            snap,
            epoch: self.epoch,
            on,
        })
    }

    /// Freeze the snapshot and the candidate switches for one frame.
    pub fn begin_frame(&mut self, snap: &Snap) -> Result<Ticket, Fault> {
        if !matches!(self.phase, Phase::Launch | Phase::Flight) {
            return Err(Fault::WrongPhase { phase: self.phase });
        }
        if self.count(|k| k == Kind::Frame) >= self.limits.in_flight {
            return Err(Fault::TooManyFrames);
        }
        if self.tickets.iter().all(Option::is_some) {
            return Err(Fault::TooManyTickets);
        }
        self.advance(snap)?;
        let mut on = 0;
        for (i, s) in self.features.iter().enumerate() {
            if matches!(s.state, State::On(_)) {
                on |= 1 << i;
            }
        }
        self.open(Kind::Frame, snap.gen, *snap, on)
    }

    /// A build, upload or meter command buffer. `tag` is free for the caller;
    /// builds pass the generation under construction.
    pub fn begin_job(&mut self, job: Job, tag: u64) -> Result<Ticket, Fault> {
        let (kind, allowed) = match job {
            Job::Build => (
                Kind::Build,
                matches!(self.phase, Phase::Launch | Phase::Flight),
            ),
            Job::Meter => (Kind::Meter, self.phase == Phase::Meter),
        };
        if !allowed {
            return Err(Fault::WrongPhase { phase: self.phase });
        }
        // Frames always keep their slots.
        if self.count(|k| k != Kind::Frame) >= MAX_TICKETS - self.limits.in_flight {
            return Err(Fault::TooManyTickets);
        }
        self.open(kind, tag, Snap::default(), 0)
    }

    fn live(&self, slot: u8, serial: u64) -> Result<usize, Fault> {
        match self.tickets.get(slot as usize) {
            Some(Some(l)) if l.serial == serial => Ok(slot as usize),
            _ => Err(Fault::UnknownTicket),
        }
    }

    /// The ticket is about to bind the resource behind `id`.
    pub fn touch(&mut self, t: &Ticket, id: LeaseId) -> Result<(), Fault> {
        self.live(t.slot, t.serial)?;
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
        self.live(t.slot, t.serial)?;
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
        let i = self.live(t.slot, t.serial)?;
        if let Some(l) = &mut self.tickets[i] {
            l.submitted = true;
        }
        Ok(Pending {
            serial: t.serial,
            slot: t.slot,
            on: t.on,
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
        let i = self.live(t.slot, t.serial)?;
        self.close(i);
        Ok(())
    }

    /// The committed command buffer reached Completed or Error. A ticket this
    /// ledger does not know changes nothing.
    pub fn end(&mut self, p: Pending, outcome: Outcome) -> Result<(), Fault> {
        let i = self.live(p.slot, p.serial)?;
        self.close(i);
        if outcome == Outcome::GpuError {
            // The error cannot be attributed, so every candidate that ran goes.
            for f in 0..self.features.len() {
                if p.on >> f & 1 == 1 {
                    self.drop_feature(f, Cause::GpuError);
                }
            }
        }
        Ok(())
    }

    /// Tickets, encoding or committed, opened with this tag.
    pub fn in_flight(&self, tag: u64) -> usize {
        self.tickets
            .iter()
            .flatten()
            .filter(|l| l.tag == tag)
            .count()
    }

    pub fn feature(&mut self, name: &'static str) -> Result<FeatureId, Fault> {
        if let Some(i) = self.features.iter().position(|s| s.name == name) {
            return Ok(FeatureId(i as u8));
        }
        if self.features.len() >= MAX_FEATURES {
            return Err(Fault::TooManyFeatures);
        }
        self.features.push(Switch {
            name,
            state: State::Off,
            sticky: None,
            falls: 0,
        });
        Ok(FeatureId(self.features.len() as u8 - 1))
    }

    pub fn state(&self, f: FeatureId) -> State {
        self.features[f.0 as usize].state
    }

    /// The candidate is complete for the current snapshot and may run from
    /// the next frame. On error the leases are retired and the original path
    /// stays.
    pub fn arm(&mut self, f: FeatureId, bind: Bind, leases: Vec<Lease>) -> Result<(), Fault> {
        let i = f.0 as usize;
        let fault = if self.limits.normal {
            Some(Fault::Normal)
        } else if self.tight {
            Some(Fault::Pressure)
        } else if !matches!(self.phase, Phase::Launch | Phase::Flight) {
            Some(Fault::WrongPhase { phase: self.phase })
        } else if let Some(cause) = self.features[i].sticky {
            Some(Fault::Sticky(cause))
        } else if !bind.valid() {
            Some(Fault::BadBind)
        } else if let Some(seen) = self.seen.filter(|seen| !bind.matches(seen)) {
            self.stale_rejected += 1;
            Some(Fault::Stale {
                bind,
                gen: seen.gen,
            })
        } else {
            leases
                .iter()
                .find_map(|l| match self.slots.iter().find(|s| s.id == l.id) {
                    None => Some(Fault::UnknownLease),
                    Some(s) if s.retiring.is_some() || s.feature.is_some() => Some(Fault::Retired),
                    Some(s) if !matches!(s.class, Class::Generation | Class::Resident) => {
                        Some(Fault::WrongClass(s.class))
                    }
                    Some(s) if !s.bind.within(bind) => Some(Fault::Stale {
                        bind: s.bind,
                        gen: self.seen.map_or(0, |n| n.gen),
                    }),
                    _ => None,
                })
        };
        if let Some(fault) = fault {
            for l in leases {
                self.retire_id(l.id);
            }
            return Err(fault);
        }
        self.retire_feature_leases(i);
        self.epoch += 1;
        for l in leases {
            if let Some(s) = self.slots.iter_mut().find(|s| s.id == l.id) {
                s.feature = Some((f.0, self.epoch));
            }
        }
        self.features[i].state = State::On(bind);
        Ok(())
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
            s.falls += 1;
            self.epoch += 1;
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

    /// Memory warning. Every candidate falls back, `admit` and `arm` are
    /// refused until `relax`, and the caller cancels and retires the returned
    /// leases: everything still live that is not resident, including tables
    /// under construction.
    pub fn pressure(&mut self) -> Vec<LeaseId> {
        self.tight = true;
        for i in 0..self.features.len() {
            if matches!(self.features[i].state, State::On(_)) {
                self.drop_feature(i, Cause::MemoryWarning);
            }
        }
        self.slots
            .iter()
            .filter(|s| s.retiring.is_none() && s.class != Class::Resident)
            .map(|s| LeaseId(s.id))
            .collect()
    }

    pub fn relax(&mut self) {
        self.tight = false;
    }

    /// Phase change. `Launch` cannot be re-entered. Flight cannot start while
    /// meter bytes or meter jobs exist. The meter cannot open while frames or
    /// builds are in flight.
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
            _ => {}
        }
        self.phase = to;
        Ok(())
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
            run_valid: !mixed && failed_compiles == 0,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const MIB: Bytes = 1 << 20;
    const DIR: Owner = Owner("solar07.dir");
    const BUILD: Owner = Owner("solar07.build");
    const METER: Owner = Owner("meter");
    const LIB: Owner = Owner("library");
    // C05 `Part as u8` and `Domain as u8`.
    const RT: u8 = 1;
    const SHADOW: u8 = 3;
    const GEOM: u8 = 0;
    const LIGHT: u8 = 1;

    fn limits(arm: &'static str) -> Limits {
        Limits {
            normal: false,
            arm,
            variant: matches!(arm, "G" | "GS" | "FS" | "F" | "F2" | "GP"),
            peak: 48 * MIB,
            owners: vec![
                (DIR, 4 * MIB),
                (BUILD, 16 * MIB),
                (METER, 24 * MIB),
                (LIB, 8 * MIB),
            ],
            in_flight: 3,
            touch_reclaim: true,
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
    fn flying(arm: &'static str) -> Ledger {
        let mut l = Ledger::new(limits(arm));
        l.advance(&snap(1, 1, 1)).unwrap();
        l.enter(Phase::Flight).unwrap();
        l
    }
    fn sun_table() -> Bind {
        Bind::part(RT, 1).and(Bind::domain(LIGHT, 1))
    }
    fn ids(released: Vec<Released>) -> Vec<LeaseId> {
        released.into_iter().map(|r| r.id).collect()
    }

    #[test]
    fn normal_launch_holds_nothing() {
        let mut l = Ledger::new(Limits {
            normal: true,
            ..limits("A")
        });
        for class in [
            Class::Resident,
            Class::Generation,
            Class::Transient,
            Class::OnDemand,
        ] {
            let refused = l.admit(DIR, class, 1, Bind::part(RT, 1), Track::Touch);
            assert_eq!(refused.unwrap_err(), Fault::Normal);
        }
        assert_eq!(l.enter(Phase::Meter), Err(Fault::Normal));
        assert_eq!(
            l.library(1, "G", "x", true),
            Err(Fault::LibraryOrigin { id: 1 })
        );
        l.library(1, "A", "x", true).unwrap();
        let f = l.feature("solar07.day").unwrap();
        assert_eq!(l.arm(f, Bind::NONE, Vec::new()), Err(Fault::Normal));
        let t = l.begin_frame(&snap(1, 1, 1)).unwrap();
        assert!(!t.candidate(f));
        let r = l.report();
        assert_eq!((r.held, r.peak, r.launch_resident), (0, 0, 0));
        assert!(r.run_valid);
    }

    #[test]
    fn caps_and_unlisted_owners_are_refused() {
        let mut l = flying("G");
        let bind = Bind::part(RT, 1);
        assert!(matches!(
            l.admit(Owner("hiz"), Class::Transient, 1, Bind::NONE, Track::Touch),
            Err(Fault::OverOwner { cap: 0, .. })
        ));
        assert!(matches!(
            l.admit(DIR, Class::Generation, 5 * MIB, bind, Track::Touch),
            Err(Fault::OverOwner { .. })
        ));
        let unbound = l.admit(DIR, Class::Generation, MIB, Bind::NONE, Track::Touch);
        assert_eq!(unbound.unwrap_err(), Fault::Unbound);
        let bad = l.admit(
            DIR,
            Class::Generation,
            MIB,
            Bind::domain(5, 1),
            Track::Touch,
        );
        assert_eq!(bad.unwrap_err(), Fault::BadBind);
        assert_eq!(
            l.admit(LIB, Class::Resident, MIB, Bind::NONE, Track::Whole)
                .unwrap_err(),
            Fault::WrongPhase {
                phase: Phase::Flight
            }
        );
        let mut tight = Ledger::new(Limits {
            peak: 3 * MIB,
            ..limits("G")
        });
        let _a = tight
            .admit(DIR, Class::Generation, 2 * MIB, bind, Track::Touch)
            .unwrap();
        assert!(matches!(
            tight.admit(BUILD, Class::Transient, 2 * MIB, Bind::NONE, Track::Touch),
            Err(Fault::OverPeak { .. })
        ));
        assert_eq!(tight.report().denied, 1);
    }

    #[test]
    fn c06_01_pressure_blocks_arm_and_lists_tables_under_construction() {
        let mut l = flying("G");
        let sun = l.feature("solar07.dusk").unwrap();
        let free = l.feature("hiz").unwrap();
        l.arm(free, Bind::NONE, Vec::new()).unwrap();
        // A table is still being built when the warning arrives.
        let table = l
            .admit(DIR, Class::Generation, 2 * MIB, sun_table(), Track::Touch)
            .unwrap();
        assert_eq!(l.pressure(), vec![table.id()]);
        assert_eq!(l.state(free), State::Failed(Cause::MemoryWarning));
        // The background task finishes before `relax`. Neither candidate returns.
        assert_eq!(l.arm(sun, sun_table(), vec![table]), Err(Fault::Pressure));
        assert_eq!(l.arm(free, Bind::NONE, Vec::new()), Err(Fault::Pressure));
        assert_eq!(l.collect().len(), 1);
        let t = l.begin_frame(&snap(1, 1, 1)).unwrap();
        assert!(!t.candidate(sun) && !t.candidate(free));
        l.cancel(t).unwrap();
        let refused = l.admit(DIR, Class::Generation, MIB, sun_table(), Track::Touch);
        assert_eq!(refused.unwrap_err(), Fault::Pressure);
        l.relax();
        let table = l
            .admit(DIR, Class::Generation, MIB, sun_table(), Track::Touch)
            .unwrap();
        l.arm(sun, sun_table(), vec![table]).unwrap();
        // Arming is a scene operation, not a meter one.
        l.enter(Phase::Meter).unwrap();
        assert_eq!(
            l.arm(free, Bind::NONE, Vec::new()),
            Err(Fault::WrongPhase {
                phase: Phase::Meter
            })
        );
    }

    #[test]
    fn c06_02_meter_and_build_jobs_hold_what_they_bound() {
        let mut l = flying("G");
        let table = l
            .admit(DIR, Class::Generation, MIB, sun_table(), Track::Touch)
            .unwrap();
        assert_eq!(
            l.begin_job(Job::Meter, 0).unwrap_err(),
            Fault::WrongPhase {
                phase: Phase::Flight
            }
        );
        l.enter(Phase::Meter).unwrap();
        assert!(l.begin_frame(&snap(1, 1, 1)).is_err());
        let buffers = l
            .admit(METER, Class::OnDemand, 12 * MIB, Bind::NONE, Track::Touch)
            .unwrap();
        let blas = l
            .admit(METER, Class::OnDemand, 4 * MIB, Bind::NONE, Track::Whole)
            .unwrap();
        let job = l.begin_job(Job::Meter, 0).unwrap();
        l.touch(&job, buffers.id()).unwrap();
        l.touch(&job, blas.id()).unwrap();
        // The meter cannot bind scene resources.
        assert_eq!(
            l.touch(&job, table.id()),
            Err(Fault::WrongClass(Class::Generation))
        );
        let job = l.submit(job).unwrap();
        // Cancel, background and memory warning while the GPU is still running.
        assert_eq!(l.pressure(), vec![table.id(), buffers.id(), blas.id()]);
        l.retire(buffers);
        l.retire(blas);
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
        l.end(job, Outcome::Suspended).unwrap();
        assert!(l.enter(Phase::Flight).is_err());
        assert_eq!(l.collect().len(), 2);
        l.enter(Phase::Flight).unwrap();
        l.relax();

        // A build with no frame in flight: staging waits for the build itself.
        let stage = l
            .admit(BUILD, Class::Transient, MIB, Bind::NONE, Track::Touch)
            .unwrap();
        let build = l.begin_job(Job::Build, 2).unwrap();
        l.touch(&build, stage.id()).unwrap();
        let build = l.submit(build).unwrap();
        assert_eq!(l.in_flight(2), 1);
        l.retire(stage);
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
        assert_eq!((l.collect().len(), l.in_flight(2)), (1, 0));
        l.retire(table);
        assert_eq!(l.collect().len(), 1);
        l.settled().unwrap();
        let r = l.report();
        assert_eq!((r.held, r.launch_resident, r.peak), (0, 0, 17 * MIB));
    }

    #[test]
    fn c06_03_dropped_drawables_and_background_errors_are_not_faults() {
        let mut l = flying("G");
        let s = snap(1, 1, 1);
        let f = l.feature("solar07.day").unwrap();
        l.arm(f, Bind::NONE, Vec::new()).unwrap();
        // No drawable five times in a row: nothing leaks, nothing is disabled.
        for _ in 0..5 {
            let t = l.begin_frame(&s).unwrap();
            assert!(t.candidate(f));
            l.cancel(t).unwrap();
        }
        // A ticket from another ledger changes nothing here.
        let mut other = flying("G");
        let g = other.feature("solar07.day").unwrap();
        other.arm(g, Bind::NONE, Vec::new()).unwrap();
        let foreign = other.begin_frame(&s).unwrap();
        let foreign = other.submit(foreign).unwrap();
        assert_eq!(l.end(foreign, Outcome::GpuError), Err(Fault::UnknownTicket));
        assert_eq!(l.state(f), State::On(Bind::NONE));
        // Error code 7 after backgrounding.
        let t = l.begin_frame(&s).unwrap();
        let p = l.submit(t).unwrap();
        l.end(p, Outcome::Suspended).unwrap();
        assert_eq!(l.state(f), State::On(Bind::NONE));
        // A real GPU error is permanent for the candidates that ran.
        let t = l.begin_frame(&s).unwrap();
        let p = l.submit(t).unwrap();
        l.end(p, Outcome::GpuError).unwrap();
        assert_eq!(l.state(f), State::Failed(Cause::GpuError));
        assert_eq!(
            l.arm(f, Bind::NONE, Vec::new()),
            Err(Fault::Sticky(Cause::GpuError))
        );
        assert!(!l.begin_frame(&s).unwrap().candidate(f));
    }

    #[test]
    fn c06_06_versions_come_only_from_the_snapshot() {
        let mut l = flying("G");
        let s1 = snap(1, 1, 1);
        let hiz = l.feature("hiz").unwrap();
        l.arm(hiz, Bind::part(RT, 1), Vec::new()).unwrap();
        let sun = l.feature("solar07.dusk").unwrap();
        let table = l
            .admit(DIR, Class::Generation, MIB, sun_table(), Track::Touch)
            .unwrap();
        let table_id = table.id();
        l.arm(sun, sun_table(), vec![table]).unwrap();
        let spare = l
            .admit(DIR, Class::Generation, MIB, sun_table(), Track::Touch)
            .unwrap();
        let a = l.begin_frame(&s1).unwrap();
        assert!(a.candidate(hiz) && a.candidate(sun));
        l.touch_feature(&a, sun).unwrap();
        let a = l.submit(a).unwrap();

        // Relight: commit 2 inherits every geometry part from commit 1.
        let s2 = snap(2, 1, 2);
        l.advance(&s2).unwrap();
        assert_eq!(l.state(hiz), State::On(Bind::part(RT, 1)));
        assert_eq!(l.state(sun), State::Failed(Cause::Stale));
        let b = l.begin_frame(&s2).unwrap();
        assert!(b.candidate(hiz) && !b.candidate(sun));
        assert_eq!(l.touch(&b, table_id), Err(Fault::Retired));
        assert!(matches!(
            l.touch(&b, spare.id()),
            Err(Fault::Stale { gen: 2, .. })
        ));
        assert_eq!(l.behind(), vec![spare.id()]);
        // Nothing older than what a frame already used is accepted.
        assert_eq!(
            l.begin_frame(&s1).unwrap_err(),
            Fault::StaleSnapshot { have: 1, seen: 2 }
        );
        assert!(matches!(
            l.admit(DIR, Class::Generation, MIB, sun_table(), Track::Touch),
            Err(Fault::Stale { .. })
        ));
        assert!(matches!(
            l.arm(sun, sun_table(), Vec::new()),
            Err(Fault::Stale { .. })
        ));
        // A table for the commit under construction is fine, a shadow part of
        // an aborted commit is not.
        let next = Bind::part(RT, 3).and(Bind::domain(LIGHT, 3));
        let building = l
            .admit(DIR, Class::Generation, MIB, next, Track::Touch)
            .unwrap();
        assert!(l.behind().iter().all(|id| *id != building.id()));
        l.advance(&snap(4, 1, 4)).unwrap();
        assert_eq!(l.behind(), vec![spare.id(), building.id()]);
        assert!(matches!(l.settled(), Err(Fault::Unsettled { behind, .. }) if behind == 2 * MIB));
        // Frame a still holds the old table.
        assert!(l.collect().is_empty());
        l.end(a, Outcome::Completed).unwrap();
        assert_eq!(ids(l.collect()), vec![table_id]);
        l.cancel(b).unwrap();
        assert!(l.report().stale_rejected >= 4);
    }

    #[test]
    fn c06_07_armed_leases_stay_bindable_and_every_class_is_version_checked() {
        let mut l = flying("G");
        let f = l.feature("solar07.day").unwrap();
        let g = l.feature("hiz").unwrap();
        let table = l
            .admit(DIR, Class::Generation, MIB, Bind::part(RT, 1), Track::Touch)
            .unwrap();
        let id = table.id();
        l.arm(f, Bind::part(RT, 1), vec![table]).unwrap();
        let t = l.begin_frame(&snap(1, 1, 1)).unwrap();
        l.touch(&t, id).unwrap();
        l.touch_feature(&t, f).unwrap();
        assert_eq!(l.touch_feature(&t, g), Err(Fault::NotArmed));
        // Scratch cannot be armed, and a lease cannot serve two candidates.
        let geom1 = Bind::domain(GEOM, 1);
        let scratch = l
            .admit(BUILD, Class::Transient, MIB, geom1, Track::Touch)
            .unwrap();
        assert_eq!(
            l.arm(g, geom1, vec![scratch]),
            Err(Fault::WrongClass(Class::Transient))
        );
        let wide = l
            .admit(DIR, Class::Generation, MIB, sun_table(), Track::Touch)
            .unwrap();
        assert!(matches!(
            l.arm(g, Bind::part(RT, 1), vec![wide]),
            Err(Fault::Stale { .. })
        ));
        // Versioned scratch is checked exactly like a table.
        let stage = l
            .admit(BUILD, Class::Transient, MIB, geom1, Track::Touch)
            .unwrap();
        l.touch(&t, stage.id()).unwrap();
        let t = l.submit(t).unwrap();
        let s3 = snap(3, 3, 3);
        let u = l.begin_frame(&s3).unwrap();
        assert_eq!(l.state(f), State::Failed(Cause::Stale));
        assert!(matches!(
            l.touch(&u, stage.id()),
            Err(Fault::Stale { gen: 3, .. })
        ));
        assert_eq!(l.behind(), vec![stage.id()]);
        assert!(matches!(l.settled(), Err(Fault::Unsettled { behind, .. }) if behind == MIB));
        l.retire(stage);
        l.cancel(u).unwrap();
        l.end(t, Outcome::Completed).unwrap();
        assert_eq!(l.collect().len(), 4);
        l.settled().unwrap();
    }

    #[test]
    fn c06_10_a_partial_fallback_invalidates_the_run() {
        let mut l = Ledger::new(limits("G"));
        l.library(0, "A", "r", true).unwrap();
        assert_eq!(
            l.library(0, "A", "r", true),
            Err(Fault::LibraryRetry { id: 0 })
        );
        assert_eq!(
            l.library(0, "G", "r", true),
            Err(Fault::LibraryOrigin { id: 0 })
        );
        assert_eq!(
            l.library(1, "F", "x", true),
            Err(Fault::LibraryOrigin { id: 1 })
        );
        l.library(1, "G", "h", true).unwrap();
        assert_eq!(
            l.library(1, "A", "h0", true),
            Err(Fault::LibraryDrift { id: 1 })
        );
        assert!(l.report().run_valid);
        // Variant fails once, A compiles once, nothing after that.
        l.library(2, "G", "d", false).unwrap();
        assert_eq!(
            l.library(2, "G", "d", true),
            Err(Fault::LibraryRetry { id: 2 })
        );
        l.library(2, "A", "d0", true).unwrap();
        assert_eq!(
            l.library(2, "A", "d0", true),
            Err(Fault::LibraryRetry { id: 2 })
        );
        assert_eq!(l.library(6, "A", "", true), Err(Fault::LibraryId(6)));
        let r = l.report();
        assert_eq!((r.mixed, r.failed_compiles, r.run_valid), (true, 1, false));
        let text = r.to_string();
        assert!(
            text.contains(" mixed=true failed_compiles=1 run_valid=false"),
            "{text}"
        );
        assert!(text.ends_with("lib0=Ax1 lib1=Gx1 lib2=Ax2"), "{text}");
        l.enter(Phase::Flight).unwrap();
        assert_eq!(
            l.library(3, "G", "c", true),
            Err(Fault::LibraryLate {
                id: 3,
                phase: Phase::Flight
            })
        );

        // The same origin is never compiled twice, A included.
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
        let r = a.report();
        assert_eq!((r.mixed, r.failed_compiles, r.run_valid), (false, 1, false));

        // A variant arm whose libraries all fell back is not that arm.
        let mut all = Ledger::new(limits("F"));
        for id in 1..=4 {
            all.library(id, "A", "s", true).unwrap();
        }
        assert!(all.report().mixed);
        // V arms carry no libraries of their own: all A is the valid state.
        let mut v = Ledger::new(limits("VS"));
        for id in 0..=4 {
            v.library(id, "A", "s", true).unwrap();
        }
        assert!(v.report().run_valid);
    }

    #[test]
    fn c06_13_phases_overflow_and_ticket_limits() {
        let mut l = flying("A");
        assert_eq!(
            l.enter(Phase::Launch),
            Err(Fault::WrongPhase {
                phase: Phase::Flight
            })
        );
        l.enter(Phase::Background).unwrap();
        assert!(l.enter(Phase::Launch).is_err());
        l.enter(Phase::Flight).unwrap();

        let mut big = Ledger::new(Limits {
            peak: u64::MAX,
            owners: vec![(DIR, u64::MAX)],
            ..limits("G")
        });
        let bind = Bind::part(RT, 1);
        let _kept = big
            .admit(DIR, Class::Generation, 100, bind, Track::Touch)
            .unwrap();
        let huge = big.admit(DIR, Class::Generation, u64::MAX, bind, Track::Touch);
        assert_eq!(huge.unwrap_err(), Fault::Overflow);
        assert_eq!(big.report().peak, 100);

        let s = snap(1, 1, 1);
        let frames: Vec<_> = (0..3).map(|_| l.begin_frame(&s).unwrap()).collect();
        assert_eq!(l.begin_frame(&s).unwrap_err(), Fault::TooManyFrames);
        for f in frames {
            l.cancel(f).unwrap();
        }
        // Jobs can never take the slots frames need.
        let jobs: Vec<_> = (0..5)
            .map(|_| l.begin_job(Job::Build, 9).unwrap())
            .collect();
        assert_eq!(
            l.begin_job(Job::Build, 9).unwrap_err(),
            Fault::TooManyTickets
        );
        assert_eq!(l.in_flight(9), 5);
        let frames: Vec<_> = (0..3).map(|_| l.begin_frame(&s).unwrap()).collect();
        for t in frames.into_iter().chain(jobs) {
            l.cancel(t).unwrap();
        }
        assert_eq!(l.in_flight(9), 0);
    }

    #[test]
    fn jc_01_a_lease_waits_only_for_the_submissions_that_bound_it() {
        let mut l = flying("G");
        let s = snap(1, 1, 1);
        let table = l
            .admit(DIR, Class::Generation, MIB, sun_table(), Track::Touch)
            .unwrap();
        let unused = l
            .admit(BUILD, Class::Transient, MIB, Bind::NONE, Track::Touch)
            .unwrap();
        let (table_id, unused_id) = (table.id(), unused.id());
        let a = l.begin_frame(&s).unwrap();
        l.touch(&a, table_id).unwrap();
        let a = l.submit(a).unwrap();
        let b = l.begin_frame(&s).unwrap();
        let b = l.submit(b).unwrap();
        l.retire(table);
        l.retire(unused);
        // Never bound: free at once, although two frames are in flight.
        assert_eq!(ids(l.collect()), vec![unused_id]);
        // Bound by a only: free when a completes, although b is in flight.
        l.end(a, Outcome::Completed).unwrap();
        assert_eq!(ids(l.collect()), vec![table_id]);
        l.end(b, Outcome::Completed).unwrap();

        // A ticket still being encoded may bind a lease retired after it began.
        let late = l
            .admit(DIR, Class::Generation, MIB, sun_table(), Track::Touch)
            .unwrap();
        let late_id = late.id();
        let t = l.begin_frame(&s).unwrap();
        l.retire(late);
        assert!(l.collect().is_empty());
        l.touch(&t, late_id).unwrap();
        let t = l.submit(t).unwrap();
        // The next frame began after the retire and cannot bind it.
        let next = l.begin_frame(&s).unwrap();
        assert_eq!(l.touch(&next, late_id), Err(Fault::Retired));
        assert!(l.collect().is_empty());
        l.end(t, Outcome::Completed).unwrap();
        assert_eq!(ids(l.collect()), vec![late_id]);
        l.cancel(next).unwrap();
        l.settled().unwrap();
    }

    #[test]
    fn jc_01_without_proof_every_earlier_submission_must_end() {
        for by_touch in [false, true] {
            let mut l = Ledger::new(Limits {
                touch_reclaim: by_touch,
                ..limits("G")
            });
            let s = snap(1, 1, 1);
            let track = if by_touch { Track::Whole } else { Track::Touch };
            let table = l
                .admit(DIR, Class::Generation, MIB, sun_table(), track)
                .unwrap();
            let unused = l
                .admit(BUILD, Class::Transient, MIB, Bind::NONE, track)
                .unwrap();
            let a = l.begin_frame(&s).unwrap();
            l.touch(&a, table.id()).unwrap();
            let a = l.submit(a).unwrap();
            let b = l.begin_frame(&s).unwrap();
            let b = l.submit(b).unwrap();
            l.retire(table);
            l.retire(unused);
            let c = l.begin_frame(&s).unwrap();
            assert!(l.collect().is_empty());
            l.end(a, Outcome::Completed).unwrap();
            assert!(l.collect().is_empty());
            l.end(b, Outcome::Completed).unwrap();
            // c began after the retire and does not hold them.
            assert_eq!(l.collect().len(), 2);
            l.cancel(c).unwrap();
        }
    }

    #[test]
    fn a_failure_never_changes_a_ticket_that_already_began() {
        let mut l = flying("G");
        let s = snap(1, 1, 1);
        let f = l.feature("solar07.dusk").unwrap();
        let g = l.feature("hiz").unwrap();
        let table = l
            .admit(DIR, Class::Generation, MIB, sun_table(), Track::Touch)
            .unwrap();
        l.arm(f, sun_table(), vec![table]).unwrap();
        l.arm(g, Bind::NONE, Vec::new()).unwrap();
        let a = l.begin_frame(&s).unwrap();
        // The main pass finds a bad index. Shadow and mirror of this frame
        // still use the table; the next frame does not.
        l.fail(f, Cause::Bounds);
        assert!(a.candidate(f) && a.candidate(g));
        l.touch_feature(&a, f).unwrap();
        let b = l.begin_frame(&s).unwrap();
        assert!(!b.candidate(f) && b.candidate(g));
        assert_eq!(l.touch_feature(&b, f), Err(Fault::NotArmed));
        assert_eq!(a.snap(), b.snap());
        assert!(l.collect().is_empty());
        let a = l.submit(a).unwrap();
        l.cancel(b).unwrap();
        assert!(l.collect().is_empty());
        l.end(a, Outcome::Completed).unwrap();
        assert_eq!(l.collect().len(), 1);
        // Bounds heals with a new table.
        let table = l
            .admit(DIR, Class::Generation, MIB, sun_table(), Track::Touch)
            .unwrap();
        l.arm(f, sun_table(), vec![table]).unwrap();
        let features = l.report().features;
        assert_eq!(features[0], ("solar07.dusk", State::On(sun_table()), 1));
        assert_eq!(SHADOW, 3);
    }
}
