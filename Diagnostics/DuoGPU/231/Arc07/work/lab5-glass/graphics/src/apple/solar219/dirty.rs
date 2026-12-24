//! 07/S6 R30. One owner per sun/profile. Only the frame owner mutates Tracker.
//! Workers read a Plan, rebuild complete columns from the final city AS stream,
//! and upload privately. A ticket is not permission to modify a live buffer.
use super::layout::{self, DirBuf, Footprint, Rect, View, PAGE_SIDE};
use super::light07::{self, guard_build, DOMAIN, ORIGIN_LIFT, PAD};
use std::sync::{
    atomic::{AtomicBool, AtomicU32, AtomicU64, AtomicU8, AtomicUsize, Ordering},
    Arc, OnceLock,
};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Resource {
    pub id: u64,
    pub version: u64,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Bounds {
    pub lo: [f32; 3],
    pub hi: [f32; 3],
}

impl Bounds {
    fn valid(self) -> bool {
        (0..3).all(|i| self.lo[i] > -DOMAIN && self.lo[i] <= self.hi[i] && self.hi[i] < DOMAIN)
    }

    fn union(self, b: Self) -> Self {
        Self {
            lo: std::array::from_fn(|i| self.lo[i].min(b.lo[i])),
            hi: std::array::from_fn(|i| self.hi[i].max(b.hi[i])),
        }
    }
}

/// Stable IDs, including offscreen objects. Include the versions of shared
/// dependencies on *every* reference, including distant districts. A composite
/// dependency must advance whenever any of its inputs change (e.g. alpha UV).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Object {
    pub id: u64,
    pub revision: u32,
    pub region: u64,
    pub transform: u64,
    pub mesh: Resource,
    pub material: Resource,
    pub visibility: u64,
    pub caster: bool,
    pub receiver: bool,
    pub bounds: Bounds,
}

#[derive(Clone, Copy, Debug)]
pub struct Motion {
    pub id: u64,
    /// Conservative world envelope including rotation and deformation.
    /// One per edit on legacy paths. Budgeted paths also accept a sequence
    /// covering the whole trajectory, including transient or deleted objects.
    pub swept: Bounds,
}

/// Strictly sorted by stable ID. False if the caller cannot account for all
/// final city triangles after fit(), resource references, or motion envelopes.
/// In that case only a fresh full build is eligible, never a local repair.
#[derive(Debug, Default)]
pub struct Inventory {
    pub objects: Vec<Object>,
    pub complete: bool,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Reason {
    Initial,
    Interrupted,
    InputsChanged,
    Incomplete,
    UnexplainedCityChange,
    MissingSweep,
    DirtyBudget,
    MergeFailed,
    MissingImpact,
}

/// Old/new object records stay in the plan's two inventories, including
/// tombstones. Footprints are half-open *fine* rectangles in their own view.
pub struct Impact {
    pub id: u64,
    pub swept: Bounds,
    /// Includes transients and paths with unknown intermediate visibility,
    /// even if the clipped footprint is empty at both endpoints.
    pub affects_columns: bool,
    pub old: Option<Footprint>,
    pub new: Option<Footprint>,
    /// Broad audit envelope. Only Plan::dirty authorizes individual cells.
    pub affected: Option<Rect>,
}

/// Each half-open envelope is expressed in its own grid. Never combine
/// an old page index with the row stride of the replacement table.
pub struct EditFootprint {
    pub old_region: Option<u64>,
    pub new_region: Option<u64>,
    pub swept: Bounds,
    pub prior: Option<Rect>,
    pub target: Option<Rect>,
}

// The isolated 218 host has no C05 publisher. Issue one ID per complete
// scene there, not one per light. With CORE, use its actual scene ID instead.
static LAST_SNAPSHOT: AtomicU32 = AtomicU32::new(0);
// Across all profiles and tracker lifetimes. Never wrap or silently reuse an ID.
static LAST_EPOCH: AtomicU32 = AtomicU32::new(0);

/// The first globally issued epoch names this Tracker's lineage. No
/// additional counter or GPU ABI. Physical ownership is checked separately.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct PoolId(std::num::NonZeroU32);

fn issue(seq: &AtomicU32) -> Result<u32, Error> {
    seq.fetch_update(Ordering::Relaxed, Ordering::Relaxed, |n| n.checked_add(1))
        .map(|n| n + 1)
        .map_err(|_| Error::Exhausted)
}

pub fn new_snapshot() -> Result<u32, Error> {
    issue(&LAST_SNAPSHOT)
}

const BUILDING: u8 = 0;
const PUBLISHED: u8 = 1;
const REVOKED: u8 = 2;
// A Direct writer has taken this build capability. There is no transition
// back to BUILDING: an abandoned candidate always needs a fresh epoch.
const STAGING: u8 = 3;
// The frame owner has closed producer access but has not made the
// directory observable. This state grants neither writes nor reads.
const FINALIZING: u8 = 4;

/// The process flag word is monotone and must outlive every Slot. Copies
/// travel with existing tickets, including a previous generation or a job
/// detached from the Slot which originally issued it.
#[derive(Clone, Copy, Debug)]
struct Withdrawal {
    flags: &'static AtomicU32,
    mask: u32,
}

impl Withdrawal {
    fn blocked(self) -> bool {
        self.flags.load(Ordering::Acquire) & self.mask != 0
    }
}

#[derive(Clone, Copy)]
enum Revoker {
    Owner,
    Producer,
    Ledger,
}

/// A layout::Ticket only identifies a header. This non-forgeable capability
/// must accompany the candidate even while it waits for a free ring slot.
#[derive(Clone, Debug)]
pub struct Ticket {
    state: Arc<AtomicU8>,
    pool: Option<PoolId>,
    stamp: layout::Ticket,
    withdrawal: Option<Withdrawal>,
}

impl Ticket {
    pub fn layout_ticket(&self) -> layout::Ticket {
        self.stamp
    }

    fn permitted(&self) -> bool {
        !self.withdrawal.is_some_and(Withdrawal::blocked)
    }

    pub fn live(&self) -> bool {
        matches!(self.state.load(Ordering::Acquire), BUILDING | STAGING) && self.permitted()
    }

    /// Build-side stop condition. Also true once published: a worker
    /// must not keep editing an already authorized directory.
    pub fn cancelled(&self) -> bool {
        !self.live()
    }

    pub fn authorized(&self) -> bool {
        self.state.load(Ordering::Acquire) == PUBLISHED && self.permitted()
    }

    /// Neither a blocked feature nor FINALIZING is a retirement receipt.
    pub fn revoked(&self) -> bool {
        self.state.load(Ordering::Acquire) == REVOKED
    }

    /// A necessary condition under the ring lock. P2 must also own the
    /// writer, exclude pending forks and account for every other generation.
    pub fn can_unpin(&self, stamp: layout::Ticket, last_use: u64, completed: u64) -> bool {
        self.stamp == stamp && stamp.epoch != 0 && stamp.snapshot != 0
            && self.revoked() && completed >= last_use
    }

    /// Only the producer's own candidate, never a published or finalizing
    /// generation. Even a late error can safely be delivered more than once.
    pub fn reject_build(&self) -> Result<(), Error> {
        self.revoke(Revoker::Producer)
    }

    pub fn same(&self, other: &Ticket) -> bool {
        self.pool == other.pool && self.stamp == other.stamp
            && Arc::ptr_eq(&self.state, &other.state)
    }

    // Withdrawal never releases storage. Only the frame owner can withdraw
    // a published ticket. Cleanup can repeat after a failed code clear.
    fn revoke(&self, by: Revoker) -> Result<(), Error> {
        self.state.fetch_update(Ordering::AcqRel, Ordering::Acquire, |state| {
            let allowed = match by {
                Revoker::Owner => true,
                Revoker::Producer => matches!(state, BUILDING | STAGING),
                Revoker::Ledger => state == STAGING,
            };
            (allowed && state != REVOKED).then_some(REVOKED)
        }).map_or_else(|state| {
            // Owner cancellation or Local::drop may have won the race.
            // A subsequent ledger withdrawal is still successful.
            if state == REVOKED { Ok(()) } else { Err(Error::Stale) }
        }, |_| Ok(()))
    }
}

/// Owned by the accepted Job, then its Stage. Dropping a failed job,
/// including while unwinding, cannot leave a sealed Whole ticket live.
#[must_use]
pub struct BuildGuard(Option<Ticket>);

impl BuildGuard {
    /// Transfer only when another owner has taken responsibility for the
    /// same candidate. A busy ring retains the guard in its waiting stage.
    pub fn handoff(mut self) {
        self.0 = None;
    }
}

impl Drop for BuildGuard {
    fn drop(&mut self) {
        if let Some(t) = self.0.take() {
            let _ = t.reject_build();
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    Exhausted,
    InvalidInput,
    Allocation,
    Stale,
    Mismatch,
}

fn reserved<T>(n: usize) -> Result<Vec<T>, Error> {
    let mut v = Vec::new();
    v.try_reserve_exact(n).map_err(|_| Error::Allocation)?;
    Ok(v)
}

/// Reject a partial refresh of a shared dependency. Mesh and material IDs
/// live in separate namespaces. The scratch list is released before raster.
fn check_references(inventory: &mut Inventory, budget: Option<usize>) -> Result<(), Error> {
    if !inventory.complete {
        return Ok(());
    }
    if budget.is_some() {
        // Only this private, not-yet-issued inventory may be reordered.
        // IDs were checked unique and sorted before entry.
        for material in [false, true] {
            let resource = |o: &Object| if material { o.material } else { o.mesh };
            inventory.objects.sort_unstable_by_key(|o| resource(o).id);
            if inventory.objects.windows(2).any(|pair| {
                let (a, b) = (resource(&pair[0]), resource(&pair[1]));
                a.id == b.id && a.version != b.version
            }) {
                return Err(Error::Mismatch);
            }
        }
        inventory.objects.sort_unstable_by_key(|o| o.id);
        return Ok(());
    }
    let mut refs = reserved(inventory.objects.len())?;
    for material in [false, true] {
        refs.clear();
        refs.extend(
            inventory
                .objects
                .iter()
                .map(|o| if material { o.material } else { o.mesh }),
        );
        refs.sort_unstable_by_key(|r: &Resource| r.id);
        if refs
            .windows(2)
            .any(|w| w[0].id == w[1].id && w[0].version != w[1].version)
        {
            return Err(Error::Mismatch);
        }
    }
    Ok(())
}

// Charge the requested payload before allocating, then retain the actual
// Vec capacity. No grow-and-copy step is allowed in the bounded planner.
fn budget_vec<T>(count: usize, left: &mut usize) -> Result<Vec<T>, Error> {
    let bytes = |n: usize| n.checked_mul(std::mem::size_of::<T>()).ok_or(Error::Allocation);
    if bytes(count)? > *left {
        return Err(Error::Allocation);
    }
    let v = reserved::<T>(count)?;
    *left = (*left).checked_sub(bytes(v.capacity())?).ok_or(Error::Allocation)?;
    Ok(v)
}

/// Exact shader coefficients, never reconstructed from a period name.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Projection {
    pub sun: [u32; 3],
    pub axes: [[u32; 3]; 2],
    pub origin: [u32; 2],
    pub pitch: [u32; 2], // one fine cell, metres
    pub fine: [u32; 2],
}

impl Projection {
    pub fn of(v: &View) -> Result<Self, Error> {
        let exact = |x: f64| x.is_finite() && (x as f32) as f64 == x;
        guard_build(v.s).map_err(|_| Error::InvalidInput)?;
        light07::view_ok(v.s, v.uf, v.vf).map_err(|_| Error::InvalidInput)?;
        // Use the same coefficient, pitch, grid and extent checks as DIR
        // publication before a malformed request could supersede a live job.
        View::from_parts(
            v.s,
            v.uf,
            v.vf,
            v.u0 as f32,
            v.v0 as f32,
            v.grid,
            v.dx as f32,
            v.dy as f32,
        )
        .map_err(|_| Error::InvalidInput)?;
        let wide_bits = |x: f32| f64::from(x).to_bits();
        if v.d.map(f64::to_bits) != v.s.map(wide_bits)
            || v.u.map(f64::to_bits) != v.uf.map(wide_bits)
            || v.v.map(f64::to_bits) != v.vf.map(wide_bits)
            || !v
                .u
                .into_iter()
                .chain(v.v)
                .all(|x| exact(x) && x.abs() <= 2.)
            || ![v.u0, v.v0]
                .into_iter()
                .all(|x| exact(x) && x.abs() <= 131072.)
            || ![v.dx, v.dy].into_iter().all(exact)
        {
            return Err(Error::InvalidInput);
        }
        // Preserve *every* shader bit, including the sign of a zero axis.
        let bits = |x: f64| (x as f32).to_bits();
        Ok(Self {
            sun: v.s.map(f32::to_bits),
            axes: [v.uf.map(f32::to_bits), v.vf.map(f32::to_bits)],
            origin: [v.u0, v.v0].map(bits),
            pitch: [v.dx, v.dy].map(bits),
            fine: v.grid,
        })
    }
}

// Dot-product extrema at AABB corners. Do not clip by camera, district,
// slope, z distance or height: every receiver in a column is a candidate.
fn rect(view: &View, b: Bounds, receiver: bool) -> Result<Option<Rect>, Error> {
    let corners: [[f32; 3]; 8] = std::array::from_fn(|i| {
        let mut p = std::array::from_fn(|j| if i & (1 << j) == 0 { b.lo[j] } else { b.hi[j] });
        if receiver {
            p[1] += ORIGIN_LIFT;
        }
        p
    });
    // Slightly outside the SS07 broad phase, including exact contacts.
    view.footprint(&corners, PAD + 1e-6)
        .map_err(|_| Error::InvalidInput)
}

/// A receiver outside this finite table still uses the current RT scene.
/// Preserve it in the impact list even when both clipped rectangles vanish.
/// Dot-product intervals are in metres and deliberately have no depth cut.
fn overlaps_column(view: &View, caster: Bounds, target: Bounds, receiver: bool) -> bool {
    [view.u, view.v].into_iter().all(|axis| {
        let interval = |b: Bounds, lift: bool| {
            let mut lo = 0.0;
            let mut hi = 0.0;
            for i in 0..3 {
                let dy = if lift && i == 1 { ORIGIN_LIFT } else { 0.0 };
                let a = f64::from(b.lo[i] + dy) * axis[i];
                let z = f64::from(b.hi[i] + dy) * axis[i];
                lo += a.min(z);
                hi += a.max(z);
            }
            (lo, hi)
        };
        let (a, b) = interval(caster, false);
        let (c, d) = interval(target, receiver);
        let margin = 2.0 * (PAD + 1e-6);
        a <= d + margin && c <= b + margin
    })
}

/// Union the *separate* edit envelopes. A cursor per visible-in-table
/// envelope, not per overlapping page. Never join unrelated districts by
/// bounding the whole batch. The heap emits spans in global page order.
fn closure(changes: &[Impact], cw: u32, ch: u32) -> Result<Vec<u32>, Error> {
    use std::{cmp::Reverse, collections::BinaryHeap};
    let mut cursors = BinaryHeap::new();
    for r in changes.iter().filter_map(|c| c.affected).map(Rect::pages) {
        if r.x0 >= r.x1 || r.y0 >= r.y1 || r.x1 > cw || r.y1 > ch {
            return Err(Error::InvalidInput);
        }
        let row = r.y0 * cw;
        cursors.try_reserve(1).map_err(|_| Error::Allocation)?;
        cursors.push(Reverse((row + r.x0, row + r.x1, r.y1 - r.y0)));
    }
    let mut ids = Vec::new();
    let mut end = 0;
    while let Some(Reverse((first, stop, left))) = cursors.pop() {
        if stop > end {
            let start = first.max(end);
            ids.try_reserve((stop - start) as usize).map_err(|_| Error::Allocation)?;
            ids.extend(start..stop);
            end = stop;
        }
        if left > 1 {
            cursors.push(Reverse((first + cw, stop + cw, left - 1)));
        }
    }
    layout::dirty_check(&ids, cw, ch).map_err(|_| Error::InvalidInput)?;
    Ok(ids)
}

// Old and new inventories are unique by ID. The bounded entry also
// accepts adjacent time-ordered segments for the same object's path.
fn edit_stream<'a>(
    old: &'a [Object], new: &'a [Object], motion: &'a [Motion],
) -> impl Iterator<Item = (u64, Option<&'a Object>, Option<&'a Object>, &'a [Motion])> {
    let (mut a, mut b, mut m) = (0usize, 0usize, 0usize);
    std::iter::from_fn(move || {
        if a == old.len() && b == new.len() && m == motion.len() {
            return None;
        }
        let id = old.get(a).map_or(u64::MAX, |o| o.id)
            .min(new.get(b).map_or(u64::MAX, |o| o.id))
            .min(motion.get(m).map_or(u64::MAX, |p| p.id));
        let before = old.get(a).filter(|o| o.id == id);
        let after = new.get(b).filter(|o| o.id == id);
        a += usize::from(before.is_some());
        b += usize::from(after.is_some());
        let start = m;
        while motion.get(m).is_some_and(|p| p.id == id) {
            m += 1;
        }
        Some((id, before, after, &motion[start..m]))
    })
}

// Minimal union at P1 page granularity, given the conservative input
// boxes. Do not project a rectangle spanning unrelated edits or bends.
// Count first, then emit once in row-major order. One fixed row of bits.
fn bounded_closure(
    changes: &[Impact], motion: &[Motion], view: &View, left: &mut usize,
) -> Result<Vec<u32>, Error> {
    let [cw, ch] = view.grid.map(|n| n / PAGE_SIDE);
    if cw == 0 || ch == 0 || cw > layout::COARSE_AXIS_MAX || ch > layout::COARSE_AXIS_MAX {
        return Err(Error::InvalidInput);
    }
    let mut scratch = *left;
    let mut sweeps = budget_vec::<Rect>(motion.len(), &mut scratch)?;
    for p in motion {
        if let Some(r) = rect(view, p.swept, false)? {
            sweeps.push(r.pages());
        }
    }
    let boxes = || changes.iter().flat_map(|c| {
        [c.old.as_ref(), c.new.as_ref()].into_iter().flatten().map(|p| p.rect.pages())
    }).chain(sweeps.iter().copied());
    let (mut first, mut last) = (ch, 0);
    for r in boxes() {
        if r.x0 >= r.x1 || r.y0 >= r.y1 || r.x1 > cw || r.y1 > ch {
            return Err(Error::InvalidInput);
        }
        first = first.min(r.y0);
        last = last.max(r.y1);
    }
    let walk = |mut emit: Option<&mut Vec<u32>>| -> Result<usize, Error> {
        let mut count = 0usize;
        let mut row = [0u64; (layout::COARSE_AXIS_MAX as usize + 63) / 64];
        let words = &mut row[..(cw as usize).div_ceil(64)];
        let mut y = first;
        while y < last {
            words.fill(0);
            let mut next = last;
            for r in boxes() {
                if r.y0 > y {
                    next = next.min(r.y0);
                    continue;
                }
                if y >= r.y1 {
                    continue;
                }
                next = y + 1;
                let lo = (r.x0 / 64) as usize;
                let hi = ((r.x1 - 1) / 64) as usize;
                let start = u64::MAX << (r.x0 % 64);
                let end = u64::MAX >> (63 - (r.x1 - 1) % 64);
                if lo == hi {
                    words[lo] |= start & end;
                } else {
                    words[lo] |= start;
                    words[lo + 1..hi].fill(u64::MAX);
                    words[hi] |= end;
                }
            }
            for (i, &bits) in words.iter().enumerate() {
                count = count.checked_add(bits.count_ones() as usize).ok_or(Error::Allocation)?;
                if count > scratch / std::mem::size_of::<u32>() {
                    return Err(Error::Allocation);
                }
                if let Some(ids) = emit.as_deref_mut() {
                    if count > ids.capacity() {
                        return Err(Error::Mismatch);
                    }
                    let mut mask = bits;
                    while mask != 0 {
                        ids.push(y * cw + i as u32 * 64 + mask.trailing_zeros());
                        mask &= mask - 1;
                    }
                }
            }
            y = next;
        }
        Ok(count)
    };
    let count = walk(None)?;
    let mut available = scratch;
    let mut ids = budget_vec::<u32>(count, &mut available)?;
    if walk(Some(&mut ids))? != count || ids.len() != count {
        return Err(Error::Mismatch);
    }
    layout::dirty_check(&ids, cw, ch).map_err(|_| Error::Mismatch)?;
    // Sweeps die before the receiver vector is reserved.
    *left -= scratch - available;
    Ok(ids)
}

/// Upload::coarse emits strictly ascending global indices. Coalesce only
/// adjacent members in one coarse row. Each rectangle lies inside one
/// original P2 bin since strip_rows is a multiple of PAGE_SIDE.
pub fn exact_dirty_strips(ids: &[u32], cw: u32, ch: u32) -> Option<Vec<Rect>> {
    let runs = layout::dirty_runs(ids, cw, ch).ok()?;
    let mut strips = Vec::new();
    for run in runs {
        strips.try_reserve(1).ok()?;
        strips.push(run.fine());
    }
    Some(strips)
}

// One gate for this plan, shared only with its single private repair.
// Both sentinels have first == u32::MAX, impossible for a coarse ID.
// 0 -> (first << 32 | end) -> 0 for each write, then the two one-way
// transitions below, including a grant with no writes at all.
const EXACT_DONE: u64 = u64::MAX - 1;
const SEALED: u64 = u64::MAX;

fn write_span(first: u32, end: u32) -> u64 {
    (u64::from(first) << 32) | u64::from(end)
}

struct LocalGate {
    base: [u32; layout::HEAD_WORDS],
    words: usize,
    binding: OnceLock<(usize, bool)>,
    used: OnceLock<u32>,
    window: AtomicU64,
}

impl LocalGate {
    // Allocation identity is a secondary guard against replacing the fork.
    // The immutable IDs, original ticket, resident key and header are also
    // required. No address is dereferenced or used to infer a version.
    fn bound(&self, dir: &DirBuf, direct: bool) -> bool {
        dir.words.len() == self.words
            && self.binding.get() == Some(&(dir.words.as_ptr() as usize, direct))
    }

    fn writing(&self, ci: u32) -> bool {
        let span = self.window.load(Ordering::Acquire);
        let first = (span >> 32) as u32;
        span < EXACT_DONE && first <= ci && ci < span as u32
    }
}

/// Implemented by S3's non-cloneable Exact. S6 has no dependency on the
/// index module. One successful non-empty traversal transfers the original
/// claim map, including an empty Vec when the physical cap is zero.
pub(super) trait ExactSeal {
    fn seal(self, ticket: layout::Ticket, dir: &DirBuf, direct: bool, runs: usize)
        -> Result<Option<Vec<u64>>, layout::Fault>;
}

/// P2 owns this across begin/run/end. It never borrows the request or
/// the movable Job. The single writer passes it through S3 Exact.
#[must_use]
pub struct Local {
    ticket: Ticket,
    gate: Arc<LocalGate>,
    ids: Arc<Vec<u32>>,
    header: [u32; layout::HEAD_WORDS],
    sun: [u32; 3],
    abi: u32,
    claims: Option<Vec<u64>>,
    direct: bool,
    at: usize,
    runs: usize,
    remaining: usize,
    failed: bool,
    finished: bool,
}

impl Drop for Local {
    fn drop(&mut self) {
        if !self.finished {
            let _ = self.ticket.revoke(Revoker::Producer);
        }
    }
}

impl Local {
    pub fn ticket(&self) -> layout::Ticket {
        self.ticket.layout_ticket()
    }

    pub fn direct(&self) -> bool {
        self.direct
    }

    /// Original authorization, never the unconsumed suffix.
    pub fn is_empty(&self) -> bool {
        self.ids.is_empty()
    }

    fn check(&self, dir: &DirBuf) -> Result<(), layout::Fault> {
        let state = if self.direct { STAGING } else { BUILDING };
        if self.ticket.state.load(Ordering::Acquire) != state || !self.ticket.permitted()
            || !self.gate.bound(dir, self.direct)
            || dir.words.get(..layout::HEAD_WORDS) != Some(&self.header[..])
        {
            return Err(layout::Fault::Snapshot);
        }
        Ok(())
    }

    /// Register BEFORE S3 touches coarse entries, even if no fine page
    /// will be written. Advance only after its actual commit returns Ok.
    pub fn submit(
        &mut self,
        dir: &mut DirBuf,
        rect: Rect,
        write: impl FnOnce(&mut DirBuf) -> Result<(), layout::Fault>,
    ) -> Result<(), layout::Fault> {
        if self.failed {
            return Err(layout::Fault::Snapshot);
        }
        self.failed = true;
        let result = self.write_piece(dir, rect, write);
        if result.is_ok() {
            self.failed = false;
        } else {
            let _ = self.ticket.revoke(Revoker::Producer);
        }
        result
    }

    fn write_piece(
        &mut self,
        dir: &mut DirBuf,
        rect: Rect,
        write: impl FnOnce(&mut DirBuf) -> Result<(), layout::Fault>,
    ) -> Result<(), layout::Fault> {
        use super::layout::Fault;
        self.check(dir)?;
        let [w, h] = dir.fine_grid();
        if self.remaining == 0 || !rect.aligned() || rect.x0 >= rect.x1
            || rect.y0 >= rect.y1 || rect.x1 > w || rect.y1 > h
        {
            return Err(Fault::Grid);
        }
        // Reborrow the immutable list at the committed offset. Include
        // one following ID: P1 allows a prefix, but this path requires
        // the entire next maximal run. No self-reference or suffix scan.
        let end = self.at.checked_add(rect.w() / PAGE_SIDE as usize).ok_or(Fault::Grid)?;
        if end > self.ids.len() {
            return Err(Fault::Check);
        }
        let limit = (end + 1).min(self.ids.len());
        let mut cursor = layout::DirtyCursor::for_dir(&self.ids[self.at..limit], dir)?;
        let piece = cursor.expect(rect)?;
        if cursor.peek() != Some(piece) {
            return Err(Fault::Check);
        }
        let start = self.ids[self.at];
        let stop = self.ids[end - 1] + 1;
        let span = write_span(start, stop);
        {
            // Close Direct permission even if the callback unwinds.
            struct Window<'a>(&'a AtomicU64);
            impl Drop for Window<'_> {
                fn drop(&mut self) {
                    self.0.store(0, Ordering::Release);
                }
            }
            self.gate.window.compare_exchange(0, span, Ordering::AcqRel, Ordering::Acquire)
                .map_err(|_| Fault::Snapshot)?;
            let _window = Window(&self.gate.window);
            write(dir)?;
        }
        self.check(dir)?;
        cursor.advance(piece)?;
        if self.at + cursor.consumed() != end {
            return Err(Fault::Check);
        }
        if end == self.ids.len() {
            cursor.finish()?;
        }
        self.at = end;
        self.remaining -= 1;
        Ok(())
    }

    /// The run owner gives up its only Exact here. Exact borrows the
    /// immutable strip list only; no reference escapes into the Job.
    pub(super) fn finish_exact(
        &mut self,
        dir: &DirBuf,
        exact: impl ExactSeal,
    ) -> Result<(), layout::Fault> {
        use super::layout::Fault;
        if self.failed {
            return Err(Fault::Snapshot);
        }
        self.failed = true;
        let result = (|| {
            self.check(dir)?;
            if self.remaining != 0 || self.at != self.ids.len()
                || self.is_empty() != (self.runs == 0)
                || self.gate.window.load(Ordering::Acquire) != 0
            {
                return Err(Fault::Check);
            }
            let claims = exact.seal(self.ticket(), dir, self.direct, self.runs)?;
            match &claims {
                None if self.is_empty() => {}
                Some(bits) if !self.is_empty()
                    && bits.len() == layout::claim_words(self.header[layout::H_PAGE_CAP]) => {}
                _ => return Err(Fault::Check),
            }
            self.check(dir)?;
            self.gate.window.compare_exchange(0, EXACT_DONE, Ordering::AcqRel, Ordering::Acquire)
                .map_err(|_| Fault::Snapshot)?;
            self.claims = claims;
            Ok(())
        })();
        if result.is_ok() {
            self.failed = false;
        } else {
            let _ = self.ticket.revoke(Revoker::Producer);
        }
        result
    }

    fn check_end(&self, dir: &DirBuf) -> Result<(), layout::Fault> {
        if self.failed || self.at != self.ids.len() || self.remaining != 0
            || self.gate.window.load(Ordering::Acquire) != EXACT_DONE
            || !self.gate.bound(dir, self.direct) || dir.words.len() < layout::HEAD_WORDS
            || self.ticket.state.load(Ordering::Acquire) != (if self.direct { STAGING } else { BUILDING })
            || !self.ticket.permitted()
            || (0..layout::HEAD_WORDS).any(|i| {
                !matches!(i, layout::H_PAGES_USED | layout::H_CHECK) && dir.words[i] != self.header[i]
            })
        {
            return Err(layout::Fault::Check);
        }
        Ok(())
    }

    fn seal(mut self, dir: &DirBuf, used: u32) -> Result<(), layout::Fault> {
        self.check_end(dir)?;
        self.gate.used.set(used).map_err(|_| layout::Fault::Snapshot)?;
        self.gate.window.compare_exchange(EXACT_DONE, SEALED, Ordering::AcqRel, Ordering::Acquire)
            .map_err(|_| layout::Fault::Snapshot)?;
        if !self.ticket.live() {
            return Err(layout::Fault::Snapshot);
        }
        self.finished = true;
        Ok(())
    }

    /// End owns the private fork and the only Local. A failure, including
    /// after P1 has written the checksum, drops Local while still armed.
    pub fn finish_checked(
        mut self, dir: &mut DirBuf, pool_words: usize, sun: [f32; 3], abi: u32,
    ) -> Result<(), layout::Fault> {
        self.check(dir)?;
        self.check_end(dir)?;
        let cap = self.header[layout::H_PAGE_CAP] as usize;
        if sun.map(f32::to_bits) != self.sun || abi != self.abi
            || cap.checked_mul(layout::PAGE_WORDS) != Some(pool_words)
        {
            return Err(layout::Fault::Snapshot);
        }
        let ticket = self.ticket();
        let used = match self.claims.take() {
            Some(mut bits) => {
                dir.seal_validated(pool_words, sun, ticket, abi, &mut bits)?
            }
            None if self.is_empty() => {
                // No dirty cells, hence no S3 claims. The base may still
                // name pages. Validate all of them, not an empty bitmap.
                if !(layout::HEAD_WORDS..=dir.words.len())
                    .contains(&(self.header[layout::H_DIR_WORDS] as usize))
                {
                    return Err(layout::Fault::Size);
                }
                dir.seal_header();
                dir.check(pool_words, sun, ticket, abi)?;
                dir.words[layout::H_PAGES_USED]
            }
            _ => return Err(layout::Fault::Check),
        };
        self.seal(dir, used)
    }

    /// Compatibility for P2's immutable fork. The header still carries
    /// the original count until P2 seals it. Validate the body here, save
    /// its exact occupancy, and require that count again at commit.
    pub fn finish(mut self, dir: &DirBuf) -> Result<(), layout::Fault> {
        self.check_end(dir)?;
        let words = (self.header[layout::H_PAGE_CAP] as usize)
            .checked_mul(layout::PAGE_WORDS).ok_or(layout::Fault::Size)?;
        dir.check(words, self.sun.map(f32::from_bits), self.ticket(), self.abi)?;
        let mut used = 0u32;
        if let Some(mut bits) = self.claims.take() {
            for (_, slot, _) in named_pages(dir) {
                let bit = 1u64 << (slot % 64);
                let word = bits.get_mut(slot / 64).ok_or(layout::Fault::Pool)?;
                if *word & bit == 0 {
                    return Err(layout::Fault::Check);
                }
                *word &= !bit;
                used = used.checked_add(1).ok_or(layout::Fault::Size)?;
            }
            if bits.iter().any(|&v| v != 0) {
                return Err(layout::Fault::Check);
            }
        } else if self.is_empty() {
            used = u32::try_from(named_pages(dir).count()).map_err(|_| layout::Fault::Size)?;
            if used != self.header[layout::H_PAGES_USED] {
                return Err(layout::Fault::Check);
            }
        } else {
            return Err(layout::Fault::Check);
        }
        self.seal(dir, used)
    }
}

