//! R02 / 07 / S3. Worker strips and a single writer into an unpublished DIR.
//! Only the P2 owner consumes S6's live request and holds physical pool leases.
//! No GPU reads, publication, release, or independently generated epoch here.
use super::layout::{
    self, Coarse, DirBuf, Dirty, Fault, Policy, PoolBuf, Rect, State, Ticket, View,
    AUX_COVER, AUX_EMPTY, AUX_WORDS, COARSE_AXIS_MAX, EMPTY, FLAG_LOWER, FLAG_UPPER,
    HEAD_WORDS, PAGE_CELLS, PAGE_SIDE, PAGE_WORDS, UNKNOWN, V,
};
use super::light07::{fin, zok, PAD};
use super::lower::{self, Lower};
use super::upper::{self, ProjectedFace, Upper, MAX_VISITS};

/// Per direction, never per worker. Call once per successful strip before
/// committing it. No half-charge if either counter would exceed the budget.
pub fn charge(total: &mut [u64; 2], visits: [u64; 2]) -> Result<(), Fault> {
    let add = |a: u64, b: u64| {
        a.checked_add(b).filter(|&n| n <= MAX_VISITS).ok_or(Fault::Budget)
    };
    *total = [add(total[0], visits[0])?, add(total[1], visits[1])?];
    Ok(())
}

fn shape(
    rect: Rect, grid: [u32; 2], h: usize, l: usize, floor: Option<usize>,
) -> Result<(), Fault> {
    if grid.iter().any(|&n| n == 0 || n > PAGE_SIDE * COARSE_AXIS_MAX || n % PAGE_SIDE != 0)
        || !rect.aligned() || rect.x0 >= rect.x1 || rect.y0 >= rect.y1
        || rect.x1 > grid[0] || rect.y1 > grid[1]
    {
        return Err(Fault::Grid);
    }
    if h != l || rect.w().checked_mul(rect.h()) != Some(h)
        || floor.is_some_and(|n| n != h / PAGE_CELLS)
    {
        return Err(Fault::Size);
    }
    Ok(())
}

pub fn raster_strip(
    view: &View, tris: &[V], rect: Rect, hi: &mut [f32], lo: &mut [f32],
) -> Result<[u64; 2], Fault> {
    raster(view, tris, rect, hi, lo, None, false)
}

pub fn raster_strip_with_min(
    view: &View, tris: &[V], rect: Rect, hi: &mut [f32], lo: &mut [f32], all_min: &mut [f32],
) -> Result<[u64; 2], Fault> {
    raster(view, tris, rect, hi, lo, Some(all_min), false)
}

pub fn raster_strip_fused(
    view: &View, tris: &[V], rect: Rect, hi: &mut [f32], lo: &mut [f32],
) -> Result<[u64; 2], Fault> {
    raster(view, tris, rect, hi, lo, None, true)
}

pub fn raster_strip_fused_with_min(
    view: &View, tris: &[V], rect: Rect, hi: &mut [f32], lo: &mut [f32], all_min: &mut [f32],
) -> Result<[u64; 2], Fault> {
    raster(view, tris, rect, hi, lo, Some(all_min), true)
}

