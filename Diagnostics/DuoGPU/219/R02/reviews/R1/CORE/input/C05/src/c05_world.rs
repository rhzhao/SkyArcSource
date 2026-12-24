//! C05 (Duo 219 R02) · scene generations, same-generation publish,
//! deferred reclamation and save isolation for dynamic-world fixtures.
//!
//! Pure Rust, no crate dependencies, no Metal and no I/O except
//! [`SaveGuard`]. It is a fixture and gate for V/G/F regression copies: it
//! never changes a frame of the A path on its own.
//!
//! * A [`Stream`] is one generation's city triangle stream in BLAS order:
//!   index = primitive id = hit id. `surf` is the per-triangle surface word
//!   (buffer(3) float4 bits in the app, kovik paint bits in the fixture).
//! * [`World::edit`] applies remove / add / move / relight / undo and
//!   returns a [`Revision`]: the next stream, a monotone old→new primitive
//!   remap and a per-object, per-effect impact list. Order is preserved:
//!   remove drops only the owner's triangles, add appends at the tail, move
//!   translates in place (slots and ids unchanged), relight touches no
//!   geometry. Undo and redo produce a new generation.
//! * [`Publisher`] switches to a generation only when every part (main,
//!   mirror, shadow, RT, material table, glass mask, segment table) was
//!   delivered for the newest edit. Late parts are [`Stale`]. A generation's
//!   resources are reclaimed only after it is superseded and every frame
//!   that read it has completed (or failed).
//! * [`SaveGuard`] seals the save folders before a fixture run and proves
//!   they are byte-identical afterwards; fixture output outside the given
//!   evidence root, or inside a save folder, is refused.

#![allow(dead_code)]

use std::collections::{BTreeMap, BTreeSet, HashMap};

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

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub struct Gen(pub u64);

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Tri {
    pub p: [[f32; 3]; 3],
    pub surf: [u32; 4],
    /// Building id; 0 = not an editable building.
    pub owner: u32,
    pub detail: u8,
    /// Stable triangle identity across generations (source record·2+sub
    /// for source faces, a fresh id for added copies).
    pub key: u64,
}