/// P2 passes an exclusively owned fork of the exact resident, never
/// the resident itself. Verify authority before the only withdrawal.
pub fn prepare_local(
    plan: &Plan,
    resident: Option<Key>,
    dir: &mut DirBuf,
    ids: &[u32],
    direct: bool,
) -> Result<(Local, Vec<Rect>, Vec<u32>), Error> {
    if plan.ticket.state.load(Ordering::Acquire) != BUILDING || !plan.ticket.permitted() {
        return Err(Error::Stale);
    }
    let gate = plan.local.as_ref().ok_or(Error::Mismatch)?;
    let base = resident.ok_or(Error::Mismatch)?;
    if !plan.matches_scope(resident, Some(ids))
        || plan.next.deps.is_some_and(|d| d.direct != direct || d.runs)
        || plan.paths().is_some_and(|p| p.selected & (PATH_RUNS | PATH_CLUSTER) != 0)
        || gate.base[layout::H_SNAPSHOT] != base.snapshot
        || gate.base[layout::H_EPOCH] != base.epoch
        || dir.words.len() != gate.words || gate.words < layout::HEAD_WORDS
        || dir.ticket() != plan.layout_ticket() || dir.abi() != plan.abi()
        || dir.fine_grid() != plan.next.view.grid
    {
        return Err(Error::Mismatch);
    }
    // A checked resident's fork changes only these three header words.
    // This also bounds every offset used by the P1 withdrawal.
    if (0..layout::HEAD_WORDS).any(|i| {
        !matches!(i, layout::H_SNAPSHOT | layout::H_EPOCH | layout::H_CHECK)
            && gate.base[i] != dir.words[i]
    }) {
        return Err(Error::Mismatch);
    }
    plan.check_columns(column_flags(dir)?)?;
    let cursor = layout::DirtyCursor::for_dir(&plan.ids, dir).map_err(|_| Error::InvalidInput)?;
    let mut preview = cursor.restart();
    // Count runs before allocation. A geometrically grown Vec can exceed
    // even the one-Rect-per-authorised-cell bound used for admission.
    let mut runs = 0usize;
    while let Some(run) = preview.peek() {
        runs += 1;
        preview.advance(run).map_err(|_| Error::Mismatch)?;
    }
    preview.finish().map_err(|_| Error::Mismatch)?;
    let mut strips = reserved(runs)?;
    let mut preview = cursor.restart();
    while let Some(run) = preview.peek() {
        strips.push(run.fine());
        preview.advance(run).map_err(|_| Error::Mismatch)?;
    }
    preview.finish().map_err(|_| Error::Mismatch)?;
    // The validated base can retire at most its occupied slots. No
    // dense retirement vector for a mostly page-less directory.
    let mut retired = reserved(cursor.total().min(gate.base[layout::H_PAGES_USED] as usize))?;
    let mut header = [0; layout::HEAD_WORDS];
    header.copy_from_slice(&dir.words[..layout::HEAD_WORDS]);
    gate.binding.set((dir.words.as_ptr() as usize, direct)).map_err(|_| Error::Stale)?;
    let local = Local {
        ticket: plan.ticket.clone(),
        gate: gate.clone(),
        ids: plan.ids.clone(),
        header,
        sun: plan.key().inputs.projection.sun,
        abi: plan.abi(),
        claims: None,
        direct,
        at: 0,
        runs: strips.len(),
        remaining: strips.len(),
        failed: false,
        finished: false,
    };
    if !local.ticket.live() {
        return Err(Error::Stale);
    }
    layout::invalidate_cursor(dir, &cursor, &mut retired).map_err(|_| Error::Mismatch)?;
    if !local.ticket.live() {
        return Err(Error::Stale);
    }
    // Only Whole consumes retired slots. Direct still holds the old lease.
    Ok((local, strips, if direct { Vec::new() } else { retired }))
}

/// All inputs not local to one object. Resource is the device/pool epoch,
/// separate from the per-upload binding generation. Never key by pointer.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Inputs {
    /// Period and logical light generation. Never pack direction into a
    /// generation: Projection keeps all three unabridged IEEE words.
    pub light: Resource,
    pub projection: Projection,
    pub resource: Resource,
    pub algorithm: u64,
    pub quality: u64,
    pub selection: u64, // final fit/cap/opacity policy
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Key {
    pub inputs: Inputs,
    pub world: u64,
    pub city: u64, // version of the final opaque caster stream
    pub snapshot: u32,
    pub epoch: u32,
}

/// Immutable publisher facts attached to the globally unique epoch. These
/// are exact versions, not hashes of IDs or a camera-visible subset.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Dependencies {
    pub directions: u64, // all contributing directions, including moving lights
    pub casters: u64,    // complete final casting set; policy is Inputs::selection
    pub receivers: u64,  // complete receiver domain, including offscreen
    pub sun_w: u32,      // actual uniform, f32::to_bits
    pub columns: u32,    // includes AUX mode, SOLO, NEAR, SUPER and ROWS
    pub direct: bool,
    pub runs: bool,      // selected row allocation policy, not a promise of space
}

/// P2 Paths::bits. Intent is provenance only. Identity uses the selected
/// recipe, and publication requires the producer's matching final report.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct PathChoice {
    pub requested: u32,
    pub selected: u32,
}

const PATH_DIRECT: u32 = 1;
const PATH_ROWS: u32 = 1 << 1;
const PATH_RUNS: u32 = 1 << 2;
const PATH_DAY: u32 = 1 << 3;
const PATH_QUAD: u32 = 3 << 4;
const PATH_FUSED: u32 = 1 << 6;
const PATH_MERGE_GAP: u32 = 1 << 7;
const PATH_CLUSTER: u32 = 1 << 11;
const PATH_KNOWN: u32 = (1 << 12) - 1;
const RECIPE_MASK: u64 = 0xffff_00ff_ffff_0000;
const UNREPORTED: u8 = 0;
const MATCHED: u8 = 1;
const MISMATCHED: u8 = 2;
const CLOSED: u8 = 3;

impl PathChoice {
    /// Translate P2's selected paths to M2's process-wide feature bits.
    /// The layouts differ (notably Direct and Cluster2x2). Requested bits
    /// are only provenance and cannot stand in for an actual dependency.
    pub fn withdrawal_mask(self) -> u32 {
        use super::m2core::{F_DAYPROJ, F_DIRECT, F_QUAD2, F_ROWS, F_RUNS};
        let mut mask = 0;
        for (path, feature) in [
            (PATH_ROWS, F_ROWS), (PATH_RUNS, F_RUNS), (PATH_DAY, F_DAYPROJ),
            (PATH_DIRECT, F_DIRECT), (PATH_CLUSTER, F_QUAD2),
        ] {
            if self.selected & path != 0 {
                mask |= feature;
            }
        }
        mask
    }

    /// Automatic, forced lean and forced regular have different recipes.
    /// Call this before truncating either generated assembly or mode.
    pub fn algorithm_r20_code(
        self, assembly: u64, columns: u32, code: u8,
    ) -> Result<u64, Error> {
        if assembly > 0xff_ffff || code > 2 {
            return Err(Error::Mismatch);
        }
        self.algorithm(((0x0710 + u64::from(code)) << 48) | (assembly << 16), columns)
    }

    /// An entire three-library chain has ONE period, not a bit inferred
    /// from the current library name. Nonzero tags are provenance only:
    /// permits() deliberately excludes them until all three sites are signed.
    pub fn algorithm_r27_code(
        self, assembly: u64, columns: u32, lean: u8, period: u8,
    ) -> Result<u64, Error> {
        if period == 0 {
            return self.algorithm_r20_code(assembly, columns, lean);
        }
        if period > 2 || lean > 2 || assembly > 0xff_ffff {
            return Err(Error::Mismatch);
        }
        let version = 0x0720u64 + 4 * u64::from(period - 1) + u64::from(lean);
        self.algorithm((version << 48) | (assembly << 16), columns)
    }

    /// R18 already used every assembly bit. Give all three lean-page
    /// selections distinct recipe versions, including Auto vs legacy 070A.
    /// Preserve the low path field, column byte and fit/quality policy.
    pub fn algorithm_r19(
        self, assembly: u64, columns: u32, lean: Option<bool>,
    ) -> Result<u64, Error> {
        if assembly > 0xff_ffff {
            return Err(Error::Mismatch);
        }
        let tag: u64 = match lean {
            None => 0x070b,
            Some(false) => 0x070c,
            Some(true) => 0x070d,
        };
        self.algorithm((tag << 48) | (assembly << 16), columns)
    }

    /// M2's generated constant is 0 = auto, 1 = on, 2 = off.
    pub fn algorithm_r19_code(
        self, assembly: u64, columns: u32, code: u8,
    ) -> Result<u64, Error> {
        self.algorithm_r19(assembly, columns, match code {
            0 => None,
            1 => Some(true),
            2 => Some(false),
            _ => return Err(Error::Mismatch),
        })
    }

    pub fn algorithm(self, recipe: u64, columns: u32) -> Result<u64, Error> {
        let p = self.selected;
        if recipe & !RECIPE_MASK != 0 || columns > 0xff || p & !PATH_KNOWN != 0
            || p & PATH_QUAD != 0
            || p & (PATH_RUNS | PATH_CLUSTER) == (PATH_RUNS | PATH_CLUSTER)
            || (p & PATH_ROWS != 0) != (columns & layout::COL_ROWS != 0)
        {
            return Err(Error::Mismatch);
        }
        // R25 S4/S5: only the explicitly tagged independent readers use
        // this matrix. Existing regular and archival encoders are intact.
        // Bit positions are M2 ASSEMBLY_KEYS, not P2's path flags.
        let tag = recipe >> 48;
        if (0x0720..=0x072f).contains(&tag)
            && (!matches!(tag, 0x0720..=0x0722 | 0x0724..=0x0726)
                || ((recipe >> 16) & 0xff_ffff) != 1 << 20
                || columns != 0)
        {
            // S4/S5 trial: shared reader alone, no extra columns or heads.
            return Err(Error::Mismatch);
        }
        if (0x0713..=0x071f).contains(&tag) {
            let a = (recipe >> 16) & 0xff_ffff;
            let other_reader = (1 << 3) | (1 << 4) | (1 << 7) | (1 << 17);
            let needs_tail = 1 | (1 << 2) | (1 << 8) | (1 << 11) | (1 << 15) | (1 << 21);
            if !matches!(tag, 0x0714..=0x0716 | 0x0718 | 0x071a)
                || a & (1 << 20) == 0 || a & other_reader != 0
                || (columns & layout::COL_ROWS != 0 && a & (1 << 13) == 0)
                || (a & (7 << 14)).count_ones() > 1
                || (tag == 0x0715 && (a & (1 << 5) == 0 || a & (3 << 22) == 0))
                || (matches!(tag, 0x0718 | 0x071a)
                    && (columns & !layout::COL_ROWS != 0 || a & needs_tail != 0))
            {
                return Err(Error::Mismatch);
            }
        }
        // M2 can keep the old call site with its three-way choice in
        // Inputs::quality. In that case Auto encodes zero, so the recipe
        // itself MUST advance. Reserve 070E for that compatibility layout.
        // permits() re-encodes too: it will reject a stored raw 070A key.
        let recipe = if recipe >> 48 == 0x070a {
            (0x070e_u64 << 48) | (recipe & 0x0000_00ff_ffff_0000)
        } else {
            recipe
        };
        Ok(recipe | (u64::from(columns) << 40) | u64::from(p))
    }

    fn permits(self, key: Key, deps: Dependencies) -> bool {
        let p = self.selected;
        let algorithm = key.inputs.algorithm;
        // Historical encoders remain available for reading provenance.
        // No R18/R19 ticket, including Auto, can authorize a fresh build.
        if !matches!(algorithm >> 48, 0x0710..=0x0712 | 0x0714..=0x0716 | 0x0718 | 0x071a)
            || !(1..=3).contains(&key.inputs.quality)
        {
            return false;
        }
        self.algorithm(algorithm & RECIPE_MASK, deps.columns) == Ok(algorithm)
            && (p & PATH_DIRECT != 0) == deps.direct
            && (p & PATH_RUNS != 0) == deps.runs
            && (p & PATH_DAY == 0 || (key.inputs.light.id == 1
                && p & (PATH_QUAD | PATH_FUSED) == 0
                && deps.columns & (layout::COL_AUX_COVER | layout::COL_NEAR) == 0))
    }
}

pub fn abi_for_columns(columns: u32) -> u32 {
    layout::columns_abi(columns)
}

impl Dependencies {
    // Only changes covered by two complete object inventories can be local.
    // Any inclusion/fit or receiver-domain policy change must also advance
    // Inputs::selection. collect checks each changed set has an actual delta.
    fn same_policy(self, old: Self) -> bool {
        self == Self { casters: self.casters, receivers: self.receivers, ..old }
    }

    fn valid(self, key: Key, view: &View) -> bool {
        self.directions != 0 && self.casters != 0 && self.receivers != 0
            && key.city != 0 && key.inputs.resource.version != 0
            && (0x0080_0000..0x7f80_0000).contains(&self.sun_w)
            && light07::day_of(view.s) == Some(self.sun_w > 0x3f00_0000)
            && columns_match(view.s, self.columns)
    }
}

/// Issued by the producer of the *actual*, immutable, post-fit AS stream.
/// No pointer, Buffer, or geometry copy is retained in a plan or a lease.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct AsStamp {
    pub snapshot: u32,
    pub city: u64,
    pub resource: Resource,
    pub triangles: usize,
}

impl AsStamp {
    pub fn vertex_count(self) -> Result<usize, Error> {
        // Same city limit as trace::finish_fleet, before any slice creation.
        if self.triangles == 0 || self.triangles > (1 << 24) {
            return Err(Error::InvalidInput);
        }
        self.triangles.checked_mul(3).ok_or(Error::InvalidInput)
    }

    pub fn byte_len(self) -> Result<usize, Error> {
        self.vertex_count()?
            .checked_mul(std::mem::size_of::<[f32; 3]>())
            .filter(|&n| n <= isize::MAX as usize)
            .ok_or(Error::InvalidInput)
    }

    pub fn matches(self, key: Key) -> bool {
        self.snapshot != 0 && self.snapshot == key.snapshot
            && self.city != 0 && self.city == key.city
            && self.resource.id != 0 && self.resource.version != 0 && self.resource == key.inputs.resource
            && self.byte_len().is_ok()
    }
}

impl Plan {
    fn require_source(&self, actual: AsStamp) -> Result<(), Error> {
        if !self.ticket.live() {
            return Err(Error::Stale);
        }
        if !actual.matches(self.key()) || self.next.source.is_some_and(|s| s != actual) {
            return Err(Error::Mismatch);
        }
        Ok(())
    }

    /// Borrow only during a private build. P2 must discard a staged result
    /// if the ticket dies while building. Publication is a separate step.
    /// The result cannot borrow the callback's slice.
    pub fn with_as_points<T>(
        &self,
        actual: AsStamp,
        points: &[[f32; 3]],
        build: impl FnOnce(&[[f32; 3]]) -> T,
    ) -> Result<T, Error> {
        self.require_source(actual)?;
        if points.len() != actual.vertex_count()? {
            return Err(Error::Mismatch);
        }
        let result = build(points);
        self.require_source(actual)?;
        Ok(result)
    }

    /// Visit the exact post-fit source in bounded, complete triangle slices.
    /// The visitor can only mutate private work. Discard it on any error.
    /// An unfinished visitor cannot claim a successful upload via this API.
    pub fn with_as_chunks(
        &self,
        actual: AsStamp,
        points: &[[f32; 3]],
        triangles_per_chunk: usize,
        mut visit: impl FnMut(usize, &[[f32; 3]]) -> Result<(), Error>,
    ) -> Result<(), Error> {
        self.require_source(actual)?;
        if self.next.source != Some(actual) || points.len() != actual.vertex_count()?
            || triangles_per_chunk == 0 || triangles_per_chunk > 65_536
        {
            return Err(Error::Mismatch);
        }
        let mut first = 0;
        for chunk in points.chunks(triangles_per_chunk * 3) {
            self.require_source(actual)?;
            if chunk.iter().flatten().any(|v| !v.is_finite()) {
                let _ = self.ticket.revoke(Revoker::Producer);
                return Err(Error::InvalidInput);
            }
            if let Err(error) = visit(first, chunk) {
                let _ = self.ticket.revoke(Revoker::Producer);
                return Err(error);
            }
            first += chunk.len() / 3;
        }
        self.require_source(actual)
    }

    /// Producer replays fit and the exact class/primitive order on demand.
    /// Never infer a stream from the compacted acceleration structure.
    pub fn with_rebuilt_points<T>(
        &self,
        expected: AsStamp,
        acquire: impl FnOnce() -> Result<(AsStamp, Vec<[f32; 3]>), Error>,
        build: impl FnOnce(&[[f32; 3]]) -> T,
    ) -> Result<T, Error> {
        self.require_source(expected)?;
        // Legacy desktop-only callback. iOS and budgeted recovery must
        // acquire RecoveryPoints before a producer is allowed to run.
        if cfg!(target_os = "ios") || self.recovery_taken.swap(true, Ordering::AcqRel) {
            return Err(Error::Stale);
        }
        let (actual, points) = acquire()?;
        if actual != expected {
            return Err(Error::Mismatch);
        }
        self.require_source(actual)?;
        if points.len() != actual.vertex_count()?
            || points.iter().flatten().any(|v| !v.is_finite())
        {
            return Err(Error::InvalidInput);
        }
        self.with_as_points(actual, &points, build)
    }
}

// The recovery debit never owns a GPU command. Keep it separate from both
// fixed scene holds and declare it before the allocation it protects.
struct RecoveryDebit(SceneHold, Option<SceneUse>);

impl RecoveryDebit {
    // Vertex capacity is priced independently of logical length. Extra
    // includes the producer's maximum temporary storage and overhead.
    fn reserve(
        stamp: AsStamp, live: &'static AtomicU64, observed: u64, limit: u64,
        capacity: usize, extra: u64,
    ) -> Result<Self, Error> {
        if stamp.snapshot == 0 || stamp.city == 0 || stamp.resource.id == 0
            || stamp.resource.version == 0 || observed == 0 || extra == 0
            || capacity < stamp.vertex_count()?
            || capacity > isize::MAX as usize / std::mem::size_of::<[f32; 3]>()
        {
            return Err(Error::InvalidInput);
        }
        let bytes = u64::try_from(capacity).ok()
            .and_then(|n| n.checked_mul(std::mem::size_of::<[f32; 3]>() as u64))
            .and_then(|n| n.checked_add(extra)).ok_or(Error::Exhausted)?;
        if observed.checked_add(bytes).is_none_or(|n| n == u64::MAX) {
            return Err(Error::Exhausted);
        }
        let (hold, owner) = SceneHold::reserve(live, observed, bytes, limit)
            .ok_or(Error::Exhausted)?;
        Ok(Self(hold, Some(owner)))
    }
}

impl Drop for RecoveryDebit {
    fn drop(&mut self) {
        drop(self.1.take());
        if self.0.seal(0, 0) {
            // Counter corruption must retain the debit, never wrap or
            // subtract from some other reservation.
            let _ = self.0.release();
        }
    }
}

/// Single-use CPU stream permit. Move into the worker. A failed spawn
/// drops the guard and the debit without invoking the producer. This
/// permit cannot refund the build, the scene, or any GPU command.
#[must_use]
pub struct RecoveryPoints {
    stamp: AsStamp,
    order: u64,
    capacity: usize,
    guard: BuildGuard,
    debit: RecoveryDebit,
}

impl RecoveryPoints {
    pub fn with_points<T>(
        self, plan: &Plan,
        fill: impl FnOnce(&mut [[f32; 3]], &dyn Fn() -> bool) -> Result<(AsStamp, u64), Error>,
        build: impl FnOnce(&[[f32; 3]]) -> T,
    ) -> Result<T, Error> {
        // Declare the debit before everything it funds. Even an unwind in
        // fill or build destroys the point vector before refunding it.
        let Self { stamp, order, capacity, guard, debit: _debit } = self;
        let (fill, build) = (fill, build);
        if !guard.0.as_ref().is_some_and(|t| t.same(plan.ticket())) {
            return Err(Error::Mismatch);
        }
        let result = with_point_buffer(stamp, capacity, order,
            || plan.ticket.cancelled(), fill, |points| plan.with_as_points(stamp, points, build))??;
        guard.handoff();
        Ok(result)
    }
}

// Fill in place, with a distinct order witness from the AS publisher.
// Neither caller can return a borrow into this temporary allocation.
fn with_point_buffer<T>(
    stamp: AsStamp, capacity: usize, order: u64, stop: impl Fn() -> bool,
    fill: impl FnOnce(&mut [[f32; 3]], &dyn Fn() -> bool) -> Result<(AsStamp, u64), Error>,
    use_points: impl FnOnce(&[[f32; 3]]) -> T,
) -> Result<T, Error> {
    if stop() { return Err(Error::Stale); }
    let count = stamp.vertex_count()?;
    if order == 0 || count > capacity { return Err(Error::InvalidInput); }
    let mut points = reserved::<[f32; 3]>(count)?;
    if points.capacity() > capacity { return Err(Error::Exhausted); }
    const CHUNK: usize = 3 * 1024;
    while points.len() < count {
        if stop() { return Err(Error::Stale); }
        points.resize((points.len() + CHUNK).min(count), [f32::NAN; 3]);
    }
    if stop() { return Err(Error::Stale); }
    let (actual, actual_order) = fill(&mut points, &stop)?;
    if actual != stamp || actual_order != order { return Err(Error::Mismatch); }
    for chunk in points.chunks(CHUNK) {
        if stop() { return Err(Error::Stale); }
        if chunk.iter().flatten().any(|x| !x.is_finite()) { return Err(Error::InvalidInput); }
    }
    if stop() { return Err(Error::Stale); }
    Ok(use_points(&points))
}

/// Consume one C02 batch and borrow its final post-fit AS stream twice.
/// The caller has already reserved both private builds, retained scenes
/// and workspace. capacity (vertices) and extra (producer scratch, allocator
/// and accounting overhead in bytes) are certified upper bounds, not hints.
/// The publisher supplies order independently for each direction and the
/// actual producer returns its own identity. Do not infer it from length.
///
/// A build callback may only stage private data. Keep each direction's
/// discard owner outside this call, including if a callback is cancelled.
/// Publication still needs the corresponding Tracker and P2 receipt.
pub fn with_recovery_pair<T>(
    batch: super::admit07::Batch07,
    plans: [&Plan; 2], stamp: AsStamp, order: [u64; 2],
    live: &'static AtomicU64, observed: u64, limit: u64,
    capacity: usize, extra: u64,
    fill: impl FnOnce(&mut [[f32; 3]], &dyn Fn() -> bool)
        -> Result<(AsStamp, u64), Error>,
    mut build: impl FnMut(usize, &Plan, &[[f32; 3]]) -> T,
) -> Result<[Result<T, Error>; 2], Error> {
    let stop = || plans.iter().all(|p| p.ticket.cancelled());
    if stop() {
        return Err(Error::Stale);
    }
    let now = batch.built_for();
    let [day, dusk] = plans;
    let common = day.next.deps.ok_or(Error::Mismatch)?;
    if [now.publisher, now.accel, now.blocks, now.lights] != [stamp.snapshot; 4]
        || order[0] == 0 || order[0] != order[1]
        || day.ticket.pool == dusk.ticket.pool || day.key().epoch == dusk.key().epoch
        || day.key().world != dusk.key().world
    {
        return Err(Error::Mismatch);
    }
    for (dir, p) in plans.iter().enumerate() {
        let key = p.key();
        let deps = p.next.deps.ok_or(Error::Mismatch)?;
        if !p.all() || p.next.paths.is_none() || p.next.source != Some(stamp)
            || !stamp.matches(key) || !key.valid_light() || key.inputs.light.id != dir as u64 + 1
            || deps.casters != common.casters || deps.receivers != common.receivers
            || deps.directions != common.directions || p.ticket.pool.is_none()
            || batch.admitted(dir) != Some(key.epoch) || key.epoch == 0
            || p.ticket.stamp.epoch != key.epoch || p.ticket.stamp.snapshot != stamp.snapshot
        {
            return Err(Error::Mismatch);
        }
    }
    let _debit = RecoveryDebit::reserve(stamp, live, observed, limit, capacity, extra)?;
    let claimed = plans.map(|p| {
        if !p.ticket.live() || p.recovery_taken.swap(true, Ordering::AcqRel) { return false; }
        p.budget_required.store(true, Ordering::Release);
        true
    });
    let stop = || plans.iter().enumerate().all(|(i, p)| !claimed[i] || p.ticket.cancelled());
    let mut results: [Result<T, Error>; 2] = with_point_buffer(
        stamp, capacity, order[0], stop, fill, move |points| {
            std::array::from_fn(|dir| {
                if !claimed[dir] { return Err(Error::Stale); }
                let p = plans[dir];
                p.with_as_points(stamp, points, |slice| build(dir, p, slice))
            })
        },
    )?;
    // The first ticket can expire during the second callback. Never use
    // the other ticket as its witness, even for identical AS bytes.
    for (p, result) in plans.iter().zip(results.iter_mut()) {
        if p.ticket.cancelled() {
            *result = Err(Error::Stale);
        }
    }
    Ok(results)
}

/// A profile is identified by the exact projection AND this resource.
/// The publisher may intentionally inherit the same light generation
/// through a geometry-only edit. Sky direction is always checked as well.
pub fn solar_light(period: u32, sun: [f32; 3], light_gen: u64) -> Result<Resource, Error> {
    guard_build(sun).map_err(|_| Error::InvalidInput)?;
    let expected = match light07::day_of(sun) {
        Some(true) => 1,
        Some(false) => 2,
        None => return Err(Error::InvalidInput),
    };
    if period != expected || light_gen == 0 {
        return Err(Error::InvalidInput);
    }
    Ok(Resource { id: u64::from(period), version: light_gen })
}

impl Key {
    fn valid_light(&self) -> bool {
        let light = self.inputs.light;
        let Ok(period) = u32::try_from(light.id) else {
            return false;
        };
        light.version <= self.world
            && solar_light(period, self.inputs.projection.sun.map(f32::from_bits), light.version)
                == Ok(light)
    }
}

/// C05 Snapshot::mirror(). Indices 0..7 are Geometry, Rt, Material, Shadow,
/// Lighting, GlassMask, Segments. Index 7 is reserved and must stay empty.
pub type CoreMirror = (u64, [u64; 3], [u64; 8]);

/// Actual submission records, never copied from the candidate DIR. Passes
/// are logical snapshot stamps. Subresources carry their physical part IDs.
pub struct CoreUse {
    pub bound: CoreMirror,
    pub required: u8,
    pub main: u32,
    pub shadow: u32,
    pub mirror: u32,
    pub instances: u64,
    pub hits: u64,
    pub blocks: u64,
}

/// A frame comes from one immutable scene. Validate the independent stamps
/// from the actual bound resources, never derive them from the solar header.
#[derive(Clone, Copy, Debug)]
pub struct Frame {
    pub key: Key,
    pub main: u32,
    pub shadow: u32,
    pub mirror: u32,
    pub geometry: u32,
    pub instances: u32,
    pub materials: u32,
    pub hits: u32,
    pub acceleration: u32,
    /// Includes the 64 m height early-out in town_sun (runs *before* RT).
    pub blocks: u32,
}

impl Frame {
    /// Required when attached to CORE. Snapshot::mirror is the *committed*
    /// vector. Inherited older physical versions are legal only if that exact
    /// version is still named by the publisher and is the one being bound.
    pub fn from_core(key: Key, committed: CoreMirror, used: CoreUse) -> Result<Self, Error> {
        let (world, vv, parts) = committed;
        let present = parts
            .iter()
            .enumerate()
            .fold(0u8, |mask, (i, &g)| mask | (u8::from(g != 0) << i));
        const SOLAR_REQUIRED: u8 = 0b0001_1111;
        if key.world != world
            || !key.valid_light()
            || key.snapshot == 0
            || world == 0
            || u32::try_from(world).ok() != Some(key.snapshot)
            || vv.iter().any(|&n| n == 0 || n > world)
            || vv
                != [
                    key.city,
                    key.inputs.light.version,
                    key.inputs.resource.version,
                ]
            || committed != used.bound
            || parts[7] != 0
            || parts.iter().any(|&g| g > world)
            || present != used.required
            || present & SOLAR_REQUIRED != SOLAR_REQUIRED
            || used.instances != parts[0]
            || used.hits != parts[1]
            || used.blocks != parts[3]
        {
            return Err(Error::Mismatch);
        }
        let frame = Self {
            key,
            main: used.main,
            shadow: used.shadow,
            mirror: used.mirror,
            geometry: key.snapshot,
            instances: key.snapshot,
            materials: key.snapshot,
            hits: key.snapshot,
            acceleration: key.snapshot,
            blocks: key.snapshot,
        };
        if !frame.coherent() {
            return Err(Error::Mismatch);
        }
        Ok(frame)
    }

    /// A re-used allocation still needs a C05 proof for the new snapshot.
    /// These are independent logical publication stamps, never DIR values.
    pub fn coherent(&self) -> bool {
        self.key.world != 0
            && self.key.snapshot != 0
            && [
                self.main,
                self.shadow,
                self.mirror,
                self.geometry,
                self.instances,
                self.materials,
                self.hits,
                self.acceleration,
                self.blocks,
            ]
            .iter()
            .all(|&s| s == self.key.snapshot)
    }
}

/// Frozen by the frame owner for ONE direction. The log is retained
/// outside the worker and may be read again after a rejected publication.
pub struct StableBatch<'a> {
    pub base: Option<Key>,
    pub target: Key,
    pub floor: f32,
    pub dirs: super::shadow07::BlocksDirs,
    pub complete: bool,
    pub log: &'a super::admit07::ImpactAcc07,
}

#[derive(Clone, Copy, PartialEq, Eq)]
struct ImpactDomain {
    floor: u32,
    dirs: super::shadow07::BlocksDirs,
}

