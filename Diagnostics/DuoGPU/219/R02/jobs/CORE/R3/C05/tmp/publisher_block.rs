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
    Fp { a, b, len: bytes.len() as u64 }
}

/// Why a build or a probation commit failed (the only keep-old entry).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Fail {
    /// Keep the edit pending; the next `target` rebuilds everything dirty.
    Retry,
    /// The caller returns the world to the published revision.
    Revert,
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
}

impl Publisher {
    /// RT off: leave out Rt and GlassMask. Arm A: leave out GlassMask and
    /// Segments. `fp_inherit` turns on the JC-R2-01 parallel try.
    pub fn new(required: &[Part], fp_inherit: bool) -> Result<Self, String> {
        let required: BTreeSet<Part> = required.iter().copied().collect();
        if required.is_empty() {
            return Err("publisher needs at least one part".into());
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
        })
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
        if let Some(p) = &self.probation {
            return Err(format!("probation commit {} not confirmed or failed", p.snap.gen.0));
        }
        let d = if d.0 == 0 || d.0 & !Delta::ALL.0 != 0 || self.current.is_none() {
            Delta::ALL
        } else {
            d
        };
        if let Some(b) = self.building.take() {
            self.retired.extend(b.got.iter().map(|&part| Retired { part, gen: b.gen }));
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
                let same = self.fp_inherit && given.get(p).is_some_and(|f| self.fps.get(p) == Some(f));
                !published || (dirty && !same)
            })
            .collect();
        self.building = Some(Build { gen, vv, rev, needed, got: BTreeSet::new(), fps: given });
        Ok(gen)
    }
    pub fn needed(&self) -> Vec<Part> {
        self.building.as_ref().map_or(vec![], |b| b.needed.difference(&b.got).copied().collect())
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
        let stale = |why| Err(Stale { gen: g, building, part: p, why });
        let Some(b) = self.building.as_mut() else { return stale("no build in progress") };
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
                    None => unreachable!("target() marks unpublished parts as needed"),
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
        let fresh = b.got.iter().map(|&part| Retired { part, gen: b.gen }).collect();
        let fps_before = self.fps.clone();
        for p in &b.got {
            match b.fps.get(p) {
                Some(f) => self.fps.insert(*p, *f),
                None => self.fps.remove(p),
            };
        }
        let s = Snapshot { gen: b.gen, vv: b.vv, rev: b.rev, parts };
        self.current = Some(s.clone());
        self.probation = Some(Probation { snap: s.clone(), standby, fresh, fps_before });
        self.pending = Delta::NONE;
        Some(s)
    }
    /// A frame that used the probation snapshot completed without error:
    /// it becomes the LKG and the replaced versions are retired.
    pub fn confirm(&mut self, g: Gen) -> Result<(), String> {
        match self.probation.take() {
            Some(p) if p.snap.gen == g => {
                self.retired.extend(p.standby);
                self.lkg = Some(p.snap);
                self.lkg_intact = true;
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
        if self.building.as_ref().is_some_and(|b| b.gen == g) {
            let b = self.building.take().expect("checked");
            self.retired.extend(b.got.iter().map(|&part| Retired { part, gen: b.gen }));
            let snapshot = self.current.clone().ok_or("build failed before anything was published")?;
            let revert_world_to = match kind {
                Fail::Retry => None,
                Fail::Revert => {
                    self.pending = Delta::NONE;
                    Some(snapshot.rev)
                }
            };
            return Ok(Fallback { snapshot, revert_world_to });
        }
        if self.probation.as_ref().is_some_and(|p| p.snap.gen == g) {
            let lkg = match (&self.lkg, self.lkg_intact) {
                (Some(l), true) => l.clone(),
                _ => return Err(format!("probation {} failed with no intact LKG", g.0)),
            };
            let p = self.probation.take().expect("checked");
            self.retired.extend(p.fresh);
            self.fps = p.fps_before;
            let gen = self.bump();
            let mut vv = Vv::default();
            for dom in Delta::ALL.domains() {
                let v = self.counters.get(dom) + 1;
                self.counters.set(dom, v);
                vv.set(dom, v);
            }
            let s = Snapshot { gen, vv, rev: lkg.rev, parts: lkg.parts.clone() };
            self.current = Some(s.clone());
            self.lkg = Some(s.clone());
            self.pending = Delta::NONE;
            return Ok(Fallback { snapshot: s, revert_world_to: Some(lkg.rev) });
        }
        Err(format!("fail {}: neither the build nor the probation commit", g.0))
    }
    /// Tiered pressure. Published parts are never retired here (C06-R2-02).
    pub fn pressure(&mut self, level: Pressure) {
        if let Some(p) = self.probation.as_mut() {
            self.retired.append(&mut p.standby);
            self.lkg_intact = false;
        }
        if level >= Pressure::L2 {
            if let Some(b) = self.building.take() {
                self.retired.extend(b.got.iter().map(|&part| Retired { part, gen: b.gen }));
            }
        }
    }
    /// Atomic removal with dependency closure (Rt takes GlassMask along).
    /// Works before the first commit. With a published snapshot: one new
    /// gen, same vv, the build in progress is superseded (edit stays
    /// pending). Refused during probation.
    pub fn drop_parts(&mut self, parts: &[Part]) -> Result<Option<Snapshot>, String> {
        let mut set: BTreeSet<Part> = parts.iter().copied().collect();
        if set.contains(&Part::Rt) {
            set.insert(Part::GlassMask);
        }
        set.retain(|p| self.required.contains(p));
        if set.is_empty() || set.len() == self.required.len() {
            return Err("nothing to drop, or every part".into());
        }
        if self.probation.is_some() {
            return Err("drop during probation: confirm or fail first".into());
        }
        if let Some(b) = self.building.take() {
            self.retired.extend(b.got.iter().map(|&part| Retired { part, gen: b.gen }));
        }
        for p in &set {
            self.required.remove(p);
            self.fps.remove(p);
        }
        let Some(s) = self.current.clone() else { return Ok(None) };
        let gen = self.bump();
        let mut keep = vec![];
        for (p, v) in s.parts {
            if set.contains(&p) {
                self.retired.push(Retired { part: p, gen: v });
            } else {
                keep.push((p, v));
            }
        }
        let n = Snapshot { gen, vv: s.vv, rev: s.rev, parts: keep };
        self.current = Some(n.clone());
        self.lkg = Some(n.clone());
        Ok(Some(n))
    }
    /// Require parts again (RT back on). They are built by the next target.
    pub fn enable_parts(&mut self, parts: &[Part]) {
        self.required.extend(parts.iter().copied());
    }
    /// The published snapshot. Freeze one copy per frame.
    pub fn snapshot(&self) -> Option<&Snapshot> {
        self.current.as_ref()
    }
    pub fn lkg(&self) -> Option<&Snapshot> {
        self.lkg.as_ref().filter(|_| self.lkg_intact)
    }
    pub fn in_probation(&self) -> Option<Gen> {
        self.probation.as_ref().map(|p| p.snap.gen)
    }
    #[must_use = "hand every entry to Ledger::retire; nothing is freed here"]
    pub fn take_retired(&mut self) -> Vec<Retired> {
        std::mem::take(&mut self.retired)
    }
}

/// Every resource a frame bound must match the frame's snapshot; every part
/// of the snapshot is either bound or explicitly skipped this frame (user
/// switched RT off temporarily). Skipped parts must exist and not be bound.
pub fn check_frame(s: &Snapshot, used: &[(Part, Gen)], skipped: &[Part]) -> Result<(), String> {
    let mut seen = BTreeSet::new();
    for &(p, g) in used {
        if skipped.contains(&p) {
            return Err(format!("frame of gen {}: {p:?} both bound and skipped", s.gen.0));
        }
        match s.version(p) {
            Some(v) if v == g => {
                if !seen.insert(p) {
                    return Err(format!("frame of gen {}: {p:?} bound twice", s.gen.0));
                }
            }
            Some(v) => return Err(format!("frame of gen {}: {p:?} used {} not {}", s.gen.0, g.0, v.0)),
            None => return Err(format!("frame of gen {}: {p:?} not in snapshot", s.gen.0)),
        }
    }
    for p in skipped {
        if s.version(*p).is_none() {
            return Err(format!("frame of gen {}: skipped {p:?} not in snapshot", s.gen.0));
        }
        seen.insert(*p);
    }
    match s.parts.iter().find(|(p, _)| !seen.contains(p)) {
        Some((p, _)) => Err(format!("frame of gen {}: {p:?} not checked", s.gen.0)),
        None => Ok(()),
    }
}

