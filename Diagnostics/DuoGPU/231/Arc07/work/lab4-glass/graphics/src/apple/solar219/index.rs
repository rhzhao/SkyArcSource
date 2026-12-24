//! R02 / 07 / R12 / S3. Worker strips and a single writer into an unpublished DIR.
//! R28 requires the caller's worker for every metered dusk page raster.
//! P2 owns the job and leases. Direct jobs use S6's ledger as their only slot list.
//! No GPU reads, publication, release, or independently generated epoch here.
//! Both frozen hosts initialise via Scope::All, regardless of the backend.
//! Exact requires a stable inventory and a separate S6 local grant.
//! Its single claim map moves into S6 through the ExactSeal contract.
use super::layout::{
    self, Coarse, DirBuf, Dirty, Fault, Policy, PoolBuf, Rect, State, Ticket, View,
    AUX_COVER, AUX_EMPTY, AUX_SOLO, AUX_WORDS, COARSE_AXIS_MAX, EMPTY, FLAG_LOWER, FLAG_UPPER,
    HEAD_WORDS, H_SUPER_BASE, PAGE_CELLS, PAGE_SIDE, PAGE_WORDS, P_CELLS, P_CODE,
    P_OWNER, P_VALID, SUPER_WORDS, UNKNOWN, V,
};
use super::light07::{day_of, fin, view_ok, zero_pair, PAD};
use super::lower::{self, Lower};
use super::upper::{self, ProjectedFace, Upper, MAX_VISITS};

// Assembly option. A change of policy requires a new full direction build.
pub const SCORE_CAP: bool = false;

/// One horizontal run or the admitted corners of a single 2x2 tile.
pub const RUN_MAX: usize = 4;

fn payload<T>(count: usize) -> Result<u64, Fault> {
    let size = std::mem::size_of::<T>();
    if size == 0 {
        return Err(Fault::Size);
    }
    count.checked_mul(size).filter(|&n| n <= isize::MAX as usize)
        .and_then(|n| u64::try_from(n).ok()).ok_or(Fault::Size)
}

/// Actual backing bytes [planes, gathered points] of this loan. Sample
/// with all columns present, including idle ones, before checkout/retire
/// and after join. A snapshot cannot replace growth records in between.
/// Keep CSR, outer descriptors, fixed worker costs and writer separate.
pub fn worker_payload_bytes(
    planes: &[(Vec<f32>, Vec<f32>, Vec<f32>)], gather: &[Vec<V>],
) -> Result<[u64; 2], Fault> {
    let mut plane_bytes = 0u64;
    let mut point_bytes = 0u64;
    for (hi, lo, floor) in planes {
        for col in [hi, lo, floor] {
            plane_bytes = plane_bytes.checked_add(payload::<f32>(col.capacity())?)
                .ok_or(Fault::Size)?;
        }
    }
    for points in gather {
        point_bytes = point_bytes.checked_add(payload::<V>(points.capacity())?)
            .ok_or(Fault::Size)?;
    }
    Ok([plane_bytes, point_bytes])
}

/// For one exclusive, disposable column. The caller owns the per-column
/// high-water across strips, including error exits, and must have reserved
/// the sum of concurrently live columns. Never use on live data or a CSR.
/// Count gathers from the same frozen source and reject a changed count.
pub fn prepare_worker_column<T>(
    column: &mut Vec<T>, need: usize, limit: u64, peak: &mut u64,
) -> Result<(), Fault> {
    *peak = (*peak).max(payload::<T>(column.capacity())?);
    if *peak == u64::MAX || *peak > limit || payload::<T>(need)? > limit {
        return Err(Fault::Budget);
    }
    column.clear();
    if need > column.capacity() {
        // Drop before reserve. Unlike realloc there is no interval
        // with both the previous and replacement allocations live.
        *column = Vec::new();
        let reserved = column.try_reserve_exact(need);
        // Record the actual capacity before either error exit. Never
        // let a failed reservation be reported as a successful zero.
        *peak = (*peak).max(payload::<T>(column.capacity())?);
        if reserved.is_err() || *peak > limit || column.capacity() < need {
            return Err(Fault::Budget);
        }
    }
    Ok(())
}

// The admitted bitmap has exactly claim_words(cap) words. It is never
// resized after the first claim and the external export has its own bill.
fn fresh_claims(cap: u32) -> Result<Vec<u64>, Fault> {
    if cap > layout::SLOT_LIMIT {
        return Err(Fault::Size);
    }
    let n = layout::claim_words(cap);
    let mut held = Vec::new();
    let mut peak = 0;
    prepare_worker_column(&mut held, n, payload::<u64>(n)?, &mut peak)?;
    held.resize(n, 0u64);
    Ok(held)
}

/// One serial writer, not one instance per raster worker. Logical payload
/// only: excludes Vec slack, compiler stack layout, S6 leases,
/// and the planes, retirement and ring storage already owned by P2.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct WriterBytes {
    pub claims: u64,
    pub staging: u64,
    pub whole_pages: u64,
}

pub fn writer_bytes(
    page_cap: u32, direct: bool, batched: bool, explicit_empty: bool,
) -> Option<WriterBytes> {
    let local_cells = explicit_empty.then_some(0u64);
    let b = writer_budget(page_cap, direct, batched, local_cells).ok()?;
    Some(WriterBytes {
        claims: b.claims,
        staging: b.write_peak()?,
        whole_pages: b.written,
    })
}