impl StableBatch<'_> {
    fn domain(&self, key: Key, deps: Dependencies, inventory: &Inventory) -> Option<ImpactDomain> {
        use super::{admit07, shadow07};
        let sun = key.inputs.projection.sun.map(f32::from_bits);
        let day = self.dirs.day.map(f32::from_bits);
        let dusk = self.dirs.dusk.map(f32::from_bits);
        // prepare already excluded missing identities. A nonempty
        // stamped opaque stream must also have a known caster.
        if !self.complete || self.target != key || !self.floor.is_finite()
            || key.inputs.resource.id == 0 || !inventory.complete
            || !inventory.objects.iter().any(|o| o.caster)
            || inventory.objects.iter().any(|o| o.receiver && o.bounds.lo[1] < self.floor)
            || admit07::blocks_dirs(day, dusk) != Some(self.dirs)
            || light07::day_of(day) != Some(true) || light07::day_of(dusk) != Some(false)
            || !shadow07::blocks_dir_ok(&self.dirs, sun, f32::from_bits(deps.sun_w))
        {
            return None;
        }
        Some(ImpactDomain { floor: self.floor.to_bits(), dirs: self.dirs })
    }

    /// Region07 contains no object ID. A nonempty list alone is insufficient.
    /// Consume the exact multiset of both endpoints and every segment,
    /// independently of insertion order. Reorder only the private result.
    fn impact(
        &self, base: &Scene, next: &Inventory, motion: &[Motion], left: &mut usize,
    ) -> Result<super::admit07::Impact07, Reason> {
        use super::admit07::{Edit07, Impact07, ImpactAcc07, Region07};
        // Never project a previously moved building into just the new
        // light basis. The merged edit/relight transaction must invalidate
        // both blocks fields and every receiver before a local write.
        if base.domain.map_or(true, |d| d.dirs != self.dirs)
            || base.key.inputs.light != self.target.inputs.light
            || super::shadow07::relight_scope(
                base.key.inputs.projection.sun.map(f32::from_bits),
                self.target.inputs.projection.sun.map(f32::from_bits),
            ) != super::shadow07::Relit::Same
        {
            return Err(Reason::InputsChanged);
        }
        if self.base != Some(base.key) || self.log.base() != Some(base.key.snapshot)
            || motion.iter().any(|p| p.id == 0)
        {
            return Err(Reason::MissingImpact);
        }
        // C02 emits at most three records per Move. Allow for Vec growth
        // and the preceding allocation while it grows. Its input belongs
        // to the publisher. Only the resulting capacity survives take().
        let entries = self.log.len().checked_mul(3).ok_or(Reason::DirtyBudget)?;
        let reserve = if entries == 0 { 0 } else {
            entries.max(4).checked_next_power_of_two()
                .and_then(|n| n.checked_mul(std::mem::size_of::<Region07>()))
                .and_then(|n| n.checked_mul(2)).ok_or(Reason::DirtyBudget)?
        };
        if reserve > *left || reserve > isize::MAX as usize {
            return Err(Reason::DirtyBudget);
        }
        let sun = self.target.inputs.projection.sun.map(f32::from_bits);
        let mut impact = self.log.take(self.floor, sun, &self.dirs);
        let regions = match &mut impact {
            Impact07::Whole(_) => return Err(Reason::MissingImpact),
            Impact07::Nothing if base.inventory.objects == next.objects && motion.is_empty() =>
                return Ok(Impact07::Nothing),
            Impact07::Nothing => return Err(Reason::MissingImpact),
            Impact07::Regions(r) if !r.is_empty() => r,
            Impact07::Regions(_) => return Err(Reason::MissingImpact),
        };
        let bytes = regions.capacity().checked_mul(std::mem::size_of::<Region07>())
            .ok_or(Reason::DirtyBudget)?;
        *left = (*left).checked_sub(bytes).ok_or(Reason::DirtyBudget)?;
        // Replay the ID-bearing source through C02's actual merger. Keep
        // the publisher's region list as the sole retained result. Only a
        // bounded scratch batch overlaps it, including Vec growth.
        let pair = std::mem::size_of::<Edit07>() + std::mem::size_of::<Region07>();
        let mut chunk = 32usize;
        while chunk > 4 && (chunk > regions.len() || 2 * chunk * pair > *left) {
            chunk /= 2;
        }
        if 2 * chunk * pair > *left {
            return Err(Reason::DirtyBudget);
        }
        let mut expected = ImpactAcc07::new();
        if !expected.bind_base(base.key.snapshot) {
            return Err(Reason::MissingImpact);
        }
        let mut at = 0usize;
        let mut flush = |acc: &mut ImpactAcc07| -> Result<(), Reason> {
            if acc.is_empty() {
                return Ok(());
            }
            let Impact07::Regions(batch) = acc.take(self.floor, sun, &self.dirs) else {
                return Err(Reason::MissingImpact);
            };
            if batch.len() != acc.len() {
                return Err(Reason::MissingImpact);
            }
            for item in batch {
                let offset = regions[at..].iter().position(|r| *r == item)
                    .ok_or(Reason::MissingImpact)?;
                regions.swap(at, at + offset);
                at += 1;
            }
            acc.clear();
            if !acc.bind_base(base.key.snapshot) {
                return Err(Reason::MissingImpact);
            }
            Ok(())
        };
        let bounds = |b: Bounds| [b.lo[0], b.lo[1], b.lo[2], b.hi[0], b.hi[1], b.hi[2]];
        for (_, old, new, path) in edit_stream(&base.inventory.objects, &next.objects, motion) {
            if old == new && path.is_empty() {
                continue;
            }
            if expected.len() + 2 > chunk {
                flush(&mut expected)?;
            }
            // C02 records a material-only occlusion edit once per reference.
            // A moving reference still needs both endpoints and every sweep.
            if let (Some(a), Some(b)) = (old, new) {
                if path.is_empty() && a.material != b.material && a.bounds == b.bounds
                    && a.mesh == b.mesh && a.transform == b.transform && a.region == b.region
                {
                    expected.record_material(&[bounds(a.bounds)], true);
                    continue;
                }
            }
            // C02 can elide identical boxes. The records here may still
            // differ in material, visibility, mesh, or reference version.
            // Split removal and insertion to preserve their multiplicity.
            if let Some(o) = old {
                expected.record(Some(bounds(o.bounds)), None, &[]);
            }
            if let Some(o) = new {
                expected.record(None, Some(bounds(o.bounds)), &[]);
            }
            for p in path {
                if expected.len() == chunk {
                    flush(&mut expected)?;
                }
                expected.record(None, None, &[bounds(p.swept)]);
            }
        }
        flush(&mut expected)?;
        if at != regions.len() {
            return Err(Reason::MissingImpact);
        }
        Ok(impact)
    }
}

struct Scene {
    domain: Option<ImpactDomain>,
    view: View,
    key: Key,
    inventory: Inventory,
    columns: Option<u32>,
    deps: Option<Dependencies>,
    source: Option<AsStamp>,
    paths: Option<PathChoice>,
}

// Only the private Plan holds a budget approval. RingBusy retries read
// the very same immutable split and receipt, never a new checkout.
struct StageBudget {
    solar: usize,
    split: super::upload::PeakSplit,
    receipt: OnceLock<super::upload::BuildCharge>,
}

impl StageBudget {
    // This check is shared by the last pre-activation read and the commit
    // under the tracker lock. A numerical fit alone never identifies a job.
    fn accepts(&self, plan: &Plan, direct: bool, charge: &super::upload::BuildCharge)
        -> Result<(), Error>
    {
        let key = plan.key();
        let ticket = plan.layout_ticket();
        let deps = plan.next.deps.ok_or(Error::Mismatch)?;
        let paths = plan.paths().ok_or(Error::Mismatch)?;
        if charge.ticket != Some(ticket) || !ticket.live() || plan.ticket.pool.is_none()
            || ticket.snapshot != key.snapshot || ticket.epoch != key.epoch
            || charge.direct != direct || deps.direct != direct || !paths.permits(key, deps)
            || !plan.next.source.is_some_and(|s| s.matches(key))
            || !plan.all() || direct || deps.runs || key.inputs.selection as u32 != 16384
            || charge.writer_inline_bytes != Some(2048) || charge.claims_actual != 2048
            || self.split.items.claimed != 2048 || charge.writer_list_bytes != Some(65536)
            || self.split.resident < 65536 + 2048
        {
            return Err(Error::Mismatch);
        }
        let period = u32::try_from(key.inputs.light.id).map_err(|_| Error::Mismatch)?;
        SerialBuild::receipt_fits(period, &self.split, charge)
    }
}

pub struct Plan {
    impact: Option<super::admit07::Impact07>,
    ticket: Ticket,
    // A replacement must enter the same ledger before touching even
    // private pages. This shares the existing physical identity only.
    direct_pool: Option<Arc<PoolIdentity>>,
    path_state: AtomicU8,
    recovery_taken: AtomicBool,
    budget: OnceLock<StageBudget>,
    budget_required: AtomicBool,
    local: Option<Arc<LocalGate>>,
    base: Option<Arc<Scene>>,
    next: Arc<Scene>,
    reason: Option<Reason>,
    global_only: bool,
    // Sorted closure shared with Upload. Full builds use an implicit range.
    ids: Arc<Vec<u32>>,
    changes: Vec<Impact>,
    world_sweep: Option<Bounds>,
    receivers: Vec<u64>,
}

impl Drop for Plan {
    fn drop(&mut self) {
        // An Upload, a Guard callback or a Local may outlive the last
        // Plan. None of them can publish without the original Plan.
        // Never revoke an already activated directory here.
        let _ = self.ticket.reject_build();
    }
}

fn footprint(v: &View, object: Option<&Object>) -> Result<Option<Footprint>, Error> {
    let Some(o) = object.filter(|o| o.caster) else {
        return Ok(None);
    };
    Ok(rect(v, o.bounds, false)?.map(|rect| Footprint {
        object: o.id,
        version: o.revision,
        rect,
    }))
}

impl Plan {
    pub fn build_guard(&self) -> Result<BuildGuard, Error> {
        if !self.ticket.live() {
            return Err(Error::Stale);
        }
        Ok(BuildGuard(Some(self.ticket.clone())))
    }

    pub fn reject_build(&self) -> Result<(), Error> {
        self.ticket.reject_build()
    }

    pub fn paths(&self) -> Option<PathChoice> {
        self.next.paths
    }

    /// Call inside the unique borrow of the scheduled Solar, before any
    /// checkout. For day pass the *unapproved* freeze from the actual
    /// point loan. No partial arming on a refusal; abandon that ticket.
    pub fn arm_stage_budget<M: super::upload::GpuMem>(
        &self, solar: &mut super::upload::Solar<M, Key>, split: &super::upload::PeakSplit,
        day: Option<super::upper::FrozenDay>,
    ) -> Result<(), Error> {
        use super::upload::{Backend, BudgetArm};
        let guard = self.build_guard()?;
        self.budget_required.store(true, Ordering::Release);
        let health = solar.health();
        if !self.ticket.live() || self.ticket.state.load(Ordering::Acquire) != BUILDING
            || self.path_state.load(Ordering::Acquire) != UNREPORTED
            || self.budget.get().is_some() || self.paths().is_none()
            || health.staged || health.ledger_lent || health.direct_blocked
            || health.surrendering || health.cleanup_pending || health.abandoned
            || !self.key().valid_light() || self.ticket.pool.is_none()
            || !self.layout_ticket().live() || !matches!(self.key().inputs.light.id, 1 | 2)
            || !self.next.deps.is_some_and(|d| d.direct == (solar.backend() == Backend::Direct))
            || (self.key().inputs.light.id == 1) != day.is_some()
        {
            return Err(Error::Mismatch);
        }
        self.require_source(self.next.source.ok_or(Error::Mismatch)?)?;
        SerialBuild::moving_limit(split)?;
        let items = &split.items;
        let frozen_day = match day {
            Some(f) => {
                let approved = f.admitted_with_plain(self.ticket(), split, items.plain_workers)
                    .map_err(|_| Error::Mismatch)?;
                if !approved.matches_work_limits(items.planes, items.gather) {
                    return Err(Error::Mismatch);
                }
                Some(approved)
            }
            None => None,
        };
        let dusk = frozen_day.is_none().then_some((items.dusk, items.bins));
        self.budget.set(StageBudget {
            solar: std::ptr::from_ref(&*solar) as usize,
            split: *split,
            receipt: OnceLock::new(),
        })
            .map_err(|_| Error::Stale)?;
        if !self.ticket.live() { return Err(Error::Stale); }
        solar.arm_budget(self.ticket(), BudgetArm {
            frozen_day, dusk, planes: items.planes, gather: items.gather,
        });
        guard.handoff();
        Ok(())
    }

    /// A contradictory observation poisons this candidate, including
    /// when the producer reported success earlier. Close once at commit.
    pub fn confirm_paths(&self, actual: u32) -> Result<(), Error> {
        if !self.ticket.live() {
            return Err(Error::Stale);
        }
        let choice = self.paths().ok_or(Error::InvalidInput)?;
        let matched = actual == choice.selected;
        let state = self.path_state.fetch_update(Ordering::AcqRel, Ordering::Acquire, |old| {
            match old {
                UNREPORTED | MATCHED => Some(if matched { MATCHED } else { MISMATCHED }),
                _ => None,
            }
        });
        if !self.ticket.live() || state == Err(CLOSED) {
            return Err(Error::Stale);
        }
        if !matched || state.is_err() {
            // Close only this in-progress capability. A finalizer that
            // already closed the report won the race and returned above.
            let _ = self.ticket.revoke(Revoker::Producer);
            return Err(Error::Mismatch);
        }
        Ok(())
    }

    fn close_paths(&self, flags: u32) -> bool {
        let Some(paths) = self.paths() else { return true };
        (paths.selected & PATH_DAY == 0 || flags == layout::FLAG_UPPER)
            && self.path_state.compare_exchange(
                MATCHED, CLOSED, Ordering::AcqRel, Ordering::Acquire,
            ).is_ok()
    }

    /// Physical clustering is permitted only on a new full directory.
    /// Even four dirty corners don't grant a second local commit order.
    pub fn allows_cluster(&self) -> bool {
        self.ticket.live() && self.all()
            && self.paths().is_some_and(|p| p.selected & PATH_CLUSTER != 0)
    }

    /// Neither a matching numeric stamp nor a successfully uploaded DIR
    /// substitutes for closing the exact repair on this allocation.
    fn coverage_ready(&self, dir: &DirBuf, direct: bool) -> bool {
        match &self.local {
            None => self.all(),
            Some(gate) => !self.all()
                && gate.window.load(Ordering::Acquire) == SEALED
                && gate.used.get().is_some_and(|used| dir.words.get(layout::H_PAGES_USED) == Some(used))
                && gate.bound(dir, direct),
        }
    }

    /// Check the scope of a Grant. An empty local edit is
    /// Some(&[]), never permission to replace the entire table.
    pub fn matches_scope(&self, resident: Option<Key>, ids: Option<&[u32]>) -> bool {
        if !self.ticket.live() {
            return false;
        }
        if self.all() {
            return ids.is_none();
        }
        if self.paths().is_some_and(|p| p.selected & PATH_MERGE_GAP != 0) {
            return false;
        }
        resident.is_some() && resident == self.base_key() && ids.is_some_and(|given| {
            std::ptr::eq(given, self.ids.as_slice()) || given == self.ids.as_slice()
        })
    }

    fn cells(&self) -> u32 {
        let [cw, ch] = self.next.view.grid.map(|n| n / PAGE_SIDE);
        cw * ch
    }

    fn contains_page(&self, ci: u32) -> bool {
        ci < self.cells() && (self.all() || self.ids.binary_search(&ci).is_ok())
    }

    fn intersects_pages(&self, r: Rect) -> bool {
        let cw = self.next.view.grid[0] / PAGE_SIDE;
        let mut y = r.y0;
        while y < r.y1 {
            let i = self.ids.partition_point(|&ci| ci < y * cw + r.x0);
            let Some(&ci) = self.ids.get(i) else { return false };
            let row = ci / cw;
            if row >= r.y1 {
                return false;
            }
            let x = ci % cw;
            if x >= r.x0 && x < r.x1 {
                return true;
            }
            // Jump across empty rows. A hit left of x0 must be on a
            // later row, so that row must still be searched from x0.
            y = if x < r.x0 { row } else { row + 1 };
        }
        false
    }

    /// S3 rechecks the exact run opened by Local::submit. Membership
    /// alone would also admit an otherwise valid run out of sequence.
    pub fn allows_strip(&self, rect: Rect) -> bool {
        let [w, h] = self.next.view.grid;
        if !self.ticket.live() || self.all() || !rect.aligned()
            || rect.x0 >= rect.x1 || rect.x1 > w || rect.y1 > h
            || rect.y0.checked_add(PAGE_SIDE) != Some(rect.y1)
        {
            return false;
        }
        let r = rect.pages();
        let row = r.y0 * (w / PAGE_SIDE);
        self.local.as_ref().is_some_and(|gate| {
            gate.window.load(Ordering::Acquire) == write_span(row + r.x0, row + r.x1)
        })
    }

    pub fn ticket(&self) -> &Ticket {
        &self.ticket
    }
    pub fn key(&self) -> Key {
        self.next.key
    }
    pub fn light_key(&self) -> light07::LightKey {
        let key = self.key();
        light07::LightKey {
            sun: key.inputs.projection.sun,
            snapshot: key.snapshot,
            epoch: key.epoch,
        }
    }
    pub fn layout_ticket(&self) -> layout::Ticket {
        self.ticket.layout_ticket()
    }
    pub fn base_key(&self) -> Option<Key> {
        self.base.as_ref().map(|s| s.key)
    }
    /// A change of projection, scene casters or shared opacity policy can
    /// invalidate the 64 m height early-out even outside the fine table.
    /// False allows only explicitly stamped inheritance from the publisher.
    pub fn rebuild_blocks(&self) -> bool {
        // Height inputs can include a non-caster (e.g. a building omitted
        // by the opaque fit). The world must also version block-only edits.
        self.all() || !self.changes.is_empty()
    }

    pub fn old(&self) -> &[Object] {
        self.base
            .as_ref()
            .map_or(&[], |s| s.inventory.objects.as_slice())
    }
    pub fn new_objects(&self) -> &[Object] {
        &self.next.inventory.objects
    }
    /// Audit details only. On global scope the inventories and source
    /// edit log remain authoritative, even if no detail list is retained.
    pub fn changes(&self) -> &[Impact] {
        &self.changes
    }
    pub fn receivers(&self) -> &[u64] {
        &self.receivers
    }

    /// No local list on a global fallback. Never interpret omitted logs
    /// on a budgeted full build as proof that no receivers are affected.
    pub fn local_receivers(&self) -> Option<&[u64]> {
        (self.ticket.live() && !self.all()).then_some(self.receivers.as_slice())
    }

    pub fn authorised_cells(&self) -> Option<u64> {
        (self.ticket.live() && !self.all()).then_some(self.ids.len() as u64)
    }

    /// Town and blocks invalidations only. Caller must recheck the ticket
    /// on publication. Neither set can narrow the light-space dirty pages.
    pub fn local_impact(&self) -> Option<&super::admit07::Impact07> {
        if self.all() || !self.ticket.live() {
            return None;
        }
        self.impact.as_ref()
    }

    /// Retained lists only, also while cancelled but still held. Upload
    /// shares ids with this plan. Count them once until both owners exit.
    pub fn dirty_heap_bytes(&self) -> Option<u64> {
        let regions = match self.impact.as_ref() {
            Some(super::admit07::Impact07::Regions(r)) => r.capacity(),
            _ => 0,
        };
        payload::<super::admit07::Region07>(regions)?
            .checked_add(payload::<Impact>(self.changes.capacity())?)?
            .checked_add(payload::<u32>(self.ids.capacity())?)?
            .checked_add(payload::<u64>(self.receivers.capacity())?)
    }

    /// Resolve edits lazily, including otherwise unchanged casters on a
    /// global relight. No second city-size array of footprints is needed.
    pub fn edit_footprint(&self, id: u64) -> Result<Option<EditFootprint>, Error> {
        if self.global_only {
            // No retained sweep: an endpoint alone cannot prove a bound.
            return Err(Error::Mismatch);
        }
        let old = self.old();
        let new = self.new_objects();
        let a = old.binary_search_by_key(&id, |o| o.id).ok().map(|i| &old[i]);
        let b = new.binary_search_by_key(&id, |o| o.id).ok().map(|i| &new[i]);
        let change = self.changes.binary_search_by_key(&id, |c| c.id)
            .ok().map(|i| &self.changes[i]);
        let swept = match change {
            Some(c) => c.swept,
            None if self.all() => match a.or(b) {
                Some(o) => o.bounds,
                None => return Ok(None),
            },
            None => return Ok(None),
        };
        let prior = match &self.base {
            Some(s) => rect(&s.view, swept, false)?,
            None => None,
        };
        Ok(Some(EditFootprint {
            old_region: a.map(|o| o.region),
            new_region: b.map(|o| o.region),
            swept,
            prior,
            target: rect(&self.next.view, swept, false)?,
        }))
    }

    /// In-grid objects use the actual dirty page union. A clipped target
    /// may share a column entirely outside the table. Test that part in
    /// world space, without imposing the receiver ray lift on a caster.
    fn touches_edit(&self, bounds: Bounds, receiver: bool) -> Result<bool, Error> {
        let view = &self.next.view;
        if let Some(r) = rect(view, bounds, receiver)? {
            if self.intersects_pages(r.pages()) {
                return Ok(true);
            }
            if r.x0 > 0 && r.y0 > 0 && r.x1 < view.grid[0] && r.y1 < view.grid[1] {
                return Ok(false);
            }
        }
        let Some(envelope) = self.world_sweep else { return Ok(false) };
        if !overlaps_column(view, envelope, bounds, receiver) {
            return Ok(false);
        }
        // Avoid filling the gap between unrelated edits. On large batches
        // keep the conservative union instead of a quadratic rescan.
        Ok(self.changes.len() > 64 || self.changes.iter().any(|edit| {
            edit.affects_columns && overlaps_column(view, edit.swept, bounds, receiver)
        }))
    }

    /// Report the sources to revisit, including *unchanged* buildings behind
    /// a removal. None means the whole final stream, never an empty district.
    /// S3 still bins the full final AS: IDs are not triangle ownership proof.
    pub fn rebuild_casters(&self) -> Result<Option<Vec<u64>>, Error> {
        if self.all() || !self.next.inventory.complete {
            return Ok(None);
        }
        let mut ids = Vec::new();
        for o in self.new_objects().iter().filter(|o| o.caster) {
            if self.touches_edit(o.bounds, false)? {
                ids.try_reserve(1).map_err(|_| Error::Allocation)?;
                ids.push(o.id);
            }
        }
        Ok(Some(ids))
    }

    /// Both endpoint districts, exposed casters and receivers. None means
    /// a global invalidation. This list never clips a swept edit or a ray.
    pub fn affected_regions(&self) -> Result<Option<Vec<u64>>, Error> {
        let Some(casters) = self.rebuild_casters()? else {
            return Ok(None);
        };
        // A transient has no endpoint district. Report global scope to
        // other caches even if the solar columns alone are known exactly.
        if self.changes.iter().any(|c| {
            self.old().binary_search_by_key(&c.id, |o| o.id).is_err()
                && self.new_objects().binary_search_by_key(&c.id, |o| o.id).is_err()
        }) {
            return Ok(None);
        }
        let mut regions = Vec::new();
        for o in self.old().iter().chain(self.new_objects()) {
            if self.changes.binary_search_by_key(&o.id, |c| c.id).is_ok()
                || self.receivers.binary_search(&o.id).is_ok()
                || casters.binary_search(&o.id).is_ok()
            {
                regions.try_reserve(1).map_err(|_| Error::Allocation)?;
                regions.push(o.region);
            }
        }
        regions.sort_unstable();
        regions.dedup();
        Ok(Some(regions))
    }
    pub fn reason(&self) -> Option<Reason> {
        self.reason
    }
    pub fn all(&self) -> bool {
        self.reason.is_some()
    }
    pub fn dirty(&self) -> impl Iterator<Item = u32> + '_ {
        let count = if self.all() { self.cells() } else { 0 };
        (0..count).chain(self.ids.iter().copied())
    }

    /// Row-major P1 SUPER indices. A boundary tile may have <16 children.
    /// S3 re-reduces every touched tile, including its clean neighbours.
    pub fn dirty_super(&self) -> impl Iterator<Item = u32> + '_ {
        let [w, h] = self.next.view.grid.map(|n| n / PAGE_SIDE);
        let [cols, rows] = layout::super_grid(w, h);
        (0..cols * rows).filter(move |&i| {
            let x = (i % cols) * 4;
            let y = (i / cols) * 4;
            self.all() || self.intersects_pages(Rect {
                x0: x, x1: (x + 4).min(w), y0: y, y1: (y + 4).min(h),
            })
        })
    }

    fn visit_receivers(&self, mut visit: impl FnMut(u64)) -> Result<(), Error> {
        for (id, prior, current, _) in edit_stream(self.old(), self.new_objects(), &[]) {
            for o in [prior, current].into_iter().flatten().filter(|o| o.receiver) {
                if self.changes.binary_search_by_key(&id, |c| c.id).is_ok()
                    || self.touches_edit(o.bounds, true)?
                {
                    visit(id);
                    break;
                }
            }
        }
        Ok(())
    }

    fn collect(&mut self, motion: &[Motion], width: u32, mut budget: Option<usize>) -> Result<(), Error> {
        let v = &self.next.view;
        let baseline = self.base.as_deref();
        let old_view = baseline.map_or(v, |s| &s.view);
        let old = baseline.map_or(&[][..], |s| s.inventory.objects.as_slice());
        let new = &self.next.inventory.objects;
        if let Some(left) = budget.as_mut() {
            if self.reason.is_some() {
                return Ok(());
            }
            let count = edit_stream(old, new, motion)
                .filter(|(_, a, b, path)| a != b || !path.is_empty()).count();
            self.changes = budget_vec(count, left)?;
        }
        let mut caster_edit = false;
        let mut receiver_edit = false;
        let mut material_visibility = false;
        // Three-way merge. A transient object can exist only in the edit
        // log, before, between or after the two sorted endpoint streams.
        for (id, before, after, segments) in edit_stream(old, new, motion) {
            let path = segments.first();
            if before == after && path.is_none() {
                continue;
            }
            let mut swept = match (before, after) {
                (Some(x), Some(y)) => {
                    // A Region07 box alone does not prove that the final
                    // caster set was re-issued after a material/visibility
                    // edit. The publisher must version all affected refs.
                    material_visibility |= (x.caster || y.caster)
                        && (x.material != y.material || x.visibility != y.visibility
                            || x.caster != y.caster);
                    if path.is_none()
                        && (x.transform != y.transform
                            || x.mesh != y.mesh
                            || x.bounds != y.bounds
                            || x.region != y.region)
                    {
                        self.reason.get_or_insert(Reason::MissingSweep);
                    }
                    x.bounds.union(y.bounds)
                }
                (Some(o), None) | (None, Some(o)) => o.bounds,
                (None, None) => path.ok_or(Error::InvalidInput)?.swept,
            };
            if budget.is_some() && !segments.is_empty() {
                let covers = |a: Bounds, b: Bounds| {
                    (0..3).all(|i| a.lo[i] <= b.lo[i] && b.hi[i] <= a.hi[i])
                };
                if before.is_some_and(|o| !covers(segments[0].swept, o.bounds))
                    || after.is_some_and(|o| !covers(segments[segments.len() - 1].swept, o.bounds))
                    || segments.windows(2).any(|p| {
                        (0..3).any(|i| p[0].swept.hi[i] < p[1].swept.lo[i]
                            || p[1].swept.hi[i] < p[0].swept.lo[i])
                    })
                {
                    self.reason.get_or_insert(Reason::MissingSweep);
                }
            }
            for p in segments {
                swept = swept.union(p.swept);
            }
            // No endpoints means unknown casting policy during the motion.
            // Invalidate its complete envelope. A transient alone cannot
            // explain different final geometry between the two endpoints.
            let transient = before.is_none() && after.is_none();
            let endpoint_casts = before.is_some_and(|o| o.caster)
                || after.is_some_and(|o| o.caster);
            // The log carries an envelope, not a continuous visibility
            // history. Even a noncaster at both ends may have cast inside
            // the sweep, but cannot explain a change of final AS content.
            let casts = endpoint_casts || transient || path.is_some();
            caster_edit |= endpoint_casts && before != after;
            receiver_edit |= before != after && (before.is_some_and(|o| o.receiver)
                || after.is_some_and(|o| o.receiver));
            if casts {
                self.world_sweep = Some(self.world_sweep.map_or(swept, |b| b.union(swept)));
            }
            let previous = footprint(old_view, before)?;
            let current = footprint(v, after)?;
            // Form the union in ONE basis. A change of basis forces a full
            // build, but the impact log still records both native footprints.
            let mut affected = if casts { rect(v, swept, false)? } else { None };
            let old_in_target = if baseline.is_some_and(|s|
                s.key.inputs.projection != self.next.key.inputs.projection)
            {
                footprint(v, before)?.map(|p| p.rect)
            } else {
                previous.as_ref().map(|p| p.rect)
            };
            for r in [old_in_target, current.as_ref().map(|p| p.rect)].into_iter().flatten() {
                affected = Some(affected.map_or(r, |all| all.union(r)));
            }
            if budget.is_none() {
                self.changes.try_reserve(1).map_err(|_| Error::Allocation)?;
            } else if self.changes.len() == self.changes.capacity() {
                return Err(Error::Allocation);
            }
            self.changes.push(Impact {
                id,
                swept,
                affects_columns: casts,
                old: previous,
                new: current,
                affected,
            });
        }
        if !caster_edit && baseline.is_some_and(|s| s.key.city != self.next.key.city) {
            self.reason.get_or_insert(Reason::UnexplainedCityChange);
        }
        if let (Some(a), Some(b)) = (baseline.and_then(|s| s.deps), self.next.deps) {
            if (a.casters != b.casters && !caster_edit)
                || (material_visibility && a.casters == b.casters)
                || (a.receivers != b.receivers && !receiver_edit)
            {
                self.reason.get_or_insert(Reason::InputsChanged);
            }
        }
        if let Some(mut left) = budget {
            if self.reason.is_some() {
                return Ok(());
            }
            let ids = match bounded_closure(&self.changes, motion, v, &mut left) {
                Ok(ids) => ids,
                Err(Error::Allocation) => return Err(Error::Allocation),
                Err(_) => {
                    self.reason = Some(Reason::MergeFailed);
                    return Ok(());
                }
            };
            self.ids = Arc::new(ids);
            let mut count = 0usize;
            self.visit_receivers(|_| count += 1)?;
            let mut receivers = budget_vec(count, &mut left)?;
            self.visit_receivers(|id| receivers.push(id))?;
            self.receivers = receivers;
            return Ok(());
        }
        if self.reason.is_none() {
            self.ids = Arc::new(closure(&self.changes, width, v.grid[1] / PAGE_SIDE)?);
        }
        // List old and new receivers, including removals. A source edit also
        // changes its own reception even when no caster column changed.
        for o in old.iter().chain(new).filter(|o| o.receiver) {
            let affected = self.reason.is_some()
                || self.changes.binary_search_by_key(&o.id, |c| c.id).is_ok()
                || self.touches_edit(o.bounds, true)?;
            if !affected {
                continue;
            }
            self.receivers
                .try_reserve(1)
                .map_err(|_| Error::Allocation)?;
            self.receivers.push(o.id);
        }
        self.receivers.sort_unstable();
        self.receivers.dedup();
        Ok(())
    }
}

/// Optional per-direction admission pacing. Only the publisher's frame
/// sequence is sampled. This object cannot bind a table, issue a ticket,
/// revoke a predecessor or advance a submission queue.
#[derive(Default)]
pub struct LightRequests {
    last: u64,
    candidate: Option<(u32, super::admit07::CanonLight07)>,
    streak: u16,
    shift: u8,
}

impl LightRequests {
    /// Call after world freeze and before pricing. A false result skips
    /// just this request. The normal per-pass routing checks still apply.
    pub fn may_request(
        &mut self, frame: u64, snapshot: u32, uniform: super::admit07::UniformSun,
    ) -> bool {
        if frame == 0 || frame <= self.last {
            return false;
        }
        let consecutive = self.last.checked_add(1) == Some(frame);
        self.last = frame;
        let Ok(light) = super::admit07::canon(uniform) else {
            self.candidate = None;
            self.streak = 0;
            return false;
        };
        if snapshot == 0 {
            self.candidate = None;
            self.streak = 0;
            return false;
        }
        let key = (snapshot, light);
        if !consecutive || self.candidate != Some(key) {
            self.shift = match self.candidate {
                Some((old, _)) if consecutive && old == snapshot => (self.shift + 1).min(5),
                _ => 0,
            };
            self.candidate = Some(key);
            self.streak = 1;
        } else {
            self.streak = self.streak.saturating_add(1);
            if self.streak >= 120 {
                self.shift = 0;
            }
        }
        self.streak >= (1u16 << self.shift)
    }
}

