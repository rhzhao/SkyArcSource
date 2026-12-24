//! SS07 / S3. Worker-local planes, then a single writer into a private DIR.
//! The caller owns the build ticket and the GPU lifetime of every pool slot.
//! Never submit unfinished planes or release an old slot from this module.
use super::layout::{
    Coarse, DirBuf, Dirty, Fault, Policy, PoolBuf, Rect, State, Ticket, View, COARSE_WORDS, EMPTY,
    HEAD_WORDS, MAGIC, PAGE_CELLS, PAGE_SIDE, PAGE_WORDS, UNKNOWN, V,
};
use super::light07::Z_LIMIT;

/// Both planes must cover precisely the same complete, page-aligned rectangle.
fn shape(rect: Rect, grid: [u32; 2], hi: usize, lo: usize) -> Result<(), Fault> {
    if rect.x0 >= rect.x1
        || rect.y0 >= rect.y1
        || rect.x1 > grid[0]
        || rect.y1 > grid[1]
        || [rect.x0, rect.y0, rect.x1, rect.y1]
            .iter()
            .any(|x| x % PAGE_SIDE != 0)
    {
        return Err(Fault::Grid);
    }
    if hi != lo || rect.w().checked_mul(rect.h()) != Some(hi) {
        return Err(Fault::Size);
    }
    Ok(())
}

/// P2 worker entry. Use the final city AS primitive set including off-camera
/// casters. The returned counts are for the caller's per-direction work limit.
/// Empty input cannot establish that a complete AS stream was supplied.
pub fn raster_strip(
    view: &View,
    tris: &[V],
    rect: Rect,
    hi: &mut [f32],
    lo: &mut [f32],
) -> Result<[u64; 2], Fault> {
    let result = (|| {
        shape(rect, view.grid, hi.len(), lo.len())?;
        if tris.is_empty() || tris.len() % 3 != 0 {
            return Err(Fault::Size);
        }
        hi.fill(EMPTY[0]);
        lo.fill(EMPTY[1]);
        let up = super::upper::upper(view, tris, rect, hi).ok_or(Fault::Budget)?;
        let down = super::lower::lower(view, tris, rect, lo).ok_or(Fault::Budget)?;
        Ok([up, down])
    })();
    if result.is_err() {
        hi.fill(UNKNOWN[0]);
        lo.fill(UNKNOWN[1]);
    }
    result
}

// The entire current page lives on the writer's stack. No dense GPU fine
// table or per-cell allocations. A missing lower bound cannot certify dark.
struct Page {
    hi: [f32; PAGE_CELLS],
    lo: [f32; PAGE_CELLS],
    coarse: Coarse,
    refine: bool,
}

impl Page {
    fn reduce(
        hi: &[f32],
        lo: &[f32],
        base: usize,
        stride: usize,
        min_gain: f32,
    ) -> Result<Self, Fault> {
        let mut h = [EMPTY[0]; PAGE_CELLS];
        let mut l = [EMPTY[1]; PAGE_CELLS];
        let mut top = EMPTY[0];
        let mut bottom = f32::INFINITY;
        let mut min_hi = f32::INFINITY;
        let mut max_lo = f32::NEG_INFINITY;
        for y in 0..PAGE_SIDE as usize {
            let row = base + y * stride;
            for x in 0..PAGE_SIDE as usize {
                let src = row + x;
                let dst = y * PAGE_SIDE as usize + x;
                let (a, b) = (hi[src], lo[src]);
                // Projected world depths (|o_i| < 32768, unit light) lie
                // inside +/-65536. Fresh S2 planes use finite EMPTY[1]
                // for no cover. -Inf in a worker plane signals failure.
                // PAD also rules out a zero-initialized pair.
                let no_cover = b == EMPTY[1];
                if !(a == EMPTY[0] || a.abs() < Z_LIMIT)
                    || (a == 0.0 && b == 0.0)
                    || !(no_cover || (b.abs() < Z_LIMIT && b <= a))
                {
                    return Err(Fault::NonFinite);
                }
                let bound = if no_cover { f32::NEG_INFINITY } else { b };
                h[dst] = a;
                l[dst] = b;
                top = top.max(a);
                min_hi = min_hi.min(a);
                bottom = bottom.min(bound);
                max_lo = max_lo.max(bound);
            }
        }
        // A single uncovered cell disables coarse DARK. Different cells
        // may be covered by different triangles, so take min, never max.
        let state = if top == EMPTY[0] {
            bottom = EMPTY[1];
            State::Empty
        } else if bottom.is_finite() {
            State::Cover
        } else {
            State::Upper
        };
        // A mixed occupancy or a transition to a valid lower bound is a
        // discrete change. Uniform proofs need no slot, even at min_gain=0.
        let refine = top != EMPTY[0]
            && (min_hi == EMPTY[0]
                || top - min_hi > min_gain
                || (max_lo.is_finite() && (!bottom.is_finite() || max_lo - bottom > min_gain)));
        Ok(Self {
            hi: h,
            lo: l,
            refine,
            coarse: Coarse {
                hi: top,
                lo: bottom,
                page: 0,
                seal: state as u32,
            },
        })
    }
}