fn writer_scratch(page_cap: u32, batched: bool, full: bool) -> Option<u64> {
    use std::mem::size_of;
    let n = if batched { RUN_MAX } else { 1 };
    // PeakItems.claimed pays for the live prefix. Charge the unused
    // inline tail here, including the whole variant on a large/Exact job.
    let words = layout::claim_words(page_cap);
    let overlap = if full && words <= FULL_WORDS {
        words.checked_mul(size_of::<u64>())?
    } else { 0 };
    let writer = size_of::<Option<Writer<'_>>>().checked_sub(overlap)?;
    // P2 holds an Exact (default on full jobs) outside the strip loop.
    // P2 pays for the work bitmap through finish() and, independently,
    // the exported payload until Stage releases it. Count the receipt here.
    let mut staging = size_of::<Option<Pending>>().checked_mul(n.checked_add(1)?)?
        .checked_add(size_of::<Exact<'_>>())?
        .checked_add(size_of::<Option<FullSeal>>())?
        .checked_add(writer)?
        .checked_add(size_of::<Option<&mut DirBuf>>())?
        .checked_add(size_of::<Option<Indexed<'_>>>())?
        .checked_add(size_of::<Option<EmptyBand<'_>>>())?
        .checked_add(size_of::<super::dirty::Upload>())?
        .checked_add(size_of::<Option<super::dirty::BinKey>>())?
        // The fixed CSR cursor is gone before the geometry check. No
        // per-band array or per-worker copy of the complete source.
        .checked_add(size_of::<[u32; 64]>().max(
            size_of::<upper::BinGrid>().checked_add(size_of::<[V; 3]>())?
                .checked_add(size_of::<[[f64; 3]; 3]>())?
        ))?
        .checked_add(size_of::<LedgerRuns<'_, '_>>().max(size_of::<Mirror<'_>>()))?
        .checked_add(size_of::<Strip<'_>>())?
        .checked_add(size_of::<Page>())?;
    // The writer borrows the existing strip list. Its temporary row
    // proof dies before the first page, but include it conservatively.
    if full {
        staging = staging.checked_add(size_of::<[u64; ROW_WORDS]>())?
            .checked_add(size_of::<Claims<'_>>())?;
    } else {
        staging = staging.checked_add(size_of::<[u64; SUMMARY_WORDS]>())?;
    }
    if page_cap != 0 {
        // One Body in flush, and one synchronous P1 encoder page while
        // that Body is borrowed. No slot-count or worker-count multiplier.
        staging = staging.checked_add(size_of::<Body>())?
            .checked_add(layout::PAGE_BYTES)?;
    }
    if batched {
        staging = staging.checked_add(size_of::<[u32; RUN_MAX]>())?
            .checked_add(size_of::<[Option<u32>; RUN_MAX]>())?
            .checked_add(size_of::<[usize; 2]>())?;
    }
    // P1's validate_gate uses zero seen words on this path. Its source
    // still declares a fixed local of 16,384 bits. Do not assume compiler
    // elision or overlap that stack frame with the earlier strip frame.
    if full {
        let seal = size_of::<Option<FullSeal>>()
            .checked_add(writer)?
            .checked_add(size_of::<Exact<'_>>())?
            .checked_add(size_of::<Option<Indexed<'_>>>())?
            .checked_add(size_of::<[u64; FULL_WORDS]>())?;
        staging = staging.max(seal);
    }
    u64::try_from(staging).ok()
}

/// PeakSpec already charges the claimed bitmap. Whole's page list moves
/// into Stage.written, so count its payload here or there, never twice.
pub fn s3_staging_bytes(
    page_cap: u32, direct: bool, batched: bool, explicit_empty: bool,
) -> Result<u64, Fault> {
    let b = writer_bytes(page_cap, direct, batched, explicit_empty).ok_or(Fault::Size)?;
    b.staging.checked_add(b.whole_pages).ok_or(Fault::Size)
}

/// Logical byte bounds for a single direction and a single candidate.
/// These are alternatives to the flat staging charge, NOT additions to it.
/// Physical bindings and S6 leases belong to their respective owners.
/// The single P1 encoder page is included. No persistent S3 pool.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct WriterBudget {
    pub claims: u64,  // already PeakItems.claimed
    pub scratch: u64, // one serial writer, no worker planes
    pub written: u64, // dirty.pages moves to Stage.written
    pub moving: u64,  // overlap of old allocation during fallible growth
    pub retired: u64, // prepare_local's old slots, kept only for Whole
    pub named: u64,   // full Whole activation's old DIR slot enumeration
}

impl WriterBudget {
    fn write_peak(&self) -> Option<u64> {
        // Growth finishes before take_slot and PoolBuf::write. Only the
        // part exceeding the already charged encoder page adds to peak.
        let encoder = layout::PAGE_BYTES as u64;
        let overlap = self.moving.checked_sub(self.moving.min(encoder))?;
        self.scratch.checked_add(overlap)
    }
}

/// None = full. Some(n) must come from S6's complete authorised ID set.
/// A budget prediction never grants authority to restamp a directory.
pub fn writer_budget(
    page_cap: u32, direct: bool, batched: bool, local_cells: Option<u64>,
) -> Result<WriterBudget, Fault> {
    if page_cap > layout::SLOT_LIMIT {
        return Err(Fault::Size);
    }
    if local_cells == Some(0) {
        // P2 takes its early restamp arm. It still constructs the Exact
        // receipt, but no page, worker, heap bitmap or staging list.
        let scratch = std::mem::size_of::<Exact<'_>>()
            .checked_add(std::mem::size_of::<super::dirty::Upload>())
            .and_then(|n| u64::try_from(n).ok()).ok_or(Fault::Size)?;
        return Ok(WriterBudget { scratch, ..WriterBudget::default() });
    }
    let axis = u64::from(COARSE_AXIS_MAX);
    let max_cells = axis.checked_mul(axis).ok_or(Fault::Size)?;
    if local_cells.is_some_and(|count| count > max_cells) {
        return Err(Fault::Grid);
    }
    let full = local_cells.is_none();
    let cap = u64::from(page_cap);
    let slots = cap.min(local_cells.unwrap_or(max_cells));
    let ids = slots.checked_mul(4).ok_or(Fault::Size)?;
    // Full jobs can request a final growth beyond the number of cells.
    // Local jobs explicitly cap each request at staged + remaining.
    let written = if direct { 0 } else if full { cap.checked_mul(4).ok_or(Fault::Size)? } else { ids };
    // The bound also covers a partially populated compatibility list.
    // A growth is possible only while at least one more ID still fits.
    let moving = written.saturating_sub(4);
    Ok(WriterBudget {
        claims: cap.div_ceil(64).checked_mul(8).ok_or(Fault::Size)?,
        scratch: writer_scratch(page_cap, batched && full, full).ok_or(Fault::Size)?,
        written,
        moving,
        retired: if full { 0 } else { ids },
        named: if full && !direct { ids } else { 0 },
    })
}

/// (direction-specific, exclusive build) for PeakItems, before P2 adds
/// claimed and the full job's exported payload. Only the second component
/// can share a single-writer maximum.
/// Activation may overlap a build in the other direction. Include named
/// on the non-shareable side unless P2 streams it without an allocation.
/// Do not also charge these same lists through S6 or Stage accounting.
pub fn writer_peak_parts(
    page_cap: u32, direct: bool, batched: bool, local_cells: Option<u64>,
) -> Result<(u64, u64), Fault> {
    peak_parts(page_cap, direct, batched, local_cells, false)
}

/// Only for P2 end -> Local::finish_checked. Unlike immutable finish,
/// a nonempty grant uses the transferred map for uniqueness in P1.
pub fn writer_peak_checked_parts(
    page_cap: u32, direct: bool, batched: bool, local_cells: Option<u64>,
) -> Result<(u64, u64), Fault> {
    peak_parts(page_cap, direct, batched, local_cells, true)
}

fn peak_parts(
    page_cap: u32, direct: bool, batched: bool, local_cells: Option<u64>, checked: bool,
) -> Result<(u64, u64), Fault> {
    let b = writer_budget(page_cap, direct, batched, local_cells)?;
    let (lists, work) = if direct {
        // prepare_local drops its retirement vector before Exact::begin.
        (0, b.scratch.max(b.retired))
    } else {
        let kept = b.written.checked_add(b.retired)
            .and_then(|bytes| bytes.checked_add(b.named)).ok_or(Fault::Size)?;
        (kept, b.write_peak().ok_or(Fault::Size)?)
    };
    if local_cells.is_none() {
        // P2 releases its scratch loan before validate_into. Reserve the
        // receipt and P1's fixed validate_gate local per direction across
        // that boundary, instead of sharing them with the next borrower.
        // Both are already in work at the first seal. P2's held_map pays
        // for the second payload, not the Vec descriptor.
        use std::mem::size_of;
        let end = (size_of::<Option<FullSeal>>() + size_of::<[u64; FULL_WORDS]>()) as u64;
        let keep = lists.checked_add(end)
            .and_then(|n| n.checked_add(size_of::<Vec<u64>>() as u64)).ok_or(Fault::Size)?;
        return Ok((keep, work.saturating_sub(end)));
    }
    // Local outlives the scratch loan. Its original map can overlap
    // another direction AND the compatibility gate's uniqueness check.
    // Restamp has no original map but must check inherited pages.
    let extra = if checked && local_cells != Some(0) {
        0
    } else {
        layout::validate_scratch_bytes(page_cap)
    };
    let gate = extra
        .checked_add(std::mem::size_of::<[u64; FULL_WORDS]>() as u64).ok_or(Fault::Size)?;
    let end = b.claims.checked_add(gate).ok_or(Fault::Size)?;
    // P2 adds claimed to the exclusive side. Shift as much of that
    // build envelope as possible to the non-shareable end reservation.
    // end + (work - end).max(0) + claimed >= work + claimed.
    Ok((lists.checked_add(end).ok_or(Fault::Size)?, work.saturating_sub(end)))
}

/// Old or pinned Stage only. Measure the two actual backing allocations,
/// including spare capacity after a cancellation or a sparse admission.
/// Slices cannot supply this information. Neither buffer is cloned.
pub fn stage_list_bytes(written: &Vec<u32>, retired: &Vec<u32>) -> Result<u64, Fault> {
    let slots = written.capacity().checked_add(retired.capacity()).ok_or(Fault::Size)?;
    let bytes = slots.checked_mul(std::mem::size_of::<u32>()).ok_or(Fault::Size)?;
    u64::try_from(bytes).map_err(|_| Fault::Size)
}

// All-caster minima must include even a tiny contribution. A surviving
// subnormal suppresses the near proof; it may never be rounded or skipped.
fn reduction_depth(z: f32) -> bool {
    layout::depth_read(z) || layout::subnormal(z.to_bits())
}

// Only these three shapes may supply a whole-cell result. Sentinels are
// matched as words; ordinary depths use P1's reader rule, never a local
// magnitude test. Unknown and partial entries cannot contribute a bound.
fn proved_bounds(e: Coarse, lower: bool) -> bool {
    match e.state() {
        State::Unknown => false,
        State::Empty => e.page == 0 && e.code() == 0
            && [e.hi, e.lo].map(f32::to_bits) == EMPTY.map(f32::to_bits),
        State::Upper => layout::depth_read(e.hi)
            && e.lo.to_bits() == f32::NEG_INFINITY.to_bits(),
        State::Cover => lower && layout::depth_read(e.hi) && layout::depth_read(e.lo)
            && e.lo <= e.hi && !zero_pair(e.hi, e.lo),
    }
}

/// For a caller with a certified DIR and the actual receiver's projected
/// ray origin. No build-time camera sample can make Cover always dark.
/// Ambig never authorises a missing or mismatched physical page.
pub fn coarse_route(entry: Coarse, z: f32, lower: bool) -> super::light07::Cert {
    use super::light07::{classify_coarse, Cert};
    if entry.page > layout::PAGE_MASK || (entry.page == 0) != (entry.code() == 0)
        || !layout::depth_read(z) || !proved_bounds(entry, lower) {
        return Cert::Ambig;
    }
    classify_coarse(entry.seal & 3, entry.hi, entry.lo, z)
}

/// Per direction, never per worker. Call once per successful strip before
/// committing it. No half-charge if either counter would exceed the budget.
pub fn charge(total: &mut [u64; 2], visits: [u64; 2]) -> Result<(), Fault> {
    let add = |a: u64, b: u64| {
        a.checked_add(b).filter(|&n| n <= MAX_VISITS).ok_or(Fault::Budget)
    };
    *total = [add(total[0], visits[0])?, add(total[1], visits[1])?];
    Ok(())
}

fn bounds(rect: Rect, grid: [u32; 2]) -> Result<(), Fault> {
    if grid.iter().any(|&n| n == 0 || n > PAGE_SIDE * COARSE_AXIS_MAX || n % PAGE_SIDE != 0)
        || !rect.aligned() || rect.x0 >= rect.x1 || rect.y0 >= rect.y1
        || rect.x1 > grid[0] || rect.y1 > grid[1]
    {
        return Err(Fault::Grid);
    }
    Ok(())
}

fn shape(
    rect: Rect, grid: [u32; 2], h: usize, l: usize, floor: Option<usize>,
) -> Result<(), Fault> {
    bounds(rect, grid)?;
    plane_sizes(rect, h, l, floor)
}

// The exact dispatcher already checked its immutable rectangles at begin.
// Only the planes are fresh on every call.
fn plane_sizes(rect: Rect, h: usize, l: usize, floor: Option<usize>) -> Result<(), Fault> {
    if h != l || rect.w().checked_mul(rect.h()) != Some(h)
        || floor.is_some_and(|n| n != h / PAGE_CELLS)
    {
        return Err(Fault::Size);
    }
    Ok(())
}

/// Gathered, nonempty input. P2 keeps one charged worker for its entire
/// loop, including exits on invalid input, cancellation and empty bands.
/// STRIP_REUSE only controls retention and indexed eligibility.
#[allow(clippy::too_many_arguments)]
pub fn raster_strip_with_worker(
    view: &View, tris: &[V], rect: Rect, hi: &mut [f32], lo: &mut [f32],
    all_min: Option<&mut [f32]>, fused: bool, scratch: &mut lower::DuskScratch,
) -> Result<[u64; 2], Fault> {
    let result = raster(view, tris, rect, hi, lo, all_min, fused, Some(&mut *scratch));
    if result.is_err() {
        // reset records the current high-water before dropping pages.
        scratch.reset();
    }
    result
}

/// Compatibility calls have no worker loan. They remain valid for
/// ordinary split and fused paths, and refuse a metered page request.
pub fn raster_strip(
    view: &View, tris: &[V], rect: Rect, hi: &mut [f32], lo: &mut [f32],
) -> Result<[u64; 2], Fault> {
    raster(view, tris, rect, hi, lo, None, false, None)
}

pub fn raster_strip_with_min(
    view: &View, tris: &[V], rect: Rect, hi: &mut [f32], lo: &mut [f32], all_min: &mut [f32],
) -> Result<[u64; 2], Fault> {
    raster(view, tris, rect, hi, lo, Some(all_min), false, None)
}

pub fn raster_strip_fused(
    view: &View, tris: &[V], rect: Rect, hi: &mut [f32], lo: &mut [f32],
) -> Result<[u64; 2], Fault> {
    raster(view, tris, rect, hi, lo, None, true, None)
}

pub fn raster_strip_fused_with_min(
    view: &View, tris: &[V], rect: Rect, hi: &mut [f32], lo: &mut [f32], all_min: &mut [f32],
) -> Result<[u64; 2], Fault> {
    raster(view, tris, rect, hi, lo, Some(all_min), true, None)
}

fn reject_planes(hi: &mut [f32], lo: &mut [f32], floor: Option<&mut [f32]>) {
    hi.fill(UNKNOWN[0]);
    lo.fill(UNKNOWN[1]);
    if let Some(f) = floor {
        f.fill(f32::NEG_INFINITY);
    }
}

/// Recipe only. None means both legal lights must fit the reservation.
/// A failed day_of must be rejected before this call. Projection includes
/// a pending choice or a gather fallback. Retained workspace costs extra.
pub fn indexed_ok(
    day: Option<bool>, full: bool, flags: u32, fused: bool, quad_off: bool, projection: bool,
) -> bool {
    let daylight = upper::day_indexed_ok(full, flags, fused, quad_off, projection);
    let dusk = lower::dusk_indexed_ok(flags, fused, quad_off, projection);
    match day {
        Some(true) => daylight,
        Some(false) => dusk,
        None => daylight && dusk,
    }
}

/// Shared by all raster workers of one job. Before borrowing, P2 matches
/// BinTag to the immutable AS, view, rows and snapshot and checks the
/// selected path. CSR membership alone cannot establish that provenance.
/// Keep all three columns under one immutable borrow, including the face
/// intervals used only while checking the partition.
pub struct Indexed<'a> {
    ticket: Ticket,
    projection: super::dirty::Projection,
    view: &'a View,
    tris: &'a [V],
    rows: u32,
    start: &'a [u32],
    list: &'a [u32],
    day: bool,
    full: Option<bool>,
    flags: Option<u32>,
}

/// Optional zero-plane dispatch. Only a complete indexed borrow can
/// issue it. The writer consumes it for exactly its next scheduled rect.
/// No pointer to worker planes, copied face list or ambient state.
#[must_use]
pub struct EmptyBand<'p> {
    plan: &'p super::dirty::Plan,
    source: &'p Indexed<'p>,
    rect: Rect,
}

// The borrow pins the actual validated source (not a digest, pointer or
// a reconstructed slice). Only this target can spend its empty receipts.
#[derive(Clone, Copy)]
struct Target<'a> {
    plan: &'a super::dirty::Plan,
    source: Option<&'a Indexed<'a>>,
    runs: bool,
    cluster: bool,
}

impl<'a> Target<'a> {
    fn bind(
        plan: &'a super::dirty::Plan, source: Option<&'a Indexed<'a>>,
        dir: &DirBuf, format: &Format, strips: &[Rect], full: bool, direct: bool,
    ) -> Result<Self, Fault> {
        let ticket = target_ticket(plan, dir)?;
        let bits = plan.paths().ok_or(Fault::Snapshot)?.selected;
        let runs = bits & 4 != 0;
        let cluster = bits & (1 << 11) != 0;
        let columns = format.columns();
        let selection = u64::from(format.cap) | (u64::from(dir.words[layout::H_FLAGS]) << 32);
        if plan.all() != full || !plan.matches_backend(columns, direct, runs)
            || plan.key().inputs.selection != selection
            || (bits & 2 != 0) != format.rows || (bits & 1 != 0) != direct
            || bits >> 12 != 0 || bits & (3 << 4) != 0
            || (runs && cluster) || (!full && (runs || cluster || bits & (1 << 7) != 0))
            || (bits & 8 != 0 && (!format.day || format.lower || format.near != 0))
        {
            return Err(Fault::Snapshot);
        }
        let request = plan.upload_with_columns(plan.base_key(), columns)
            .map_err(|_| Fault::Snapshot)?;
        // Exact::begin already checked bounds, order and maximal runs.
        // Compare every authorised ID including gaps and the empty set.
        if !full {
            let cw = dir.coarse_grid()[0];
            let ids = strips.iter().flat_map(|r| {
                let p = r.pages();
                let start = p.y0 * cw;
                start + p.x0..start + p.x1
            });
            if !ids.eq(request.coarse().ok_or(Fault::Snapshot)?.iter().copied()) {
                return Err(Fault::Snapshot);
            }
        }
        if let Some(src) = source {
            if strips.is_empty() || bits & (8 | (1 << 6)) != 0
                || src.ticket != ticket || src.full != Some(full) || src.day != format.day
                || src.flags != Some(dir.words[layout::H_FLAGS])
                || src.projection != plan.key().inputs.projection
                || request.bin_key(src.tris.len(), src.rows).is_none()
            {
                return Err(Fault::Snapshot);
            }
            // Only the offset pair and shape for each scheduled strip.
            // No CSR replay or re-projection in the commit loop.
            for &rect in strips {
                src.segment(ticket, rect)?;
            }
        }
        if !plan.ticket().live() {
            return Err(Fault::Snapshot);
        }
        Ok(Self { plan, source, runs, cluster })
    }

    fn owns(&self, proof: &EmptyBand<'_>) -> bool {
        self.plan.ticket().live() && self.plan.ticket().same(proof.plan.ticket())
            && self.source.is_some_and(|src| std::ptr::eq(src, proof.source))
    }

    fn permits(&self, rect: Rect, runs: bool, cluster: bool) -> bool {
        self.runs == runs && self.cluster == cluster && self.plan.ticket().live()
            && (self.plan.all() || self.plan.allows_strip(rect))
    }
}

impl<'a> Indexed<'a> {
    /// P2 has already selected the route. Dusk can be full or Local,
    /// distinguished by the separately authorised dispatch list.
    pub fn borrow(
        ticket: Ticket, view: &'a View, tris: &'a [V], rows: u32,
        band: &'a [[u16; 2]], start: &'a [u32], list: &'a [u32],
    ) -> Result<Self, Fault> {
        Self::checked(ticket, view, tris, rows, band, start, list, None)
    }

    /// Same single CSR proof, with a pinned job recipe and strip shape.
    #[allow(clippy::too_many_arguments)]
    pub fn borrow_for(
        ticket: Ticket, view: &'a View, tris: &'a [V], rows: u32,
        band: &'a [[u16; 2]], start: &'a [u32], list: &'a [u32],
        full: bool, flags: u32, fused: bool, quad_off: bool, projection: bool,
    ) -> Result<Self, Fault> {
        Self::checked(ticket, view, tris, rows, band, start, list,
            Some((full, flags, fused, quad_off, projection)))
    }

    fn checked(
        ticket: Ticket, view: &'a View, tris: &'a [V], rows: u32,
        band: &'a [[u16; 2]], start: &'a [u32], list: &'a [u32],
        recipe: Option<(bool, u32, bool, bool, bool)>,
    ) -> Result<Self, Fault> {
        if !ticket.live() {
            return Err(Fault::Snapshot);
        }
        let day = day_of(view.s).ok_or(Fault::Sun)?;
        if let Some((full, flags, fused, quad_off, projection)) = recipe {
            // An explicitly selected one-page repair has its own S1
            // kernel. Do not broaden the full-job gather budget predicate.
            let narrow = day && !full && flags == (FLAG_UPPER | FLAG_LOWER)
                && !fused && quad_off && !projection;
            if !narrow && !indexed_ok(Some(day), full, flags, fused, quad_off, projection) {
                return Err(Fault::Check);
            }
        }
        if day {
            if !upper::supported(view) {
                return Err(Fault::Grid);
            }
        } else {
            if !lower::dusk_metered(day, false) || !lower::STRIP_REUSE {
                return Err(Fault::Check);
            }
            // Structural guard, including empty bands. Active-light
            // identity is checked independently by the frame owner.
            if !lower::dusk_ready(view, view.s) {
                return Err(Fault::Sun);
            }
        }
        let projection = super::dirty::Projection::of(view).map_err(|_| Fault::Grid)?;
        lower::check_dusk_csr(view.grid, rows, tris.len(), band, start, list)?;
        // CSR replay proves membership relative to the supplied intervals.
        // A missing face in BOTH columns (including a forged [1, 0]) still
        // passes replay. Tie every interval to its original AS triangle
        // once, before any worker may turn an empty segment into a proof.
        let bins = upper::BinGrid::new(view, rows).ok_or(Fault::Grid)?;
        for (face, &span) in tris.chunks_exact(3).zip(band) {
            let actual = bins.project([face[0], face[1], face[2]]).ok_or(Fault::NonFinite)?;
            if actual.bands() != span {
                return Err(Fault::Check);
            }
        }
        let full = recipe.map(|r| r.0).or_else(|| day.then_some(true));
        Ok(Self { ticket, projection, view, tris, rows, start, list, day, full,
            flags: recipe.map(|r| r.1) })
    }

    fn segment(&self, ticket: Ticket, rect: Rect) -> Result<&[u32], Fault> {
        if ticket != self.ticket {
            return Err(Fault::Snapshot);
        }
        let grid = self.view.grid;
        let ids = lower::dusk_band(grid, self.rows, rect, self.start, self.list)?;
        let height = rect.y1 - rect.y0;
        if (self.full == Some(true) && (rect.x0 != 0 || rect.x1 != grid[0]
            || rect.y0 % self.rows != 0 || height != self.rows.min(grid[1] - rect.y0)))
            || (self.full == Some(false) && height != PAGE_SIDE) {
            return Err(Fault::Grid);
        }
        Ok(ids)
    }

    /// The owner must have pinned the final AS point borrow and BinTag.
    /// None means rasterize normally. Err rejects this entire job.
    pub fn empty_band<'p>(
        &'p self, plan: &'p super::dirty::Plan, actual: super::dirty::AsStamp, rect: Rect,
    ) -> Result<Option<EmptyBand<'p>>, Fault> {
        if self.flags.is_none() || self.full != Some(plan.all()) || !plan.ticket().live()
            || self.projection != plan.key().inputs.projection
        {
            return Err(Fault::Snapshot);
        }
        plan.with_as_points(actual, self.tris, |_| ()).map_err(|_| Fault::Snapshot)?;
        if !self.segment(plan.layout_ticket(), rect)?.is_empty() {
            return Ok(None);
        }
        Ok(Some(EmptyBand { plan, source: self, rect }))
    }

    pub fn raster_strip(
        &self, ticket: Ticket, rect: Rect, hi: &mut [f32], lo: &mut [f32],
        all_min: Option<&mut [f32]>, scratch: &mut lower::DuskScratch,
    ) -> Result<[u64; 2], Fault> {
        let band = self.segment(ticket, rect).and_then(|ids| {
            plane_sizes(rect, hi.len(), lo.len(), all_min.as_ref().map(|f| f.len()))?;
            Ok(ids)
        });
        let ids = match band {
            Ok(ids) => ids,
            Err(fault) => {
                scratch.reset();
                reject_planes(hi, lo, all_min);
                return Err(fault);
            }
        };
        if ids.is_empty() {
            // Only an authenticated, complete CSR may supply this identity.
            // Neither a missing stream nor a raw empty id slice reaches it.
            scratch.reset();
            hi.fill(EMPTY[0]);
            lo.fill(EMPTY[1]);
            if let Some(f) = all_min {
                f.fill(f32::INFINITY);
            }
            return Ok([0, 0]);
        }
        // Both owners invalidate their planes on error. Do not gather
        // again or retry a partially consumed band under the same ticket.
        if self.day && self.full == Some(false) {
            upper::raster_day_segment(self.view, self.tris, ids, rect, hi, lo, all_min)
        } else if self.day {
            upper::raster_day_indexed(self.view, self.tris, ids, rect, hi, lo, all_min)
        } else {
            raster_dusk_indexed(self.view, self.tris, ids, rect, hi, lo, all_min, scratch)
        }
    }
}

/// R16 nonempty-band entry, also used by Indexed before any vertex gather.
/// Its live ticket must cover the complete AS stream and the CSR used
/// to borrow this band. Only that owner can certify an empty band.
/// Pass the original band even for a narrow exact run: S2 clips to rect.
#[allow(clippy::too_many_arguments)]
pub fn raster_dusk_indexed(
    view: &View, tris: &[V], ids: &[u32], rect: Rect,
    hi: &mut [f32], lo: &mut [f32], all_min: Option<&mut [f32]>,
    scratch: &mut lower::DuskScratch,
) -> Result<[u64; 2], Fault> {
    let metered = day_of(view.s).is_some_and(|day| lower::dusk_metered(day, false));
    if !metered || !lower::STRIP_REUSE || ids.is_empty() {
        scratch.reset();
        reject_planes(hi, lo, all_min);
        return Err(if ids.is_empty() { Fault::Size } else { Fault::Check });
    }
    // S2 checks plane lengths, original ID order, range and projections.
    // Its upper reduction and lower witnesses use one source, including
    // the optional all_min. S2 invalidates every output on error. Do not
    // retry with dense input or charge visits a second time here.
    lower::raster_dusk_indexed(view, tris, ids, rect, hi, lo, all_min, scratch)
}

// Both algorithms have one failure contract. Only a successful complete
// reduction can turn the local EMPTY identity into a geometric empty cell.
#[allow(clippy::too_many_arguments)]
fn raster(
    view: &View, tris: &[V], rect: Rect, hi: &mut [f32], lo: &mut [f32],
    mut floor: Option<&mut [f32]>, fused: bool,
    scratch: Option<&mut lower::DuskScratch>,
) -> Result<[u64; 2], Fault> {
    let result = (|| {
        shape(rect, view.grid, hi.len(), lo.len(), floor.as_ref().map(|f| f.len()))?;
        if tris.is_empty() || tris.len() % 3 != 0 {
            return Err(Fault::Size);
        }
        let day = day_of(view.s).ok_or(Fault::Sun)?;
        if view_ok(view.s, view.uf, view.vf).is_err() || !upper::supported(view) {
            return Err(Fault::Grid);
        }
        if lower::dusk_metered(day, fused) {
            // Even one-shot pages need the original worker's high-water.
            // No implicit allocation, no unmetered retry as a split strip.
            let worker = scratch.ok_or(Fault::Budget)?;
            return lower::raster_dusk_with_scratch(
                view, tris, rect, hi, lo, floor.as_deref_mut(), worker,
            );
        }
        hi.fill(EMPTY[0]);
        lo.fill(EMPTY[1]);
        if fused {
            return fused_faces(view, tris, rect, hi, lo, floor.as_deref_mut());
        }
        let up = match floor.as_deref_mut() {
            Some(f) => upper::upper_with_min(view, tris, rect, hi, f),
            None => upper::upper(view, tris, rect, hi),
        }.ok_or(Fault::Budget)?;
        let down = lower::lower(view, tris, rect, lo).ok_or(Fault::Budget)?;
        let mut visits = [0; 2];
        charge(&mut visits, [up, down])?;
        Ok(visits)
    })();
    if result.is_err() {
        reject_planes(hi, lo, floor);
    }
    result
}

fn area(r: Rect) -> u64 {
    u64::from(r.x1 - r.x0) * u64::from(r.y1 - r.y0)
}

// JC-01. One projection, normal and set of edge coefficients per primitive.
// Only S1 can exclude a face. The S2 support box is never clipped to the face.
fn fused_faces(
    view: &View, tris: &[V], rect: Rect, hi: &mut [f32], lo: &mut [f32],
    mut floor: Option<&mut [f32]>,
) -> Result<[u64; 2], Fault> {
    let mut visits = [0; 2];
    let pages = rect.pages();
    let (rx, ry) = (PAD / view.dx, PAD / view.dy);
    if let Some(f) = floor.as_deref_mut() {
        f.fill(f32::INFINITY);
    }
    for t in tris.chunks_exact(3) {
        let face = ProjectedFace::project(view, [t[0], t[1], t[2]]).ok_or(Fault::NonFinite)?;
        let Some(span) = face.span(view, rect) else {
            continue;
        };
        let upper = Upper::from_face(&face);
        let lower = Lower::from_face(&face);
        let inside = lower.span(view, rect);
        charge(&mut visits, [area(span), inside.map_or(0, area)])?;
        if let Some(f) = floor.as_deref_mut() {
            // The entire padded outer AABB participates, even for unstable
            // faces and faces rejected by a later cell/edge intersection.
            let z = face.all_min();
            // This is a reduction input, not a near certificate. Preserve
            // the true minimum even when it would suppress the final proof.
            if !reduction_depth(z) {
                return Err(Fault::NonFinite);
            }
            let p = span.pages();
            for y in p.y0..p.y1 {
                let base = (y - pages.y0) as usize * pages.w();
                for x in p.x0..p.x1 {
                    let k = base + (x - pages.x0) as usize;
                    f[k] = f[k].min(z);
                }
            }
        }
        for y in span.y0..span.y1 {
            let base = (y - rect.y0) as usize * rect.w();
            let low_y = f64::from(y) - ry;
            let high_y = f64::from(y + 1) + ry;
            let row = inside.filter(|r| y >= r.y0 && y < r.y1);
            for x in span.x0..span.x1 {
                let k = base + (x - rect.x0) as usize;
                let a = [f64::from(x) - rx, low_y];
                let b = [f64::from(x + 1) + rx, high_y];
                let ceiling = upper.upper(a, b);
                if let Some(z) = ceiling {
                    if !layout::depth_read(z) {
                        return Err(Fault::NonFinite);
                    }
                    hi[k] = hi[k].max(z);
                }
                if row.is_some_and(|r| x >= r.x0 && x < r.x1) {
                    if let Some(z) = lower.lower(a, b) {
                        if !(layout::depth_read(z) && ceiling.is_some_and(|h| z <= h)) {
                            return Err(Fault::NonFinite);
                        }
                        lo[k] = lo[k].max(z);
                    }
                }
            }
        }
    }
    Ok(visits)
}

// Every value in this summary is an extremum of *stored* f32 values.
// No averaging or requantisation. Empty/cover masks summarize different
// proofs: never infer a bit from an unallocated slot or a missing witness.
struct Page {
    coarse: Coarse,
    valid: u64,
    empty: u64,
    covered: u64,
    min_occupied_hi: f32,
    max_lo: f32,
    min_covered_lo: f32,
    max_covered_hi: f32,
    flat_covered_hi: bool,
}

impl Page {
    fn reduce(use_lower: bool, read: impl Fn(usize, usize) -> (f32, f32)) -> Result<Self, Fault> {
        let mut page = Self {
            coarse: Coarse::UNKNOWN,
            valid: 0,
            empty: 0,
            covered: 0,
            min_occupied_hi: f32::INFINITY,
            max_lo: f32::NEG_INFINITY,
            min_covered_lo: f32::INFINITY,
            max_covered_hi: f32::NEG_INFINITY,
            flat_covered_hi: true,
        };
        let mut top = EMPTY[0];
        for y in 0..PAGE_SIDE as usize {
            for x in 0..PAGE_SIDE as usize {
                let k = y * PAGE_SIDE as usize + x;
                let bit = 1u64 << k;
                let (h, witness) = read(x, y);
                // Never reduce an unfinished lower plane as an upper-only
                // build. Successful no-cover is the finite EMPTY marker.
                let empty = h.to_bits() == EMPTY[0].to_bits();
                let no_cover = witness.to_bits() == EMPTY[1].to_bits();
                // Validate BOTH source planes even on an upper-only target.
                // Passing use_lower here could hide an unfinished witness.
                // S4 refuses subnormal depths even if P1 accepted the
                // magnitude. Never hide one behind a different extremum.
                if (!empty && !layout::depth_read(h)) || (!no_cover && !layout::depth_read(witness))
                    || (empty && !no_cover) || !layout::cell_good(h, witness, true) {
                    return Err(Fault::NonFinite);
                }
                // Validate the source pair before suppressing a lower bound.
                // Never manufacture a valid bit from a scratch initializer.
                page.valid |= bit;
                if h.total_cmp(&top).is_gt() {
                    top = h;
                }
                if empty && no_cover {
                    page.empty |= bit;
                } else if h.total_cmp(&page.min_occupied_hi).is_lt() {
                    page.min_occupied_hi = h;
                }
                if use_lower && !no_cover {
                    let l = witness;
                    // Same f32 equality as the old post-scan SOLO test,
                    // including +0 == -0. Extrema still use total_cmp.
                    if page.covered != 0 && h != page.max_covered_hi {
                        page.flat_covered_hi = false;
                    }
                    page.covered |= bit;
                    if l.total_cmp(&page.min_covered_lo).is_lt() {
                        page.min_covered_lo = l;
                    }
                    if h.total_cmp(&page.max_covered_hi).is_gt() {
                        page.max_covered_hi = h;
                    }
                    if l.total_cmp(&page.max_lo).is_gt() {
                        page.max_lo = l;
                    }
                }
            }
        }
        // A missing cell withdraws its entire row. This builder never
        // commits a partial replacement, even for a one-cell edit.
        if page.valid != u64::MAX {
            return Err(Fault::Check);
        }
        // Max is valid across triangles in one cell. Across cells, a
        // single missing witness blocks DARK for the entire coarse cell.
        let (state, bottom) = if page.empty == u64::MAX {
            (State::Empty, EMPTY[1])
        } else if page.covered == u64::MAX {
            (State::Cover, page.min_covered_lo)
        } else {
            (State::Upper, f32::NEG_INFINITY)
        };
        page.coarse = Coarse { hi: top, lo: bottom, page: 0, seal: state as u32 };
        Ok(page)
    }

    fn empty_rows(&self) -> u8 {
        let mut rows = 0u8;
        for (y, byte) in (self.valid & self.empty).to_le_bytes().iter().enumerate() {
            if *byte == u8::MAX {
                rows |= 1u8 << y;
            }
        }
        rows
    }

    fn refine(&self, gain: f32) -> bool {
        match self.coarse.state() {
            // An explicit whole empty cell needs no depth-dependent test.
            State::Empty => false,
            // A complete lower plane supports the receiver's near test.
            // Preserve finer evidence if either side can tighten it.
            State::Cover => self.max_lo - self.min_covered_lo > gain
                || self.coarse.hi - self.min_occupied_hi > gain,
            // Mixed silhouettes and incomplete cover are residual work.
            // No lower proof may be inferred from an uncovered cell.
            State::Upper => self.empty != 0 || self.covered != 0
                || self.coarse.hi - self.min_occupied_hi > gain,
            State::Unknown => false,
        }
    }

    // A single predicate for the reference order, the short-budget
    // count, and the actual writes. A SOLO decision precedes admission.
    fn demand(&self, format: &Format, policy: &Policy) -> Demand {
        if format.solo && self.aux_solo_ok(format.mode)
            && self.aux_record(format, self.coarse, true).is_some()
        {
            Demand::Solo
        } else if self.refine(policy.min_gain) {
            Demand::Fine
        } else {
            Demand::Coarse
        }
    }

    // Decide before asking for a physical slot. Require a useful mixed
    // mask with exactly flat corresponding bounds, without quantisation.
    fn aux_solo_ok(&self, mode: u32) -> bool {
        match mode {
            AUX_EMPTY => self.empty != 0 && self.empty != u64::MAX
                && self.coarse.hi == self.min_occupied_hi
                && (self.covered == 0 || !zero_pair(self.min_occupied_hi, self.max_lo)),
            AUX_COVER => self.covered != 0 && self.covered != u64::MAX
                && self.min_covered_lo == self.max_lo
                && !zero_pair(self.min_covered_lo, self.max_covered_hi)
                && self.flat_covered_hi,
            _ => false,
        }
    }

    // The exact words used for a page-less admission and for the eventual
    // write must meet the same P1 gate. EMPTY[1] is the day no-cover
    // sentinel, not a projected depth. Never round a tiny bound to zero.
    fn aux_record(&self, format: &Format, e: Coarse, solo: bool) -> Option<[u32; AUX_WORDS]> {
        let (a, b, mask) = match format.mode {
            AUX_EMPTY => (self.min_occupied_hi,
                if self.covered == 0 { EMPTY[1] } else { self.max_lo }, self.empty),
            AUX_COVER if self.covered != 0 =>
                (self.min_covered_lo, self.max_covered_hi, self.covered),
            _ => return None,
        };
        let record = [a.to_bits(), b.to_bits(), mask as u32, (mask >> 32) as u32];
        layout::aux_usable(format.mode, format.lower, format.solo && solo, e, record)
            .then_some(record)
    }

    // Ranking affects admission only. Positive f64 bit order gives an
    // exact total priority for these finite, non-negative stored results.
    // For equal priorities the lower global directory index wins.
    fn score(&self, day: bool, ci: u32) -> Rank {
        let spread = f64::from(self.coarse.hi) - f64::from(self.min_occupied_hi);
        let weight = if day {
            PAGE_CELLS as f64 * spread
        } else {
            let covered = if self.covered == 0 {
                0.0
            } else {
                f64::from(self.covered.count_ones())
                    * (f64::from(self.max_covered_hi) - f64::from(self.min_covered_lo))
            };
            covered + f64::from(self.empty.count_ones()) * spread
        };
        (if weight == 0.0 { 0 } else { weight.to_bits() }, !ci)
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Demand {
    Coarse,
    Solo,
    Fine,
}

type Rank = (u64, u32);

// Only the CPU mirror of an unpublished directory is accepted.
// P2 invokes P1's final gate after all strips, via FullSeal on full jobs. The
// optional columns follow, and never change, the original four-word entry.
#[derive(Clone, Copy)]
struct Format {
    lower: bool,
    day: bool,
    rows: bool,
    solo: bool,
    cap: u32,
    near: usize,
    aux: usize,
    mode: u32,
    summary: Option<SummaryGrid>,
}

impl Format {
    fn read(dir: &DirBuf) -> Result<Self, Fault> {
        use super::layout::{
            H_AUX_BASE, H_AUX_MODE, H_BASE, H_CH, H_CW, H_DIR_WORDS, H_DX, H_DY, H_FLAGS,
            H_H, H_MAGIC, H_NEAR_BASE, H_PAGE_CAP, H_PAGE_WORDS, H_SUN, H_TAIL_WORDS, H_U,
            H_V, H_W,
        };
        let w = dir.words.get(..HEAD_WORDS).ok_or(Fault::Size)?;
        let rows = w[H_MAGIC] == layout::MAGIC_ROWS;
        if !layout::abi_known(w[H_MAGIC])
            || w[H_BASE] != (HEAD_WORDS as f32).to_bits()
            || w[H_PAGE_WORDS] != PAGE_WORDS as u32
            || w[H_FLAGS] & !FLAG_LOWER != FLAG_UPPER
        {
            return Err(Fault::Magic);
        }
        let [cw, ch] = [w[H_CW], w[H_CH]];
        if !(1..=COARSE_AXIS_MAX).contains(&cw) || !(1..=COARSE_AXIS_MAX).contains(&ch)
            || w[H_W] != ((cw * PAGE_SIDE) as f32).to_bits()
            || w[H_H] != ((ch * PAGE_SIDE) as f32).to_bits()
        {
            return Err(Fault::Grid);
        }
        let f = |i: usize| f32::from_bits(w[i]);
        let triple = |i: usize| [f(i), f(i + 1), f(i + 2)];
        let day = day_of(triple(H_SUN)).ok_or(Fault::Sun)?;
        view_ok(triple(H_SUN), triple(H_U), triple(H_V)).map_err(|_| Fault::Grid)?;
        let view = View::from_parts(
            triple(H_SUN), triple(H_U), triple(H_V), f(H_U + 3), f(H_V + 3),
            [cw * PAGE_SIDE, ch * PAGE_SIDE], f(H_DX), f(H_DY),
        )?;
        if !upper::supported(&view) {
            return Err(Fault::Grid);
        }
        let cap = w[H_PAGE_CAP];
        // Capacity in this header is logical. Check backing separately,
        // before any strip can clear a summary or acquire a slot.
        if cap > layout::SLOT_LIMIT || w[layout::H_PAGES_USED] > cap {
            return Err(Fault::Pool);
        }
        // cw, ch <= 2048. All three columns fit in 32-bit word offsets.
        let n = (cw * ch) as usize;
        let mut end = HEAD_WORDS + layout::COARSE_WORDS * n;
        let near = w[H_NEAR_BASE] as usize;
        let aux = w[H_AUX_BASE] as usize;
        let solo = w[H_AUX_MODE] & AUX_SOLO != 0;
        let mode = w[H_AUX_MODE] & !AUX_SOLO;
        let lower = w[H_FLAGS] & FLAG_LOWER != 0;
        if w[H_DIR_WORDS] as usize != end || (near != 0 && near != end) {
            return Err(Fault::Size);
        }
        if near != 0 {
            end += n;
        }
        if aux != 0 {
            let expected = match layout::aux_column_for(view.s) {
                Some(layout::COL_AUX_EMPTY) if day => AUX_EMPTY,
                Some(layout::COL_AUX_COVER) if !day => AUX_COVER,
                _ => return Err(Fault::Sun),
            };
            if aux != end || mode != expected || (mode == AUX_COVER && !lower) {
                return Err(Fault::Size);
            }
            end += AUX_WORDS * n;
        } else if mode != 0 || solo {
            return Err(Fault::Size);
        }
        let base = w[H_SUPER_BASE] as usize;
        let summary = if base == 0 {
            None
        } else {
            if base != end {
                return Err(Fault::Size);
            }
            let grid = SummaryGrid::new(base, cw, ch);
            end += grid.words();
            Some(grid)
        };
        let used = if near == 0 && aux == 0 && summary.is_none() {
            0
        } else {
            end
        };
        if w[H_TAIL_WORDS] as usize != used || end != dir.words.len() {
            return Err(Fault::Size);
        }
        Ok(Self { lower, day, rows, solo, cap, near, aux, mode, summary })
    }

    // Reconstruct the actual column selection only after read() checked
    // all offsets. AUX mode bits are not the COL_* request bits.
    fn columns(&self) -> u32 {
        let mut bits = match self.mode {
            AUX_EMPTY => layout::COL_AUX_EMPTY,
            AUX_COVER => layout::COL_AUX_COVER,
            _ => 0,
        };
        if self.solo { bits |= layout::COL_AUX_SOLO; }
        if self.near != 0 { bits |= layout::COL_NEAR; }
        if self.summary.is_some() { bits |= layout::COL_SUPER; }
        if self.rows { bits |= layout::COL_ROWS; }
        bits
    }

    fn clear_columns(&self, dir: &mut DirBuf, ci: usize) {
        if self.near != 0 {
            dir.words[self.near + ci] = 0;
        }
        if self.aux != 0 {
            let offset = self.aux + AUX_WORDS * ci;
            dir.words[offset..offset + AUX_WORDS].fill(0);
        }
    }

    fn store(
        &self, dir: &mut DirBuf, ci: usize, page: &Page, e: Coarse, floor: Option<f32>,
        solo: bool,
    ) -> Result<(), Fault> {
        // vacant/withdrawn_run proved zero columns on the entire strip.
        // Each destination is visited once by this writer. No-proof cases
        // leave those zeros in place. Score eviction separately clears the
        // victim, which can already have been written in another strip.
        if ci >= dir.cells() || e.page > self.cap || !proved_bounds(e, self.lower)
            || page.valid != u64::MAX || (e.page == 0) != (e.code() == 0)
            || (solo && (!self.solo || e.page != 0 || !page.aux_solo_ok(self.mode)))
        {
            return Err(Fault::Check);
        }
        if self.near != 0 {
            // This is an independent proof over ALL outer spans, including
            // degenerate faces. A complete coarse-only entry can carry it.
            // Pool exhaustion passes None; no missing page is a witness.
            if let Some(z) = floor.filter(|&z| {
                page.empty != u64::MAX && layout::near_usable(e, z)
                    && layout::depth_read(page.min_occupied_hi)
                    && z <= page.min_occupied_hi
                    && (page.covered == 0
                        || (layout::depth_read(page.min_covered_lo) && z <= page.min_covered_lo))
            }) {
                dir.words[self.near + ci] = layout::near_encode(z);
            }
        }
        if self.aux != 0 && (e.page != 0 || solo) {
            // A solo mask is a deliberate pre-allocation decision based
            // on 64 validated cells. Exhaustion never grants this bit.
            if let Some(record) = page.aux_record(self, e, solo) {
                let offset = self.aux + AUX_WORDS * ci;
                dir.words[offset..offset + AUX_WORDS].copy_from_slice(&record);
            }
        }
        // Publish to the private DIR only after the slot is stamped.
        // set() drops the old high byte even on a page-less replacement.
        dir.set(ci, e);
        if self.rows && page.empty != 0 && layout::rows_usable(e) {
            // flush already checked this exact mask against the materialised
            // upper plane via P1 rows_justified. No page body survives here.
            let rows = page.empty_rows();
            if rows == u8::MAX
                || (rows != 0 && (dir.get(ci).page != e.page || !dir.set_rows(ci, rows)))
            {
                return Err(Fault::Check);
            }
        }
        Ok(())
    }
}

// At most one bit per tile column, independent of the number of runs.
const SUMMARY_WORDS: usize = (COARSE_AXIS_MAX as usize + 255) / 256;

/// Optional P1 tail. Coordinates here are coarse cells, never fine pixels.
/// Each record covers 4x4 cells; a partial last row retains the same bit
/// positions and leaves out-of-domain cells at state zero.
#[derive(Clone, Copy)]
struct SummaryGrid {
    base: usize,
    cw: u32,
    ch: u32,
    stride: u32,
}

impl SummaryGrid {
    fn new(base: usize, cw: u32, ch: u32) -> Self {
        Self { base, cw, ch, stride: cw.div_ceil(4) }
    }

    fn words(self) -> usize {
        SUPER_WORDS * (self.stride * self.ch.div_ceil(4)) as usize
    }

    fn offset(self, x: u32, y: u32) -> usize {
        self.base + SUPER_WORDS * (y * self.stride + x) as usize
    }

    fn clear(self, dir: &mut DirBuf, p: Rect) {
        for y in p.y0 / 4..p.y1.div_ceil(4) {
            let start = self.offset(p.x0 / 4, y);
            let end = self.offset(p.x1.div_ceil(4), y);
            dir.words[start..end].fill(0);
        }
    }

    fn silent(self, dir: &DirBuf, p: Rect) -> bool {
        (p.y0 / 4..p.y1.div_ceil(4)).all(|y| {
            let span = self.offset(p.x0 / 4, y)..self.offset(p.x1.div_ceil(4), y);
            dir.words.get(span).is_some_and(|t| t.iter().all(|&v| v == 0))
        })
    }

    fn rebuild(self, dir: &mut DirBuf, p: Rect, format: &Format) {
        for y in p.y0 / 4..p.y1.div_ceil(4) {
            for x in p.x0 / 4..p.x1.div_ceil(4) {
                self.refresh(dir, x, y, format);
            }
        }
    }

    // Exact::begin proved sorted, non-overlapping one-page rows. S6
    // accepted every run before this pass. Gaps do not authorise the
    // bounding rectangle: visit just the tiles intersecting these runs.
    fn finish_runs(self, dir: &mut DirBuf, strips: &[Rect], format: &Format) {
        let mut seen = [0u64; SUMMARY_WORDS];
        let mut row = None;
        for &rect in strips {
            let p = rect.pages();
            let y = p.y0 / 4;
            if row != Some(y) {
                seen.fill(0);
                row = Some(y);
            }
            for x in p.x0 / 4..p.x1.div_ceil(4) {
                let bit = 1u64 << (x % 64);
                let word = &mut seen[(x / 64) as usize];
                if *word & bit == 0 {
                    *word |= bit;
                    self.refresh(dir, x, y, format);
                }
            }
        }
    }

    fn refresh(self, dir: &mut DirBuf, x: u32, y: u32, format: &Format) {
        // Never merge an old extremum after a move or deletion. Clearing
        // preceded the first write, so an unsupported tile stays silent.
        if let Some(words) = self.reduce(dir, 4 * x, 4 * y, format) {
            let i = self.offset(x, y);
            dir.words[i..i + SUPER_WORDS].copy_from_slice(&words);
        }
    }

    // Independent of P1's reference reducer. Read the stored coarse words
    // only. No POOL scan, no use of near/AUX and no dependence on strip order.
    // The record stays silent when any member is malformed.
    fn reduce(
        self, dir: &DirBuf, x0: u32, y0: u32, format: &Format,
    ) -> Option<[u32; SUPER_WORDS]> {
        let mut states = 0u32;
        let mut ceiling: Option<f32> = None;
        let mut cover: Option<[f32; 2]> = None;
        // Both extrema must preserve the input bits, including signed zero.
        let max = |a: f32, b: f32| if a.total_cmp(&b).is_gt() { a } else { b };
        let min = |a: f32, b: f32| if a.total_cmp(&b).is_lt() { a } else { b };
        for y in y0..(y0 + 4).min(self.ch) {
            for x in x0..(x0 + 4).min(self.cw) {
                let e = dir.get((y * self.cw + x) as usize);
                if e.page > format.cap || (e.page == 0) != (e.code() == 0)
                    || !proved_bounds(e, format.lower) {
                    return None;
                }
                let sub = (y - y0) * 4 + (x - x0);
                states |= (e.seal & 3) << (2 * sub);
                match e.state() {
                    // An unproved neighbour cannot lend this tile an
                    // empty row, a maximum or a complete cover.
                    State::Unknown => return None,
                    State::Empty => continue,
                    State::Upper => {}
                    State::Cover => {
                        // Only actual Cover members enter the two dark bounds.
                        cover = Some(match cover {
                            Some([lo, hi]) => [min(lo, e.lo), max(hi, e.hi)],
                            None => [e.lo, e.hi],
                        });
                    }
                }
                ceiling = Some(ceiling.map_or(e.hi, |prior| max(prior, e.hi)));
            }
        }
        let top = ceiling.unwrap_or(0.0);
        let [lo, hi] = cover.unwrap_or([0.0; 2]);
        Some([top.to_bits(), lo.to_bits(), states, hi.to_bits()])
    }
}

/// Keep adjacent logical pages adjacent in the physical pool where possible.
/// The initial stack already pops in ascending order. For recycled slots,
/// search a bounded tail only, never a full-pool scan per dirty tile. Slots
/// still referenced by any generation must not be in this free list.
fn take_slot(
    pool: &mut PoolBuf, previous: Option<u32>, cap: u32, dir: &DirBuf, claims: &mut Claims<'_>,
) -> Result<Option<u32>, Fault> {
    let n = pool.free.len();
    if cap == 0 || n == 0 {
        return Ok(None);
    }
    if let Some(target) = previous.and_then(|s| s.checked_add(1)) {
        if pool.free[n - 1] != target {
            let first = n.saturating_sub(16);
            if let Some(i) = pool.free[first..].iter().rposition(|&v| v == target) {
                pool.free.swap(first + i, n - 1);
            }
        }
    }
    let slot = pool.free[n - 1];
    // The CPU mirror is authoritative for the free list. A nonzero code
    // here would mean a duplicate allocation or a stale free slot.
    if slot >= cap || !pool.slot_blank(slot) {
        return Err(Fault::Pool);
    }
    // Even a failed bitmap allocation must leave the slot on FREE.
    claims.add(dir, cap, slot)?;
    Ok(pool.alloc())
}

// A job exclusively owns the CPU mirror and the slots it took from FREE.
// Do not consult other DIRs or scan held pages to find replacement victims.
impl Format {
    fn staged_rank(&self, dir: &DirBuf, pool: &PoolBuf, slot: u32) -> Result<Rank, Fault> {
        if slot >= self.cap {
            return Err(Fault::Pool);
        }
        let p = &pool.words[slot as usize * PAGE_WORDS..][..PAGE_WORDS];
        let ci = p[P_OWNER];
        if ci as usize >= dir.cells() || p[P_CODE] == 0
            || p[P_VALID] != u32::MAX || p[P_VALID + 1] != u32::MAX
        {
            return Err(Fault::Pool);
        }
        let e = dir.get(ci as usize);
        if e.page != slot + 1 || e.code() != p[P_CODE] || e.partial() {
            return Err(Fault::Pool);
        }
        let page = Page::reduce(self.lower, |x, y| {
            let i = P_CELLS + 2 * (y * PAGE_SIDE as usize + x);
            (f32::from_bits(p[i]), f32::from_bits(p[i + 1]))
        })?;
        if page.empty == u64::MAX || page.coarse.state() != e.state()
            || page.coarse.hi.to_bits() != e.hi.to_bits()
            || page.coarse.lo.to_bits() != e.lo.to_bits()
            || (self.rows && dir.rows(ci as usize) & !page.empty_rows() != 0)
        {
            return Err(Fault::Pool);
        }
        Ok(page.score(self.day, ci))
    }

    // Both subtrees below 'at' are heaps. Move the new key down. Even a
    // malformed child can only leave a permutation of the cleanup list.
    fn sift(
        &self, dir: &DirBuf, pool: &PoolBuf, slots: &mut [u32], mut at: usize, key: Rank,
    ) -> Result<(), Fault> {
        while at < slots.len() / 2 {
            let mut child = 2 * at + 1;
            let mut low = self.staged_rank(dir, pool, slots[child])?;
            if child + 1 < slots.len() {
                let right = self.staged_rank(dir, pool, slots[child + 1])?;
                if right < low {
                    child += 1;
                    low = right;
                }
            }
            if key <= low {
                break;
            }
            slots.swap(at, child);
            at = child;
        }
        Ok(())
    }

    // Called ONLY on exhaustion. Until then the original slot order and
    // allocation path are unchanged. No slot returns to FREE during a job.
    // Cache the root across repeated rejections in the current strip.
    fn replace(
        &self, dir: &mut DirBuf, pool: &PoolBuf, dirty: &mut Dirty, weakest: &mut Option<Rank>,
        page: &Page, ci: u32,
    ) -> Result<Option<u32>, Fault> {
        let first = dirty.dropped == 0;
        dirty.dropped = dirty.dropped.checked_add(1).ok_or(Fault::Budget)?;
        let slots = &mut dirty.pages;
        if !SCORE_CAP || slots.is_empty() {
            return Ok(None);
        }
        if first {
            for at in (0..slots.len() / 2).rev() {
                let rank = self.staged_rank(dir, pool, slots[at])?;
                self.sift(dir, pool, slots, at, rank)?;
            }
        }
        let victim = slots[0];
        let old = match *weakest {
            Some(rank) => rank,
            None => self.staged_rank(dir, pool, victim)?,
        };
        let key = page.score(self.day, ci);
        if key <= old {
            *weakest = Some(old);
            return Ok(None);
        }
        // Replacing the root never changes any coarse state or bound.
        // Thus earlier SUPER tiles remain canonical, even across strips.
        self.sift(dir, pool, slots, 0, key)?;
        *weakest = None;
        let owner = (!old.1) as usize;
        let mut old_entry = dir.get(owner);
        if old_entry.page != victim + 1 || old_entry.code() == 0 {
            return Err(Fault::Pool);
        }
        old_entry.page = 0;
        old_entry.seal &= 3;
        // Keep the coarse proof but withdraw ALL row bits and the page
        // before returning the private slot to the scoring writer.
        dir.set(owner, old_entry);
        self.clear_columns(dir, owner);
        Ok(Some(victim))
    }
}

fn candidate(ticket: Ticket, dir: &DirBuf) -> Result<Format, Fault> {
    if ticket.snapshot == 0 || ticket.epoch == 0 || dir.words.len() < HEAD_WORDS
        || ticket != dir.ticket()
    {
        return Err(Fault::Snapshot);
    }
    Format::read(dir)
}

fn check_mirror(format: &Format, pool: &PoolBuf) -> Result<(), Fault> {
    if format.cap as usize > pool.words.len() / PAGE_WORDS || pool.free.len() > format.cap as usize {
        return Err(Fault::Pool);
    }
    Ok(())
}

// Full builds may start on fresh zeroed storage or P2's pre-cleared DIR.
// Neither representation certifies Empty. Local jobs require withdrawal.
fn vacant(format: &Format, dir: &DirBuf, ci: usize) -> bool {
    let base = HEAD_WORDS + layout::COARSE_WORDS * ci;
    if dir.words[base] != 0 {
        return layout::withdrawn(dir, ci);
    }
    let aux = format.aux + ci * AUX_WORDS;
    dir.words[base..base + layout::COARSE_WORDS].iter().all(|&w| w == 0)
        && (format.near == 0 || dir.words[format.near + ci] == 0)
        && (format.aux == 0 || dir.words[aux..aux + AUX_WORDS].iter().all(|&w| w == 0))
}

// Only for a bounds-checked destination on the unpublished fork. Forget
// references, rows, stamps, columns and intersecting summaries, never
// ownership. The mirror's dirty list or S6 ledger already owns cleanup.
fn reject_strip(dir: &mut DirBuf, p: Rect) {
    // Rejecting a malformed input is never authority to clip it and
    // erase a neighbouring run. Recheck all offsets on the error path.
    let Ok(format) = Format::read(dir) else { return };
    let [cw, ch] = dir.coarse_grid();
    if p.x0 >= p.x1 || p.y0 >= p.y1 || p.x1 > cw || p.y1 > ch {
        return;
    }
    // No read of a suspect page number, no new
    // retirement vector. Silence each affected tile once, before its
    // members. A tile shared with another strip stays unproved on error.
    if let Some(grid) = format.summary {
        grid.clear(dir, p);
    }
    clear_rejected_cells(dir, p, cw);
}

// Also used for writer failures, where SUPER is already clear and has
// not yet been rebuilt. All columns cover the same half-open row span.
fn clear_rejected_cells(dir: &mut DirBuf, p: Rect, cw: u32) {
    let near = dir.words[layout::H_NEAR_BASE] as usize;
    let aux = dir.words[layout::H_AUX_BASE] as usize;
    for y in p.y0..p.y1 {
        let start = (y * cw + p.x0) as usize;
        let end = start + p.w();
        for ci in start..end {
            dir.set(ci, Coarse::UNKNOWN);
        }
        if near != 0 {
            dir.words[near + start..near + end].fill(0);
        }
        if aux != 0 {
            dir.words[aux + AUX_WORDS * start..aux + AUX_WORDS * end].fill(0);
        }
    }
}

/// Optional S1 upper-only route. Accept ONLY a successful coarse_day
/// result (or a certified empty bin) from the same grant. P2 charges
/// its visits before entry. A failed fine build must never arrive here.
pub fn index_coarse_day(
    ticket: Ticket, rect: Rect, entries: &[Coarse], dir: &mut DirBuf,
    pool: &PoolBuf, dirty: &mut Dirty,
) -> Result<(), Fault> {
    let format = candidate(ticket, dir)?;
    write_coarse_day::<false>(format, rect, entries, dir, pool, dirty)
}

fn write_coarse_day<const SEEDED: bool>(
    format: Format, rect: Rect, entries: &[Coarse], dir: &mut DirBuf,
    pool: &PoolBuf, dirty: &mut Dirty,
) -> Result<(), Fault> {
    check_mirror(&format, pool)?;
    if !format.day || format.lower || format.rows || format.cap != 0 || format.near != 0
        || format.aux != 0 || format.summary.is_some()
        || dirty.pages.capacity() != 0 || dirty.retired.capacity() != 0 || dirty.dropped != 0
    {
        return Err(Fault::Check);
    }
    // Only the exclusive Writer has already checked the complete
    // disjoint schedule and seeded every destination before its first row.
    if !SEEDED {
        bounds(rect, dir.fine_grid())?;
    }
    let p = rect.pages();
    if p.w().checked_mul(p.h()) != Some(entries.len()) {
        return Err(Fault::Size);
    }
    let cw = dir.coarse_grid()[0] as usize;
    let start = p.y0 as usize * cw + p.x0 as usize;
    let index = |i: usize| start + (i / p.w()) * cw + i % p.w();
    // Validate the whole strip before exposing even a single empty state.
    for (i, e) in entries.iter().enumerate() {
        if !SEEDED && !vacant(&format, dir, index(i)) {
            reject_strip(dir, p);
            return Err(Fault::Snapshot);
        }
        if !proved_bounds(*e, false) || e.code() != 0 || e.page != 0 {
            reject_strip(dir, p);
            return Err(Fault::Check);
        }
    }
    for (i, &e) in entries.iter().enumerate() {
        dir.set(index(i), e);
    }
    dirty.coarse = Some(dirty.coarse.map_or(p, |old| old.union(p)));
    Ok(())
}

// A private, statically dispatched destination. The directory never sees
// a page reference until the backend has completed that entire page.
type Placement = Result<Option<(u32, u32)>, Fault>;

// A full Writer and a legacy one-shot call have independent lifetimes.
// Exact never embeds this storage in its own Claims.
const FULL_WORDS: usize = 16_384 / u64::BITS as usize;

enum WriterBits {
    Inline([u64; FULL_WORDS]),
    Large(Vec<u64>),
}

impl WriterBits {
    // Called once, before any reservation. Even zero slots must visit
    // the directory: a stray nonzero page there is a hard failure.
    fn seed(&mut self, dir: &DirBuf, format: &Format) -> Result<(), Fault> {
        // Both accepted byte patterns prove raw page, row mask, seal,
        // near and aux absent. Stronger than claiming slots and testing
        // that the map is zero, and also covers a zero-slot candidate.
        // Full partition + exclusive DIR prevent later strips from
        // changing future cells. Score eviction can touch only past ones.
        if !(0..dir.cells()).all(|ci| vacant(format, dir, ci)) {
            return Err(Fault::Snapshot);
        }
        let n = layout::claim_words(format.cap);
        if n > FULL_WORDS {
            *self = Self::Large(fresh_claims(format.cap)?);
        }
        // Inline starts at zero and this private method has one caller,
        // before the first reservation. No re-seed between strips.
        Ok(())
    }

    fn slice(&mut self, cap: u32) -> Result<&mut [u64], Fault> {
        let n = layout::claim_words(cap);
        match self {
            Self::Inline(words) => words.get_mut(..n).ok_or(Fault::Size),
            Self::Large(words) if words.len() == n => Ok(words.as_mut_slice()),
            Self::Large(_) => Err(Fault::Size),
        }
    }
}

#[derive(Default)]
enum Claims<'a> {
    #[default]
    Fresh,
    // Only the compatibility one-strip path may defer its first scan.
    Unseeded(&'a mut [u64]),
    Seeded(&'a mut [u64]),
    Owned(Vec<u64>),
}

impl Claims<'_> {
    // The local fork can inherit live references. Seed and check them
    // together: a page on Unknown/Empty or a missing stamp cannot be
    // legitimised merely by setting a bit. Format already checked extent.
    fn fork(dir: &DirBuf, format: &Format) -> Result<Self, Fault> {
        let cap = format.cap;
        let mut held = fresh_claims(cap)?;
        let end = dir.words[layout::H_DIR_WORDS] as usize;
        let table = dir.words.get(HEAD_WORDS..end).ok_or(Fault::Size)?;
        for entry in table.chunks_exact(layout::COARSE_WORDS) {
            let slot = layout::entry_ref(entry, cap)?;
            let e = Coarse {
                hi: f32::from_bits(entry[0]), lo: f32::from_bits(entry[1]),
                page: entry[2] & layout::PAGE_MASK, seal: entry[3],
            };
            let rows = entry[2] >> layout::ROWS_SHIFT;
            let partial = e.partial();
            // Withdrawn cells carry no proof. Preserve P1's separate
            // partial-page representation; it cannot authorise rows.
            if e.state() == State::Unknown {
                if layout::subnormal(entry[0]) || layout::subnormal(entry[1]) {
                    return Err(Fault::NonFinite);
                }
            } else if !partial && !proved_bounds(e, format.lower) {
                return Err(Fault::Check);
            }
            if partial && slot.is_none() {
                return Err(Fault::Pool);
            }
            if rows != 0 && (!format.rows || rows == 0xff || !layout::rows_usable(e))
            {
                return Err(Fault::Check);
            }
            if let Some(slot) = slot {
                if !layout::claim(&mut held, cap, slot) {
                    return Err(Fault::Pool);
                }
            }
        }
        Ok(Self::Owned(held))
    }

    fn ready(&self) -> bool {
        matches!(self, Self::Seeded(_) | Self::Owned(_))
    }

    fn withdraw(&mut self, slot: u32) {
        match self {
            Self::Seeded(bits) => layout::unclaim(bits, slot),
            Self::Owned(bits) => layout::unclaim(bits, slot),
            _ => {} // First scan will see the already withdrawn victim.
        }
    }

    // Exact owns its map across the whole authorised run list. Even
    // Owned(empty) is a completed scan. Writer seeds once for the job,
    // and one-shot calls seed lazily for all batches within a strip.
    fn ensure(&mut self, dir: &DirBuf) -> Result<&mut [u64], Fault> {
        if matches!(self, Self::Fresh) {
            let cap = *dir.words.get(layout::H_PAGE_CAP).ok_or(Fault::Size)?;
            let mut held = fresh_claims(cap)?;
            layout::claimed_slice(&dir.words, &mut held)?;
            *self = Self::Owned(held);
        } else if let Self::Unseeded(bits) = self {
            layout::claimed_slice(&dir.words, bits)?;
            let seeded = std::mem::take(bits);
            *self = Self::Seeded(seeded);
        }
        match self {
            Self::Owned(held) => Ok(held.as_mut_slice()),
            Self::Seeded(bits) => Ok(&mut **bits),
            Self::Fresh | Self::Unseeded(_) => Err(Fault::Check),
        }
    }

    fn add(&mut self, dir: &DirBuf, cap: u32, slot: u32) -> Result<(), Fault> {
        if slot >= cap {
            return Err(Fault::Pool);
        }
        if !layout::claim(self.ensure(dir)?, cap, slot) {
            return Err(Fault::Pool);
        }
        Ok(())
    }
}

trait Admission {
    fn prepare(&mut self, format: &Format, dirty: &mut Dirty) -> Result<(), Fault>;
    // Only after prepare matched this private job. Revocation is not
    // reclamation: every claimed slot must stay on its owner's list.
    fn reject_prepared(&self);
    // No unfinished run or cluster may survive a successful strip.
    fn settled(&mut self) -> Result<(), Fault> { Ok(()) }
    // Only a full build with an exclusive allocator may reorder writes.
    // Some(0) still means cluster mode, with no page admissions left.
    fn cluster_budget(&self) -> Option<usize> {
        None
    }
    fn reserve_cluster(&mut self, format: &Format, cis: &[u32]) -> Result<bool, Fault> {
        self.reserve_run(format, cis.len())
    }
    // true means the next count single writes are guaranteed contiguous.
    // false must be side-effect free. Never retry a failed partial write.
    fn reserve_run(&mut self, _format: &Format, _count: usize) -> Result<bool, Fault> {
        Ok(false)
    }
    fn place(
        &mut self, format: &Format, dir: &mut DirBuf, dirty: &mut Dirty, ci: u32, page: &Page,
        body: &Body, claims: &mut Claims<'_>,
    ) -> Placement;
}

struct Mirror<'a> {
    pool: &'a mut PoolBuf,
    grant: Option<&'a super::dirty::Ticket>,
    previous: Option<u32>,
    weakest: Option<Rank>,
    clusters: bool,
    // Whole local grants may contain fewer cells than one four-slot run.
    // This bounds capacity requests only. S6 still authorises each write.
    list_limit: usize,
    // Original charged cells, not the diminishing remaining run count.
    list_cap: usize,
}

impl<'a> Mirror<'a> {
    fn new(pool: &'a mut PoolBuf) -> Self {
        Self {
            pool, grant: None, previous: None, weakest: None, clusters: false,
            list_limit: layout::SLOT_LIMIT as usize,
            list_cap: layout::SLOT_LIMIT as usize,
        }
    }

    // Called before taking the first real slot. The job owns FREE
    // exclusively. Its length only decreases; scoring reuses an ID.
    // Bound the entire job without another pass over the source planes.
    fn prepare_ids(&self, pages: &mut Vec<u32>, cells: usize) -> Result<(), Fault> {
        let old = pages.capacity();
        let used = pages.len();
        let limit = self.list_limit.min(cells);
        if used >= limit || limit > self.list_cap || old > self.list_cap {
            return Err(Fault::Pool);
        }
        if used < old {
            return Ok(());
        }
        let count = self.pool.free.len().min(limit - used);
        let target = used.checked_add(count).ok_or(Fault::Size)?;
        if count == 0 || target > self.list_cap {
            return Err(Fault::Pool);
        }
        // The normal path starts with Dirty::default(). Even an imported
        // shorter compatibility list must fit old + new during growth.
        let bound = payload::<u32>(self.list_cap)?;
        let prior = payload::<u32>(old)?;
        let peak = bound.checked_add(bound.saturating_sub(4)).ok_or(Fault::Size)?;
        let fits = |n| -> Result<bool, Fault> {
            let bytes = payload::<u32>(n)?;
            Ok(bytes <= bound && prior.checked_add(bytes).ok_or(Fault::Size)? <= peak)
        };
        if !fits(target)? {
            return Err(Fault::Budget);
        }
        pages.try_reserve_exact(count).map_err(|_| Fault::Budget)?;
        if !fits(pages.capacity())? || pages.capacity() < target {
            return Err(Fault::Budget);
        }
        Ok(())
    }
}

impl Admission for Mirror<'_> {
    fn reject_prepared(&self) {
        if let Some(ticket) = self.grant {
            let _ = ticket.reject_build();
        }
    }

    // The Whole route has no ledger callback. Bound writers still check
    // revocation at the same page-less tile and strip boundaries.
    fn settled(&mut self) -> Result<(), Fault> {
        if self.grant.is_some_and(|g| !g.live()) {
            return Err(Fault::Snapshot);
        }
        Ok(())
    }

    fn cluster_budget(&self) -> Option<usize> {
        self.clusters.then_some(self.pool.free.len())
    }

    fn prepare(&mut self, format: &Format, dirty: &mut Dirty) -> Result<(), Fault> {
        self.settled()?;
        check_mirror(format, self.pool)?;
        self.list_cap = self.list_cap.min(format.cap as usize);
        self.list_limit = self.list_limit.min(self.list_cap);
        if dirty.pages.capacity() > self.list_cap
            || (self.grant.is_some() && dirty.retired.capacity() != 0) {
            return Err(Fault::Budget);
        }
        if dirty.pages.len() > self.list_limit {
            return Err(Fault::Pool);
        }
        self.previous = dirty.pages.last().copied();
        Ok(())
    }

    fn reserve_run(&mut self, format: &Format, count: usize) -> Result<bool, Fault> {
        self.settled()?;
        if !(2..=RUN_MAX).contains(&count) || count > self.pool.free.len() || SCORE_CAP {
            return Ok(false);
        }
        // Prefer the already ordered top of stack. A recycled tail may
        // contain a short consecutive interval in a different permutation.
        // Never walk the entire pool or move slots outside this window.
        let free = &self.pool.free;
        let n = free.len();
        let tail = n.saturating_sub(16);
        let first = free[n - 1];
        let ready = first < format.cap && (0..count).all(|i| free[n - 1 - i] == first + i as u32);
        let start = if ready {
            first
        } else {
            let Some(&start) = free[tail..].iter().rev().find(|&&s| {
                s < format.cap && (1..count).all(|i| free[tail..].contains(&(s + i as u32)))
            }) else { return Ok(false) };
            start
        };
        if start + count as u32 > format.cap
            || !(0..count).all(|i| self.pool.slot_blank(start + i as u32))
        {
            return Err(Fault::Pool);
        }
        if !ready {
            let free = &mut self.pool.free;
            for i in 0..count {
                let pos = free[tail..n - i].iter()
                    .rposition(|&slot| slot == start + i as u32).ok_or(Fault::Pool)?;
                free.swap(tail + pos, n - 1 - i);
            }
        }
        // take_slot must not move a different neighbour onto this run.
        self.previous = None;
        Ok(true)
    }

    fn place(
        &mut self, format: &Format, dir: &mut DirBuf, dirty: &mut Dirty, ci: u32, page: &Page,
        body: &Body, claims: &mut Claims<'_>,
    ) -> Placement {
        self.settled()?;
        // No strip-sized reservation for empty or coarse-only output.
        // Make the cleanup record infallible BEFORE taking a free slot.
        // A scored replacement reuses its existing list entry.
        if !self.pool.free.is_empty() {
            self.prepare_ids(&mut dirty.pages, dir.cells())?;
        }
        let slot = match take_slot(self.pool, self.previous, format.cap, dir, claims)? {
            Some(slot) => {
                dirty.pages.push(slot);
                slot
            }
            None => {
                let Some(slot) = format.replace(dir, self.pool, dirty, &mut self.weakest, page, ci)?
                else { return Ok(None) };
                // replace withdrew the only previous reference.
                claims.withdraw(slot);
                claims.add(dir, format.cap, slot)?;
                slot
            }
        };
        let code = self.pool.write(slot, ci, page.valid, &body.hi, &body.lo);
        // Never translate a short mirror or a rejected write into a drop.
        // Keep the private cleanup record even if the stamp is invalid.
        if code == 0 || code >= layout::CODE_LIMIT {
            return Err(Fault::Pool);
        }
        self.previous = Some(slot);
        Ok(Some((slot + 1, code)))
    }
}

fn check_direct(format: &Format, dirty: &Dirty, words: usize) -> Result<(), Fault> {
    if SCORE_CAP || !dirty.pages.is_empty() || !dirty.retired.is_empty() {
        return Err(Fault::Check);
    }
    // S6 alone owns staged IDs. An empty but allocated second list
    // would still be a live payload with no Direct reservation.
    if dirty.pages.capacity() != 0 || dirty.retired.capacity() != 0 {
        return Err(Fault::Budget);
    }
    if (format.cap as usize).checked_mul(PAGE_WORDS) != Some(words) {
        return Err(Fault::Pool);
    }
    Ok(())
}

fn ledger_fault(err: super::dirty::Error) -> Fault {
    use super::dirty::Error;
    match err {
        Error::Stale => Fault::Snapshot,
        Error::Allocation => Fault::Budget,
        _ => Fault::Pool,
    }
}

// Neither destination can supply a stamp or choose the slot. S6 is
// the sole allocator even for the one-shot P1 PageSink adapter.
enum Destination<'job, 'page> {
    Page(&'job mut dyn FnMut(u32) -> Option<&'page mut [u32]>),
    Pool(&'job mut dyn layout::PageSink),
}

struct LedgerRuns<'job, 'page> {
    plan: &'job super::dirty::Plan,
    ledger: &'job mut super::dirty::SlotLedger,
    clusters: bool,
    // Single-page and cluster adapters cannot inherit a row-run grant.
    runs: bool,
    pool_words: usize,
    destination: Destination<'job, 'page>,
}

impl Admission for LedgerRuns<'_, '_> {
    fn reject_prepared(&self) {
        let _ = self.plan.reject_build();
    }

    fn cluster_budget(&self) -> Option<usize> {
        (self.clusters && self.plan.all()).then(|| self.ledger.free_count())
    }

    fn reserve_cluster(&mut self, _: &Format, cis: &[u32]) -> Result<bool, Fault> {
        self.ledger.reserve_cluster(self.plan, cis).map_err(ledger_fault)
    }

    fn prepare(&mut self, format: &Format, dirty: &mut Dirty) -> Result<(), Fault> {
        check_direct(format, dirty, self.pool_words)?;
        // P2 Paths::bits. The original source must have a pinned route.
        // There is no accepted Quad witness. Local always writes singles.
        let bits = self.plan.paths().ok_or(Fault::Snapshot)?.selected;
        let runs = bits & 4 != 0;
        let cluster = bits & (1 << 11) != 0;
        if bits >> 12 != 0 || bits & (3 << 4) != 0 || bits & 1 == 0 || (runs && cluster)
            || (bits & 2 != 0) != format.rows
            || (!self.plan.all() && (runs || cluster))
            || cluster != self.clusters || runs != self.runs
            || self.ledger.page_cap() != format.cap
            || !self.plan.matches_backend(format.columns(), true, runs)
        {
            return Err(Fault::Snapshot);
        }
        self.settled()
    }

    fn settled(&mut self) -> Result<(), Fault> {
        // Read-only even for a zero-member tile. Never call this in the
        // middle of a reserved run: write_with checks each member there.
        self.ledger.check_writer(self.plan).map_err(ledger_fault)
    }

    fn reserve_run(&mut self, _: &Format, count: usize) -> Result<bool, Fault> {
        self.ledger.reserve_run(self.plan, count).map_err(ledger_fault)
    }

    fn place(
        &mut self, format: &Format, dir: &mut DirBuf, dirty: &mut Dirty, ci: u32, page: &Page,
        body: &Body, claims: &mut Claims<'_>,
    ) -> Placement {
        let dst = &mut self.destination;
        // The ledger owns a FREE -> STAGING transition before invoking
        // us. Check the private DIR before lending even one writable word.
        // The claim lives only inside this candidate; it is never a lease.
        let mut claimed = None;
        let mut refusal = None;
        let before = self.ledger.staged_count();
        let written = self.ledger.write_with(self.plan, ci, page.valid, &body.hi, &body.lo, |slot, code| {
            if let Err(fault) = claims.add(dir, format.cap, slot) {
                refusal = Some(fault);
                return false;
            }
            claimed = Some((slot + 1, code));
            match dst {
                Destination::Page(map) => {
                    let Some(words) = map(slot).filter(|s| s.len() == PAGE_WORDS) else {
                        return false;
                    };
                    let mut sink = layout::SliceSink { words };
                    layout::write_page_to(&mut sink, 1, 0, code, ci, page.valid, &body.hi, &body.lo)
                }
                Destination::Pool(sink) => layout::write_page_to(
                    &mut **sink, format.cap, slot, code, ci, page.valid, &body.hi, &body.lo,
                ),
            }
        });
        if let Some(fault) = refusal {
            return Err(fault);
        }
        let added = self.ledger.staged_count().checked_sub(before);
        match (written.map_err(ledger_fault)?, claimed, added) {
            (Some(pair), Some(expected), Some(1)) if pair == expected => Ok(Some(pair)),
            (None, None, Some(0)) => {
                dirty.dropped = dirty.dropped.checked_add(1).ok_or(Fault::Budget)?;
                Ok(None)
            }
            _ => Err(Fault::Pool),
        }
    }
}

/// Kept for the R17 reference caller only. A numerical stamp and an
/// arbitrary writer cannot establish ownership, even on an empty band.
/// Call Writer::direct or index_strip_ledger with the actual S6 grant.
#[allow(unused_variables)]
pub fn index_strip_direct(
    ticket: Ticket, rect: Rect, hi: &[f32], lo: &[f32], all_min: Option<&[f32]>,
    dir: &mut DirBuf, pool_words: usize, policy: &Policy, dirty: &mut Dirty,
    write: impl FnMut(u32, u64, &[f32; PAGE_CELLS], &[f32; PAGE_CELLS])
        -> Result<Option<(u32, u32)>, Fault>,
) -> Result<(), Fault> {
    Err(Fault::Snapshot)
}

/// A ready-to-use S6/P1 adapter for P2. The caller owns one ledger per
/// physical allocation and must have successfully begun this plan. Neither
/// the dirty list nor a short physical mapping can supply additional slots.
pub fn index_strip_ledger(
    plan: &super::dirty::Plan, rect: Rect, hi: &[f32], lo: &[f32], all_min: Option<&[f32]>,
    dir: &mut DirBuf, ledger: &mut super::dirty::SlotLedger, sink: &mut dyn layout::PageSink,
    policy: &Policy, dirty: &mut Dirty,
) -> Result<(), Fault> {
    if !plan.all() {
        return Err(Fault::Snapshot);
    }
    let ticket = plan_ticket(plan, dir, rect)?;
    let cap = ledger.page_cap();
    let words = (cap as usize).checked_mul(PAGE_WORDS).ok_or(Fault::Pool)?;
    let physical = sink.sink_words();
    if physical < 4 || physical > u32::MAX as usize
        || layout::slot_bound(&dir.words, physical)? != cap
    {
        return Err(Fault::Pool);
    }
    let target = LedgerRuns {
        plan, ledger, pool_words: words, clusters: false, runs: false,
        destination: Destination::Pool(sink),
    };
    let result = commit::<1>(ticket, rect, hi, lo, all_min, dir, target, policy, dirty);
    finish_direct_strip(plan, dir, rect, result)
}

// Full Plan adapters only. A successful commit established the bounds.
// An earlier error may have refused an arbitrary rectangle before entry.
fn finish_direct_strip(
    plan: &super::dirty::Plan, dir: &mut DirBuf, rect: Rect, result: Result<(), Fault>,
) -> Result<(), Fault> {
    result?;
    if !plan.ticket().live() {
        reject_strip(dir, rect.pages());
        return Err(Fault::Snapshot);
    }
    Ok(())
}

fn plan_ticket(plan: &super::dirty::Plan, dir: &DirBuf, rect: Rect) -> Result<Ticket, Fault> {
    if !plan.all() && !plan.allows_strip(rect) {
        return Err(Fault::Snapshot);
    }
    target_ticket(plan, dir)
}

fn target_ticket(plan: &super::dirty::Plan, dir: &DirBuf) -> Result<Ticket, Fault> {
    use super::layout::{H_DX, H_DY, H_SUN, H_U, H_V};

    let ticket = plan.layout_ticket();
    // Even a page-less result changes the coarse certificate. Check the
    // whole local run before handing any page to the physical allocator.
    if !plan.ticket().live() || dir.words.len() < HEAD_WORDS
        || ticket != dir.ticket() || layout::abi_agree(&[plan.abi(), dir.abi()]).is_none()
    {
        return Err(Fault::Snapshot);
    }
    // Compare the exact source projection, including both signs of zero.
    // commit also validates the raw header, grid, columns and policy.
    let projection = plan.key().inputs.projection;
    let w = &dir.words;
    let triple = |i: usize| [w[i], w[i + 1], w[i + 2]];
    if projection.sun != triple(H_SUN)
        || projection.axes != [triple(H_U), triple(H_V)]
        || projection.origin != [w[H_U + 3], w[H_V + 3]]
        || projection.pitch != [w[H_DX], w[H_DY]]
        || projection.fine != dir.fine_grid()
    {
        return Err(Fault::Snapshot);
    }
    Ok(ticket)
}

const ROW_WORDS: usize = (COARSE_AXIS_MAX as usize + 63) / 64;

// P2 prioritises the camera band. Do not sort its dispatch list. One
// transient bit per coarse row proves an exact disjoint full partition.
fn full_partition(grid: [u32; 2], strips: &[Rect]) -> Result<(), Fault> {
    let rows = grid[1] / PAGE_SIDE;
    if strips.is_empty() || strips.len() > rows as usize {
        return Err(Fault::Grid);
    }
    let mut covered = [0u64; ROW_WORDS];
    let mut count = 0;
    for &rect in strips {
        bounds(rect, grid)?;
        if rect.x0 != 0 || rect.x1 != grid[0] {
            return Err(Fault::Grid);
        }
        for y in rect.y0 / PAGE_SIDE..rect.y1 / PAGE_SIDE {
            if !layout::claim(&mut covered, rows, y) {
                return Err(Fault::Grid);
            }
            count += 1;
        }
    }
    if count != rows {
        return Err(Fault::Grid);
    }
    Ok(())
}

// Addresses only catch accidental changes of checkout during one job.
// The same exclusive DIR, partition, live grant and S6 leases are required.
#[derive(Clone, Copy, PartialEq, Eq)]
struct FullRoute {
    owner: usize,
    dirty: usize,
    gain: u32,
    runs: bool,
    cluster: bool,
    floor: bool,
    coarse_day: bool,
}

/// Zero fine pages. Direct must still prove ownership via its real ledger.
pub enum DuskPool<'p> {
    Whole(&'p mut PoolBuf),
    Direct(&'p mut super::dirty::SlotLedger),
}

/// P2's sole committer. Worker planes are lent synchronously, in the
/// original dispatch order. No map can be supplied by another writer.
#[must_use]
pub struct Writer<'a> {
    dir: &'a mut DirBuf,
    strips: &'a [Rect],
    target: Option<Target<'a>>,
    empty: Option<EmptyBand<'a>>,
    next: usize,
    ticket: Ticket,
    direct: bool,
    grant: Option<super::dirty::Ticket>,
    format: Format,
    bits: WriterBits,
    pool_id: Option<super::dirty::DirectOwner>,
    route: Option<FullRoute>,
    staged: usize,
    dropped: u32,
    stopped: bool,
}

/// Only this type owns the finished words between run and end. No
/// mutation or publication is possible before the independent frame
/// inputs match. The optional exported map stays private to this job.
#[must_use]
pub struct FullSeal {
    private: DirBuf,
    grant: Option<super::dirty::Ticket>,
    exported: Option<usize>,
}

// P2 can move the Job but must not exchange its allocation with another
// direction's equal-looking bitmap. An empty slice has no storage identity.
// The address is never read through and never substitutes for either gate.
fn claim_storage(words: &[u64]) -> usize {
    if words.is_empty() { 0 } else { words.as_ptr() as usize }
}

impl FullSeal {
    pub fn validate(
        self, dir: &mut DirBuf, pool_words: usize, sun: V, ticket: Ticket, abi: u32,
    ) -> Result<(), Fault> {
        self.complete(dir, pool_words, sun, ticket, abi, None)
    }

    /// The job owns the map, not a new scratch borrower. Even a zero-word
    /// export has to pass the same strong ticket and sealed-directory gates.
    pub fn validate_into(
        self, dir: &mut DirBuf, pool_words: usize, sun: V, ticket: Ticket, abi: u32,
        plan: &super::dirty::Plan, held: &mut [u64],
    ) -> Result<(), Fault> {
        let result = self.complete(dir, pool_words, sun, ticket, abi, Some((plan, &mut *held)));
        if result.is_err() {
            held.fill(0);
        }
        result
    }

    fn complete(
        mut self, dir: &mut DirBuf, pool_words: usize, sun: V, ticket: Ticket, abi: u32,
        export: Option<(&super::dirty::Plan, &mut [u64])>,
    ) -> Result<(), Fault> {
        // Only the empty destination left by finish may receive the DIR.
        // P2 checks its live handle and base generation independently.
        let grant = self.grant.as_ref().ok_or(Fault::Snapshot)?;
        if !dir.words.is_empty() || self.private.ticket() != ticket
            || self.exported != export.as_ref().map(|(_, held)| claim_storage(held))
            || !grant.live() || grant.layout_ticket() != ticket
        {
            return Err(Fault::Snapshot);
        }
        // The structural seal cannot authenticate its own light, ABI or
        // pool. Check P2's actual inputs against the immutable words.
        // These are all external parameters of P1's validate_gate.
        let words = &self.private.words;
        if abi != self.private.abi() || !layout::abi_known(abi) {
            return Err(Fault::Magic);
        }
        if (0..3).any(|i| words[layout::H_SUN + i] != sun[i].to_bits()) {
            return Err(Fault::Sun);
        }
        // P2 passes a logical zero for a zero-page pool. A caller
        // supplying the physical placeholder must supply all four words.
        if (1..4).contains(&pool_words) {
            return Err(Fault::Pool);
        }
        let frame = [
            ticket.snapshot, ticket.epoch,
            u32::try_from(words.len()).map_err(|_| Fault::Size)?,
            u32::try_from(pool_words).map_err(|_| Fault::Pool)?,
        ];
        if !layout::frame_fits_abi(words, frame, abi) {
            return Err(Fault::Pool);
        }
        if let Some((plan, held)) = export {
            if !plan.all() || !grant.same(plan.ticket()) || plan.abi() != abi {
                return Err(Fault::Snapshot);
            }
            // Reconcile every slot, including unused tail bits, in place.
            // P1 restores the exact set from the still-private sealed DIR.
            self.private.verify_claims(pool_words, sun, ticket, abi, held)?;
        }
        if !grant.live() {
            return Err(Fault::Snapshot);
        }
        dir.words = std::mem::take(&mut self.private.words);
        self.grant = None;
        Ok(())
    }
}

impl Drop for FullSeal {
    fn drop(&mut self) {
        // Abandoned between run and end, or rejected by the external gate.
        // Never release pages here. The owner still has its cleanup list.
        if let Some(ticket) = &self.grant {
            let _ = ticket.reject_build();
        }
    }
}

impl Drop for Writer<'_> {
    fn drop(&mut self) {
        // On success finish has already moved the words into FullSeal.
        // On any other exit poison only the private header. Keep all
        // slot references and both owners' cleanup records undisturbed.
        if let Some(magic) = self.dir.words.get_mut(layout::H_MAGIC) {
            *magic = 0;
        }
        if let Some(ticket) = &self.grant {
            let _ = ticket.reject_build();
        }
    }
}

impl<'a> Writer<'a> {
    /// Only for the immutable 16K Whole recipe. The inline array never changes
    /// representation between seed and seal. Report payload, not stack RSS.
    pub(super) fn measured_inline(&self) -> Option<u64> {
        match &self.bits {
            WriterBits::Inline(words) if self.format.cap == 16384 && !self.direct
                && self.next == self.strips.len() && !self.stopped =>
                Some(std::mem::size_of_val(words) as u64),
            _ => None,
        }
    }
    pub fn begin(
        ticket: Ticket, dir: &'a mut DirBuf, strips: &'a [Rect], direct: bool,
    ) -> Result<Self, Fault> {
        let format = candidate(ticket, dir)?;
        let mut writer = Self {
            dir, strips, target: None, empty: None, next: 0, ticket, direct, grant: None, format,
            bits: WriterBits::Inline([0; FULL_WORDS]), pool_id: None,
            route: None, staged: 0, dropped: 0, stopped: true,
        };
        if direct && SCORE_CAP {
            return Err(Fault::Check);
        }
        full_partition(writer.dir.fine_grid(), strips)?;
        // One scan before the first reservation, including a zero-slot
        // build. A live or partially populated fork belongs to Exact.
        if writer.dir.words[layout::H_PAGES_USED] != 0 {
            return Err(Fault::Snapshot);
        }
        writer.bits.seed(writer.dir, &format)?;
        writer.stopped = false;
        Ok(writer)
    }

    /// Bind before dispatch. Only a matching target becomes our grant.
    /// A failed attempt must not revoke a foreign plan passed by mistake.
    pub fn bind_target(
        &mut self, plan: &'a super::dirty::Plan, source: Option<&'a Indexed<'a>>,
    ) -> Result<(), Fault> {
        let open = !self.stopped;
        self.stopped = true;
        if !open || self.next != 0 || self.target.is_some() || self.grant.is_some() {
            return Err(Fault::Snapshot);
        }
        self.target = Some(Target::bind(plan, source, self.dir, &self.format,
            self.strips, true, self.direct)?);
        self.grant = Some(plan.ticket().clone());
        self.stopped = false;
        Ok(())
    }

    /// Arm one call to whole/direct with two zero-length planes. A
    /// duplicate, stale or misplaced receipt poisons the writer.
    pub fn arm_empty(&mut self, band: EmptyBand<'a>) -> Result<(), Fault> {
        let open = !self.stopped;
        self.stopped = true;
        if !open || self.empty.is_some() || self.strips.get(self.next) != Some(&band.rect)
            || !self.target.is_some_and(|target| target.owns(&band))
        {
            return Err(Fault::Snapshot);
        }
        self.empty = Some(band);
        self.stopped = false;
        Ok(())
    }

    // Mark stopped before every fallible step. Only a completed commit
    // with matching accounting advances the cursor and reopens the gate.
    fn enter(&mut self, direct: bool, rect: Rect) -> Result<(), Fault> {
        if self.stopped {
            return Err(Fault::Snapshot);
        }
        self.stopped = true;
        if direct != self.direct || self.strips.get(self.next) != Some(&rect)
            || self.dir.ticket() != self.ticket || self.target.is_none()
            || !self.grant.as_ref().is_some_and(|t| t.live())
        {
            return Err(Fault::Snapshot);
        }
        Ok(())
    }

    fn submit(
        &mut self, rect: Rect, hi: &[f32], lo: &[f32], all_min: Option<&[f32]>,
        sink: impl Admission, policy: &Policy, dirty: &mut Dirty,
        owner: usize, runs: bool, cluster: bool,
    ) -> Result<(), Fault> {
        let route = FullRoute {
            owner, dirty: &*dirty as *const Dirty as usize, gain: policy.min_gain.to_bits(),
            runs, cluster, floor: all_min.is_some(), coarse_day: false,
        };
        if self.format.near != 0 && all_min.is_none() {
            return Err(Fault::Size);
        }
        if *self.route.get_or_insert(route) != route || dirty.dropped != self.dropped
            || !dirty.retired.is_empty() || (!self.direct && dirty.pages.len() != self.staged)
        {
            return Err(Fault::Snapshot);
        }
        if (cluster && runs) || (SCORE_CAP && (cluster || runs)) {
            return Err(Fault::Check);
        }
        let empty = self.empty.take();
        let target = self.target.ok_or(Fault::Snapshot)?;
        if !target.permits(rect, runs, cluster) || (self.format.near != 0) != all_min.is_some()
            || empty.as_ref().is_some_and(|p| !target.owns(p))
        {
            return Err(Fault::Snapshot);
        }
        // A short reborrow of the same seeded storage. Never attach a
        // self-reference to a movable Writer or reseed on the first page.
        let mut claims = Claims::Seeded(self.bits.slice(self.format.cap)?);
        if cluster || (runs && !SCORE_CAP) {
            commit_prepared::<RUN_MAX, false, true>(
                self.format, rect, hi, lo, all_min, self.dir, sink, policy, dirty, &mut claims, empty,
            )
        } else {
            commit_prepared::<1, false, true>(
                self.format, rect, hi, lo, all_min, self.dir, sink, policy, dirty, &mut claims, empty,
            )
        }
    }

    fn advance(&mut self, dirty: &Dirty, staged: usize) -> Result<(), Fault> {
        // enter admitted this exact strip and submit has already written
        // it. A late accounting failure must not wait for Writer::drop.
        let grant = self.grant.as_ref().ok_or(Fault::Snapshot)?;
        let live = grant.live();
        if !live || staged < self.staged || staged > self.format.cap as usize
            || (self.direct && (!dirty.pages.is_empty() || !dirty.retired.is_empty()))
        {
            let _ = grant.reject_build();
            reject_strip(self.dir, self.strips[self.next].pages());
            return Err(if live { Fault::Pool } else { Fault::Snapshot });
        }
        self.staged = staged;
        self.dropped = dirty.dropped;
        self.next += 1;
        self.stopped = false;
        Ok(())
    }

    /// S1 build_coarse_only_charged submits only after FrozenFaces::visit
    /// completed and the direction was charged. Borrow the one reduced row
    /// in place. Never mix this route with dense or zero-plane strips.
    pub(super) fn coarse_day(
        &mut self, rect: Rect, entries: &[Coarse], pool: &PoolBuf, dirty: &mut Dirty,
    ) -> Result<(), Fault> {
        self.enter(false, rect)?;
        let target = self.target.ok_or(Fault::Snapshot)?;
        let route = FullRoute {
            owner: pool as *const PoolBuf as usize, dirty: &*dirty as *const Dirty as usize,
            gain: 0, runs: false, cluster: false, floor: false, coarse_day: true,
        };
        if target.source.is_some() || self.empty.is_some() || !target.permits(rect, false, false)
            || target.plan.paths().map(|p| p.selected) != Some(0)
            || !pool.words.is_empty() || !pool.free.is_empty()
            || *self.route.get_or_insert(route) != route
        {
            return Err(Fault::Snapshot);
        }
        // enter matched the next original rect. No other route or writer
        // can modify an unvisited row, even on the zero-page path.
        write_coarse_day::<true>(self.format, rect, entries, self.dir, pool, dirty)?;
        self.advance(dirty, 0)
    }

    /// Opt-in, complete S2 reduction before the first band. No parallel
    /// plane queue, second directory, fine pool or CSR in this route.
    /// Preserve the caller's peak even when the last source check fails.
    pub fn coarse_dusk(
        &mut self, req: &super::dirty::Upload, actual: super::dirty::AsStamp, points: &[V],
        rows: u32, grant: Option<u64>, peak: &mut u64, mut pool: DuskPool<'_>,
        policy: &Policy, dirty: &mut Dirty,
    ) -> Result<([u64; 2], lower::DuskCoarseBytes), Fault> {
        let open = !self.stopped;
        self.stopped = true;
        let target = self.target.ok_or(Fault::Snapshot)?;
        if !open || self.next != 0 || self.route.is_some() || self.empty.is_some()
            || target.source.is_some() || !target.plan.ticket().same(req.ticket())
            || !req.live() || self.format.day || !self.format.lower || self.format.cap != 0
            || self.direct != matches!(&pool, DuskPool::Direct(_))
        {
            return Err(Fault::Snapshot);
        }
        match &pool {
            DuskPool::Whole(p) if !p.words.is_empty() || !p.free.is_empty() => return Err(Fault::Pool),
            DuskPool::Direct(l) => l.check_writer(target.plan).map_err(ledger_fault)?,
            _ => {}
        }
        let strips = self.strips;
        let flags = self.dir.words[layout::H_FLAGS];
        let columns = self.format.columns();
        let ticket = self.ticket;
        let mut rejected = false;
        let receipt = lower::raster_dusk_coarse_charged(
            target.plan, req, actual, points, rows, flags, columns, strips, grant, peak,
            |rect, hi, lo, floor| {
                // No retry after a partial callback, even if the producer
                // attempts to continue. A dense empty band needs the same
                // live source as a band with real coverage.
                if rejected || !req.live() {
                    rejected = true;
                    return Err(Fault::Snapshot);
                }
                self.stopped = false;
                let result = match &mut pool {
                    DuskPool::Whole(p) => self.whole(ticket, rect, hi, lo, floor,
                        &mut **p, policy, dirty, target.runs, target.cluster),
                    DuskPool::Direct(l) => self.direct(target.plan, rect, hi, lo, floor,
                        0, policy, dirty, &mut **l, target.runs, target.cluster, |_| None),
                };
                self.stopped = true;
                rejected = result.is_err();
                result
            },
        )?;
        if rejected || self.next != strips.len() || !req.live() || !target.plan.ticket().live() {
            return Err(Fault::Snapshot);
        }
        if receipt.0.iter().any(|&n| n > MAX_VISITS.min(super::upload::DIRECTION_BUDGET)) {
            return Err(Fault::Budget);
        }
        self.stopped = false;
        Ok(receipt)
    }

    pub fn whole(
        &mut self, ticket: Ticket, rect: Rect, hi: &[f32], lo: &[f32], all_min: Option<&[f32]>,
        pool: &mut PoolBuf, policy: &Policy, dirty: &mut Dirty, runs: bool, cluster: bool,
    ) -> Result<(), Fault> {
        self.enter(false, rect)?;
        if ticket != self.ticket {
            return Err(Fault::Snapshot);
        }
        let owner = pool.words.as_ptr() as usize;
        let grant = self.target.map(|t| t.plan.ticket());
        let sink = Mirror { grant, clusters: cluster, ..Mirror::new(pool) };
        self.submit(rect, hi, lo, all_min, sink, policy, dirty, owner, runs, cluster)?;
        self.advance(dirty, dirty.pages.len())
    }

    pub fn direct<'p>(
        &mut self, plan: &super::dirty::Plan, rect: Rect, hi: &[f32], lo: &[f32],
        all_min: Option<&[f32]>, pool_words: usize, policy: &Policy, dirty: &mut Dirty,
        ledger: &mut super::dirty::SlotLedger, runs: bool, cluster: bool,
        mut destination: impl FnMut(u32) -> Option<&'p mut [u32]>,
    ) -> Result<(), Fault> {
        self.enter(true, rect)?;
        if !plan.all() || (cluster && !plan.allows_cluster())
            || !self.grant.as_ref().is_some_and(|g| g.same(plan.ticket()))
            || ledger.staged_count() != self.staged
        {
            return Err(Fault::Snapshot);
        }
        if !self.pool_id.get_or_insert_with(|| ledger.owner()).matches(ledger) {
            return Err(Fault::Snapshot);
        }
        let owner = &*ledger as *const super::dirty::SlotLedger as usize;
        // Single slots also pass through LedgerRuns: the first claim
        // happens inside S6's reservation, before mapping the destination.
        let sink = LedgerRuns {
            plan, ledger: &mut *ledger, pool_words, clusters: cluster, runs,
            destination: Destination::Page(&mut destination),
        };
        let result = self.submit(rect, hi, lo, all_min, sink, policy, dirty, owner, runs, cluster);
        finish_direct_strip(plan, self.dir, rect, result)?;
        self.advance(dirty, ledger.staged_count())
    }

    pub fn finish(self) -> Result<FullSeal, Fault> {
        self.seal(None)
    }

    /// P2 can supply already charged, private storage for the resulting
    /// slots. The output is provisional until FullSeal::validate_into succeeds.
    /// It never authorizes publication, writes or early retirement.
    pub fn finish_into(self, held: &mut [u64]) -> Result<FullSeal, Fault> {
        let result = self.seal(Some(&mut *held));
        if result.is_err() {
            held.fill(0);
        }
        result
    }

    fn seal(mut self, held: Option<&mut [u64]>) -> Result<FullSeal, Fault> {
        if self.stopped || self.next != self.strips.len() || self.route.is_none()
            || self.dir.ticket() != self.ticket || self.empty.is_some()
            || self.target.is_none() || self.grant.is_none()
            || self.pool_id.is_some() != self.direct
            || self.grant.as_ref().is_some_and(|g| !g.live())
        {
            return Err(Fault::Snapshot);
        }
        // Finish the expensive structural check inside the scratch loan.
        // Only the separately charged, job-owned output may cross end.
        // Full coverage was checked before the first reservation. No
        // schedule order (including camera-first) can split this pass.
        if let Some(grid) = self.format.summary {
            grid.rebuild(self.dir, Rect { x0: 0, y0: 0, x1: grid.cw, y1: grid.ch }, &self.format);
        }
        let bits = self.bits.slice(self.format.cap)?;
        // P1 consumes bits while checking the table bijection. Do not
        // reconstruct it from DIR in a second pass or share the live map.
        let exported = held.as_deref().map(claim_storage);
        if let Some(out) = held {
            if out.len() != bits.len() {
                return Err(Fault::Size);
            }
            out.copy_from_slice(bits);
        }
        let words = (self.format.cap as usize).checked_mul(PAGE_WORDS).ok_or(Fault::Size)?;
        let used = if exported.is_some() {
            // Exactly the structural part of P1 seal_validated. This DIR
            // stays inaccessible in FullSeal. Only validate_into can move
            // it out, after P1 verify_claims runs the entire value gate
            // with the caller's frame and the job's actual exported bits.
            // Keep BOTH slot reconciliations: the second input is mutable
            // outside this receipt and may differ even at the same address.
            self.dir.seal_claims(words, bits)?
        } else {
            // No exported bits, hence no verify_claims at end.
            let abi = self.dir.abi();
            let sun: V = std::array::from_fn(|i| f32::from_bits(self.dir.words[layout::H_SUN + i]));
            self.dir.seal_validated(words, sun, self.ticket, abi, bits)?
        };
        if used as usize != self.staged {
            return Err(Fault::Pool);
        }
        if self.grant.as_ref().is_some_and(|g| !g.live()) {
            return Err(Fault::Snapshot);
        }
        let private = DirBuf { words: std::mem::take(&mut self.dir.words) };
        Ok(FullSeal { private, grant: self.grant.take(), exported })
    }
}

/// The interrupted state is also the default and the state during writes.
/// Only a successful return from S6 may reopen a job or mark it complete.
#[derive(Clone, Copy, Default, PartialEq, Eq)]
enum Progress {
    #[default]
    Stopped,
    Restamp,
    Open,
    Complete,
}

/// Borrow P2's ordered dispatch list and optionally the next empty
/// run's grant. S6 consumes Exact in finish_exact even for zero runs.
#[must_use]
#[derive(Default)]
pub struct Exact<'a> {
    strips: &'a [Rect],
    target: Option<Target<'a>>,
    empty: Option<EmptyBand<'a>>,
    next: usize,
    remaining_pages: usize,
    binding: Option<ExactBinding>,
    claims: Claims<'a>,
    staged: usize,
    dropped: u32,
    progress: Progress,
}

struct ExactBinding {
    ticket: Ticket,
    direct: bool,
    list_cap: usize,
    pool_id: Option<super::dirty::DirectOwner>,
    format: Format,
    header: [u32; HEAD_WORDS],
    // Guard the scratch bitmap against accidental changes of backing
    // storage. Neither address can authorise a page or advance a cursor.
    directory: usize,
    words: usize,
    mirror: Option<usize>,
    gain: Option<u32>,
}

impl ExactBinding {
    fn same_fork(&self, dir: &DirBuf) -> bool {
        dir.words.len() == self.words
            && dir.words.as_ptr() as usize == self.directory
            && dir.words.get(..HEAD_WORDS) == Some(&self.header[..])
    }
}

#[derive(Clone, Copy)]
enum LocalSource<'a> {
    Whole(Ticket, usize),
    Direct(&'a super::dirty::Plan),
}

impl<'a> Exact<'a> {
    /// Called once on a private fork after S6 prepare_local. No busy
    /// worker, cancellation path or empty job may fabricate completion.
    pub fn begin(
        ticket: Ticket, strips: &'a [Rect], dir: &DirBuf, direct: bool,
    ) -> Result<Self, Fault> {
        let format = candidate(ticket, dir)?;
        if direct && SCORE_CAP {
            return Err(Fault::Check);
        }
        // Format checked the old header count against capacity. Only
        // Claims determines the actual post-withdrawal occupancy.
        let grid = dir.fine_grid();
        let mut previous: Option<Rect> = None;
        let mut remaining_pages = 0usize;
        for &rect in strips {
            bounds(rect, grid)?;
            // A gap is legitimate. Adjacent pieces of one row should
            // have been a single maximal run, even at a 2x2 boundary.
            if rect.y1 - rect.y0 != PAGE_SIDE || previous.is_some_and(|p| {
                rect.y0 < p.y0 || (rect.y0 == p.y0 && rect.x0 <= p.x1)
            }) {
                return Err(Fault::Grid);
            }
            remaining_pages = remaining_pages.checked_add(rect.w() / PAGE_SIDE as usize)
                .ok_or(Fault::Grid)?;
            previous = Some(rect);
        }
        let binding = ExactBinding {
            ticket,
            direct,
            list_cap: remaining_pages.min(format.cap as usize),
            pool_id: None,
            format,
            header: dir.words[..HEAD_WORDS].try_into().map_err(|_| Fault::Size)?,
            directory: dir.words.as_ptr() as usize,
            words: dir.words.len(),
            mirror: None,
            gain: None,
        };
        // Explicit restamp: no allocation and no search for free pages.
        // For a nonempty list even a zero-capacity table must contain no
        // surviving references. Check P1 entry_ref even with zero bits.
        let (claims, progress) = if strips.is_empty() {
            (Claims::default(), Progress::Restamp)
        } else {
            (Claims::fork(dir, &format)?, Progress::Open)
        };
        Ok(Self {
            strips, remaining_pages, binding: Some(binding), claims, progress, ..Self::default()
        })
    }

    /// Bind the complete withdrawn set once, including the explicit
    /// zero-run restamp. Each write still needs Local's active window.
    pub fn bind_target(
        &mut self, plan: &'a super::dirty::Plan, source: Option<&'a Indexed<'a>>, dir: &DirBuf,
    ) -> Result<(), Fault> {
        let state = self.progress;
        self.interrupt();
        let b = self.binding.as_ref().ok_or(Fault::Snapshot)?;
        if !matches!(state, Progress::Open | Progress::Restamp) || self.next != 0
            || self.target.is_some() || !b.same_fork(dir) || b.ticket != plan.layout_ticket()
        {
            return Err(Fault::Snapshot);
        }
        self.target = Some(Target::bind(plan, source, dir, &b.format,
            self.strips, false, b.direct)?);
        self.progress = state;
        Ok(())
    }

    /// No receipt on a restamp, no wildcard rectangle and no advance
    /// here. S6 still has to open this exact run under the same ticket.
    pub fn arm_empty(&mut self, band: EmptyBand<'a>) -> Result<(), Fault> {
        let open = self.progress == Progress::Open;
        self.interrupt();
        if !open || self.empty.is_some() || self.strips.get(self.next) != Some(&band.rect)
            || !self.target.is_some_and(|t| t.owns(&band))
        {
            return Err(Fault::Snapshot);
        }
        self.empty = Some(band);
        self.progress = Progress::Open;
        Ok(())
    }

    /// For cancellation or a raster failure outside submit. This also
    /// invalidates an otherwise complete job before the first seal.
    pub fn interrupt(&mut self) {
        self.progress = Progress::Stopped;
    }

    fn completed(&self) -> Option<&ExactBinding> {
        // Target retains the original immutable Plan through finish_exact.
        // A second Ticket clone in the Direct branch would name the same
        // S6 state. Keep the independent physical owner witness instead.
        let plan = self.target?.plan;
        let binding = self.binding.as_ref()?;
        if self.next != self.strips.len() || self.remaining_pages != 0 || self.empty.is_some()
            || !plan.ticket().live() || plan.layout_ticket() != binding.ticket || plan.all()
        {
            return None;
        }
        // Zero capacity still has Some(empty bitmap) on a real run.
        // Only Local::finish_exact can authorise a zero-run restamp.
        let wrote = !self.strips.is_empty();
        if binding.pool_id.is_some() != (wrote && binding.direct)
            || binding.mirror.is_some() != (wrote && !binding.direct)
        {
            return None;
        }
        match (self.progress, self.strips.is_empty(), self.claims.ready()) {
            (Progress::Restamp, true, false) | (Progress::Complete, false, true) => Some(binding),
            _ => None,
        }
    }

    /// S6 passes the ORIGINAL run count, not the remaining count. S6
    /// independently proves live authority over every ID (including none).
    pub fn matches_local(&self, ticket: Ticket, dir: &DirBuf, direct: bool, runs: usize) -> bool {
        self.completed().is_some_and(|binding| {
            self.next == runs && binding.ticket == ticket && binding.direct == direct
                && binding.same_fork(dir)
        })
    }

    /// Legacy standalone completion can only discard the map. It cannot
    /// advance Local, even for a zero-run restamp.
    pub fn finish(self) -> Result<(), Fault> {
        self.finish_claims().map(drop)
    }

    fn finish_claims(self) -> Result<Option<Vec<u64>>, Fault> {
        let cap = self.completed().ok_or(Fault::Snapshot)?.format.cap;
        match (self.progress, self.claims) {
            (Progress::Restamp, Claims::Fresh) => Ok(None),
            (Progress::Complete, Claims::Owned(bits)) if bits.len() == layout::claim_words(cap)
                && self.staged <= cap as usize => Ok(Some(bits)),
            _ => Err(Fault::Check),
        }
    }

    fn submit(
        &mut self, local: &mut super::dirty::Local, source: LocalSource<'_>,
        rect: Rect, hi: &[f32], lo: &[f32],
        floor: Option<&[f32]>, dir: &mut DirBuf, sink: impl Admission,
        policy: &Policy, dirty: &mut Dirty,
    ) -> Result<(), Fault> {
        // A failed page can already own a staging lease. Never retry it
        // or continue with a different strip of the damaged candidate.
        let open = self.progress == Progress::Open;
        self.interrupt();
        if !open {
            return Err(Fault::Snapshot);
        }
        let binding = self.binding.as_mut().ok_or(Fault::Snapshot)?;
        let expected = self.strips.get(self.next) == Some(&rect)
            && local.ticket() == binding.ticket && local.direct() == binding.direct
            && binding.direct == matches!(source, LocalSource::Direct(_))
            && (binding.direct || self.staged == dirty.pages.len())
            && (binding.format.near == 0 || floor.is_some())
            && self.dropped == dirty.dropped;
        // Split field borrows before borrowing Local exclusively. No
        // reference into Local or into the directory crosses submit.
        let claims = &mut self.claims;
        let empty = self.empty.take();
        let target = self.target;
        let mut wrote = false;
        // S6 checks the next authorised run before invoking this closure.
        // Keep our gate inside it so a mismatch also fails the S6 job.
        // S6 can still reject a cancelled ticket after the final write.
        let result = local.submit(dir, rect, |dir| {
            let gain = policy.min_gain.to_bits();
            let bound = target.ok_or(Fault::Snapshot)?;
            if !expected || !binding.same_fork(dir)
                || !bound.permits(rect, false, false)
                || (binding.format.near != 0) != floor.is_some()
                || empty.as_ref().is_some_and(|p| !bound.owns(p))
                || *binding.gain.get_or_insert(gain) != gain
            {
                return Err(Fault::Snapshot);
            }
            let ticket = match source {
                LocalSource::Whole(ticket, ptr) => {
                    if *binding.mirror.get_or_insert(ptr) != ptr {
                        return Err(Fault::Snapshot);
                    }
                    ticket
                }
                LocalSource::Direct(plan) if !plan.all() && bound.plan.ticket().same(plan.ticket())
                    => binding.ticket,
                LocalSource::Direct(_) => return Err(Fault::Snapshot),
            };
            if ticket != binding.ticket {
                return Err(Fault::Snapshot);
            }
            commit_prepared::<1, true, true>(
                binding.format, rect, hi, lo, floor, dir, sink, policy, dirty, claims, empty,
            )?;
            wrote = true;
            if let LocalSource::Direct(plan) = source {
                if !plan.ticket().live() {
                    return Err(Fault::Snapshot);
                }
            }
            Ok(())
        });
        if let Err(fault) = result {
            // A revocation can still deny the private write. Never
            // scrub a rectangle denied before entry.
            if wrote {
                reject_strip(dir, rect.pages());
            }
            return Err(fault);
        }
        if !wrote || !target.is_some_and(|t| t.plan.ticket().live()) {
            if wrote {
                reject_strip(dir, rect.pages());
            }
            return Err(Fault::Snapshot);
        }
        let next = self.next + 1;
        let left = self.remaining_pages.checked_sub(rect.w() / PAGE_SIDE as usize);
        let (remaining, progress) = match (next == self.strips.len(), left) {
            (true, Some(0)) => (0, Progress::Complete),
            (false, Some(n)) if n > 0 => (n, Progress::Open),
            _ => {
                if let Some(t) = target {
                    let _ = t.plan.reject_build();
                }
                reject_strip(dir, rect.pages());
                return Err(Fault::Check);
            }
        };
        // No failed Local submission can reach the reduction. Every
        // changed cell is now present, even in a tile shared by four rows.
        if progress == Progress::Complete {
            if let Some(grid) = binding.format.summary {
                grid.finish_runs(dir, self.strips, &binding.format);
            }
        }
        self.remaining_pages = remaining;
        self.next = next;
        if !binding.direct {
            self.staged = dirty.pages.len();
        }
        self.dropped = dirty.dropped;
        self.progress = progress;
        Ok(())
    }
}

// S6 owns the trait and independently verifies the authorised set. It
// may only consume the exact job's owned map, never Writer's short loan.
impl super::dirty::ExactSeal for Exact<'_> {
    fn seal(
        self, ticket: Ticket, dir: &DirBuf, direct: bool, runs: usize,
    ) -> Result<Option<Vec<u64>>, Fault> {
        if !self.matches_local(ticket, dir, direct, runs) {
            return Err(Fault::Snapshot);
        }
        self.finish_claims()
    }
}

