//! SkyArc 219 · 07 · P1 · sun-space index layout, v1.
//!
//! Two buffers replace the dense SS07 `[hi, lo]` table.
//! DIR  = 32-word header + one 16-byte entry per 8x8 block of fine cells.
//! POOL = sparse 8x8 fine pages, 528 bytes each, copy-on-write across generations.
//!
//! Fine cell coordinates are computed exactly as in SS07. A coarse cell is the
//! fine cell shifted right by three, so no new floating point binning error
//! exists and the SS07 padding and thresholds remain valid. Dropping a page is
//! always safe: the query answers AMBIG and the caller runs the original ray.
//!
//! A physically missing or zero page is never a geometric empty cell.
//! No external crates. Semantics and thresholds belong to C02 (`light07`).
#![allow(dead_code)]

const _: () = assert!(cfg!(target_endian = "little"));

pub type V = [f32; 3];

pub const PAGE_SHIFT: u32 = 3;
pub const PAGE_SIDE: u32 = 8;
pub const PAGE_CELLS: usize = 64;
pub const HEAD_WORDS: usize = 32;
pub const COARSE_WORDS: usize = 4;
pub const PAGE_HEAD_WORDS: usize = 4;
pub const PAGE_WORDS: usize = PAGE_HEAD_WORDS + 2 * PAGE_CELLS;
pub const PAGE_BYTES: usize = PAGE_WORDS * 4;
pub const MAGIC: u32 = 0x0721_9001;
/// Fragment buffer slots, a proposal. M2 owns the final numbers. M2 R1 puts its
/// control block on 9, so the separate pool is proposed on 10 (218 uses 1-7, 20).
pub const DIR_SLOT: u64 = 8;
pub const POOL_SLOT: u64 = 10;
pub const FLAG_LOWER: u32 = 1;
pub const FLAG_UPPER: u32 = 2;
/// Not built, dirty, failed or missing. Neither test of `classify` can pass.
pub const UNKNOWN: [f32; 2] = [f32::INFINITY, f32::NEG_INFINITY];
/// Built, and no caster projects into the cell. Same value as SS07.
pub const EMPTY: [f32; 2] = [-100000.0, -100000.0];
/// Bound when the snapshot does not match or no table exists.
pub const NULL_DIR: [u32; HEAD_WORDS] = [0; HEAD_WORDS];

// Header word indices.
pub const H_SUN: usize = 0;
pub const H_BASE: usize = 3;
pub const H_U: usize = 4;
pub const H_V: usize = 8;
pub const H_W: usize = 12;
pub const H_H: usize = 13;
pub const H_DX: usize = 14;
pub const H_DY: usize = 15;
pub const H_SNAPSHOT: usize = 16;
pub const H_EPOCH: usize = 17;
pub const H_CW: usize = 18;
pub const H_CH: usize = 19;
pub const H_MAGIC: usize = 20;
pub const H_PAGE_CAP: usize = 21;
pub const H_PAGE_WORDS: usize = 22;
pub const H_FLAGS: usize = 23;
pub const H_DIR_WORDS: usize = 24;
pub const H_PAGES_USED: usize = 25;
pub const H_CHECK: usize = 31;

// C02 constants. Replace with `light07::*` once both modules share a tree.
const LIT_MARGIN: f32 = 0.49;
const DARK_NEAR: f32 = 0.67;
const DARK_FAR: f32 = 965.85;
const DOMAIN: f32 = 32768.0;
const DIR_UNIT_EPS: f64 = 4e-6;

#[derive(Debug, PartialEq, Eq, Clone, Copy)]
pub enum Fault {
    Grid,
    Sun,
    NonFinite,
    Size,
    Magic,
    Check,
    Pool,
    Snapshot,
    Budget,
}

#[repr(u32)]
#[derive(Debug, PartialEq, Eq, Clone, Copy)]
pub enum State {
    /// Bounds and page must not be used.
    Unknown = 0,
    /// Built and no caster in the whole page.
    Empty = 1,
    /// `hi` valid for the whole page, no complete cover proof.
    Upper = 2,
    /// `hi` and `lo` valid for the whole page.
    Cover = 3,
}

#[repr(C)]
#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Coarse {
    pub hi: f32,
    pub lo: f32,
    /// 0 = no fine page, otherwise slot + 1.
    pub page: u32,
    /// bits 0..1 state, bits 2..31 page code.
    pub seal: u32,
}
impl Coarse {
    pub const UNKNOWN: Coarse = Coarse {
        hi: UNKNOWN[0],
        lo: UNKNOWN[1],
        page: 0,
        seal: 0,
    };
    pub fn state(&self) -> State {
        match self.seal & 3 {
            1 => State::Empty,
            2 => State::Upper,
            3 => State::Cover,
            _ => State::Unknown,
        }
    }
    pub fn code(&self) -> u32 {
        self.seal >> 2
    }
}

/// Identity of the scene snapshot and table generation a job was started for.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Ticket {
    pub snapshot: u32,
    pub epoch: u32,
}

/// Fine cells, half open.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Rect {
    pub x0: u32,
    pub y0: u32,
    pub x1: u32,
    pub y1: u32,
}
impl Rect {
    pub fn w(self) -> usize {
        (self.x1 - self.x0) as usize
    }
    pub fn h(self) -> usize {
        (self.y1 - self.y0) as usize
    }
    pub fn aligned(self) -> bool {
        (self.x0 | self.y0 | self.x1 | self.y1) & (PAGE_SIDE - 1) == 0
    }
    /// Coarse cells touched by this fine rectangle.
    pub fn pages(self) -> Rect {
        let up = PAGE_SIDE - 1;
        Rect {
            x0: self.x0 >> PAGE_SHIFT,
            y0: self.y0 >> PAGE_SHIFT,
            x1: (self.x1 + up) >> PAGE_SHIFT,
            y1: (self.y1 + up) >> PAGE_SHIFT,
        }
    }
    /// Smallest page aligned fine rectangle that contains this one.
    pub fn snap(self) -> Rect {
        let p = self.pages();
        Rect {
            x0: p.x0 << PAGE_SHIFT,
            y0: p.y0 << PAGE_SHIFT,
            x1: p.x1 << PAGE_SHIFT,
            y1: p.y1 << PAGE_SHIFT,
        }
    }
    pub fn union(self, o: Rect) -> Rect {
        Rect {
            x0: self.x0.min(o.x0),
            y0: self.y0.min(o.y0),
            x1: self.x1.max(o.x1),
            y1: self.y1.max(o.y1),
        }
    }
}

