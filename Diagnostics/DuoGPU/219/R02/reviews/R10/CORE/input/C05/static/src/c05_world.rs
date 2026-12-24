//! C05 R10 (Duo 219 R02) · world edits, per-part versioned publish and
//! save isolation for dynamic-world fixtures. Unwired prototype: compiled
//! only under cfg(test) when C03 adds the hook; the 219 launch is unchanged.
//!
//! Split of responsibility (reviews/R1/CORE/decision.md):
//! * [`Publisher`] (this file) is the only publisher. It holds *logical*
//!   versions: which parts a change needs, same-generation commit, abort,
//!   inheritance of parts whose dependency domains did not change, and the
//!   list of part versions nothing references any more ([`Retired`]).
//! * C01 `Ledger` owns allocation, tickets, frames and GPU jobs in flight,
//!   and the *physical* release. A [`Retired`] entry is never freed here.
//!
//! * A [`Stream`] is one revision's city triangle stream in BLAS order:
//!   index = primitive id = hit id. `surf` is the per-triangle surface word.
//! * [`World`] applies remove / add / move / relight, undo and redo. Each
//!   step is a new revision with a [`Delta`] of dirty domains, a monotone
//!   old→new primitive remap and a per-object, per-effect impact list.
//!   Remove drops only the owner's triangles, add appends at the tail, move
//!   translates in place (slots and ids unchanged), relight touches no
//!   geometry.
//! * [`SaveGuard`] seals the save folders before a fixture run and proves
//!   they are unchanged afterwards; fixture output outside the evidence
//!   root, or inside a save path, is refused.

#![allow(dead_code)]

use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::path::{Component, Path, PathBuf};

pub const MISS: u32 = u32::MAX;
/// Below this sun elevation (sin, ≈3°) the flat-ground shadow length is not
/// a safe bound: the shadow impact becomes the whole map.
pub const LOW_SUN_SIN: f32 = 0.0523;
/// Soft-shadow / filter margin added around every shadow bound (m).
pub const SOFT: f32 = 8.0;
/// AA city_query(reflection) bound (HIT11: REFL_MAX 1150 m).
pub const GLASS_REACH: f32 = 1150.0;
/// The 218 terrain indirect radius is not recorded; use the reflection
/// bound as a conservative stand-in (unverified, see report).
pub const INDIRECT_REACH: f32 = 1150.0;
pub const WHOLE: [f32; 6] = [
    f32::NEG_INFINITY,
    f32::NEG_INFINITY,
    f32::NEG_INFINITY,
    f32::INFINITY,
    f32::INFINITY,
    f32::INFINITY,
];

// ---------------------------------------------------------------------------
// Shared vocabulary with C01 (api.md §1)

/// Commit serial, monotone. Every `target` takes a new one; an aborted
/// number is never reused.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub struct Gen(pub u64);

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub enum Domain {
    Geom = 0,
    Light = 1,
    Resident = 2,
}

/// Shared version vector: one monotone version per domain.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Hash)]
pub struct Vv {
    pub geom: u64,
    pub light: u64,
    pub resident: u64,
}
impl Vv {
    fn get(&self, d: Domain) -> u64 {
        match d {
            Domain::Geom => self.geom,
            Domain::Light => self.light,
            Domain::Resident => self.resident,
        }
    }
    fn set(&mut self, d: Domain, v: u64) {
        match d {
            Domain::Geom => self.geom = v,
            Domain::Light => self.light = v,
            Domain::Resident => self.resident = v,
        }
    }
}

/// Dirty-domain bits. Anything that cannot be classified is `ALL`.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Default)]
pub struct Delta(pub u8);
impl Delta {
    pub const NONE: Delta = Delta(0);
    pub const GEOM: Delta = Delta(1);
    pub const LIGHT: Delta = Delta(2);
    pub const RESIDENT: Delta = Delta(4);
    pub const ALL: Delta = Delta(7);
    pub fn has(self, d: Domain) -> bool {
        self.0 & (1 << d as u8) != 0
    }
    pub fn union(self, o: Delta) -> Delta {
        Delta((self.0 | o.0) & 7)
    }
    fn domains(self) -> impl Iterator<Item = Domain> {
        [Domain::Geom, Domain::Light, Domain::Resident]
            .into_iter()
            .filter(move |d| self.has(*d))
    }
}

/// Discriminants are the C01 integer mirror index (`Snap.parts[i]`,
/// `Key(8 + i)`); never renumber.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, PartialOrd, Ord)]
#[repr(u8)]
pub enum Part {
    /// Vertex/index buffers and tiles read by main and mirror passes.
    Geometry = 0,
    /// City BLAS + surface table + hit ids (one primitive AS in 218).
    Rt,
    /// Id-indexed material/surface data.
    Material,
    /// Sun shadow caches, ridge tables, 07 direction tables.
    Shadow,
    /// Light list, lighting uniforms, indirect caches.
    Lighting,
    /// G2 per-primitive glass mask (optional).
    GlassMask,
    /// V1 segment table (optional).
    Segments = 6,
}
pub const ALL_PARTS: [Part; 7] = [
    Part::Geometry,
    Part::Rt,
    Part::Material,
    Part::Shadow,
    Part::Lighting,
    Part::GlassMask,
    Part::Segments,
];
impl Part {
    /// Static dependency table. A part rebuilds when any of these domains
    /// is dirty and is inherited otherwise.
    pub fn deps(self) -> Delta {
        match self {
            Part::Geometry | Part::Segments => Delta(Delta::GEOM.0 | Delta::RESIDENT.0),
            Part::Rt | Part::Material | Part::GlassMask => Delta::GEOM,
            Part::Shadow | Part::Lighting => Delta(Delta::GEOM.0 | Delta::LIGHT.0),
        }
    }
}

/// One committed state: per part, the commit that delivered its version.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Snapshot {
    pub gen: Gen,
    pub vv: Vv,
    /// World revision the snapshot was built from (for keep-old reverts).
    pub rev: u64,
    pub parts: Vec<(Part, Gen)>,
}
impl Snapshot {
    /// C01 integer mirror (api.md §1, C01 v2.1): (gen, [geom, light,
    /// resident], parts[Part as usize] with 0 = part absent). Gen 0 is never
    /// issued, so 0 is unambiguous.
    pub fn mirror(&self) -> (u64, [u64; 3], [u64; 8]) {
        let mut parts = [0u64; 8];
        for &(p, g) in &self.parts {
            parts[p as usize] = g.0;
        }
        (
            self.gen.0,
            [self.vv.geom, self.vv.light, self.vv.resident],
            parts,
        )
    }
    pub fn version(&self, p: Part) -> Option<Gen> {
        self.parts.iter().find(|(q, _)| *q == p).map(|(_, g)| *g)
    }
}

/// A part version that neither the committed snapshot nor the build in
/// progress references. Hand to C01 `Ledger::retire`; never free here.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub struct Retired {
    pub part: Part,
    pub gen: Gen,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Stale {
    pub gen: Gen,
    pub building: Option<Gen>,
    pub part: Part,
    pub why: &'static str,
}

/// Part input fingerprint for JC-R2-01 (parallel try, off by default).
/// Two independent 64-bit hashes plus the input byte length: a part is
/// inherited across a dirty domain only when all three match its published
/// value. See [`fp`].
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub struct Fp {
    pub a: u64,
    pub b: u64,
    pub len: u64,
}

/// Fingerprint of a part's real input bytes.
pub fn fp(bytes: &[u8]) -> Fp {
    let a = fnv(FNV0, bytes);
    let mut b = 0x9E37_79B9_7F4A_7C15u64 ^ bytes.len() as u64;
    for c in bytes.chunks(8) {
        let mut w = [0u8; 8];
        w[..c.len()].copy_from_slice(c);
        b = mix(b ^ u64::from_le_bytes(w)).rotate_left(23);
    }
    Fp {
        a,
        b,
        len: bytes.len() as u64,
    }
}

/// Why a build or a probation commit failed (the only keep-old entry).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Fail {
    /// Keep the edit pending; the next `target` rebuilds everything dirty.
    Retry,
    /// The caller returns the world to the published revision.
    Revert,
}

/// A forfeit proposal (C06-R9-01). Making it changes nothing; it is applied
/// only after the ledger accepted the same items in the same exclusive
/// access, and only if this publisher has not changed since.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Handover {
    instance: u64,
    epoch: u64,
    gen: Gen,
    items: Vec<Retired>,
}
impl Handover {
    /// The (part, version) pairs to hand to the ledger's forfeit.
    pub fn items(&self) -> Vec<(u8, u64)> {
        self.items.iter().map(|r| (r.part as u8, r.gen.0)).collect()
    }
    pub fn gen(&self) -> Gen {
        self.gen
    }
}
static NEXT_INSTANCE: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(1);

#[derive(Clone, Debug)]
struct Settling {
    gen: Gen,
    standby: Vec<Retired>,
    prev_lkg: Option<Snapshot>,
}

/// Memory pressure tiers (JC-R2-03). L0 is "none". Never retires a part of
/// the published snapshot.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub enum Pressure {
    /// Give up the probation hot standby (rollback becomes unavailable).
    L1,
    /// L1 and abort the build in progress (edit stays pending).
    L2,
}

/// Result of [`Publisher::fail`]: the snapshot frames must use now, and the
/// world revision to restore (None: keep the world, retry later).
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Fallback {
    pub snapshot: Snapshot,
    pub revert_world_to: Option<u64>,
}

#[derive(Clone, Debug)]
struct Build {
    gen: Gen,
    vv: Vv,
    rev: u64,
    needed: BTreeSet<Part>,
    got: BTreeSet<Part>,
    fps: BTreeMap<Part, Fp>,
}

#[derive(Clone, Debug)]
struct Probation {
    snap: Snapshot,
    /// Versions the probation commit replaced: kept until `confirm`.
    standby: Vec<Retired>,
    /// Versions new in the probation commit: retired if it fails.
    fresh: Vec<Retired>,
    fps_before: BTreeMap<Part, Fp>,
    /// Set when this probation comes from change_parts: rollback restores it.
    required_before: Option<BTreeSet<Part>>,
}

/// The single publisher. Render-thread only (not Sync by contract); C01
/// feeds it nothing but results of builds whose GPU work has completed.
#[derive(Debug)]
pub struct Publisher {
    required: BTreeSet<Part>,
    next_gen: u64,
    counters: Vv,
    /// What frames use: the probation commit or the last confirmed one.
    current: Option<Snapshot>,
    /// Last snapshot confirmed by a completed frame (LKG).
    lkg: Option<Snapshot>,
    lkg_intact: bool,
    probation: Option<Probation>,
    /// Dirty domains not yet published: the union over every superseded or
    /// retried build since the last commit (C06-R2-01).
    pending: Delta,
    building: Option<Build>,
    retired: Vec<Retired>,
    fps: BTreeMap<Part, Fp>,
    fp_inherit: bool,
    /// Probation commit ended by pressure without confirm (no rollback).
    forfeited: Option<Gen>,
    /// No confirmed snapshot exists (a forfeited or first commit failed):
    /// the only way on is a full rebuild (C06-R4-01 failure exit).
    needs_rebuild: bool,
    /// Generations that failed: never confirmable, never a rollback target.
    failed: BTreeSet<Gen>,
    /// Parts of the snapshot quarantined when the rebuild started; retired
    /// once, when the rebuild is confirmed.
    quarantine: Vec<Retired>,
    /// Bumped by every state change; a Handover from an older epoch is void.
    epoch: u64,
    instance: u64,
    /// JC-R9-02 (opt-in): confirm keeps the standby until settle().
    settle_mode: bool,
    settling: Option<Settling>,
}