/// P2 passes exactly one S6 prepare_local run after withdrawing the
/// entire closure on a private fork. A Ticket alone carries no ID set.
pub fn index_strip_exact(
    exact: &mut Exact<'_>, local: &mut super::dirty::Local,
    ticket: Ticket, rect: Rect, hi: &[f32], lo: &[f32], all_min: Option<&[f32]>,
    dir: &mut DirBuf, pool: &mut PoolBuf, policy: &Policy, dirty: &mut Dirty,
) -> Result<(), Fault> {
    let source = LocalSource::Whole(ticket, pool.words.as_ptr() as usize);
    // At most one fresh slot per still-authorised cell. Already-consumed
    // coarse-only cells cannot contribute spare capacity to a later run.
    let Some(list_limit) = exact.staged.checked_add(exact.remaining_pages) else {
        exact.interrupt();
        return Err(Fault::Size);
    };
    let grant = exact.target.map(|t| t.plan.ticket());
    let list_cap = exact.binding.as_ref().map_or(0, |b| b.list_cap);
    let mirror = Mirror { grant, list_limit, list_cap, ..Mirror::new(pool) };
    exact.submit(local, source, rect, hi, lo, all_min, dir, mirror, policy, dirty)
}

/// Direct keeps all leases in the S6 ledger, including on failure.
pub fn index_strip_direct_exact<'a>(
    exact: &mut Exact<'_>, local: &mut super::dirty::Local,
    plan: &super::dirty::Plan, rect: Rect, hi: &[f32], lo: &[f32],
    all_min: Option<&[f32]>, dir: &mut DirBuf, pool_words: usize, policy: &Policy,
    dirty: &mut Dirty, ledger: &mut super::dirty::SlotLedger,
    mut destination: impl FnMut(u32) -> Option<&'a mut [u32]>,
) -> Result<(), Fault> {
    // Even a run with no fine requests belongs to the same job and
    // physical ledger. The numeric layout ticket alone is insufficient.
    if !exact.target.is_some_and(|t| t.plan.ticket().same(plan.ticket()))
        || !plan.ticket().live() || plan.all() || ledger.staged_count() != exact.staged
        || !exact.binding.as_mut().is_some_and(|b| {
            b.direct && b.ticket == plan.layout_ticket()
                && b.pool_id.get_or_insert_with(|| ledger.owner()).matches(ledger)
        })
    {
        exact.interrupt();
        return Err(Fault::Snapshot);
    }
    let sink = LedgerRuns {
        plan, ledger: &mut *ledger, pool_words, clusters: false, runs: false,
        destination: Destination::Page(&mut destination),
    };
    exact.submit(local, LocalSource::Direct(plan), rect, hi, lo, all_min, dir, sink, policy, dirty)?;
    // Each write was accounted inside place. Never use the empty Whole
    // cleanup list for Direct, nor retain another copy of S6's slot list.
    exact.staged = ledger.staged_count();
    Ok(())
}