fn dot64(a: [f64; 3], b: [f64; 3]) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
fn wide(a: V) -> [f64; 3] {
    [a[0] as f64, a[1] as f64, a[2] as f64]
}

/// Light-space projection. Same arithmetic as the SS07 `View`: coefficients are
/// the f32 values stored in the header, evaluated in f64 on the CPU.
#[derive(Clone, Copy, Debug)]
pub struct View {
    pub grid: [u32; 2],
    pub dx: f64,
    pub dy: f64,
    pub u: [f64; 3],
    pub v: [f64; 3],
    pub d: [f64; 3],
    pub u0: f64,
    pub v0: f64,
    pub s: V,
    pub uf: V,
    pub vf: V,
}
impl View {
    /// Explicit coefficients, for callers that already hold the SS07 values.
    pub fn from_parts(
        s: V,
        uf: V,
        vf: V,
        u0: f32,
        v0: f32,
        grid: [u32; 2],
        dx: f32,
        dy: f32,
    ) -> Result<View, Fault> {
        let all = [
            s[0], s[1], s[2], uf[0], uf[1], uf[2], vf[0], vf[1], vf[2], u0, v0, dx, dy,
        ];
        if !all.iter().all(|x| x.is_finite()) {
            return Err(Fault::NonFinite);
        }
        let len = dot64(wide(s), wide(s));
        if (len - 1.0).abs() > DIR_UNIT_EPS {
            return Err(Fault::Sun);
        }
        let [w, h] = grid;
        let bad = w == 0 || h == 0 || (w | h) & (PAGE_SIDE - 1) != 0 || w > 16384 || h > 16384;
        if bad || !(dx > 0.0 && dy > 0.0) || (w as u64 * h as u64) >> (2 * PAGE_SHIFT) >= 1 << 24 {
            return Err(Fault::Grid);
        }
        Ok(View {
            grid,
            dx: dx as f64,
            dy: dy as f64,
            u: wide(uf),
            v: wide(vf),
            d: wide(s),
            u0: u0 as f64,
            v0: v0 as f64,
            s,
            uf,
            vf,
        })
    }
    /// u = normalize(Y x s), v = s x u, table centred on `centre`. The low bits
    /// of u and v may differ from glam. Only self consistency is required,
    /// because the header carries exactly the coefficients used here.
    pub fn new(s: V, centre: [f64; 3], grid: [u32; 2], dx: f32, dy: f32) -> Result<View, Fault> {
        let n = (s[2] * s[2] + s[0] * s[0]).sqrt();
        if !(n > 1e-3) || !centre.iter().all(|x| x.is_finite()) {
            return Err(Fault::Sun);
        }
        let uf = [s[2] / n, 0.0, -s[0] / n];
        let vf = [
            s[1] * uf[2] - s[2] * uf[1],
            s[2] * uf[0] - s[0] * uf[2],
            s[0] * uf[1] - s[1] * uf[0],
        ];
        let u0 = (dot64(centre, wide(uf)) - grid[0] as f64 * 0.5 * dx as f64) as f32;
        let v0 = (dot64(centre, wide(vf)) - grid[1] as f64 * 0.5 * dy as f64) as f32;
        View::from_parts(s, uf, vf, u0, v0, grid, dx, dy)
    }
    /// (cell x, cell y, depth along the sun).
    #[inline(always)]
    pub fn project(&self, a: V) -> [f64; 3] {
        let p = wide(a);
        [
            (dot64(self.u, p) - self.u0) / self.dx,
            (dot64(self.v, p) - self.v0) / self.dy,
            dot64(self.d, p),
        ]
    }
    /// Conservative fine rectangle of a point set, clipped to the table.
    /// `pad` is in world metres. None when nothing can touch the table, or when
    /// a point is not finite (the caller then invalidates the whole table).
    pub fn footprint(&self, pts: &[V], pad: f64) -> Option<Rect> {
        let (w, h) = (self.grid[0] as f64, self.grid[1] as f64);
        let (rx, ry) = (pad / self.dx, pad / self.dy);
        let mut lo = [f64::INFINITY; 2];
        let mut hi = [f64::NEG_INFINITY; 2];
        for p in pts {
            let q = self.project(*p);
            if !(q[0].is_finite() && q[1].is_finite()) {
                return None;
            }
            lo = [lo[0].min(q[0]), lo[1].min(q[1])];
            hi = [hi[0].max(q[0]), hi[1].max(q[1])];
        }
        if pts.is_empty() || hi[0] < -rx || hi[1] < -ry || lo[0] >= w + rx || lo[1] >= h + ry {
            return None;
        }
        let x0 = (lo[0] - rx).floor().max(0.0) as u32;
        let y0 = (lo[1] - ry).floor().max(0.0) as u32;
        let x1 = (((hi[0] + rx).floor().max(0.0) as u64) + 1).min(self.grid[0] as u64) as u32;
        let y1 = (((hi[1] + ry).floor().max(0.0) as u64) + 1).min(self.grid[1] as u64) as u32;
        (x0 < x1 && y0 < y1).then_some(Rect { x0, y0, x1, y1 })
    }
    pub fn whole(&self) -> Rect {
        Rect {
            x0: 0,
            y0: 0,
            x1: self.grid[0],
            y1: self.grid[1],
        }
    }
}

fn fnv(words: &[u32]) -> u32 {
    let mut h = 0x811c_9dc5_u32;
    for w in words {
        for b in w.to_le_bytes() {
            h = (h ^ b as u32).wrapping_mul(0x0100_0193);
        }
    }
    h
}
fn as_bytes(w: &[u32]) -> &[u8] {
    // SAFETY: u32 has no padding and u8 has alignment 1.
    unsafe { std::slice::from_raw_parts(w.as_ptr().cast::<u8>(), w.len() * 4) }
}
fn zeroed(words: usize) -> Option<Vec<u32>> {
    let mut v = Vec::new();
    v.try_reserve_exact(words).ok()?;
    v.resize(words, 0);
    Some(v)
}