/// Same-pool recovery is separate from permission to destroy a whole pool.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
#[must_use]
pub enum Drain {
    Waiting,
    Reissue,
    Disabled,
}

/// Single owner, including during the final completion/encoding handoff.
/// Keep the prior immutable scene alive on the renderer until its GPU fence.
#[derive(Default)]
pub struct Tracker {
    pool: Option<PoolId>,
    // The first authenticated drain happens after M2 has put Solar in
    // its final Arc<Mutex<_>>. A move thereafter invalidates continuation.
    drain_location: Option<usize>,
    direct_owner: Option<DirectOwner>,
    issued: Option<Ticket>,
    // One-shot right to report a failure of issued. Neither a producer
    // rejection nor a repeated abort grants this right on its own.
    // The full capability already lives in issued. Keep the exact stamp
    // here, never the next attempt's bit and never a page ownership claim.
    // Zero is reserved for the legacy diagnostic. It never authorizes a
    // withdrawal through take_attempt_mask, even if another pair failed.
    fault_pending: Option<(layout::Ticket, u32)>,
    withdrawal: Option<Withdrawal>,
    disabled: bool,
    published: Option<Arc<Scene>>,
    // One Arc to the last physical publication, never to the DIR or POOL.
    // Unlike owner/previous, this survives repeated cancellation until the
    // ring actually flips. A detached worker cannot replace it.
    resident_ticket: Option<Ticket>,
    // Set while an explicit same-pool handoff is unresolved. Neither a
    // repeated cancel nor a late producer callback opens admission again.
    draining: bool,
    unpinned: bool,
    published_header: Option<[u32; layout::HEAD_WORDS]>,
    published_words: usize,
    minimum_snapshot: u32,
    // After a frame-boundary edit the old table is unbindable. Only a
    // complete, uninterrupted edit log may still use it as a COW base.
    fork_for: Option<u32>,
    owner: Option<Ticket>,
    latest: Option<Key>,
    latest_columns: Option<u32>,
    latest_deps: Option<Dependencies>,
    latest_source: Option<AsStamp>,
    latest_paths: Option<PathChoice>,
    keep_previous: bool,
    previous: Option<Ticket>,
}

impl Drop for Tracker {
    fn drop(&mut self) {
        self.cancel();
    }
}

/// Freeze the actual publisher state before choosing a pair, including
/// when the requested period has no table. The host owns the lock and
/// supplies the Slot-wide confirmed floor even if no tracker remains.
/// A missing stamp is allowed only for an untracked, table-less A frame.
/// Err means NoCommit; never translate it into a table miss.
pub fn freeze_scene<'a>(
    current: Option<super::admit07::SceneStamps07>,
    confirmed: u32,
    directions: impl IntoIterator<Item = &'a Tracker>,
) -> Result<Option<super::admit07::SceneStamps07>, Error> {
    freeze_inputs(current, None, confirmed, directions)
}

/// The two frozen hosts publish a single immutable AS, blocks and lights
/// together. The richer stamp comes from the publisher, never the table.
/// Other publishers must pass their four independent stamps to freeze_scene.
/// Consume the result under the same Slot lock before any job settlement.
pub fn freeze_host<'a>(
    stamp: Option<AsStamp>,
    confirmed: u32,
    directions: impl IntoIterator<Item = &'a Tracker>,
) -> Result<super::admit07::World07, Error> {
    use super::admit07::{SceneStamps07, World07};
    let current = stamp.map(|s| SceneStamps07 {
        publisher: s.snapshot, accel: s.snapshot, blocks: s.snapshot, lights: s.snapshot,
    });
    Ok(match freeze_inputs(current, stamp, confirmed, directions)? {
        Some(now) => World07::Known(now),
        None => World07::Unknown,
    })
}

fn freeze_inputs<'a>(
    current: Option<super::admit07::SceneStamps07>,
    source: Option<AsStamp>,
    confirmed: u32,
    directions: impl IntoIterator<Item = &'a Tracker>,
) -> Result<Option<super::admit07::SceneStamps07>, Error> {
    use super::admit07::{frame_scene, FrameScene07};
    if source.is_some_and(|s| s.snapshot == 0 || s.city == 0 || s.resource.id == 0
        || s.resource.version == 0 || s.byte_len().is_err())
    {
        return Err(Error::InvalidInput);
    }
    let mut floor = confirmed;
    let mut tracked = false;
    let mut known = source;
    for t in directions {
        tracked = true;
        floor = floor.max(t.scene_floor());
        // Only compare sources which claim this very snapshot. A pending
        // newer edit does not advance the publisher, nor does a stale
        // direction prevent a coherent new world from taking A.
        let Some(now) = current else { continue };
        let base = t.published.as_ref().map(|s| (s.key, s.source));
        let latest = t.latest.map(|k| (k, t.latest_source));
        for (key, recorded) in [base, latest].into_iter().flatten() {
            if key.snapshot != now.publisher {
                continue;
            }
            let Some(actual) = recorded else {
                if source.is_some() || t.latest_paths.is_some() {
                    return Err(Error::Mismatch);
                }
                continue;
            };
            if !actual.matches(key) || known.is_some_and(|s| s != actual) {
                return Err(Error::Mismatch);
            }
            known = Some(actual);
        }
    }
    match current {
        None if tracked || floor != 0 => Err(Error::Mismatch),
        Some(c) if c.publisher < floor => Err(Error::Stale),
        Some(c) if matches!(frame_scene(Some(&c), None), FrameScene07::NoCommit(_)) =>
            Err(Error::Mismatch),
        _ => Ok(current),
    }
}

impl Tracker {
    /// Optional active-period experiment. Only a still-bound *old* scene
    /// can use its authorization while a new candidate is being prepared.
    pub fn with_previous(enabled: bool) -> Self {
        let mut tracker = Self::default();
        tracker.keep_previous = enabled;
        tracker
    }

    fn revoke(slot: &mut Option<Ticket>) {
        if let Some(t) = slot.take() {
            let _ = t.revoke(Revoker::Owner);
        }
    }

    /// Call on background transition, resource loss or GPU error. An ordinary
    /// edit uses begin() which performs its own invalidation.
    /// No late worker can restore eligibility; resume needs a fresh epoch.
    pub fn cancel(&mut self) {
        self.fault_pending = None;
        self.fork_for = None;
        Self::revoke(&mut self.owner);
        Self::revoke(&mut self.previous);
        if let Some(t) = &self.resident_ticket {
            let _ = t.revoke(Revoker::Owner);
        }
    }

    /// Evidence for Solar::release_revoked_live. This is independent
    /// of the latest *request*. A new writer or a pending COW base must
    /// not be invalidated just to fund another build. The ring owner must
    /// still wait for the writer's exit and its own contiguous watermark.
    pub fn revoked_live(&self) -> Option<&Ticket> {
        if self.fork_for.is_some() || self.owner.is_some() || self.previous.is_some() {
            return None;
        }
        self.resident_ticket.as_ref().filter(|t| t.revoked())
    }

    /// Single transaction under the Slot and Solar locks. The closure
    /// must be the matching pool's release_revoked_live. Err is retryable:
    /// keep the evidence and base unchanged. Only forget S6's CPU inventory
    /// after P2 has removed the pins; P2 still owns all retiring leases.
    pub fn release_revoked<T, E>(
        &mut self, release: impl FnOnce(&Ticket) -> Result<T, E>,
    ) -> Result<Option<T>, E> {
        if self.drain_location.is_some() || self.draining || self.latest_paths.is_some() {
            return Ok(None); // a bound pool requires the checked drain
        }
        let Some(ticket) = self.revoked_live() else { return Ok(None) };
        let released = release(ticket)?;
        self.forget_resident();
        Ok(Some(released))
    }

    fn forget_resident(&mut self) {
        self.minimum_snapshot = self.scene_floor();
        self.resident_ticket = None;
        self.published = None;
        self.published_header = None;
        self.published_words = 0;
        // Keep latest inputs, the floor and the sticky source. An ordinary
        // resume can only build afresh; a withdrawn recipe stays disabled.
    }

    /// Hold Slot then the corresponding Solar, never wait on a job
    /// under either lock. The host joins the old writer and returns every
    /// scratch loan before passing true. A missing live is NOT a receipt
    /// for earlier ring uses, unpublished work or retiring Direct leases.
    pub fn drain_revoked<M: super::upload::GpuMem>(
        &mut self, solar: &mut super::upload::Solar<M, Key>, writers_exited: bool,
    ) -> Result<Drain, super::upload::Refuse> {
        use super::upload::{Backend, Refuse};
        // A validated active generation (or exact pending stage) anchors
        // the association. An address alone can never initiate a drain.
        let location = std::ptr::from_ref(&*solar) as usize;
        let before = solar.health();
        let staged = solar.staged().map(|(_, t, _)| t);
        let issued = self.issued.as_ref().ok_or(Refuse::Ledger(Error::Stale))?;
        if self.pool.is_none() || issued.pool != self.pool
            || self.drain_location.is_some_and(|addr| addr != location)
            || (before.backend == Backend::Direct && self.resident_ticket.is_some()
                && self.direct_owner.is_none())
            || (before.backend == Backend::Whole && self.direct_owner.is_some())
            || self.latest_deps.is_some_and(|d| d.direct != (before.backend == Backend::Direct))
            || staged.is_some_and(|t| t != issued.layout_ticket() || !issued.revoked())
            || self.resident_ticket.as_ref().is_some_and(|t| t.pool != self.pool)
            || before.live_generation.is_some() != before.live_ticket.is_some()
            || before.live_ticket.is_some_and(|stamp| {
                self.unpinned || self.resident_ticket.as_ref().map(Ticket::layout_ticket) != Some(stamp)
                    || !solar.resident().is_some_and(|k|
                        k.snapshot == stamp.snapshot && k.epoch == stamp.epoch
                            && (self.published.as_ref().is_some_and(|s| s.key == k)
                                || self.latest == Some(k)))
            })
            || (before.live_ticket.is_none() && (before.prev_pinned
                || (self.resident_ticket.is_some() && !self.unpinned)
                || (self.drain_location.is_none() && staged.is_none())))
        {
            return Err(Refuse::Ledger(Error::Mismatch));
        }
        if before.abandoned || before.surrendering
            || self.direct_owner.as_ref().is_some_and(|owner|
                owner.0.lost.load(Ordering::Acquire) || owner.0.closed.load(Ordering::Acquire))
        {
            return Err(Refuse::Ledger(Error::Stale));
        }
        if self.withdrawn() {
            self.withdraw();
        }
        // An obsolete completion must not discard a successor or its fork.
        if self.owner.is_some() || self.previous.is_some() || self.fork_for.is_some()
            || self.resident_ticket.as_ref().is_some_and(|t| !t.revoked())
        {
            return Err(Refuse::Ledger(Error::Stale));
        }
        self.drain_location = Some(location);
        // A frame may drain the failed Stage before poll obtains its
        // diagnostic. Draining cannot promote that diagnostic to a grant
        // and must not eat the last failed attempt's one-shot receipt.
        self.draining = true;
        if !writers_exited || before.ledger_lent || !before.ledger_known {
            return Ok(Drain::Waiting);
        }
        if self.direct_owner.as_ref().is_some_and(|o|
            o.0.published.load(Ordering::Acquire) != solar.pool_release().outstanding_leases)
        {
            return Err(Refuse::Ledger(Error::Mismatch));
        }
        if staged.is_some() {
            solar.discard();
        }
        // Check need BEFORE P2 examines prev. A short watermark is a
        // retry, not a permanent stale-ticket failure. No invented serial.
        let pending = solar.pool_release();
        if pending.completed < pending.need {
            return Ok(Drain::Waiting);
        }
        // R23 P2 pumps reclaim even with live == None. The saved physical
        // grant wins over a more recent cancelled request. No complete()
        // call, no synthetic serial, including a queue with zero readers.
        let t = self.revoked_live().or_else(|| self.issued.as_ref().filter(|t| t.revoked()))
            .ok_or(Refuse::Ledger(Error::Mismatch))?;
        match solar.release_revoked_live(t) {
            Ok(_) => self.unpinned = true,
            Err(Refuse::InFlight { .. } | Refuse::LedgerLent) => return Ok(Drain::Waiting),
            Err(e) => return Err(e),
        }
        let h = solar.health();
        let r = solar.pool_release();
        if h.surrendering || h.abandoned || r.can_rebuild || r.can_destroy {
            return Err(Refuse::Ledger(Error::Stale));
        }
        if h.live_generation.is_some() || h.live_ticket.is_some() || h.prev_pinned
            || h.staged || h.ledger_lent || !h.ledger_known || h.cleanup_pending
            || h.quarantined_plans != 0 || h.direct_blocked
            || (h.backend == Backend::Direct && !h.pool_idle)
            || h.retiring_leases != 0 || r.retiring_leases != 0 || r.outstanding_leases != 0
            || r.completed != h.completed || r.completed < r.need
            || self.direct_owner.as_ref().is_some_and(|o|
                o.0.published.load(Ordering::Acquire) != 0)
        {
            return Ok(Drain::Waiting);
        }
        self.forget_resident();
        self.unpinned = false;
        self.draining = false;
        Ok(if self.withdrawn() { Drain::Disabled } else { Drain::Reissue })
    }

    /// Register the host's actual dependency mask once, before issuance.
    /// Never retrofit a monitor onto a tracker whose tickets have escaped.
    /// The host serializes frame freeze and final activation with withdrawal.
    pub fn watch_withdrawal(
        &mut self, flags: &'static AtomicU32, mask: u32,
    ) -> Result<(), Error> {
        if self.latest.is_some() || self.withdrawal.is_some() || self.disabled {
            return Err(Error::Stale);
        }
        self.withdrawal = Some(Withdrawal { flags, mask });
        if self.withdrawn() {
            self.withdraw();
            return Err(Error::Stale);
        }
        Ok(())
    }

    pub fn withdrawn(&self) -> bool {
        self.disabled || self.withdrawal.is_some_and(Withdrawal::blocked)
    }

    /// Permanent for this recipe, including after a previous cancel or
    /// while a replacement is running. A new recipe needs a new owner.
    /// Do not discard the published snapshot floor or mark old uses done.
    pub fn withdraw(&mut self) {
        self.disabled = true;
        self.cancel();
    }

    /// Freeze the maximum over all directions under the Slot lock, before
    /// choosing a light. Pending jobs do not establish a committed world.
    pub fn scene_floor(&self) -> u32 {
        self.minimum_snapshot.max(self.published.as_ref().map_or(0, |s| s.key.snapshot))
    }

    /// Read-only first pass for a multi-direction edit. No caller should
    /// turn Ok(false) into a revoke, a selector reset, or a memo flush.
    pub fn would_invalidate(&self, snapshot: u32) -> Result<bool, Error> {
        if snapshot == 0 {
            return Err(Error::InvalidInput);
        }
        let floor = self.scene_floor();
        if snapshot < floor {
            return Err(Error::Stale);
        }
        Ok(snapshot > floor)
    }

    /// Second pass, still under the same owner lock. Only a confirmed
    /// publisher advance may preempt the resident before a build succeeds.
    /// Ok means the fence actually moved. An older host that revokes on
    /// every Ok must not disable a table on a duplicate notification.
    pub fn invalidate_before(&mut self, snapshot: u32) -> Result<(), Error> {
        if !self.would_invalidate(snapshot)? {
            return Err(Error::Stale);
        }
        self.minimum_snapshot = snapshot;
        self.fault_pending = None;
        if self.owner.as_ref().is_some_and(|t| t.stamp.snapshot < snapshot) {
            self.fork_for = self.owner.as_ref()
                .filter(|t| t.authorized() && self.published.as_ref().is_some_and(|s|
                    s.inventory.complete && s.domain.is_some()))
                .map(|_| snapshot);
            Self::revoke(&mut self.owner);
        } else {
            // A skipped edit may have supplied the only motion envelope.
            self.fork_for = None;
        }
        // A newer pending candidate must not shield the older retained
        // authorization from an intervening committed edit.
        if self.previous.as_ref().is_some_and(|t| t.stamp.snapshot < snapshot) {
            Self::revoke(&mut self.previous);
        }
        Ok(())
    }

    /// Completion-side failure only revokes its own in-progress request.
    /// A late failure must not tear down the new binding.
    pub fn abort(&mut self, ticket: &Ticket) -> Result<(), Error> {
        if self.pool != ticket.pool {
            return Err(Error::Mismatch);
        }
        // Direct cleanup may already have stopped the worker. Only remove
        // that exact owner and never tear down an authorized generation.
        let state = ticket.state.load(Ordering::Acquire);
        if self.owner.is_none() && state == REVOKED
            && self.issued.as_ref().is_some_and(|t| t.same(ticket))
        {
            // Same globally unique epoch, already cancelled. Acknowledge
            // only; never use this as a receipt for pages or worker exit.
            return Ok(());
        }
        if !matches!(state, BUILDING | STAGING | REVOKED)
            || !self.owner.as_ref().is_some_and(|t| t.same(ticket))
        {
            return Err(Error::Stale);
        }
        // Abort is always ticket-scoped. Permanent withdrawal is a separate
        // owner action. The global monitor already denies all new bindings.
        ticket.reject_build()?;
        self.owner = None;
        Ok(())
    }

    fn latest_attempt(&self, t: &Ticket) -> bool {
        self.pool.is_some() && self.pool == t.pool && !self.withdrawn()
            && t.stamp.epoch != 0 && t.stamp.snapshot >= self.scene_floor()
            && self.issued.as_ref().is_some_and(|issued| issued.same(t))
            && self.latest.is_some_and(|key|
                key.snapshot == t.stamp.snapshot && key.epoch == t.stamp.epoch
                    && (self.latest_paths.is_none()
                        || self.latest_source.is_some_and(|s| s.matches(key))))
    }

    /// For asynchronous failure attribution only. P2 may already have
    /// stopped this writer. A cancelled or superseded owner is different.
    pub fn owns_attempt(&self, t: &Ticket) -> bool {
        !self.draining && self.latest_attempt(t) && self.owner.as_ref().is_some_and(|p| p.same(t))
            && matches!(t.state.load(Ordering::Acquire), BUILDING | STAGING | REVOKED)
    }

    /// Call after joining a genuine failed attempt, before ordinary abort.
    /// Store the actual ticket with the diagnostic until the next poll.
    pub fn abort_fault(&mut self, t: &Ticket) -> bool {
        if !self.owns_attempt(t) || self.abort(t).is_err() {
            return false;
        }
        self.fault_pending = (t.revoked() && self.latest_attempt(t)).then_some((t.stamp, 0));
        self.fault_pending.is_some()
    }

    /// Compatibility only. An untyped host bit is never evidence for
    /// a registered recipe. Consume its diagnostic locally, never a
    /// verified path report; use take_attempt_mask for the latter.
    pub fn take_fault(&mut self, t: &Ticket) -> bool {
        if self.fault_pending != Some((t.stamp, 0)) || !self.claim_fault(t) {
            return false;
        }
        self.latest_paths.is_none()
    }

    fn claim_fault(&mut self, t: &Ticket) -> bool {
        if self.fault_pending.map(|x| x.0) != Some(t.stamp) || self.owner.is_some()
            || !t.revoked() || !self.latest_attempt(t)
        {
            return false;
        }
        self.fault_pending = None;
        true
    }

    /// Join first. Only P2 PathMismatch supplies both values. The requested
    /// word must be the selection registered for this exact worker. Never
    /// feed in the original user flags, the downgrade ladder or a pool error.
    pub fn abort_path_fault(&mut self, t: &Ticket, registered: u32, actual: u32) -> bool {
        let (Some(paths), Some(key), Some(deps)) =
            (self.latest_paths, self.latest, self.latest_deps) else { return false };
        if !self.owns_attempt(t) || !paths.permits(key, deps)
            || registered != paths.selected || actual == registered
            || actual & !registered != 0 || registered & !PATH_KNOWN != 0
        {
            return false;
        }
        let lost = PathChoice { selected: registered & !actual, ..paths }.withdrawal_mask();
        if lost == 0 || t.withdrawal.is_none_or(|w| w.blocked() || w.mask & lost != lost)
            || !self.abort_fault(t)
        {
            return false;
        }
        self.fault_pending = Some((t.stamp, lost));
        true
    }

    /// Consume once under the same Slot lock, before drain, activation or
    /// reissue. An invalid world burns only this ticket's pending notice.
    /// A foreign ticket (including a matching layout in another pool) has
    /// no such right. Only the host applies the combined process mask.
    pub fn take_attempt_mask(
        &mut self, t: &Ticket, built_for: Option<super::admit07::SceneStamps07>,
        wf: &super::admit07::WorldFreeze07,
    ) -> u32 {
        let Some((stamp, bits)) = self.fault_pending else { return 0 };
        if bits == 0 || stamp != t.stamp || !self.claim_fault(t) {
            return 0;
        }
        let Some(now) = wf.stamps() else { return 0 };
        if self.draining || built_for != Some(now) || stamp.snapshot != now.publisher
            || self.latest_paths.is_none_or(|p| p.withdrawal_mask() & bits != bits)
            || t.withdrawal.is_none_or(|w| w.blocked() || w.mask & bits != bits)
        {
            return 0;
        }
        bits
    }

    /// C02 exposes the payload but no serial getter. Compare the still-open
    /// accumulator with the one for this credential carrying that payload.
    /// Only a private copy is read out. Never seal the host's merge here.
    fn collecting_for(
        cred: &super::admit07::FrameCred07, faults: &super::admit07::FaultFrame07,
    ) -> bool {
        if cred.serial() == 0 { return false; }
        let mut copy = *faults;
        let mut expected = super::admit07::FaultFrame07::open(cred);
        expected.add(copy.seal());
        *faults == expected || (expected.add_unattributed() && *faults == expected)
    }

    /// A closed or foreign frame may not consume the worker's record.
    /// A superseded ticket cannot veto its successor. Supersets, unknown
    /// encodings and changes limited to unmonitored bits only retire this
    /// attempt. Pool/surrender/Busy never enter this function.
    pub fn collect_path_fault(
        &mut self, t: &Ticket, registered: u32, actual: u32,
        built_for: Option<super::admit07::SceneStamps07>,
        cred: &super::admit07::FrameCred07, faults: &mut super::admit07::FaultFrame07,
    ) -> Result<(), Error> {
        let wf = cred.world();
        if !Self::collecting_for(cred, faults) { return Err(Error::Stale); }
        if !self.owns_attempt(t) { return Ok(()); }
        if built_for != wf.stamps() || !built_for.is_some_and(|s|
            [s.publisher, s.accel, s.blocks, s.lights] == [t.stamp.snapshot; 4])
            || !self.abort_path_fault(t, registered, actual)
        {
            return self.abort(t);
        }
        let bits = self.take_attempt_mask(t, built_for, wf);
        if bits != 0 && !faults.add(bits) { return Err(Error::Stale); }
        Ok(())
    }

    /// The caller consumes exactly one stored ABI failure of the Bound
    /// actually selected. A stale live notice cannot touch a new attempt.
    pub fn live_rows_mask(
        &self, key: Key, t: &Ticket, wf: &super::admit07::WorldFreeze07,
    ) -> u32 {
        use super::m2core::F_ROWS;
        if wf.stamps().is_some_and(|now| now.publisher == key.snapshot)
            && self.latest == Some(key)
            && self.issued.as_ref().is_some_and(|issued| issued.same(t))
            && self.latest_paths.is_some_and(|p| p.selected & PATH_ROWS != 0)
            && self.latest_source.is_some_and(|a| a.matches(key))
            && t.withdrawal.is_some_and(|w| w.mask & F_ROWS != 0)
            && self.authorized_ticket(key).is_some_and(|active| active.same(t))
        {
            F_ROWS
        } else {
            0
        }
    }

    pub fn current(&self, t: &Ticket) -> bool {
        !self.draining && self.latest_attempt(t)
            && self.owner.as_ref().is_some_and(|p| p.same(t)) && t.live()
    }

    fn bind_recovery(
        &self, plan: &Plan, stamp: AsStamp, order: u64, capacity: usize, debit: RecoveryDebit,
    ) -> Result<RecoveryPoints, Error> {
        plan.require_source(stamp)?;
        if order == 0 || !plan.all() || !self.current(plan.ticket())
            || self.latest != Some(plan.key()) || self.latest_source != Some(stamp)
            || plan.next.source != Some(stamp) || self.latest_paths.is_none()
            || self.latest_paths != plan.paths() || self.latest_deps != plan.next.deps
            || plan.path_state.load(Ordering::Acquire) != UNREPORTED
            || plan.ticket.state.load(Ordering::Acquire) != BUILDING
            || plan.recovery_taken.swap(true, Ordering::AcqRel)
        {
            return Err(Error::Stale);
        }
        plan.budget_required.store(true, Ordering::Release);
        Ok(RecoveryPoints { stamp, order, capacity, guard: plan.build_guard()?, debit })
    }

    /// Pre-spawn adapter for an already privately issued full plan. Call
    /// abort on refusal. A failed debit grants no right to acquire points.
    pub fn reserve_recovery(
        &self, plan: &Plan, stamp: AsStamp, order: u64, live: &'static AtomicU64,
        observed: u64, limit: u64, capacity: usize, extra: u64,
    ) -> Result<RecoveryPoints, Error> {
        if order == 0 || !self.current(plan.ticket()) || plan.recovery_taken.load(Ordering::Acquire) {
            return Err(Error::Stale);
        }
        let debit = RecoveryDebit::reserve(stamp, live, observed, limit, capacity, extra)?;
        self.bind_recovery(plan, stamp, order, capacity, debit)
    }

    /// Strict recovery path. Only reissue the exact drained pair and
    /// require the frozen frame's own per-direction intent. The host must
    /// already hold both the build allocation and the source producer's
    /// certified bounds. No point allocation or spawn in this function.
    pub fn begin_recovery(
        &mut self, cred: &super::admit07::FrameCred07, backoff: &mut super::admit07::Backoff07,
        caps: super::admit07::Caps07, view: View, stamp: AsStamp, order: u64,
        live: &'static AtomicU64, observed: u64, limit: u64, capacity: usize, extra: u64,
    ) -> Result<(Plan, RecoveryPoints), Error> {
        use super::admit07::{issue_gate, BackoffOut07};
        let now = cred.world().stamps().ok_or(Error::Stale)?;
        let mut key = self.latest.ok_or(Error::Stale)?;
        let deps = self.latest_deps.ok_or(Error::Stale)?;
        let paths = self.latest_paths.ok_or(Error::Stale)?;
        if cred.serial() == 0 || order == 0 || !caps.budget || self.withdrawn()
            || self.draining || self.drain_location.is_none() || self.fork_for.is_some()
            || self.resident_ticket.is_some() || self.owner.is_some() || self.previous.is_some()
            || self.fault_pending.is_some() || self.latest_source != Some(stamp)
            || self.scene_floor() > stamp.snapshot || !stamp.matches(key)
            || [now.publisher, now.accel, now.blocks, now.lights] != [stamp.snapshot; 4]
            || !self.issued.as_ref().is_some_and(|t| self.latest_attempt(t) && t.revoked())
            || backoff.step_intent(cred, caps) != BackoffOut07::Request
        {
            return Err(Error::Stale);
        }
        let debit = RecoveryDebit::reserve(stamp, live, observed, limit, capacity, extra)?;
        // Repeated step for the same credential cannot advance the clock.
        if !issue_gate(cred, backoff, caps, true) { return Err(Error::Stale); }
        key.epoch = 0;
        let plan = self.begin_paths(key, view, Inventory::default(), &[], deps, Some(stamp), paths)?;
        let permit = self.bind_recovery(&plan, stamp, order, capacity, debit);
        match permit {
            Ok(points) if backoff.on_rebuild_started(plan.key().epoch) => Ok((plan, points)),
            _ => {
                let _ = self.abort(plan.ticket());
                Err(Error::Stale)
            }
        }
    }

    /// Only after Outcome::Staged and confirm_paths. The sole producer
    /// retains this Solar until publish or discard, even through RingBusy.
    /// P2 reports the job's layout ticket; the tracker supplies the pool
    /// and Arc owner. Never carry this receipt across another checkout.
    pub fn check_stage_charge<M: super::upload::GpuMem>(
        &self, plan: &Plan, solar: &super::upload::Solar<M, Key>,
        split: &super::upload::PeakSplit,
    ) -> Result<(), Error> {
        let key = plan.key();
        let stamp = self.latest_source.ok_or(Error::Mismatch)?;
        if !self.current(plan.ticket()) || self.latest != Some(key)
            || self.latest_paths.is_none() || self.latest_paths != plan.paths()
            || self.latest_source != plan.next.source || self.latest_deps != plan.next.deps
        {
            return Err(Error::Stale);
        }
        // Once ownership is established any incoherent retry must also
        // invalidate the previous successful check on this same Plan.
        let guard = plan.build_guard()?;
        let direct = solar.backend() == super::upload::Backend::Direct;
        let health = solar.health();
        if health.ledger_lent || health.direct_blocked || health.surrendering
            || health.cleanup_pending || health.abandoned
            || plan.ticket.state.load(Ordering::Acquire) != (if direct { STAGING } else { BUILDING })
            || plan.path_state.load(Ordering::Acquire) != MATCHED
            || solar.staged().map(|(_, t, _)| t) != Some(plan.layout_ticket())
        {
            return Err(Error::Stale);
        }
        plan.require_source(stamp)?;
        let receipt = solar.last_charge().ok_or(Error::Mismatch)?;
        // Checking numbers after an unarmed build cannot grant approval.
        // The owner guard closes this ticket even on a contradictory retry.
        let approval = plan.budget.get().ok_or(Error::Mismatch)?;
        if approval.solar != std::ptr::from_ref(solar) as usize || approval.split != *split
        {
            return Err(Error::Mismatch);
        }
        approval.accepts(plan, direct, &receipt)?;
        if *approval.receipt.get_or_init(|| receipt) != receipt || !self.current(plan.ticket()) {
            return Err(Error::Stale);
        }
        plan.require_source(stamp)?;
        guard.handoff();
        Ok(())
    }

    fn ready(&self) -> bool {
        self.owner.as_ref().is_some_and(Ticket::authorized)
            || self.previous.as_ref().is_some_and(Ticket::authorized)
    }

    /// An old ticket may still serve its own, fully retained scene while a
    /// different light is building. Never transplant that ticket to a new AS.
    pub fn authorized_ticket(&self, key: Key) -> Option<&Ticket> {
        if self.withdrawn() || self.draining || self.unpinned || key.snapshot < self.minimum_snapshot
            || self.published.as_ref()?.key != key
            || self.direct_owner.as_ref().is_some_and(|o|
                o.0.closed.load(Ordering::Acquire) || o.0.lost.load(Ordering::Acquire))
        {
            return None;
        }
        let physical = self.resident_ticket.as_ref()?;
        self.owner.iter().chain(self.previous.iter()).find(|t| {
            self.pool == t.pool && physical.same(t) && t.authorized()
                && t.stamp.snapshot == key.snapshot && t.stamp.epoch == key.epoch
        })
    }

    /// Only the scene owner calls begin. The caller supplies the scene
    /// snapshot, never an epoch. All fallible planning precedes revocation.
    /// A rejected request cannot consume an epoch or evict the current job.
    pub fn begin(
        &mut self,
        key: Key,
        view: View,
        inventory: Inventory,
        motion: &[Motion],
    ) -> Result<Plan, Error> {
        self.prepare(key, view, inventory, motion, None, None, None, None, None)
    }

