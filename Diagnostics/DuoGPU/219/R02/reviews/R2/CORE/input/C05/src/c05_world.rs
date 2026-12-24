//! C05 R2 (Duo 219 R02) · world edits, per-part versioned publish and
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

#[derive(Clone, Debug)]
struct Build {
    gen: Gen,
    vv: Vv,
    needed: BTreeSet<Part>,
    got: BTreeSet<Part>,
}

/// The single publisher. Render-thread only (not Sync by contract); C01
/// feeds it nothing but results of builds whose GPU work has completed.
#[derive(Debug)]
pub struct Publisher {
    required: BTreeSet<Part>,
    next_gen: u64,
    counters: Vv,
    committed: Option<Snapshot>,
    building: Option<Build>,
    retired: Vec<Retired>,
}

impl Publisher {
    /// RT off: leave out Rt and GlassMask. Arm A: leave out GlassMask and
    /// Segments. Empty sets are refused.
    pub fn new(required: &[Part]) -> Result<Self, String> {
        let required: BTreeSet<Part> = required.iter().copied().collect();
        if required.is_empty() {
            return Err("publisher needs at least one part".into());
        }
        Ok(Self {
            required,
            next_gen: 1,
            counters: Vv::default(),
            committed: None,
            building: None,
            retired: vec![],
        })
    }
    pub fn required(&self) -> &BTreeSet<Part> {
        &self.required
    }
    /// A new change. An uncommitted build is aborted first (its delivered
    /// parts are retired). The first target is always a full build.
    pub fn target(&mut self, d: Delta) -> Gen {
        if let Some(b) = self.building.take() {
            self.retire_build(b);
        }
        let d = if self.committed.is_none() {
            Delta::ALL
        } else {
            d
        };
        let gen = Gen(self.next_gen);
        self.next_gen += 1;
        let mut vv = self.committed.as_ref().map_or(Vv::default(), |s| s.vv);
        for dom in d.domains() {
            let v = self.counters.get(dom) + 1;
            self.counters.set(dom, v);
            vv.set(dom, v);
        }
        let have = self.committed.as_ref();
        let needed = self
            .required
            .iter()
            .copied()
            .filter(|p| p.deps().0 & d.0 != 0 || have.and_then(|s| s.version(*p)).is_none())
            .collect();
        self.building = Some(Build {
            gen,
            vv,
            needed,
            got: BTreeSet::new(),
        });
        gen
    }
    /// Parts the build in progress still has to deliver.
    pub fn needed(&self) -> Vec<Part> {
        self.building
            .as_ref()
            .map_or(vec![], |b| b.needed.difference(&b.got).copied().collect())
    }
    pub fn building(&self) -> Option<(Gen, Vv)> {
        self.building.as_ref().map(|b| (b.gen, b.vv))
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
            return stale("not the build in progress (superseded or aborted)");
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
    /// Failure, cancel or memory warning. Later deliveries for `g` are
    /// stale; delivered parts are retired; the committed snapshot stays.
    pub fn abort(&mut self, g: Gen) -> Result<(), String> {
        match self.building.take() {
            Some(b) if b.gen == g => {
                self.retire_build(b);
                Ok(())
            }
            other => {
                let at = other.as_ref().map(|b| b.gen);
                self.building = other;
                Err(format!("abort {}: build in progress is {at:?}", g.0))
            }
        }
    }
    fn retire_build(&mut self, b: Build) {
        self.retired
            .extend(b.got.iter().map(|&part| Retired { part, gen: b.gen }));
    }
    /// Switch only when every needed part arrived. Per-commit reconciliation:
    /// delivered ∪ inherited must equal the required set exactly.
    pub fn commit(&mut self) -> Option<Snapshot> {
        let b = self.building.as_ref()?;
        if b.got != b.needed {
            return None;
        }
        let b = self.building.take().expect("checked");
        let old = self.committed.take();
        let mut parts = vec![];
        for &p in &self.required {
            let v = if b.got.contains(&p) {
                b.gen
            } else {
                match old.as_ref().and_then(|s| s.version(p)) {
                    Some(v) => v,
                    None => {
                        unreachable!("target() marks parts missing from the snapshot as needed")
                    }
                }
            };
            parts.push((p, v));
        }
        if let Some(o) = old {
            for (p, v) in o.parts {
                if !parts.contains(&(p, v)) {
                    self.retired.push(Retired { part: p, gen: v });
                }
            }
        }
        let s = Snapshot {
            gen: b.gen,
            vv: b.vv,
            parts,
        };
        self.committed = Some(s.clone());
        Some(s)
    }
    /// The committed snapshot. Freeze one copy per frame.
    pub fn snapshot(&self) -> Option<&Snapshot> {
        self.committed.as_ref()
    }
    /// RT or a candidate fails at run time: stop requiring `p`. Takes effect
    /// as a new commit (new gen, same vv) so frames never see a snapshot
    /// change under the same number. Any build in progress is aborted.
    pub fn drop_part(&mut self, p: Part) -> Result<Snapshot, String> {
        if !self.required.contains(&p) || self.required.len() == 1 {
            return Err(format!("{p:?} not required or last part"));
        }
        let s = self.committed.clone().ok_or("nothing committed")?;
        if let Some(b) = self.building.take() {
            self.retire_build(b);
        }
        self.required.remove(&p);
        let gen = Gen(self.next_gen);
        self.next_gen += 1;
        let mut parts = s.parts.clone();
        if let Some(i) = parts.iter().position(|(q, _)| *q == p) {
            let (_, v) = parts.remove(i);
            self.retired.push(Retired { part: p, gen: v });
        }
        let n = Snapshot {
            gen,
            vv: s.vv,
            parts,
        };
        self.committed = Some(n.clone());
        Ok(n)
    }
    #[must_use = "hand every entry to Ledger::retire; nothing is freed here"]
    pub fn take_retired(&mut self) -> Vec<Retired> {
        std::mem::take(&mut self.retired)
    }
}

/// Every resource a frame bound must match the frame's snapshot, and every
/// part of the snapshot must be accounted for (no missing, no extra).
pub fn check_frame(s: &Snapshot, used: &[(Part, Gen)]) -> Result<(), String> {
    let mut seen = BTreeSet::new();
    for &(p, g) in used {
        match s.version(p) {
            Some(v) if v == g => {
                seen.insert(p);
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
    match s.parts.iter().find(|(p, _)| !seen.contains(p)) {
        Some((p, _)) => Err(format!("frame of gen {}: {p:?} not checked", s.gen.0)),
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
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Edit {
    Remove { id: u32 },
    Add { id: u32, src: u32, offset: [f32; 3] },
    Move { id: u32, offset: [f32; 3] },
    Relight { sun: [f32; 3], lights_changed: bool },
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
pub fn shadow_reach(h: f32, sun: [f32; 3]) -> Option<f32> {
    let len = (sun[0] * sun[0] + sun[1] * sun[1] + sun[2] * sun[2]).sqrt();
    if !(len > 0.0) || !h.is_finite() {
        return None;
    }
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
    if !owners.is_empty() || moved_static || from.hit_digest() != to.hit_digest() {
        delta = delta.union(Delta::GEOM);
        if owners.is_empty() {
            // Order or non-building content changed: no owner to bound it.
            geometry_impacts(from, 0, WHOLE, &mut impact);
        }
    }
    if from.sun != to.sun || from.lights != to.lights {
        delta = delta.union(Delta::LIGHT);
        light_impacts(&mut impact, "undo/redo relight");
    }
    (impact, delta)
}

#[derive(Clone, Debug)]
pub struct World {
    pub cur: Stream,
    past: Vec<Stream>,
    future: Vec<Stream>,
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
            Edit::Relight {
                sun,
                lights_changed,
            } => {
                let len = (sun[0] * sun[0] + sun[1] * sun[1] + sun[2] * sun[2]).sqrt();
                if !finite3(sun) || !(len > 0.0) {
                    return Err("relight: sun not finite or zero".into());
                }
                next.sun = sun.map(|x| x / len);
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
    pub geom: u64,
}

/// A full segment table: starts at 0, each segment begins where the last
/// ended, ends at the stream end, never straddles an owner boundary, and
/// every segment carries `geom`.
pub fn segments_cover(s: &Stream, geom: u64, segs: &[Seg]) -> Result<(), String> {
    let mut cursor = 0u64;
    for (i, g) in segs.iter().enumerate() {
        if g.geom != geom {
            return Err(format!(
                "segment {i}: geom {} with stream geom {geom}",
                g.geom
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
            _ => return Err(std::io::Error::other("no existing ancestor")),
        }
        if tail.iter().any(|t| {
            Path::new(t)
                .components()
                .any(|c| matches!(c, Component::ParentDir))
        }) {
            return Err(std::io::Error::other(".. below a missing folder"));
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
    })
}

#[cfg(test)]
mod tests {
    use super::*;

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
        }
    }
    fn effects(r: &Revision) -> BTreeSet<Effect> {
        r.impact.iter().map(|i| i.effect).collect()
    }
    fn inside(b: [f32; 6], o: [f32; 6]) -> bool {
        o[0] <= b[0] && o[1] <= b[1] && o[2] <= b[2] && o[3] >= b[3] && o[4] >= b[4] && o[5] >= b[5]
    }
    fn deliver_all(p: &mut Publisher) -> Snapshot {
        let (g, vv) = p.building().unwrap();
        for part in p.needed() {
            p.deliver(g, part, vv).unwrap();
        }
        p.commit().unwrap()
    }
    fn whole_table(s: &Stream, geom: u64) -> Vec<Seg> {
        let mut out: Vec<Seg> = vec![];
        for (i, t) in s.tris.iter().enumerate() {
            match out.last_mut() {
                Some(g) if s.tris[g.first as usize].owner == t.owner => g.count += 1,
                _ => out.push(Seg {
                    first: i as u32,
                    count: 1,
                    geom,
                }),
            }
        }
        out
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
    #[ignore = "needs C05_FIXTURE"]
    fn real_segments_cover_and_subset() {
        let s = fixture();
        let full = whole_table(&s, 1);
        assert_eq!(full.len(), 3);
        segments_cover(&s, 1, &full).unwrap();
        assert!(segments_cover(&s, 1, &[]).is_err(), "empty table");
        assert!(segments_cover(&s, 1, &full[..1]).is_err(), "missing tail");
        assert!(
            segments_cover(&s, 1, &[full[0], full[0], full[1], full[2]]).is_err(),
            "duplicate"
        );
        assert!(
            segments_cover(&s, 1, &[full[1], full[0], full[2]]).is_err(),
            "reorder"
        );
        assert!(segments_cover(&s, 2, &full).is_err(), "other geom version");
        let mut cross = full.clone();
        cross[0].count += 1;
        cross[1].first += 1;
        cross[1].count -= 1;
        assert!(segments_cover(&s, 1, &cross).is_err(), "straddles K06-340");
        visible_subset(&full, &[full[0], full[2]]).unwrap();
        assert!(visible_subset(&full, &[full[2], full[0]]).is_err());
        assert!(visible_subset(&full, &[full[1], full[1]]).is_err());
        let mut w = World::new(s.clone());
        let r = w.edit(Edit::Remove { id: 1 }).unwrap();
        assert!(segments_cover(
            &r.next,
            2,
            &full
                .iter()
                .map(|g| Seg { geom: 2, ..*g })
                .collect::<Vec<_>>()
        )
        .is_err());
        segments_cover(&r.next, 2, &whole_table(&r.next, 2)).unwrap();
    }

    // ---- synthetic, always run ----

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
    fn relight_inherits_geometry_parts_and_retires_only_light_parts() {
        let mut p = Publisher::new(ALLP).unwrap();
        let g1 = p.target(Delta::LIGHT); // first target is forced to ALL
        assert_eq!(p.needed().len(), 7);
        let s1 = deliver_all(&mut p);
        assert_eq!(s1.gen, g1);
        let g2 = p.target(Delta::LIGHT);
        assert_eq!(p.needed(), vec![Part::Shadow, Part::Lighting]);
        let (_, vv2) = p.building().unwrap();
        assert_eq!((vv2.geom, vv2.light), (s1.vv.geom, s1.vv.light + 1));
        assert!(
            p.deliver(g2, Part::Rt, vv2).is_err(),
            "inherited part refused"
        );
        assert!(
            p.deliver(g2, Part::Shadow, s1.vv).is_err(),
            "built from old light"
        );
        let s2 = deliver_all(&mut p);
        assert_eq!(s2.version(Part::Rt), Some(g1));
        assert_eq!(s2.version(Part::Shadow), Some(g2));
        let mut r = p.take_retired();
        r.sort();
        assert_eq!(
            r,
            vec![
                Retired {
                    part: Part::Shadow,
                    gen: g1
                },
                Retired {
                    part: Part::Lighting,
                    gen: g1
                }
            ]
        );
        check_frame(&s2, &s2.parts).unwrap();
        // Geometry change rebuilds all geometry-dependent parts.
        p.target(Delta::GEOM);
        assert_eq!(p.needed().len(), 7);
        p.target(Delta::RESIDENT);
        assert_eq!(p.needed(), vec![Part::Geometry, Part::Segments]);
    }

    #[test]
    fn abort_and_late_delivery() {
        let mut p = Publisher::new(ALLP).unwrap();
        p.target(Delta::ALL);
        let s1 = deliver_all(&mut p);
        let g2 = p.target(Delta::GEOM);
        let (_, vv2) = p.building().unwrap();
        p.deliver(g2, Part::Geometry, vv2).unwrap();
        p.deliver(g2, Part::Rt, vv2).unwrap();
        assert!(p.deliver(g2, Part::Rt, vv2).is_err(), "twice");
        assert_eq!(p.commit(), None, "partial keeps the old snapshot");
        p.abort(g2).unwrap();
        assert_eq!(p.snapshot(), Some(&s1));
        assert!(
            p.deliver(g2, Part::Shadow, vv2).is_err(),
            "late delivery after abort"
        );
        assert_eq!(p.commit(), None, "aborted gen never commits");
        let mut r = p.take_retired();
        r.sort();
        assert_eq!(
            r,
            vec![
                Retired {
                    part: Part::Geometry,
                    gen: g2
                },
                Retired {
                    part: Part::Rt,
                    gen: g2
                }
            ]
        );
        assert!(p.abort(g2).is_err());
        // Superseded build: same treatment.
        let g3 = p.target(Delta::GEOM);
        let (_, vv3) = p.building().unwrap();
        p.deliver(g3, Part::Material, vv3).unwrap();
        let g4 = p.target(Delta::GEOM);
        assert!(g4 > g3);
        assert_eq!(p.deliver(g3, Part::Rt, vv3).unwrap_err().building, Some(g4));
        assert_eq!(
            p.take_retired(),
            vec![Retired {
                part: Part::Material,
                gen: g3
            }]
        );
        let (_, vv4) = p.building().unwrap();
        assert!(
            vv4.geom > vv3.geom,
            "domain versions never reused after abort"
        );
        let s4 = deliver_all(&mut p);
        let r = p.take_retired();
        assert_eq!(r.len(), 7, "every s1 part replaced");
        assert!(r.iter().all(|x| x.gen == s1.gen));
        assert_eq!(s4.gen, g4);
    }

    #[test]
    fn required_set_follows_rt_and_arm() {
        assert!(Publisher::new(&[]).is_err());
        let rt_off = [Part::Geometry, Part::Material, Part::Shadow, Part::Lighting];
        let mut p = Publisher::new(&rt_off).unwrap();
        p.target(Delta::ALL);
        assert_eq!(p.needed().len(), 4);
        let s = deliver_all(&mut p);
        assert_eq!(s.parts.len(), 4);
        let mut q = Publisher::new(ALLP).unwrap();
        q.target(Delta::ALL);
        let s = deliver_all(&mut q);
        let d = q.drop_part(Part::Rt).unwrap();
        assert!(d.gen > s.gen && d.version(Part::Rt).is_none() && d.vv == s.vv);
        assert_eq!(
            q.take_retired(),
            vec![Retired {
                part: Part::Rt,
                gen: s.gen
            }]
        );
        assert!(check_frame(&d, &s.parts).is_err(), "frame still binding Rt");
        q.target(Delta::GEOM);
        assert!(!q.needed().contains(&Part::Rt));
    }

    #[test]
    fn check_frame_requires_every_part() {
        let mut p = Publisher::new(ALLP).unwrap();
        p.target(Delta::ALL);
        let s = deliver_all(&mut p);
        assert!(check_frame(&s, &[]).is_err(), "empty is not a pass");
        assert!(check_frame(&s, &s.parts[..3]).is_err(), "missing parts");
        let mut wrong = s.parts.clone();
        wrong[0].1 = Gen(99);
        assert!(check_frame(&s, &wrong).is_err());
        check_frame(&s, &s.parts).unwrap();
        let (g, vv, parts) = s.mirror();
        assert_eq!(g, s.gen.0);
        assert_eq!(vv, [s.vv.geom, s.vv.light, s.vv.resident]);
        assert_eq!(parts[Part::Segments as usize], s.gen.0);
        assert_eq!(parts[7], 0);
        assert_eq!(Domain::Resident as u8, 2);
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
}