/// Header and coarse table. Immutable once published to a frame.
pub struct DirBuf {
    pub words: Vec<u32>,
}
impl DirBuf {
    /// Every coarse entry starts as all zero, which decodes as `State::Unknown`.
    pub fn new(
        view: &View,
        snapshot: u32,
        epoch: u32,
        page_cap: u32,
        flags: u32,
    ) -> Result<DirBuf, Fault> {
        let [w, h] = view.grid;
        let (cw, ch) = (w >> PAGE_SHIFT, h >> PAGE_SHIFT);
        if epoch == 0 || page_cap >= 1 << 24 {
            return Err(Fault::Size);
        }
        let count = HEAD_WORDS + COARSE_WORDS * (cw as usize) * (ch as usize);
        let mut a = zeroed(count).ok_or(Fault::Size)?;
        for i in 0..3 {
            a[H_SUN + i] = view.s[i].to_bits();
            a[H_U + i] = view.uf[i].to_bits();
            a[H_V + i] = view.vf[i].to_bits();
        }
        a[H_BASE] = (HEAD_WORDS as f32).to_bits();
        a[H_U + 3] = (view.u0 as f32).to_bits();
        a[H_V + 3] = (view.v0 as f32).to_bits();
        a[H_W] = (w as f32).to_bits();
        a[H_H] = (h as f32).to_bits();
        a[H_DX] = (view.dx as f32).to_bits();
        a[H_DY] = (view.dy as f32).to_bits();
        a[H_SNAPSHOT] = snapshot;
        a[H_EPOCH] = epoch;
        a[H_CW] = cw;
        a[H_CH] = ch;
        a[H_MAGIC] = MAGIC;
        a[H_PAGE_CAP] = page_cap;
        a[H_PAGE_WORDS] = PAGE_WORDS as u32;
        a[H_FLAGS] = flags;
        a[H_DIR_WORDS] = count as u32;
        let mut d = DirBuf { words: a };
        d.seal_header();
        Ok(d)
    }
    /// Copy for the next generation. Untouched entries keep their proofs, the
    /// caller invalidates every footprint that changed before publishing.
    pub fn fork(&self, snapshot: u32, epoch: u32) -> Result<DirBuf, Fault> {
        if epoch == 0 {
            return Err(Fault::Size);
        }
        let mut words = Vec::new();
        words
            .try_reserve_exact(self.words.len())
            .map_err(|_| Fault::Size)?;
        words.extend_from_slice(&self.words);
        words[H_SNAPSHOT] = snapshot;
        words[H_EPOCH] = epoch;
        let mut d = DirBuf { words };
        d.seal_header();
        Ok(d)
    }
    pub fn ticket(&self) -> Ticket {
        Ticket {
            snapshot: self.words[H_SNAPSHOT],
            epoch: self.words[H_EPOCH],
        }
    }
    pub fn coarse_grid(&self) -> [u32; 2] {
        [self.words[H_CW], self.words[H_CH]]
    }
    pub fn fine_grid(&self) -> [u32; 2] {
        [
            self.words[H_CW] << PAGE_SHIFT,
            self.words[H_CH] << PAGE_SHIFT,
        ]
    }
    pub fn get(&self, ci: usize) -> Coarse {
        let e = &self.words[HEAD_WORDS + COARSE_WORDS * ci..][..COARSE_WORDS];
        Coarse {
            hi: f32::from_bits(e[0]),
            lo: f32::from_bits(e[1]),
            page: e[2],
            seal: e[3],
        }
    }
    pub fn set(&mut self, ci: usize, c: Coarse) {
        let e = &mut self.words[HEAD_WORDS + COARSE_WORDS * ci..][..COARSE_WORDS];
        e.copy_from_slice(&[c.hi.to_bits(), c.lo.to_bits(), c.page, c.seal]);
    }
    /// Last step before publishing. Counts pages and writes the header check.
    pub fn seal_header(&mut self) {
        let used = self.words[HEAD_WORDS..]
            .chunks_exact(COARSE_WORDS)
            .filter(|e| e[3] & 3 != 0 && e[2] != 0)
            .count();
        self.words[H_PAGES_USED] = used as u32;
        self.words[H_CHECK] = fnv(&self.words[..H_CHECK]);
    }
    /// CPU gate before binding. Any error means bind `NULL_DIR` instead.
    pub fn validate(words: &[u32], pool_words: usize, sun: V, snapshot: u32) -> Result<(), Fault> {
        if words.len() < HEAD_WORDS || words[H_DIR_WORDS] as usize != words.len() {
            return Err(Fault::Size);
        }
        if words[H_MAGIC] != MAGIC || f32::from_bits(words[H_BASE]) != HEAD_WORDS as f32 {
            return Err(Fault::Magic);
        }
        if words[H_CHECK] != fnv(&words[..H_CHECK]) {
            return Err(Fault::Check);
        }
        if (0..3).any(|i| words[H_SUN + i] != sun[i].to_bits()) {
            return Err(Fault::Sun);
        }
        if words[H_SNAPSHOT] != snapshot || words[H_EPOCH] == 0 {
            return Err(Fault::Snapshot);
        }
        if !words[..16].iter().all(|x| f32::from_bits(*x).is_finite()) {
            return Err(Fault::NonFinite);
        }
        let (cw, ch) = (words[H_CW], words[H_CH]);
        let (w, h) = (f32::from_bits(words[H_W]), f32::from_bits(words[H_H]));
        let grid = cw != 0 && ch != 0 && cw <= 2048 && ch <= 2048;
        if !grid || w != (cw << PAGE_SHIFT) as f32 || h != (ch << PAGE_SHIFT) as f32 {
            return Err(Fault::Grid);
        }
        if !(f32::from_bits(words[H_DX]) > 0.0 && f32::from_bits(words[H_DY]) > 0.0) {
            return Err(Fault::Grid);
        }
        if words.len() != HEAD_WORDS + COARSE_WORDS * cw as usize * ch as usize {
            return Err(Fault::Size);
        }
        let cap = words[H_PAGE_CAP];
        if words[H_PAGE_WORDS] != PAGE_WORDS as u32 || cap as usize * PAGE_WORDS > pool_words {
            return Err(Fault::Pool);
        }
        for e in words[HEAD_WORDS..].chunks_exact(COARSE_WORDS) {
            let state = e[3] & 3;
            let paged = e[2] != 0;
            let hi = f32::from_bits(e[0]);
            let bad = e[2] > cap
                || (paged && (e[3] >> 2 == 0 || state == 1))
                || (state == 1 && (e[0] != EMPTY[0].to_bits() || e[1] != EMPTY[1].to_bits()))
                || (state >= 2 && hi.is_nan())
                || (state == 3 && !(f32::from_bits(e[1]) <= hi));
            if bad {
                return Err(Fault::Check);
            }
        }
        Ok(())
    }
    pub fn bytes(&self) -> &[u8] {
        as_bytes(&self.words)
    }
}