    /// Pin an explicit P1 column mode before superseding another job.
    pub fn begin_with_columns(
        &mut self,
        key: Key,
        view: View,
        inventory: Inventory,
        motion: &[Motion],
        columns: u32,
    ) -> Result<Plan, Error> {
        if !columns_match(view.s, columns) {
            return Err(Error::InvalidInput);
        }
        self.prepare(key, view, inventory, motion, Some(columns), None, None, None, None)
    }

    /// Optional R5 admission for the current 218 period and light uniform.
    /// No ticket is consumed on a transient/unsupported direction. The
    /// host callback passes this exact build view to C02 admit07. Keeping
    /// it as an argument lets the whole-pool host omit the optional module.
    pub fn begin_preflight(
        &mut self,
        key: Key,
        view: View,
        inventory: Inventory,
        motion: &[Motion],
        columns: u32,
        preflight: impl FnOnce(&View) -> Result<([u32; 3], bool), light07::Reject>,
    ) -> Result<Plan, Error> {
        let (sun, day) = preflight(&view).map_err(|_| Error::InvalidInput)?;
        let profile = if day { 1 } else { 2 };
        if key.inputs.light.id != profile
            || sun != key.inputs.projection.sun
            || sun != view.s.map(f32::to_bits)
        {
            return Err(Error::Mismatch);
        }
        self.begin_with_columns(key, view, inventory, motion, columns)
    }

    /// Bind an independent AS publication stamp *before* superseding a
    /// worker. Reacquiring this job's stream may not change its point count.
    pub fn begin_for_stream(
        &mut self,
        key: Key,
        view: View,
        inventory: Inventory,
        motion: &[Motion],
        columns: u32,
        source: AsStamp,
    ) -> Result<Plan, Error> {
        self.prepare(key, view, inventory, motion, Some(columns), None, Some(source), None, None)
    }

    /// Initial build and recovery share this entry. On a committed edit
    /// advance invalidate_before first, including when admission may fail.
    pub fn begin_versioned(
        &mut self,
        key: Key,
        view: View,
        inventory: Inventory,
        motion: &[Motion],
        deps: Dependencies,
        source: Option<AsStamp>,
    ) -> Result<Plan, Error> {
        if !deps.valid(key, &view) {
            return Err(Error::InvalidInput);
        }
        self.prepare(key, view, inventory, motion, Some(deps.columns), Some(deps), source, None, None)
    }

    pub fn begin_paths(
        &mut self,
        key: Key,
        view: View,
        inventory: Inventory,
        motion: &[Motion],
        deps: Dependencies,
        source: Option<AsStamp>,
        paths: PathChoice,
    ) -> Result<Plan, Error> {
        if !deps.valid(key, &view) || !paths.permits(key, deps) {
            return Err(Error::Mismatch);
        }
        // Both frozen hosts use this exact empty-inventory route, including
        // reactivation after cancellation. Never infer an empty local edit
        // from the absence of an object catalogue.
        if inventory.objects.is_empty() && motion.is_empty() {
            return self.host_full(key, view, deps, source.ok_or(Error::Mismatch)?, paths);
        }
        self.prepare(key, view, inventory, motion, Some(deps.columns), Some(deps), source, Some(paths), None)
    }

    /// Precondition: the owner has already advanced the committed snapshot
    /// fence, even when this attempt may fail admission. Keep the very same
    /// CanonLight07 that was used to price this direction: the C02 grant
    /// itself does not carry the fourth component.
    pub fn begin_host_paths(
        &mut self,
        key: Key,
        view: View,
        deps: Dependencies,
        source: AsStamp,
        paths: PathChoice,
        canon: &super::admit07::CanonLight07,
        grant: &super::admit07::BudgetGrant07,
        admitted: &super::admit07::Ticketed,
    ) -> Result<Plan, Error> {
        use super::admit07::{budget_matches_canon, Period};
        let period = if canon.day() { Period::Day } else { Period::Dusk };
        if !budget_matches_canon(grant, canon, source.snapshot)
            || !admitted.view_checked || admitted.period != period as u32
            || admitted.admit.day != canon.day() || admitted.admit.key_sun != canon.key_sun()
            || key.inputs.projection.sun != canon.key_sun() || view.s.map(f32::to_bits) != canon.key_sun()
            || deps.sun_w != canon.uniform().w().to_bits()
            || key.inputs.light.id != (if canon.day() { 1 } else { 2 })
            || !deps.valid(key, &view) || !paths.permits(key, deps)
        {
            return Err(Error::Mismatch);
        }
        // A publisher that used a C02 budget grant must not bypass the
        // receipt gate by forgetting to arm limits. Desktop builds without
        // such a grant keep the ordinary begin_paths entry.
        let plan = self.host_full(key, view, deps, source, paths)?;
        plan.budget_required.store(true, Ordering::Release);
        Ok(plan)
    }

    fn host_full(
        &mut self, key: Key, view: View, deps: Dependencies, source: AsStamp, paths: PathChoice,
    ) -> Result<Plan, Error> {
        if !source.matches(key) || !light07::sun_gate(f32::from_bits(deps.sun_w))
            || view.s[1] < super::admit07::ADMIT_MIN_SIN
        {
            return Err(Error::Mismatch);
        }
        // A forced global permit has no LocalGate and carries no partial
        // evidence. prepare also matches the original request on reissue.
        self.prepare(key, view, Inventory::default(), &[], Some(deps.columns), Some(deps),
            Some(source), Some(paths), Some((0, None)))
    }

    /// Compatibility entry without a stamped C02 log. Full rebuild only.
    pub fn begin_paths_budgeted(
        &mut self,
        key: Key,
        view: View,
        inventory: Inventory,
        motion: &[Motion],
        deps: Dependencies,
        source: Option<AsStamp>,
        paths: PathChoice,
        dirty_bytes: usize,
    ) -> Result<Plan, Error> {
        if !deps.valid(key, &view) || !paths.permits(key, deps) {
            return Err(Error::Mismatch);
        }
        self.prepare(key, view, inventory, motion, Some(deps.columns), Some(deps),
            source, Some(paths), Some((dirty_bytes, None)))
    }

    /// A detached Impact07 cannot prove which commit produced its regions.
    /// Retain the R14 signature, but never grant local writes from it.
    pub fn begin_edit_batch(
        &mut self,
        key: Key,
        view: View,
        inventory: Inventory,
        motion: &[Motion],
        deps: Dependencies,
        source: Option<AsStamp>,
        paths: PathChoice,
        dirty_bytes: usize,
        _impact: &super::admit07::Impact07,
    ) -> Result<Plan, Error> {
        self.begin_stable_batch(key, view, inventory, motion, deps, source, paths,
            dirty_bytes, None)
    }

    /// One confirmed snapshot, once per direction. Advance all directions'
    /// fences first. On retry keep the same frozen inputs and reset epoch
    /// to zero. The earlier ticket must already be revoked.
    pub fn begin_stable_batch(
        &mut self,
        key: Key,
        view: View,
        inventory: Inventory,
        motion: &[Motion],
        deps: Dependencies,
        source: Option<AsStamp>,
        paths: PathChoice,
        dirty_bytes: usize,
        batch: Option<StableBatch<'_>>,
    ) -> Result<Plan, Error> {
        // A publisher edit has its own explicit invalidate_before call.
        // An invalid build request alone must never advance that fence.
        let advance = self.would_invalidate(key.snapshot)?;
        if !deps.valid(key, &view) || !paths.permits(key, deps)
            || !source.is_some_and(|s| s.matches(key))
        {
            return Err(Error::Mismatch);
        }
        let plan = self.prepare(key, view, inventory, motion, Some(deps.columns), Some(deps),
            source, Some(paths), Some((dirty_bytes, batch)))?;
        // A standalone committed batch may not have been pre-fenced by
        // a Slot. The new owner already carries this snapshot. The read
        // check above used the same exclusive borrow and published base.
        if advance {
            self.invalidate_before(key.snapshot)?;
        }
        Ok(plan)
    }

    /// Same committed snapshot only. A pending replacement, even one for
    /// the same geometry, disallows this shortcut. This never bypasses
    /// actual uniforms, passes, authorization or DIR/POOL binding checks.
    pub fn can_reuse_camera(&self, frame: &Frame, deps: Dependencies) -> bool {
        self.latest == Some(frame.key)
            && self.fork_for.is_none()
            && self.owner.as_ref().is_some_and(Ticket::authorized)
            && self.route(frame) == Route::UseTable
            && self.published.as_ref().is_some_and(|s|
                s.deps == Some(deps) && (s.inventory.complete || s.source.is_some()))
            && self.published_header.as_ref().is_some_and(|h|
                h[layout::H_MAGIC] == abi_for_columns(deps.columns))
    }

    fn prepare(
        &mut self,
        key: Key,
        view: View,
        mut inventory: Inventory,
        motion: &[Motion],
        columns: Option<u32>,
        deps: Option<Dependencies>,
        source: Option<AsStamp>,
        paths: Option<PathChoice>,
        edit: Option<(usize, Option<StableBatch<'_>>)>,
    ) -> Result<Plan, Error> {
        if self.withdrawn() {
            self.withdraw();
            return Err(Error::Stale);
        }
        if self.draining {
            return Err(Error::Stale);
        }
        // A tracker cannot migrate between physical backends. Replacement
        // of an abandoned Direct pool starts a new Pair, even at the same
        // snapshot and capacity. Do not spend an epoch on such a request.
        if self.direct_owner.as_ref().is_some_and(|o|
            o.0.closed.load(Ordering::Acquire) || o.0.lost.load(Ordering::Acquire))
            || self.latest_deps.is_some_and(|old|
                deps.map(|d| d.direct) != Some(old.direct))
            || (self.direct_owner.is_some() && !deps.is_some_and(|d| d.direct))
        {
            return Err(Error::Mismatch);
        }
        if let Some(choice) = paths {
            let required = choice.withdrawal_mask();
            // R21 registers before the first request. A synchronous build
            // can also lose a feature while a different Slot is settling.
            let missing = match self.withdrawal {
                Some(watch) => watch.mask & required != required,
                None => required != 0,
            };
            if missing {
                return Err(Error::Mismatch);
            }
        } else if self.withdrawal.is_some() || self.latest_paths.is_some() {
            // No reissue through a legacy entry which omits path evidence.
            return Err(Error::Mismatch);
        }
        let mut budget = edit.as_ref().map(|(bytes, _)| *bytes);
        let batch = edit.and_then(|(_, batch)| batch);
        // The production Guard carries a recipe and must be traceable to
        // the AS frozen by M2. Reject a missing source before spending an
        // epoch or displacing the last pending fault. Legacy unversioned
        // callers cannot replace a path-bound plan above.
        if (paths.is_some() && source.is_none()) || source.is_some_and(|s| !s.matches(key)) {
            return Err(Error::Mismatch);
        }
        if key.epoch != 0 || key.snapshot == 0 || key.world == 0 || !key.valid_light() {
            return Err(Error::InvalidInput);
        }
        if key.snapshot < self.scene_floor() {
            return Err(Error::Stale);
        }
        if let Some(last) = self.latest {
            // Undo/redo and relighting are new scene submissions. Same-world
            // retry is only for the original inputs after explicit abort.
            if key.world < last.world
                || (key.world > last.world && key.snapshot <= last.snapshot)
                || (key.world == last.world
                    && (self.owner.as_ref().is_some_and(|t|
                            t.state.load(Ordering::Acquire) != REVOKED)
                        || key != (Key { epoch: 0, ..last })
                        || self.latest_columns != columns
                        || self.latest_deps != deps
                        || self.latest_paths.map(|p| p.selected) != paths.map(|p| p.selected)
                        || (self.latest_source.is_some() && self.latest_source != source)))
            {
                return Err(Error::Stale);
            }
        }
        if !columns_match(view.s, columns.unwrap_or(0))
            || Projection::of(&view)? != key.inputs.projection
            || inventory.objects.iter().any(|o| !o.bounds.valid())
            || motion.iter().any(|p| !p.swept.valid())
            || (budget.is_none() && motion.windows(2).any(|w| w[0].id >= w[1].id))
        {
            return Err(Error::InvalidInput);
        }
        let unordered = inventory.objects.windows(2).any(|w| w[0].id >= w[1].id);
        // Never let a legacy caller mark missing identities as a usable
        // fork base. Complete maps still require consistent references.
        inventory.complete = inventory.complete && !inventory.objects.is_empty()
            && inventory.objects.iter().all(|o| o.id != 0 && o.revision != 0
                && o.mesh.id != 0 && o.mesh.version != 0
                && o.material.id != 0 && o.material.version != 0);
        if budget.is_some() && (!inventory.complete || unordered) {
            // An unusable ID map cannot survive as a future fork base.
            // Only the separately stamped final AS can rebuild this scene.
            inventory = Inventory::default();
        } else if unordered {
            return Err(Error::InvalidInput);
        }
        if let Err(error) = check_references(&mut inventory, budget) {
            // An inconsistent reference map cannot authorize even a
            // single local cell. A separately stamped final AS still
            // allows a full rebuild; never retain this map as a base.
            if error != Error::Mismatch || budget.is_none() || source.is_none() {
                return Err(error);
            }
            inventory = Inventory::default();
        }
        let domain = batch.as_ref().and_then(|b| b.domain(key, deps?, &inventory));
        let [width, height] = view.grid.map(|n| n / PAGE_SIDE);
        let count = width.checked_mul(height).ok_or(Error::InvalidInput)?;
        // A v1 DIR is addressed in u32 words. Full builds allocate no IDs.
        if count > (u32::MAX - layout::HEAD_WORDS as u32) / layout::COARSE_WORDS as u32 {
            return Err(Error::InvalidInput);
        }
        let mut reason = match self.published.as_deref() {
            None => Some(Reason::Initial),
            Some(s)
                if key.world < s.key.world
                    || (key.world != s.key.world && key.snapshot == s.key.snapshot)
                    || (key.world == s.key.world
                        && (key.city != s.key.city
                            || inventory.objects != s.inventory.objects)) =>
            {
                return Err(Error::Stale)
            }
            Some(s) if self.latest != Some(s.key)
                || (!self.ready() && self.fork_for != Some(key.snapshot)) =>
            {
                Some(Reason::Interrupted)
            }
            // The global change wins over a simultaneously valid local
            // motion proof. This also covers the *other* blocks direction
            // changing while the current uniform remains bit-identical.
            Some(s) if budget.is_some() && s.domain.zip(domain)
                .is_some_and(|(old, new)| old.dirs != new.dirs) =>
                Some(Reason::InputsChanged),
            Some(s) if s.key.inputs != key.inputs || s.columns != columns
                || s.paths.map(|p| p.selected) != paths.map(|p| p.selected)
                || s.deps.zip(deps).map_or(s.deps != deps, |(old, new)| !new.same_policy(old))
                || s.source.is_some() != source.is_some()
                || (s.key.city == key.city
                    && s.source.map(|v| v.triangles) != source.map(|v| v.triangles)) => {
                Some(Reason::InputsChanged)
            }
            Some(s) if !s.inventory.complete || !inventory.complete
                || key.inputs.resource.id == 0 || key.inputs.resource.version == 0
                || motion.iter().any(|p| p.id == 0) => Some(Reason::Incomplete),
            Some(s) if budget.is_some() && (domain.is_none() || domain != s.domain
                || source.is_none()) => Some(Reason::MissingImpact),
            _ if budget == Some(0) => Some(Reason::DirtyBudget),
            _ if budget.is_some() && motion.windows(2).any(|w| w[0].id > w[1].id) =>
                Some(Reason::MissingSweep),
            // Local repair admits only exact one-page ownership. Select
            // full scope here rather than issuing a doomed local grant.
            _ if deps.is_some_and(|d| d.runs)
                || paths.is_some_and(|p| p.selected & (PATH_MERGE_GAP | PATH_RUNS | PATH_CLUSTER) != 0) =>
                Some(Reason::InputsChanged),
            _ => None,
        };
        let mut impact = None;
        if let Some(left) = budget.as_mut() {
            if reason.is_none() {
                match (batch.as_ref(), self.published.as_deref()) {
                    (Some(b), Some(base)) => match b.impact(base, &inventory, motion, left) {
                        Ok(result) => impact = Some(result),
                        Err(why) => reason = Some(why),
                    },
                    _ => reason = Some(Reason::MissingImpact),
                }
            }
        }
        let mut plan = Plan {
            impact,
            direct_pool: self.direct_owner.as_ref().map(|o| Arc::clone(&o.0)),
            path_state: AtomicU8::new(UNREPORTED),
            recovery_taken: AtomicBool::new(false),
            budget: OnceLock::new(),
            budget_required: AtomicBool::new(false),
            local: None,
            ticket: Ticket {
                state: Arc::new(AtomicU8::new(BUILDING)),
                pool: self.pool,
                stamp: layout::Ticket { snapshot: key.snapshot, epoch: 0 },
                withdrawal: self.withdrawal,
            },
            base: self.published.clone(),
            next: Arc::new(Scene {
                domain,
                view,
                key,
                inventory,
                columns,
                deps,
                source,
                paths,
            }),
            reason,
            global_only: false,
            ids: Arc::new(Vec::new()),
            changes: Vec::new(),
            world_sweep: None,
            receivers: Vec::new(),
        };
        // Resolve any scope change while private, before issuing the epoch
        // or touching the resident. Never widen an existing local grant.
        match plan.collect(motion, width, budget) {
            Ok(()) => {}
            Err(Error::Allocation) if budget.is_some() => {
                plan.reason = Some(Reason::DirtyBudget);
            }
            Err(e) => return Err(e),
        }
        if budget.is_some() && plan.all() {
            // A global scope carries no partial evidence, including when
            // the receiver pass ran out of budget after building the IDs.
            plan.global_only = true;
            plan.impact = None;
            plan.ids = Arc::new(Vec::new());
            plan.changes = Vec::new();
            plan.world_sweep = None;
            plan.receivers = Vec::new();
        }
        if !plan.all() {
            plan.local = Some(Arc::new(LocalGate {
                base: self.published_header.ok_or(Error::Mismatch)?,
                words: self.published_words,
                binding: OnceLock::new(),
                used: OnceLock::new(),
                window: AtomicU64::new(0),
            }));
        }
        // Plan is still private: no worker can observe the unissued key.
        if self.withdrawn() {
            self.withdraw();
            return Err(Error::Stale);
        }
        let next = Arc::get_mut(&mut plan.next).ok_or(Error::Mismatch)?;
        next.key.epoch = issue(&LAST_EPOCH)?;
        plan.ticket.stamp.epoch = next.key.epoch;
        if self.pool.is_none() {
            self.pool = std::num::NonZeroU32::new(next.key.epoch).map(PoolId);
        }
        plan.ticket.pool = self.pool;
        self.fault_pending = None;
        self.issued = Some(plan.ticket.clone());
        self.fork_for = None;
        if self.keep_previous && self.owner.as_ref().is_some_and(Ticket::authorized) {
            self.previous = self.owner.take();
        } else {
            Self::revoke(&mut self.owner);
        }
        self.latest = Some(next.key);
        self.latest_columns = columns;
        self.latest_deps = deps;
        self.latest_source = source;
        self.latest_paths = paths;
        self.owner = Some(plan.ticket.clone());
        Ok(plan)
    }

    /// P2 holds its exclusive owner lock across publish and the infallible
    /// activation of exactly this candidate. No acquire/pump may interleave.
    pub fn publish(
        &mut self,
        plan: &Plan,
        frame: &Frame,
        dir: &DirBuf,
        pool_words: usize,
    ) -> Result<(), Error> {
        // Whole has not flipped its ring yet. A just-withdrawn physical
        // success is not permission to complete the host-side swap.
        let old = self.resident_ticket.clone();
        let base = self.published.clone();
        let header = self.published_header;
        let words = self.published_words;
        self.publish_with(plan, frame, dir, pool_words, || true)?;
        if !plan.ticket.authorized() {
            self.withdraw();
            // P2 has not flipped. The old physical ticket is the one it
            // still needs for release, not this rejected Whole candidate.
            self.resident_ticket = old;
            self.published = base;
            self.published_header = header;
            self.published_words = words;
            return Err(Error::Stale);
        }
        Ok(())
    }

    /// An alternative atomic frame-boundary swap. All allocation, GPU copies
    /// and waiting for a free ring slot must finish before this call.
    /// On false the closure guarantees that neither live nor cpu_dir changed.
    pub fn publish_with(
        &mut self,
        plan: &Plan,
        frame: &Frame,
        dir: &DirBuf,
        pool_words: usize,
        activate: impl FnOnce() -> bool,
    ) -> Result<(), Error> {
        self.commit(plan, frame, dir, pool_words, false, activate)
    }

    // Only SlotLedger can select Direct. A lease must be created inside
    // the same decision that authorizes its immutable directory.
    fn commit(
        &mut self,
        plan: &Plan,
        frame: &Frame,
        dir: &DirBuf,
        pool_words: usize,
        direct: bool,
        activate: impl FnOnce() -> bool,
    ) -> Result<(), Error> {
        // An obsolete worker never executes an owner transition, even
        // if withdrawal raced the last preflight. The current owner
        // observes permanent withdrawal independently of this callback.
        if plan.ticket.pool != self.pool
            || !self.owner.as_ref().is_some_and(|t| t.same(plan.ticket()))
        {
            return Err(Error::Stale);
        }
        if self.withdrawn() {
            self.withdraw();
            return Err(Error::Stale);
        }
        if !self.current(plan.ticket()) || self.latest != Some(plan.key()) {
            return Err(Error::Stale);
        }
        let mut header = [0u32; layout::HEAD_WORDS];
        let expected_state = if direct { STAGING } else { BUILDING };
        if !frame.coherent()
            || plan.ticket.state.load(Ordering::Acquire) != expected_state
            || (plan.budget_required.load(Ordering::Acquire)
                && !plan.budget.get().is_some_and(|b| b.receipt.get()
                    .is_some_and(|c| b.accepts(plan, direct, c).is_ok())))
            || !plan.coverage_ready(dir, direct)
            || frame.key != plan.key()
            || self.latest_deps != plan.next.deps
            || self.latest_source != plan.next.source
            || self.latest_paths != plan.paths()
            || plan.next.deps.is_some_and(|d| d.direct != direct)
            || check_dir(dir, frame.key, pool_words, plan.abi()).is_err()
            || (dir.words[layout::H_PAGE_CAP] as usize).checked_mul(layout::PAGE_WORDS)
                != Some(pool_words)
            || plan.next.columns.is_some_and(|c| column_flags(dir) != Ok(c))
        {
            Self::revoke(&mut self.owner);
            return Err(Error::Mismatch);
        }
        header.copy_from_slice(&dir.words[..layout::HEAD_WORDS]);
        // A partial directory inherits clean cells. The candidate may not
        // change the pool geometry or the meaning of those cells, even
        // for a legacy caller that didn't pin columns at begin time.
        if !plan.all() && !self.published_header.as_ref().is_some_and(|old| {
            plan.base_key().is_some_and(|key| {
                self.published.as_ref().is_some_and(|s| s.key == key)
                    && old[layout::H_SNAPSHOT] == key.snapshot
                    && old[layout::H_EPOCH] == key.epoch
            }) && [
                layout::H_MAGIC,
                layout::H_PAGE_CAP,
                layout::H_FLAGS,
                layout::H_NEAR_BASE,
                layout::H_AUX_BASE,
                layout::H_AUX_MODE,
                layout::H_SUPER_BASE,
            ]
            .into_iter()
            .all(|i| old[i] == header[i])
        }) {
            Self::revoke(&mut self.owner);
            return Err(Error::Mismatch);
        }
        // A stale worker cannot race the final owner check with a
        // producer revoke. Only the exclusive owner can leave FINALIZING.
        if !plan.close_paths(header[layout::H_FLAGS]) {
            Self::revoke(&mut self.owner);
            return Err(Error::Mismatch);
        }
        if plan.ticket.state.compare_exchange(
            expected_state, FINALIZING, Ordering::AcqRel, Ordering::Acquire,
        ).is_err() {
            Self::revoke(&mut self.owner);
            return Err(Error::Stale);
        }
        if self.withdrawn() {
            self.withdraw();
            return Err(Error::Stale);
        }
        if !activate() {
            if self.withdrawn() {
                self.withdraw();
            } else {
                Self::revoke(&mut self.owner);
            }
            return Err(Error::Mismatch);
        }
        // From here the physical flip is irrevocable. If another Slot
        // disabled this recipe during the flip, keep its lease for normal
        // retirement without ever granting a new frame a usable ticket.
        if direct {
            self.resident_ticket = Some(plan.ticket.clone());
        }
        if self.withdrawn() {
            self.withdraw();
        } else {
            Self::revoke(&mut self.previous);
            if !direct {
                self.resident_ticket = Some(plan.ticket.clone());
            }
            self.published_header = Some(header);
            self.published_words = dir.words.len();
            self.published = Some(plan.next.clone());
            // Ticket::authorized checks the global word again on every use.
            plan.ticket.state.store(PUBLISHED, Ordering::Release);
        }
        Ok(())
    }

    /// Optional S4 sun219_checked uniform. Values come from the frame and
    /// the actual bound allocations (word counts, not bytes). Do not derive
    /// them from DIR. None disables the candidate for this complete frame.
    pub fn checked_binding(
        &self,
        frame: &Frame,
        bound: Key,
        dir: &DirBuf,
        dir_words: impl TryInto<usize>,
        pool_words: impl TryInto<usize>,
    ) -> Option<[u32; 4]> {
        self.checked_binding_abi(frame, bound, dir, dir_words, pool_words, layout::MAGIC)
    }

    /// abi comes from the selected control/shader interface, never DIR.
    pub fn checked_binding_abi(
        &self,
        frame: &Frame,
        bound: Key,
        dir: &DirBuf,
        dir_words: impl TryInto<usize>,
        pool_words: impl TryInto<usize>,
        abi: u32,
    ) -> Option<[u32; 4]> {
        let dir_words = dir_words.try_into().ok()?;
        let pool_words = pool_words.try_into().ok()?;
        let control = self.checked_binding_header_abi(
            frame, bound, dir.words.get(..layout::HEAD_WORDS)?, dir_words, pool_words, abi,
        )?;
        check_dir(dir, bound, pool_words, abi).ok()?;
        layout::frame_fits_abi(&dir.words, control, abi).then_some(control)
    }

    /// Optional compact ring. The caller pins the exact immutable resource
    /// pair that supplied this header. Publication still validates the full
    /// directory, including tail columns. Never take sizes from the header.
    pub fn checked_binding_header(
        &self,
        frame: &Frame,
        bound: Key,
        header: &[u32],
        dir_words: impl TryInto<usize>,
        pool_words: impl TryInto<usize>,
    ) -> Option<[u32; 4]> {
        self.checked_binding_header_abi(frame, bound, header, dir_words, pool_words, layout::MAGIC)
    }

    pub fn checked_binding_header_abi(
        &self,
        frame: &Frame,
        bound: Key,
        header: &[u32],
        dir_words: impl TryInto<usize>,
        pool_words: impl TryInto<usize>,
        abi: u32,
    ) -> Option<[u32; 4]> {
        let dir_words = dir_words.try_into().ok()?;
        let pool_words = pool_words.try_into().ok()?;
        let approved = self.published_header.as_ref()?;
        // Use the published scene, never the pending replacement's ABI.
        let configured = abi_for_columns(self.published.as_ref()?.columns.unwrap_or(0));
        if self.route(frame) != Route::UseTable
            || bound != frame.key
            || layout::abi_agree(&[configured, abi, approved[layout::H_MAGIC]]) != Some(abi)
            || header != approved.as_slice()
            || self.published_words < layout::HEAD_WORDS
            || dir_words < self.published_words
            || pool_words < 4
            || approved[layout::H_PAGE_CAP] as usize > pool_words / layout::PAGE_WORDS
        {
            return None;
        }
        Some([
            frame.acceleration,
            bound.epoch,
            u32::try_from(dir_words).ok()?,
            u32::try_from(pool_words).ok()?,
        ])
    }

    /// Validate the exact capability, not just a copied header. 'pin' and
    /// acquisition of the actual immutable buffers remain under P2's lock.
    pub fn checked_lease(
        &self,
        frame: &Frame,
        lease: &SlotLease,
        dir_words: impl TryInto<usize>,
        pool_words: impl TryInto<usize>,
    ) -> Option<[u32; 4]> {
        self.checked_lease_abi(frame, lease, dir_words, pool_words, layout::MAGIC)
    }

    pub fn checked_lease_abi(
        &self,
        frame: &Frame,
        lease: &SlotLease,
        dir_words: impl TryInto<usize>,
        pool_words: impl TryInto<usize>,
        abi: u32,
    ) -> Option<[u32; 4]> {
        let ticket = self.authorized_ticket(frame.key)?;
        if !lease.matches_abi(frame.key, ticket.layout_ticket(), abi)
            || !ticket.same(lease.ticket())
        {
            return None;
        }
        self.checked_binding_header_abi(frame, lease.key(), lease.header(), dir_words, pool_words, abi)
    }

    /// Optional C02 light gate, invoked with actual per-frame uniforms and
    /// independently recorded AS/blocks/DIR/POOL stamps. Never read GPU data.
    pub fn route_light(&self, frame: &Frame, light: &light07::FrameGen) -> Route {
        let scene = self.route(frame);
        if scene == Route::HoldPreviousScene
            || light.accel != frame.acceleration
            || light.blocks != frame.blocks
            || light.publisher != frame.key.snapshot
        {
            return Route::HoldPreviousScene;
        }
        let optics = light.optics_x.to_bits();
        let strength = light.sun_w.to_bits();
        if scene != Route::UseTable
            || self.published.as_ref().and_then(|s| s.deps).is_some_and(|d| d.sun_w != strength)
            || !(0x3f00_0001..0x7f80_0000).contains(&optics)
            || !(0x0080_0000..0x7f80_0000).contains(&strength)
            || !columns_match(light.sun, 0)
            || light07::day_of(light.sun) != Some(strength > 0x3f00_0000)
            || light.ticket_snapshot != frame.key.snapshot
            || light.ticket_epoch != frame.key.epoch
            || light.sun.map(f32::to_bits) != frame.key.inputs.projection.sun
        {
            return Route::Original;
        }
        match light07::route(light) {
            light07::Route::Table => Route::UseTable,
            light07::Route::HoldPrevious => Route::HoldPreviousScene,
            light07::Route::Original => Route::Original,
        }
    }

    /// Dynamic host entry. Moving light inputs belong to this logical
    /// scene even though 07 handles only the direct solar visibility term.
    pub fn route_scene(
        &self,
        frame: &Frame,
        light: &light07::FrameGen,
        extra: &light07::SceneExtra<'_>,
    ) -> Route {
        let current = super::admit07::SceneStamps07 {
            publisher: light.publisher,
            accel: light.accel,
            blocks: light.blocks,
            lights: extra.lights,
        };
        if freeze_scene(Some(current), frame.key.snapshot, [self]).is_err() {
            return Route::HoldPreviousScene;
        }
        let scene = self.route_light(frame, light);
        if scene != Route::UseTable {
            return scene;
        }
        if extra.passes.is_empty() {
            return Route::Original;
        }
        match light07::route_scene(light, extra) {
            light07::Route::Table => Route::UseTable,
            light07::Route::HoldPrevious => Route::HoldPreviousScene,
            light07::Route::Original => Route::Original,
        }
    }

    /// Use the actual frame's dependency record, never the latest request.
    /// This also works for an explicitly retained, still-authorized old
    /// frame while an unrelated replacement is building. A caller with a
    /// different target geometry must run route_pending first.
    pub fn route_versioned(
        &self,
        frame: &Frame,
        light: &light07::FrameGen,
        extra: &light07::SceneExtra<'_>,
        actual: Dependencies,
    ) -> Route {
        let route = self.route_scene(frame, light, extra);
        if route != Route::UseTable {
            return route;
        }
        if self.published.as_ref().and_then(|s| s.deps) == Some(actual) {
            Route::UseTable
        } else {
            Route::Original
        }
    }

    /// Compare the actual frame with the target world, never with the
    /// selected table. A mere uniform change in that world can use A.
    /// A committed edit can change materials, hits or blocks even if the
    /// city stream was reused. Do not downgrade that mismatch to A.
    pub fn route_pending(&self, frame: &Frame, requested: Key) -> Route {
        let actual = frame.key;
        if !frame.coherent() || actual.snapshot < self.scene_floor()
            || requested.snapshot != actual.snapshot || requested.world != actual.world
            || requested.city == 0 || actual.city != requested.city
            || actual.inputs.resource != requested.inputs.resource
        {
            return Route::HoldPreviousScene;
        }
        if actual != requested || requested.epoch == 0 {
            return Route::Original;
        }
        self.route(frame)
    }

    pub fn route(&self, frame: &Frame) -> Route {
        if !frame.coherent() || frame.key.snapshot < self.scene_floor() {
            return Route::HoldPreviousScene;
        }
        if self.authorized_ticket(frame.key).is_some() {
            Route::UseTable
        } else {
            Route::Original
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Route {
    HoldPreviousScene,
    Original,
    UseTable,
}

/// Stable ordering for the optional active-period build. A preference
/// changes neither which profiles are enabled nor the actual light key.
pub fn profile_order(active: u32, enabled: bool) -> [u32; 2] {
    const DAY: u32 = 1;
    const DUSK: u32 = 2;
    if enabled && active == DUSK {
        [DUSK, DAY]
    } else {
        [DAY, DUSK]
    }
}

/// Check the requested direction and column set before allocating a DIR.
/// Reject unknown bits, both AUX modes at once, and non-finite directions.
pub fn columns_match(sun: [f32; 3], columns: u32) -> bool {
    if guard_build(sun).is_err() {
        return false;
    }
    let aux = match light07::day_of(sun) {
        Some(true) => layout::COL_AUX_EMPTY,
        Some(false) => layout::COL_AUX_COVER,
        None => return false,
    };
    columns & !(layout::COL_NEAR | layout::COL_SUPER | aux | layout::COL_AUX_SOLO
        | layout::COL_ROWS) == 0
        && (columns & layout::COL_AUX_SOLO == 0 || columns & aux != 0)
}

// Interpret only a validated CPU header.
fn column_flags(dir: &DirBuf) -> Result<u32, Error> {
    let w = &dir.words;
    let near = if w[layout::H_NEAR_BASE] != 0 {
        layout::COL_NEAR
    } else {
        0
    };
    let mode = w[layout::H_AUX_MODE];
    let solo = if mode & layout::AUX_SOLO != 0 {
        layout::COL_AUX_SOLO
    } else {
        0
    };
    let aux = match mode & !layout::AUX_SOLO {
        0 if w[layout::H_AUX_BASE] == 0 => 0,
        layout::AUX_EMPTY if w[layout::H_AUX_BASE] != 0 => layout::COL_AUX_EMPTY,
        layout::AUX_COVER if w[layout::H_AUX_BASE] != 0 => layout::COL_AUX_COVER,
        _ => return Err(Error::Mismatch),
    };
    let summary = if w[layout::H_SUPER_BASE] != 0 {
        layout::COL_SUPER
    } else {
        0
    };
    let rows = match w[layout::H_MAGIC] {
        layout::MAGIC => 0,
        layout::MAGIC_ROWS => layout::COL_ROWS,
        _ => return Err(Error::Mismatch),
    };
    Ok(near | aux | summary | solo | rows)
}

fn check_dir(dir: &DirBuf, key: Key, pool_words: usize, abi: u32) -> Result<(), Error> {
    if key.snapshot == 0
        || key.epoch == 0
        || dir.words.len() < layout::HEAD_WORDS
        || (matches!(key.inputs.algorithm >> 48, 0x0718 | 0x071a)
            && dir.words[layout::H_NEAR_BASE..=layout::H_SUPER_BASE].iter().any(|&w| w != 0))
        || u32::try_from(pool_words).is_err()
        || u32::try_from(dir.words.len()).is_err()
    {
        return Err(Error::Mismatch);
    }
    let p = key.inputs.projection;
    dir.check(
        pool_words,
        p.sun.map(f32::from_bits),
        layout::Ticket {
            snapshot: key.snapshot,
            epoch: key.epoch,
        },
        abi,
    )
    .map_err(|_| Error::Mismatch)?;
    let w = &dir.words;
    // S3 places proofs only on whole Upper entries with a physical page.
    // Neither a partial bound nor a whole-cell cover proves an empty row.
    if abi == layout::MAGIC_ROWS && w[layout::HEAD_WORDS..w[layout::H_DIR_WORDS] as usize]
        .chunks_exact(layout::COARSE_WORDS)
        .enumerate()
        .any(|(ci, e)| {
            if e[2] & !layout::PAGE_MASK == 0 {
                return false;
            }
            let cell = dir.get(ci);
            dir.rows(ci) == 0xff || cell.page == 0 || cell.partial()
                || cell.state() != layout::State::Upper
        })
    {
        return Err(Error::Mismatch);
    }
    if w[layout::H_SNAPSHOT] != key.snapshot
        || w[layout::H_EPOCH] != key.epoch
        || w[layout::H_U..layout::H_U + 3] != p.axes[0]
        || w[layout::H_V..layout::H_V + 3] != p.axes[1]
        || [w[layout::H_U + 3], w[layout::H_V + 3]] != p.origin
        || w[layout::H_W..layout::H_DX] != p.fine.map(|n| (n as f32).to_bits())
        || w[layout::H_DX..layout::H_SNAPSHOT] != p.pitch
    {
        return Err(Error::Mismatch);
    }
    if !columns_match(p.sun.map(f32::from_bits), column_flags(dir)?) {
        return Err(Error::Mismatch);
    }
    Ok(())
}

impl Plan {
    /// Page-aligned fine rectangles, merged along each dirty row. Full builds
    /// can be split into strips by P2 without rescanning the AS once per page.
    pub fn strips(&self) -> impl Iterator<Item = Rect> + '_ {
        let [w, h] = self.next.view.grid;
        let full = self.all().then_some(Rect { x0: 0, y0: 0, x1: w, y1: h });
        // closure() checked this immutable list before issuing the ticket.
        // This iterator is descriptive. prepare_local is the fallible gate.
        let local = layout::dirty_runs(&self.ids, w / PAGE_SIDE, h / PAGE_SIDE);
        full.into_iter().chain(local.into_iter().flatten().map(layout::PageRun::fine))
    }

    /// Legacy constructors return no Local capability. Only full builds
    /// may use them. Local jobs fork the pinned resident and prepare_local.
    pub fn directory(
        &self,
        base: Option<(&DirBuf, Key)>,
        page_cap: u32,
        flags: u32,
    ) -> Result<(DirBuf, layout::Dirty), Error> {
        self.directory_with_columns(base, page_cap, flags, 0)
    }

    /// Optional allMin / day-empty / dusk-cover / SUPER columns follow the same
    /// ticket and dirty rects as the primary table. Never fork across modes.
    pub fn directory_with_columns(
        &self,
        base: Option<(&DirBuf, Key)>,
        page_cap: u32,
        flags: u32,
        columns: u32,
    ) -> Result<(DirBuf, layout::Dirty), Error> {
        self.make_directory(base, page_cap, flags, columns, false)
    }

    /// Only SlotLedger owns Direct references. Full builds only.
    pub fn directory_direct(
        &self,
        base: Option<(&DirBuf, Key)>,
        page_cap: u32,
        flags: u32,
        columns: u32,
    ) -> Result<(DirBuf, layout::Dirty), Error> {
        self.make_directory(base, page_cap, flags, columns, true)
    }

    fn make_directory(
        &self,
        _base: Option<(&DirBuf, Key)>,
        page_cap: u32,
        flags: u32,
        columns: u32,
        direct: bool,
    ) -> Result<(DirBuf, layout::Dirty), Error> {
        if self.ticket.cancelled() {
            return Err(Error::Stale);
        }
        self.check_columns(columns)?;
        if self.next.deps.is_some_and(|d| d.direct != direct) {
            return Err(Error::Mismatch);
        }
        if flags & layout::FLAG_LOWER == 0 && columns & layout::COL_AUX_COVER != 0 {
            return Err(Error::InvalidInput);
        }
        if !self.all() {
            return Err(Error::Mismatch);
        }
        let dir = DirBuf::with_abi(
            &self.next.view,
            self.layout_ticket(),
            page_cap,
            flags,
            columns,
            self.abi(),
        ).map_err(|_| Error::Allocation)?;
        Ok((dir, layout::Dirty::default()))
    }
}

/// Owned request for P2's private build. Keep the guard alive through a
/// staging wait. P2 rechecks the original ticket under its activation lock.
#[derive(Clone)]
pub struct Upload {
    ticket: Ticket,
    ids: Option<Arc<Vec<u32>>>,
    key: Key,
    view: View,
    columns: Option<u32>,
    deps: Option<Dependencies>,
    source: Option<AsStamp>,
}

impl Plan {
    pub fn abi(&self) -> u32 {
        abi_for_columns(self.next.columns.unwrap_or(0))
    }

    pub fn matches_backend(&self, columns: u32, direct: bool, runs: bool) -> bool {
        self.ticket.live() && self.check_columns(columns).is_ok()
            && self.next.deps.map_or(true, |d| d.direct == direct && d.runs == runs)
    }

    fn check_columns(&self, columns: u32) -> Result<(), Error> {
        if !columns_match(self.next.view.s, columns)
            || (columns & layout::COL_ROWS != 0 && self.next.columns.is_none())
            || self.next.columns.is_some_and(|pinned| pinned != columns)
        {
            return Err(Error::Mismatch);
        }
        Ok(())
    }

    pub fn upload_with_columns(
        &self,
        resident: Option<Key>,
        columns: u32,
    ) -> Result<Upload, Error> {
        self.check_columns(columns)?;
        let mut request = self.upload(resident)?;
        request.columns = Some(columns);
        Ok(request)
    }

    /// A missing or different resident requires abort and a new full
    /// ticket. Never silently turn a local lease into a full write grant.
    pub fn upload(&self, resident: Option<Key>) -> Result<Upload, Error> {
        if self.ticket.cancelled() {
            return Err(Error::Stale);
        }
        let ids = (!self.all()).then(|| self.ids.clone());
        if !self.matches_scope(resident, ids.as_ref().map(|v| v.as_slice())) {
            return Err(Error::Mismatch);
        }
        Ok(Upload {
            ticket: self.ticket.clone(),
            ids,
            key: self.key(),
            view: self.next.view,
            columns: self.next.columns,
            deps: self.next.deps,
            source: self.next.source,
        })
    }
}

impl Upload {
    pub fn layout_ticket(&self) -> layout::Ticket {
        self.ticket.layout_ticket()
    }
    pub fn ticket(&self) -> &Ticket {
        &self.ticket
    }
    pub fn authorized(&self) -> bool {
        self.ticket.authorized()
    }
    pub fn live(&self) -> bool {
        self.ticket.live()
    }
    pub fn key(&self) -> Key {
        self.key
    }
    pub fn view(&self) -> &View {
        &self.view
    }
    /// None = Scope::All, Some(&[]) = validated clean restamp only.
    pub fn coarse(&self) -> Option<&[u32]> {
        self.ids.as_deref().map(Vec::as_slice)
    }

    /// Key for complete projected bins only. Strip scheduling order,
    /// merge gaps and ticket retries do not change triangle membership.
    pub fn bin_key(&self, point_count: usize, strip_rows: u32) -> Option<BinKey> {
        if !self.live()
            || self.source.is_some_and(|s| s.vertex_count() != Ok(point_count))
            || point_count == 0
            || point_count % 3 != 0
            || u32::try_from(point_count / 3).is_err()
            || strip_rows == 0
            || strip_rows % PAGE_SIDE != 0
            || self.view.grid[1].div_ceil(strip_rows) >= u16::MAX as u32
        {
            return None;
        }
        Some(BinKey {
            inputs: self.key.inputs,
            world: self.key.world,
            city: self.key.city,
            snapshot: self.key.snapshot,
            columns: self.columns,
            deps: self.deps,
            source: self.source,
            point_count,
            strip_rows,
        })
    }
}

/// Equality is deliberately stricter than just the point count or sun ID.
/// Independent directions may share workspace, never each other's bins.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct BinKey {
    inputs: Inputs,
    world: u64,
    city: u64,
    snapshot: u32,
    columns: Option<u32>,
    deps: Option<Dependencies>,
    source: Option<AsStamp>,
    point_count: usize,
    strip_rows: u32,
}

/// Optional owner-side cache of one complete, successfully built CSR. Its
/// source is borrowed read-only, so its allocation cannot be recycled
/// underneath it. This object holds no POOL or DIR publication privileges.
pub struct Bins<'a, B> {
    source: &'a [[f32; 3]],
    key: BinKey,
    data: B,
}

impl<'a, B> Bins<'a, B> {
    pub fn retain(
        tracker: &Tracker,
        req: &Upload,
        source: &'a [[f32; 3]],
        strip_rows: u32,
        data: B,
    ) -> Option<Self> {
        if !tracker.current(req.ticket()) {
            return None;
        }
        let key = req.bin_key(source.len(), strip_rows)?;
        Some(Self { source, key, data })
    }