/// Full builds only. Local grants must enter via Local::submit.
/// P2 supplies only the named private slot, never a whole-pool slice.
pub fn index_strip_direct_runs<'a>(
    plan: &super::dirty::Plan, rect: Rect, hi: &[f32], lo: &[f32], all_min: Option<&[f32]>,
    dir: &mut DirBuf, pool_words: usize, policy: &Policy, dirty: &mut Dirty,
    ledger: &mut super::dirty::SlotLedger,
    mut destination: impl FnMut(u32) -> Option<&'a mut [u32]>,
) -> Result<(), Fault> {
    if !plan.all() {
        return Err(Fault::Snapshot);
    }
    let ticket = plan_ticket(plan, dir, rect)?;
    let sink = LedgerRuns {
        plan, ledger, pool_words, clusters: false, runs: true, destination: Destination::Page(&mut destination),
    };
    let result = commit::<RUN_MAX>(ticket, rect, hi, lo, all_min, dir, sink, policy, dirty);
    // Even a pure Empty strip can lose its authority during construction.
    finish_direct_strip(plan, dir, rect, result)
}

/// R8. The plan and slot ledger must belong to this one physical pool.
/// A local edit cannot reserve a cluster or rewrite an unrelated page.
pub fn index_strip_direct_clusters<'a>(
    plan: &super::dirty::Plan, rect: Rect, hi: &[f32], lo: &[f32], all_min: Option<&[f32]>,
    dir: &mut DirBuf, pool_words: usize, policy: &Policy, dirty: &mut Dirty,
    ledger: &mut super::dirty::SlotLedger,
    mut destination: impl FnMut(u32) -> Option<&'a mut [u32]>,
) -> Result<(), Fault> {
    let ticket = plan_ticket(plan, dir, rect)?;
    if !plan.all() || !plan.allows_cluster() {
        return Err(Fault::Snapshot);
    }
    let sink = LedgerRuns {
        plan, ledger, pool_words, clusters: true, runs: false, destination: Destination::Page(&mut destination),
    };
    let result = commit::<RUN_MAX>(ticket, rect, hi, lo, all_min, dir, sink, policy, dirty);
    finish_direct_strip(plan, dir, rect, result)
}

