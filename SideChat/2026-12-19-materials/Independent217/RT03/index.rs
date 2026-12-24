// RT03. Review draft only. One homogeneous ordered evaluator per table.
// The renderer owns the canonical payload array and its immutable snapshot.
use std::collections::HashSet;
use std::convert::TryFrom;

const SIDE: usize = 768;
const CELLS: usize = SIDE * SIDE;
const K: u32 = 4; // layout only
const STEP_MM: i64 = 64_000;
const HALF_MM: i64 = 24_576_000;

#[derive(Clone, Copy, Eq, PartialEq, Hash)]
pub struct Instance { pub object: u64, pub generation: u64, pub emitter: u32 }
#[derive(Clone, Copy, Eq, PartialEq)]
pub struct Ticket {
    pub session: u64, pub snapshot: u64, pub job: u64, pub dependencies: u64,
    // dependencies names an immutable exact dependency manifest, not a short hash.
}

// World XZ closed intervals. Inputs must be rounded out, never to nearest.
// None = unknown/all. Deletion is an event with a known old footprint, not None.
#[derive(Clone, Copy)]
pub struct Rect { pub lo: [i64; 2], pub hi: [i64; 2] }
impl Rect {
    fn valid(self) -> bool { (0..2).all(|a| self.lo[a] <= self.hi[a]) }
    pub fn hull(mut self, b: Rect) -> Option<Self> {
        if !self.valid() || !b.valid() { return None; }
        for a in 0..2 {
            self.lo[a] = self.lo[a].min(b.lo[a]);
            self.hi[a] = self.hi[a].max(b.hi[a]);
        }
        Some(self)
    }
    fn inflate(mut self, pad: i64) -> Option<Self> {
        if !self.valid() || pad < 0 { return None; }
        for a in 0..2 {
            self.lo[a] = self.lo[a].checked_sub(pad)?;
            self.hi[a] = self.hi[a].checked_add(pad)?;
        }
        Some(self)
    }
}
// pivot encloses EVERY pivot on this time segment. For straight translation
// use hull(start,end). Curves require certified bounds incl. interior extrema.
// arm includes rotation about attachment, source extent and deformation.
// reach includes every relevant lobe. guard includes filters and FP error.
pub struct Segment {
    pub pivot: Rect, pub arm: i64, pub reach: i64, pub guard: i64,
}
pub fn sweep(parts: &[Segment]) -> Option<Rect> {
    let mut cover: Option<Rect> = None;
    for s in parts {
        let r = s.pivot.inflate(s.arm)?.inflate(s.reach)?.inflate(s.guard)?;
        cover = Some(match cover { None => r, Some(old) => old.hull(r)? });
    }
    cover
}

// Current street source only. No height cut for walls. The existing producer
// bins ±35 m. Quantize a finite f32 center exactly via f64, outwards to mm.
// Domain restriction here only selects the global route for distant centers.
pub fn street_cover(xz: [f32; 2]) -> Option<Rect> {
    let mut b = Rect { lo: [0; 2], hi: [0; 2] };
    for a in 0..2 {
        if !xz[a].is_finite() || xz[a].abs() > 24_576.0 { return None; }
        let v = f64::from(xz[a]) * 1000.0;
        b.lo[a] = v.floor() as i64;
        b.hi[a] = v.ceil() as i64;
    }
    b.inflate(35_000)
}

pub struct Source {
    pub key: Instance, pub revision: u64, pub cover: Option<Rect>,
}
// Closed boundaries include both neighbors. A single exclusive routing choice
// per ordinal avoids duplicates across segments, globals and the tail.
#[derive(Clone, Copy)]
struct Tiles { x: [usize; 2], z: [usize; 2] }
fn tiles(src: &Source) -> Option<Tiles> {
    let b = src.cover?;
    if !b.valid() { return None; }
    let axis = |a: usize| -> Option<[usize; 2]> {
        let lo = b.lo[a].checked_add(HALF_MM)?.checked_sub(1)?.div_euclid(STEP_MM);
        let hi = b.hi[a].checked_add(HALF_MM)?.div_euclid(STEP_MM);
        let clamp = |i: i64| i.clamp(0, SIDE as i64 - 1) as usize;
        Some([clamp(lo), clamp(hi)])
    };
    Some(Tiles { x: axis(0)?, z: axis(1)? })
}
impl Tiles {
    fn visit(self, mut f: impl FnMut(usize) -> Option<()>) -> Option<()> {
        for z in self.z[0]..=self.z[1] {
            for x in self.x[0]..=self.x[1] { f(z * SIDE + x)?; }
        }
        Some(())
    }
}