/// Fine pages. A slot is rewritten only while no in-flight directory names it.
pub struct PoolBuf {
    pub words: Vec<u32>,
    pub free: Vec<u32>,
    pub next_code: u32,
}
impl PoolBuf {
    pub fn new(page_cap: u32) -> Result<PoolBuf, Fault> {
        if page_cap >= 1 << 24 {
            return Err(Fault::Budget);
        }
        let words = zeroed(page_cap as usize * PAGE_WORDS).ok_or(Fault::Budget)?;
        let mut free = Vec::new();
        free.try_reserve_exact(page_cap as usize)
            .map_err(|_| Fault::Budget)?;
        free.extend((0..page_cap).rev());
        Ok(PoolBuf {
            words,
            free,
            next_code: 1,
        })
    }
    pub fn page_cap(&self) -> u32 {
        (self.words.len() / PAGE_WORDS) as u32
    }
    /// None when the budget is exhausted. The coarse cell then stays page-less.
    pub fn alloc(&mut self) -> Option<u32> {
        self.free.pop()
    }
    /// Order matters for a mirror in GPU-visible memory: clear the code, write
    /// the body, then the code. Returns the code for the coarse seal.
    pub fn write(
        &mut self,
        slot: u32,
        owner: u32,
        valid: u64,
        hi: &[f32; PAGE_CELLS],
        lo: &[f32; PAGE_CELLS],
    ) -> u32 {
        let code = self.next_code;
        self.next_code = if code >= (1 << 30) - 1 { 1 } else { code + 1 };
        let p = &mut self.words[slot as usize * PAGE_WORDS..][..PAGE_WORDS];
        p[0] = 0;
        for k in 0..PAGE_CELLS {
            p[PAGE_HEAD_WORDS + 2 * k] = hi[k].to_bits();
            p[PAGE_HEAD_WORDS + 2 * k + 1] = lo[k].to_bits();
        }
        p[2] = valid as u32;
        p[3] = (valid >> 32) as u32;
        p[1] = owner;
        p[0] = code;
        code
    }
    /// Only after the last GPU use of the last directory that names the slot.
    pub fn release(&mut self, slot: u32) {
        let p = slot as usize * PAGE_WORDS;
        if p < self.words.len() && !self.free.contains(&slot) {
            self.words[p] = 0;
            self.free.push(slot);
        }
    }
    pub fn page_bytes(slot: u32) -> std::ops::Range<usize> {
        let a = slot as usize * PAGE_BYTES;
        a..a + PAGE_BYTES
    }
    pub fn bytes(&self) -> &[u8] {
        as_bytes(&self.words)
    }
}

pub struct Policy {
    /// Metres by which the page must tighten a coarse bound to deserve memory.
    pub min_gain: f32,
}
impl Default for Policy {
    fn default() -> Self {
        Policy { min_gain: 0.0 }
    }
}

#[derive(Default, Debug)]
pub struct Dirty {
    /// Slots written by this job. P2 uploads `PoolBuf::page_bytes` of each.
    pub pages: Vec<u32>,
    /// Slots the replaced entries named. Release after the old generation ends.
    pub retired: Vec<u32>,
    /// Coarse cells written.
    pub coarse: Option<Rect>,
    /// Pages wanted but not allocated.
    pub dropped: u32,
}

/// One caster object under one light profile.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Footprint {
    pub object: u64,
    pub version: u32,
    pub rect: Rect,
}

/// Reference two-level commit of one page-aligned strip of fine planes.
/// `hi` and `lo` are row major over `rect`, produced by S1 `upper` and S2 `lower`
/// from the same snapshot. A stale ticket is rejected before any write.
pub fn commit_strip(
    ticket: Ticket,
    rect: Rect,
    hi: &[f32],
    lo: &[f32],
    dir: &mut DirBuf,
    pool: &mut PoolBuf,
    policy: &Policy,
    dirty: &mut Dirty,
) -> Result<(), Fault> {
    if ticket != dir.ticket() {
        return Err(Fault::Snapshot);
    }
    let [gw, gh] = dir.fine_grid();
    let n = rect.x1 > rect.x0 && rect.y1 > rect.y0 && rect.x1 <= gw && rect.y1 <= gh;
    if !n || !rect.aligned() || hi.len() != rect.w() * rect.h() || lo.len() != hi.len() {
        return Err(Fault::Grid);
    }
    if pool.page_cap() < dir.words[H_PAGE_CAP] {
        return Err(Fault::Pool);
    }
    let cw = dir.words[H_CW] as usize;
    let pages = rect.pages();
    let w = rect.w();
    for py in pages.y0..pages.y1 {
        for px in pages.x0..pages.x1 {
            let mut ph = [UNKNOWN[0]; PAGE_CELLS];
            let mut pl = [UNKNOWN[1]; PAGE_CELLS];
            let mut valid = 0u64;
            let (mut top, mut least) = (f32::NEG_INFINITY, f32::INFINITY);
            let (mut floor, mut best) = (f32::INFINITY, f32::NEG_INFINITY);
            let mut empty = true;
            for k in 0..PAGE_CELLS {
                let x = (px << PAGE_SHIFT) as usize + (k & 7) - rect.x0 as usize;
                let y = (py << PAGE_SHIFT) as usize + (k >> 3) - rect.y0 as usize;
                let (h, l) = (hi[y * w + x], lo[y * w + x]);
                // Anything unexpected becomes an unknown cell, never an empty one.
                let good = h.is_finite() && h >= EMPTY[0] && l <= h;
                if good {
                    valid |= 1 << k;
                    ph[k] = h;
                    pl[k] = if l > EMPTY[1] { l } else { EMPTY[1] };
                }
                let (h, proof) = if good {
                    (h, if l > EMPTY[1] { l } else { f32::NEG_INFINITY })
                } else {
                    (UNKNOWN[0], UNKNOWN[1])
                };
                empty &= good && h == EMPTY[0];
                top = top.max(h);
                least = least.min(h);
                floor = floor.min(proof);
                best = best.max(proof);
            }
            let ci = py as usize * cw + px as usize;
            let old = dir.get(ci);
            // An invalidated entry was already reported by `invalidate`.
            if old.page != 0 && old.seal & 3 != 0 {
                dirty.retired.push(old.page - 1);
            }
            let entry = if empty {
                Coarse {
                    hi: EMPTY[0],
                    lo: EMPTY[1],
                    page: 0,
                    seal: State::Empty as u32,
                }
            } else {
                let g1 = if top > least { top - least } else { 0.0 };
                let g2 = if best > floor { best - floor } else { 0.0 };
                let mut page = 0;
                let mut code = 0;
                if valid != 0 && g1.max(g2) > policy.min_gain {
                    match pool.alloc() {
                        Some(slot) if slot < dir.words[H_PAGE_CAP] => {
                            code = pool.write(slot, ci as u32, valid, &ph, &pl);
                            page = slot + 1;
                            dirty.pages.push(slot);
                        }
                        Some(slot) => {
                            pool.free.push(slot);
                            dirty.dropped += 1;
                        }
                        None => dirty.dropped += 1,
                    }
                }
                if top == f32::INFINITY && page == 0 {
                    Coarse::UNKNOWN
                } else {
                    let state = if floor > f32::NEG_INFINITY && top < f32::INFINITY {
                        State::Cover
                    } else {
                        State::Upper
                    };
                    let lo = if state == State::Cover {
                        floor
                    } else {
                        f32::NEG_INFINITY
                    };
                    Coarse {
                        hi: top,
                        lo,
                        page,
                        seal: state as u32 | code << 2,
                    }
                }
            };
            dir.set(ci, entry);
        }
    }
    dirty.coarse = Some(dirty.coarse.map_or(pages, |r| r.union(pages)));
    Ok(())
}