/// P2 selects this entry only for a full Whole build. A score heap can
/// change winners after the strip and cannot use prefix admission.
pub fn index_strip_clusters(
    ticket: Ticket, rect: Rect, hi: &[f32], lo: &[f32], all_min: Option<&[f32]>,
    dir: &mut DirBuf, pool: &mut PoolBuf, policy: &Policy, dirty: &mut Dirty,
) -> Result<(), Fault> {
    if SCORE_CAP {
        return Err(Fault::Check);
    }
    let sink = Mirror { clusters: true, ..Mirror::new(pool) };
    commit::<RUN_MAX>(ticket, rect, hi, lo, all_min, dir, sink, policy, dirty)
}

/// Whole, full rebuild only. Local edits use index_strip_exact.
pub fn index_strip_runs(
    ticket: Ticket, rect: Rect, hi: &[f32], lo: &[f32], all_min: Option<&[f32]>,
    dir: &mut DirBuf, pool: &mut PoolBuf, policy: &Policy, dirty: &mut Dirty,
) -> Result<(), Fault> {
    if SCORE_CAP {
        return commit::<1>(ticket, rect, hi, lo, all_min, dir, Mirror::new(pool), policy, dirty);
    }
    commit::<RUN_MAX>(ticket, rect, hi, lo, all_min, dir, Mirror::new(pool), policy, dirty)
}