// GPU uint4: first, total local count, tail start, mode (1 = full).
#[repr(C, align(16))]
#[derive(Clone, Copy, Default)]
pub struct Head { pub first: u32, pub count: u32, pub tail: u32, pub mode: u32 }
pub struct Index {
    pub heads: Vec<Head>,
    pub refs: Vec<u32>, // global | concatenated first min(K,count) | overflow
    pub globals: u32, pub tail_base: u32,
}
pub enum Route { Indexed(Index), Full }
pub enum Reject { InvalidAuthority, CannotVerifyAuthority }
pub struct Plan { pub ticket: Ticket, pub count: u32, pub route: Route }

fn zeroed<T: Default + Clone>(n: usize) -> Option<Vec<T>> {
    let mut v = Vec::new();
    v.try_reserve_exact(n).ok()?;
    v.resize(n, T::default());
    Some(v)
}

// Caller verifies payload count, validity, source order, resource sizes and
// coverage proof against the snapshot BEFORE calling. cap is in u32 entries.
pub fn plan(src: &[Source], ticket: Ticket, cap: u32) -> Result<Plan, Reject> {
    let count = u32::try_from(src.len()).map_err(|_| Reject::InvalidAuthority)?;
    let mut seen = HashSet::new();
    seen.try_reserve(src.len()).map_err(|_| Reject::CannotVerifyAuthority)?;
    for s in src {
        if !seen.insert(s.key) { return Err(Reject::InvalidAuthority); }
    }
    drop(seen);
    let route = build(src, cap).map_or(Route::Full, Route::Indexed);
    Ok(Plan { ticket, count, route })
}

fn build(src: &[Source], cap: u32) -> Option<Index> {
    let mut heads = zeroed::<Head>(CELLS)?;
    let mut globals = 0u32;
    for s in src {
        if let Some(r) = tiles(s) {
            r.visit(|i| { heads[i].count = heads[i].count.checked_add(1)?; Some(()) })?;
        } else { globals = globals.checked_add(1)?; }
    }
    // Reserve whole cells only. No partial lists survive the budget decision.
    let mut used = globals;
    if used > cap { return None; }
    let mut first = globals;
    for h in &mut heads {
        if h.count > cap - used {
            h.mode = 1;
            continue;
        }
        used = used.checked_add(h.count)?;
        h.first = first;
        first = first.checked_add(h.count.min(K))?;
    }
    let tail_base = first;
    let mut end = first;
    for h in &mut heads {
        if h.mode == 0 {
            h.tail = end;
            end = end.checked_add(h.count.saturating_sub(K))?;
        }
    }
    if end != used { return None; }
    let mut refs = zeroed::<u32>(usize::try_from(end).ok()?)?;
    let mut cursor = zeroed::<u32>(CELLS)?;
    let mut global_at = 0u32;
    for (ordinal, s) in src.iter().enumerate() {
        let id = u32::try_from(ordinal).ok()?;
        if let Some(r) = tiles(s) {
            r.visit(|i| {
                let h = heads[i];
                if h.mode == 1 { return Some(()); }
                let j = cursor[i];
                if j >= h.count { return None; }
                let at = if j < K { h.first.checked_add(j)? }
                         else { h.tail.checked_add(j - K)? };
                *refs.get_mut(at as usize)? = id;
                cursor[i] = j.checked_add(1)?;
                Some(())
            })?;
        } else {
            if global_at >= globals { return None; }
            *refs.get_mut(global_at as usize)? = id;
            global_at = global_at.checked_add(1)?;
        }
    }
    if global_at != globals ||
       heads.iter().zip(cursor).any(|(h, n)| h.mode == 0 && h.count != n) {
        return None;
    }
    Some(Index { heads, refs, globals, tail_base })
}

// CPU reasoning for a whole receiver patch (including its displaced samples).
// Only use on an isolated additive term with an audited finite support.
// Unknown means execute this light's original evaluator, not "no influence".
#[derive(Clone, Copy)]
pub enum Consumer {
    PrivateAdditive, SharedVisibility, CoupledSampling, Other,
}
#[derive(Clone, Copy)]
pub enum Decision { Original, OutsideSupport }
pub fn decide(light: &Source, receiver: Option<Rect>, term: Consumer) -> Decision {
    if let (Consumer::PrivateAdditive, Some(l), Some(r)) = (term, light.cover, receiver) {
        if l.valid() && r.valid() &&
           (0..2).any(|a| l.hi[a] < r.lo[a] || r.hi[a] < l.lo[a]) {
            return Decision::OutsideSupport;
        }
    }
    Decision::Original
}

// The caller supplies all segment bounds, independently of endpoint presence.
// Old and new edges remain available until dependency traversal finishes.
pub enum Change {
    Create(Option<Rect>),
    Delete(Option<Rect>),
    Move { before: Option<Rect>, during: Option<Rect>, after: Option<Rect> },
}
pub fn affected(change: Change) -> Option<Rect> {
    match change {
        Change::Create(r) | Change::Delete(r) => r.filter(|b| b.valid()),
        Change::Move { before, during, after } => before?.hull(during?)?.hull(after?),
    }
}