/// Marks every coarse cell touched by a fine rectangle as unknown. `page` and
/// the code stay readable for P2 bookkeeping and are listed in `retired`.
/// Run on a forked directory, then `seal_header` before publishing.
pub fn invalidate(dir: &mut DirBuf, rect: Rect, retired: &mut Vec<u32>) -> Rect {
    let [cw, ch] = dir.coarse_grid();
    let p = rect.pages();
    let p = Rect {
        x0: p.x0.min(cw),
        y0: p.y0.min(ch),
        x1: p.x1.min(cw),
        y1: p.y1.min(ch),
    };
    for y in p.y0..p.y1 {
        for x in p.x0..p.x1 {
            let ci = (y * cw + x) as usize;
            let mut e = dir.get(ci);
            if e.page != 0 && e.seal & 3 != 0 {
                retired.push(e.page - 1);
            }
            e.seal &= !3;
            dir.set(ci, e);
        }
    }
    p
}

/// C02 `light07::classify`. -1 outside, 0 ambiguous, 1 lit, 2 dark.
#[inline(always)]
pub fn classify(range: [f32; 2], z: f32) -> i32 {
    if range[0] < z + LIT_MARGIN {
        1
    } else if range[1] > z + DARK_NEAR && range[0] < z + DARK_FAR {
        2
    } else {
        0
    }
}

fn fl(w: u32) -> f32 {
    f32::from_bits(w)
}
fn dot32(a: V, b: V) -> f32 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

/// CPU reference of the shader lookup, in f32. `o` already includes the 0.12 m
/// lift. The GPU may contract the dot products, the SS07 margins cover that.
pub fn query(dir: &[u32], pool: &[u32], o: V, ray: V) -> i32 {
    if dir.len() < HEAD_WORDS || !(fl(dir[H_BASE]) >= 16.0) || dir[H_MAGIC] != MAGIC {
        return -1;
    }
    if (0..3).any(|i| ray[i].to_bits() != dir[H_SUN + i]) || !o.iter().all(|x| x.abs() < DOMAIN) {
        return -1;
    }
    let u = [fl(dir[H_U]), fl(dir[H_U + 1]), fl(dir[H_U + 2])];
    let v = [fl(dir[H_V]), fl(dir[H_V + 1]), fl(dir[H_V + 2])];
    let cx = (dot32(o, u) - fl(dir[H_U + 3])) / fl(dir[H_DX]);
    let cy = (dot32(o, v) - fl(dir[H_V + 3])) / fl(dir[H_DY]);
    if !(cx >= 0.0 && cy >= 0.0 && cx < fl(dir[H_W]) && cy < fl(dir[H_H])) {
        return -1;
    }
    let (fx, fy) = (cx as u32, cy as u32);
    let ci = (fy >> PAGE_SHIFT) * dir[H_CW] + (fx >> PAGE_SHIFT);
    let at = HEAD_WORDS + COARSE_WORDS * ci as usize;
    let Some(e) = dir.get(at..at + COARSE_WORDS) else {
        return -1;
    };
    if e[3] & 3 == 0 {
        return 0;
    }
    let z = dot32(o, ray);
    let c = classify([fl(e[0]), fl(e[1])], z);
    if c != 0 {
        return c;
    }
    let slot = e[2].wrapping_sub(1);
    if slot >= dir[H_PAGE_CAP] {
        return 0;
    }
    let base = slot as usize * PAGE_WORDS;
    let Some(p) = pool.get(base..base + PAGE_WORDS) else {
        return 0;
    };
    let k = ((fy & 7) * 8 + (fx & 7)) as usize;
    let valid = (p[2] as u64 | (p[3] as u64) << 32) >> k & 1;
    if p[0] != e[3] >> 2 || p[1] != ci || valid == 0 {
        return 0;
    }
    classify(
        [
            fl(p[PAGE_HEAD_WORDS + 2 * k]),
            fl(p[PAGE_HEAD_WORDS + 2 * k + 1]),
        ],
        z,
    )
}

pub struct Budget {
    pub grid: [u32; 2],
    pub page_cap: u32,
    /// Fine rows rasterised at once by each worker.
    pub strip_rows: u32,
    pub threads: u32,
    /// Pages copied through a staging area. 0 when written straight to shared memory.
    pub staging_pages: u32,
    /// Directory generations alive at once. 2 while a light or scene switch is in flight.
    pub generations: u32,
}
pub fn dir_bytes(grid: [u32; 2]) -> u64 {
    4 * (HEAD_WORDS as u64
        + COARSE_WORDS as u64 * (grid[0] >> PAGE_SHIFT) as u64 * (grid[1] >> PAGE_SHIFT) as u64)
}
/// Upper bound of the bytes this design holds at once for one light profile.
pub fn peak_bytes(b: &Budget) -> u64 {
    b.generations as u64 * dir_bytes(b.grid)
        + b.page_cap as u64 * PAGE_BYTES as u64
        + b.threads as u64 * b.strip_rows as u64 * b.grid[0] as u64 * 8
        + b.staging_pages as u64 * PAGE_BYTES as u64
}

/// Same budget when DIR and POOL are concatenated into one immutable buffer per
/// generation (S4 single-buffer entry). Every generation then owns a full copy
/// of the pool, and the builder keeps its private pool besides.
pub fn peak_bytes_concat(b: &Budget) -> u64 {
    let pool = b.page_cap as u64 * PAGE_BYTES as u64;
    b.generations as u64 * (dir_bytes(b.grid) + pool)
        + pool
        + b.threads as u64 * b.strip_rows as u64 * b.grid[0] as u64 * 8
}