#[derive(Clone, Debug)]
pub struct Stream {
    pub gen: Gen,
    pub tris: Vec<Tri>,
    /// Unit vector towards the sun; y = sin(elevation).
    pub sun: [f32; 3],
    /// Version of the local light set (lamps, fires, flashes).
    pub lights: u64,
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
    pub base: Gen,
    pub next: Stream,
    /// Old primitive id → new primitive id, MISS when removed. Monotone
    /// over surviving ids (checked).
    pub remap: Vec<u32>,
    pub impact: Vec<Impact>,
    pub geometry_changed: bool,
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
fn fnv(mut h: u64, bytes: &[u8]) -> u64 {
    for &b in bytes {
        h = (h ^ u64::from(b)).wrapping_mul(0x0100_0000_01b3);
    }
    h
}
fn tri_hash(t: &Tri) -> u64 {
    let mut h = 0xcbf2_9ce4_8422_2325;
    for v in &t.p {
        for x in v {
            h = fnv(h, &x.to_bits().to_le_bytes());
        }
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
            .fold(f32::INFINITY, f32::min)
    }
    pub fn owners(&self) -> BTreeSet<u32> {
        self.tris
            .iter()
            .map(|t| t.owner)
            .filter(|&o| o != 0)
            .collect()
    }
    /// (ordered, multiset) digests over position and surface bits. Ordered
    /// changes with any primitive id change; multiset only with content.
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
                "duplicate triangle key {:#x} in gen {}",
                t.key, new.gen.0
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

/// Horizontal shadow reach of height `h` for a sun direction. None = no
/// safe flat bound (near horizon): treat as whole map. Some(0) = no sun
/// shadow (sun below horizon).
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

/// Old/new footprint union extruded away from the sun, plus SOFT.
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
        "surface table is indexed by primitive id: reindex by remap in the same generation",
    );
    match s.sun[1] > 0.0 {
        true => match shadow_bounds(region, floor, s.sun) {
            Some(b) => push(
                Effect::Shadow,
                b,
                "sun shadow h/tan(a) away from the sun, old and new, plus soft margin",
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
        "planar mirror sees off-screen buildings: per-frame pass reads this generation, no pixel reuse",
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

#[derive(Clone, Debug)]
pub struct World {
    pub cur: Stream,
    history: Vec<Stream>,
    next_gen: u64,
    next_key: u64,
}

impl World {
    pub fn new(mut s: Stream) -> Self {
        s.gen = Gen(s.gen.0.max(1));
        let next_gen = s.gen.0 + 1;
        Self {
            cur: s,
            history: vec![],
            next_gen,
            next_key: 1 << 63,
        }
    }
    fn bump(&mut self) -> Gen {
        let g = Gen(self.next_gen);
        self.next_gen += 1;
        g
    }
    pub fn edit(&mut self, e: Edit) -> Result<Revision, String> {
        let s = &self.cur;
        let mut next = s.clone();
        let mut impact = vec![];
        let geometry_changed;
        match e {
            Edit::Remove { id } => {
                let b = s
                    .bounds_of(id)
                    .filter(|_| id != 0)
                    .ok_or(format!("remove: building {id} absent"))?;
                next.tris.retain(|t| t.owner != id);
                geometry_impacts(s, id, b, &mut impact);
                geometry_changed = true;
            }
            Edit::Add { id, src, offset } => {
                if id == 0 || s.bounds_of(id).is_some() || !finite3(offset) {
                    return Err(format!("add: id {id} in use, zero or offset not finite"));
                }
                let sb = s
                    .bounds_of(src)
                    .filter(|_| src != 0)
                    .ok_or(format!("add: source {src} absent"))?;
                let mut k = self.next_key;
                for t in s.tris.iter().filter(|t| t.owner == src) {
                    let mut c = *t;
                    c.p = c.p.map(|v| add3(v, offset));
                    c.owner = id;
                    c.key = k;
                    k += 1;
                    next.tris.push(c);
                }
                self.next_key = k;
                let nb = [
                    sb[0] + offset[0],
                    sb[1] + offset[1],
                    sb[2] + offset[2],
                    sb[3] + offset[0],
                    sb[4] + offset[1],
                    sb[5] + offset[2],
                ];
                let real = next.bounds_of(id).expect("just added");
                geometry_impacts(s, id, union(nb, real), &mut impact);
                geometry_changed = true;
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
                }
                let nb = next.bounds_of(id).expect("moved");
                // Straight translation: the swept volume is the hull of old
                // and new boxes.
                geometry_impacts(s, id, union(ob, nb), &mut impact);
                geometry_changed = true;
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
                for (effect, reason) in [
                    (
                        Effect::Main,
                        "direct light changes shading everywhere it is lit",
                    ),
                    (
                        Effect::Shadow,
                        "sun direction or light set changed: every receiver",
                    ),
                    (Effect::Mirror, "mirrored scene is lit by the new sun"),
                    (
                        Effect::Glass,
                        "reflected colour uses the new sun; hits and ids unchanged",
                    ),
                    (Effect::Indirect, "bounce light follows the new sun"),
                ] {
                    impact.push(Impact {
                        effect,
                        owner: 0,
                        bounds: WHOLE,
                        reason,
                    });
                }
                geometry_changed = false;
            }
        }
        next.gen = Gen(self.next_gen);
        self.next_gen += 1;
        let map = remap(s, &next)?;
        let base = s.gen;
        self.history
            .push(std::mem::replace(&mut self.cur, next.clone()));
        Ok(Revision {
            base,
            next,
            remap: map,
            impact,
            geometry_changed,
        })
    }
    /// Return to the previous content under a new generation.
    pub fn undo(&mut self) -> Result<Revision, String> {
        let mut prev = self.history.pop().ok_or("undo: no history")?;
        let base = self.cur.gen;
        prev.gen = self.bump();
        let map = remap(&self.cur, &prev)?;
        let geometry_changed = prev.hit_digest() != self.cur.hit_digest();
        let mut impact = vec![];
        let changed: BTreeSet<u32> = self
            .cur
            .owners()
            .symmetric_difference(&prev.owners())
            .copied()
            .collect();
        let moved: BTreeSet<u32> = self
            .cur
            .owners()
            .intersection(&prev.owners())
            .copied()
            .filter(|&o| self.cur.bounds_of(o) != prev.bounds_of(o))
            .collect();
        for o in changed.union(&moved) {
            let r = match (self.cur.bounds_of(*o), prev.bounds_of(*o)) {
                (Some(a), Some(b)) => union(a, b),
                (Some(a), None) | (None, Some(a)) => a,
                (None, None) => continue,
            };
            geometry_impacts(&self.cur, *o, r, &mut impact);
        }
        if !geometry_changed && (prev.sun != self.cur.sun || prev.lights != self.cur.lights) {
            for effect in [
                Effect::Main,
                Effect::Shadow,
                Effect::Mirror,
                Effect::Glass,
                Effect::Indirect,
            ] {
                impact.push(Impact {
                    effect,
                    owner: 0,
                    bounds: WHOLE,
                    reason: "undo relight",
                });
            }
        }
        self.cur = prev.clone();
        Ok(Revision {
            base,
            next: prev,
            remap: map,
            impact,
            geometry_changed,
        })
    }
}

// ---------------------------------------------------------------------------
// V/G/F gates

/// V segment in primitive units (V1 Record: first/3, count/3).
#[derive(Clone, Copy, Debug)]
pub struct Seg {
    pub first: u32,
    pub count: u32,
    pub gen: Gen,
}

/// A segment table is valid only for its own generation, inside the
/// stream, and never straddles two owners where one is a building.
pub fn segments_valid(s: &Stream, segs: &[Seg]) -> Result<(), String> {
    for (i, g) in segs.iter().enumerate() {
        if g.gen != s.gen {
            return Err(format!(
                "segment {i}: gen {} used with stream gen {}",
                g.gen.0, s.gen.0
            ));
        }
        let end = g.first as u64 + g.count as u64;
        if g.count == 0 || end > s.tris.len() as u64 {
            return Err(format!(
                "segment {i}: {}+{} outside {}",
                g.first,
                g.count,
                s.tris.len()
            ));
        }
        let run = &s.tris[g.first as usize..end as usize];
        if run.iter().any(|t| t.owner != run[0].owner) {
            return Err(format!("segment {i}: straddles a building boundary"));
        }
    }
    Ok(())
}

/// G2 per-primitive masks and any id-indexed table must be rebuilt (not
/// reused by count) whenever geometry changed.
pub fn glass_mask_must_rebuild(r: &Revision) -> bool {
    r.geometry_changed || r.remap.iter().enumerate().any(|(i, &j)| j != i as u32)
}

// ---------------------------------------------------------------------------
// Same-generation publish and deferred reclamation

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, PartialOrd, Ord)]
pub enum Part {
    Main,
    Mirror,
    Shadow,
    Rt,
    Material,
    GlassMask,
    Segments,
}
pub const PARTS: [Part; 7] = [
    Part::Main,
    Part::Mirror,
    Part::Shadow,
    Part::Rt,
    Part::Material,
    Part::GlassMask,
    Part::Segments,
];

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Stale {
    pub base: Gen,
    pub latest: Gen,
    pub part: Part,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct FrameRef {
    pub id: u64,
    pub gen: Gen,
}

#[derive(Debug, Default)]
pub struct Publisher {
    latest: Option<Gen>,
    committed: Option<Gen>,
    pending: BTreeSet<Part>,
    in_flight: BTreeMap<u64, Gen>,
    /// Generations that own GPU resources (committed now or before, or
    /// partially built and abandoned).
    live: BTreeSet<Gen>,
    next_frame: u64,
}

impl Publisher {
    /// A new edit exists. Any partially delivered older generation is
    /// abandoned; its parts stay live until reclaimed.
    pub fn target(&mut self, g: Gen) -> Result<(), String> {
        if self.latest.is_some_and(|l| g <= l) || self.committed.is_some_and(|c| g <= c) {
            return Err(format!("target gen {} is not newer", g.0));
        }
        self.latest = Some(g);
        self.pending.clear();
        Ok(())
    }
    pub fn deliver(&mut self, base: Gen, part: Part) -> Result<(), Stale> {
        let latest = self.latest.unwrap_or(Gen(0));
        if self.latest != Some(base) || self.committed == Some(base) {
            return Err(Stale { base, latest, part });
        }
        self.live.insert(base);
        self.pending.insert(part);
        Ok(())
    }
    /// Switch only with all parts of the newest edit; otherwise keep the
    /// previous complete snapshot.
    pub fn commit(&mut self) -> Option<Gen> {
        let g = self.latest?;
        if self.committed == Some(g) || PARTS.iter().any(|p| !self.pending.contains(p)) {
            return None;
        }
        self.committed = Some(g);
        self.pending.clear();
        Some(g)
    }
    pub fn committed(&self) -> Option<Gen> {
        self.committed
    }
    /// Every pass of this frame (main, shadow, mirror, RT) uses `gen`.
    pub fn frame(&mut self) -> Option<FrameRef> {
        let gen = self.committed?;
        let id = self.next_frame;
        self.next_frame += 1;
        self.in_flight.insert(id, gen);
        Some(FrameRef { id, gen })
    }
    /// Call on Completed and on Error alike. Unknown frames are refused.
    pub fn complete(&mut self, f: FrameRef) -> Result<(), String> {
        match self.in_flight.remove(&f.id) {
            Some(g) if g == f.gen => Ok(()),
            Some(g) => Err(format!("frame {} read gen {} not {}", f.id, g.0, f.gen.0)),
            None => Err(format!("frame {} not in flight", f.id)),
        }
    }
    /// Generations whose resources may be freed now: superseded (not the
    /// committed one, not the one still being built) and no frame in
    /// flight references them.
    pub fn reclaim(&mut self) -> Vec<Gen> {
        let held: BTreeSet<Gen> = self.in_flight.values().copied().collect();
        let building = self.latest.filter(|l| Some(*l) != self.committed);
        let free: Vec<Gen> = self
            .live
            .iter()
            .copied()
            .filter(|g| Some(*g) != self.committed && Some(*g) != building && !held.contains(g))
            .collect();
        for g in &free {
            self.live.remove(g);
        }
        free
    }
    pub fn in_flight(&self) -> usize {
        self.in_flight.len()
    }
}

/// Every consumer of one frame must report the frame's generation.
pub fn check_frame(f: FrameRef, used: &[(Part, Gen)]) -> Result<(), String> {
    match used.iter().find(|(_, g)| *g != f.gen) {
        Some((p, g)) => Err(format!(
            "frame {}: {p:?} used gen {} not {}",
            f.id, g.0, f.gen.0
        )),
        None => Ok(()),
    }
}

// ---------------------------------------------------------------------------
// Save isolation

use std::path::{Path, PathBuf};

#[derive(Clone, Debug, PartialEq, Eq)]
struct Entry {
    size: u64,
    mtime_ns: u128,
    fnv: u64,
}

#[derive(Debug)]
pub struct SaveGuard {
    dirs: Vec<(PathBuf, Option<BTreeMap<PathBuf, Entry>>)>,
}

fn scan(root: &Path) -> std::io::Result<Option<BTreeMap<PathBuf, Entry>>> {
    if !root.exists() {
        return Ok(None);
    }
    let mut out = BTreeMap::new();
    let mut stack = vec![root.to_path_buf()];
    while let Some(d) = stack.pop() {
        for e in std::fs::read_dir(&d)? {
            let e = e?;
            let p = e.path();
            let m = std::fs::symlink_metadata(&p)?;
            if m.is_dir() {
                stack.push(p);
                continue;
            }
            let bytes = if m.is_file() {
                std::fs::read(&p)?
            } else {
                vec![]
            };
            let mtime_ns = m
                .modified()?
                .duration_since(std::time::UNIX_EPOCH)
                .map(|d| d.as_nanos())
                .unwrap_or(0);
            let rel = p.strip_prefix(root).unwrap_or(&p).to_path_buf();
            out.insert(
                rel,
                Entry {
                    size: m.len(),
                    mtime_ns,
                    fnv: fnv(0xcbf2_9ce4_8422_2325, &bytes),
                },
            );
        }
    }
    Ok(Some(out))
}

impl SaveGuard {
    /// The app's save folders: notes JSON under Application Support and
    /// the preferences plist folder. NSUserDefaults is cached in-process
    /// and may flush later: compare with `defaults read` (unverified here).
    pub fn app_dirs(home: &Path) -> Vec<PathBuf> {
        vec![
            home.join("Library/Application Support/org.skyarc.flightlab"),
            home.join("Library/Preferences/org.skyarc.flightlab.plist"),
        ]
    }
    pub fn seal(dirs: &[PathBuf]) -> std::io::Result<Self> {
        let mut v = vec![];
        for d in dirs {
            let snap = if d.is_file() {
                let mut m = BTreeMap::new();
                let md = std::fs::metadata(d)?;
                let bytes = std::fs::read(d)?;
                let mtime_ns = md
                    .modified()?
                    .duration_since(std::time::UNIX_EPOCH)
                    .map(|d| d.as_nanos())
                    .unwrap_or(0);
                m.insert(
                    PathBuf::new(),
                    Entry {
                        size: md.len(),
                        mtime_ns,
                        fnv: fnv(0xcbf2_9ce4_8422_2325, &bytes),
                    },
                );
                Some(m)
            } else {
                scan(d)?
            };
            v.push((d.clone(), snap));
        }
        Ok(Self { dirs: v })
    }
    pub fn verify(&self) -> Result<(), String> {
        let again = Self::seal(&self.dirs.iter().map(|(d, _)| d.clone()).collect::<Vec<_>>())
            .map_err(|e| format!("save rescan failed: {e}"))?;
        for ((d, a), (_, b)) in self.dirs.iter().zip(&again.dirs) {
            if a != b {
                let detail = match (a, b) {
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
                return Err(format!("save folder {} changed: {detail}", d.display()));
            }
        }
        Ok(())
    }
    /// Fixture output must stay inside `evidence` and outside every sealed
    /// save path. Paths are compared after resolving the parent folder.
    pub fn check_output(&self, path: &Path, evidence: &Path) -> Result<(), String> {
        let parent = path.parent().ok_or("output has no parent")?;
        let parent = parent
            .canonicalize()
            .map_err(|e| format!("{}: {e}", parent.display()))?;
        let ev = evidence
            .canonicalize()
            .map_err(|e| format!("{}: {e}", evidence.display()))?;
        if !parent.starts_with(&ev) {
            return Err(format!(
                "{} is outside evidence root {}",
                path.display(),
                ev.display()
            ));
        }
        for (d, _) in &self.dirs {
            let d = d.canonicalize().unwrap_or_else(|_| d.clone());
            if parent.starts_with(&d) || path.starts_with(&d) {
                return Err(format!(
                    "{} is inside save folder {}",
                    path.display(),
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
        let surf = [u(r, 9), u(r, 10), u(r, 11), u(r, 12)];
        let owner = u(r, 13);
        let detail = r[56];
        let record = u(r, 15);
        let sub = seen.entry(record).or_insert(0);
        let key = u64::from(record) * 2 + u64::from(*sub);
        *sub += 1;
        tris.push(Tri {
            p,
            surf,
            owner,
            detail,
            key,
        });
    }
    // Default: 218 daylight-like high sun from the south-west.
    Ok(Stream {
        gen: Gen(1),
        tris,
        sun: [-0.5, 0.7071, -0.5],
        lights: 0,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fixture() -> Stream {
        let path = std::env::var("C05_FIXTURE")
            .expect("C05_FIXTURE must name evidence/k06-340.bin; no synthetic fallback");
        load_fixture(&std::fs::read(path).expect("read fixture")).expect("parse fixture")
    }
    fn effects(r: &Revision) -> BTreeSet<Effect> {
        r.impact.iter().map(|i| i.effect).collect()
    }
    fn inside(b: [f32; 6], o: [f32; 6]) -> bool {
        o[0] <= b[0] && o[1] <= b[1] && o[2] <= b[2] && o[3] >= b[3] && o[4] >= b[4] && o[5] >= b[5]
    }

    #[test]
    #[ignore = "needs C05_FIXTURE=<job>/evidence/k06-340.bin; run with --ignored"]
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
        assert_eq!(s.owners(), BTreeSet::from([1]));
        // Owned run is contiguous in packet order, neighbours on both sides.
        let first = s.tris.iter().position(|t| t.owner == 1).unwrap();
        let last = s.tris.iter().rposition(|t| t.owner == 1).unwrap();
        assert!(first > 0 && last + 1 < s.tris.len() && last + 1 - first == 3245);
    }

    #[test]
    #[ignore = "needs C05_FIXTURE=<job>/evidence/k06-340.bin; run with --ignored"]
    fn remove_preserves_order_and_lists_every_effect() {
        let s = fixture();
        let b = s.bounds_of(1).unwrap();
        let mut w = World::new(s.clone());
        let r = w.edit(Edit::Remove { id: 1 }).unwrap();
        assert_eq!(r.next.tris.len(), 5635 - 3245);
        assert!(r.next.gen > r.base);
        let kept: Vec<&Tri> = s.tris.iter().filter(|t| t.owner != 1).collect();
        assert!(
            kept.iter().zip(&r.next.tris).all(|(a, b)| *a == b),
            "survivors bit-identical in order"
        );
        assert_eq!(r.remap.iter().filter(|&&j| j == MISS).count(), 3245);
        assert_ne!(r.next.hit_digest(), s.hit_digest());
        assert!(glass_mask_must_rebuild(&r));
        for e in [
            Effect::Main,
            Effect::Rt,
            Effect::Material,
            Effect::Shadow,
            Effect::Mirror,
            Effect::Glass,
            Effect::Indirect,
        ] {
            assert!(effects(&r).contains(&e), "{e:?}");
        }
        let main = r.impact.iter().find(|i| i.effect == Effect::Main).unwrap();
        assert_eq!(main.bounds, b);
        let sh = r
            .impact
            .iter()
            .find(|i| i.effect == Effect::Shadow)
            .unwrap();
        assert!(inside(b, sh.bounds), "shadow bound holds the footprint");
        // Sun from -x,-z: the shadow extends towards +x,+z.
        assert!(sh.bounds[3] > b[3] + SOFT && sh.bounds[5] > b[5] + SOFT);
    }

    #[test]
    #[ignore = "needs C05_FIXTURE=<job>/evidence/k06-340.bin; run with --ignored"]
    fn rebuild_elsewhere_then_remove_and_undo() {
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
        assert_eq!(a.next.tris.len(), 5635 + 3245);
        assert!(
            a.remap.iter().enumerate().all(|(i, &j)| j == i as u32),
            "add appends at the tail"
        );
        assert_eq!(
            a.next.material_digest(2),
            s.material_digest(1),
            "same surface words as the source"
        );
        let ab = a.next.bounds_of(2).unwrap();
        let sb = s.bounds_of(1).unwrap();
        assert!((ab[0] - (sb[0] + off[0])).abs() < 1e-3 && (ab[5] - (sb[5] + off[2])).abs() < 1e-3);
        let r = w.edit(Edit::Remove { id: 1 }).unwrap();
        assert_eq!(r.next.owners(), BTreeSet::from([2]));
        assert!(r
            .remap
            .windows(2)
            .all(|p| p[0] == MISS || p[1] == MISS || p[0] < p[1]));
        let u = w.undo().unwrap();
        assert!(u.next.gen > r.next.gen, "undo is a new generation");
        assert_eq!(
            u.next.hit_digest(),
            a.next.hit_digest(),
            "content returns to the add state"
        );
        assert!(u
            .impact
            .iter()
            .any(|i| i.owner == 1 && i.effect == Effect::Rt));
        let u2 = w.undo().unwrap();
        assert_eq!(u2.next.hit_digest(), s.hit_digest());
        assert!(w.undo().is_err());
    }

    #[test]
    #[ignore = "needs C05_FIXTURE=<job>/evidence/k06-340.bin; run with --ignored"]
    fn move_keeps_slots_and_covers_old_new_swept() {
        let s = fixture();
        let ob = s.bounds_of(1).unwrap();
        let mut w = World::new(s.clone());
        let off = [60.0, 0.0, 25.0];
        let r = w.edit(Edit::Move { id: 1, offset: off }).unwrap();
        assert!(
            r.remap.iter().enumerate().all(|(i, &j)| j == i as u32),
            "in-place, ids unchanged"
        );
        assert!(
            glass_mask_must_rebuild(&r),
            "positions changed: id-indexed masks still rebuild"
        );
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
        assert!(w.edit(Edit::Move { id: 9, offset: off }).is_err());
    }

    #[test]
    #[ignore = "needs C05_FIXTURE=<job>/evidence/k06-340.bin; run with --ignored"]
    fn relight_touches_no_geometry() {
        let s = fixture();
        let mut w = World::new(s.clone());
        let r = w
            .edit(Edit::Relight {
                sun: [0.3, 0.04, 0.9],
                lights_changed: true,
            })
            .unwrap();
        assert!(!r.geometry_changed && !glass_mask_must_rebuild(&r));
        assert_eq!(r.next.hit_digest(), s.hit_digest());
        assert_eq!(r.next.material_digest(0), s.material_digest(0));
        let e = effects(&r);
        assert!(!e.contains(&Effect::Rt) && !e.contains(&Effect::Material));
        assert!(
            e.contains(&Effect::Shadow)
                && e.contains(&Effect::Glass)
                && e.contains(&Effect::Indirect)
        );
        assert_eq!(r.next.lights, 1);
        // After a low sun, a geometry edit's shadow becomes whole-map.
        let rm = w.edit(Edit::Remove { id: 1 }).unwrap();
        let sh = rm
            .impact
            .iter()
            .find(|i| i.effect == Effect::Shadow)
            .unwrap();
        assert_eq!(sh.bounds, WHOLE);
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
    }

    #[test]
    fn publisher_same_generation_stale_and_reclaim() {
        let mut p = Publisher::default();
        p.target(Gen(2)).unwrap();
        for part in PARTS {
            p.deliver(Gen(2), part).unwrap();
        }
        assert_eq!(p.commit(), Some(Gen(2)));
        let f1 = p.frame().unwrap();
        check_frame(
            f1,
            &[
                (Part::Main, Gen(2)),
                (Part::Rt, Gen(2)),
                (Part::Shadow, Gen(2)),
            ],
        )
        .unwrap();
        assert!(check_frame(f1, &[(Part::Main, Gen(2)), (Part::Rt, Gen(3))]).is_err());
        // Gen 3 partially built, then superseded by gen 4.
        p.target(Gen(3)).unwrap();
        p.deliver(Gen(3), Part::Main).unwrap();
        assert_eq!(p.commit(), None, "partial: keep gen 2");
        assert_eq!(p.committed(), Some(Gen(2)));
        p.target(Gen(4)).unwrap();
        assert_eq!(
            p.deliver(Gen(3), Part::Rt),
            Err(Stale {
                base: Gen(3),
                latest: Gen(4),
                part: Part::Rt
            })
        );
        assert_eq!(
            p.reclaim(),
            vec![Gen(3)],
            "abandoned partial gen 3 has no frame"
        );
        for part in PARTS {
            p.deliver(Gen(4), part).unwrap();
        }
        let f2 = p.frame().unwrap();
        assert_eq!(
            f2.gen,
            Gen(2),
            "frames read the committed snapshot until switch"
        );
        assert_eq!(p.commit(), Some(Gen(4)));
        assert!(
            p.deliver(Gen(4), Part::Main).is_err(),
            "no rewrite of a committed gen"
        );
        let f3 = p.frame().unwrap();
        assert_eq!(f3.gen, Gen(4));
        assert!(p.reclaim().is_empty(), "gen 2 still read by f1, f2");
        p.complete(f1).unwrap();
        assert!(p.reclaim().is_empty(), "f2 still holds gen 2");
        p.complete(f2).unwrap(); // GPU error path calls complete too
        assert_eq!(p.reclaim(), vec![Gen(2)]);
        assert!(p.complete(f2).is_err());
        p.complete(f3).unwrap();
        assert!(p.reclaim().is_empty(), "committed gen 4 is never reclaimed");
        assert!(p.target(Gen(4)).is_err());
    }

    #[test]
    #[ignore = "needs C05_FIXTURE=<job>/evidence/k06-340.bin; run with --ignored"]
    fn segments_never_cross_generation_or_building() {
        let s = fixture();
        let first = s.tris.iter().position(|t| t.owner == 1).unwrap() as u32;
        let ok = [
            Seg {
                first,
                count: 3245,
                gen: s.gen,
            },
            Seg {
                first: 0,
                count: first,
                gen: s.gen,
            },
        ];
        segments_valid(&s, &ok).unwrap();
        assert!(segments_valid(
            &s,
            &[Seg {
                first: first - 1,
                count: 2,
                gen: s.gen
            }]
        )
        .is_err());
        let mut w = World::new(s.clone());
        let r = w.edit(Edit::Remove { id: 1 }).unwrap();
        assert!(
            segments_valid(&r.next, &ok).is_err(),
            "old table refused on the new gen"
        );
        let n = r.next.tris.len() as u32;
        segments_valid(
            &r.next,
            &[Seg {
                first: 0,
                count: n,
                gen: r.next.gen,
            }],
        )
        .unwrap();
    }

    #[test]
    fn save_guard_detects_changes_and_refuses_paths() {
        let tmp = std::env::var_os("C05_TMP")
            .map(PathBuf::from)
            .unwrap_or_else(|| {
                let t = std::time::SystemTime::now()
                    .duration_since(std::time::UNIX_EPOCH)
                    .unwrap()
                    .as_nanos();
                std::env::temp_dir().join(format!("c05-guard-{}-{t}", std::process::id()))
            });
        assert!(!tmp.join("save").exists(), "guard folder must be fresh");
        let save = tmp.join("save");
        let ev = tmp.join("evidence");
        std::fs::create_dir_all(save.join("Apple")).unwrap();
        std::fs::create_dir_all(&ev).unwrap();
        std::fs::write(save.join("Apple/notes.json"), b"{\"v\":1}").unwrap();
        let g = SaveGuard::seal(&[save.clone(), tmp.join("absent.plist")]).unwrap();
        g.check_output(&ev.join("run.bin"), &ev).unwrap();
        std::fs::write(ev.join("run.bin"), b"fixture").unwrap();
        g.verify().unwrap();
        assert!(g.check_output(&save.join("Apple/x.bin"), &ev).is_err());
        assert!(g.check_output(&tmp.join("x.bin"), &ev).is_err());
        std::fs::write(save.join("Apple/notes.json"), b"{\"v\":2}").unwrap();
        assert!(g.verify().is_err());
        std::fs::write(save.join("Apple/notes.json"), b"{\"v\":1}").unwrap();
        std::fs::write(tmp.join("absent.plist"), b"x").unwrap();
        assert!(g.verify().is_err(), "a new prefs file is a change");
    }
}