    pub fn reuse(
        &self,
        tracker: &Tracker,
        req: &Upload,
        source: &[[f32; 3]],
        strip_rows: u32,
    ) -> Option<&B> {
        if !tracker.current(req.ticket())
            || req.bin_key(source.len(), strip_rows)? != self.key
            || !std::ptr::eq(self.source, source)
        {
            return None;
        }
        Some(&self.data)
    }
}

impl Plan {
    /// A candidate directory is still private. Only its coarse entries own
    /// physical slots. In particular, AUX_SOLO, NEAR and SUPER never own any.
    pub fn held_slots(&self, dir: &DirBuf, logical_pool_words: usize) -> Result<Vec<u64>, Error> {
        if !self.ticket.live() {
            return Err(Error::Stale);
        }
        check_dir(dir, self.key(), logical_pool_words, self.abi())?;
        self.check_columns(column_flags(dir)?)?;
        let cap = dir.words[layout::H_PAGE_CAP] as usize;
        if cap.checked_mul(layout::PAGE_WORDS) != Some(logical_pool_words) {
            return Err(Error::Mismatch);
        }
        self.checked_pages(dir, false, |_, _, _| Ok(()))
    }

    // Internal only. Call either after held_slots' full directory checks or
    // inside Tracker::commit, which has already validated the same DIR.
    fn checked_pages(
        &self,
        dir: &DirBuf,
        finalizing: bool,
        mut visit: impl FnMut(u32, usize, u32) -> Result<(), Error>,
    ) -> Result<Vec<u64>, Error> {
        let cap = dir.words[layout::H_PAGE_CAP] as usize;
        let n = cap.div_ceil(64);
        let mut held = reserved::<u64>(n)?;
        held.resize(n, 0);
        for (ci, slot, code) in named_pages(dir) {
            if !layout::claim(&mut held, cap as u32, slot as u32) {
                return Err(Error::Mismatch);
            }
            visit(ci, slot, code)?;
        }
        let valid = if finalizing {
            self.ticket.state.load(Ordering::Acquire) == FINALIZING && self.ticket.permitted()
        } else {
            self.ticket.live()
        };
        if !valid {
            return Err(Error::Stale);
        }
        Ok(held)
    }
}

// Only after check_dir. The main table ends before the optional columns.
fn named_pages(dir: &DirBuf) -> impl Iterator<Item = (u32, usize, u32)> + '_ {
    let end = dir.words[layout::H_DIR_WORDS] as usize;
    dir.words[layout::HEAD_WORDS..end]
        .chunks_exact(layout::COARSE_WORDS)
        .enumerate()
        .filter_map(|(ci, e)| {
            let page = e[2] & layout::PAGE_MASK;
            Some((ci as u32, page.checked_sub(1)? as usize, e[3] >> 2))
        })
}

fn held_indices(bits: &[u64]) -> impl Iterator<Item = usize> + '_ {
    bits.iter().copied().enumerate().flat_map(|(word, mut mask)| {
        std::iter::from_fn(move || {
            if mask == 0 {
                return None;
            }
            let bit = mask.trailing_zeros() as usize;
            mask &= mask - 1;
            Some(word * 64 + bit)
        })
    })
}

/// A borrowed, fully reduced cell. No page data is retained by the ledger.
#[derive(Clone, Copy)]
pub struct PageInput<'a> {
    pub ci: u32,
    pub valid: u64,
    pub hi: &'a [f32; layout::PAGE_CELLS],
    pub lo: &'a [f32; layout::PAGE_CELLS],
}

const MAX_RUN: usize = 64;

/// Only four CPU indices, never copies of the pages. Swaps are reversible
/// until the first page is emitted. Later failures discard the whole job.
#[derive(Clone, Copy, Debug)]
struct ClusterReservation {
    cells: [u32; 4],
    count: usize,
    first: u32,
    swapped_from: [u32; 4],
    prior_search: u32,
}

// Optional P2 backend. Use INSTEAD OF PoolBuf on one fresh physical pool.
// There is no second publication counter and no CPU copy of page contents.
// A reusable pool has FREE (code == 0), private STAGING (code != 0,
// refs == last_epoch == 0), and immutable HELD (refs > 0) slots.
// A tombstone (code == CODE_LIMIT, refs == 0) is outside all legal codes,
// free runs, staging, and leases. Only destroying its allocation removes it.
// After abandonment even a released slot is permanently unavailable.
#[derive(Clone, Copy, Default, Debug)]
struct Slot {
    code: u32,
    // While FREE this is the inverse index in free[]. While STAGING or
    // referenced it is the coarse cell (low 24) plus proven empty rows
    // (high 8). Neither field is packed into the actual POOL owner word.
    owner: u32,
    refs: u32,
    last_epoch: u32,
}

/// One physical pool and one submission queue. Only the ledger records a
/// prefix already consumed by a successful retirement. This lower bound
/// detects stale serials; it cannot establish completion or close a gap.
#[derive(Debug, Default)]
struct PoolIdentity {
    closed: AtomicBool,
    // Terminal ownership loss differs from an orderly abandon: the latter
    // remains chargeable and can still retire old readers.
    lost: AtomicBool,
    published: AtomicUsize,
    cap: u32,
    retired_through: AtomicU64,
}

fn payload<T>(count: usize) -> Option<u64> {
    u64::try_from(count.checked_mul(std::mem::size_of::<T>())?).ok()
}

// One shared allocation per physical pool. Model the strong and weak
// counts plus payload and padding. Allocator headers are outside the model.
fn ledger_storage(slots: usize, free: usize, staged: usize) -> Option<u64> {
    use std::alloc::Layout;
    let (identity, _) = Layout::new::<[usize; 2]>().extend(Layout::new::<PoolIdentity>()).ok()?;
    u64::try_from(identity.pad_to_align().size()).ok()?
        .checked_add(payload::<Slot>(slots)?)?
        .checked_add(payload::<u32>(free)?)?
        .checked_add(payload::<u32>(staged)?)
}

/// Requested heap payload for one Direct pool and n simultaneously live
/// held bitmaps (including a candidate during publish). Do not count the
/// same lease twice when moving it out of a ring. Zero capacity is legal.
pub fn direct_heap_bytes(page_cap: u32, leases: usize) -> Option<u64> {
    if page_cap >= 1 << 24 {
        return None;
    }
    let n = page_cap as usize;
    let words = n.div_ceil(64).checked_mul(leases)?;
    ledger_storage(n, n, n)?.checked_add(payload::<u64>(words)?)
}

/// Standalone model. If P2 counts enclosing structs already, use the
/// heap-only function instead. Ticket state is shared with the plan.
pub fn direct_bytes(page_cap: u32, leases: usize) -> Option<u64> {
    direct_heap_bytes(page_cap, leases)?
        .checked_add(payload::<SlotLedger>(1)?)?
        .checked_add(payload::<SlotLease>(leases)?)
}

/// One physical pool, including the transient lease before publication.
/// Budget the maximum number of retirees during this admission window.
/// This bounds requests, not allocator overhead or storage owned by P2.
pub fn direct_bound(page_cap: u32, ring_max: usize, retiring: usize) -> Option<u64> {
    Some(direct_charge(page_cap, ring_max, retiring)?.total_bytes)
}

pub fn direct_allocations(page_cap: u32, leases: usize) -> Option<u64> {
    direct_heap_bytes(page_cap, leases)?;
    let count = u64::try_from(leases).ok()?;
    // One Ticket state per lease (including the pending candidate).
    // A quarantined STAGING job can outlive its replacement request.
    // No array or bitmap allocation is needed in a zero-page pool.
    if page_cap == 0 {
        count.checked_add(2)
    } else {
        count.checked_mul(2)?.checked_add(5)
    }
}

// Only the root owner may return unallocated construction headroom. First
// handoff permanently closes that window, even if its job finishes early.
const SCENE_BUILD: u8 = 0;
const SCENE_FIXED: u8 = 1;
const SCENE_EXITED: u8 = 2;
const SCENE_REFUNDED: u8 = 3;

/// Keep the watch with the predecessor record when moving its hold to
/// escrow. This is not a SceneUse and never delays last-holder exit.
/// A missing or abandoned escrow cannot signal by dropping this object.
#[must_use]
#[derive(Clone, Debug)]
pub struct RefundWatch {
    live: &'static AtomicU64,
    owners: Arc<AtomicU8>,
}

impl RefundWatch {
    pub fn refunded(&self) -> bool {
        self.owners.load(Ordering::Acquire) == SCENE_REFUNDED
    }
}

#[derive(Debug)]
struct LastSceneUse {
    state: Arc<AtomicU8>,
}

impl Drop for LastSceneUse {
    fn drop(&mut self) {
        // Only the final strong owner reaches this destructor. All covered
        // resources must precede its guard in field destruction order.
        self.state.store(SCENE_EXITED, Ordering::Release);
    }
}

/// Keep one guard after the Slot's resources and one in each escaping job.
/// Clones are bound to this reservation; the refund owner has no constructor
/// for a replacement guard and cannot assert completion with a boolean.
#[must_use]
#[derive(Debug)]
pub struct SceneUse(Arc<LastSceneUse>);

impl Clone for SceneUse {
    fn clone(&self) -> Self {
        self.0.state.store(SCENE_FIXED, Ordering::Release);
        Self(Arc::clone(&self.0))
    }
}

/// Single debit for a scene's admitted peak. Transfer this same object
/// with its command queue. Dropping evidence never credits the counter.
#[must_use]
#[derive(Debug)]
pub struct SceneHold {
    live: &'static AtomicU64,
    owners: Arc<AtomicU8>,
    bytes: u64,
    last: Option<u64>,
    completed: u64,
}

// R27: the first private publication is kept even if the second direction
// fails. Keep its actual capability, never a mutable plan for its next rung.
struct SerialPeer {
    key: Key,
    ticket: Ticket,
    resident: u64,
    receipt: super::upload::BuildCharge,
}

/// One synchronous initial construction per reservation. The mutable borrow
/// spans BOTH directions and all retries. There is no transferable permission
/// for the next rung and no way to shrink this debit during the second build.
#[must_use]
pub struct SerialBuild<'a> {
    hold: &'a mut SceneHold,
    source: AsStamp,
    stream: u64,
    shared: bool,
    peer: Option<SerialPeer>,
    closed: bool,
}

impl SerialBuild<'_> {
    // Work columns reside in workspace, or entirely in build for the
    // low-memory schedule. Plain workers are a separate fixed allowance
    // outside P2's measured dusk peak. CSR is paid in exclusive only.
    fn moving_limit(split: &super::upload::PeakSplit) -> Result<u64, Error> {
        let i = &split.items;
        let columns = i.planes.checked_add(i.gather).ok_or(Error::Exhausted)?;
        let inline = if split.workspace == 0 { columns } else {
            if split.workspace != columns { return Err(Error::Mismatch); }
            0
        };
        let minimum = [inline, i.dusk, i.plain_workers, i.claimed, i.local]
            .into_iter().try_fold(0u64, u64::checked_add).ok_or(Error::Exhausted)?;
        let moving = split.workspace.checked_add(split.exclusive)
            .and_then(|n| n.checked_add(split.build)).ok_or(Error::Exhausted)?;
        if split.resident == 0 || split.build < minimum
            || i.bins.max(i.projection) > split.exclusive
            || i.bins_or_projection != split.exclusive
            || split.resident.checked_add(moving).is_none_or(|n| n == u64::MAX)
        {
            return Err(Error::InvalidInput);
        }
        Ok(moving)
    }

    /// Quote in execution order for two *private* workspaces. Keep the
    /// first direction's whole resident bound and even low-memory scratch
    /// until the first return tells us what actually survived. No old pool
    /// here: reserve() adds observed atomically. Shared work uses pair_total.
    pub fn private_peak(
        first: &super::upload::PeakSplit, second: &super::upload::PeakSplit, stream: u64,
    ) -> Option<u64> {
        if first.resident == 0 || second.resident == 0 || stream == 0 {
            return None;
        }
        let peak = |s: &super::upload::PeakSplit| {
            s.resident.checked_add(Self::moving_limit(s).ok()?)
        };
        let scratch = first.items.planes.checked_add(first.items.gather)?;
        let keep = first.resident.checked_add(first.workspace.max(scratch))?
            .checked_add(first.exclusive)?;
        peak(first)?.max(keep.checked_add(peak(second)?)?).checked_add(stream)
            .filter(|&n| n != u64::MAX)
    }

    /// The amount to lock into both peer choices of P2 admit_pair_pools.
    /// This is not a new build split. No data is exported for shared scratch
    /// or a stale peer. attempt() always recomputes the amount independently.
    pub fn private_retained(&self, period: u32) -> Option<u64> {
        if self.closed || self.shared || self.peer.is_none() || !matches!(period, 1 | 2) {
            return None;
        }
        self.prior(period, &super::upload::PeakSplit::default(), false)
    }

    // The first build has returned all workers. Its retained CSR lives in
    // Scratch; transient fill and projection high water are not retained.
    // A shared workspace is only counted once if every live component is
    // covered by the NEXT allocation envelope, including its initial borrow.
    fn prior(&self, period: u32, split: &super::upload::PeakSplit, empty: bool) -> Option<u64> {
        let Some(peer) = &self.peer else { return Some(0) };
        if !peer.ticket.authorized() || peer.key.inputs.light.id == u64::from(period)
            || peer.receipt.ticket != Some(peer.ticket.layout_ticket())
            || peer.receipt.direct != (peer.key.inputs.algorithm & u64::from(PATH_DIRECT) != 0)
        {
            return None;
        }
        let c = &peer.receipt;
        let keep = peer.resident.checked_add(c.projection_held)?;
        if empty {
            return Some(keep);
        }
        if !self.shared {
            return keep.checked_add(c.scratch_actual);
        }
        (c.planes_actual <= split.items.planes && c.gather_actual <= split.items.gather
            && c.csr_held <= split.items.bins).then_some(keep)
    }

    /// The closure must finish/discard synchronously and may not expose the
    /// private result to a frame. It reads the receipt from its own locked
    /// Solar after checking the exact P2 grant and before any other job.
    pub fn attempt<T>(
        &mut self, period: u32, split: super::upload::PeakSplit,
        build: impl FnOnce() -> Result<(T, Key, Ticket, super::upload::BuildCharge), String>,
    ) -> Result<T, String> {
        self.attempt_inner(period, split, false, build)
    }

    /// Narrow alternative for the SECOND direction only. After P2 has
    /// actually released all scratch, the prior receipt still contains
    /// historical capacities. Keep that receipt intact. The old Solar
    /// remains exclusively borrowed and M2 excludes all other borrowers
    /// for this synchronous attempt. No promise based on a future trim.
    pub fn attempt_after_empty<M: super::upload::GpuMem, T>(
        &mut self, prior: &mut super::upload::Solar<M, Key>, period: u32,
        split: super::upload::PeakSplit,
        build: impl FnOnce() -> Result<(T, Key, Ticket, super::upload::BuildCharge), String>,
    ) -> Result<T, String> {
        let peer = self.peer.as_ref().ok_or("S6 missing first direction")?;
        let h = prior.health();
        if !self.shared || !peer.ticket.authorized() || prior.resident() != Some(peer.key)
            || h.live_ticket != Some(peer.ticket.layout_ticket()) || h.prev_pinned
            || h.staged || h.ledger_lent || h.direct_blocked || h.surrendering
            || h.cleanup_pending || h.abandoned || h.quarantined_plans != 0
            || prior.last_charge() != Some(peer.receipt) || prior.workspace_bytes() != Some(0)
        {
            return Err("S6 missing same-pool empty workspace receipt".into());
        }
        self.attempt_inner(period, split, true, build)
    }

    fn attempt_inner<T>(
        &mut self, period: u32, split: super::upload::PeakSplit, empty: bool,
        build: impl FnOnce() -> Result<(T, Key, Ticket, super::upload::BuildCharge), String>,
    ) -> Result<T, String> {
        if self.closed || !matches!(period, 1 | 2) || split.resident == 0
            || self.hold.holders_exited() || self.hold.last.is_some()
        {
            return Err("S6 serial reservation unavailable".into());
        }
        let prior = self.prior(period, &split, empty).ok_or("S6 stale or uncovered peer")?;
        let moving = Self::moving_limit(&split).map_err(|_| "S6 invalid build allowance")?;
        let need = self.stream.checked_add(prior).and_then(|n| n.checked_add(split.resident))
            .and_then(|n| n.checked_add(moving)).ok_or("S6 pair peak overflow")?;
        if need > self.hold.bytes() || need == u64::MAX {
            return Err("S6 pair exceeds the same scene debit".into());
        }

        // No allocation or ticket before the joint check. An unwinding or
        // unpriced shared attempt cannot certify what it returned to Scratch.
        self.closed = true;
        let before = LAST_EPOCH.load(Ordering::Acquire);
        let (value, key, ticket, c) = match build() {
            Ok(result) => result,
            Err(e) => {
                self.closed = self.shared;
                return Err(e);
            }
        };
        if !ticket.authorized() || !self.source.matches(key) || !key.valid_light()
            || c.ticket != Some(ticket.layout_ticket())
            || c.direct != (key.inputs.algorithm & u64::from(PATH_DIRECT) != 0)
            || key.inputs.light.id != u64::from(period) || key.epoch <= before
            || ticket.stamp.snapshot != key.snapshot || ticket.stamp.epoch != key.epoch
            || ticket.pool.map(|p| p.0.get()) != Some(key.epoch)
            || self.peer.as_ref().is_some_and(|p| p.key.world != key.world
                || p.ticket.pool == ticket.pool || !p.ticket.authorized())
        {
            return Err("S6 serial build needs its own fresh active ticket".into());
        }
        Self::receipt_fits(period, &split, &c)
            .map_err(|_| "S6 serial receipt incomplete or outside its split")?;
        if self.peer.is_none() {
            self.peer = Some(SerialPeer { key, ticket, resident: split.resident, receipt: c });
            self.closed = false;
        }
        Ok(value)
    }

    /// Repeat immediately before activation, including a RingBusy retry.
    /// The caller still checks Tracker::current and reads the exact job's
    /// P2 receipt under the Solar lock. These amounts alone do not bind it.
    pub fn receipt_fits(
        period: u32, split: &super::upload::PeakSplit, c: &super::upload::BuildCharge,
    ) -> Result<(), Error> {
        let items = &split.items;
        let moving = Self::moving_limit(split)?;
        // P2 R30 counts six measured terms. In particular, plain workers
        // and the exported map are already included. Never borrow slack
        // from unobserved writer work, local ids, resident or a peer.
        let measured_limit = [split.exclusive, items.dusk, items.planes, items.gather,
            items.plain_workers, items.claimed].into_iter()
            .try_fold(0u64, u64::checked_add).ok_or(Error::Exhausted)?;
        let planes = c.planes_actual.checked_add(c.gather_actual).ok_or(Error::Exhausted)?;
        // P2 counts growth before reserve; allocator capacity may be
        // larger. Price the higher observation independently per item.
        let high_planes = c.planes_peak.max(c.planes_actual);
        let high_gather = c.gather_peak.max(c.gather_actual);
        let work = high_planes.checked_add(high_gather).ok_or(Error::Exhausted)?;
        if !matches!(period, 1 | 2) {
            return Err(Error::InvalidInput);
        }
        if c.over || !c.complete || c.direction_day != Some(period == 1)
            || !c.ticket.is_some_and(|t| t.live()) || c.unmeasured != 0
            || c.frozen != (period == 1)
            || c.plain_actual > items.plain_workers || c.claims_actual > items.claimed
            || measured_limit > moving || c.total_peak > measured_limit
            || c.total_peak == u64::MAX
            || (period == 1 && c.dusk_peak != 0)
            || (period == 2 && (c.projection_reserved != 0 || c.projection_actual != 0))
            || c.projection_held.checked_add(c.projection_transient) != Some(c.projection_actual)
            || c.csr_peak > items.bins || c.day_peak > split.exclusive
            || c.dusk_peak > items.dusk || c.projection_reserved > items.projection
            || c.projection_actual > c.projection_reserved
            || high_planes > items.planes || high_gather > items.gather
            || c.csr_held > c.csr_peak || c.projection_held > c.projection_actual
            || c.csr_held.checked_add(c.projection_held) != Some(c.day_held)
            || c.day_held > c.day_peak || c.csr_peak > c.day_peak
            || c.projection_actual > c.day_peak
            || planes.checked_add(c.csr_held) != Some(c.scratch_actual)
            || [work, c.day_peak, c.dusk_peak, c.plain_actual, c.claims_actual]
                .into_iter().try_fold(0u64, u64::checked_add) != Some(c.total_peak)
        {
            return Err(Error::Mismatch);
        }
        Ok(())
    }
}