impl Publisher {
    /// RT off: leave out Rt and GlassMask. Arm A: leave out GlassMask and
    /// Segments. `fp_inherit` turns on the JC-R2-01 parallel try.
    pub fn new(required: &[Part], fp_inherit: bool) -> Result<Self, String> {
        let required: BTreeSet<Part> = required.iter().copied().collect();
        if required.is_empty() {
            return Err("publisher needs at least one part".into());
        }
        if required.contains(&Part::GlassMask) && !required.contains(&Part::Rt) {
            return Err("GlassMask needs Rt (C06-R4-07)".into());
        }
        Ok(Self {
            required,
            next_gen: 1,
            counters: Vv::default(),
            current: None,
            lkg: None,
            lkg_intact: false,
            probation: None,
            pending: Delta::NONE,
            building: None,
            retired: vec![],
            fps: BTreeMap::new(),
            fp_inherit,
            forfeited: None,
            needs_rebuild: false,
            failed: BTreeSet::new(),
            quarantine: vec![],
            epoch: 0,
            instance: NEXT_INSTANCE.fetch_add(1, std::sync::atomic::Ordering::Relaxed),
            settle_mode: false,
            settling: None,
        })
    }
    /// JC-R9-02 parallel try: confirm keeps the standby until settle(g).
    pub fn new_settling(required: &[Part], fp_inherit: bool) -> Result<Self, String> {
        let mut p = Self::new(required, fp_inherit)?;
        p.settle_mode = true;
        Ok(p)
    }
    pub fn required(&self) -> &BTreeSet<Part> {
        &self.required
    }
    fn bump(&mut self) -> Gen {
        let g = Gen(self.next_gen);
        self.next_gen += 1;
        g
    }
    /// A new change made from world revision `rev`. Unknown or empty deltas
    /// count as ALL. An uncommitted build is superseded; its dirty domains
    /// stay pending. Refused while a probation commit awaits confirm/fail.
    pub fn target(&mut self, d: Delta, rev: u64, fps: &[(Part, Fp)]) -> Result<Gen, String> {
        self.epoch += 1;
        if let Some(p) = &self.probation {
            return Err(format!(
                "probation commit {} not confirmed or failed",
                p.snap.gen.0
            ));
        }
        // C06-R4-01: after a pressure forfeit the in-use commit is NOT the
        // last good one. Nothing new may start until a completed frame
        // confirms it, or its failure turns the publisher into a rebuild.
        self.gate()?;
        let d =
            if d.0 == 0 || d.0 & !Delta::ALL.0 != 0 || self.current.is_none() || self.needs_rebuild
            {
                Delta::ALL
            } else {
                d
            };
        if let Some(b) = self.building.take() {
            self.retired
                .extend(b.got.iter().map(|&part| Retired { part, gen: b.gen }));
        }
        self.pending = self.pending.union(d);
        let gen = self.bump();
        let mut vv = self.current.as_ref().map_or(Vv::default(), |s| s.vv);
        for dom in self.pending.domains() {
            let v = self.counters.get(dom) + 1;
            self.counters.set(dom, v);
            vv.set(dom, v);
        }
        let given: BTreeMap<Part, Fp> = fps.iter().copied().collect();
        let cur = self.current.as_ref();
        let pending = self.pending;
        let needed = self
            .required
            .iter()
            .copied()
            .filter(|p| {
                let published = cur.and_then(|s| s.version(*p)).is_some();
                let dirty = p.deps().0 & pending.0 != 0;
                let same = !self.needs_rebuild
                    && self.fp_inherit
                    && given.get(p).is_some_and(|f| self.fps.get(p) == Some(f));
                !published || (dirty && !same)
            })
            .collect();
        self.building = Some(Build {
            gen,
            vv,
            rev,
            needed,
            got: BTreeSet::new(),
            fps: given,
        });
        Ok(gen)
    }
    pub fn needed(&self) -> Vec<Part> {
        self.building
            .as_ref()
            .map_or(vec![], |b| b.needed.difference(&b.got).copied().collect())
    }
    pub fn building(&self) -> Option<(Gen, Vv)> {
        self.building.as_ref().map(|b| (b.gen, b.vv))
    }
    pub fn pending(&self) -> Delta {
        self.pending
    }
    /// Call only after the part's GPU build work has completed (C01 job
    /// ticket). `built` is the version vector the part was built from.
    pub fn deliver(&mut self, g: Gen, p: Part, built: Vv) -> Result<(), Stale> {
        let building = self.building.as_ref().map(|b| b.gen);
        let stale = |why| {
            Err(Stale {
                gen: g,
                building,
                part: p,
                why,
            })
        };
        let Some(b) = self.building.as_mut() else {
            return stale("no build in progress");
        };
        if b.gen != g {
            return stale("not the build in progress (superseded or failed)");
        }
        if !b.needed.contains(&p) {
            return stale("part not needed: inherited or not required");
        }
        if p.deps().domains().any(|d| built.get(d) != b.vv.get(d)) {
            return stale("built from other domain versions");
        }
        if !b.got.insert(p) {
            return stale("part delivered twice");
        }
        Ok(())
    }
    /// Publish when every needed part arrived. The new snapshot enters
    /// probation: replaced versions are held (not retired) until `confirm`.
    /// Inherited versions come only from the published snapshot.
    pub fn commit(&mut self) -> Option<Snapshot> {
        self.epoch += 1;
        let b = self.building.as_ref()?;
        if b.got != b.needed {
            return None;
        }
        let b = self.building.take().expect("checked");
        let old = self.current.clone();
        let mut parts = vec![];
        for &p in &self.required {
            let v = if b.got.contains(&p) {
                b.gen
            } else {
                match old.as_ref().and_then(|s| s.version(p)) {
                    Some(v) => v,
                    // Required set changed under the build (refused by
                    // change_parts; kept as a guard): no commit, no panic.
                    None => {
                        self.building = Some(b);
                        return None;
                    }
                }
            };
            parts.push((p, v));
        }
        let standby = old.as_ref().map_or(vec![], |o| {
            o.parts
                .iter()
                .filter(|pv| !parts.contains(pv))
                .map(|&(part, gen)| Retired { part, gen })
                .collect()
        });
        let fresh = b
            .got
            .iter()
            .map(|&part| Retired { part, gen: b.gen })
            .collect();
        let fps_before = self.fps.clone();
        for p in &b.got {
            match b.fps.get(p) {
                Some(f) => self.fps.insert(*p, *f),
                None => self.fps.remove(p),
            };
        }
        let s = Snapshot {
            gen: b.gen,
            vv: b.vv,
            rev: b.rev,
            parts,
        };
        self.current = Some(s.clone());
        self.probation = Some(Probation {
            snap: s.clone(),
            standby,
            fresh,
            fps_before,
            required_before: None,
        });
        self.pending = Delta::NONE;
        Some(s)
    }
    /// A frame that used the probation snapshot completed without error:
    /// it becomes the LKG and the replaced versions are retired.
    pub fn confirm(&mut self, g: Gen) -> Result<(), String> {
        if self.failed.contains(&g) {
            return Err(format!(
                "confirm {}: this generation failed; a late success cannot confirm it (C06-R5-01)",
                g.0
            ));
        }
        if self.forfeited == Some(g) && self.probation.is_none() {
            // Validate first, then write (C06-R5-03).
            let cur = self
                .current
                .clone()
                .filter(|s| s.gen == g)
                .ok_or(format!("confirm {}: no longer current", g.0))?;
            self.finish_confirm(cur, vec![]);
            return Ok(());
        }
        match self.probation.take() {
            Some(p) if p.snap.gen == g => {
                self.finish_confirm(p.snap, p.standby);
                Ok(())
            }
            other => {
                let at = other.as_ref().map(|p| p.snap.gen);
                self.probation = other;
                Err(format!("confirm {}: probation is {at:?}", g.0))
            }
        }
    }
    /// The only keep-old entry (JC-R2-02). For the build in progress:
    /// discard it (Retry keeps the edit pending, Revert clears it after the
    /// caller restored the world). For the probation commit: re-epoch the
    /// LKG under a new gen and strictly newer vv, zero rebuild; its fresh
    /// parts are retired. Fails when there is nothing intact to return to.
    pub fn fail(&mut self, g: Gen, kind: Fail) -> Result<Fallback, String> {
        self.epoch += 1;
        // JC-R9-02: a frame of the just-confirmed commit failed inside its
        // settle window: return to the previous LKG (new epoch, zero rebuild).
        if self.settling.as_ref().is_some_and(|st| st.gen == g) {
            let st = self.settling.take().expect("checked");
            self.failed.insert(g);
            let Some(prev) = st.prev_lkg else {
                self.enter_rebuild(g);
                return Err(format!(
                    "commit {g:?} failed while settling with no previous LKG: rebuild"
                ));
            };
            let failed_snap = self.current.clone();
            let gen = self.bump();
            let mut vv = Vv::default();
            for dom in Delta::ALL.domains() {
                let v = self.counters.get(dom) + 1;
                self.counters.set(dom, v);
                vv.set(dom, v);
            }
            if let Some(fs) = failed_snap {
                for &(part, pg) in &fs.parts {
                    if !prev.parts.contains(&(part, pg)) {
                        self.retired.push(Retired { part, gen: pg });
                    }
                }
            }
            let snap = Snapshot {
                gen,
                vv,
                rev: prev.rev,
                parts: prev.parts.clone(),
            };
            self.current = Some(snap.clone());
            self.lkg = Some(snap.clone());
            self.lkg_intact = true;
            let _ = kind;
            return Ok(Fallback {
                snapshot: snap,
                revert_world_to: Some(prev.rev),
            });
        }
        if self.forfeited == Some(g) && self.probation.is_none() {
            // The unconfirmed commit failed and there is no last good one.
            self.enter_rebuild(g);
            return Err(format!("forfeited commit {} failed: no confirmed snapshot; stop frames, target() rebuilds every part", g.0));
        }
        if self.building.as_ref().is_some_and(|b| b.gen == g) && self.needs_rebuild {
            // A rebuild build failed: still no snapshot to show (C06-R5-02).
            let b = self.building.take().expect("checked");
            self.retired
                .extend(b.got.iter().map(|&part| Retired { part, gen: b.gen }));
            self.failed.insert(g);
            return Err(format!(
                "rebuild {} failed: keep frames stopped, target() again",
                g.0
            ));
        }
        if self.building.as_ref().is_some_and(|b| b.gen == g) {
            let b = self.building.take().expect("checked");
            self.retired
                .extend(b.got.iter().map(|&part| Retired { part, gen: b.gen }));
            let snapshot = self
                .current
                .clone()
                .ok_or("build failed before anything was published")?;
            let revert_world_to = match kind {
                Fail::Retry => None,
                Fail::Revert => {
                    self.pending = Delta::NONE;
                    Some(snapshot.rev)
                }
            };
            return Ok(Fallback {
                snapshot,
                revert_world_to,
            });
        }
        if self.probation.as_ref().is_some_and(|p| p.snap.gen == g) && kind == Fail::Retry {
            return Err(format!(
                "probation {} failed: only Fail::Revert applies (C06-R3-07)",
                g.0
            ));
        }
        if self.probation.as_ref().is_some_and(|p| p.snap.gen == g) {
            let lkg = match (&self.lkg, self.lkg_intact) {
                (Some(l), true) => l.clone(),
                _ => {
                    // First commit (or LKG lost): no good snapshot to return to.
                    // C06-R7-02: no early retire here. The ledger still sees
                    // this generation; its parts (fresh included) go to the
                    // quarantine and are handed over once, on the rebuild's
                    // confirm.
                    let p = self.probation.take().expect("checked");
                    if let Some(r) = p.required_before {
                        self.required = r;
                    }
                    self.enter_rebuild(g);
                    return Err(format!("probation {} failed with no intact LKG: stop frames, target() rebuilds every part", g.0));
                }
            };
            let p = self.probation.take().expect("checked");
            self.failed.insert(g);
            self.retired.extend(p.fresh);
            self.fps = p.fps_before;
            if let Some(r) = p.required_before {
                self.required = r;
            }
            let gen = self.bump();
            let mut vv = Vv::default();
            for dom in Delta::ALL.domains() {
                let v = self.counters.get(dom) + 1;
                self.counters.set(dom, v);
                vv.set(dom, v);
            }
            let s = Snapshot {
                gen,
                vv,
                rev: lkg.rev,
                parts: lkg.parts.clone(),
            };
            self.current = Some(s.clone());
            self.lkg = Some(s.clone());
            self.pending = Delta::NONE;
            return Ok(Fallback {
                snapshot: s,
                revert_world_to: Some(lkg.rev),
            });
        }
        // JC-R6-03 failure exit: a frame on the CONFIRMED in-use commit
        // failed (C01 Sticky) and a core-resource fault cannot be excluded.
        // Stop frames, quarantine it, drop rollback eligibility, cancel any
        // build that depends on it, rebuild every part.
        if self.probation.is_none()
            && self.forfeited.is_none()
            && self.lkg.as_ref().is_some_and(|l| l.gen == g)
            && self.current.as_ref().is_some_and(|c| c.gen == g)
        {
            if let Some(b) = self.building.take() {
                self.retired
                    .extend(b.got.iter().map(|&part| Retired { part, gen: b.gen }));
            }
            self.enter_rebuild(g);
            return Err(format!(
                "confirmed commit {} failed: frames stopped, target() rebuilds every part",
                g.0
            ));
        }
        Err(format!(
            "fail {}: neither the build nor the probation commit",
            g.0
        ))
    }
    /// Name used in C01 R3 api: fail the probation commit (always Revert).
    pub fn rollback_to_lkg(&mut self) -> Result<Fallback, String> {
        let g = self.in_probation().ok_or("no probation commit")?;
        self.fail(g, Fail::Revert)
    }
    /// C06-R9-01, step 1: propose giving up the standby. Changes nothing.
    pub fn propose_forfeit(&self) -> Option<Handover> {
        if let Some(p) = &self.probation {
            return Some(Handover {
                instance: self.instance,
                epoch: self.epoch,
                gen: p.snap.gen,
                items: p.standby.clone(),
            });
        }
        self.settling.as_ref().map(|st| Handover {
            instance: self.instance,
            epoch: self.epoch,
            gen: st.gen,
            items: st.standby.clone(),
        })
    }
    /// Step 3, only after the ledger accepted `h.items()` in the same
    /// exclusive access. A proposal from another publisher or an older
    /// epoch is refused and changes nothing.
    pub fn apply_forfeit(&mut self, h: Handover) -> Result<(), String> {
        if h.instance != self.instance || h.epoch != self.epoch {
            return Err(format!("handover for gen {} is stale or foreign", h.gen.0));
        }
        if self.probation.as_ref().is_some_and(|p| p.snap.gen == h.gen) {
            let p = self.probation.take().expect("checked");
            self.retired.extend(p.standby);
            self.forfeited = Some(p.snap.gen);
            self.lkg = None;
            self.lkg_intact = false;
        } else if self.settling.as_ref().is_some_and(|st| st.gen == h.gen) {
            let st = self.settling.take().expect("checked");
            self.retired.extend(st.standby);
        } else {
            return Err(format!("handover for gen {}: nothing to give up", h.gen.0));
        }
        self.epoch += 1;
        Ok(())
    }
    /// L2: cancel the build in progress; probation and standby untouched.
    pub fn cancel_build(&mut self) -> Vec<Retired> {
        let mut out = vec![];
        if let Some(b) = self.building.take() {
            out.extend(b.got.iter().map(|&part| Retired { part, gen: b.gen }));
            self.retired.extend(out.iter().copied());
            self.epoch += 1;
        }
        out
    }
    /// JC-R9-02: every frame of `g` up to the confirm-time watermark ended
    /// without error (ledger signal): hand the standby over.
    pub fn settle(&mut self, g: Gen) -> Result<(), String> {
        match self.settling.take() {
            Some(st) if st.gen == g => {
                self.retired.extend(st.standby);
                self.epoch += 1;
                Ok(())
            }
            other => {
                self.settling = other;
                Err(format!("settle {}: not settling", g.0))
            }
        }
    }
    /// Atomic removal with dependency closure (Rt takes GlassMask along).
    /// Works before the first commit. With a published snapshot: one new
    /// gen, same vv, the build in progress is superseded (edit stays
    /// pending). Refused during probation.
    pub fn drop_parts(&mut self, parts: &[Part]) -> Result<Option<Snapshot>, String> {
        self.change_parts(parts, &[])
    }
    /// The only part-group change (C06-R3-03). Refused while a build or a
    /// probation commit exists (queue it after commit/confirm). Dropping Rt
    /// takes GlassMask along; enabling GlassMask needs Rt. With a published
    /// snapshot, dropped versions are retired and one new gen (same vv) is
    /// published; enabled parts are built by the next target.
    pub fn change_parts(
        &mut self,
        drop: &[Part],
        enable: &[Part],
    ) -> Result<Option<Snapshot>, String> {
        self.epoch += 1;
        if self.building.is_some() || self.needs_rebuild {
            return Err(
                "part change during a build or a rebuild: retry after commit/confirm".into(),
            );
        }
        self.gate()?;
        let mut set: BTreeSet<Part> = drop.iter().copied().collect();
        if set.contains(&Part::Rt) {
            set.insert(Part::GlassMask);
        }
        set.retain(|p| self.required.contains(p));
        let add: BTreeSet<Part> = enable
            .iter()
            .copied()
            .filter(|p| !self.required.contains(p))
            .collect();
        if set.is_empty() && add.is_empty() {
            return Err("nothing to change".into());
        }
        if set.iter().any(|p| add.contains(p)) {
            return Err("a part both dropped and enabled".into());
        }
        let mut after: BTreeSet<Part> = self.required.difference(&set).copied().collect();
        after.extend(add.iter().copied());
        if after.is_empty() {
            return Err("every part dropped".into());
        }
        if after.contains(&Part::GlassMask) && !after.contains(&Part::Rt) {
            return Err("GlassMask needs Rt".into());
        }
        let required_before = self.required.clone();
        let fps_before = self.fps.clone();
        self.required = after;
        for p in &set {
            self.fps.remove(p);
        }
        if set.is_empty() {
            return Ok(None);
        }
        let Some(s) = self.current.clone() else {
            return Ok(None);
        };
        // Published like a commit (C06-R3-03): the dropped versions stay
        // live as standby until a frame confirms the new snapshot, so C01's
        // last-good protection moves with it; a failed frame rolls back to
        // the old snapshot and the old part set.
        let gen = self.bump();
        let mut keep = vec![];
        let mut standby = vec![];
        for (p, v) in s.parts {
            if set.contains(&p) {
                standby.push(Retired { part: p, gen: v });
            } else {
                keep.push((p, v));
            }
        }
        let n = Snapshot {
            gen,
            vv: s.vv,
            rev: s.rev,
            parts: keep,
        };
        self.current = Some(n.clone());
        self.probation = Some(Probation {
            snap: n.clone(),
            standby,
            fresh: vec![],
            fps_before,
            required_before: Some(required_before),
        });
        Ok(Some(n))
    }
    /// Require parts again (RT back on). They are built by the next target.
    pub fn enable_parts(&mut self, parts: &[Part]) -> Result<(), String> {
        self.change_parts(&[], parts).map(|_| ())
    }
    /// The published snapshot. Freeze one copy per frame.
    pub fn snapshot(&self) -> Option<&Snapshot> {
        self.current.as_ref()
    }
    pub fn lkg(&self) -> Option<&Snapshot> {
        self.lkg.as_ref().filter(|_| self.lkg_intact)
    }
    /// The single confirm finalizer (C06-R6-05, JC-R6-03): both the
    /// probation path and the pressure-forfeited path end here. Standby and
    /// quarantined versions not used by `snap` are handed over exactly once,
    /// then the rebuild flag is cleared.
    fn finish_confirm(&mut self, snap: Snapshot, standby: Vec<Retired>) {
        self.epoch += 1;
        let mut out: Vec<Retired> = standby;
        out.extend(std::mem::take(&mut self.quarantine));
        out.retain(|r| !snap.parts.contains(&(r.part, r.gen)));
        if self.settle_mode {
            let prev = self.lkg.clone().filter(|_| self.lkg_intact);
            self.settling = Some(Settling {
                gen: snap.gen,
                standby: out,
                prev_lkg: prev,
            });
            out = vec![];
        }
        for r in out {
            if !self.retired.contains(&r) {
                self.retired.push(r);
            }
        }
        self.forfeited = None;
        self.lkg = Some(snap);
        self.lkg_intact = true;
        self.needs_rebuild = false;
    }
    /// C06-R5-02: quarantine the failed in-use snapshot (frames stop:
    /// snapshot() is None), drop every fingerprint, and remember the failed
    /// generation so a late success cannot confirm it.
    fn enter_rebuild(&mut self, failed: Gen) {
        self.failed.insert(failed);
        self.needs_rebuild = true;
        self.forfeited = None;
        self.lkg = None;
        self.lkg_intact = false;
        self.fps.clear();
        if let Some(s) = self.current.take() {
            for &(part, gen) in &s.parts {
                let r = Retired { part, gen };
                if !self.retired.contains(&r) && !self.quarantine.contains(&r) {
                    self.quarantine.push(r);
                }
            }
        }
    }
    /// Holder roots (JC-R8-02): every version this publisher still needs, with
    /// the reason. A version handed to take_retired() must never be a root.
    pub fn roots_of(p: &Publisher) -> Vec<(Part, Gen, &'static str)> {
        let mut v = vec![];
        if let Some(s) = &p.current {
            v.extend(s.parts.iter().map(|&(q, g)| (q, g, "current")));
        }
        if let Some(s) = p.lkg.as_ref().filter(|_| p.lkg_intact) {
            v.extend(s.parts.iter().map(|&(q, g)| (q, g, "lkg")));
        }
        if let Some(pr) = &p.probation {
            v.extend(pr.standby.iter().map(|r| (r.part, r.gen, "standby")));
        }
        if let Some(b) = &p.building {
            v.extend(b.got.iter().map(|&q| (q, b.gen, "building")));
        }
        v.extend(p.quarantine.iter().map(|r| (r.part, r.gen, "quarantine")));
        if let Some(st) = &p.settling {
            v.extend(st.standby.iter().map(|r| (r.part, r.gen, "settling")));
        }
        v
    }