/// Both mirror entry points take the ticket of the source request, never one
/// reconstructed from the destination directory. Only P2 owns retirement.
pub fn index_strip(
    ticket: Ticket, rect: Rect, hi: &[f32], lo: &[f32], dir: &mut DirBuf,
    pool: &mut PoolBuf, policy: &Policy, dirty: &mut Dirty,
) -> Result<(), Fault> {
    commit::<1>(ticket, rect, hi, lo, None, dir, Mirror::new(pool), policy, dirty)
}

pub fn index_strip_with_min(
    ticket: Ticket, rect: Rect, hi: &[f32], lo: &[f32], all_min: &[f32],
    dir: &mut DirBuf, pool: &mut PoolBuf, policy: &Policy, dirty: &mut Dirty,
) -> Result<(), Fault> {
    commit::<1>(ticket, rect, hi, lo, Some(all_min), dir, Mirror::new(pool), policy, dirty)
}

struct Pending {
    ci: u32,
    page: Page,
    base: usize,
}

// Kept only during synchronous commit. P2 owns the planes and cannot
// recycle them while the strip or any of its pages is being consumed.
struct Strip<'a> {
    rect: Rect,
    cw: u32,
    lower: bool,
    hi: &'a [f32],
    lo: &'a [f32],
    floor: Option<&'a [f32]>,
}