impl SceneHold {
    /// Identity of this exact debit, independent of address reuse, scene
    /// serial numbers or another reservation on the same atomic counter.
    pub fn refund_watch(&self) -> RefundWatch {
        RefundWatch { live: self.live, owners: Arc::clone(&self.owners) }
    }

    pub fn owns_watch(&self, watch: &RefundWatch) -> bool {
        std::ptr::eq(self.live, watch.live) && Arc::ptr_eq(&self.owners, &watch.owners)
    }

    /// Optional serial admission after a predecessor's actual refund.
    /// M2 retains the watch from the specific old scene, never the current
    /// Slot's still-active hold. The existing first-build guard owns both
    /// directions. No new same-scene handoff or shared funding is created.
    pub fn serial_build_after(
        &mut self, stamp: AsStamp, shared: bool, prior: &RefundWatch,
    ) -> Result<SerialBuild<'_>, Error> {
        if !std::ptr::eq(self.live, prior.live) || Arc::ptr_eq(&self.owners, &prior.owners)
            || !prior.refunded()
        {
            return Err(Error::Stale);
        }
        self.serial_build(stamp, shared)
    }

    /// Start before cloning the root guard. This first-build-only option
    /// locks the original debit until both CPU and GPU retirement. Recovery
    /// must price its own work, never reopen an already spent admission.
    pub fn serial_build(&mut self, stamp: AsStamp, shared: bool) -> Result<SerialBuild<'_>, Error> {
        let stream = u64::try_from(stamp.byte_len()?).map_err(|_| Error::Exhausted)?;
        if stamp.snapshot == 0 || stamp.city == 0 || stamp.resource.id == 0
            || stamp.resource.version == 0 || self.last.is_some() || stream >= self.bytes
        {
            return Err(Error::InvalidInput);
        }
        self.owners.compare_exchange(SCENE_BUILD, SCENE_FIXED, Ordering::AcqRel, Ordering::Acquire)
            .map_err(|_| Error::Stale)?;
        Ok(SerialBuild { hold: self, source: stamp, stream, shared, peer: None, closed: false })
    }

    /// P2 priced retained_old = observed. bytes is the incremental peak
    /// only (including temporary stream and shared scratch exactly once).
    /// If another build won admission, reprice before allocating anything.
    pub fn reserve(
        live: &'static AtomicU64, observed: u64, bytes: u64, limit: u64,
    ) -> Option<(Self, SceneUse)> {
        let next = observed.checked_add(bytes)?;
        if bytes == 0 || next > limit {
            return None;
        }
        live.compare_exchange(observed, next, Ordering::AcqRel, Ordering::Acquire).ok()?;
        let owners = Arc::new(AtomicU8::new(SCENE_BUILD));
        let root = SceneUse(Arc::new(LastSceneUse { state: Arc::clone(&owners) }));
        Some((Self { live, owners, bytes, last: None, completed: 0 }, root))
    }

    pub fn bytes(&self) -> u64 {
        self.bytes
    }

    // A corrupt aggregate cannot be repaired by refunding a fraction of
    // this scene from another scene's balance. Require the full old debit.
    fn reduce(&mut self, keep: u64) -> bool {
        let old = self.bytes;
        if keep >= old {
            return false;
        }
        if self.live.fetch_update(Ordering::AcqRel, Ordering::Acquire, |current| {
            current.checked_sub(old)?.checked_add(keep)
        }).is_err() {
            return false;
        }
        self.bytes = keep;
        true
    }

    /// Once at the end of synchronous construction, BEFORE registration
    /// or cloning a guard. Only already freed scratch / unused headroom
    /// may be returned. Zero requires seal and full retirement instead.
    pub fn shrink_to(&mut self, bytes: u64) -> bool {
        if self.last.is_some() || bytes == 0 || bytes > self.bytes
            || self.owners.compare_exchange(SCENE_BUILD, SCENE_FIXED,
                Ordering::AcqRel, Ordering::Acquire).is_err()
        {
            return false;
        }
        bytes == self.bytes || self.reduce(bytes)
    }

    /// Registration is closed. The consumed prefix belongs to this Slot,
    /// never a maximum status or another scene's serial. A failed build
    /// which never registered a command seals with (0, 0).
    pub fn seal(&mut self, last: u64, completed: u64) -> bool {
        if self.last.is_some() || completed > last {
            return false;
        }
        self.last = Some(last);
        self.completed = completed;
        true
    }

    pub fn completed(&self) -> u64 {
        self.completed
    }

    /// Only for a terminal command or one explicitly abandoned by the sole
    /// submitter. The caller checks command identity and status before pop.
    pub fn complete_next(&mut self, serial: u64) -> bool {
        let Some(last) = self.last else { return false };
        if serial == 0 || self.bytes == 0 || serial > last
            || self.completed.checked_add(1) != Some(serial)
        {
            return false;
        }
        self.completed = serial;
        true
    }

    /// Host side of this reservation only. No queue or other generation
    /// is released when a borrowed workspace guard happens to exit.
    pub fn holders_exited(&self) -> bool {
        matches!(self.owners.load(Ordering::Acquire), SCENE_EXITED | SCENE_REFUNDED)
    }

    /// Only this reservation's sealed command prefix. An empty, sealed
    /// queue may be complete even while a writer still owns the resources.
    pub fn readers_exited(&self) -> bool {
        self.last == Some(self.completed)
    }

    pub fn ready(&self) -> bool {
        self.bytes != 0 && self.readers_exited() && self.holders_exited()
    }

    /// GPU retirement and last host/job exit are independent receipts.
    /// Only the original debit and counter can be used. Failure keeps it.
    pub fn release(&mut self) -> bool {
        if !self.ready() || !self.reduce(0) {
            return false;
        }
        // Publish only after the successful full checked subtraction.
        // A partial shrink, CPU exit or a terminal GPU status alone is
        // never observable as permission to use this debit again.
        self.owners.store(SCENE_REFUNDED, Ordering::Release);
        true
    }
}

/// One accounting window, including the temporary lease checked before a
/// flip. P2 owns the buffers, its container slack and workspace separately.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct DirectCharge {
    pub total_bytes: u64,
    pub heap_bytes: u64,
    pub allocations: u64,
    pub leases: usize,
}

impl DirectCharge {
    pub fn with_meta(self, per_alloc_meta: u64) -> Option<u64> {
        self.total_bytes.checked_add(self.allocations.checked_mul(per_alloc_meta)?)
    }
}

fn ticket_storage(count: usize) -> Option<u64> {
    use std::alloc::Layout;
    let (ticket, _) = Layout::new::<[usize; 2]>().extend(Layout::new::<AtomicU8>()).ok()?;
    u64::try_from(ticket.pad_to_align().size().checked_mul(count)?).ok()
}

/// A job and its cleanup retry share one Ticket. Allow one more ticket
/// while the next request awaits admission. They can never hold two
/// candidate bitmaps at once. The resident shares its directory ticket.
pub fn direct_charge(page_cap: u32, ring_max: usize, retiring: usize) -> Option<DirectCharge> {
    if ring_max == 0 {
        return None;
    }
    let leases = ring_max.checked_add(retiring)?.checked_add(1)?;
    let heap_bytes = direct_heap_bytes(page_cap, leases)?
        .checked_add(ticket_storage(leases.checked_add(1)?)?)?;
    let total_bytes = heap_bytes.checked_add(payload::<SlotLedger>(1)?)?
        // P2 loan credential, Tracker witness and pending plan handles
        // share one allocation. Include the replacement request while a
        // discarded plan is still held for cleanup. No extra Arc payload.
        .checked_add(payload::<DirectOwner>(2)?)?
        .checked_add(payload::<Option<Arc<PoolIdentity>>>(leases.checked_add(1)?)?)?
        .checked_add(payload::<Ticket>(2)?)?
        .checked_add(payload::<SlotLease>(leases)?)?;
    Some(DirectCharge {
        total_bytes,
        heap_bytes,
        allocations: direct_allocations(page_cap, leases)?,
        leases,
    })
}

/// Retained by the owner while the sole ledger is in a worker. No access
/// to slots, no authorization to bind, no second allocation. One handle
/// per physical pool, independent of the published light or current Key.
#[derive(Debug)]
pub struct DirectOwner(Arc<PoolIdentity>);

impl DirectOwner {
    pub fn matches(&self, ledger: &SlotLedger) -> bool {
        Arc::ptr_eq(&self.0, &ledger.identity) && !self.0.lost.load(Ordering::Acquire)
    }

    /// Under P2's frame lock. Only the frame owner can publish/retire.
    /// A checked-out writer can fill staged slots but cannot grow storage.
    pub fn charge(&self, page_cap: u32, ring_max: usize, retiring: usize) -> Option<DirectCharge> {
        let active = self.0.published.load(Ordering::Acquire);
        if self.0.cap != page_cap || self.0.lost.load(Ordering::Acquire)
            || active.checked_sub(retiring)? > ring_max
        {
            return None;
        }
        direct_charge(page_cap, ring_max, retiring)
    }
}

/// None means a missing or inconsistent charge. It never means "no cost".
/// Use only for Direct. A known loan and a dropped ledger are distinct.
pub fn retained_direct(
    ledger: Option<&SlotLedger>, owner: Option<&DirectOwner>,
    page_cap: u32, ring_max: usize, retiring: usize,
) -> Option<DirectCharge> {
    let Some(ledger) = ledger else {
        return owner?.charge(page_cap, ring_max, retiring);
    };
    if owner.is_some_and(|o| !o.matches(ledger)) {
        return None;
    }
    let charge = ledger.owner().charge(page_cap, ring_max, retiring)?;
    let actual = ledger.usage()?;
    if actual.heap_bytes > charge.heap_bytes || actual.total_bytes > charge.total_bytes {
        return None;
    }
    Some(charge)
}

/// One physical pool in the owner's inventory. The current and previous
/// DIR of a shared POOL are one item. A replacement POOL is another.
pub struct DirectPool<'a> {
    pub ledger: Option<&'a SlotLedger>,
    pub owner: Option<&'a DirectOwner>,
    pub page_cap: u32,
    pub ring_max: usize,
    pub retiring: usize,
}

impl DirectPool<'_> {
    fn identity(&self) -> Option<&Arc<PoolIdentity>> {
        self.ledger.map(|l| &l.identity).or_else(|| self.owner.map(|o| &o.0))
    }
}