    /// One gate for target() and change_parts() (C06-R5-03).
    fn gate(&self) -> Result<(), String> {
        if let Some(p) = &self.probation {
            return Err(format!(
                "probation commit {} not confirmed or failed",
                p.snap.gen.0
            ));
        }
        if let Some(g) = self.forfeited {
            return Err(format!("forfeited commit {} awaits confirm or fail", g.0));
        }
        if let Some(st) = &self.settling {
            return Err(format!(
                "commit {} still settling (frames up to the watermark)",
                st.gen.0
            ));
        }
        Ok(())
    }
    pub fn needs_rebuild(&self) -> bool {
        self.needs_rebuild
    }
    pub fn forfeited(&self) -> Option<Gen> {
        self.forfeited
    }
    pub fn in_probation(&self) -> Option<Gen> {
        self.probation.as_ref().map(|p| p.snap.gen)
    }
    #[must_use = "hand every entry to Ledger::retire; nothing is freed here"]
    pub fn take_retired(&mut self) -> Vec<Retired> {
        std::mem::take(&mut self.retired)
    }
}

/// Role-level closure (JC-R8-01): `roles` lists, per part, every physical
/// resource role the frame must bind (e.g. Rt: "blas", "hits"); `used` is
/// what the ticket actually bound, (ticket, part, role, version). Each
/// required role must be bound once at the snapshot version; a part whose
/// role is missing, doubled, foreign or stale is refused even if another role
/// of the same part was bound.
pub fn check_frame_roles(
    s: &Snapshot,
    ticket: u64,
    used: &[(u64, Part, &str, Gen)],
    roles: &[(Part, &[&str])],
    rt_on: bool,
) -> Result<(), String> {
    let per_part: Vec<(u64, Part, Gen)> = {
        let mut v: Vec<(u64, Part, Gen)> = used.iter().map(|&(t, p, _, g)| (t, p, g)).collect();
        v.sort();
        v.dedup();
        v
    };
    check_frame(s, ticket, &per_part, rt_on)?;
    let mut seen: BTreeSet<(Part, &str)> = BTreeSet::new();
    for &(_, p, role, _) in used {
        if !seen.insert((p, role)) {
            return Err(format!(
                "frame of gen {}: {p:?}/{role} bound twice",
                s.gen.0
            ));
        }
        if !roles.iter().any(|(q, rs)| *q == p && rs.contains(&role)) {
            return Err(format!(
                "frame of gen {}: {p:?}/{role} is not a declared role",
                s.gen.0
            ));
        }
    }
    for (p, rs) in roles {
        if !rt_on && matches!(p, Part::Rt | Part::GlassMask) || s.version(*p).is_none() {
            continue;
        }
        if let Some(r) = rs.iter().find(|r| !seen.contains(&(*p, **r))) {
            return Err(format!(
                "frame of gen {}: {p:?}/{r} required but not bound",
                s.gen.0
            ));
        }
    }
    Ok(())
}

/// Same-frame binding closure (C06-R7-03). `used` lists what ONE ticket
/// actually bound, as (ticket, part, version). The required set comes from
/// the snapshot and the RT switch: with RT off, Rt and GlassMask must both be
/// unbound; every other part must be bound once at its snapshot version.
/// Empty frames, missing core geometry, GlassMask without Rt, foreign or
/// mixed tickets are refused.
pub fn check_frame(
    s: &Snapshot,
    ticket: u64,
    used: &[(u64, Part, Gen)],
    rt_on: bool,
) -> Result<(), String> {
    if used.is_empty() {
        return Err(format!("frame of gen {}: nothing bound", s.gen.0));
    }
    if let Some(&(t, p, _)) = used.iter().find(|u| u.0 != ticket) {
        return Err(format!(
            "frame of gen {}: {p:?} bound by ticket {t}, not {ticket}",
            s.gen.0
        ));
    }
    let rt_parts = [Part::Rt, Part::GlassMask];
    let mut need: BTreeSet<Part> = s.parts.iter().map(|(p, _)| *p).collect();
    if !rt_on {
        for p in rt_parts {
            need.remove(&p);
        }
    }
    let mut seen = BTreeSet::new();
    for &(_, p, g) in used {
        if !rt_on && rt_parts.contains(&p) {
            return Err(format!("frame of gen {}: RT off but {p:?} bound", s.gen.0));
        }
        match s.version(p) {
            Some(v) if v == g => {
                if !seen.insert(p) {
                    return Err(format!("frame of gen {}: {p:?} bound twice", s.gen.0));
                }
            }
            Some(v) => {
                return Err(format!(
                    "frame of gen {}: {p:?} used {} not {}",
                    s.gen.0, g.0, v.0
                ))
            }
            None => return Err(format!("frame of gen {}: {p:?} not in snapshot", s.gen.0)),
        }
    }
    match need.iter().find(|p| !seen.contains(p)) {
        Some(p) => Err(format!(
            "frame of gen {}: {p:?} required but not bound",
            s.gen.0
        )),
        None => Ok(()),
    }
}

// ---------------------------------------------------------------------------
// Stream, edits and impacts

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Tri {
    pub p: [[f32; 3]; 3],
    pub surf: [u32; 4],
    /// Building id; 0 = not an editable building.
    pub owner: u32,
    pub detail: u8,
    /// Stable triangle identity across revisions (source record·2+sub for
    /// source faces, a fresh id for added copies).
    pub key: u64,
}