impl Strip<'_> {
    fn read(&self, x: u32, y: u32) -> Result<Pending, Fault> {
        // The caller visits only rect.pages(). Both planes and their
        // stride were checked before admission, including odd last runs.
        let width = self.rect.w();
        let base = (y * PAGE_SIDE - self.rect.y0) as usize * width
            + (x * PAGE_SIDE - self.rect.x0) as usize;
        // +inf is the untouched all-caster minimum. -inf is the worker
        // failure marker, even beside two apparently empty planes. Check
        // it here, before demand can drop the page or skip the near word.
        // A tiny finite minimum is a valid reduction input, never a hint.
        if self.near(base).is_some_and(|v| v != f32::INFINITY && !reduction_depth(v)) {
            return Err(Fault::NonFinite);
        }
        let page = Page::reduce(self.lower, |dx, dy| {
            let i = base + dy * width + dx;
            (self.hi[i], self.lo[i])
        })?;
        Ok(Pending { ci: y * self.cw + x, page, base })
    }

    // No per-item copy of the optional coarse column. The compact index
    // is relative to the strip, not the global DIR or the physical slot.
    fn near(&self, base: usize) -> Option<f32> {
        let floor = self.floor?;
        let side = PAGE_SIDE as usize;
        let width = self.rect.w();
        let local = (base / width / side) * (width / side) + (base % width) / side;
        Some(floor[local])
    }
}

