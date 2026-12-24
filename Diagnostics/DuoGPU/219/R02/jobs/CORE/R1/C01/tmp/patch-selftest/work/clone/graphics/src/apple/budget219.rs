//! Duo219 R1 · C01 · cross-module resource budget and lifetime audit.
//!
//! std only, no Metal types. Nothing here allocates GPU memory or decides
//! which shader runs. Modules ask before they allocate, tell the ledger when
//! a frame starts and completes, and read back one frozen answer per frame.
//! A normal launch (`Limits::normal`) refuses every request, so the shipped
//! A path keeps zero candidate bytes. Callers may skip constructing a
//! `Ledger` at all in that case.
#![allow(dead_code)]

use std::fmt;

pub type Bytes = u64;

/// Scene / acceleration-structure generation (C02 `LightKey.snapshot`).
#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Debug, Hash)]
pub struct Gen(pub u64);

#[derive(Clone, Copy, PartialEq, Eq, Debug, Hash)]
pub struct Owner(pub &'static str);

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Class {
    /// Lives as long as the scene: libraries, pipeline states.
    Resident,
    /// Bound to one generation: acceleration structures, sun tables, hit tables.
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
        class: Class,
        phase: Phase,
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
    NoGen,
    StaleGen {
        have: Gen,
        need: Gen,
    },
    Torn {
        part: &'static str,
        have: Gen,
        need: Gen,
    },
    Missing(&'static str),
    TooManyFrames,
    Busy {
        bytes: Bytes,
        frames: usize,
    },
    UnknownLease,
    Sticky(Cause),
    TooManyFeatures,
    Unsettled {
        transient: Bytes,
        retiring: Bytes,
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

/// Permission to hold `bytes`. Not `Clone`; hand it back with `retire`.
#[derive(Debug)]
pub struct Lease {
    id: u32,
}

impl Lease {
    pub fn id(&self) -> u32 {
        self.id
    }
}

#[derive(Clone, PartialEq, Eq, Debug)]
pub struct Released {
    pub id: u32,
    pub owner: Owner,
    pub bytes: Bytes,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct FeatureId(u8);

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum State {
    Off,
    On(Gen),
    Failed(Cause),
}

/// One submitted frame. Every pass of the frame reads the same generation
/// and the same candidate switches from this value.
#[derive(Debug)]
pub struct Frame {
    serial: u64,
    gen: Gen,
    on: u32,
}

impl Frame {
    pub fn gen(&self) -> Gen {
        self.gen
    }
    pub fn candidate(&self, f: FeatureId) -> bool {
        self.on >> f.0 & 1 == 1
    }
}

pub struct Limits {
    /// Not a trial, arm A, meter closed. Every request is refused.
    pub normal: bool,
    /// The arm selected for this process ("A", "G", ...).
    pub arm: &'static str,
    /// Cap on all candidate bytes held at once, live and retiring.
    pub peak: Bytes,
    /// Per-owner caps. An owner that is not listed has cap 0.
    pub owners: Vec<(Owner, Bytes)>,
    /// Parts that must carry the same generation to publish a world.
    pub parts: Vec<&'static str>,
    /// Command buffers allowed in flight (render.rs IN_FLIGHT = 3).
    pub in_flight: usize,
}

impl Limits {
    /// Parts of one consistent snapshot. `accel` and `hit` only exist with RT.
    pub fn parts(rt: bool) -> Vec<&'static str> {
        let mut p = vec![
            "geometry",
            "instances",
            "materials",
            "main",
            "shadow",
            "mirror",
        ];
        if rt {
            p.extend(["accel", "hit"]);
        }
        p
    }
}

const MAX_FRAMES: usize = 8;
const MAX_FEATURES: usize = 32;
const LIBRARIES: usize = 6;

struct Slot {
    id: u32,
    owner: Owner,
    class: Class,
    bytes: Bytes,
    gen: Option<Gen>,
    /// `Some(serial)`: retired, free once every frame up to `serial` is done.
    retiring: Option<u64>,
}

struct Switch {
    name: &'static str,
    state: State,
    sticky: Option<Cause>,
    leases: Vec<u32>,
    falls: u32,
}

#[derive(Default, Clone)]
struct Library {
    attempts: u8,
    frozen: Option<(String, String)>,
}

#[derive(Clone, PartialEq, Eq, Debug, Default)]
pub struct Report {
    pub held: Bytes,
    pub peak: Bytes,
    pub launch_resident: Bytes,
    pub transient: Bytes,
    pub retiring: Bytes,
    pub denied: u32,
    pub stale_rejected: u32,
    pub owners: Vec<(&'static str, Bytes, Bytes)>,
    pub features: Vec<(&'static str, State, u32)>,
    pub libraries: Vec<(u8, String, u8)>,
}

impl fmt::Display for Report {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(
            f,
            "Duo219 budget held={} peak={} launch_resident={} transient={} retiring={} denied={} stale={}",
            self.held, self.peak, self.launch_resident, self.transient, self.retiring, self.denied,
            self.stale_rejected
        )?;
        for (name, held, peak) in &self.owners {
            write!(f, " {name}={held}/{peak}")?;
        }
        for (name, state, falls) in &self.features {
            write!(f, " {name}={state:?}x{falls}")?;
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
    world: Option<Gen>,
    slots: Vec<Slot>,
    next_id: u32,
    frames: [Option<u64>; MAX_FRAMES],
    serial: u64,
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
            world: None,
            slots: Vec::new(),
            next_id: 1,
            frames: [None; MAX_FRAMES],
            serial: 0,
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
    pub fn world(&self) -> Option<Gen> {
        self.world
    }

    fn cap(&self, owner: Owner) -> Bytes {
        self.limits
            .owners
            .iter()
            .find(|o| o.0 == owner)
            .map_or(0, |o| o.1)
    }
    fn held(&self, pick: impl Fn(&Slot) -> bool) -> Bytes {
        self.slots.iter().filter(|s| pick(s)).map(|s| s.bytes).sum()
    }
    fn in_flight(&self) -> usize {
        self.frames.iter().flatten().count()
    }
    fn deny<T>(&mut self, fault: Fault) -> Result<T, Fault> {
        self.denied += 1;
        Err(fault)
    }

    /// Ask before allocating. A refusal means: take the original path.
    pub fn admit(
        &mut self,
        owner: Owner,
        class: Class,
        bytes: Bytes,
        gen: Option<Gen>,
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
            return self.deny(Fault::WrongPhase { class, phase });
        }
        if class == Class::Generation {
            let Some(have) = gen else {
                return self.deny(Fault::NoGen);
            };
            if let Some(need) = self.world.filter(|w| have < *w) {
                self.stale_rejected += 1;
                return self.deny(Fault::StaleGen { have, need });
            }
        }
        let cap = self.cap(owner);
        let own = self.held(|s| s.owner == owner);
        if own.saturating_add(bytes) > cap {
            return self.deny(Fault::OverOwner {
                owner,
                held: own,
                want: bytes,
                cap,
            });
        }
        let all = self.held(|_| true);
        if all.saturating_add(bytes) > self.limits.peak {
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
            gen,
            retiring: None,
        });
        self.peak = self.peak.max(all + bytes);
        match self.owner_peak.iter_mut().find(|o| o.0 == owner) {
            Some(o) => o.1 = o.1.max(own + bytes),
            None => self.owner_peak.push((owner, own + bytes)),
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
    /// the lease, which happens after the last frame that could reference it.
    pub fn retire(&mut self, lease: Lease) {
        self.retire_id(lease.id);
    }

    /// Leases whose GPU objects may be dropped now.
    pub fn collect(&mut self) -> Vec<Released> {
        let oldest = self.frames.iter().flatten().min().copied();
        let mut out = Vec::new();
        self.slots.retain(|s| match s.retiring {
            Some(after) if oldest.is_none_or(|o| o > after) => {
                out.push(Released {
                    id: s.id,
                    owner: s.owner,
                    bytes: s.bytes,
                });
                false
            }
            _ => true,
        });
        out
    }

    /// Publish one complete world. Every required part must carry `gen`, and
    /// `gen` must be newer than the current world. On any error the current
    /// world stays. Returns live generation-bound leases that are now behind,
    /// for their owners to retire.
    pub fn publish(&mut self, gen: Gen, parts: &[(&'static str, Gen)]) -> Result<Vec<u32>, Fault> {
        if let Some(need) = self.world.filter(|w| gen <= *w) {
            self.stale_rejected += 1;
            return Err(Fault::StaleGen { have: gen, need });
        }
        for &part in &self.limits.parts {
            if !parts.iter().any(|p| p.0 == part) {
                return Err(Fault::Missing(part));
            }
        }
        if let Some(&(part, have)) = parts.iter().find(|p| p.1 != gen) {
            return Err(Fault::Torn {
                part,
                have,
                need: gen,
            });
        }
        self.world = Some(gen);
        for i in 0..self.features.len() {
            if matches!(self.features[i].state, State::On(g) if g != gen) {
                self.drop_feature(i, Cause::Stale);
            }
        }
        Ok(self
            .slots
            .iter()
            .filter(|s| s.retiring.is_none() && s.gen.is_some_and(|g| g < gen))
            .map(|s| s.id)
            .collect())
    }

    /// Freeze the generation and the candidate switches for one frame.
    pub fn begin_frame(&mut self) -> Result<Frame, Fault> {
        let gen = self.world.ok_or(Fault::Missing("world"))?;
        if self.phase != Phase::Flight && self.phase != Phase::Launch {
            return Err(Fault::WrongPhase {
                class: Class::Transient,
                phase: self.phase,
            });
        }
        if self.in_flight() >= self.limits.in_flight {
            return Err(Fault::TooManyFrames);
        }
        self.serial += 1;
        let serial = self.serial;
        *self
            .frames
            .iter_mut()
            .find(|f| f.is_none())
            .ok_or(Fault::TooManyFrames)? = Some(serial);
        let mut on = 0;
        for (i, s) in self.features.iter().enumerate() {
            if s.state == State::On(gen) {
                on |= 1 << i;
            }
        }
        Ok(Frame { serial, gen, on })
    }

    /// A frame is about to bind the resource behind `lease`.
    pub fn touch(&mut self, frame: &Frame, lease: &Lease) -> Result<(), Fault> {
        let slot = self
            .slots
            .iter()
            .find(|s| s.id == lease.id)
            .ok_or(Fault::UnknownLease)?;
        let (class, gen, retiring) = (slot.class, slot.gen, slot.retiring);
        match gen {
            Some(have) if class == Class::Generation && have != frame.gen => {
                self.stale_rejected += 1;
                Err(Fault::StaleGen {
                    have,
                    need: frame.gen,
                })
            }
            // Retired before this frame began: the owner may already have dropped it.
            _ if retiring.is_some_and(|after| after < frame.serial) => Err(Fault::UnknownLease),
            _ => Ok(()),
        }
    }

    /// Command buffer reached Completed (`ok`) or Error.
    pub fn end_frame(&mut self, frame: Frame, ok: bool) {
        for f in &mut self.frames {
            if *f == Some(frame.serial) {
                *f = None;
            }
        }
        if !ok {
            // The error cannot be attributed, so every candidate that ran goes.
            for i in 0..self.features.len() {
                if frame.on >> i & 1 == 1 {
                    self.drop_feature(i, Cause::GpuError);
                }
            }
        }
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
            leases: Vec::new(),
            falls: 0,
        });
        Ok(FeatureId(self.features.len() as u8 - 1))
    }

    pub fn state(&self, f: FeatureId) -> State {
        self.features[f.0 as usize].state
    }

    /// The candidate is complete for `gen` and may run from the next frame.
    /// On error the leases are retired and the original path stays.
    pub fn arm(&mut self, f: FeatureId, gen: Gen, leases: Vec<Lease>) -> Result<(), Fault> {
        let i = f.0 as usize;
        let fault = if self.limits.normal {
            Some(Fault::Normal)
        } else if let Some(cause) = self.features[i].sticky {
            Some(Fault::Sticky(cause))
        } else if self.world != Some(gen) {
            self.stale_rejected += 1;
            Some(match self.world {
                Some(need) => Fault::StaleGen { have: gen, need },
                None => Fault::Missing("world"),
            })
        } else {
            leases
                .iter()
                .find_map(|l| match self.slots.iter().find(|s| s.id == l.id) {
                    None => Some(Fault::UnknownLease),
                    Some(s) if s.retiring.is_some() => Some(Fault::UnknownLease),
                    Some(s) if s.class == Class::Generation && s.gen != Some(gen) => {
                        Some(Fault::StaleGen {
                            have: s.gen.unwrap_or(Gen(0)),
                            need: gen,
                        })
                    }
                    _ => None,
                })
        };
        if let Some(fault) = fault {
            for l in leases {
                self.retire_id(l.id);
            }
            return Err(fault);
        }
        self.drop_feature_leases(i);
        self.features[i].leases = leases.into_iter().map(|l| l.id).collect();
        self.features[i].state = State::On(gen);
        Ok(())
    }

    fn drop_feature_leases(&mut self, i: usize) {
        for id in std::mem::take(&mut self.features[i].leases) {
            self.retire_id(id);
        }
    }

    fn drop_feature(&mut self, i: usize, cause: Cause) {
        self.drop_feature_leases(i);
        let s = &mut self.features[i];
        if matches!(s.state, State::On(_)) {
            s.falls += 1;
        }
        s.state = State::Failed(cause);
        if cause.sticky() {
            s.sticky = Some(cause);
        }
    }

    /// The candidate cannot be trusted. Frames already begun keep what they
    /// froze. The next frame takes the original path.
    pub fn fail(&mut self, f: FeatureId, cause: Cause) {
        self.drop_feature(f.0 as usize, cause);
    }

    /// Memory warning. Every candidate falls back, new requests are refused
    /// until `relax`, and the caller cancels the returned transient and
    /// on-demand leases.
    pub fn pressure(&mut self) -> Vec<u32> {
        self.tight = true;
        for i in 0..self.features.len() {
            if matches!(self.features[i].state, State::On(_)) {
                self.drop_feature(i, Cause::MemoryWarning);
            }
        }
        self.slots
            .iter()
            .filter(|s| {
                s.retiring.is_none() && matches!(s.class, Class::Transient | Class::OnDemand)
            })
            .map(|s| s.id)
            .collect()
    }

    pub fn relax(&mut self) {
        self.tight = false;
    }

    /// Phase change. Flight cannot start while meter bytes exist, and the
    /// meter cannot open while flight frames are in flight.
    pub fn enter(&mut self, to: Phase) -> Result<(), Fault> {
        let meter = self.held(|s| s.class == Class::OnDemand);
        let frames = self.in_flight();
        let blocked = match to {
            Phase::Flight | Phase::Launch => meter > 0,
            Phase::Meter => frames > 0 || self.limits.normal,
            Phase::Background => false,
        };
        if blocked {
            return Err(Fault::Busy {
                bytes: meter,
                frames,
            });
        }
        self.phase = to;
        Ok(())
    }

    /// Record one `new_library_with_source` result for an application library
    /// (0 raster, 1 hardware, 2 daylight, 3 clear_dusk, 4 nocturnal, 5 night).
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
        if variant && (self.limits.normal || origin != self.limits.arm || id == 0) {
            return Err(Fault::LibraryOrigin { id });
        }
        let lib = &mut self.libraries[i];
        // One variant attempt, then at most one A attempt.
        if lib.attempts >= 2 || (lib.attempts == 1 && variant) {
            return Err(Fault::LibraryRetry { id });
        }
        if lib
            .frozen
            .as_ref()
            .is_some_and(|f| f.0 != origin || f.1 != sha)
        {
            return Err(Fault::LibraryDrift { id });
        }
        if lib.frozen.is_some() {
            return Err(Fault::LibraryRetry { id });
        }
        lib.attempts += 1;
        if ok {
            lib.frozen = Some((origin.to_owned(), sha.to_owned()));
        }
        Ok(())
    }

    /// Steady state: no scratch left and nothing waiting to be freed.
    pub fn settled(&self) -> Result<(), Fault> {
        let transient = self.held(|s| s.class == Class::Transient && s.retiring.is_none());
        let retiring = self.held(|s| s.retiring.is_some());
        if transient + retiring > 0 {
            return Err(Fault::Unsettled {
                transient,
                retiring,
            });
        }
        Ok(())
    }

    pub fn report(&self) -> Report {
        Report {
            held: self.held(|_| true),
            peak: self.peak,
            launch_resident: self.launch_resident,
            transient: self.held(|s| s.class == Class::Transient && s.retiring.is_none()),
            retiring: self.held(|s| s.retiring.is_some()),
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
                .filter(|(_, l)| l.attempts > 0)
                .map(|(i, l)| {
                    let origin = l.frozen.as_ref().map_or("-", |f| f.0.as_str());
                    (i as u8, origin.to_owned(), l.attempts)
                })
                .collect(),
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

    fn limits(arm: &'static str) -> Limits {
        Limits {
            normal: false,
            arm,
            peak: 48 * MIB,
            owners: vec![
                (DIR, 4 * MIB),
                (BUILD, 16 * MIB),
                (METER, 24 * MIB),
                (LIB, 8 * MIB),
            ],
            parts: Limits::parts(true),
            in_flight: 3,
        }
    }
    fn world(g: u64) -> Vec<(&'static str, Gen)> {
        Limits::parts(true)
            .into_iter()
            .map(|p| (p, Gen(g)))
            .collect()
    }
    fn flying(arm: &'static str) -> Ledger {
        let mut l = Ledger::new(limits(arm));
        l.publish(Gen(1), &world(1)).unwrap();
        l.enter(Phase::Flight).unwrap();
        l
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
            assert_eq!(
                l.admit(DIR, class, 1, Some(Gen(1))).unwrap_err(),
                Fault::Normal
            );
        }
        assert!(l.enter(Phase::Meter).is_err());
        assert_eq!(
            l.library(1, "G", "x", true),
            Err(Fault::LibraryOrigin { id: 1 })
        );
        l.library(1, "A", "x", true).unwrap();
        let f = l.feature("solar07.day").unwrap();
        l.publish(Gen(1), &world(1)).unwrap();
        assert_eq!(l.arm(f, Gen(1), Vec::new()), Err(Fault::Normal));
        let r = l.report();
        assert_eq!((r.held, r.peak, r.launch_resident), (0, 0, 0));
        assert!(!l.begin_frame().unwrap().candidate(f));
    }

    #[test]
    fn unlisted_owner_and_caps_are_refused() {
        let mut l = flying("G");
        assert!(matches!(
            l.admit(Owner("hiz"), Class::Transient, 1, None),
            Err(Fault::OverOwner { cap: 0, .. })
        ));
        assert!(matches!(
            l.admit(DIR, Class::Generation, 5 * MIB, Some(Gen(1))),
            Err(Fault::OverOwner { .. })
        ));
        assert_eq!(
            l.admit(DIR, Class::Generation, MIB, None).unwrap_err(),
            Fault::NoGen
        );
        assert!(matches!(
            l.admit(LIB, Class::Resident, MIB, None),
            Err(Fault::WrongPhase {
                phase: Phase::Flight,
                ..
            })
        ));
        let mut tight = Ledger::new(Limits {
            peak: 3 * MIB,
            ..limits("G")
        });
        let _a = tight
            .admit(DIR, Class::Generation, 2 * MIB, Some(Gen(1)))
            .unwrap();
        assert!(matches!(
            tight.admit(BUILD, Class::Transient, 2 * MIB, None),
            Err(Fault::OverPeak { .. })
        ));
        assert_eq!(tight.report().denied, 1);
    }

    #[test]
    fn relight_counts_both_generations_until_the_last_frame_completes() {
        let mut l = flying("G");
        let f = l.feature("solar07.dusk").unwrap();
        let old = l.admit(DIR, Class::Generation, MIB, Some(Gen(1))).unwrap();
        let old_id = old.id();
        l.arm(f, Gen(1), vec![old]).unwrap();
        let a = l.begin_frame().unwrap();
        let b = l.begin_frame().unwrap();
        assert!(a.candidate(f) && b.candidate(f));

        // Next generation is built next to the live one.
        let scratch = l.admit(BUILD, Class::Transient, 8 * MIB, None).unwrap();
        let new = l.admit(DIR, Class::Generation, MIB, Some(Gen(2))).unwrap();
        assert_eq!(l.report().held, 10 * MIB);
        assert!(l.publish(Gen(2), &world(2)).unwrap().is_empty());
        // The old table was dropped by the publish but frames a, b may use it.
        assert_eq!(l.state(f), State::Failed(Cause::Stale));
        assert!(l.collect().is_empty());
        let c = l.begin_frame().unwrap();
        assert_eq!((c.gen(), c.candidate(f)), (Gen(2), false));
        assert_eq!(l.touch(&c, &new), Ok(()));
        l.arm(f, Gen(2), vec![new]).unwrap();
        l.retire(scratch);
        l.end_frame(a, true);
        assert!(l.collect().is_empty());
        l.end_frame(b, true);
        // Scratch was retired while c was in flight, so it waits for c.
        assert_eq!(
            l.collect(),
            vec![Released {
                id: old_id,
                owner: DIR,
                bytes: MIB
            }]
        );
        assert!(l.settled().is_err());
        l.end_frame(c, true);
        assert_eq!(l.collect().len(), 1);
        l.settled().unwrap();
        let r = l.report();
        assert_eq!((r.held, r.peak), (MIB, 10 * MIB));
        assert!(l.begin_frame().unwrap().candidate(f));
    }

    #[test]
    fn stale_torn_and_incomplete_worlds_keep_the_current_snapshot() {
        let mut l = flying("V");
        assert!(matches!(
            l.publish(Gen(1), &world(1)),
            Err(Fault::StaleGen { .. })
        ));
        let mut torn = world(2);
        torn[3].1 = Gen(1);
        assert_eq!(
            l.publish(Gen(2), &torn),
            Err(Fault::Torn {
                part: "main",
                have: Gen(1),
                need: Gen(2)
            })
        );
        let mut short = world(2);
        short.retain(|p| p.0 != "accel");
        assert_eq!(l.publish(Gen(2), &short), Err(Fault::Missing("accel")));
        let mut extra = world(2);
        extra.push(("solar07", Gen(1)));
        assert!(matches!(
            l.publish(Gen(2), &extra),
            Err(Fault::Torn {
                part: "solar07",
                ..
            })
        ));
        assert_eq!(l.world(), Some(Gen(1)));
        l.publish(Gen(3), &world(3)).unwrap();
        assert!(matches!(
            l.publish(Gen(2), &world(2)),
            Err(Fault::StaleGen { .. })
        ));
        assert!(matches!(
            l.admit(DIR, Class::Generation, 1, Some(Gen(2))),
            Err(Fault::StaleGen { .. })
        ));
        assert_eq!(l.report().stale_rejected, 3);
    }

    #[test]
    fn a_failure_never_changes_a_frame_that_already_began() {
        let mut l = flying("G");
        let f = l.feature("hiz").unwrap();
        let g = l.feature("solar07.day").unwrap();
        l.arm(f, Gen(1), Vec::new()).unwrap();
        l.arm(g, Gen(1), Vec::new()).unwrap();
        let a = l.begin_frame().unwrap();
        l.fail(f, Cause::Bounds);
        assert!(a.candidate(f) && a.candidate(g));
        let b = l.begin_frame().unwrap();
        assert!(!b.candidate(f) && b.candidate(g));
        // Bounds heals with a new arm; a GPU error does not.
        l.arm(f, Gen(1), Vec::new()).unwrap();
        l.end_frame(b, false);
        assert_eq!(l.state(g), State::Failed(Cause::GpuError));
        assert_eq!(
            l.arm(g, Gen(1), Vec::new()),
            Err(Fault::Sticky(Cause::GpuError))
        );
        l.end_frame(a, false);
        assert_eq!(
            l.arm(f, Gen(1), Vec::new()),
            Err(Fault::Sticky(Cause::GpuError))
        );
        let c = l.begin_frame().unwrap();
        assert!(!c.candidate(f) && !c.candidate(g));
    }

    #[test]
    fn a_late_table_cannot_arm_and_a_frame_cannot_bind_another_generation() {
        let mut l = flying("G");
        let f = l.feature("solar07.day").unwrap();
        let late = l.admit(DIR, Class::Generation, MIB, Some(Gen(1))).unwrap();
        let keep = l.admit(DIR, Class::Generation, MIB, Some(Gen(1))).unwrap();
        assert_eq!(l.publish(Gen(2), &world(2)).unwrap().len(), 2);
        assert!(matches!(
            l.arm(f, Gen(1), vec![late]),
            Err(Fault::StaleGen { .. })
        ));
        assert_eq!(l.state(f), State::Off);
        let frame = l.begin_frame().unwrap();
        assert!(matches!(
            l.touch(&frame, &keep),
            Err(Fault::StaleGen { .. })
        ));
        // The refused lease was retired by arm and is gone once no frame can see it.
        l.end_frame(frame, true);
        assert_eq!(l.collect().len(), 1);
        let wrong = l.admit(DIR, Class::Generation, MIB, Some(Gen(3))).unwrap();
        assert!(matches!(
            l.arm(f, Gen(2), vec![wrong]),
            Err(Fault::StaleGen { .. })
        ));
    }

    #[test]
    fn in_flight_limit_matches_the_renderer() {
        let mut l = flying("A");
        let frames: Vec<_> = (0..3).map(|_| l.begin_frame().unwrap()).collect();
        assert_eq!(l.begin_frame().unwrap_err(), Fault::TooManyFrames);
        for f in frames {
            l.end_frame(f, true);
        }
        l.begin_frame().unwrap();
        assert_eq!(
            Ledger::new(limits("A")).begin_frame().unwrap_err(),
            Fault::Missing("world")
        );
    }

    #[test]
    fn meter_memory_exists_only_while_the_meter_is_open() {
        let mut l = flying("A");
        assert!(matches!(
            l.admit(METER, Class::OnDemand, MIB, None),
            Err(Fault::WrongPhase {
                phase: Phase::Flight,
                ..
            })
        ));
        let frame = l.begin_frame().unwrap();
        assert_eq!(
            l.enter(Phase::Meter),
            Err(Fault::Busy {
                bytes: 0,
                frames: 1
            })
        );
        l.end_frame(frame, true);
        l.enter(Phase::Meter).unwrap();
        assert!(l.begin_frame().is_err());
        let buffers = l.admit(METER, Class::OnDemand, 12 * MIB, None).unwrap();
        let blas = l.admit(METER, Class::OnDemand, 4 * MIB, None).unwrap();
        assert!(l.admit(BUILD, Class::Transient, MIB, None).is_err());
        // Backgrounding is always allowed, but it is not a way back to flight.
        l.enter(Phase::Background).unwrap();
        assert_eq!(
            l.enter(Phase::Flight),
            Err(Fault::Busy {
                bytes: 16 * MIB,
                frames: 0
            })
        );
        assert_eq!(l.pressure(), vec![buffers.id(), blas.id()]);
        l.retire(buffers);
        l.retire(blas);
        assert!(l.enter(Phase::Flight).is_err());
        assert_eq!(l.collect().len(), 2);
        l.enter(Phase::Flight).unwrap();
        assert_eq!(
            l.admit(BUILD, Class::Transient, MIB, None).unwrap_err(),
            Fault::Pressure
        );
        l.relax();
        l.settled().unwrap();
        let r = l.report();
        assert_eq!((r.held, r.launch_resident, r.peak), (0, 0, 16 * MIB));
    }

    #[test]
    fn memory_warning_returns_every_candidate_to_the_original_path() {
        let mut l = flying("G");
        let f = l.feature("solar07.dusk").unwrap();
        let table = l.admit(DIR, Class::Generation, MIB, Some(Gen(1))).unwrap();
        l.arm(f, Gen(1), vec![table]).unwrap();
        let scratch = l.admit(BUILD, Class::Transient, MIB, None).unwrap();
        assert_eq!(l.pressure(), vec![scratch.id()]);
        assert_eq!(l.state(f), State::Failed(Cause::MemoryWarning));
        l.retire(scratch);
        assert_eq!(l.collect().len(), 2);
        l.relax();
        let table = l.admit(DIR, Class::Generation, MIB, Some(Gen(1))).unwrap();
        l.arm(f, Gen(1), vec![table]).unwrap();
        assert_eq!(
            l.report().features,
            vec![("solar07.dusk", State::On(Gen(1)), 1)]
        );
    }

    #[test]
    fn one_origin_per_library_and_one_fallback() {
        let mut l = Ledger::new(limits("G"));
        l.library(0, "A", "r", true).unwrap();
        assert_eq!(
            l.library(0, "A", "r", true),
            Err(Fault::LibraryRetry { id: 0 })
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
        assert_eq!(
            l.library(0, "G", "r", true),
            Err(Fault::LibraryOrigin { id: 0 })
        );
        assert_eq!(l.library(6, "A", "", true), Err(Fault::LibraryId(6)));
        l.publish(Gen(1), &world(1)).unwrap();
        l.enter(Phase::Flight).unwrap();
        assert_eq!(
            l.library(3, "G", "c", true),
            Err(Fault::LibraryLate {
                id: 3,
                phase: Phase::Flight
            })
        );
        let text = l.report().to_string();
        assert!(text.starts_with("Duo219 budget held=0 peak=0"), "{text}");
        assert!(text.ends_with("lib0=Ax1 lib1=Gx1 lib2=Ax2"), "{text}");
    }
}