/// The expected count comes from the physical resource registry, including
/// abandoned pools not yet destroyed. Reject missing and duplicated owners
/// instead of allowing two references to one pool to hide a missing one.
pub fn retained_direct_total(
    pools: &[DirectPool<'_>], expected_pools: usize, per_alloc_meta: u64,
) -> Option<u64> {
    if pools.len() != expected_pools {
        return None;
    }
    let mut total = 0u64;
    for (i, pool) in pools.iter().enumerate() {
        let identity = pool.identity()?;
        for other in &pools[..i] {
            if Arc::ptr_eq(identity, other.identity()?) {
                return None;
            }
        }
        let charge = retained_direct(pool.ledger, pool.owner, pool.page_cap,
            pool.ring_max, pool.retiring)?;
        total = total.checked_add(charge.with_meta(per_alloc_meta)?)?;
    }
    Some(total)
}

/// Snapshot between mutations under the sole writer. Heap sizes use Vec
/// capacity. Inline sizes only cover occupied records, not P2 container
/// slack. Abandoned bytes are a subset of total_bytes, never a surcharge.
#[derive(Default, Clone, Copy, Debug, PartialEq, Eq)]
pub struct DirectUsage {
    pub pools: u64,
    pub abandoned_pools: u64,
    pub leases: u64,
    pub page_cap: u64,
    pub held_pages: u64,
    pub staged_pages: u64,
    pub reserved_pages: u64,
    pub free_pages: u64,
    pub quarantined_pages: u64,
    pub ledger_heap: u64,
    pub lease_heap: u64,
    pub ticket_heap: u64,
    pub heap_bytes: u64,
    pub total_bytes: u64,
    pub abandoned_bytes: u64,
}

impl DirectUsage {
    /// Combine disjoint pools only, including those awaiting destruction.
    pub fn checked_add(self, other: Self) -> Option<Self> {
        Some(Self {
            pools: self.pools.checked_add(other.pools)?,
            abandoned_pools: self.abandoned_pools.checked_add(other.abandoned_pools)?,
            leases: self.leases.checked_add(other.leases)?,
            page_cap: self.page_cap.checked_add(other.page_cap)?,
            held_pages: self.held_pages.checked_add(other.held_pages)?,
            staged_pages: self.staged_pages.checked_add(other.staged_pages)?,
            reserved_pages: self.reserved_pages.checked_add(other.reserved_pages)?,
            free_pages: self.free_pages.checked_add(other.free_pages)?,
            quarantined_pages: self.quarantined_pages.checked_add(other.quarantined_pages)?,
            ledger_heap: self.ledger_heap.checked_add(other.ledger_heap)?,
            lease_heap: self.lease_heap.checked_add(other.lease_heap)?,
            ticket_heap: self.ticket_heap.checked_add(other.ticket_heap)?,
            heap_bytes: self.heap_bytes.checked_add(other.heap_bytes)?,
            total_bytes: self.total_bytes.checked_add(other.total_bytes)?,
            abandoned_bytes: self.abandoned_bytes.checked_add(other.abandoned_bytes)?,
        })
    }
}

#[derive(Debug)]
pub struct SlotLedger {
    identity: Arc<PoolIdentity>,
    pool: Option<PoolId>,
    lease_limit: usize,
    leases: usize,
    // Moved ring -> retiring leases retain their heap charge. Only a
    // successful retirement frees a bitmap and removes its charge.
    lease_heap: u64,
    // Distinct physical pages, not the sum of references across leases.
    held_pages: usize,
    slots: Vec<Slot>,
    free: Vec<u32>,
    staged: Vec<u32>,
    job: Option<Ticket>,
    cleanup: Option<Ticket>,
    // Unvisited prefix, followed by private pages whose clear failed.
    // No spare bitmap or GPU ABI change.
    clear_left: usize,
    quarantined: usize,
    // The immediate physical base, even when it names zero fine pages.
    // A fresh ledger or a retired base cannot service a local plan.
    resident: Option<(Key, Ticket)>,
    fork_epoch: Option<u32>,
    failed: bool,
    next_code: u32,
    // Until another release, all earlier starts for that length have
    // already been ruled out. No rescanning a fragmented full pool.
    search: [u32; MAX_RUN + 1],
    remaining: usize,
    cluster: Option<ClusterReservation>,
    cluster_usage: (u32, u32),
}

impl Drop for SlotLedger {
    fn drop(&mut self) {
        // Losing an exclusive Job must not leave a live writer or let a
        // surviving lease pin a new frame without its physical owner.
        // Never clear, recycle, or synthesize completion here. Submitted
        // buffers retain their own immutable resources independently.
        self.identity.lost.store(true, Ordering::Release);
        self.identity.closed.store(true, Ordering::Release);
        if let Some(ticket) = &self.job {
            let _ = ticket.revoke(Revoker::Ledger);
        }
    }
}

/// Exactly one per published physical ring entry, never cloned. Keep this
/// together with its immutable DIR and POOL until retire succeeds.
#[must_use]
#[derive(Debug)]
pub struct SlotLease {
    identity: Arc<PoolIdentity>,
    ticket: Ticket,
    key: Key,
    abi: u32,
    cluster_usage: (u32, u32),
    held: Vec<u64>,
    header: [u32; layout::HEAD_WORDS],
    last_use: u64,
    retired: bool,
}

impl Drop for SlotLease {
    fn drop(&mut self) {
        // Never manufacture a completion when a queued lease is lost.
        if !self.retired {
            self.identity.lost.store(true, Ordering::Release);
        }
    }
}

impl SlotLease {
    pub fn heap_bytes(&self) -> Option<u64> {
        payload::<u64>(self.held.capacity())
    }

    /// Fully written groups and pages, excluding row runs, singles and
    /// inherited pages. A configured policy is not evidence of a hit.
    pub fn cluster_usage(&self) -> (u32, u32) {
        self.cluster_usage
    }

    pub fn ticket(&self) -> &Ticket {
        &self.ticket
    }

    pub fn key(&self) -> Key {
        self.key
    }

    pub fn header(&self) -> &[u32; layout::HEAD_WORDS] {
        &self.header
    }

    pub fn last_use(&self) -> u64 {
        self.last_use
    }

    pub fn revoked(&self) -> bool {
        self.ticket.revoked()
    }

    pub fn can_unpin(&self, ring_last_use: u64, completed: u64) -> bool {
        !self.retired && !self.identity.lost.load(Ordering::Acquire)
            && completed >= self.identity.retired_through.load(Ordering::Acquire)
            && self.ticket.can_unpin(layout::Ticket {
                snapshot: self.key.snapshot, epoch: self.key.epoch,
            }, ring_last_use.max(self.last_use), completed)
    }

    pub fn abi(&self) -> u32 {
        self.abi
    }

    pub fn matches(&self, key: Key, ticket: layout::Ticket) -> bool {
        self.matches_abi(key, ticket, layout::MAGIC)
    }

    pub fn matches_abi(&self, key: Key, ticket: layout::Ticket, abi: u32) -> bool {
        !self.retired && !self.identity.closed.load(Ordering::Acquire)
            && !self.identity.lost.load(Ordering::Acquire) && self.ticket.authorized()
            && layout::abi_agree(&[self.abi, self.header[layout::H_MAGIC], abi]) == Some(abi)
            && key == self.key && key.snapshot != 0 && key.epoch != 0
            && self.ticket.layout_ticket() == ticket
            && ticket.snapshot == key.snapshot && ticket.epoch == key.epoch
            && self.header[layout::H_SNAPSHOT] == key.snapshot
            && self.header[layout::H_EPOCH] == key.epoch
    }

    pub fn pin_for(
        &mut self,
        key: Key,
        ticket: layout::Ticket,
        serial: u64,
    ) -> Result<&[u32; layout::HEAD_WORDS], Error> {
        self.pin_for_abi(key, ticket, serial, layout::MAGIC)
    }

    pub fn pin_for_abi(
        &mut self,
        key: Key,
        ticket: layout::Ticket,
        serial: u64,
        abi: u32,
    ) -> Result<&[u32; layout::HEAD_WORDS], Error> {
        if serial == 0 || !self.matches_abi(key, ticket, abi) || serial <= self.last_use
            || serial <= self.identity.retired_through.load(Ordering::Acquire)
        {
            return Err(Error::Stale);
        }
        self.last_use = serial;
        Ok(&self.header)
    }

    /// Called once for a whole frame, before encoding any pass. The owner
    /// also registers an abandoned submission in the same serial queue.
    pub fn pin(&mut self, serial: u64) -> Result<&[u32; layout::HEAD_WORDS], Error> {
        self.pin_abi(serial, layout::MAGIC)
    }

    pub fn pin_abi(
        &mut self,
        serial: u64,
        abi: u32,
    ) -> Result<&[u32; layout::HEAD_WORDS], Error> {
        self.pin_for_abi(self.key, self.ticket.layout_ticket(), serial, abi)
    }
}

impl SlotLedger {
    pub fn owner(&self) -> DirectOwner {
        DirectOwner(self.identity.clone())
    }

    /// R14 component only. Use this when summing individually visited leases.
    pub fn ledger_heap_bytes(&self) -> Option<u64> {
        ledger_storage(self.slots.capacity(), self.free.capacity(), self.staged.capacity())
    }

    /// R15 retained_bytes consumes this as the entire pool's heap charge.
    /// Includes every ring and retiring bitmap. Do not add them again.
    pub fn heap_bytes(&self) -> Option<u64> {
        Some(self.usage()?.heap_bytes)
    }

    pub fn usage(&self) -> Option<DirectUsage> {
        if self.identity.lost.load(Ordering::Acquire)
            || self.identity.published.load(Ordering::Acquire) != self.leases
            || self.leases > self.lease_limit
        {
            return None;
        }
        let closed = self.abandoned();
        let available = self.free.len().checked_sub(self.remaining)?;
        let accounted = self.held_pages.checked_add(self.staged.len())?
            .checked_add(self.free.len())?.checked_add(self.quarantined)?;
        // A closed pool never requeues a page when its final reader leaves.
        let min_maps = payload::<u64>(self.slots.len().div_ceil(64).checked_mul(self.leases)?)?;
        if accounted > self.slots.len() || (!closed && accounted != self.slots.len())
            || self.lease_heap < min_maps || (self.leases == 0 && self.lease_heap != 0)
        {
            return None;
        }
        let ledger_heap = self.ledger_heap_bytes()?;
        // Count a state once per directory, even when its ticket is
        // also held by Tracker. A detached writer and its cleanup are
        // mutually exclusive. External requests use the admission bound.
        if self.job.is_some() && self.cleanup.is_some() {
            return None;
        }
        let private = usize::from(self.job.is_some() || self.cleanup.is_some());
        let ticket_heap = ticket_storage(self.leases.checked_add(private)?)?;
        let heap_bytes = ledger_heap.checked_add(self.lease_heap)?.checked_add(ticket_heap)?;
        let total_bytes = heap_bytes.checked_add(payload::<SlotLedger>(1)?)?
            .checked_add(payload::<SlotLease>(self.leases)?)?;
        Some(DirectUsage {
            pools: 1,
            abandoned_pools: u64::from(closed),
            leases: u64::try_from(self.leases).ok()?,
            page_cap: u64::from(self.page_cap()),
            held_pages: u64::try_from(self.held_pages).ok()?,
            staged_pages: u64::try_from(self.staged.len()).ok()?,
            reserved_pages: u64::try_from(self.remaining).ok()?,
            free_pages: if closed { 0 } else { u64::try_from(available).ok()? },
            quarantined_pages: u64::try_from(self.quarantined).ok()?,
            ledger_heap,
            lease_heap: self.lease_heap,
            ticket_heap,
            heap_bytes,
            total_bytes,
            abandoned_bytes: if closed { total_bytes } else { 0 },
        })
    }

    /// Limit the lifetime of a single admission to its prepaid lease
    /// count. Failed retirements remain charged and can block a new job.
    pub fn new_bounded(cap: u32, ring_max: usize, retiring_budget: usize) -> Result<Self, Error> {
        let bound = direct_charge(cap, ring_max, retiring_budget).ok_or(Error::InvalidInput)?;
        let mut ledger = Self::new(cap)?;
        ledger.lease_limit = bound.leases - 1;
        Ok(ledger)
    }

    pub fn new(cap: u32) -> Result<Self, Error> {
        if cap >= 1 << 24 {
            return Err(Error::InvalidInput);
        }
        let mut slots = reserved(cap as usize)?;
        slots.resize(cap as usize, Slot::default());
        let mut free = reserved(cap as usize)?;
        let staged = reserved::<u32>(cap as usize)?;
        // The preallocation model is a hard limit on Vec payload, even
        // if an allocator chooses to return more elements than requested.
        if [slots.capacity(), free.capacity(), staged.capacity()] != [cap as usize; 3] {
            return Err(Error::Allocation);
        }
        free.extend((0..cap).rev());
        for (i, &slot) in free.iter().enumerate() {
            slots[slot as usize].owner = i as u32;
        }
        Ok(Self {
            identity: Arc::new(PoolIdentity { cap, ..PoolIdentity::default() }),
            pool: None,
            lease_limit: usize::MAX,
            leases: 0,
            lease_heap: 0,
            held_pages: 0,
            slots,
            free,
            staged,
            job: None,
            cleanup: None,
            clear_left: 0,
            quarantined: 0,
            resident: None,
            fork_epoch: None,
            failed: false,
            next_code: 1,
            search: [0; MAX_RUN + 1],
            remaining: 0,
            cluster: None,
            cluster_usage: (0, 0),
        })
    }

    pub fn page_cap(&self) -> u32 {
        self.slots.len() as u32
    }

    pub fn free_count(&self) -> usize {
        if self.abandoned() || self.identity.lost.load(Ordering::Acquire) {
            return 0;
        }
        // Reserved but not yet emitted slots stay on top of the private
        // stack. They cannot fund a second admission.
        self.free.len() - self.remaining
    }

    pub fn staged_count(&self) -> usize {
        self.staged.len()
    }

    /// The frame owner may cancel while the ledger is checked out.
    /// Once it is returned a revoked writer also needs cleanup, even
    /// when the owner no longer retains a Plan or a pending stage.
    pub fn cleanup_pending(&self) -> bool {
        self.cleanup.is_some() || self.job.as_ref().is_some_and(|ticket| {
            ticket.state.load(Ordering::Acquire) == REVOKED
        })
    }

    /// Counts physical directory leases, including zero-page directories.
    /// Never substitute the staged page count or a GPU completion serial.
    pub fn outstanding_leases(&self) -> usize {
        self.leases
    }

    pub fn abandoned(&self) -> bool {
        self.identity.closed.load(Ordering::Acquire)
    }

    /// Terminal transition under the frame owner after cancelling this
    /// pool's tracker and taking back the exclusive writer. Never use for
    /// a single unsubmitted frame. Outstanding readers retain their pool;
    /// the old ring still owes retire() for every published directory.
    pub fn abandon_pool(&mut self) -> Result<(), Error> {
        if self.abandoned() {
            return Ok(());
        }
        if self.resident.as_ref().is_some_and(|(_, t)| {
            t.state.load(Ordering::Acquire) != REVOKED
        }) {
            return Err(Error::Stale);
        }
        // No mapping is required. The staged stack stays unreachable
        // until the whole allocation dies, including partially emitted runs.
        self.detach_revoked()?;
        self.identity.closed.store(true, Ordering::Release);
        self.cleanup = None;
        self.clear_left = 0;
        self.resident = None;
        self.fork_epoch = None;
        self.failed = true;
        Ok(())
    }

    /// Includes leases for a header with no fine pages. An uncleared
    /// private page can die with its allocation, never on a free list.
    pub fn drained(&self) -> bool {
        self.abandoned() && !self.identity.lost.load(Ordering::Acquire)
            && self.identity.published.load(Ordering::Acquire) == 0
            && self.outstanding_leases() == 0 && self.lease_heap == 0
            && self.held_pages == 0
            && self.job.is_none() && self.resident.is_none() && self.fork_epoch.is_none()
            && self.cleanup.is_none() && self.remaining == 0 && self.cluster.is_none()
    }

    /// Final check for an owner which has stopped issuing bindings.
    /// Include even uncertified ring uses. Keep the physical allocations
    /// until all outer command references have gone as well.
    pub fn drained_after(&self, ring_last_use: u64, completed: u64) -> bool {
        self.drained() && completed >= ring_last_use
            && completed >= self.identity.retired_through.load(Ordering::Acquire)
    }

    fn sink_fits(&self, sink: &dyn layout::PageSink) -> bool {
        let words = sink.sink_words();
        words >= 4 && u32::try_from(words).is_ok()
            && self.slots.len() <= words / layout::PAGE_WORDS
    }

    /// Preflight before P2 gives up a candidate, borrows the workspace or
    /// mutates the fork. A busy ledger does not cancel its current writer.
    pub fn can_begin(&self, plan: &Plan) -> Result<(), Error> {
        if plan.ticket.pool.is_none() || (self.pool.is_some() && self.pool != plan.ticket.pool)
            || plan.direct_pool.as_ref().is_some_and(|p| !Arc::ptr_eq(p, &self.identity))
        {
            return Err(Error::Mismatch);
        }
        if self.identity.lost.load(Ordering::Acquire) || self.leases >= self.lease_limit {
            return Err(Error::Exhausted);
        }
        if self.abandoned() || self.cleanup_pending() || self.job.is_some()
            || self.failed || self.remaining != 0 || self.cluster.is_some() || !self.staged.is_empty()
            || !plan.ticket.permitted() || plan.ticket.state.load(Ordering::Acquire) != BUILDING
        {
            return Err(Error::Stale);
        }
        if plan.next.deps.is_some_and(|d| !d.direct)
            || (!plan.all() && (self.resident.is_none()
                || self.resident.as_ref().map(|(key, _)| *key) != plan.base_key()))
            || (!plan.all() && !plan.local.as_ref().is_some_and(|gate|
                gate.binding.get().map_or(true, |&(_, direct)| direct)
                    && gate.window.load(Ordering::Acquire) == 0))
        {
            return Err(Error::Mismatch);
        }
        Ok(())
    }

    pub fn begin(&mut self, plan: &Plan) -> Result<(), Error> {
        self.can_begin(plan)?;
        if !plan.all() && !plan.local.as_ref().is_some_and(|gate|
            gate.binding.get().is_some_and(|&(_, direct)| direct))
        {
            return Err(Error::Mismatch);
        }
        // Even a second ledger with identical capacity and page stamps
        // cannot open another staging job on the same ticket.
        plan.ticket.state.compare_exchange(
            BUILDING, STAGING, Ordering::AcqRel, Ordering::Acquire,
        ).map_err(|_| Error::Stale)?;
        self.pool = plan.ticket.pool;
        self.job = Some(plan.ticket.clone());
        self.cluster_usage = (0, 0);
        self.fork_epoch = plan.base_key().filter(|_| !plan.all()).map(|key| key.epoch);
        self.failed = false;
        Ok(())
    }

    fn owns(&self, plan: &Plan) -> bool {
        self.pool == plan.ticket.pool
            && plan.direct_pool.as_ref().map_or(true, |p| Arc::ptr_eq(p, &self.identity))
            && self.job.as_ref().is_some_and(|t| t.same(plan.ticket()))
    }

    /// S3 strip entry, including strips with no admitted fine page.
    /// No reservation, no poisoned state, no change to an existing run.
    pub fn check_writer(&self, plan: &Plan) -> Result<(), Error> {
        if !self.owns(plan) || !plan.ticket.live()
            || plan.ticket.state.load(Ordering::Acquire) != STAGING
            || self.abandoned() || self.identity.lost.load(Ordering::Acquire)
            || self.cleanup_pending()
        {
            return Err(Error::Stale);
        }
        if self.failed || self.remaining != 0 || self.cluster.is_some() {
            return Err(Error::InvalidInput);
        }
        Ok(())
    }

    /// S3 has already frozen admission in ordinary row order. Only the
    /// physical slots of that admitted subset may change. A sparse cluster
    /// is passed as ordered global coarse indices, without placeholders.
    pub fn reserve_cluster(&mut self, plan: &Plan, cis: &[u32]) -> Result<bool, Error> {
        if cis.is_empty() {
            self.check_writer(plan)?;
            return Ok(false);
        }
        if !self.owns(plan) || !plan.ticket.live() || self.abandoned()
            || self.identity.lost.load(Ordering::Acquire) || self.cleanup_pending()
        {
            return Err(Error::Stale);
        }
        if self.failed || self.remaining != 0 || self.cluster.is_some() || cis.len() > 4 {
            self.failed = true;
            return Err(Error::InvalidInput);
        }
        if !plan.all() || cis.len() < 2 {
            return Ok(false);
        }
        if !plan.allows_cluster() {
            self.failed = true;
            return Err(Error::Mismatch);
        }
        self.failed = true;
        let [cw, ch] = plan.next.view.grid.map(|n| n / PAGE_SIDE);
        let mut want = 0u8;
        for &ci in cis {
            if ci > layout::PAGE_MASK || ci >= plan.cells() {
                return Err(Error::InvalidInput);
            }
            want |= 1 << layout::cluster_index(ci % cw, ci / cw);
        }
        // Reconstruct the compact list in the first member's cluster.
        // Count rejects duplicates and phantom edge members. Equality
        // also rejects any crossed cluster or noncanonical write order.
        let (cells, n) = layout::cluster_cis(cis[0] % cw, cis[0] / cw, cw, ch, want);
        let run = layout::cluster_run(want);
        if n != cis.len() || run.count as usize != n || &cells[..n] != cis {
            return Err(Error::Mismatch);
        }
        let mut reservation = ClusterReservation {
            cells,
            count: cis.len(),
            first: 0,
            swapped_from: [u32::MAX; 4],
            prior_search: self.search[cis.len()],
        };
        self.failed = false;
        if !self.reserve_physical(plan, cis.len(), Some(&mut reservation))? {
            return Ok(false);
        }
        reservation.first = *self.free.last().ok_or(Error::Mismatch)?;
        self.cluster = Some(reservation);
        for (i, &ci) in cis.iter().enumerate() {
            let member = layout::cluster_index(ci % cw, ci / cw);
            let slot = layout::cluster_slot(&run, reservation.first, self.page_cap(), member);
            if slot != Some(self.free[self.free.len() - 1 - i]) {
                self.failed = true;
                return Err(Error::Mismatch);
            }
        }
        if !plan.ticket.live() {
            return Err(Error::Stale);
        }
        Ok(true)
    }

    /// Withdraw an unstarted cluster without disturbing subsequent single
    /// page allocation. Never erase a completed prefix or a new job.
    pub fn release_cluster(&mut self, plan: &Plan) -> Result<(), Error> {
        if !self.owns(plan) || !plan.ticket.live() {
            return Err(Error::Stale);
        }
        let group = self.cluster.ok_or(Error::InvalidInput)?;
        if self.failed || self.remaining != group.count {
            self.failed = true;
            return Err(Error::Mismatch);
        }
        self.restore_unwritten(group);
        Ok(())
    }

    fn restore_unwritten(&mut self, group: ClusterReservation) {
        for i in (0..group.count).rev() {
            let from = group.swapped_from[i];
            if from != u32::MAX {
                self.swap_free(from as usize, self.free.len() - 1 - i);
            }
        }
        self.search[group.count] = group.prior_search;
        self.remaining = 0;
        self.cluster = None;
    }

    fn swap_free(&mut self, a: usize, b: usize) {
        self.free.swap(a, b);
        self.slots[self.free[a] as usize].owner = a as u32;
        self.slots[self.free[b] as usize].owner = b as u32;
    }

    /// One writer holds this ledger until end(). Arrange the next 'count'
    /// pops in ascending physical order. No DIR can name a FREE slot. A miss
    /// changes neither free order nor page data, so single writes can follow.
    pub fn reserve_run(&mut self, plan: &Plan, count: usize) -> Result<bool, Error> {
        self.reserve_physical(plan, count, None)
    }

    fn reserve_physical(
        &mut self,
        plan: &Plan,
        count: usize,
        mut cluster: Option<&mut ClusterReservation>,
    ) -> Result<bool, Error> {
        if !self.owns(plan) || !plan.ticket.live() {
            return Err(Error::Stale);
        }
        if self.failed || self.remaining != 0 || !(1..=MAX_RUN).contains(&count) {
            self.failed = true;
            return Err(Error::InvalidInput);
        }
        if self.free.len() < count
            || (count > 1 && (!plan.all()
                || (cluster.is_none() && plan.next.deps.is_some_and(|d| !d.runs))))
        {
            return Ok(false);
        }
        if self.next_code > layout::CODE_LIMIT - count as u32 {
            self.failed = true;
            return Err(Error::Exhausted);
        }
        let top = self.free.len() - 1;
        let first = self.free[top];
        // Fresh pool: no search and no stack shuffling.
        if (1..count).all(|i| self.free[top - i] == first + i as u32) {
            self.remaining = count;
            return Ok(true);
        }
        let mut len = 0;
        let mut start = None;
        for i in self.search[count] as usize..self.slots.len() {
            if i & 1023 == 0 && !plan.ticket.live() {
                return Err(Error::Stale);
            }
            let s = self.slots[i];
            len = if s.code == 0 && s.refs == 0 { len + 1 } else { 0 };
            if len == count {
                start = Some(i + 1 - count);
                break;
            }
        }
        let Some(start) = start else {
            self.search[count] = self.page_cap();
            return Ok(false);
        };
        if !plan.ticket.live() {
            return Err(Error::Stale);
        }
        for i in 0..count {
            let index = start + i;
            let from = self.slots[index].owner as usize;
            let to = top - i;
            if from > to || self.free[from] as usize != index {
                self.failed = true;
                return Err(Error::Mismatch);
            }
            if let Some(group) = cluster.as_deref_mut() {
                group.swapped_from[i] = from as u32;
            }
            self.swap_free(from, to);
        }
        self.search[count] = (start + count) as u32;
        self.remaining = count;
        Ok(true)
    }

    fn return_slot(&mut self, index: u32) {
        self.slots[index as usize] = Slot {
            owner: self.free.len() as u32,
            ..Slot::default()
        };
        self.free.push(index);
    }

    fn batch(
        &mut self,
        plan: &Plan,
        pages: &[PageInput<'_>],
        out: &mut [(u32, u32)],
        mut write: impl FnMut(&mut Self, &PageInput<'_>) -> Result<Option<(u32, u32)>, Error>,
    ) -> Result<bool, Error> {
        if !self.owns(plan) || !plan.ticket.live() {
            return Err(Error::Stale);
        }
        if pages.len() != out.len() || pages.len() > MAX_RUN
            || pages.iter().enumerate().any(|(i, p)| {
                !plan.contains_page(p.ci) || p.valid == 0
                    || pages[..i].iter().any(|other| other.ci == p.ci)
            })
        {
            self.failed = true;
            return Err(Error::InvalidInput);
        }
        if !self.reserve_run(plan, pages.len())? {
            return Ok(false);
        }
        // Only publish page/code pairs to the caller after the entire run
        // succeeds. On partial failure every touched slot stays in staged.
        let mut pairs = [(0u32, 0u32); MAX_RUN];
        for (i, page) in pages.iter().enumerate() {
            let Some(pair) = write(self, page)? else {
                self.failed = true;
                return Err(Error::Mismatch);
            };
            if i > 0 && pair.0 != pairs[i - 1].0 + 1 {
                self.failed = true;
                return Err(Error::Mismatch);
            }
            pairs[i] = pair;
        }
        if !plan.ticket.live() {
            return Err(Error::Stale);
        }
        out.copy_from_slice(&pairs[..pages.len()]);
        Ok(true)
    }

    pub fn write_run<'a>(
        &mut self,
        plan: &Plan,
        pages: &[PageInput<'_>],
        out: &mut [(u32, u32)],
        mut destination: impl FnMut(u32) -> Option<&'a mut [u32]>,
    ) -> Result<bool, Error> {
        self.batch(plan, pages, out, |ledger, p| {
            ledger.write(plan, p.ci, p.valid, p.hi, p.lo, &mut destination)
        })
    }

    pub fn write_run_to(
        &mut self,
        plan: &Plan,
        pages: &[PageInput<'_>],
        out: &mut [(u32, u32)],
        sink: &mut dyn layout::PageSink,
    ) -> Result<bool, Error> {
        self.batch(plan, pages, out, |ledger, p| {
            ledger.write_to(plan, p.ci, p.valid, p.hi, p.lo, sink)
        })
    }

    /// P2 supplies only the exclusive, zero-based FREE slot, never an alias
    /// to the entire shared allocation. The result is (one-based page, code)
    /// for S3. None means budget drop: no page, no AUX/NEAR on that entry.
    /// On Err, discard the private job before trying a fallback.
    pub fn write<'a>(
        &mut self,
        plan: &Plan,
        ci: u32,
        valid: u64,
        hi: &[f32; layout::PAGE_CELLS],
        lo: &[f32; layout::PAGE_CELLS],
        destination: impl FnOnce(u32) -> Option<&'a mut [u32]>,
    ) -> Result<Option<(u32, u32)>, Error> {
        self.write_with(plan, ci, valid, hi, lo, |slot, code| {
            let Some(words) = destination(slot) else {
                return false;
            };
            if words.len() != layout::PAGE_WORDS {
                return false;
            }
            // The caller already selected the real slot. Offset zero in
            // this single-page sink is that slot's stamp, not POOL[0].
            let mut sink = layout::SliceSink { words };
            layout::write_page_to(&mut sink, 1, 0, code, ci, valid, hi, lo)
        })
    }

    /// Direct S3 callback with P1 owning the word offsets and write order.
    pub fn write_to(
        &mut self,
        plan: &Plan,
        ci: u32,
        valid: u64,
        hi: &[f32; layout::PAGE_CELLS],
        lo: &[f32; layout::PAGE_CELLS],
        sink: &mut dyn layout::PageSink,
    ) -> Result<Option<(u32, u32)>, Error> {
        if !self.owns(plan) || !plan.ticket.live() {
            return Err(Error::Stale);
        }
        if !self.sink_fits(sink) {
            self.failed = true;
            return Err(Error::Allocation);
        }
        let cap = self.page_cap();
        self.write_with(plan, ci, valid, hi, lo, |slot, code| {
            layout::write_page_to(sink, cap, slot, code, ci, valid, hi, lo)
        })
    }

    /// Adapter for S3 index_strip_direct and a fallible P1 page sink.
    /// The sink receives exactly one zero-based index and its fresh stamp.
    /// Reserve BEFORE invoking the sink: a failed callback may already have
    /// modified a prefix. That slot stays private until explicitly cleared.
    pub fn write_with(
        &mut self,
        plan: &Plan,
        ci: u32,
        valid: u64,
        hi: &[f32; layout::PAGE_CELLS],
        lo: &[f32; layout::PAGE_CELLS],
        emit: impl FnOnce(u32, u32) -> bool,
    ) -> Result<Option<(u32, u32)>, Error> {
        if !self.owns(plan) || !plan.ticket.live() {
            return Err(Error::Stale);
        }
        if self.failed {
            return Err(Error::Mismatch);
        }
        self.failed = true;
        if ci >= plan.cells() || ci > layout::PAGE_MASK || valid == 0 {
            return Err(Error::InvalidInput);
        }
        // Local::submit proved this entire run against the frozen IDs.
        // No write to a later run or a post-finish page is permitted.
        if !plan.all() && !plan.local.as_ref().is_some_and(|gate| gate.writing(ci)) {
            return Err(Error::Mismatch);
        }
        for k in 0..layout::PAGE_CELLS {
            if valid & (1u64 << k) == 0 {
                continue;
            }
            let (a, b) = (hi[k], lo[k]);
            let no_lower = b.to_bits() == layout::EMPTY[1].to_bits();
            let empty = a.to_bits() == layout::EMPTY[0].to_bits() && no_lower;
            if !empty && (!light07::depth_ok(a) || light07::zero_pair(a, b)
                || !(no_lower || (light07::depth_ok(b) && b <= a)))
            {
                return Err(Error::InvalidInput);
            }
        }
        let Some(&index) = self.free.last() else {
            if self.remaining != 0 {
                return Err(Error::Mismatch);
            }
            self.failed = false;
            return Ok(None);
        };
        let slot = self.slots[index as usize];
        if let Some(group) = &self.cluster {
            let offset = group.count - self.remaining;
            if group.cells.get(offset) != Some(&ci) || index != group.first + offset as u32 {
                return Err(Error::Mismatch);
            }
        }
        if slot.code != 0 || slot.refs != 0 || slot.owner as usize != self.free.len() - 1 {
            return Err(Error::Mismatch);
        }
        if self.next_code >= layout::CODE_LIMIT {
            return Err(Error::Exhausted);
        }
        // The staging log was reserved up front. With a FREE slot left,
        // staging cannot exceed capacity, including partial write failures.
        let code = self.next_code;
        self.next_code += 1;
        let _ = self.free.pop();
        self.remaining = self.remaining.saturating_sub(1);
        let owner = if plan.abi() == layout::MAGIC_ROWS && valid == u64::MAX {
            ci | (u32::from(layout::empty_rows(valid, hi)) << 24)
        } else {
            ci
        };
        self.slots[index as usize] = Slot { code, owner, refs: 0, last_epoch: 0 };
        self.staged.push(index);
        if !emit(index, code) {
            return Err(Error::Allocation);
        }
        if !plan.ticket.live() {
            return Err(Error::Stale);
        }
        if self.remaining == 0 {
            if let Some(group) = self.cluster.take() {
                // Bounded by the physical cap (< 2^24). No slot is returned
                // to the free list while it belongs to this candidate.
                self.cluster_usage.0 += 1;
                self.cluster_usage.1 += group.count as u32;
            }
        }
        self.failed = false;
        Ok(Some((index + 1, code)))
    }

    /// Called by the owner on cancellation, upload failure or replacement.
    /// Clear only the first word of each private page before returning it.
    /// A late callback cannot roll back a different job or a live page.
    pub fn discard(&mut self, plan: &Plan, clear_code: impl FnMut(u32) -> bool) -> Result<(), Error> {
        self.discard_checked(plan, clear_code)
    }

    pub fn discard_to(
        &mut self,
        plan: &Plan,
        sink: &mut dyn layout::PageSink,
    ) -> Result<(), Error> {
        let cap = self.page_cap();
        self.discard_checked(plan, |slot| layout::clear_private(sink, cap, &[slot]) == 0)
    }

    /// A failed clear transfers ownership to cleanup, never back to the
    /// writer. Only the matching plan can resume via this entry point.
    pub fn discard_checked(
        &mut self,
        plan: &Plan,
        clear_code: impl FnMut(u32) -> bool,
    ) -> Result<(), Error> {
        if let Some(ticket) = &self.cleanup {
            if !ticket.same(plan.ticket()) {
                return Err(Error::Stale);
            }
            return self.retry_cleanup(clear_code);
        }
        if !self.owns(plan) {
            return Err(Error::Stale);
        }
        // Local::drop or tracker.abort may already have revoked the ticket.
        plan.ticket.revoke(Revoker::Ledger)?;
        self.retry_cleanup(clear_code)
    }

    /// Detach at most once, only with the ledger back in the owner's
    /// hands. A late flush cannot steal a live job. A revoked local fork
    /// no longer reads the base, even if its private mapping is lost.
    fn detach_revoked(&mut self) -> Result<(), Error> {
        let Some(ticket) = &self.job else {
            if self.remaining != 0 || self.cluster.is_some()
                || (self.cleanup.is_none() && !self.staged.is_empty())
                || self.cleanup.as_ref().is_some_and(|t| {
                    t.state.load(Ordering::Acquire) != REVOKED
                })
            {
                return Err(Error::Mismatch);
            }
            return Ok(());
        };
        if ticket.state.load(Ordering::Acquire) != REVOKED {
            return Err(Error::Stale);
        }
        if self.cleanup.is_some() {
            return Err(Error::Mismatch);
        }
        self.cleanup = self.job.take();
        self.clear_left = self.staged.len();
        self.failed = true;
        self.fork_epoch = None;
        if let Some(group) = self.cluster.filter(|r| r.count == self.remaining) {
            self.restore_unwritten(group);
        }
        self.remaining = 0;
        self.cluster = None;
        self.cluster_usage = (0, 0);
        self.search.fill(0);
        Ok(())
    }

    /// Owner-only alternative when the plan has already been released.
    /// Clear all healthy private pages even across a short mapping.
    /// No later retry revisits a successfully returned slot.
    pub fn retry_cleanup(
        &mut self,
        clear_code: impl FnMut(u32) -> bool,
    ) -> Result<(), Error> {
        self.retry_cleanup_chunk(usize::MAX, clear_code).map(|_| ())
    }

    /// A caller may yield between chunks. Ok(false) keeps this entire
    /// writer closed to admission. Never use a different ticket to resume.
    pub fn retry_cleanup_chunk(
        &mut self,
        mut remaining: usize,
        mut clear_code: impl FnMut(u32) -> bool,
    ) -> Result<bool, Error> {
        if remaining == 0 {
            return Err(Error::InvalidInput);
        }
        if self.abandoned() || self.identity.lost.load(Ordering::Acquire) {
            return Err(Error::Stale);
        }
        self.detach_revoked()?;
        if self.cleanup.is_none() {
            return Ok(true);
        }
        if self.clear_left == 0 {
            self.clear_left = self.staged.len();
        }
        while self.clear_left != 0 {
            if remaining == 0 {
                return Ok(false);
            }
            let at = self.clear_left - 1;
            let index = *self.staged.get(at).ok_or(Error::Mismatch)?;
            let slot = self.slots.get(index as usize).ok_or(Error::Mismatch)?;
            if slot.refs != 0 || slot.last_epoch != 0 || slot.code == 0
                || slot.code >= layout::CODE_LIMIT
            {
                return Err(Error::Mismatch);
            }
            if clear_code(index) {
                // A moved tail entry already failed in this pass. It
                // remains in the suffix and is not called a second time.
                self.staged.swap_remove(at);
                self.return_slot(index);
            }
            self.clear_left = at;
            remaining -= 1;
        }
        if let Some((at, _)) = self.staged.iter().enumerate().max_by_key(|(_, s)| **s) {
            // P2 can only classify a permanently unreachable physical
            // suffix. Do not hide it behind a lower, transient failure.
            let last = self.staged.len() - 1;
            self.staged.swap(at, last);
            return Err(Error::Allocation);
        }
        self.cleanup = None;
        self.failed = false;
        Ok(true)
    }

    /// A short mapping by itself is retryable. Only the physical owner
    /// may classify the exact failed private page as unusable for life.
    pub fn blocked_private(&self) -> Option<(&Ticket, u32)> {
        let ticket = self.cleanup.as_ref()?;
        if self.clear_left != 0 || self.pool != ticket.pool || !ticket.revoked()
            || self.abandoned() || self.identity.lost.load(Ordering::Acquire)
        {
            return None;
        }
        Some((ticket, *self.staged.last()?))
    }

    pub fn quarantine_private(&mut self, ticket: &Ticket, index: u32) -> Result<(), Error> {
        if self.abandoned() || self.identity.lost.load(Ordering::Acquire)
            || self.pool != ticket.pool
            || self.job.is_some() || self.remaining != 0 || self.cluster.is_some()
            || !ticket.revoked() || !self.cleanup.as_ref().is_some_and(|t| t.same(ticket))
            || self.clear_left != 0 || self.staged.last() != Some(&index)
            || self.quarantined >= self.slots.len()
        {
            return Err(Error::Stale);
        }
        let slot = self.slots.get_mut(index as usize).ok_or(Error::Mismatch)?;
        if slot.refs != 0 || slot.last_epoch != 0 || slot.code == 0
            || slot.code >= layout::CODE_LIMIT
        {
            return Err(Error::Mismatch);
        }
        slot.code = layout::CODE_LIMIT;
        self.quarantined += 1;
        let _ = self.staged.pop();
        // Keep the cleanup ticket until the owner's next retry acknowledges
        // the final chunk, even when this was the last private page.
        Ok(())
    }

    fn validated_lease(&self, plan: &Plan, dir: &DirBuf) -> Result<SlotLease, Error> {
        if self.leases >= self.lease_limit || self.identity.lost.load(Ordering::Acquire) {
            return Err(Error::Exhausted);
        }
        if self.failed || self.remaining != 0 || self.cluster.is_some()
            || self.held_pages.checked_add(self.staged.len()).map_or(true, |n| n > self.slots.len())
            || self.page_cap() != dir.words[layout::H_PAGE_CAP]
        {
            return Err(Error::Mismatch);
        }
        let mut fresh = 0usize;
        let mut named = 0usize;
        let held = plan.checked_pages(dir, true, |ci, index, code| {
            let slot = self.slots[index];
            named += 1;
            if slot.owner & layout::PAGE_MASK != ci || code == 0
                || slot.code >= layout::CODE_LIMIT || slot.code != code
                || slot.refs == u32::MAX || slot.refs as usize > self.leases
                || (plan.abi() == layout::MAGIC_ROWS
                    && dir.rows(ci as usize) & !((slot.owner >> 24) as u8) != 0)
            {
                return Err(Error::Mismatch);
            }
            if slot.refs == 0 {
                if slot.last_epoch != 0 || !plan.contains_page(ci) {
                    return Err(Error::Mismatch);
                }
                fresh += 1;
            } else if plan.contains_page(ci)
                || plan.base_key().map(|key| key.epoch) != Some(slot.last_epoch)
                || (plan.abi() == layout::MAGIC_ROWS
                    && dir.rows(ci as usize) != (slot.owner >> 24) as u8)
            {
                return Err(Error::Mismatch);
            }
            Ok(())
        })?;
        // P1 and checked_pages reject duplicates. A stray STAGING page cannot
        // disappear silently on a partial upload or a changed slot budget.
        if held.capacity() != self.slots.len().div_ceil(64) {
            return Err(Error::Allocation);
        }
        if fresh != self.staged.len() || named != dir.words[layout::H_PAGES_USED] as usize {
            return Err(Error::Mismatch);
        }
        if !plan.all() {
            // Also reject silently dropping a clean page, which would
            // otherwise need no write callback at all. A prior generation
            // may still be in flight, so inspect only the immediate base.
            let base = self.fork_epoch.ok_or(Error::Mismatch)?;
            for (index, slot) in self.slots.iter().enumerate() {
                if slot.refs == 0 || slot.last_epoch != base {
                    continue;
                }
                let ci = slot.owner & layout::PAGE_MASK;
                if ci >= plan.cells() || (!plan.contains_page(ci)
                    && held[index / 64] & (1u64 << (index % 64)) == 0)
                {
                    return Err(Error::Mismatch);
                }
            }
        }
        let mut header = [0; layout::HEAD_WORDS];
        header.copy_from_slice(&dir.words[..layout::HEAD_WORDS]);
        Ok(SlotLease {
            identity: self.identity.clone(),
            ticket: plan.ticket.clone(),
            key: plan.key(),
            abi: plan.abi(),
            cluster_usage: self.cluster_usage,
            held,
            header,
            last_use: 0,
            // Unregistered until all fallible charge checks have passed.
            retired: true,
        })
    }

    /// After the private DIR upload, under P2's exclusive activation lock.
    /// Success requires an infallible ring flip before unlocking. On error
    /// only this job's writes are discarded and its S6 ticket is aborted.
    pub fn publish(
        &mut self,
        tracker: &mut Tracker,
        plan: &Plan,
        frame: &Frame,
        dir: &DirBuf,
        logical_pool_words: usize,
        clear_code: impl FnMut(u32) -> bool,
    ) -> Result<SlotLease, Error> {
        self.publish_checked(tracker, plan, frame, dir, logical_pool_words, clear_code)
    }

    /// P2 has already reserved a DIR ring entry and confirmed its size.
    /// The POOL may be padded; only its logical length is passed to P1.
    pub fn publish_to(
        &mut self,
        tracker: &mut Tracker,
        plan: &Plan,
        frame: &Frame,
        dir: &DirBuf,
        sink: &mut dyn layout::PageSink,
    ) -> Result<SlotLease, Error> {
        if self.pool != tracker.pool || !self.owns(plan) {
            return Err(Error::Stale);
        }
        if !self.sink_fits(sink) {
            let _ = tracker.abort(plan.ticket());
            self.discard_to(plan, sink)?;
            return Err(Error::Allocation);
        }
        let cap = self.page_cap();
        let words = cap as usize * layout::PAGE_WORDS;
        self.publish_checked(tracker, plan, frame, dir, words, |slot| {
            layout::clear_private(sink, cap, &[slot]) == 0
        })
    }

    pub fn publish_checked(
        &mut self,
        tracker: &mut Tracker,
        plan: &Plan,
        frame: &Frame,
        dir: &DirBuf,
        logical_pool_words: usize,
        clear_code: impl FnMut(u32) -> bool,
    ) -> Result<SlotLease, Error> {
        if self.pool != tracker.pool || !self.owns(plan)
            || tracker.direct_owner.as_ref().is_some_and(|o| !o.matches(self))
        {
            return Err(Error::Stale);
        }
        // Run P1's complete directory validation once. The callback can
        // refuse until the lease and all ownership checks are complete.
        let mut result = Err(Error::Mismatch);
        let published = tracker.commit(plan, frame, dir, logical_pool_words, true, || {
            let mut lease = match self.validated_lease(plan, dir) {
                Ok(lease) => lease,
                Err(error) => {
                    result = Err(error);
                    return false;
                }
            };
            let Some(next_heap) = lease.heap_bytes().and_then(|n| self.lease_heap.checked_add(n))
            else {
                result = Err(Error::Exhausted);
                return false;
            };
            // Last fallible point before committing the first physical ref.
            if !lease.ticket.permitted() || self.identity.lost.load(Ordering::Acquire) {
                result = Err(Error::Stale);
                return false;
            }
            for i in held_indices(&lease.held) {
                let slot = &mut self.slots[i];
                // Limit subsequent forks to the bits actually published.
                // A dropped bit cannot reappear without a new physical page.
                // Only private CPU ownership metadata changes here.
                if slot.refs == 0 && lease.abi == layout::MAGIC_ROWS {
                    let ci = slot.owner & layout::PAGE_MASK;
                    slot.owner = ci | (u32::from(dir.rows(ci as usize)) << 24);
                }
                slot.refs += 1;
                slot.last_epoch = lease.key.epoch;
            }
            // validated_lease matched every fresh slot exactly once.
            // An inherited page already contributed on its first publish.
            self.held_pages += self.staged.len();
            self.staged.clear();
            self.job = None;
            self.fork_epoch = None;
            self.leases += 1;
            self.lease_heap = next_heap;
            lease.retired = false;
            self.identity.published.store(self.leases, Ordering::Release);
            self.resident = Some((lease.key, lease.ticket.clone()));
            result = Ok(lease);
            true
        });
        if let Err(error) = published {
            // A newer worker may already be current. abort checks Arc
            // identity before revoking anything. Never undo a live flip.
            let _ = tracker.abort(plan.ticket());
            self.discard_checked(plan, clear_code)?;
            return Err(result.err().filter(|e| *e != Error::Mismatch).unwrap_or(error));
        }
        tracker.direct_owner = Some(self.owner());
        result
    }

    /// Only the queue owner can certify a contiguous watermark. Unsent
    /// blocks the prefix until explicitly discarded by that owner or
    /// submitted and finished. A submitted buffer must reach a terminal
    /// state. Later Done entries prove nothing about an earlier hole.
    pub fn retire(&mut self, lease: &mut SlotLease, completed: u64) -> Result<(), Error> {
        self.retire_after(lease, 0, completed)
    }

    /// Use when handing an unpinned ring entry to the retirement queue.
    /// The physical binding can outlive its last certified sample. Keep
    /// the stronger floor across retries, even if the ring is later gone.
    /// A NoCommit serial only clears through the owner's contiguous queue;
    /// neither revocation nor abandonment rewinds the last submitted use.
    pub fn retire_after(
        &mut self,
        lease: &mut SlotLease,
        ring_last_use: u64,
        completed: u64,
    ) -> Result<(), Error> {
        if self.pool != lease.ticket.pool || self.identity.published.load(Ordering::Acquire) != self.leases
            || !Arc::ptr_eq(&self.identity, &lease.identity) || lease.retired
            || lease.ticket.stamp.snapshot != lease.key.snapshot
            || lease.ticket.stamp.epoch != lease.key.epoch
            || lease.header[layout::H_SNAPSHOT] != lease.key.snapshot
            || lease.header[layout::H_EPOCH] != lease.key.epoch
        {
            return Err(Error::Stale);
        }
        lease.last_use = lease.last_use.max(ring_last_use);
        if !lease.can_unpin(ring_last_use, completed) || self.remaining != 0
            || self.fork_epoch == Some(lease.key.epoch)
        {
            return Err(Error::Stale);
        }
        // No reference or lease count changes on a refused retirement.
        let mut final_refs = 0usize;
        let mut named = 0usize;
        for i in held_indices(&lease.held) {
            let slot = self.slots.get(i).ok_or(Error::Mismatch)?;
            if slot.code == 0 || slot.code >= layout::CODE_LIMIT
                || slot.refs == 0 || slot.refs as usize > self.leases
                || slot.last_epoch < lease.key.epoch
            {
                return Err(Error::Mismatch);
            }
            named += 1;
            if slot.refs == 1 {
                final_refs += 1;
            }
        }
        if self.leases == 0 || named != lease.header[layout::H_PAGES_USED] as usize
            || named > self.held_pages || (self.leases == 1 && final_refs != self.held_pages)
        {
            return Err(Error::Mismatch);
        }
        let next_heap = lease.heap_bytes().and_then(|n| self.lease_heap.checked_sub(n))
            .ok_or(Error::Mismatch)?;
        if self.leases == 1 && next_heap != 0 {
            return Err(Error::Mismatch);
        }
        let reuse = !self.abandoned();
        if reuse && final_refs != 0 {
            self.search.fill(0);
        }
        for i in held_indices(&lease.held) {
            let slot = &mut self.slots[i];
            slot.refs -= 1;
            if slot.refs == 0 && reuse {
                self.return_slot(i as u32);
            }
        }
        if self.resident.as_ref().is_some_and(|(_, t)| t.same(&lease.ticket)) {
            self.resident = None;
        }
        self.held_pages -= final_refs;
        self.leases -= 1;
        lease.held = Vec::new();
        self.lease_heap = next_heap;
        lease.retired = true;
        self.identity.published.store(self.leases, Ordering::Release);
        // A revoked directory that never escaped may be released at (0,0).
        // There is no frame zero and it cannot advance a queue watermark.
        if completed != 0 {
            self.identity.retired_through.store(completed, Ordering::Release);
        }
        Ok(())
    }
}