// Exactly one pair of planes shared by all members of a batch. Even on
// an upper-only build the original lo plane was validated by reduce().
struct Body {
    hi: [f32; PAGE_CELLS],
    lo: [f32; PAGE_CELLS],
}

impl Body {
    fn gather(&mut self, strip: &Strip<'_>, item: &Pending, rows: bool) -> Result<(), Fault> {
        let side = PAGE_SIDE as usize;
        let width = strip.rect.w();
        for y in 0..side {
            let start = item.base + y * width;
            let out = y * side;
            self.hi[out..out + side].copy_from_slice(&strip.hi[start..start + side]);
            if strip.lower {
                self.lo[out..out + side].copy_from_slice(&strip.lo[start..start + side]);
            }
        }
        let page = &item.page;
        if page.valid != u64::MAX || page.empty == u64::MAX {
            return Err(Fault::Check);
        }
        if rows && page.empty != 0
            && !layout::rows_justified(page.empty_rows(), page.valid, &self.hi)
        {
            return Err(Fault::Check);
        }
        Ok(())
    }
}

// Row is the original admission path. In a cluster, every member has
// already won admission; fragmentation can only affect its slot.
#[derive(Clone, Copy)]
enum Batch {
    Row,
    Cluster { reserved: bool },
}

fn flush(
    pending: &mut [Option<Pending>], strip: &Strip<'_>, format: &Format, dir: &mut DirBuf,
    dirty: &mut Dirty, sink: &mut impl Admission, claims: &mut Claims<'_>, batch: Batch,
) -> Result<(), Fault> {
    let n = pending.len();
    if n == 0 || n > RUN_MAX || (SCORE_CAP && n > 1) {
        return Err(Fault::Check);
    }
    // First finish ALL writes and validate the run. No early row hint
    // can survive a broken promise on page two, three or four.
    let contiguous = match batch {
        Batch::Row => n >= 2 && n <= format.cap as usize && sink.reserve_run(format, n)?,
        Batch::Cluster { reserved } => reserved,
    };
    let mut body = Body { hi: [UNKNOWN[0]; PAGE_CELLS], lo: [EMPTY[1]; PAGE_CELLS] };
    let mut next = None;
    for item in pending.iter_mut() {
        let item = item.as_mut().ok_or(Fault::Check)?;
        let ci = item.ci;
        // Freshly reduced, still private. A previous flush may never
        // supply the address for an exhausted or failed replacement.
        if item.page.coarse.page != 0 || item.page.coarse.code() != 0 {
            return Err(Fault::Check);
        }
        body.gather(strip, item, format.rows)?;
        match sink.place(format, dir, dirty, ci, &item.page, &body, claims)? {
            Some((number, code)) => {
                if number == 0 || number > format.cap || code == 0 || code >= layout::CODE_LIMIT
                    || next.is_some_and(|(owner, slot)| {
                        slot != number || (matches!(batch, Batch::Row) && owner != ci)
                    })
                {
                    return Err(Fault::Pool);
                }
                if contiguous {
                    next = Some((ci + 1, number + 1));
                }
                // The pending coarse entry itself can carry the result.
                // Do not expose any of these words to DIR until the last
                // promised page and all the physical addresses succeeded.
                item.page.coarse.page = number;
                item.page.coarse.seal |= code << 2;
            }
            // A broken promise may follow a partial write. Do not retry.
            None if contiguous || matches!(batch, Batch::Cluster { .. }) => return Err(Fault::Pool),
            None => {}
        }
    }
    // Publish references and row hints only in the private directory.
    // Ordinary exhaustion retains the coarse bound alone.
    for slot in pending.iter_mut() {
        let item = slot.as_ref().ok_or(Fault::Check)?;
        let e = item.page.coarse;
        let near = if e.page == 0 { None } else { strip.near(item.base) };
        format.store(dir, item.ci as usize, &item.page, e, near, false)?;
        *slot = None;
    }
    Ok(())
}

// The strip may start or end in the middle of a world-aligned tile.
// Work only from immutable, already rasterized planes in this strip.
fn write_clusters(
    p: Rect, mut free: usize, strip: &Strip<'_>,
    policy: &Policy, pending: &mut [Option<Pending>], format: &Format, dir: &mut DirBuf,
    dirty: &mut Dirty, sink: &mut impl Admission, claims: &mut Claims<'_>,
) -> Result<(), Fault> {
    if pending.len() != RUN_MAX || free > format.cap as usize || SCORE_CAP {
        return Err(Fault::Check);
    }
    let [cw, ch] = dir.coarse_grid();
    for by in ((p.y0 & !1)..p.y1).step_by(2) {
        // The original winners in these rows are the first F eligible
        // cells, top row first. Each row is still visited left to right.
        // Only a tight two-row band needs a count of its top row. Stop
        // as soon as the bottom row cannot win any slot.
        let mut quota = [free; 2];
        if free != 0 && free < 2 * p.w() && by >= p.y0 && by + 1 < p.y1 {
            let mut top = 0;
            for x in p.x0..p.x1 {
                let page = strip.read(x, by)?.page;
                if page.demand(format, policy) == Demand::Fine {
                    top += 1;
                    if top == free {
                        break;
                    }
                }
            }
            quota = [top, free - top];
        }
        for bx in ((p.x0 & !1)..p.x1).step_by(2) {
            let members = layout::cluster_members(bx, by, cw, ch);
            let mut want = 0u8;
            let mut n = 0;
            for (corner, member) in members.iter().enumerate() {
                let x = bx + (corner as u32 & 1);
                let y = by + (corner as u32 >> 1);
                if x < p.x0 || x >= p.x1 || y < p.y0 || y >= p.y1 {
                    continue;
                }
                let item = strip.read(x, y)?;
                if *member != Some(item.ci) {
                    return Err(Fault::Grid);
                }
                let demand = item.page.demand(format, policy);
                let refine = demand == Demand::Fine;
                let remaining = &mut quota[corner >> 1];
                if refine && *remaining != 0 {
                    *remaining -= 1;
                    want |= 1 << corner;
                    pending[n] = Some(item);
                    n += 1;
                    continue;
                }
                // A rejected refinement is a real budget drop even if a
                // later top-row winner still has its physical slot free.
                let near = if refine {
                    dirty.dropped = dirty.dropped.checked_add(1).ok_or(Fault::Budget)?;
                    None
                } else {
                    strip.near(item.base)
                };
                format.store(dir, item.ci as usize, &item.page, item.page.coarse, near,
                    demand == Demand::Solo)?;
            }
            if n == 0 {
                // No place() call will check this tile. Require a live
                // owner even when quota or geometry admitted no pages.
                sink.settled()?;
                continue;
            }
            free = free.checked_sub(n).ok_or(Fault::Pool)?;
            let run = layout::cluster_run(want);
            if run.count as usize != n {
                return Err(Fault::Check);
            }
            let mut cis = [0u32; RUN_MAX];
            for (corner, &offset) in run.offset.iter().enumerate() {
                if offset == layout::CLUSTER_NONE {
                    continue;
                }
                let i = offset as usize;
                let ci = members[corner].ok_or(Fault::Grid)?;
                if i >= n || pending[i].as_ref().map(|item| item.ci) != Some(ci) {
                    return Err(Fault::Check);
                }
                cis[i] = ci;
            }
            let reserved = n > 1 && sink.reserve_cluster(format, &cis[..n])?;
            if reserved || n <= 2 {
                flush(&mut pending[..n], strip, format, dir, dirty, sink, claims, Batch::Cluster { reserved })?;
            } else {
                // No slots were acquired. Try each occupied half once.
                // A second miss uses singles in the same compact order.
                let mut start = 0;
                for half in layout::cluster_halves(want) {
                    let count = half.count_ones() as usize;
                    let end = start + count;
                    if count == 0 || count > 2 || end > n {
                        return Err(Fault::Check);
                    }
                    let reserved = count == 2 && sink.reserve_cluster(format, &cis[start..end])?;
                    flush(&mut pending[start..end], strip, format, dir, dirty, sink, claims,
                        Batch::Cluster { reserved })?;
                    start = end;
                }
                if start != n {
                    return Err(Fault::Check);
                }
            }
        }
        if sink.cluster_budget() != Some(free) {
            return Err(Fault::Pool);
        }
    }
    Ok(())
}

fn commit<const N: usize>(
    ticket: Ticket, rect: Rect, hi: &[f32], lo: &[f32], floor: Option<&[f32]>,
    dir: &mut DirBuf, sink: impl Admission, policy: &Policy, dirty: &mut Dirty,
) -> Result<(), Fault> {
    let format = candidate(ticket, dir)?;
    if layout::claim_words(format.cap) == FULL_WORDS {
        return commit_fixed::<N>(format, rect, hi, lo, floor, dir, sink, policy, dirty);
    }
    commit_prepared::<N, false, false>(
        format, rect, hi, lo, floor, dir, sink, policy, dirty, &mut Claims::default(), None,
    )
}

// Keep the fixed bitmap out of zero-capacity, Exact and general-cap
// call frames. The same serial writer lends it to every placement.
#[inline(never)]
fn commit_fixed<const N: usize>(
    format: Format, rect: Rect, hi: &[f32], lo: &[f32], floor: Option<&[f32]>,
    dir: &mut DirBuf, sink: impl Admission, policy: &Policy, dirty: &mut Dirty,
) -> Result<(), Fault> {
    let mut bits = [0u64; FULL_WORDS];
    let mut claims = Claims::Unseeded(&mut bits);
    commit_prepared::<N, false, false>(
        format, rect, hi, lo, floor, dir, sink, policy, dirty, &mut claims, None,
    )
}

// Dense output is still accepted from every R21 worker. Nominally
// empty, zero-filled or unfinished planes cannot authorize this path.
// Exact sentinel words on BOTH complete planes are sufficient even if
// a valid segment contained faces that missed the requested rectangle.
// Retain the proved prefix if a later row is mixed. The planes are
// aligned and sized by plane_sizes before entry, including Exact cuts.
fn dense_empty_rows(p: Rect, hi: &[f32], lo: &[f32], floor: Option<&[f32]>) -> u32 {
    let same = |values: &[f32], word: f32| {
        values.iter().all(|v| v.to_bits() == word.to_bits())
    };
    let width = p.w();
    let cells = width * PAGE_CELLS;
    for row in 0..p.h() {
        let base = row * cells;
        let at = row * width;
        if !same(&hi[base..base + cells], EMPTY[0])
            || !same(&lo[base..base + cells], EMPTY[1])
            || floor.is_some_and(|z| !same(&z[at..at + width], f32::INFINITY))
        {
            return row as u32;
        }
    }
    p.h() as u32
}

// Called only inside the regular commit transaction, with dimensions,
// authority, columns and every destination already checked. No page
// claim or release here. Keep the normal end gate and failure scrub.
fn store_empty(
    dir: &mut DirBuf, p: Rect, cw: u32, sink: &mut impl Admission, cap: u32,
) -> Result<(), Fault> {
    let free = sink.cluster_budget();
    if free.is_some_and(|n| n > cap as usize || SCORE_CAP) {
        return Err(Fault::Pool);
    }
    let empty = Coarse { hi: EMPTY[0], lo: EMPTY[1], page: 0, seal: State::Empty as u32 };
    // Only the canonical constant may bypass Format::store. The survey
    // above never delivers a depth from a worker through this branch.
    if !proved_bounds(empty, false) {
        return Err(Fault::Check);
    }
    for y in p.y0..p.y1 {
        for x in p.x0..p.x1 {
            // Visit once per intersecting 2x2 tile, including odd edges.
            if free.is_some() && (y == p.y0 || y % 2 == 0) && (x == p.x0 || x % 2 == 0) {
                sink.settled()?;
            }
            dir.set((y * cw + x) as usize, empty);
        }
    }
    if sink.cluster_budget() != free {
        return Err(Fault::Pool);
    }
    Ok(())
}

fn commit_prepared<const N: usize, const EXACT: bool, const DEFER: bool>(
    format: Format, rect: Rect, hi: &[f32], lo: &[f32], floor: Option<&[f32]>,
    dir: &mut DirBuf, mut sink: impl Admission, policy: &Policy, dirty: &mut Dirty,
    claims: &mut Claims<'_>, empty: Option<EmptyBand<'_>>,
) -> Result<(), Fault> {
    // DEFER means Writer or Exact checked the immutable partition and
    // matched the next rect. Exact also holds the Local write window.
    if EXACT && (N != 1 || !claims.ready() || sink.cluster_budget().is_some()) {
        return Err(Fault::Check);
    }
    if let Some(proof) = &empty {
        if !DEFER || proof.rect != rect || proof.plan.all() == EXACT
            || !hi.is_empty() || !lo.is_empty() || floor.is_some_and(|v| !v.is_empty())
        {
            return Err(Fault::Size);
        }
    } else if DEFER {
        plane_sizes(rect, hi.len(), lo.len(), floor.map(|f| f.len()))?;
    } else {
        shape(rect, dir.fine_grid(), hi.len(), lo.len(), floor.map(|f| f.len()))?;
    }
    if !fin(policy.min_gain) || policy.min_gain < 0.0 {
        return Err(Fault::NonFinite);
    }
    // A foreign ledger must not even trigger a stale-entry scrub.
    sink.prepare(&format, dirty)?;
    let p = rect.pages();
    let cw = dir.coarse_grid()[0];
    // No partial writes if a destination still carries an old proof.
    if EXACT {
        let run = layout::PageRun { cy: p.y0, x0: p.x0, x1: p.x1 };
        // S6 withdrew the complete closure once. No earlier piece of
        // this job may have silently reinstated a tile shared with us.
        if format.summary.is_some_and(|g| !g.silent(dir, p))
            || !layout::withdrawn_run(dir, run)
        {
            sink.reject_prepared();
            reject_strip(dir, p);
            return Err(Fault::Snapshot);
        }
    } else if !DEFER {
        for y in p.y0..p.y1 {
            for x in p.x0..p.x1 {
                if !vacant(&format, dir, (y * cw + x) as usize) {
                    sink.reject_prepared();
                    reject_strip(dir, p);
                    return Err(Fault::Snapshot);
                }
            }
        }
    }
    // A strip can cut a 4x4 group on any edge. Withdraw its whole old
    // summary before changing even the first member. Failed writes leave
    // the group cleared, including old extrema from unaffected neighbours.
    // P1 also accepts a canonical reduction over unaffected neighbours.
    // Keep even that record silent until this writer has finished.
    if !EXACT {
        if let Some(grid) = format.summary {
            grid.clear(dir, p);
        }
    }
    let mut write = || -> Result<(), Fault> {
        let first = if empty.is_some() { p.y1 } else {
            p.y0 + dense_empty_rows(p, hi, lo, floor)
        };
        if first > p.y0 {
            store_empty(dir, Rect { y1: first, ..p }, cw, &mut sink, format.cap)?;
            if first == p.y1 {
                return Ok(());
            }
        }
        // Only trim the iteration window. Preserve the original strip
        // origin for addressing, accounting, rollback and SUPER.
        let p = Rect { y0: first, ..p };
        // Raster workers may finish out of order. Only the job owner
        // commits, in stable strip order, with row-major admission here.
        let mut pending: [Option<Pending>; N] = std::array::from_fn(|_| None);
        let strip = Strip {
            // Even a legacy caller supplying an unused column may not
            // hide a worker failure. Format::store controls emission.
            rect, cw, lower: format.lower, hi, lo, floor,
        };
        if let Some(free) = sink.cluster_budget() {
            return write_clusters(
                p, free, &strip, policy, &mut pending, &format, dir, dirty, &mut sink, claims,
            );
        }
        for y in p.y0..p.y1 {
            let mut count = 0;
            for x in p.x0..p.x1 {
                let item = strip.read(x, y)?;
                let demand = item.page.demand(&format, policy);
                if demand == Demand::Fine && format.cap != 0 {
                    pending[count] = Some(item);
                    count += 1;
                    if count == N {
                        flush(&mut pending, &strip, &format, dir, dirty, &mut sink, claims, Batch::Row)?;
                        count = 0;
                    }
                } else {
                    // A known empty, a uniform bound or an explicit SOLO
                    // mask breaks adjacency. It consumes no physical slot.
                    if count != 0 {
                        flush(&mut pending[..count], &strip, &format, dir, dirty, &mut sink, claims, Batch::Row)?;
                        count = 0;
                    }
                    // Zero slots: no body, no writer callback, no new
                    // per-page proof. Keep the freshly reduced coarse bound.
                    let near = if demand == Demand::Fine {
                        dirty.dropped = dirty.dropped.checked_add(1).ok_or(Fault::Budget)?;
                        None
                    } else {
                        strip.near(item.base)
                    };
                    format.store(dir, item.ci as usize, &item.page, item.page.coarse, near,
                        demand == Demand::Solo)?;
                }
            }
            if count != 0 {
                flush(&mut pending[..count], &strip, &format, dir, dirty, &mut sink, claims, Batch::Row)?;
            }
        }
        Ok(())
    };
    if let Err(fault) = write().and_then(|()| sink.settled()).and_then(|()| {
        if empty.as_ref().is_some_and(|proof| !proof.plan.ticket().live()) {
            return Err(Fault::Snapshot);
        }
        Ok(())
    }) {
        sink.reject_prepared();
        // The writer cannot restore SUPER. Leave it silent and withdraw
        // just the members. S6/P2 still have the complete cleanup record.
        clear_rejected_cells(dir, p, cw);
        return Err(fault);
    }
    if !DEFER {
        // Legacy single-strip callers have no separate job finalizer.
        if let Some(grid) = format.summary {
            grid.rebuild(dir, p, &format);
        }
    }
    dirty.coarse = Some(dirty.coarse.map_or(p, |old| old.union(p)));
    Ok(())
}