// Both algorithms have one failure contract. Only a successful complete
// reduction can turn the local EMPTY identity into a geometric empty cell.
fn raster(
    view: &View, tris: &[V], rect: Rect, hi: &mut [f32], lo: &mut [f32],
    mut floor: Option<&mut [f32]>, fused: bool,
) -> Result<[u64; 2], Fault> {
    let result = (|| {
        shape(rect, view.grid, hi.len(), lo.len(), floor.as_ref().map(|f| f.len()))?;
        if tris.is_empty() || tris.len() % 3 != 0 {
            return Err(Fault::Size);
        }
        if !upper::supported(view) {
            return Err(Fault::Grid);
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
        hi.fill(UNKNOWN[0]);
        lo.fill(UNKNOWN[1]);
        if let Some(f) = floor {
            f.fill(f32::NEG_INFINITY);
        }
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
            if !zok(z) {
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
                    if !zok(z) {
                        return Err(Fault::NonFinite);
                    }
                    hi[k] = hi[k].max(z);
                }
                if row.is_some_and(|r| x >= r.x0 && x < r.x1) {
                    if let Some(z) = lower.lower(a, b) {
                        if !(zok(z) && ceiling.is_some_and(|h| z <= h)) {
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
    hi: [f32; PAGE_CELLS],
    lo: [f32; PAGE_CELLS],
    coarse: Coarse,
    empty: u64,
    covered: u64,
    min_occupied_hi: f32,
    max_lo: f32,
    min_covered_lo: f32,
    max_covered_hi: f32,
}

impl Page {
    fn reduce(
        hi: &[f32], lo: &[f32], base: usize, stride: usize, use_lower: bool,
    ) -> Result<Self, Fault> {
        let mut page = Self {
            hi: [EMPTY[0]; PAGE_CELLS],
            lo: [EMPTY[1]; PAGE_CELLS],
            coarse: Coarse::UNKNOWN,
            empty: 0,
            covered: 0,
            min_occupied_hi: f32::INFINITY,
            max_lo: f32::NEG_INFINITY,
            min_covered_lo: f32::INFINITY,
            max_covered_hi: f32::NEG_INFINITY,
        };
        let mut top = EMPTY[0];
        for y in 0..PAGE_SIDE as usize {
            let row = base + y * stride;
            for x in 0..PAGE_SIDE as usize {
                let k = y * PAGE_SIDE as usize + x;
                let bit = 1u64 << k;
                let h = hi[row + x];
                let witness = lo[row + x];
                // Never reduce an unfinished lower plane as an upper-only
                // build. Successful no-cover is the finite EMPTY marker.
                if !(h == EMPTY[0] || zok(h))
                    || !(witness == EMPTY[1] || (zok(witness) && witness <= h))
                    || (h == 0.0 && witness == 0.0)
                {
                    return Err(Fault::NonFinite);
                }
                let l = if use_lower { witness } else { EMPTY[1] };
                page.hi[k] = h;
                page.lo[k] = l;
                top = top.max(h);
                if h == EMPTY[0] {
                    page.empty |= bit;
                } else {
                    page.min_occupied_hi = page.min_occupied_hi.min(h);
                }
                if l != EMPTY[1] {
                    page.covered |= bit;
                    page.min_covered_lo = page.min_covered_lo.min(l);
                    page.max_covered_hi = page.max_covered_hi.max(h);
                    page.max_lo = page.max_lo.max(l);
                }
            }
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

    fn refine(&self, gain: f32) -> bool {
        if self.empty == u64::MAX {
            return false;
        }
        self.empty != 0
            || (self.covered != 0 && self.covered != u64::MAX)
            || self.coarse.hi - self.min_occupied_hi > gain
            || (self.covered != 0 && self.max_lo - self.min_covered_lo > gain)
    }
}

// P1 v2. Only the CPU mirror of an unpublished directory is accepted.
// Its checksum and pages_used are finalised by P2 after all strips. The
// optional columns follow, and never change, the original four-word entry.
struct Format {
    lower: bool,
    cap: u32,
    near: usize,
    aux: usize,
    mode: u32,
}

impl Format {
    fn read(dir: &DirBuf, pool: &PoolBuf) -> Result<Self, Fault> {
        use super::layout::{
            H_AUX_BASE, H_AUX_MODE, H_BASE, H_CH, H_CW, H_DIR_WORDS, H_DX, H_DY, H_FLAGS,
            H_H, H_MAGIC, H_NEAR_BASE, H_PAGE_CAP, H_PAGE_WORDS, H_SUN, H_TAIL_WORDS, H_U,
            H_V, H_W,
        };
        let w = dir.words.get(..HEAD_WORDS).ok_or(Fault::Size)?;
        if w[H_MAGIC] != layout::MAGIC
            || w[H_BASE] != (HEAD_WORDS as f32).to_bits()
            || w[H_PAGE_WORDS] != PAGE_WORDS as u32
            || w[H_FLAGS] & !FLAG_LOWER != FLAG_UPPER
            || w[30] != 0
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
        let view = View::from_parts(
            triple(H_SUN), triple(H_U), triple(H_V), f(H_U + 3), f(H_V + 3),
            [cw * PAGE_SIDE, ch * PAGE_SIDE], f(H_DX), f(H_DY),
        )?;
        if !upper::supported(&view) {
            return Err(Fault::Grid);
        }
        let cap = w[H_PAGE_CAP];
        if cap >= 1 << 24 || pool.words.len() != cap as usize * PAGE_WORDS
            || pool.free.len() > cap as usize
        {
            return Err(Fault::Pool);
        }
        // cw, ch <= 2048. Even both columns fit in 32-bit word offsets.
        let n = (cw * ch) as usize;
        let mut end = HEAD_WORDS + layout::COARSE_WORDS * n;
        let near = w[H_NEAR_BASE] as usize;
        let aux = w[H_AUX_BASE] as usize;
        let mode = w[H_AUX_MODE];
        let lower = w[H_FLAGS] & FLAG_LOWER != 0;
        if w[H_DIR_WORDS] as usize != end || (near != 0 && near != end) {
            return Err(Fault::Size);
        }
        if near != 0 {
            end += n;
        }
        if aux != 0 {
            let expected = if view.s[1] > 0.5 { AUX_EMPTY } else { AUX_COVER };
            if aux != end || mode != expected || (mode == AUX_COVER && !lower) {
                return Err(Fault::Size);
            }
            end += AUX_WORDS * n;
        } else if mode != 0 {
            return Err(Fault::Size);
        }
        let used = if near == 0 && aux == 0 { 0 } else { end };
        if w[H_TAIL_WORDS] as usize != used || end != dir.words.len() {
            return Err(Fault::Size);
        }
        Ok(Self { lower, cap, near, aux, mode })
    }

    fn clear(&self, dir: &mut DirBuf, ci: usize) {
        if self.near != 0 {
            dir.words[self.near + ci] = 0;
        }
        if self.aux != 0 {
            let offset = self.aux + AUX_WORDS * ci;
            dir.words[offset..offset + AUX_WORDS].fill(0);
        }
        dir.set(ci, Coarse::UNKNOWN);
    }

    fn store(&self, dir: &mut DirBuf, ci: usize, page: &Page, e: Coarse, floor: Option<f32>) {
        if self.near != 0 {
            // This is an independent proof over ALL outer spans, including
            // degenerate faces. A missing or inconsistent floor proves nothing.
            dir.words[self.near + ci] = floor.filter(|&z| {
                page.empty != u64::MAX && zok(z)
                    && z <= page.min_occupied_hi && z <= page.min_covered_lo
            }).map_or(0, layout::near_encode);
        }
        if self.aux != 0 {
            // Only mirror actual, fully written fine values. In particular
            // pool exhaustion cannot turn an absent page into an empty mask.
            let offset = self.aux + AUX_WORDS * ci;
            let out = &mut dir.words[offset..offset + AUX_WORDS];
            let values = match (self.mode, e.page != 0) {
                (AUX_EMPTY, true) => {
                    Some((page.min_occupied_hi, page.max_lo.max(EMPTY[1]), page.empty))
                }
                (AUX_COVER, true) if page.covered != 0 => {
                    Some((page.min_covered_lo, page.max_covered_hi, page.covered))
                }
                _ => None,
            };
            if let Some((a, b, bits)) = values {
                out.copy_from_slice(&[a.to_bits(), b.to_bits(), bits as u32, (bits >> 32) as u32]);
            } else {
                out.fill(0);
            }
        }
        dir.set(ci, e);
    }
}

/// Keep adjacent logical pages adjacent in the physical pool where possible.
/// The initial stack already pops in ascending order. For recycled slots,
/// search a bounded tail only, never a full-pool scan per dirty tile. Slots
/// still referenced by any generation must not be in this free list.
fn take_slot(pool: &mut PoolBuf, previous: Option<u32>, cap: u32) -> Result<Option<u32>, Fault> {
    let n = pool.free.len();
    if n == 0 {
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
    if slot >= cap || pool.words[slot as usize * PAGE_WORDS] != 0 {
        return Err(Fault::Pool);
    }
    Ok(pool.alloc())
}

/// Both entry points take the ticket of the source request, never one
/// reconstructed from the destination directory. Only P2 owns retirement.
pub fn index_strip(
    ticket: Ticket, rect: Rect, hi: &[f32], lo: &[f32], dir: &mut DirBuf,
    pool: &mut PoolBuf, policy: &Policy, dirty: &mut Dirty,
) -> Result<(), Fault> {
    commit(ticket, rect, hi, lo, None, dir, pool, policy, dirty)
}

pub fn index_strip_with_min(
    ticket: Ticket, rect: Rect, hi: &[f32], lo: &[f32], all_min: &[f32],
    dir: &mut DirBuf, pool: &mut PoolBuf, policy: &Policy, dirty: &mut Dirty,
) -> Result<(), Fault> {
    commit(ticket, rect, hi, lo, Some(all_min), dir, pool, policy, dirty)
}

fn commit(
    ticket: Ticket, rect: Rect, hi: &[f32], lo: &[f32], floor: Option<&[f32]>,
    dir: &mut DirBuf, pool: &mut PoolBuf, policy: &Policy, dirty: &mut Dirty,
) -> Result<(), Fault> {
    if ticket.snapshot == 0 || ticket.epoch == 0 || dir.words.len() < HEAD_WORDS
        || ticket != dir.ticket()
    {
        return Err(Fault::Snapshot);
    }
    let format = Format::read(dir, pool)?;
    shape(rect, dir.fine_grid(), hi.len(), lo.len(), floor.map(|f| f.len()))?;
    if !fin(policy.min_gain) || policy.min_gain < 0.0 {
        return Err(Fault::NonFinite);
    }
    let p = rect.pages();
    let cw = dir.coarse_grid()[0];
    // Reject duplicate/overlapping commits BEFORE touching a prior winner.
    // Each invalidation first records old slots in P2's retirement set and then
    // clears the page number. Never add them to the new-slot cleanup list.
    for y in p.y0..p.y1 {
        for x in p.x0..p.x1 {
            let old = dir.get((y * cw + x) as usize);
            if old.seal != 0 || old.page != 0 {
                return Err(Fault::Snapshot);
            }
        }
    }
    let count = p.w() * p.h();
    dirty.pages.try_reserve(count.min(pool.free.len())).map_err(|_| Fault::Budget)?;
    let mut write = || -> Result<(), Fault> {
        // Continue physical runs over strip boundaries as well as within
        // the current strip. P2 supplies Dirty in deterministic commit order.
        let mut previous = dirty.pages.last().copied();
        for y in p.y0..p.y1 {
            for x in p.x0..p.x1 {
                let ci = y * cw + x;
                let local = (y - p.y0) as usize * p.w() + (x - p.x0) as usize;
                let base = (y * PAGE_SIDE - rect.y0) as usize * rect.w()
                    + (x * PAGE_SIDE - rect.x0) as usize;
                let page = Page::reduce(hi, lo, base, rect.w(), format.lower)?;
                let mut e = page.coarse;
                let mut near = floor.map(|f| f[local]);
                if page.refine(policy.min_gain) {
                    if let Some(slot) = take_slot(pool, previous, format.cap)? {
                        dirty.pages.push(slot);
                        let code = pool.write(slot, ci, u64::MAX, &page.hi, &page.lo);
                        if code == 0 || code >= 1 << 30 {
                            return Err(Fault::Pool);
                        }
                        e.page = slot + 1;
                        e.seal |= code << 2;
                        previous = Some(slot);
                    } else {
                        // An absent refinement cannot open the optional
                        // residual shortcut. A valid coarse bound survives.
                        near = None;
                        dirty.dropped = dirty.dropped.checked_add(1).ok_or(Fault::Budget)?;
                    }
                }
                // Store into the private DIR only after writing the complete
                // pool page. Missing pages leave the coarse proof intact.
                format.store(dir, ci as usize, &page, e, near);
            }
        }
        Ok(())
    };
    if let Err(fault) = write() {
        // Failed candidates must be discarded. Zero private entries without
        // retiring any slot twice. P2 cleans up unreferenced dirty.pages.
        for y in p.y0..p.y1 {
            for x in p.x0..p.x1 {
                format.clear(dir, (y * cw + x) as usize);
            }
        }
        return Err(fault);
    }
    dirty.coarse = Some(dirty.coarse.map_or(p, |old| old.union(p)));
    Ok(())
}