#[derive(Clone, Debug)]
pub struct Stream {
    /// World revision (edit serial), not a publisher gen.
    pub rev: u64,
    pub tris: Vec<Tri>,
    /// Unit vector towards the sun; y = sin(elevation).
    pub sun: [f32; 3],
    /// Version of the local light set (lamps, fires, flashes).
    pub lights: u64,
    /// Lowest receiver height that a shadow may fall on (terrain, water).
    /// The caller fills it from terrain; the fixture uses 0 (sea level).
    pub terrain_floor: f32,
    /// Residency version (streamed pages) the stream was built with.
    pub resident: u64,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Edit {
    Remove {
        id: u32,
    },
    Add {
        id: u32,
        src: u32,
        offset: [f32; 3],
    },
    Move {
        id: u32,
        offset: [f32; 3],
    },
    Relight {
        sun: [f32; 3],
        lights_changed: bool,
    },
    /// Shared material change: every triangle (any owner) whose surface
    /// word equals `from` gets colour `to`; the material id `from[3]` is
    /// kept. A class change (glass, cut-out) is a remove + add instead.
    Paint {
        from: [u32; 4],
        to: [u32; 3],
    },
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, PartialOrd, Ord)]
pub enum Effect {
    Main,
    Mirror,
    Shadow,
    Rt,
    Glass,
    Indirect,
    Material,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Impact {
    pub effect: Effect,
    pub owner: u32,
    pub bounds: [f32; 6],
    pub reason: &'static str,
}

#[derive(Clone, Debug)]
pub struct Revision {
    pub base: u64,
    pub next: Stream,
    /// Old primitive id → new primitive id, MISS when removed. Monotone
    /// over surviving ids (checked).
    pub remap: Vec<u32>,
    pub impact: Vec<Impact>,
    /// Dirty domains for `Publisher::target`.
    pub delta: Delta,
}

fn finite3(v: [f32; 3]) -> bool {
    v.iter().all(|x| x.is_finite())
}
fn add3(a: [f32; 3], b: [f32; 3]) -> [f32; 3] {
    [a[0] + b[0], a[1] + b[1], a[2] + b[2]]
}
fn union(a: [f32; 6], b: [f32; 6]) -> [f32; 6] {
    [
        a[0].min(b[0]),
        a[1].min(b[1]),
        a[2].min(b[2]),
        a[3].max(b[3]),
        a[4].max(b[4]),
        a[5].max(b[5]),
    ]
}
fn grow_xz(b: [f32; 6], r: f32) -> [f32; 6] {
    [
        b[0] - r,
        f32::NEG_INFINITY,
        b[2] - r,
        b[3] + r,
        f32::INFINITY,
        b[5] + r,
    ]
}
fn mix(mut z: u64) -> u64 {
    z = (z ^ (z >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
    z ^ (z >> 31)
}
const FNV0: u64 = 0xcbf2_9ce4_8422_2325;
fn fnv(mut h: u64, bytes: &[u8]) -> u64 {
    for &b in bytes {
        h = (h ^ u64::from(b)).wrapping_mul(0x0100_0000_01b3);
    }
    h
}
fn tri_hash(t: &Tri) -> u64 {
    let mut h = FNV0;
    for x in t.p.iter().flatten() {
        h = fnv(h, &x.to_bits().to_le_bytes());
    }
    for x in &t.surf {
        h = fnv(h, &x.to_le_bytes());
    }
    h
}

impl Stream {
    pub fn bounds_of(&self, owner: u32) -> Option<[f32; 6]> {
        let mut b: Option<[f32; 6]> = None;
        for t in self.tris.iter().filter(|t| t.owner == owner) {
            for v in &t.p {
                let q = [v[0], v[1], v[2], v[0], v[1], v[2]];
                b = Some(b.map_or(q, |b| union(b, q)));
            }
        }
        b
    }
    fn floor(&self) -> f32 {
        self.tris
            .iter()
            .flat_map(|t| t.p.iter().map(|v| v[1]))
            .fold(self.terrain_floor, f32::min)
    }
    pub fn owners(&self) -> BTreeSet<u32> {
        self.tris
            .iter()
            .map(|t| t.owner)
            .filter(|&o| o != 0)
            .collect()
    }
    /// Ordered digest of one owner's triangles (geometry + surface bits).
    pub fn owner_digest(&self, owner: u32) -> u64 {
        self.tris
            .iter()
            .filter(|t| t.owner == owner)
            .fold(0x4f57_4e52, |h, t| mix(h ^ tri_hash(t)))
    }
    /// Real input bytes of one part, fingerprinted (JC-R2-01).
    pub fn part_fp(&self, part: Part) -> Fp {
        // C06-R3-07: every part hashes the full triangle content (positions,
        // surface words, owner, detail, order); normals and bounds are
        // derived from positions, so they are covered. Domain extras are
        // added where they are real inputs. Inheritance under the parallel
        // try is therefore only possible when the triangles are unchanged
        // and the part's extras are unchanged.
        let mut b: Vec<u8> = Vec::with_capacity(self.tris.len() * 52 + 64);
        for t in &self.tris {
            t.p.iter()
                .flatten()
                .for_each(|x| b.extend(x.to_bits().to_le_bytes()));
            t.surf.iter().for_each(|x| b.extend(x.to_le_bytes()));
            b.extend(t.owner.to_le_bytes());
            b.push(t.detail);
        }
        let sun = |b: &mut Vec<u8>| {
            self.sun
                .iter()
                .for_each(|x| b.extend(x.to_bits().to_le_bytes()))
        };
        match part {
            Part::Geometry | Part::Segments => b.extend(self.resident.to_le_bytes()),
            Part::Shadow => {
                sun(&mut b);
                b.extend(self.terrain_floor.to_bits().to_le_bytes());
            }
            Part::Lighting => {
                sun(&mut b);
                b.extend(self.lights.to_le_bytes());
                b.extend(self.terrain_floor.to_bits().to_le_bytes());
            }
            Part::Rt | Part::Material | Part::GlassMask => {}
        }
        b.push(part as u8);
        fp(&b)
    }
    pub fn part_fps(&self, parts: &BTreeSet<Part>) -> Vec<(Part, Fp)> {
        parts.iter().map(|&p| (p, self.part_fp(p))).collect()
    }
    /// (ordered, multiset) digests over position and surface bits.
    pub fn hit_digest(&self) -> (u64, u64) {
        let mut ordered = 0x4335_3035u64;
        let mut multiset = 0u64;
        for t in &self.tris {
            let k = tri_hash(t);
            ordered = mix(ordered ^ k);
            multiset = multiset.wrapping_add(mix(k ^ 0x9E37_79B9_7F4A_7C15));
        }
        (ordered, multiset)
    }
    /// Multiset of surface words of one owner (0 = everything).
    pub fn material_digest(&self, owner: u32) -> u64 {
        self.tris
            .iter()
            .filter(|t| owner == 0 || t.owner == owner)
            .fold(0u64, |h, t| {
                let s = t
                    .surf
                    .iter()
                    .fold(0x5355_5246, |h, x| fnv(h, &x.to_le_bytes()));
                h.wrapping_add(mix(s))
            })
    }
}

/// Monotone old→new primitive map by stable key. Err if any surviving
/// triangle changed relative order or a key is duplicated.
pub fn remap(old: &Stream, new: &Stream) -> Result<Vec<u32>, String> {
    let mut at = HashMap::with_capacity(new.tris.len());
    for (i, t) in new.tris.iter().enumerate() {
        if at.insert(t.key, i as u32).is_some() {
            return Err(format!(
                "duplicate triangle key {:#x} in rev {}",
                t.key, new.rev
            ));
        }
    }
    let mut last: Option<u32> = None;
    let mut out = Vec::with_capacity(old.tris.len());
    for t in &old.tris {
        let j = at.get(&t.key).copied().unwrap_or(MISS);
        if j != MISS {
            if last.is_some_and(|l| j <= l) {
                return Err(format!(
                    "order broken at key {:#x}: {j} after {last:?}",
                    t.key
                ));
            }
            last = Some(j);
        }
        out.push(j);
    }
    Ok(out)
}

/// Horizontal shadow reach of height `h`. None = no safe flat bound (near
/// horizon): whole map. Some(0) = sun below horizon.
/// Unit vector without overflow: scale by the largest component first.
pub fn unit(v: [f32; 3]) -> Option<[f32; 3]> {
    let m = v.iter().fold(0f32, |m, x| m.max(x.abs()));
    if !(m > 0.0) || !m.is_finite() {
        return None;
    }
    let s = v.map(|x| x / m);
    let len = (s[0] * s[0] + s[1] * s[1] + s[2] * s[2]).sqrt();
    Some(s.map(|x| x / len))
}

pub fn shadow_reach(h: f32, sun: [f32; 3]) -> Option<f32> {
    let Some(u) = unit(sun) else { return None };
    if !h.is_finite() {
        return None;
    }
    let (sun, len) = (u, 1.0f32);
    let s = sun[1] / len;
    if s <= 0.0 {
        return Some(0.0);
    }
    if s < LOW_SUN_SIN {
        return None;
    }
    let c = (1.0 - s * s).max(0.0).sqrt();
    Some(h.max(0.0) * c / s)
}

/// Footprint extruded away from the sun down to `floor`, plus SOFT.
fn shadow_bounds(b: [f32; 6], floor: f32, sun: [f32; 3]) -> Option<[f32; 6]> {
    let reach = shadow_reach(b[4] - floor, sun)?;
    let hl = (sun[0] * sun[0] + sun[2] * sun[2]).sqrt();
    let (dx, dz) = if hl > 0.0 && reach > 0.0 {
        (-sun[0] / hl * reach, -sun[2] / hl * reach)
    } else {
        (0.0, 0.0)
    };
    Some([
        b[0] + dx.min(0.0) - SOFT,
        floor - SOFT,
        b[2] + dz.min(0.0) - SOFT,
        b[3] + dx.max(0.0) + SOFT,
        b[4] + SOFT,
        b[5] + dz.max(0.0) + SOFT,
    ])
}

fn geometry_impacts(s: &Stream, owner: u32, region: [f32; 6], out: &mut Vec<Impact>) {
    let floor = s.floor().min(region[1]);
    let mut push = |effect, bounds, reason| {
        out.push(Impact {
            effect,
            owner,
            bounds,
            reason,
        })
    };
    push(
        Effect::Main,
        region,
        "old, new and swept footprint; newly exposed background behind it",
    );
    push(
        Effect::Rt,
        WHOLE,
        "218 city RT is one primitive AS over the whole stream: rebuild BLAS, surface table and ids together",
    );
    push(
        Effect::Material,
        WHOLE,
        "surface table is indexed by primitive id: reindex by remap in the same commit",
    );
    match s.sun[1] > 0.0 {
        true => match shadow_bounds(region, floor, s.sun) {
            Some(b) => push(
                Effect::Shadow,
                b,
                "h/tan(a) to the lowest terrain floor, away from the sun, plus soft margin",
            ),
            None => push(
                Effect::Shadow,
                WHOLE,
                "sun near horizon: no safe flat bound, whole map",
            ),
        },
        false => push(
            Effect::Shadow,
            WHOLE,
            "sun below horizon; local lights unbounded here: whole map",
        ),
    }
    push(
        Effect::Mirror,
        WHOLE,
        "planar mirror sees off-screen buildings: per-frame pass reads this snapshot, no pixel reuse",
    );
    push(
        Effect::Glass,
        grow_xz(region, GLASS_REACH + SOFT),
        "reflection rays reach 1150 m",
    );
    push(
        Effect::Indirect,
        grow_xz(region, INDIRECT_REACH + SOFT),
        "sky visibility and bounce change; radius unverified, conservative",
    );
}

fn light_impacts(out: &mut Vec<Impact>, why: &'static str) {
    for effect in [
        Effect::Main,
        Effect::Shadow,
        Effect::Mirror,
        Effect::Glass,
        Effect::Indirect,
    ] {
        out.push(Impact {
            effect,
            owner: 0,
            bounds: WHOLE,
            reason: why,
        });
    }
}

fn paint_impacts(owner: u32, b: [f32; 6], out: &mut Vec<Impact>) {
    let mut push = |effect, bounds, reason| {
        out.push(Impact {
            effect,
            owner,
            bounds,
            reason,
        })
    };
    push(
        Effect::Main,
        b,
        "shared material colour changed on this owner",
    );
    push(
        Effect::Material,
        WHOLE,
        "surface words reindexed in the same commit",
    );
    push(
        Effect::Rt,
        WHOLE,
        "220 Trace builds the surface table with the BLAS",
    );
    push(Effect::Mirror, WHOLE, "mirror shows the new colour");
    push(
        Effect::Glass,
        grow_xz(b, GLASS_REACH + SOFT),
        "reflections of this owner reach 1150 m",
    );
    push(
        Effect::Indirect,
        grow_xz(b, INDIRECT_REACH + SOFT),
        "albedo bounce; radius unverified",
    );
}

/// Owners whose triangles differ between two streams (content, not boxes).
fn changed_owners(a: &Stream, b: &Stream) -> Vec<u32> {
    let all: BTreeSet<u32> = a.owners().union(&b.owners()).copied().collect();
    all.into_iter()
        .filter(|&o| a.owner_digest(o) != b.owner_digest(o))
        .collect()
}

/// Impacts and delta between any two streams (undo, redo).
fn diff(from: &Stream, to: &Stream) -> (Vec<Impact>, Delta) {
    let mut impact = vec![];
    let mut delta = Delta::NONE;
    let owners = changed_owners(from, to);
    let moved_static = from
        .tris
        .iter()
        .filter(|t| t.owner == 0)
        .ne(to.tris.iter().filter(|t| t.owner == 0));
    for &o in &owners {
        let r = match (from.bounds_of(o), to.bounds_of(o)) {
            (Some(a), Some(b)) => union(a, b),
            (Some(a), None) | (None, Some(a)) => a,
            (None, None) => continue,
        };
        geometry_impacts(from, o, r, &mut impact);
    }
    if moved_static {
        // C06-R5-06: static (owner 0) receivers changed too, e.g. a shared
        // paint undone. Bound them by the changed triangles, old and new.
        let mut b: Option<[f32; 6]> = None;
        let a: Vec<&Tri> = from.tris.iter().filter(|t| t.owner == 0).collect();
        let c: Vec<&Tri> = to.tris.iter().filter(|t| t.owner == 0).collect();
        if a.len() == c.len() {
            for (x, y) in a.iter().zip(&c) {
                if x != y {
                    for v in x.p.iter().chain(y.p.iter()) {
                        let q = [v[0], v[1], v[2], v[0], v[1], v[2]];
                        b = Some(b.map_or(q, |b| union(b, q)));
                    }
                }
            }
        }
        geometry_impacts(from, 0, b.unwrap_or(WHOLE), &mut impact);
    }
    if !owners.is_empty() || moved_static || from.hit_digest() != to.hit_digest() {
        delta = delta.union(Delta::GEOM);
        if owners.is_empty() && !moved_static {
            // Order changed: no owner to bound it.
            geometry_impacts(from, 0, WHOLE, &mut impact);
        }
    }
    if from.sun != to.sun || from.lights != to.lights {
        delta = delta.union(Delta::LIGHT);
        light_impacts(&mut impact, "undo/redo relight");
    }
    if from.resident != to.resident {
        delta = delta.union(Delta::RESIDENT);
    }
    if from.terrain_floor.to_bits() != to.terrain_floor.to_bits() {
        // Terrain changes geometry and shadow receivers: unclassified, ALL.
        delta = Delta::ALL;
        geometry_impacts(from, 0, WHOLE, &mut impact);
        light_impacts(&mut impact, "terrain floor changed");
    }
    (impact, delta)
}

#[derive(Clone, Debug)]
pub struct World {
    pub cur: Stream,
    past: Vec<Stream>,
    future: Vec<Stream>,
    published: Option<(Stream, Vec<Stream>, Vec<Stream>)>,
    /// Revisions pinned at commit time with their history position (C06-R5-05).
    pinned: BTreeMap<u64, (Stream, Vec<Stream>, Vec<Stream>)>,
    next_rev: u64,
    next_key: u64,
}

impl World {
    pub fn new(mut s: Stream) -> Self {
        s.rev = s.rev.max(1);
        let next_rev = s.rev + 1;
        Self {
            cur: s,
            past: vec![],
            future: vec![],
            published: None,
            pinned: BTreeMap::new(),
            next_rev,
            next_key: 1 << 63,
        }
    }
    pub fn edit(&mut self, e: Edit) -> Result<Revision, String> {
        let s = &self.cur;
        let mut next = s.clone();
        let mut impact = vec![];
        let mut next_key = self.next_key;
        let delta = match e {
            Edit::Remove { id } => {
                let b = s
                    .bounds_of(id)
                    .filter(|_| id != 0)
                    .ok_or(format!("remove: building {id} absent"))?;
                next.tris.retain(|t| t.owner != id);
                geometry_impacts(s, id, b, &mut impact);
                Delta::GEOM
            }
            Edit::Add { id, src, offset } => {
                if id == 0 || s.bounds_of(id).is_some() || !finite3(offset) {
                    return Err(format!("add: id {id} in use, zero or offset not finite"));
                }
                s.bounds_of(src)
                    .filter(|_| src != 0)
                    .ok_or(format!("add: source {src} absent"))?;
                for t in s.tris.iter().filter(|t| t.owner == src) {
                    let mut c = *t;
                    c.p = c.p.map(|v| add3(v, offset));
                    if !c.p.iter().all(|v| finite3(*v)) {
                        return Err("add: translated position not finite".into());
                    }
                    c.owner = id;
                    c.key = next_key;
                    next_key += 1;
                    next.tris.push(c);
                }
                let nb = next.bounds_of(id).expect("just added");
                geometry_impacts(s, id, nb, &mut impact);
                Delta::GEOM
            }
            Edit::Move { id, offset } => {
                if !finite3(offset) || offset == [0.0; 3] {
                    return Err("move: offset zero or not finite".into());
                }
                let ob = s
                    .bounds_of(id)
                    .filter(|_| id != 0)
                    .ok_or(format!("move: building {id} absent"))?;
                for t in next.tris.iter_mut().filter(|t| t.owner == id) {
                    t.p = t.p.map(|v| add3(v, offset));
                    if !t.p.iter().all(|v| finite3(*v)) {
                        return Err("move: translated position not finite".into());
                    }
                }
                let nb = next.bounds_of(id).expect("moved");
                // Straight translation: the swept volume is the hull of the
                // old and new boxes.
                geometry_impacts(s, id, union(ob, nb), &mut impact);
                Delta::GEOM
            }
            Edit::Paint { from, to } => {
                if to.iter().zip(&from).all(|(a, b)| a == b) {
                    return Err("paint: colour unchanged".into());
                }
                // Every user of the shared surface word, across all owners.
                let mut users: BTreeMap<u32, [f32; 6]> = BTreeMap::new();
                for t in next.tris.iter_mut().filter(|t| t.surf == from) {
                    t.surf[..3].copy_from_slice(&to);
                    for v in &t.p {
                        let q = [v[0], v[1], v[2], v[0], v[1], v[2]];
                        let b = users.entry(t.owner).or_insert(q);
                        *b = union(*b, q);
                    }
                }
                if users.is_empty() {
                    return Err("paint: no triangle uses this surface word".into());
                }
                for (&owner, &b) in &users {
                    paint_impacts(owner, b, &mut impact);
                }
                // Colour lives in vertex paint, the RT surface table and
                // albedo bounce: conservatively the geometry domain. JC-R2-01
                // fingerprints may inherit Rt BLAS-only inputs, Segments,
                // GlassMask and Shadow.
                Delta::GEOM
            }
            Edit::Relight {
                sun,
                lights_changed,
            } => {
                next.sun = unit(sun).ok_or("relight: sun not finite or zero")?;
                if lights_changed {
                    next.lights += 1;
                }
                light_impacts(&mut impact, "sun or light set changed: every lit receiver");
                Delta::LIGHT
            }
        };
        next.rev = self.next_rev;
        let map = remap(s, &next)?;
        // Nothing above mutated self: commit the step only now.
        let base = s.rev;
        self.next_rev += 1;
        self.next_key = next_key;
        self.past
            .push(std::mem::replace(&mut self.cur, next.clone()));
        self.future.clear();
        Ok(Revision {
            base,
            next,
            remap: map,
            impact,
            delta,
        })
    }
    fn step(&mut self, back: bool) -> Result<Revision, String> {
        let stack = if back { &self.past } else { &self.future };
        let target = stack.last().ok_or(if back {
            "undo: no history"
        } else {
            "redo: nothing to redo"
        })?;
        let mut to = target.clone();
        to.rev = self.next_rev;
        let map = remap(&self.cur, &to)?;
        let (impact, delta) = diff(&self.cur, &to);
        // All checks passed: mutate.
        let base = self.cur.rev;
        if back {
            self.past.pop();
        } else {
            self.future.pop();
        }
        self.next_rev += 1;
        let from = std::mem::replace(&mut self.cur, to.clone());
        if back {
            self.future.push(from);
        } else {
            self.past.push(from);
        }
        Ok(Revision {
            base,
            next: to,
            remap: map,
            impact,
            delta,
        })
    }
    /// Restore a published revision (Fallback.revert_world_to) as a new
    /// revision. The step can be undone; redo is cleared.
    pub fn revert_to(&mut self, rev: u64) -> Result<Revision, String> {
        // C06-R3-04: return to the published revision at its original
        // history position (same rev, same past and future as when it was
        // marked). Revisions made after it, including the failed one, are
        // dropped from both stacks.
        let (cur, past, future) = self
            .published
            .clone()
            .filter(|(c, _, _)| c.rev == rev)
            .ok_or(format!(
                "revision {rev} is not the marked published revision"
            ))?;
        let map = remap(&self.cur, &cur)?;
        let (impact, delta) = diff(&self.cur, &cur);
        let base = self.cur.rev;
        self.cur = cur.clone();
        self.past = past;
        self.future = future;
        Ok(Revision {
            base,
            next: cur,
            remap: map,
            impact,
            delta,
        })
    }
    /// Record the current revision and its history position as published
    /// (call when the Publisher's snapshot built from `cur.rev` is
    /// confirmed). `revert_to` can only return here.
    /// Pin `rev` (the revision a commit is built from) when the commit is
    /// made, so later undo/branching cannot drop it before its confirm.
    pub fn pin(&mut self, rev: u64) -> Result<(), String> {
        let saved = self.published.take();
        let r = self.mark_published_unpinned(rev);
        let pos = self.published.take();
        self.published = saved;
        r?;
        self.pinned.insert(rev, pos.expect("just recorded"));
        Ok(())
    }
    /// Drop a pin (its commit failed).
    pub fn unpin(&mut self, rev: u64) {
        self.pinned.remove(&rev);
    }
    pub fn mark_published(&mut self, rev: u64) -> Result<(), String> {
        if let Some(pos) = self.pinned.remove(&rev) {
            self.published = Some(pos);
            return Ok(());
        }
        self.mark_published_unpinned(rev)
    }
    fn mark_published_unpinned(&mut self, rev: u64) -> Result<(), String> {
        // C06-R4-03: the confirmed commit may be older than `cur` (the world
        // edited ahead). Bind the revision that commit was built from, at
        // the history position it had: its past, and everything after it
        // (in order) as its future.
        if self.cur.rev == rev {
            self.published = Some((self.cur.clone(), self.past.clone(), self.future.clone()));
            return Ok(());
        }
        if let Some(i) = self.past.iter().position(|s| s.rev == rev) {
            let mut fut = self.future.clone();
            fut.push(self.cur.clone());
            fut.extend(self.past[i + 1..].iter().rev().cloned());
            self.published = Some((self.past[i].clone(), self.past[..i].to_vec(), fut));
            return Ok(());
        }
        if let Some(j) = self.future.iter().position(|s| s.rev == rev) {
            let mut past = self.past.clone();
            past.push(self.cur.clone());
            past.extend(self.future[j + 1..].iter().rev().cloned());
            self.published = Some((self.future[j].clone(), past, self.future[..j].to_vec()));
            return Ok(());
        }
        Err(format!("revision {rev} is not in the history"))
    }
    /// Return to the previous content under a new revision.
    pub fn undo(&mut self) -> Result<Revision, String> {
        self.step(true)
    }
    pub fn redo(&mut self) -> Result<Revision, String> {
        self.step(false)
    }
}

// ---------------------------------------------------------------------------
// V/G/F gates

/// V segment in primitive units (V1 Record: first/3, count/3), tagged with
/// the geometry-domain version (`Vv.geom`) it was cut from.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Seg {
    pub first: u32,
    pub count: u32,
    /// Version of the Segments part (the commit that delivered it), so a
    /// residency-only change is caught as well as a geometry change.
    pub part: Gen,
}

/// A full segment table: starts at 0, each segment begins where the last
/// ended, ends at the stream end, never straddles an owner boundary, and
/// every segment carries `geom`.
pub fn segments_cover(s: &Stream, part: Gen, segs: &[Seg]) -> Result<(), String> {
    let mut cursor = 0u64;
    for (i, g) in segs.iter().enumerate() {
        if g.part != part {
            return Err(format!(
                "segment {i}: Segments part {} with snapshot part {}",
                g.part.0, part.0
            ));
        }
        if g.count == 0 || u64::from(g.first) != cursor {
            return Err(format!(
                "segment {i}: {}+{} after cursor {cursor} (gap, overlap or reorder)",
                g.first, g.count
            ));
        }
        let end = cursor + u64::from(g.count);
        if end > s.tris.len() as u64 {
            return Err(format!(
                "segment {i}: ends at {end} beyond {}",
                s.tris.len()
            ));
        }
        let run = &s.tris[cursor as usize..end as usize];
        if run.iter().any(|t| t.owner != run[0].owner) {
            return Err(format!("segment {i}: straddles a building boundary"));
        }
        cursor = end;
    }
    if cursor != s.tris.len() as u64 {
        return Err(format!("segments cover {cursor} of {}", s.tris.len()));
    }
    Ok(())
}

/// A culled subset must be an original-order subsequence of a valid full
/// table: every segment identical to one in `full`, strictly increasing.
pub fn visible_subset(full: &[Seg], subset: &[Seg]) -> Result<(), String> {
    let mut at = 0usize;
    for (i, g) in subset.iter().enumerate() {
        match full[at..].iter().position(|f| f == g) {
            Some(k) => at += k + 1,
            None => {
                return Err(format!(
                    "subset {i}: {g:?} not in the full table after position {at}"
                ))
            }
        }
    }
    Ok(())
}

/// G2 per-primitive masks and any id-indexed table rebuild whenever the
/// geometry domain is dirty (never reused by count).
pub fn glass_mask_must_rebuild(r: &Revision) -> bool {
    r.delta.has(Domain::Geom)
}

// ---------------------------------------------------------------------------
// Save isolation

#[derive(Clone, Debug, PartialEq, Eq)]
enum Kind {
    Dir,
    File { size: u64, mtime_ns: u128, fnv: u64 },
    Link { target: PathBuf },
}

type Tree = BTreeMap<PathBuf, Kind>;

fn entry(p: &Path) -> std::io::Result<Kind> {
    let m = std::fs::symlink_metadata(p)?;
    Ok(if m.file_type().is_symlink() {
        Kind::Link {
            target: std::fs::read_link(p)?,
        }
    } else if m.is_dir() {
        Kind::Dir
    } else {
        let mtime_ns = m
            .modified()?
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_nanos())
            .unwrap_or(0);
        let bytes = if m.is_file() {
            std::fs::read(p)?
        } else {
            vec![]
        };
        Kind::File {
            size: m.len(),
            mtime_ns,
            fnv: fnv(FNV0, &bytes),
        }
    })
}

/// Records every entry (folders and links too, links not followed).
fn scan(root: &Path) -> std::io::Result<Option<Tree>> {
    if std::fs::symlink_metadata(root).is_err() {
        return Ok(None);
    }
    let mut out = Tree::new();
    out.insert(PathBuf::new(), entry(root)?);
    if !matches!(out[&PathBuf::new()], Kind::Dir) {
        return Ok(Some(out));
    }
    let mut stack = vec![root.to_path_buf()];
    while let Some(d) = stack.pop() {
        for e in std::fs::read_dir(&d)? {
            let p = e?.path();
            let k = entry(&p)?;
            if k == Kind::Dir {
                stack.push(p.clone());
            }
            out.insert(p.strip_prefix(root).unwrap_or(&p).to_path_buf(), k);
        }
    }
    Ok(Some(out))
}

/// Absolute, `..`-free form: canonicalize the longest existing ancestor and
/// append the rest. Works for paths that do not exist yet.
fn resolve(p: &Path) -> std::io::Result<PathBuf> {
    let abs = if p.is_absolute() {
        p.to_path_buf()
    } else {
        std::env::current_dir()?.join(p)
    };
    let mut tail = vec![];
    let mut head = abs.as_path();
    loop {
        if let Ok(c) = head.canonicalize() {
            let mut out = c;
            for t in tail.iter().rev() {
                out.push(t);
            }
            return Ok(out);
        }
        match (head.file_name(), head.parent()) {
            (Some(n), Some(up)) => {
                tail.push(n.to_os_string());
                head = up;
            }
            _ if matches!(head.components().next_back(), Some(Component::ParentDir)) => {
                return Err(std::io::Error::other(".. below a missing folder"))
            }
            _ => return Err(std::io::Error::other("no existing ancestor")),
        }
    }
}

#[derive(Debug)]
pub struct SaveGuard {
    paths: Vec<(PathBuf, Option<Tree>)>,
}

impl SaveGuard {
    /// The app's save paths: Application Support (notes JSON under Apple/)
    /// and the preferences plist. NSUserDefaults is cached in-process and
    /// may flush later: compare with `defaults read` (unverified here).
    pub fn app_dirs(home: &Path) -> Vec<PathBuf> {
        vec![
            home.join("Library/Application Support/org.skyarc.flightlab"),
            home.join("Library/Preferences/org.skyarc.flightlab.plist"),
        ]
    }
    pub fn seal(paths: &[PathBuf]) -> std::io::Result<Self> {
        let mut v = vec![];
        for d in paths {
            v.push((resolve(d)?, scan(d)?));
        }
        Ok(Self { paths: v })
    }
    pub fn verify(&self) -> Result<(), String> {
        for (d, a) in &self.paths {
            let b = scan(d).map_err(|e| format!("save rescan {}: {e}", d.display()))?;
            if *a != b {
                let detail = match (a, &b) {
                    (Some(a), Some(b)) => {
                        let mut keys: BTreeSet<&PathBuf> = a.keys().collect();
                        keys.extend(b.keys());
                        keys.into_iter()
                            .filter(|k| a.get(*k) != b.get(*k))
                            .map(|k| k.display().to_string())
                            .take(4)
                            .collect::<Vec<_>>()
                            .join(", ")
                    }
                    _ => "appeared or vanished".into(),
                };
                return Err(format!("save path {} changed: {detail}", d.display()));
            }
        }
        Ok(())
    }
    /// Fixture output must resolve inside `evidence` and outside every
    /// sealed save path; an existing symlink at the output is refused.
    pub fn check_output(&self, path: &Path, evidence: &Path) -> Result<(), String> {
        if path.file_name().is_none() {
            return Err(format!("{} names no file", path.display()));
        }
        if std::fs::symlink_metadata(path).is_ok_and(|m| m.file_type().is_symlink()) {
            return Err(format!("{} is a symlink", path.display()));
        }
        let out = resolve(path).map_err(|e| format!("{}: {e}", path.display()))?;
        let ev = evidence
            .canonicalize()
            .map_err(|e| format!("{}: {e}", evidence.display()))?;
        if !out.starts_with(&ev) || out == ev {
            return Err(format!(
                "{} is outside evidence root {}",
                out.display(),
                ev.display()
            ));
        }
        for (d, _) in &self.paths {
            if out.starts_with(d) {
                return Err(format!(
                    "{} is inside save path {}",
                    out.display(),
                    d.display()
                ));
            }
        }
        Ok(())
    }
}

// ---------------------------------------------------------------------------
// Fixture loader (C05FIX01, written by fixture.py from the frozen 218 packet)

pub fn load_fixture(bytes: &[u8]) -> Result<Stream, String> {
    const REC: usize = 64;
    if bytes.len() < 12 || &bytes[..8] != b"C05FIX01" {
        return Err("not a C05FIX01 fixture".into());
    }
    let n = u32::from_le_bytes(bytes[8..12].try_into().unwrap()) as usize;
    if bytes.len() != 12 + n * REC {
        return Err(format!("fixture size {} for {n} triangles", bytes.len()));
    }
    let u = |b: &[u8], i: usize| u32::from_le_bytes(b[i * 4..i * 4 + 4].try_into().unwrap());
    let mut tris = Vec::with_capacity(n);
    let mut seen: HashMap<u32, u8> = HashMap::new();
    for r in bytes[12..].chunks_exact(REC) {
        let mut p = [[0f32; 3]; 3];
        for (i, x) in p.iter_mut().flatten().enumerate() {
            *x = f32::from_bits(u(r, i));
        }
        let record = u(r, 15);
        let sub = seen.entry(record).or_insert(0);
        if *sub >= 2 {
            return Err(format!(
                "record {record} has more than two triangles: key would collide"
            ));
        }
        let key = u64::from(record) * 2 + u64::from(*sub);
        *sub += 1;
        tris.push(Tri {
            p,
            surf: [u(r, 9), u(r, 10), u(r, 11), u(r, 12)],
            owner: u(r, 13),
            detail: r[56],
            key,
        });
    }
    // 218 daylight-like high sun from the south-west; sea-level floor.
    Ok(Stream {
        rev: 1,
        tris,
        sun: [-0.5, std::f32::consts::FRAC_1_SQRT_2, -0.5],
        lights: 0,
        terrain_floor: 0.0,
        resident: 0,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    /// R8-style pressure for ledger-less tests: `pending == false` means the
    /// ledger accepted the forfeit in the same exclusive access.
    fn pr(p: &mut Publisher, level: Pressure, pending: bool) -> Vec<Retired> {
        let mut out = vec![];
        if !pending {
            if let Some(h) = p.propose_forfeit() {
                out.extend(h.items.iter().copied());
                p.apply_forfeit(h).unwrap();
            }
        }
        if level >= Pressure::L2 {
            out.extend(p.cancel_build());
        }
        out
    }

    /// R7-style call mapped onto the R8 check: one ticket, RT off iff skipped.
    fn cf(s: &Snapshot, used: &[(Part, Gen)], skipped: &[Part]) -> Result<(), String> {
        let u: Vec<(u64, Part, Gen)> = used.iter().map(|&(p, g)| (1, p, g)).collect();
        check_frame(s, 1, &u, skipped.is_empty())
    }

    const ALLP: &[Part] = &ALL_PARTS;

    fn fixture() -> Stream {
        let path = std::env::var("C05_FIXTURE")
            .expect("C05_FIXTURE must name evidence/k06-340.bin; no synthetic fallback");
        load_fixture(&std::fs::read(path).expect("read fixture")).expect("parse fixture")
    }
    fn tri(owner: u32, key: u64, x: f32, surf: u32) -> Tri {
        Tri {
            p: [[x, 20.0, 0.0], [x + 1.0, 20.0, 0.0], [x, 30.0, 1.0]],
            surf: [surf, 0, 0, 1],
            owner,
            detail: 0,
            key,
        }
    }
    fn synth(tris: Vec<Tri>) -> Stream {
        Stream {
            rev: 1,
            tris,
            sun: [-0.5, std::f32::consts::FRAC_1_SQRT_2, -0.5],
            lights: 0,
            terrain_floor: 0.0,
            resident: 0,
        }
    }
    fn effects(r: &Revision) -> BTreeSet<Effect> {
        r.impact.iter().map(|i| i.effect).collect()
    }
    fn inside(b: [f32; 6], o: [f32; 6]) -> bool {
        o[0] <= b[0] && o[1] <= b[1] && o[2] <= b[2] && o[3] >= b[3] && o[4] >= b[4] && o[5] >= b[5]
    }

    // ---- real same-source fixture (K06-340) ----

    #[test]
    #[ignore = "needs C05_FIXTURE=<job>/evidence/k06-340.bin; run with --include-ignored"]
    fn real_fixture_is_the_owned_instance() {
        let s = fixture();
        assert_eq!(s.tris.len(), 5635);
        assert_eq!(s.tris.iter().filter(|t| t.owner == 1).count(), 3245);
        assert_eq!(
            s.tris
                .iter()
                .filter(|t| t.owner == 1 && t.detail == 0)
                .count(),
            843
        );
        let first = s.tris.iter().position(|t| t.owner == 1).unwrap();
        let last = s.tris.iter().rposition(|t| t.owner == 1).unwrap();
        assert!(first > 0 && last + 1 < s.tris.len() && last + 1 - first == 3245);
    }

    #[test]
    #[ignore = "needs C05_FIXTURE"]
    fn remove_preserves_order_and_lists_every_effect() {
        let s = fixture();
        let b = s.bounds_of(1).unwrap();
        let mut w = World::new(s.clone());
        let r = w.edit(Edit::Remove { id: 1 }).unwrap();
        assert_eq!(r.next.tris.len(), 5635 - 3245);
        assert_eq!(r.delta, Delta::GEOM);
        let kept: Vec<&Tri> = s.tris.iter().filter(|t| t.owner != 1).collect();
        assert!(kept.iter().zip(&r.next.tris).all(|(a, b)| *a == b));
        assert_eq!(r.remap.iter().filter(|&&j| j == MISS).count(), 3245);
        assert!(glass_mask_must_rebuild(&r));
        assert_eq!(effects(&r).len(), 7);
        let sh = r
            .impact
            .iter()
            .find(|i| i.effect == Effect::Shadow)
            .unwrap();
        assert!(inside(b, sh.bounds));
        // C06-R1-09: the shadow reaches the sea-level floor (0 m), not the
        // 20.67 m city floor: height 42.63 m, sun 45° → about 42.6 m reach.
        assert!(sh.bounds[1] <= -SOFT + 1e-3);
        let reach = shadow_reach(b[4], s.sun).unwrap();
        assert!(sh.bounds[3] >= b[3] + reach * 0.7 && reach > 40.0);
    }

    #[test]
    #[ignore = "needs C05_FIXTURE"]
    fn rebuild_elsewhere_remove_undo_redo() {
        let s = fixture();
        let mut w = World::new(s.clone());
        let off = [400.0, 0.0, -300.0];
        let a = w
            .edit(Edit::Add {
                id: 2,
                src: 1,
                offset: off,
            })
            .unwrap();
        assert!(a.remap.iter().enumerate().all(|(i, &j)| j == i as u32));
        assert_eq!(a.next.material_digest(2), s.material_digest(1));
        let r = w.edit(Edit::Remove { id: 1 }).unwrap();
        assert_eq!(r.next.owners(), BTreeSet::from([2]));
        let u = w.undo().unwrap();
        assert!(u.next.rev > r.next.rev && u.delta == Delta::GEOM);
        assert_eq!(u.next.hit_digest(), a.next.hit_digest());
        assert!(u
            .impact
            .iter()
            .any(|i| i.owner == 1 && i.effect == Effect::Rt));
        let re = w.redo().unwrap();
        assert_eq!(re.next.hit_digest(), r.next.hit_digest());
        assert!(re.next.rev > u.next.rev);
        w.undo().unwrap();
        w.undo().unwrap();
        assert_eq!(w.cur.hit_digest(), s.hit_digest());
        let rev = w.cur.rev;
        assert!(w.undo().is_err());
        assert_eq!(w.cur.rev, rev, "failed undo changes nothing");
        // A new edit clears redo.
        w.edit(Edit::Move {
            id: 1,
            offset: [1.0, 0.0, 0.0],
        })
        .unwrap();
        assert!(w.redo().is_err());
    }

    #[test]
    #[ignore = "needs C05_FIXTURE"]
    fn move_keeps_slots_and_covers_old_new_swept() {
        let s = fixture();
        let ob = s.bounds_of(1).unwrap();
        let mut w = World::new(s.clone());
        let off = [60.0, 0.0, 25.0];
        let r = w.edit(Edit::Move { id: 1, offset: off }).unwrap();
        assert!(r.remap.iter().enumerate().all(|(i, &j)| j == i as u32));
        assert!(glass_mask_must_rebuild(&r));
        for (a, b) in s.tris.iter().zip(&r.next.tris) {
            assert_eq!(a.surf, b.surf);
            if a.owner == 1 {
                assert_eq!(b.p, a.p.map(|v| add3(v, off)));
            } else {
                assert_eq!(a, b);
            }
        }
        let nb = r.next.bounds_of(1).unwrap();
        let main = r.impact.iter().find(|i| i.effect == Effect::Main).unwrap();
        assert!(inside(ob, main.bounds) && inside(nb, main.bounds));
        assert!(w
            .edit(Edit::Move {
                id: 1,
                offset: [0.0; 3]
            })
            .is_err());
    }

    #[test]
    #[ignore = "needs C05_FIXTURE"]
    fn relight_is_light_domain_only() {
        let s = fixture();
        let mut w = World::new(s.clone());
        let r = w
            .edit(Edit::Relight {
                sun: [0.3, 0.04, 0.9],
                lights_changed: true,
            })
            .unwrap();
        assert_eq!(r.delta, Delta::LIGHT);
        assert!(!glass_mask_must_rebuild(&r));
        assert_eq!(r.next.hit_digest(), s.hit_digest());
        assert_eq!(r.next.material_digest(0), s.material_digest(0));
        let e = effects(&r);
        assert!(
            !e.contains(&Effect::Rt)
                && !e.contains(&Effect::Material)
                && e.contains(&Effect::Shadow)
        );
        let rm = w.edit(Edit::Remove { id: 1 }).unwrap();
        let sh = rm
            .impact
            .iter()
            .find(|i| i.effect == Effect::Shadow)
            .unwrap();
        assert_eq!(sh.bounds, WHOLE, "low sun: whole map");
        let u = w.undo().unwrap();
        assert_eq!(u.delta, Delta::GEOM);
        let u = w.undo().unwrap();
        assert_eq!(u.delta, Delta::LIGHT);
    }

    #[test]
    fn undo_sees_same_box_replacement() {
        // C06-R1-09: owner 1 replaced by different content inside the same box.
        let a = synth(vec![
            tri(0, 0, -10.0, 1),
            tri(1, 2, 0.0, 5),
            tri(1, 3, 0.5, 5),
        ]);
        let mut b = a.clone();
        b.tris[2].surf[0] = 6;
        b.tris[2].key = 99;
        assert_eq!(a.bounds_of(1), b.bounds_of(1));
        assert_eq!(changed_owners(&a, &b), vec![1]);
        let (impact, delta) = diff(&a, &b);
        assert_eq!(delta, Delta::GEOM);
        assert!(impact
            .iter()
            .any(|i| i.owner == 1 && i.effect == Effect::Rt));
    }

    #[test]
    fn edits_refuse_overflow() {
        let mut s = synth(vec![tri(1, 0, 0.0, 1)]);
        s.tris[0].p[0][0] = f32::MAX;
        let mut w = World::new(s);
        let rev = w.cur.rev;
        assert!(w
            .edit(Edit::Move {
                id: 1,
                offset: [f32::MAX, 0.0, 0.0]
            })
            .is_err());
        assert!(w
            .edit(Edit::Add {
                id: 2,
                src: 1,
                offset: [f32::MAX, 0.0, 0.0]
            })
            .is_err());
        assert_eq!(w.cur.rev, rev);
        assert!(w.undo().is_err());
    }

    #[test]
    fn fixture_loader_refuses_three_triangle_records() {
        let mut b = b"C05FIX01".to_vec();
        b.extend(3u32.to_le_bytes());
        for _ in 0..3 {
            let mut r = [0u8; 64];
            r[60..64].copy_from_slice(&7u32.to_le_bytes());
            b.extend(r);
        }
        assert!(load_fixture(&b).unwrap_err().contains("more than two"));
    }

    #[test]
    fn shadow_reach_matches_the_rule() {
        let at = |deg: f32| {
            let a = deg.to_radians();
            shadow_reach(100.0, [a.cos(), a.sin(), 0.0]).unwrap()
        };
        assert!((at(45.0) - 100.0).abs() < 0.01);
        assert!((at(5.0) - 1143.0).abs() < 1.0);
        assert_eq!(shadow_reach(100.0, [1.0, 0.02, 0.0]), None);
        assert_eq!(shadow_reach(100.0, [1.0, -0.2, 0.0]), Some(0.0));
        // Terrain floor below the city lengthens the bound.
        let mut s = synth(vec![tri(1, 0, 0.0, 1)]);
        s.terrain_floor = 20.0;
        let hi = shadow_bounds(s.bounds_of(1).unwrap(), s.floor(), s.sun).unwrap();
        s.terrain_floor = 0.0;
        let lo = shadow_bounds(s.bounds_of(1).unwrap(), s.floor(), s.sun).unwrap();
        assert!(lo[3] > hi[3] && lo[1] < hi[1]);
    }

    #[test]
    fn save_guard_paths_and_changes() {
        let tmp = std::env::var_os("C05_TMP")
            .map(PathBuf::from)
            .unwrap_or_else(|| {
                let t = std::time::SystemTime::now()
                    .duration_since(std::time::UNIX_EPOCH)
                    .unwrap()
                    .as_nanos();
                std::env::temp_dir().join(format!("c05r2-guard-{}-{t}", std::process::id()))
            });
        assert!(!tmp.join("save").exists(), "guard folder must be fresh");
        let save = tmp.join("save");
        let ev = tmp.join("evidence");
        let prefs = tmp.join("prefs");
        std::fs::create_dir_all(save.join("Apple")).unwrap();
        std::fs::create_dir_all(&ev).unwrap();
        std::fs::create_dir_all(&prefs).unwrap();
        std::fs::write(save.join("Apple/notes.json"), b"{\"v\":1}").unwrap();
        let plist = prefs.join("org.skyarc.flightlab.plist");
        std::fs::write(&plist, b"p").unwrap();
        let g = SaveGuard::seal(&[save.clone(), plist.clone(), tmp.join("absent.plist")]).unwrap();
        g.check_output(&ev.join("run.bin"), &ev).unwrap();
        std::fs::write(ev.join("run.bin"), b"fixture").unwrap();
        g.verify().unwrap();
        // Refusals: save folder, single-file save path via `..`, outside root,
        // symlink at the output, evidence root itself.
        assert!(g.check_output(&save.join("Apple/x.bin"), &ev).is_err());
        assert!(g
            .check_output(&ev.join("../prefs/org.skyarc.flightlab.plist"), &ev)
            .is_err());
        assert!(g.check_output(&ev.join("../x.bin"), &ev).is_err());
        #[cfg(unix)]
        {
            std::os::unix::fs::symlink(&plist, ev.join("link.plist")).unwrap();
            assert!(g.check_output(&ev.join("link.plist"), &ev).is_err());
        }
        assert!(g.check_output(&ev, &ev).is_err());
        // Relative path resolved against the current folder.
        assert!(g.check_output(Path::new("relative-out.bin"), &ev).is_err());
        // Changes: an empty folder appearing is a change.
        std::fs::create_dir(save.join("Apple/new")).unwrap();
        assert!(g.verify().is_err());
        std::fs::remove_dir(save.join("Apple/new")).unwrap();
        g.verify().unwrap();
        std::fs::write(tmp.join("absent.plist"), b"x").unwrap();
        assert!(g.verify().is_err(), "a new prefs file is a change");
    }
    // ---- R3: publisher (C06-R2-01/02/04/06, JC-R2-01/02/03) ----

    fn deliver_all(p: &mut Publisher) -> Snapshot {
        let (g, vv) = p.building().unwrap();
        for part in p.needed() {
            p.deliver(g, part, vv).unwrap();
        }
        p.commit().unwrap()
    }
    fn published(p: &mut Publisher, d: Delta, rev: u64) -> Snapshot {
        p.target(d, rev, &[]).unwrap();
        let s = deliver_all(p);
        p.confirm(s.gen).unwrap();
        s
    }

    #[test]
    fn superseded_build_keeps_its_dirty_domains() {
        let mut p = Publisher::new(ALLP, false).unwrap();
        published(&mut p, Delta::ALL, 1);
        p.target(Delta::GEOM, 2, &[]).unwrap();
        p.target(Delta::RESIDENT, 3, &[]).unwrap();
        assert_eq!(p.pending(), Delta(Delta::GEOM.0 | Delta::RESIDENT.0));
        assert_eq!(
            p.needed().len(),
            7,
            "the superseded removal still rebuilds every geometry part"
        );
        // Retry keeps it; Revert clears it and names the revision to restore.
        let (g, _) = p.building().unwrap();
        let fb = p.fail(g, Fail::Retry).unwrap();
        assert_eq!(fb.revert_world_to, None);
        p.target(Delta::LIGHT, 4, &[]).unwrap();
        assert_eq!(p.needed().len(), 7);
        let (g, _) = p.building().unwrap();
        let fb = p.fail(g, Fail::Revert).unwrap();
        assert_eq!(fb.revert_world_to, Some(1));
        assert_eq!(p.pending(), Delta::NONE);
        assert!(p.take_retired().is_empty(), "nothing was delivered");
    }

    #[test]
    fn empty_or_unknown_delta_is_a_full_build() {
        let mut p = Publisher::new(ALLP, false).unwrap();
        published(&mut p, Delta::ALL, 1);
        for d in [Delta::NONE, Delta(8), Delta(0x81)] {
            p.target(d, 2, &[]).unwrap();
            assert_eq!(p.needed().len(), 7, "{d:?}");
        }
    }

    #[test]
    fn probation_confirm_and_zero_rebuild_rollback() {
        let mut p = Publisher::new(ALLP, false).unwrap();
        p.target(Delta::ALL, 1, &[]).unwrap();
        let s0 = deliver_all(&mut p);
        assert_eq!(p.in_probation(), Some(s0.gen));
        // R5: a failing first commit is the rebuild exit (r4_01); here it
        // is confirmed.
        p.confirm(s0.gen).unwrap();
        assert_eq!(p.lkg(), Some(&s0));
        let g2 = p.target(Delta::GEOM, 2, &[]).unwrap();
        let s2 = deliver_all(&mut p);
        assert_eq!(s2.gen, g2);
        assert!(
            p.take_retired().is_empty(),
            "replaced versions are held during probation"
        );
        assert!(
            p.target(Delta::LIGHT, 3, &[]).is_err(),
            "no new edit during probation"
        );
        assert!(p.drop_parts(&[Part::Rt]).is_err());
        let fb = p.fail(s2.gen, Fail::Revert).unwrap();
        let s3 = fb.snapshot.clone();
        assert_eq!(fb.revert_world_to, Some(1));
        assert_eq!(s3.parts, s0.parts, "LKG parts reused, zero rebuild");
        assert!(s3.gen > s2.gen);
        assert!(
            s3.vv.geom > s2.vv.geom && s3.vv.light > s2.vv.light && s3.vv.resident > s2.vv.resident
        );
        assert_eq!(p.snapshot(), Some(&s3));
        let mut r = p.take_retired();
        r.sort();
        assert_eq!(r.len(), 7);
        assert!(
            r.iter().all(|x| x.gen == s2.gen),
            "only the failed commit's fresh parts"
        );
        assert!(p.confirm(s2.gen).is_err());
        assert!(p.deliver(s2.gen, Part::Rt, s2.vv).is_err());
        // Confirm path retires the replaced versions.
        p.target(Delta::LIGHT, 5, &[]).unwrap();
        let s4 = deliver_all(&mut p);
        p.confirm(s4.gen).unwrap();
        let mut r = p.take_retired();
        r.sort();
        assert_eq!(
            r,
            vec![
                Retired {
                    part: Part::Shadow,
                    gen: s0.gen
                },
                Retired {
                    part: Part::Lighting,
                    gen: s0.gen
                }
            ]
        );
        assert_eq!(
            s4.version(Part::Rt),
            Some(s0.gen),
            "inherited from the published snapshot"
        );
    }

    #[test]
    fn pressure_never_retires_the_published_snapshot() {
        let mut p = Publisher::new(ALLP, false).unwrap();
        let s1 = published(&mut p, Delta::ALL, 1);
        let g = p.target(Delta::GEOM, 2, &[]).unwrap();
        let (_, vv) = p.building().unwrap();
        p.deliver(g, Part::Rt, vv).unwrap();
        pr(&mut p, Pressure::L1, false);
        assert!(p.take_retired().is_empty(), "L1 keeps the build");
        pr(&mut p, Pressure::L2, false);
        assert_eq!(
            p.take_retired(),
            vec![Retired {
                part: Part::Rt,
                gen: g
            }]
        );
        assert_eq!(p.snapshot(), Some(&s1));
        assert_eq!(p.pending(), Delta::GEOM, "edit stays pending after L2");
        p.target(Delta::NONE, 3, &[]).unwrap();
        let s2 = deliver_all(&mut p);
        pr(&mut p, Pressure::L1, false);
        let r = p.take_retired();
        assert_eq!(r.len(), 7, "standby released early");
        assert!(r.iter().all(|x| x.gen == s1.gen));
        assert_eq!(p.snapshot(), Some(&s2), "published snapshot untouched");
        assert!(
            p.fail(s2.gen, Fail::Revert).is_err(),
            "LKG no longer intact"
        );
        assert!(p.needs_rebuild(), "R5: the failure exit is a full rebuild");
        assert!(p.confirm(s2.gen).is_err());
    }

    #[test]
    fn drop_parts_is_atomic_and_reversible() {
        let mut a = Publisher::new(ALLP, false).unwrap();
        assert_eq!(
            a.drop_parts(&[Part::Rt]).unwrap(),
            None,
            "before the first commit"
        );
        assert!(!a.required().contains(&Part::Rt) && !a.required().contains(&Part::GlassMask));
        let mut p = Publisher::new(ALLP, false).unwrap();
        let s1 = published(&mut p, Delta::ALL, 1);
        let d = p.drop_parts(&[Part::Rt]).unwrap().unwrap();
        assert!(
            p.take_retired().is_empty(),
            "held until a frame confirms the drop"
        );
        p.confirm(d.gen).unwrap();
        assert!(d.gen > s1.gen && d.vv == s1.vv);
        assert!(d.version(Part::Rt).is_none() && d.version(Part::GlassMask).is_none());
        let mut r = p.take_retired();
        r.sort();
        assert_eq!(
            r,
            vec![
                Retired {
                    part: Part::Rt,
                    gen: s1.gen
                },
                Retired {
                    part: Part::GlassMask,
                    gen: s1.gen
                }
            ]
        );
        cf(&d, &d.parts, &[]).unwrap();
        p.enable_parts(&[Part::Rt, Part::GlassMask]).unwrap();
        p.target(Delta::LIGHT, 2, &[]).unwrap();
        let n = p.needed();
        assert!(n.contains(&Part::Rt) && n.contains(&Part::GlassMask));
        // Arm A (no GlassMask): dropping Rt is fine.
        let arm_a = [
            Part::Geometry,
            Part::Rt,
            Part::Material,
            Part::Shadow,
            Part::Lighting,
        ];
        let mut q = Publisher::new(&arm_a, false).unwrap();
        published(&mut q, Delta::ALL, 1);
        assert!(q.drop_parts(&[Part::Rt]).unwrap().is_some());
        assert!(q.drop_parts(&[Part::GlassMask]).is_err(), "not required");
    }

    #[test]
    fn check_frame_with_user_rt_off() {
        let mut p = Publisher::new(ALLP, false).unwrap();
        let s = published(&mut p, Delta::ALL, 1);
        let bound: Vec<(Part, Gen)> = s
            .parts
            .iter()
            .copied()
            .filter(|(q, _)| !matches!(q, Part::Rt | Part::GlassMask))
            .collect();
        cf(&s, &bound, &[Part::Rt, Part::GlassMask]).unwrap();
        assert!(cf(&s, &bound, &[]).is_err());
        assert!(cf(&s, &s.parts, &[Part::Rt]).is_err(), "bound and skipped");
        assert!(cf(&s, &[], &[]).is_err());
        let mut twice = s.parts.clone();
        twice.push(s.parts[0]);
        assert!(cf(&s, &twice, &[]).is_err());
    }

    #[test]
    fn fingerprints_inherit_only_unchanged_inputs() {
        let a = synth(vec![
            tri(0, 0, -10.0, 1),
            tri(1, 2, 0.0, 5),
            tri(1, 3, 0.5, 5),
        ]);
        let mut w = World::new(a.clone());
        let r = w
            .edit(Edit::Paint {
                from: [5, 0, 0, 1],
                to: [9, 0, 0],
            })
            .unwrap();
        assert_eq!(r.delta, Delta::GEOM);
        assert!(r
            .impact
            .iter()
            .any(|i| i.owner == 1 && i.effect == Effect::Material));
        let all: BTreeSet<Part> = ALL_PARTS.into_iter().collect();
        for on in [false, true] {
            let mut p = Publisher::new(ALLP, on).unwrap();
            p.target(Delta::ALL, a.rev, &a.part_fps(&all)).unwrap();
            let s = deliver_all(&mut p);
            p.confirm(s.gen).unwrap();
            p.target(r.delta, r.next.rev, &r.next.part_fps(&all))
                .unwrap();
            let n = p.needed();
            // R4: shared paint changes every part's real input; nothing
            // may be inherited, with or without the parallel try.
            assert_eq!(n.len(), 7, "fp {on}");
        }
        // Different inputs never share a fingerprint here; length is part of it.
        assert_ne!(fp(b"abc"), fp(b"abd"));
        assert_ne!(fp(&[0u8; 8]), fp(&[0u8; 16]));
        assert_ne!(a.part_fp(Part::Material), r.next.part_fp(Part::Material));
        assert_eq!(a.part_fp(Part::Rt).len, r.next.part_fp(Part::Rt).len);
    }

    #[test]
    fn segments_follow_the_part_version() {
        let s = synth(vec![
            tri(0, 0, -10.0, 1),
            tri(1, 2, 0.0, 5),
            tri(1, 3, 0.5, 5),
            tri(0, 4, 9.0, 1),
        ]);
        let mut p = Publisher::new(ALLP, false).unwrap();
        let s1 = published(&mut p, Delta::ALL, 1);
        let v1 = s1.version(Part::Segments).unwrap();
        let t = [
            Seg {
                first: 0,
                count: 1,
                part: v1,
            },
            Seg {
                first: 1,
                count: 2,
                part: v1,
            },
            Seg {
                first: 3,
                count: 1,
                part: v1,
            },
        ];
        segments_cover(&s, v1, &t).unwrap();
        assert!(segments_cover(&s, v1, &t[..2]).is_err(), "missing tail");
        assert!(
            segments_cover(&s, v1, &[t[1], t[0], t[2]]).is_err(),
            "reorder"
        );
        assert!(
            segments_cover(
                &s,
                v1,
                &[
                    Seg {
                        first: 0,
                        count: 2,
                        part: v1
                    },
                    Seg {
                        first: 2,
                        count: 2,
                        part: v1
                    }
                ]
            )
            .is_err(),
            "straddles"
        );
        // Residency-only change: Segments rebuilds, the old table is refused.
        p.target(Delta::RESIDENT, 2, &[]).unwrap();
        let s2 = deliver_all(&mut p);
        let v2 = s2.version(Part::Segments).unwrap();
        assert_ne!(v1, v2);
        assert!(segments_cover(&s, v2, &t).is_err());
        visible_subset(&t, &[t[0], t[2]]).unwrap();
        assert!(visible_subset(&t, &[t[2], t[0]]).is_err());
    }

    #[test]
    fn huge_finite_sun_does_not_overflow() {
        assert!(unit([1e30, 1e30, 0.0]).is_some());
        let r = shadow_reach(100.0, [1e30, 1e30, 0.0]).unwrap();
        assert!((r - 100.0).abs() < 0.01, "45° stays 100 m, not 0");
        assert!(unit([0.0; 3]).is_none() && unit([f32::INFINITY, 0.0, 0.0]).is_none());
        let mut w = World::new(synth(vec![tri(1, 0, 0.0, 1)]));
        let r = w
            .edit(Edit::Relight {
                sun: [1e30, 1e30, 0.0],
                lights_changed: false,
            })
            .unwrap();
        assert!((r.next.sun[1] - std::f32::consts::FRAC_1_SQRT_2).abs() < 1e-6);
    }

    #[test]
    fn world_reverts_to_a_published_revision() {
        let mut w = World::new(synth(vec![tri(0, 0, -10.0, 1), tri(1, 2, 0.0, 5)]));
        let base = w.cur.clone();
        w.mark_published(w.cur.rev).unwrap();
        w.edit(Edit::Remove { id: 1 }).unwrap();
        w.edit(Edit::Relight {
            sun: [0.0, 1.0, 0.0],
            lights_changed: true,
        })
        .unwrap();
        let r = w.revert_to(base.rev).unwrap();
        assert_eq!(r.next.hit_digest(), base.hit_digest());
        assert!(r.next.rev == base.rev && r.delta == Delta(Delta::GEOM.0 | Delta::LIGHT.0));
        assert!(
            w.undo().is_err() && w.redo().is_err(),
            "history position of the published revision"
        );
        assert!(w.revert_to(999).is_err());
    }

    #[test]
    #[ignore = "needs C05_FIXTURE"]
    fn real_shared_material_paint() {
        let s = fixture();
        let mut hist: BTreeMap<[u32; 4], usize> = BTreeMap::new();
        for t in s.tris.iter().filter(|t| t.owner == 1) {
            *hist.entry(t.surf).or_default() += 1;
        }
        let (&from, _) = hist
            .iter()
            .max_by_key(|(k, v)| (**v, std::cmp::Reverse(**k)))
            .unwrap();
        let users = s.tris.iter().filter(|t| t.surf == from).count();
        let outside = s
            .tris
            .iter()
            .filter(|t| t.surf == from && t.owner != 1)
            .count();
        let mut w = World::new(s.clone());
        let r = w
            .edit(Edit::Paint {
                from,
                to: [1.0f32.to_bits(), 0, 1.0f32.to_bits()],
            })
            .unwrap();
        let changed = s
            .tris
            .iter()
            .zip(&r.next.tris)
            .filter(|(a, b)| a != b)
            .count();
        assert_eq!(
            changed, users,
            "every user of the shared word, inside and outside K06-340"
        );
        assert!(r.remap.iter().enumerate().all(|(i, &j)| j == i as u32));
        assert!(s
            .tris
            .iter()
            .zip(&r.next.tris)
            .all(|(a, b)| a.p == b.p && a.surf[3] == b.surf[3]));
        assert!(r
            .impact
            .iter()
            .any(|i| i.owner == 1 && i.effect == Effect::Main));
        assert_eq!(r.impact.iter().any(|i| i.owner == 0), outside > 0);
        for part in ALL_PARTS {
            assert_ne!(
                s.part_fp(part),
                r.next.part_fp(part),
                "{part:?} must see the paint"
            );
        }
        println!("C05 paint: word {from:x?} users {users} outside K06-340 {outside}");
    }
    // ---- R4: C06-R3 counterexamples ----

    #[test]
    fn r3_01_pressure_ends_probation_in_a_fixed_order() {
        let mut p = Publisher::new(ALLP, false).unwrap();
        let s1 = published(&mut p, Delta::ALL, 1);
        p.target(Delta::GEOM, 2, &[]).unwrap();
        let s2 = deliver_all(&mut p);
        let handed = pr(&mut p, Pressure::L1, false);
        assert_eq!(
            handed.len(),
            7,
            "standby returned for Ledger::retire_part first"
        );
        assert!(handed.iter().all(|r| r.gen == s1.gen));
        assert_eq!(
            p.take_retired(),
            handed,
            "same items, same order, nothing dropped"
        );
        assert_eq!(p.in_probation(), None, "probation ended: no deadlock");
        assert!(p.rollback_to_lkg().is_err(), "rollback forfeited");
        assert!(p.lkg().is_none() && !p.needs_rebuild());
        assert_eq!(p.snapshot(), Some(&s2));
        p.confirm(s2.gen).unwrap();
        assert_eq!(p.lkg(), Some(&s2), "a completed frame still confirms it");
        p.target(Delta::LIGHT, 3, &[]).unwrap();
        // Without a later confirm, the next edit is still allowed.
        let s3 = deliver_all(&mut p);
        pr(&mut p, Pressure::L2, false);
        // R5 (C06-R4-01): nothing new starts on an unconfirmed commit.
        assert!(p.target(Delta::LIGHT, 4, &[]).is_err());
        assert!(p.lkg().is_none() && p.snapshot() == Some(&s3));
        p.confirm(s3.gen).unwrap();
        assert!(p.target(Delta::LIGHT, 4, &[]).is_ok());
    }

    #[test]
    fn r3_03_part_groups_change_atomically_and_never_panic() {
        let mut p = Publisher::new(ALLP, false).unwrap();
        published(&mut p, Delta::ALL, 1);
        p.target(Delta::GEOM, 2, &[]).unwrap();
        assert!(
            p.change_parts(&[Part::Rt], &[]).is_err(),
            "refused during a build"
        );
        assert!(p.enable_parts(&[Part::Segments]).is_err());
        let s = deliver_all(&mut p);
        assert!(
            p.drop_parts(&[Part::Rt]).is_err(),
            "refused during probation"
        );
        p.confirm(s.gen).unwrap();
        let d = p.drop_parts(&[Part::Rt]).unwrap().unwrap();
        assert!(d.version(Part::Rt).is_none() && d.version(Part::GlassMask).is_none());
        // A failed first frame rolls the drop back, part set included.
        let fb = p.fail(d.gen, Fail::Revert).unwrap();
        assert!(fb.snapshot.version(Part::Rt).is_some() && p.required().contains(&Part::Rt));
        let d = p.drop_parts(&[Part::Rt]).unwrap().unwrap();
        p.confirm(d.gen).unwrap();
        assert!(
            p.enable_parts(&[Part::GlassMask]).is_err(),
            "GlassMask needs Rt"
        );
        p.enable_parts(&[Part::Rt, Part::GlassMask]).unwrap();
        p.target(Delta::LIGHT, 3, &[]).unwrap();
        assert!(p.needed().contains(&Part::Rt));
        let s3 = deliver_all(&mut p);
        assert!(
            s3.version(Part::Rt) == Some(s3.gen) && s3.version(Part::GlassMask) == Some(s3.gen)
        );
    }

    #[test]
    fn r3_04_revert_after_undo_restores_the_history_position() {
        let mut w = World::new(synth(vec![tri(0, 0, -10.0, 1), tri(1, 2, 0.0, 5)]));
        w.edit(Edit::Move {
            id: 1,
            offset: [1.0, 0.0, 0.0],
        })
        .unwrap();
        let a = w.cur.clone();
        w.mark_published(w.cur.rev).unwrap();
        let (past_len, fut_len) = (w.past.len(), w.future.len());
        // Undo moves the published state into `future`; the undone build
        // fails; we return to A. (R3 searched only `past`.)
        w.undo().unwrap();
        let r = w.revert_to(a.rev).unwrap();
        assert_eq!(r.next.rev, a.rev);
        assert_eq!(w.cur.hit_digest(), a.hit_digest());
        assert_eq!((w.past.len(), w.future.len()), (past_len, fut_len));
        // The failed revision is in neither stack.
        assert!(w.redo().is_err());
        // Failed undo/redo leave the journal untouched.
        let mut z = World::new(synth(vec![tri(1, 0, 0.0, 1)]));
        let rev = z.cur.rev;
        assert!(z.undo().is_err() && z.redo().is_err());
        assert_eq!((z.cur.rev, z.past.len(), z.future.len()), (rev, 0, 0));
    }

    #[test]
    fn r3_07_fingerprints_cover_real_inputs_and_retry_is_explicit() {
        let a = synth(vec![tri(0, 0, -10.0, 1), tri(1, 2, 0.0, 5)]);
        let mut b = a.clone();
        b.resident = 1;
        for (part, same) in [
            (Part::Geometry, false),
            (Part::Segments, false),
            (Part::Rt, true),
            (Part::Shadow, true),
        ] {
            assert_eq!(
                a.part_fp(part) == b.part_fp(part),
                same,
                "resident {part:?}"
            );
        }
        let mut c = a.clone();
        c.terrain_floor = -5.0;
        assert_ne!(a.part_fp(Part::Shadow), c.part_fp(Part::Shadow));
        assert_ne!(a.part_fp(Part::Lighting), c.part_fp(Part::Lighting));
        assert_eq!(a.part_fp(Part::Material), c.part_fp(Part::Material));
        let mut d = a.clone();
        d.tris[1].p[0][0] += 0.25; // moves a vertex: normals and bounds change
        assert_ne!(a.part_fp(Part::Material), d.part_fp(Part::Material));
        assert_ne!(a.part_fp(Part::Segments), d.part_fp(Part::Segments));
        // Unchanged content under a declared GEOM delta: the try inherits all.
        let all: BTreeSet<Part> = ALL_PARTS.into_iter().collect();
        let mut p = Publisher::new(ALLP, true).unwrap();
        p.target(Delta::ALL, 1, &a.part_fps(&all)).unwrap();
        let s = deliver_all(&mut p);
        p.confirm(s.gen).unwrap();
        p.target(Delta::GEOM, 2, &a.part_fps(&all)).unwrap();
        assert!(p.needed().is_empty());
        // Retry on a probation commit is an error, never a silent Revert.
        let mut q = Publisher::new(ALLP, false).unwrap();
        published(&mut q, Delta::ALL, 1);
        q.target(Delta::GEOM, 2, &[]).unwrap();
        let s2 = deliver_all(&mut q);
        assert!(q.fail(s2.gen, Fail::Retry).is_err());
        assert_eq!(
            q.in_probation(),
            Some(s2.gen),
            "state unchanged by the refused Retry"
        );
        assert!(q.fail(s2.gen, Fail::Revert).is_ok());
    }
    // ---- R5: C06-R4 counterexamples ----

    #[test]
    fn r4_01_forfeited_commit_has_a_defined_failure_exit() {
        let mut p = Publisher::new(ALLP, false).unwrap();
        published(&mut p, Delta::ALL, 1);
        p.target(Delta::GEOM, 2, &[]).unwrap();
        let s2 = deliver_all(&mut p);
        pr(&mut p, Pressure::L1, false);
        let _ = p.take_retired();
        // C06 example: s3 started before s2 is confirmed -> refused now.
        assert!(p.target(Delta::LIGHT, 3, &[]).is_err());
        assert!(
            p.lkg().is_none(),
            "the unconfirmed s2 is never the last good one"
        );
        // s2's frame fails (Sticky): no rollback target, explicit rebuild exit.
        assert!(p.fail(s2.gen, Fail::Revert).is_err());
        assert!(p.needs_rebuild() && p.forfeited().is_none());
        p.target(Delta::LIGHT, 4, &[]).unwrap();
        assert_eq!(p.needed().len(), 7, "rebuild every part");
        let s4 = deliver_all(&mut p);
        p.confirm(s4.gen).unwrap();
        assert!(!p.needs_rebuild() && p.lkg() == Some(&s4));
        // First commit failing is the same exit.
        let mut q = Publisher::new(ALLP, false).unwrap();
        q.target(Delta::ALL, 1, &[]).unwrap();
        let f = deliver_all(&mut q);
        assert!(q.fail(f.gen, Fail::Revert).is_err() && q.needs_rebuild());
        assert!(
            q.take_retired().is_empty(),
            "R8 (C06-R7-02): nothing handed over at fail; quarantined"
        );
    }

    #[test]
    fn r4_03_mark_published_binds_the_confirmed_revision() {
        let mut w = World::new(synth(vec![tri(0, 0, -10.0, 1), tri(1, 2, 0.0, 5)]));
        w.edit(Edit::Move {
            id: 1,
            offset: [1.0, 0.0, 0.0],
        })
        .unwrap();
        let a = w.cur.clone();
        // The world edits ahead before the commit built from `a` is confirmed.
        w.edit(Edit::Move {
            id: 1,
            offset: [2.0, 0.0, 0.0],
        })
        .unwrap();
        w.edit(Edit::Remove { id: 1 }).unwrap();
        w.mark_published(a.rev).unwrap();
        let r = w.revert_to(a.rev).unwrap();
        assert_eq!(r.next.hit_digest(), a.hit_digest());
        // History position of `a`: one step back to the original, two forward.
        w.redo().unwrap();
        w.redo().unwrap();
        assert!(w.redo().is_err());
        assert!(w.mark_published(999).is_err());
        // diff sees residency and terrain changes.
        let x = synth(vec![tri(1, 0, 0.0, 1)]);
        let mut y = x.clone();
        y.resident = 2;
        assert_eq!(diff(&x, &y).1, Delta::RESIDENT);
        let mut z = x.clone();
        z.terrain_floor = -3.0;
        assert_eq!(diff(&x, &z).1, Delta::ALL);
    }

    #[test]
    fn r4_07_glassmask_needs_rt_and_first_snapshot_is_all_fresh() {
        assert!(Publisher::new(&[Part::Geometry, Part::GlassMask], false).is_err());
        let mut p = Publisher::new(ALLP, false).unwrap();
        p.target(Delta::LIGHT, 1, &[]).unwrap();
        let s = deliver_all(&mut p);
        assert!(
            s.parts.iter().all(|&(_, v)| v == s.gen),
            "first snapshot: every part delivered by it"
        );
        let (g, vv, parts) = s.mirror();
        assert!(
            g > 0
                && vv.iter().all(|&x| x > 0)
                && parts[..7].iter().all(|&x| x == g)
                && parts[7] == 0
        );
    }
    // ---- R6: C06-R5 counterexamples ----

    #[test]
    fn r5_01_late_success_never_confirms_a_failed_generation() {
        let mut p = Publisher::new(ALLP, false).unwrap();
        p.target(Delta::ALL, 1, &[]).unwrap();
        let s1 = deliver_all(&mut p);
        // Frame A fails first (first commit, no LKG) ...
        assert!(p.fail(s1.gen, Fail::Revert).is_err());
        // ... frame B of the same generation succeeds late.
        assert!(p.confirm(s1.gen).is_err());
        assert!(
            p.snapshot().is_none() && p.lkg().is_none(),
            "nothing shown, nothing good"
        );
        // Same with a forfeited commit.
        let mut q = Publisher::new(ALLP, false).unwrap();
        published(&mut q, Delta::ALL, 1);
        q.target(Delta::GEOM, 2, &[]).unwrap();
        let s2 = deliver_all(&mut q);
        pr(&mut q, Pressure::L1, false);
        assert!(q.fail(s2.gen, Fail::Revert).is_err());
        assert!(q.confirm(s2.gen).is_err());
        assert!(q.rollback_to_lkg().is_err());
    }

    #[test]
    fn r5_02_rebuild_reuses_nothing_from_the_failed_snapshot() {
        let a = synth(vec![tri(0, 0, -10.0, 1), tri(1, 2, 0.0, 5)]);
        let all: BTreeSet<Part> = ALL_PARTS.into_iter().collect();
        let mut p = Publisher::new(ALLP, true).unwrap();
        p.target(Delta::ALL, 1, &a.part_fps(&all)).unwrap();
        let s1 = deliver_all(&mut p);
        assert!(p.fail(s1.gen, Fail::Revert).is_err());
        // Same content, same fingerprints: every part must still be rebuilt.
        p.target(Delta::GEOM, 1, &a.part_fps(&all)).unwrap();
        assert_eq!(p.needed().len(), 7);
        // The rebuild build fails: no Fallback, frames stay stopped.
        let (g, _) = p.building().unwrap();
        assert!(p.fail(g, Fail::Revert).is_err());
        assert!(p.snapshot().is_none() && p.needs_rebuild());
        p.target(Delta::GEOM, 1, &a.part_fps(&all)).unwrap();
        let s3 = deliver_all(&mut p);
        let _ = p.take_retired();
        p.confirm(s3.gen).unwrap();
        assert!(!p.needs_rebuild() && p.snapshot() == Some(&s3));
    }

    #[test]
    fn r5_03_part_changes_share_the_gate_and_confirm_validates_first() {
        let mut p = Publisher::new(ALLP, false).unwrap();
        published(&mut p, Delta::ALL, 1);
        p.target(Delta::GEOM, 2, &[]).unwrap();
        let s2 = deliver_all(&mut p);
        pr(&mut p, Pressure::L1, false);
        assert!(
            p.drop_parts(&[Part::Rt]).is_err(),
            "forfeited and unconfirmed: queued, not published"
        );
        assert!(p.confirm(Gen(99)).is_err());
        assert_eq!(
            p.forfeited(),
            Some(s2.gen),
            "a wrong confirm changes nothing"
        );
        p.confirm(s2.gen).unwrap();
        assert!(p.drop_parts(&[Part::Rt]).is_ok());
    }

    #[test]
    fn r5_05_pinned_revision_survives_undo_and_branch() {
        let mut w = World::new(synth(vec![tri(0, 0, -10.0, 1), tri(1, 2, 0.0, 5)]));
        w.edit(Edit::Move {
            id: 1,
            offset: [1.0, 0.0, 0.0],
        })
        .unwrap();
        let r2 = w.cur.clone();
        w.pin(r2.rev).unwrap(); // commit made from r2
        w.undo().unwrap();
        w.edit(Edit::Paint {
            from: [1, 0, 0, 1],
            to: [7, 0, 0],
        })
        .unwrap(); // branch clears future
        assert!(w.future.is_empty());
        w.mark_published(r2.rev).unwrap();
        let r = w.revert_to(r2.rev).unwrap();
        assert_eq!(r.next.hit_digest(), r2.hit_digest());
    }

    #[test]
    fn r5_06_shared_paint_undo_lists_static_receivers() {
        let a = synth(vec![tri(1, 0, 0.0, 5), tri(0, 1, 900.0, 5)]);
        let mut w = World::new(a);
        let r = w
            .edit(Edit::Paint {
                from: [5, 0, 0, 1],
                to: [8, 0, 0],
            })
            .unwrap();
        assert!(r
            .impact
            .iter()
            .any(|i| i.owner == 0 && i.effect == Effect::Main));
        let u = w.undo().unwrap();
        let far = u
            .impact
            .iter()
            .find(|i| i.owner == 0 && i.effect == Effect::Main)
            .expect("static receiver listed");
        assert!(
            far.bounds[0] <= 900.0 && far.bounds[3] >= 901.0,
            "bounds cover the far static user"
        );
        let rd = w.redo().unwrap();
        assert!(rd
            .impact
            .iter()
            .any(|i| i.owner == 0 && i.effect == Effect::Main));
    }
    // ---- R7: C06-R6 counterexamples ----

    #[test]
    fn r6_01_pressure_while_rollback_pending_keeps_the_target() {
        let mut p = Publisher::new(ALLP, false).unwrap();
        let s1 = published(&mut p, Delta::ALL, 1);
        p.target(Delta::GEOM, 2, &[]).unwrap();
        let s2 = deliver_all(&mut p);
        // C01 said Rollback; before fail() runs, pressure arrives.
        let handed = pr(&mut p, Pressure::L1, true);
        assert!(handed.is_empty(), "standby (S1 parts) kept");
        assert_eq!(p.in_probation(), Some(s2.gen));
        let fb = p.fail(s2.gen, Fail::Revert).unwrap();
        assert_eq!(fb.snapshot.parts, s1.parts, "rollback to S1 still possible");
        assert!(!p.needs_rebuild());
        // Control: without a pending rollback the old behaviour stays.
        p.target(Delta::GEOM, 3, &[]).unwrap();
        deliver_all(&mut p);
        assert_eq!(pr(&mut p, Pressure::L1, false).len(), 7);
    }

    #[test]
    fn r6_05_rebuild_then_pressure_then_confirm_retires_the_quarantine_once() {
        let mut p = Publisher::new(ALLP, false).unwrap();
        published(&mut p, Delta::ALL, 1);
        p.target(Delta::GEOM, 2, &[]).unwrap();
        let s2 = deliver_all(&mut p);
        let _ = pr(&mut p, Pressure::L1, false);
        let _ = p.take_retired();
        assert!(p.fail(s2.gen, Fail::Revert).is_err()); // quarantine S2's parts
        p.target(Delta::LIGHT, 3, &[]).unwrap();
        let s3 = deliver_all(&mut p);
        let _ = pr(&mut p, Pressure::L1, false); // path B: pressure before confirm
        let _ = p.take_retired();
        p.confirm(s3.gen).unwrap();
        let r = p.take_retired();
        let q: Vec<Retired> = r.iter().copied().filter(|x| x.gen == s2.gen).collect();
        assert_eq!(
            q.len(),
            7,
            "S2 quarantine retired exactly once via the forfeited path"
        );
        assert!(!p.needs_rebuild() && p.lkg() == Some(&s3));
        assert!(p.take_retired().is_empty());
    }

    #[test]
    fn r6_jc03_confirmed_commit_failure_has_an_exit() {
        let mut p = Publisher::new(ALLP, false).unwrap();
        let s1 = published(&mut p, Delta::ALL, 1);
        p.target(Delta::GEOM, 2, &[]).unwrap(); // a build depending on S1
        assert!(
            p.fail(s1.gen, Fail::Revert).is_err(),
            "Sticky on a confirmed commit: rebuild exit"
        );
        assert!(p.needs_rebuild() && p.snapshot().is_none() && p.lkg().is_none());
        assert!(p.building().is_none(), "dependent build cancelled");
        assert!(p.confirm(s1.gen).is_err());
        p.target(Delta::LIGHT, 3, &[]).unwrap();
        assert_eq!(p.needed().len(), 7);
        let s3 = deliver_all(&mut p);
        p.confirm(s3.gen).unwrap();
        assert_eq!(
            p.take_retired().iter().filter(|r| r.gen == s1.gen).count(),
            7
        );
    }
    // ---- R8: C06-R7 counterexamples and JC-R7-03 enumeration ----

    #[test]
    fn r7_02_no_backup_failure_hands_nothing_then_each_part_once() {
        // Trajectory 1: first commit fails.
        let mut p = Publisher::new(ALLP, false).unwrap();
        p.target(Delta::ALL, 1, &[]).unwrap();
        let s1 = deliver_all(&mut p);
        assert!(p.fail(s1.gen, Fail::Revert).is_err());
        assert!(
            p.take_retired().is_empty(),
            "drained right after fail: 0 items"
        );
        p.target(Delta::ALL, 2, &[]).unwrap();
        let s2 = deliver_all(&mut p);
        p.confirm(s2.gen).unwrap();
        let r = p.take_retired();
        assert_eq!(r.iter().filter(|x| x.gen == s1.gen).count(), 7);
        assert_eq!(r.len(), 7, "each failed part exactly once");
        // Trajectory 2: forfeited S2 fails, rebuilt S3 fails on its first
        // frame without pressure, S4 succeeds.
        let mut q = Publisher::new(ALLP, false).unwrap();
        published(&mut q, Delta::ALL, 1);
        q.target(Delta::GEOM, 2, &[]).unwrap();
        let t2 = deliver_all(&mut q);
        let _ = pr(&mut q, Pressure::L1, false);
        let _ = q.take_retired(); // S1 standby
        assert!(q.fail(t2.gen, Fail::Revert).is_err());
        assert!(q.take_retired().is_empty());
        q.target(Delta::LIGHT, 3, &[]).unwrap();
        let t3 = deliver_all(&mut q);
        assert!(q.fail(t3.gen, Fail::Revert).is_err());
        assert!(
            q.take_retired().is_empty(),
            "S3 parts quarantined, not handed early"
        );
        q.target(Delta::LIGHT, 4, &[]).unwrap();
        let t4 = deliver_all(&mut q);
        q.confirm(t4.gen).unwrap();
        let r = q.take_retired();
        let mut keys: Vec<(Part, Gen)> = r.iter().map(|x| (x.part, x.gen)).collect();
        keys.sort();
        let n = keys.len();
        keys.dedup();
        assert_eq!(n, keys.len(), "no part handed twice");
        assert_eq!(r.iter().filter(|x| x.gen == t2.gen).count(), 7);
        assert_eq!(r.iter().filter(|x| x.gen == t3.gen).count(), 7);
    }

    #[test]
    fn r7_03_frame_binding_closure() {
        let mut p = Publisher::new(ALLP, false).unwrap();
        let s = published(&mut p, Delta::ALL, 1);
        let all: Vec<(u64, Part, Gen)> = s.parts.iter().map(|&(q, g)| (7, q, g)).collect();
        check_frame(&s, 7, &all, true).unwrap();
        assert!(check_frame(&s, 7, &[], true).is_err(), "empty frame");
        let no_geo: Vec<_> = all
            .iter()
            .copied()
            .filter(|u| u.1 != Part::Geometry)
            .collect();
        assert!(
            check_frame(&s, 7, &no_geo, true).is_err(),
            "missing core geometry"
        );
        let no_rt: Vec<_> = all.iter().copied().filter(|u| u.1 != Part::Rt).collect();
        assert!(
            check_frame(&s, 7, &no_rt, true).is_err(),
            "GlassMask bound, Rt skipped"
        );
        assert!(
            check_frame(&s, 7, &no_rt, false).is_err(),
            "RT off but GlassMask bound"
        );
        let rt_off: Vec<_> = all
            .iter()
            .copied()
            .filter(|u| u.1 != Part::Rt && u.1 != Part::GlassMask)
            .collect();
        check_frame(&s, 7, &rt_off, false).unwrap();
        let mut two = all.clone();
        two[0].0 = 8;
        assert!(
            check_frame(&s, 7, &two, true).is_err(),
            "two tickets spliced"
        );
        assert!(check_frame(&s, 8, &all, true).is_err(), "foreign ticket");
    }

    /// JC-R7-03: every Publisher event sequence of length <= 5 from a
    /// confirmed start. Invariants after each step: no panic; each (part,
    /// gen) handed over at most once; the shown snapshot and the LKG are
    /// never handed over; a failed generation is never the LKG; no snapshot
    /// is shown while a rebuild is needed; quiescent => quarantine empty.
    #[test]
    fn jc_r7_03_event_enumeration() {
        fn step(p: &mut Publisher, rev: &mut u64, e: u8) {
            *rev += 1;
            let cur = p
                .in_probation()
                .or(p.forfeited())
                .or(p.snapshot().map(|s| s.gen));
            match e {
                0 | 1 => {
                    let d = if e == 0 { Delta::GEOM } else { Delta::LIGHT };
                    if p.target(d, *rev, &[]).is_ok() {
                        let (g, vv) = p.building().unwrap();
                        for part in p.needed() {
                            p.deliver(g, part, vv).unwrap();
                        }
                        p.commit();
                    }
                }
                2 => {
                    if let Some(g) = p.in_probation().or(p.forfeited()) {
                        let _ = p.confirm(g);
                    }
                }
                3 => {
                    if let Some(g) = cur {
                        let _ = p.fail(g, Fail::Revert);
                    }
                }
                4 => {
                    let _ = pr(p, Pressure::L1, false);
                }
                5 => {
                    let _ = pr(p, Pressure::L2, true);
                }
                7 => {
                    if let Some(st) = &p.settling {
                        let g = st.gen;
                        let _ = p.settle(g);
                    }
                }
                _ => {
                    if p.required().contains(&Part::Rt) {
                        let _ = p.change_parts(&[Part::Rt], &[]);
                    } else {
                        let _ = p.change_parts(&[], &[Part::Rt, Part::GlassMask]);
                    }
                }
            }
        }
        let mut sequences = 0u64;
        for (settle, events) in [(false, 7u32), (true, 8u32)] {
            for len in 1..=5u32 {
                for code in 0..events.pow(len) {
                    let mut p = if settle {
                        Publisher::new_settling(ALLP, false).unwrap()
                    } else {
                        Publisher::new(ALLP, false).unwrap()
                    };
                    let s0 = published(&mut p, Delta::ALL, 1);
                    if settle {
                        p.settle(s0.gen).unwrap();
                    }
                    let mut handed: BTreeSet<(Part, Gen)> = BTreeSet::new();
                    let mut rev = 1;
                    let mut c = code;
                    for _ in 0..len {
                        let e = (c % events) as u8;
                        c /= events;
                        step(&mut p, &mut rev, e);
                        let roots: BTreeSet<(Part, Gen)> = Publisher::roots_of(&p)
                            .into_iter()
                            .map(|(q, g, _)| (q, g))
                            .collect();
                        for r in p.take_retired() {
                            assert!(
                                !roots.contains(&(r.part, r.gen)),
                                "seq {code}/{len}: {r:?} handed while still a root (JC-R8-02)"
                            );
                            assert!(
                                handed.insert((r.part, r.gen)),
                                "seq {code}/{len}: {r:?} handed twice"
                            );
                        }
                        if let Some(s) = p.snapshot() {
                            for pv in &s.parts {
                                assert!(
                                    !handed.contains(pv),
                                    "seq {code}/{len}: shown part {pv:?} handed over"
                                );
                            }
                        }
                        if let Some(l) = p.lkg() {
                            assert!(
                                !p.failed.contains(&l.gen),
                                "seq {code}/{len}: failed gen is LKG"
                            );
                            for pv in &l.parts {
                                assert!(
                                    !handed.contains(pv),
                                    "seq {code}/{len}: LKG part {pv:?} handed over"
                                );
                            }
                        }
                        if p.needs_rebuild() {
                            // Only the rebuild's own probation commit may be shown,
                            // and every part in it must be fresh (no quarantined
                            // version reaches a frame).
                            if let Some(sn) = p.snapshot() {
                                assert_eq!(
                                    p.in_probation().or(p.forfeited()),
                                    Some(sn.gen),
                                    "seq {code}/{len}: non-probation snapshot shown during rebuild"
                                );
                                assert!(
                                    sn.parts.iter().all(|&(_, g)| g == sn.gen),
                                    "seq {code}/{len}: rebuild shows an inherited part"
                                );
                            }
                        }
                    }
                    if !p.needs_rebuild()
                        && p.in_probation().is_none()
                        && p.forfeited().is_none()
                        && p.settling.is_none()
                    {
                        assert!(
                            p.quarantine.is_empty(),
                            "seq {code}/{len}: quarantine left after quiescence"
                        );
                    }
                    let _ = s0;
                    sequences += 1;
                }
            }
        }
        assert_eq!(
            sequences,
            (7 + 49 + 343 + 2401 + 16807) + (8 + 64 + 512 + 4096 + 32768)
        );
        println!("JC-R7-03: {sequences} sequences, invariants held");
    }
    // ---- R9: C06-R8-03, JC-R8-01/02 ----

    #[test]
    fn r9_01_handover_is_two_phase_and_the_ledger_is_the_only_gate() {
        let mut p = Publisher::new(ALLP, false).unwrap();
        let s1 = published(&mut p, Delta::ALL, 1);
        p.target(Delta::GEOM, 2, &[]).unwrap();
        let s2 = deliver_all(&mut p);
        // Proposing changes nothing (ledger may refuse: rollback owed).
        let h = p.propose_forfeit().unwrap();
        assert_eq!(h.items().len(), 7);
        assert_eq!(p.in_probation(), Some(s2.gen));
        assert!(p.take_retired().is_empty());
        // Ledger refused -> no apply; the rollback still works.
        let fb = p.fail(s2.gen, Fail::Revert).unwrap();
        assert_eq!(fb.snapshot.parts, s1.parts);
        // The old proposal is now stale.
        assert!(p.apply_forfeit(h).is_err());
        assert_eq!(
            p.take_retired().len(),
            7,
            "S2's fresh parts, from the rollback"
        );
        // A proposal from another publisher is refused.
        let mut q = Publisher::new(ALLP, false).unwrap();
        published(&mut q, Delta::ALL, 1);
        q.target(Delta::GEOM, 2, &[]).unwrap();
        deliver_all(&mut q);
        p.target(Delta::GEOM, 3, &[]).unwrap();
        let s3 = deliver_all(&mut p);
        let foreign = q.propose_forfeit().unwrap();
        assert!(p.apply_forfeit(foreign).is_err());
        assert_eq!(p.in_probation(), Some(s3.gen), "unchanged");
        // Valid: applied once; a second apply of the same proposal is refused.
        let h3 = p.propose_forfeit().unwrap();
        p.apply_forfeit(h3.clone()).unwrap();
        assert_eq!(p.take_retired().len(), 7);
        assert!(p.apply_forfeit(h3).is_err());
        // L2 cancels a build independently.
        p.confirm(s3.gen).unwrap();
        p.target(Delta::LIGHT, 4, &[]).unwrap();
        let (g, vv) = p.building().unwrap();
        p.deliver(g, Part::Shadow, vv).unwrap();
        assert_eq!(
            p.cancel_build(),
            vec![Retired {
                part: Part::Shadow,
                gen: g
            }]
        );
    }

    #[test]
    fn jc_r9_01_late_same_generation_error_after_confirm() {
        // Default mode (R9 semantics): G2 confirmed by F2, standby retired;
        // F3 of G2 fails later -> no rollback target (negative control).
        let mut p = Publisher::new(ALLP, false).unwrap();
        let g1 = published(&mut p, Delta::ALL, 1);
        p.target(Delta::GEOM, 2, &[]).unwrap();
        let g2 = deliver_all(&mut p);
        p.confirm(g2.gen).unwrap();
        assert_eq!(p.take_retired().len(), 7, "G1 standby already handed over");
        assert!(
            p.fail(g2.gen, Fail::Revert).is_err(),
            "default: late error is a rebuild, G1 gone"
        );
        // Settle mode (JC-R9-02): the standby waits for settle().
        let mut q = Publisher::new_settling(ALLP, false).unwrap();
        q.target(Delta::ALL, 1, &[]).unwrap();
        let h1 = deliver_all(&mut q);
        q.confirm(h1.gen).unwrap();
        q.settle(h1.gen).unwrap();
        q.target(Delta::GEOM, 2, &[]).unwrap();
        let h2 = deliver_all(&mut q);
        q.confirm(h2.gen).unwrap();
        assert!(
            q.take_retired().is_empty(),
            "standby held during the settle window"
        );
        assert!(
            q.target(Delta::LIGHT, 3, &[]).is_err(),
            "no new edit while settling"
        );
        let fb = q.fail(h2.gen, Fail::Revert).unwrap();
        assert_eq!(
            fb.snapshot.parts, h1.parts,
            "rolled back to G1, zero rebuild"
        );
        assert!(fb.snapshot.gen > h2.gen);
        let r = q.take_retired();
        assert_eq!(r.len(), 7);
        assert!(
            r.iter().all(|x| x.gen == h2.gen),
            "only G2's fresh parts retired"
        );
        assert!(q.confirm(h2.gen).is_err());
        // Clean settle path.
        q.target(Delta::LIGHT, 4, &[]).unwrap();
        let h4 = deliver_all(&mut q);
        q.confirm(h4.gen).unwrap();
        assert!(q.take_retired().is_empty());
        q.settle(h4.gen).unwrap();
        assert_eq!(
            q.take_retired().len(),
            2,
            "Shadow and Lighting of the re-epoched G1"
        );
        let _ = g1;
    }

    #[test]
    fn jc_r8_01_every_physical_role_must_be_bound() {
        let mut p = Publisher::new(ALLP, false).unwrap();
        let s = published(&mut p, Delta::ALL, 1);
        let roles: Vec<(Part, &[&str])> = s
            .parts
            .iter()
            .map(|&(q, _)| {
                (
                    q,
                    if q == Part::Rt {
                        &["blas", "hits"][..]
                    } else {
                        &["main"][..]
                    },
                )
            })
            .collect();
        let full: Vec<(u64, Part, &str, Gen)> = s
            .parts
            .iter()
            .flat_map(|&(q, g)| {
                if q == Part::Rt {
                    vec![(5, q, "blas", g), (5, q, "hits", g)]
                } else {
                    vec![(5, q, "main", g)]
                }
            })
            .collect();
        check_frame_roles(&s, 5, &full, &roles, true).unwrap();
        let only_blas: Vec<_> = full.iter().copied().filter(|u| u.2 != "hits").collect();
        assert!(
            check_frame_roles(&s, 5, &only_blas, &roles, true).is_err(),
            "Rt bound through BLAS only, hit table missing"
        );
        let mut stale = full.clone();
        let i = stale.iter().position(|u| u.2 == "hits").unwrap();
        stale[i].3 = Gen(99);
        assert!(
            check_frame_roles(&s, 5, &stale, &roles, true).is_err(),
            "old hit table swapped in"
        );
        let mut twice = full.clone();
        twice.push(twice[i]);
        assert!(
            check_frame_roles(&s, 5, &twice, &roles, true).is_err(),
            "a role bound twice"
        );
        let mut odd = full.clone();
        odd.push((
            5,
            Part::Geometry,
            "secret",
            s.version(Part::Geometry).unwrap(),
        ));
        assert!(
            check_frame_roles(&s, 5, &odd, &roles, true).is_err(),
            "undeclared role"
        );
    }
}