#[cfg(test)]
mod tests {
    use super::*;

    const S: V = [0.0, 0.0, 1.0];
    fn view(grid: [u32; 2]) -> View {
        View::from_parts(
            S,
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            0.0,
            0.0,
            grid,
            1.0,
            1.0,
        )
        .unwrap()
    }
    fn at(x: u32, y: u32, z: f32) -> V {
        [x as f32 + 0.5, y as f32 + 0.5, z]
    }
    fn dense(h: f32, l: f32, z: f32) -> i32 {
        if h.is_finite() && h >= EMPTY[0] && l <= h {
            classify([h, l], z)
        } else {
            0
        }
    }
    const ZS: [f32; 9] = [-2000.0, -990.0, -3.0, 0.0, 4.4, 7.0, 9.52, 20.0, 5000.0];

    fn build(grid: [u32; 2], cap: u32, hi: &[f32], lo: &[f32]) -> (DirBuf, PoolBuf, Dirty) {
        let v = view(grid);
        let mut dir = DirBuf::new(&v, 7, 1, cap, FLAG_LOWER | FLAG_UPPER).unwrap();
        let mut pool = PoolBuf::new(cap).unwrap();
        let mut dirty = Dirty::default();
        commit_strip(
            dir.ticket(),
            v.whole(),
            hi,
            lo,
            &mut dir,
            &mut pool,
            &Policy::default(),
            &mut dirty,
        )
        .unwrap();
        dir.seal_header();
        (dir, pool, dirty)
    }
    /// Every answer is either the dense SS07 answer or AMBIG. With a page and a
    /// valid cell it is exactly the dense answer.
    fn sound(grid: [u32; 2], dir: &DirBuf, pool: &PoolBuf, hi: &[f32], lo: &[f32]) -> [u32; 3] {
        let mut stats = [0u32; 3];
        for y in 0..grid[1] {
            for x in 0..grid[0] {
                let i = (y * grid[0] + x) as usize;
                let e = dir.get(((y >> 3) * (grid[0] >> 3) + (x >> 3)) as usize);
                for z in ZS {
                    let want = dense(hi[i], lo[i], z);
                    let got = query(&dir.words, &pool.words, at(x, y, z), S);
                    assert!(
                        got == want || got == 0,
                        "cell {x},{y} z {z} got {got} want {want}"
                    );
                    if e.page != 0 {
                        assert_eq!(got, want, "paged cell {x},{y} z {z}");
                    }
                    stats[0] += 1;
                    stats[1] += (got != 0) as u32;
                    stats[2] += (want != 0) as u32;
                }
            }
        }
        stats
    }

    #[test]
    fn sizes() {
        assert_eq!(std::mem::size_of::<Coarse>(), 16);
        assert_eq!(PAGE_BYTES, 528);
        assert_eq!(PAGE_BYTES % 16, 0);
        assert_eq!(HEAD_WORDS * 4, 128);
        assert_eq!(dir_bytes([2048, 2048]), 1_048_704);
        assert_eq!(dir_bytes([3072, 1024]), 786_560);
        let b = Budget {
            grid: [2048, 2048],
            page_cap: 16384,
            strip_rows: 64,
            threads: 4,
            staging_pages: 0,
            generations: 2,
        };
        assert_eq!(
            peak_bytes(&b),
            2 * 1_048_704 + 16384 * 528 + 4 * 64 * 2048 * 8
        );
        assert_eq!(peak_bytes(&b), 14_942_464);
        assert_eq!(
            peak_bytes_concat(&b),
            2 * (1_048_704 + 8_650_752) + 8_650_752 + 4_194_304
        );
        assert_eq!(peak_bytes_concat(&b), 32_243_968);
        assert_eq!(2048u64 * 2048 * 8, 33_554_432); // dense SS07 day table, one generation
        assert_eq!(PoolBuf::page_bytes(3), 1584..2112);
    }

    #[test]
    fn null_and_zero_are_never_empty() {
        assert_eq!(query(&NULL_DIR, &[], at(1, 1, 0.0), S), -1);
        let v = view([16, 16]);
        // Fresh directory: every entry is physically zero, so unknown.
        let dir = DirBuf::new(&v, 7, 1, 4, 0).unwrap();
        let pool = PoolBuf::new(4).unwrap();
        for z in ZS {
            assert_eq!(query(&dir.words, &pool.words, at(3, 3, z), S), 0);
        }
        // An entry that names a zero page with a valid-looking seal still fails.
        let mut dir = dir;
        dir.set(
            0,
            Coarse {
                hi: 50.0,
                lo: f32::NEG_INFINITY,
                page: 1,
                seal: State::Upper as u32 | 9 << 2,
            },
        );
        assert_eq!(query(&dir.words, &pool.words, at(3, 3, 0.0), S), 0);
        // Even a corrupt entry with code 0 cannot use a zero page.
        dir.set(
            0,
            Coarse {
                hi: 50.0,
                lo: f32::NEG_INFINITY,
                page: 1,
                seal: State::Upper as u32,
            },
        );
        assert_eq!(query(&dir.words, &pool.words, at(3, 3, 0.0), S), 0);
        // Outside, wrong sun, non-finite origin.
        assert_eq!(query(&dir.words, &pool.words, [-0.5, 1.0, 0.0], S), -1);
        assert_eq!(query(&dir.words, &pool.words, [16.0, 1.0, 0.0], S), -1);
        assert_eq!(
            query(&dir.words, &pool.words, at(1, 1, 0.0), [0.0, 1.0, 0.0]),
            -1
        );
        assert_eq!(query(&dir.words, &pool.words, [f32::NAN, 1.0, 0.0], S), -1);
        assert_eq!(query(&dir.words, &pool.words, [1.0, 1.0, 40000.0], S), -1);
    }

    fn scene() -> (Vec<f32>, Vec<f32>) {
        // 16 x 16 fine cells, four pages.
        let mut hi = vec![EMPTY[0]; 256];
        let mut lo = vec![EMPTY[1]; 256];
        for y in 0..16 {
            for x in 0..16 {
                let i = y * 16 + x;
                if x >= 8 && y < 8 {
                    hi[i] = 10.0; // uniform cover
                    lo[i] = 5.0;
                } else if x < 8 && y >= 8 && x >= 4 {
                    hi[i] = 10.0; // half a page covered
                    lo[i] = 5.0;
                } else if x >= 8 && y >= 8 {
                    hi[i] = 3.0 + x as f32; // varied roofs, cover only on the left
                    lo[i] = if x < 12 { 2.0 } else { EMPTY[1] };
                }
            }
        }
        (hi, lo)
    }