/// P1 v1 private, unsealed header. Recheck structural limits before any
/// coarse writes; final checksum, light and AS identity are checked at bind.
fn dimensions(dir: &DirBuf, pool: &PoolBuf) -> Result<[u32; 2], Fault> {
    let w = &dir.words;
    if w.len() < HEAD_WORDS || w[20] != MAGIC || w[3] != (HEAD_WORDS as f32).to_bits() {
        return Err(Fault::Magic);
    }
    let [cw, ch] = [w[18], w[19]];
    let count = cw.checked_mul(ch).ok_or(Fault::Size)?;
    let words = (count as usize)
        .checked_mul(COARSE_WORDS)
        .and_then(|v| v.checked_add(HEAD_WORDS))
        .ok_or(Fault::Size)?;
    if count == 0
        || words != w.len()
        || w[24] as usize != words
        || w[22] as usize != PAGE_WORDS
        || (w[21] as usize).checked_mul(PAGE_WORDS) != Some(pool.words.len())
    {
        return Err(Fault::Size);
    }
    if cw > 32767 || ch > 32767 {
        return Err(Fault::Grid);
    }
    let grid = [
        cw.checked_mul(PAGE_SIDE).ok_or(Fault::Grid)?,
        ch.checked_mul(PAGE_SIDE).ok_or(Fault::Grid)?,
    ];
    if grid.map(|s| (s as f32).to_bits()) != [w[12], w[13]] {
        return Err(Fault::Grid);
    }
    Ok(grid)
}

/// P2 single-writer entry, after BOTH raster jobs succeeded for the same
/// ticket, snapshot and light. Existing affected entries must be invalidated
/// on the private DIR first. Never publish on Err. dirty.pages also records
/// new slots for cancellation cleanup; old slots belong to previous DIRs.
pub fn index_strip(
    ticket: Ticket,
    rect: Rect,
    hi: &[f32],
    lo: &[f32],
    dir: &mut DirBuf,
    pool: &mut PoolBuf,
    policy: &Policy,
    dirty: &mut Dirty,
) -> Result<(), Fault> {
    let grid = dimensions(dir, pool)?;
    shape(rect, grid, hi.len(), lo.len())?;
    if !policy.min_gain.is_finite() || policy.min_gain < 0.0 {
        return Err(Fault::NonFinite);
    }
    if ticket.epoch == 0 || dir.ticket() != ticket {
        return Err(Fault::Snapshot);
    }
    let pages = rect.pages();
    let count = pages.w() * pages.h();
    dirty
        .pages
        .try_reserve(count.min(pool.free.len()))
        .map_err(|_| Fault::Budget)?;
    let cw = grid[0] / PAGE_SIDE;
    let mut write = || -> Result<(), Fault> {
        for cy in pages.y0..pages.y1 {
            for cx in pages.x0..pages.x1 {
                let ci = cy * cw + cx;
                if dir.get(ci as usize).seal & 3 != State::Unknown as u32 {
                    return Err(Fault::Snapshot);
                }
                let base = (cy * PAGE_SIDE - rect.y0) as usize * rect.w()
                    + (cx * PAGE_SIDE - rect.x0) as usize;
                let page = Page::reduce(hi, lo, base, rect.w(), policy.min_gain)?;
                let mut e = page.coarse;
                if page.refine {
                    if let Some(slot) = pool.alloc() {
                        if slot >= dir.words[21] {
                            return Err(Fault::Pool);
                        }
                        dirty.pages.push(slot);
                        // Only a completed page gets a nonzero pointer and seal.
                        let code = pool.write(slot, ci, u64::MAX, &page.hi, &page.lo);
                        if code == 0 || code >= 1 << 30 {
                            return Err(Fault::Pool);
                        }
                        e.page = slot + 1;
                        e.seal |= code << 2;
                    } else {
                        // No slot: retain this page's own coarse proof only.
                        // Unknown queries must take the original city_query.
                        dirty.dropped = dirty.dropped.checked_add(1).ok_or(Fault::Budget)?;
                    }
                }
                dir.set(ci as usize, e);
            }
        }
        Ok(())
    };
    if let Err(fault) = write() {
        // No partial coarse winners, even if a late page failed. Newly
        // touched slots stay in dirty.pages for the owner's disposal.
        discard(dir, rect);
        return Err(fault);
    }
    dirty.coarse = Some(dirty.coarse.map_or(pages, |r| r.union(pages)));
    Ok(())
}

// Already-invalidated private strip only. Do not call layout::invalidate:
// new slots are tracked in dirty.pages, not the old DIR's retirement list.
fn discard(dir: &mut DirBuf, rect: Rect) {
    let p = rect.pages();
    let cw = dir.coarse_grid()[0];
    for y in p.y0..p.y1 {
        for x in p.x0..p.x1 {
            dir.set((y * cw + x) as usize, Coarse::UNKNOWN);
        }
    }
}

/// Optional checked P2 adapter for scoped workers. The planes stay borrowed
/// until commit, so a worker cannot recycle them under an outstanding result.
/// The callback captures the ORIGINAL ticket, not a mutable "latest" pointer.
pub struct Completed<'a, F> {
    header: [u32; 18],
    rect: Rect,
    hi: &'a [f32],
    lo: &'a [f32],
    current: F,
    pub visits: [u64; 2],
}

pub fn prepare<'a, F: Fn() -> bool>(
    view: &View,
    tris: &[V],
    rect: Rect,
    hi: &'a mut [f32],
    lo: &'a mut [f32],
    snapshot: u32,
    epoch: u32,
    current: F,
) -> Result<Completed<'a, F>, Fault> {
    if epoch == 0 || !current() {
        hi.fill(UNKNOWN[0]);
        lo.fill(UNKNOWN[1]);
        return Err(Fault::Snapshot);
    }
    let visits = raster_strip(view, tris, rect, hi, lo)?;
    if !current() {
        hi.fill(UNKNOWN[0]);
        lo.fill(UNKNOWN[1]);
        return Err(Fault::Snapshot);
    }
    let mut header = [0; 18];
    header[0..3].copy_from_slice(&view.s.map(f32::to_bits));
    header[3] = (HEAD_WORDS as f32).to_bits();
    let word = |x: f64| (x as f32).to_bits();
    header[4..7].copy_from_slice(&view.u.map(word));
    header[7] = word(view.u0);
    header[8..11].copy_from_slice(&view.v.map(word));
    header[11] = word(view.v0);
    header[12..14].copy_from_slice(&view.grid.map(|n| (n as f32).to_bits()));
    header[14..16].copy_from_slice(&[word(view.dx), word(view.dy)]);
    header[16..18].copy_from_slice(&[snapshot, epoch]);
    Ok(Completed {
        header,
        rect,
        hi,
        lo,
        current,
        visits,
    })
}

impl<F: Fn() -> bool> Completed<'_, F> {
    /// Consume once. Even after success P2 must recheck the ticket at upload
    /// and frame publication. Err means discard this private generation.
    pub fn commit(
        self,
        dir: &mut DirBuf,
        pool: &mut PoolBuf,
        policy: &Policy,
        dirty: &mut Dirty,
    ) -> Result<(), Fault> {
        if !(self.current)() || dir.words.get(..18) != Some(&self.header[..]) {
            return Err(Fault::Snapshot);
        }
        let ticket = Ticket {
            snapshot: self.header[16],
            epoch: self.header[17],
        };
        index_strip(
            ticket, self.rect, self.hi, self.lo, dir, pool, policy, dirty,
        )?;
        if !(self.current)() {
            discard(dir, self.rect);
            return Err(Fault::Snapshot);
        }
        Ok(())
    }
}