    #[test]
    fn three_states_and_pages() {
        let (hi, lo) = scene();
        let (dir, pool, dirty) = build([16, 16], 8, &hi, &lo);
        assert_eq!(dir.get(0).state(), State::Empty);
        assert_eq!(dir.get(0).page, 0);
        assert_eq!(
            dir.get(1),
            Coarse {
                hi: 10.0,
                lo: 5.0,
                page: 0,
                seal: State::Cover as u32
            }
        );
        assert_eq!(dir.get(2).state(), State::Upper);
        assert!(dir.get(2).page != 0 && dir.get(2).code() != 0);
        assert_eq!(dir.get(3).state(), State::Upper);
        assert_eq!(dirty.pages.len(), 2);
        assert_eq!(dirty.dropped, 0);
        assert_eq!(dir.words[H_PAGES_USED], 2);
        let q = |x, y, z| query(&dir.words, &pool.words, at(x, y, z), S);
        assert_eq!(q(1, 1, -50000.0), -1); // outside the 32768 domain
        assert_eq!(q(1, 1, -2000.0), 1); // empty page, no page read
        assert_eq!(q(9, 1, 20.0), 1); // coarse lit
        assert_eq!(q(9, 1, 0.0), 2); // coarse dark
        assert_eq!(q(9, 1, 7.0), 0); // inside the caster interval
        assert_eq!(q(1, 9, 0.0), 1); // fine page: empty half
        assert_eq!(q(5, 9, 0.0), 2); // fine page: covered half
        assert_eq!(q(5, 9, 9.52), 1); // 10 < 9.52 + 0.49
        assert_eq!(q(5, 9, 9.5), 0); // 10 is not below 9.99, and 5 is not above 10.17
        assert_eq!(q(13, 9, 0.0), 0); // no cover proof on the right
        assert_eq!(q(9, 9, 0.0), 2);
        assert_eq!(DirBuf::validate(&dir.words, pool.words.len(), S, 7), Ok(()));
        let s = sound([16, 16], &dir, &pool, &hi, &lo);
        assert_eq!(s[1], s[2]); // enough pages: no certificate lost against dense
    }

    #[test]
    fn budget_drop_is_ambiguous_not_empty() {
        let (hi, lo) = scene();
        let (dir, pool, dirty) = build([16, 16], 1, &hi, &lo);
        assert_eq!((dirty.pages.len(), dirty.dropped), (1, 1));
        let s = sound([16, 16], &dir, &pool, &hi, &lo);
        assert!(s[1] < s[2]);
        let (dir, pool, dirty) = build([16, 16], 0, &hi, &lo);
        assert_eq!((dirty.pages.len(), dirty.dropped), (0, 2));
        sound([16, 16], &dir, &pool, &hi, &lo);
        assert_eq!(DirBuf::validate(&dir.words, pool.words.len(), S, 7), Ok(()));
    }

    #[test]
    fn page_fault_code_owner_valid() {
        let (hi, lo) = scene();
        let (dir, pool, _) = build([16, 16], 8, &hi, &lo);
        let e = dir.get(2);
        let base = (e.page as usize - 1) * PAGE_WORDS;
        let probe = |d: &DirBuf, p: &PoolBuf| query(&d.words, &p.words, at(5, 9, 0.0), S);
        assert_eq!(probe(&dir, &pool), 2);
        for word in [0usize, 1] {
            let mut p = PoolBuf {
                words: pool.words.clone(),
                free: vec![],
                next_code: 99,
            };
            p.words[base + word] ^= 1;
            assert_eq!(probe(&dir, &p), 0);
        }
        let mut p = PoolBuf {
            words: pool.words.clone(),
            free: vec![],
            next_code: 99,
        };
        p.words[base + 2] &= !(1 << 13); // cell (5, 1) of the page, k = 13
        assert_eq!(probe(&dir, &p), 0);
        // The slot was recycled for another owner by a late writer.
        let mut p = PoolBuf {
            words: pool.words.clone(),
            free: vec![],
            next_code: 99,
        };
        p.write(e.page - 1, 3, !0, &[EMPTY[0]; 64], &[EMPTY[1]; 64]);
        assert_eq!(probe(&dir, &p), 0);
        // Page index beyond the backed pool.
        let mut d = DirBuf {
            words: dir.words.clone(),
        };
        d.words[H_PAGE_CAP] = e.page - 1;
        assert_eq!(probe(&d, &pool), 0);
        // Truncated pool on the CPU reference.
        assert_eq!(
            query(&dir.words, &pool.words[..base + 8], at(5, 9, 0.0), S),
            0
        );
    }

    #[test]
    fn bad_input_cells_are_unknown() {
        let (mut hi, mut lo) = scene();
        hi[0] = f32::NAN; // in the otherwise empty page
        hi[9 * 16 + 5] = f32::INFINITY;
        lo[16 + 9] = 11.0; // lower above upper
        let (dir, pool, _) = build([16, 16], 8, &hi, &lo);
        assert_ne!(dir.get(0).state(), State::Empty);
        let q = |x, y, z| query(&dir.words, &pool.words, at(x, y, z), S);
        assert_eq!(q(0, 0, 0.0), 0);
        assert_eq!(q(1, 0, 0.0), 1); // neighbours keep their proof through the page
        assert_eq!(q(5, 9, 0.0), 0);
        assert_eq!(q(9, 1, 0.0), 0);
        assert_eq!(q(10, 1, 0.0), 2);
        sound([16, 16], &dir, &pool, &hi, &lo);
        // Without a page the same coarse cell is wholly unknown.
        let (dir, pool, _) = build([16, 16], 0, &hi, &lo);
        assert_eq!(dir.get(0), Coarse::UNKNOWN);
        assert_eq!(query(&dir.words, &pool.words, at(1, 0, 0.0), S), 0);
    }

    #[test]
    fn stale_ticket_and_validate() {
        let (hi, lo) = scene();
        let (dir, mut pool, _) = build([16, 16], 8, &hi, &lo);
        let old = dir.ticket();
        let mut next = dir.fork(8, 2).unwrap();
        let mut dirty = Dirty::default();
        let v = view([16, 16]);
        let before = next.words.clone();
        let r = commit_strip(
            old,
            v.whole(),
            &hi,
            &lo,
            &mut next,
            &mut pool,
            &Policy::default(),
            &mut dirty,
        );
        assert_eq!(r, Err(Fault::Snapshot));
        assert_eq!(before, next.words);
        assert!(dirty.pages.is_empty());
        assert_eq!(
            DirBuf::validate(&next.words, pool.words.len(), S, 8),
            Ok(())
        );
        assert_eq!(
            DirBuf::validate(&next.words, pool.words.len(), S, 7),
            Err(Fault::Snapshot)
        );
        assert_eq!(
            DirBuf::validate(&next.words, pool.words.len(), [0.0, 1.0, 0.0], 8),
            Err(Fault::Sun)
        );
        assert_eq!(DirBuf::validate(&next.words, 10, S, 8), Err(Fault::Pool));
        let mut bad = next.words.clone();
        bad[H_EPOCH] += 1;
        assert_eq!(
            DirBuf::validate(&bad, pool.words.len(), S, 8),
            Err(Fault::Check)
        );
        assert_eq!(DirBuf::validate(&NULL_DIR, 0, S, 8), Err(Fault::Size));
        assert_eq!(
            View::from_parts(
                S,
                [1.0, 0.0, 0.0],
                [0.0, 1.0, 0.0],
                0.0,
                0.0,
                [12, 16],
                1.0,
                1.0
            )
            .err(),
            Some(Fault::Grid)
        );
        assert_eq!(
            View::from_parts(
                [0.0, 0.0, 1.01],
                [1.0, 0.0, 0.0],
                [0.0, 1.0, 0.0],
                0.0,
                0.0,
                [16, 16],
                1.0,
                1.0
            )
            .err(),
            Some(Fault::Sun)
        );
    }

    #[test]
    fn per_object_invalidate_reuses_the_rest() {
        let (hi, lo) = scene();
        let (dir, mut pool, _) = build([16, 16], 8, &hi, &lo);
        let v = view([16, 16]);
        // An object standing in the lower left page changes.
        let foot = v
            .footprint(&[[4.2, 9.0, 5.0], [7.9, 15.5, 10.0]], 0.05)
            .unwrap();
        assert_eq!(
            foot,
            Rect {
                x0: 4,
                y0: 8,
                x1: 8,
                y1: 16
            }
        );
        let mut next = dir.fork(8, 2).unwrap();
        let mut retired = Vec::new();
        let touched = invalidate(&mut next, foot, &mut retired);
        next.seal_header();
        assert_eq!(
            touched,
            Rect {
                x0: 0,
                y0: 1,
                x1: 1,
                y1: 2
            }
        );
        assert_eq!(retired, vec![dir.get(2).page - 1]);
        assert_eq!(
            DirBuf::validate(&next.words, pool.words.len(), S, 8),
            Ok(())
        );
        for z in ZS {
            assert_eq!(query(&next.words, &pool.words, at(5, 9, z), S), 0);
            assert_eq!(query(&next.words, &pool.words, at(1, 9, z), S), 0);
            for (x, y) in [(1, 1), (9, 1), (9, 9), (13, 9)] {
                let a = query(&dir.words, &pool.words, at(x, y, z), S);
                assert_eq!(query(&next.words, &pool.words, at(x, y, z), S), a);
            }
        }
        // The old generation still answers from its untouched page.
        assert_eq!(query(&dir.words, &pool.words, at(5, 9, 0.0), S), 2);
        // Rebuild only that page: the object is gone, the page becomes empty.
        let strip = touched_fine(touched);
        let mut dirty = Dirty::default();
        let (h2, l2) = (vec![EMPTY[0]; 64], vec![EMPTY[1]; 64]);
        let mut third = next.fork(8, 3).unwrap();
        commit_strip(
            third.ticket(),
            strip,
            &h2,
            &l2,
            &mut third,
            &mut pool,
            &Policy::default(),
            &mut dirty,
        )
        .unwrap();
        third.seal_header();
        assert_eq!(third.get(2).state(), State::Empty);
        assert_eq!(query(&third.words, &pool.words, at(5, 9, 0.0), S), 1);
        assert!(dirty.retired.is_empty() && dirty.pages.is_empty());
        // The old page was not rewritten: the first generation is still exact.
        assert_eq!(query(&dir.words, &pool.words, at(5, 9, 0.0), S), 2);
        // Releasing too early degrades the old generation to ambiguous, never wrong.
        pool.release(retired[0]);
        pool.release(retired[0]);
        assert_eq!(pool.free.iter().filter(|s| **s == retired[0]).count(), 1);
        assert_eq!(query(&dir.words, &pool.words, at(5, 9, 0.0), S), 0);
        assert!(v.footprint(&[[-9.0, 1.0, 0.0]], 0.05).is_none());
        assert!(v.footprint(&[[f32::NAN, 1.0, 0.0]], 0.05).is_none());
    }
    fn touched_fine(p: Rect) -> Rect {
        Rect {
            x0: p.x0 << 3,
            y0: p.y0 << 3,
            x1: p.x1 << 3,
            y1: p.y1 << 3,
        }
    }

    #[test]
    fn random_planes_are_sound() {
        let mut seed = 0x2191_0707_u64;
        let mut next = move || {
            seed = seed
                .wrapping_mul(6364136223846793005)
                .wrapping_add(1442695040888963407);
            (seed >> 33) as u32
        };
        for round in 0..200 {
            let grid = [32u32, 24];
            let n = (grid[0] * grid[1]) as usize;
            let mut hi = vec![EMPTY[0]; n];
            let mut lo = vec![EMPTY[1]; n];
            for i in 0..n {
                let page = (i as u32 / grid[0] / 8) * 4 + (i as u32 % grid[0]) / 8;
                match (next() % 8, page % 3) {
                    (_, 0) if round % 2 == 0 => {}
                    (0, _) => {}
                    (1, _) => {
                        hi[i] = [f32::NAN, f32::INFINITY, -200000.0, f32::NEG_INFINITY]
                            [(next() % 4) as usize]
                    }
                    (2 | 3, _) => hi[i] = (next() % 1200) as f32 * 0.37 - 20.0,
                    _ => {
                        hi[i] = (next() % 1200) as f32 * 0.37 - 20.0;
                        lo[i] = hi[i] - (next() % 40) as f32 * 0.25
                            + if next() % 31 == 0 { 30.0 } else { 0.0 };
                    }
                }
            }
            let cap = [0u32, 3, 12][round % 3];
            let (dir, pool, dirty) = build(grid, cap, &hi, &lo);
            assert!(dirty.pages.len() as u32 <= cap);
            assert_eq!(DirBuf::validate(&dir.words, pool.words.len(), S, 7), Ok(()));
            sound(grid, &dir, &pool, &hi, &lo);
        }
    }
}
