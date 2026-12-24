//! SkyArc 219 · 07 · P1 · sun-space index layout, R2 (v2).
//!
//! Base ABI is unchanged from R1: MAGIC, 32-word header, 16-byte coarse entry,
//! 528-byte fine page and every value convention. R2 closes the validation
//! gaps found by N07, takes its ticket only from S6, and adds two optional
//! columns at the tail of DIR, located by formerly reserved header words:
//!   near  one word per coarse cell, the complete all-caster minimum (S5),
//!   aux   four words per coarse cell, the J07-01 mask trial.
//! A zero header word means the column does not exist.
//!
//! DIR  = header + coarse table [+ near column] [+ aux column]. Immutable once published.
//! POOL = sparse 8x8 fine pages, copy-on-write across generations.
//!
//! A physically missing or zero page, word or entry is never a proof.
//! No external crates. Thresholds belong to C02 (`light07`). NOT compiled in R2.
#![allow(dead_code)]

const _: () = assert!(cfg!(target_endian = "little"));

pub type V = [f32; 3];

pub const PAGE_SHIFT: u32 = 3;
pub const PAGE_SIDE: u32 = 8;
pub const PAGE_CELLS: usize = 64;
pub const HEAD_WORDS: usize = 32;
pub const COARSE_WORDS: usize = 4;
pub const AUX_WORDS: usize = 4;
pub const PAGE_HEAD_WORDS: usize = 4;
pub const PAGE_WORDS: usize = PAGE_HEAD_WORDS + 2 * PAGE_CELLS;
pub const PAGE_BYTES: usize = PAGE_WORDS * 4;
pub const MAGIC: u32 = 0x0721_9001;
/// Fragment buffer slots fixed by binding.md. The control block belongs to M2.
pub const DIR_SLOT: u64 = 8;
pub const POOL_SLOT: u64 = 9;
pub const CONTROL_SLOT: u64 = 10;
/// Header word 23. Only 2 or 3 are legal.
pub const FLAG_LOWER: u32 = 1;
pub const FLAG_UPPER: u32 = 2;
/// Optional tail columns requested from `DirBuf::with_columns`.
pub const COL_NEAR: u32 = 1;
pub const COL_AUX_EMPTY: u32 = 2;
pub const COL_AUX_COVER: u32 = 4;
pub const AUX_EMPTY: u32 = 1;
pub const AUX_COVER: u32 = 2;
/// Stored near word = f32 bits ^ NEAR_XOR. A zero word decodes to -inf, no proof.
pub const NEAR_XOR: u32 = 0xff80_0000;
/// Not built, dirty, failed or missing. Neither test of `classify` can pass.
pub const UNKNOWN: [f32; 2] = [f32::INFINITY, f32::NEG_INFINITY];
/// Built, and no caster projects into the cell. Same value as SS07.
pub const EMPTY: [f32; 2] = [-100000.0, -100000.0];
/// Every finite projected depth lies inside this magnitude.
pub const DEPTH_MAX: f32 = 65536.0;
/// Cell size limits per axis, in metres. The two axes are independent.
pub const STEP_MIN: f32 = 0.125;
pub const STEP_MAX: f32 = 16.0;
pub const COARSE_AXIS_MAX: u32 = 2048;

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
/// Always 32 + 4 * CW * CH. Tail columns are not counted here.
pub const H_DIR_WORDS: usize = 24;
pub const H_PAGES_USED: usize = 25;
pub const H_NEAR_BASE: usize = 26;
pub const H_AUX_BASE: usize = 27;
/// 0 without columns, otherwise the number of words DIR really uses.
pub const H_TAIL_WORDS: usize = 28;
pub const H_AUX_MODE: usize = 29;
pub const H_CHECK: usize = 31;

// C02 constants. Replace with `light07::*` once both modules share a tree.
const LIT_MARGIN: f32 = 0.49;
const DARK_NEAR: f32 = 0.67;
const DARK_FAR: f32 = 965.85;
const DOMAIN: f32 = 32768.0;
const DIR_UNIT_EPS: f64 = 4e-6;
const BASIS_EPS: f64 = 1e-5;
const INF_BITS: u32 = 0x7f80_0000;
const NEG_INF_BITS: u32 = 0xff80_0000;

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
    /// Bounds, page and columns must not be used.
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
    /// A page with at least one unknown cell. The coarse entry makes no claim.
    pub fn partial(&self) -> bool {
        self.seal & 3 == 2 && self.hi.to_bits() == INF_BITS && self.lo.to_bits() == NEG_INF_BITS
    }
}

/// Issued only by S6. `snapshot` is the scene generation the seven published
/// parts share, `epoch` the 07 publication S6 authorised. Zero is never valid.
/// P1 neither creates nor increments either number.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Ticket {
    pub snapshot: u32,
    pub epoch: u32,
}
impl Ticket {
    pub fn live(self) -> bool {
        self.snapshot != 0 && self.epoch != 0
    }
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
/// Finite and inside the projected depth domain. False for NaN and both infinities.
#[inline(always)]
pub fn depth(x: f32) -> bool {
    x.abs() <= DEPTH_MAX
}
/// Layout limit of one cell size. Not an accuracy claim: S1 and S2 own their
/// error envelopes, which already scale with the cell through `pad / step`.
pub fn step_ok(step: f32) -> bool {
    step >= STEP_MIN && step <= STEP_MAX
}

/// Light-space projection. Same arithmetic as the SS07 `View`: coefficients are
/// the f32 values stored in the header, evaluated in f64 on the CPU. `dx` and
/// `dy` are independent, so a low sun may use a long and a short axis.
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
        let (sw, uw, vw) = (wide(s), wide(uf), wide(vf));
        // The sun is above the horizon and the three axes are orthonormal.
        let unit = (dot64(sw, sw) - 1.0).abs() <= DIR_UNIT_EPS
            && (dot64(uw, uw) - 1.0).abs() <= BASIS_EPS
            && (dot64(vw, vw) - 1.0).abs() <= BASIS_EPS;
        let square = dot64(sw, uw).abs() <= BASIS_EPS
            && dot64(sw, vw).abs() <= BASIS_EPS
            && dot64(uw, vw).abs() <= BASIS_EPS;
        if !(s[1] > 0.0) || !unit || !square {
            return Err(Fault::Sun);
        }
        let [w, h] = grid;
        let axis = COARSE_AXIS_MAX << PAGE_SHIFT;
        let bad = w == 0 || h == 0 || (w | h) & (PAGE_SIDE - 1) != 0 || w > axis || h > axis;
        if bad || !step_ok(dx) || !step_ok(dy) {
            return Err(Fault::Grid);
        }
        // The table spans no more than the depth domain on either axis.
        if w as f64 * dx as f64 > DEPTH_MAX as f64 || h as f64 * dy as f64 > DEPTH_MAX as f64 {
            return Err(Fault::Grid);
        }
        Ok(View {
            grid,
            dx: dx as f64,
            dy: dy as f64,
            u: uw,
            v: vw,
            d: sw,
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
    /// `pad` is in world metres. `Ok(None)` only when nothing can touch the
    /// table. A non-finite point is an error: the caller must invalidate the
    /// whole profile, it may not skip the object.
    pub fn footprint(&self, pts: &[V], pad: f64) -> Result<Option<Rect>, Fault> {
        if !(pad >= 0.0) || !pad.is_finite() {
            return Err(Fault::NonFinite);
        }
        let (w, h) = (self.grid[0] as f64, self.grid[1] as f64);
        let (rx, ry) = (pad / self.dx, pad / self.dy);
        let mut lo = [f64::INFINITY; 2];
        let mut hi = [f64::NEG_INFINITY; 2];
        for p in pts {
            let q = self.project(*p);
            if !(q[0].is_finite() && q[1].is_finite() && q[2].is_finite()) {
                return Err(Fault::NonFinite);
            }
            lo = [lo[0].min(q[0]), lo[1].min(q[1])];
            hi = [hi[0].max(q[0]), hi[1].max(q[1])];
        }
        if pts.is_empty() || hi[0] < -rx || hi[1] < -ry || lo[0] >= w + rx || lo[1] >= h + ry {
            return Ok(None);
        }
        let x0 = (lo[0] - rx).floor().max(0.0) as u32;
        let y0 = (lo[1] - ry).floor().max(0.0) as u32;
        let x1 = (((hi[0] + rx).floor().max(0.0) as u64) + 1).min(self.grid[0] as u64) as u32;
        let y1 = (((hi[1] + ry).floor().max(0.0) as u64) + 1).min(self.grid[1] as u64) as u32;
        Ok((x0 < x1 && y0 < y1).then_some(Rect { x0, y0, x1, y1 }))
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
fn fl(w: u32) -> f32 {
    f32::from_bits(w)
}
fn dot32(a: V, b: V) -> f32 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}

/// No proof encodes as the zero word.
pub fn near_encode(v: f32) -> u32 {
    if depth(v) {
        v.to_bits() ^ NEAR_XOR
    } else {
        0
    }
}
/// None for the zero word and for anything outside the depth domain.
pub fn near_decode(word: u32) -> Option<f32> {
    if word == 0 {
        return None;
    }
    let v = f32::from_bits(word ^ NEAR_XOR);
    depth(v).then_some(v)
}

/// Words of the optional columns for a coarse grid of `cells` entries.
fn column_words(cells: usize, columns: u32) -> usize {
    let near = if columns & COL_NEAR != 0 { cells } else { 0 };
    let aux = if columns & (COL_AUX_EMPTY | COL_AUX_COVER) != 0 {
        AUX_WORDS * cells
    } else {
        0
    };
    near + aux
}
fn columns_legal(flags: u32, columns: u32) -> bool {
    let both = COL_AUX_EMPTY | COL_AUX_COVER;
    columns & !(COL_NEAR | both) == 0
        && columns & both != both
        && (columns & COL_AUX_COVER == 0 || flags & FLAG_LOWER != 0)
}
fn flags_legal(flags: u32) -> bool {
    flags & !FLAG_LOWER == FLAG_UPPER
}

/// Header, coarse table and optional columns. Immutable once published.
pub struct DirBuf {
    pub words: Vec<u32>,
}
impl DirBuf {
    /// R1 signature, no columns. Every coarse entry starts as all zero, which
    /// decodes as `State::Unknown`.
    pub fn new(
        view: &View,
        snapshot: u32,
        epoch: u32,
        page_cap: u32,
        flags: u32,
    ) -> Result<DirBuf, Fault> {
        DirBuf::with_columns(view, Ticket { snapshot, epoch }, page_cap, flags, 0)
    }
    pub fn with_columns(
        view: &View,
        ticket: Ticket,
        page_cap: u32,
        flags: u32,
        columns: u32,
    ) -> Result<DirBuf, Fault> {
        if !ticket.live() {
            return Err(Fault::Snapshot);
        }
        if !flags_legal(flags) || !columns_legal(flags, columns) {
            return Err(Fault::Check);
        }
        let [w, h] = view.grid;
        let (cw, ch) = (w >> PAGE_SHIFT, h >> PAGE_SHIFT);
        if page_cap >= 1 << 24 || cw == 0 || ch == 0 || cw > COARSE_AXIS_MAX || ch > COARSE_AXIS_MAX
        {
            return Err(Fault::Size);
        }
        let cells = cw as usize * ch as usize;
        let table = HEAD_WORDS + COARSE_WORDS * cells;
        let total = table + column_words(cells, columns);
        let mut a = zeroed(total).ok_or(Fault::Size)?;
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
        a[H_SNAPSHOT] = ticket.snapshot;
        a[H_EPOCH] = ticket.epoch;
        a[H_CW] = cw;
        a[H_CH] = ch;
        a[H_MAGIC] = MAGIC;
        a[H_PAGE_CAP] = page_cap;
        a[H_PAGE_WORDS] = PAGE_WORDS as u32;
        a[H_FLAGS] = flags;
        a[H_DIR_WORDS] = table as u32;
        if columns != 0 {
            let mut next = table;
            if columns & COL_NEAR != 0 {
                a[H_NEAR_BASE] = next as u32;
                next += cells;
            }
            if columns & (COL_AUX_EMPTY | COL_AUX_COVER) != 0 {
                a[H_AUX_BASE] = next as u32;
                a[H_AUX_MODE] = if columns & COL_AUX_EMPTY != 0 {
                    AUX_EMPTY
                } else {
                    AUX_COVER
                };
            }
            a[H_TAIL_WORDS] = total as u32;
        }
        let mut d = DirBuf { words: a };
        d.seal_header();
        Ok(d)
    }
    /// Private copy for the next ticket. Untouched entries and their columns
    /// keep their proofs, the caller invalidates every footprint that changed
    /// before publishing. The ticket comes from S6, never from this table.
    pub fn fork(&self, snapshot: u32, epoch: u32) -> Result<DirBuf, Fault> {
        if snapshot == 0 || epoch == 0 {
            return Err(Fault::Snapshot);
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
    /// What the table was built for. For comparison with the S6 ticket only,
    /// never a source of authority.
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
    pub fn cells(&self) -> usize {
        self.words[H_CW] as usize * self.words[H_CH] as usize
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
    /// The complete all-caster minimum of a coarse cell, when one was proven.
    pub fn near(&self, ci: usize) -> Option<f32> {
        let base = self.words[H_NEAR_BASE] as usize;
        if base == 0 || ci >= self.cells() {
            return None;
        }
        let e = self.get(ci);
        let v = near_decode(*self.words.get(base + ci)?)?;
        (e.seal & 3 >= 2 && (e.partial() || v <= e.hi)).then_some(v)
    }
    fn set_near(&mut self, ci: usize, word: u32) {
        let base = self.words[H_NEAR_BASE] as usize;
        if base != 0 {
            self.words[base + ci] = word;
        }
    }
    fn set_aux(&mut self, ci: usize, a: [u32; AUX_WORDS]) {
        let base = self.words[H_AUX_BASE] as usize;
        if base != 0 {
            self.words[base + AUX_WORDS * ci..][..AUX_WORDS].copy_from_slice(&a);
        }
    }
    /// Last step before publishing. Counts pages and writes the header check.
    pub fn seal_header(&mut self) {
        let end = (self.words[H_DIR_WORDS] as usize).min(self.words.len());
        let used = self.words[HEAD_WORDS..end]
            .chunks_exact(COARSE_WORDS)
            .filter(|e| e[3] & 3 != 0 && e[2] != 0)
            .count();
        self.words[H_PAGES_USED] = used as u32;
        self.words[H_CHECK] = fnv(&self.words[..H_CHECK]);
    }
    /// CPU gate on the private mirror before the frame gate of S6. Necessary,
    /// not sufficient: S6 must still accept the frame. On any error the host
    /// selects the original library, nothing of 07 is bound.
    /// `ticket` is the S6 ticket of the request, `sun` the frame's sun vector.
    pub fn validate(words: &[u32], pool_words: usize, sun: V, ticket: Ticket) -> Result<(), Fault> {
        if words.len() < HEAD_WORDS {
            return Err(Fault::Size);
        }
        if words[H_MAGIC] != MAGIC || words[H_BASE] != (HEAD_WORDS as f32).to_bits() {
            return Err(Fault::Magic);
        }
        if words[H_CHECK] != fnv(&words[..H_CHECK]) {
            return Err(Fault::Check);
        }
        if !ticket.live() || words[H_SNAPSHOT] != ticket.snapshot || words[H_EPOCH] != ticket.epoch
        {
            return Err(Fault::Snapshot);
        }
        if !words[..16].iter().all(|x| f32::from_bits(*x).is_finite()) {
            return Err(Fault::NonFinite);
        }
        if (0..3).any(|i| words[H_SUN + i] != sun[i].to_bits()) {
            return Err(Fault::Sun);
        }
        let read = |i: usize| [fl(words[i]), fl(words[i + 1]), fl(words[i + 2])];
        let (cw, ch) = (words[H_CW], words[H_CH]);
        if cw == 0 || ch == 0 || cw > COARSE_AXIS_MAX || ch > COARSE_AXIS_MAX {
            return Err(Fault::Grid);
        }
        let grid = [cw << PAGE_SHIFT, ch << PAGE_SHIFT];
        if fl(words[H_W]) != grid[0] as f32 || fl(words[H_H]) != grid[1] as f32 {
            return Err(Fault::Grid);
        }
        // Sun above the horizon, orthonormal axes, legal steps: the same rules as `View`.
        View::from_parts(
            read(H_SUN),
            read(H_U),
            read(H_V),
            fl(words[H_U + 3]),
            fl(words[H_V + 3]),
            grid,
            fl(words[H_DX]),
            fl(words[H_DY]),
        )?;
        let flags = words[H_FLAGS];
        if !flags_legal(flags) || words[30] != 0 {
            return Err(Fault::Check);
        }
        let cells = cw as usize * ch as usize;
        let table = HEAD_WORDS + COARSE_WORDS * cells;
        let (near, aux, mode) = (
            words[H_NEAR_BASE] as usize,
            words[H_AUX_BASE] as usize,
            words[H_AUX_MODE],
        );
        let mut total = table;
        if near != 0 {
            if near != total {
                return Err(Fault::Check);
            }
            total += cells;
        }
        let lower = flags & FLAG_LOWER != 0;
        if (aux != 0) != (mode != 0) || mode > AUX_COVER || (mode == AUX_COVER && !lower) {
            return Err(Fault::Check);
        }
        if aux != 0 {
            if aux != total {
                return Err(Fault::Check);
            }
            total += AUX_WORDS * cells;
        }
        let tail = words[H_TAIL_WORDS] as usize;
        let expect = if total == table { 0 } else { total };
        if words[H_DIR_WORDS] as usize != table || tail != expect || words.len() != total {
            return Err(Fault::Size);
        }
        let cap = words[H_PAGE_CAP];
        if words[H_PAGE_WORDS] != PAGE_WORDS as u32
            || cap >= 1 << 24
            || cap as usize * PAGE_WORDS > pool_words
        {
            return Err(Fault::Pool);
        }
        // Each slot belongs to at most one coarse cell of a directory.
        let mut seen = zeroed((cap as usize + 31) / 32).ok_or(Fault::Size)?;
        let empty = EMPTY[0].to_bits();
        for (ci, e) in words[HEAD_WORDS..table]
            .chunks_exact(COARSE_WORDS)
            .enumerate()
        {
            let (state, page, code) = (e[3] & 3, e[2], e[3] >> 2);
            let (hi, lo) = (fl(e[0]), fl(e[1]));
            let partial = state == 2 && e[0] == INF_BITS && e[1] == NEG_INF_BITS;
            let shape = match state {
                // Unknown never keeps a page or a code alive.
                0 => page == 0 && e[3] == 0,
                1 => e[0] == empty && e[1] == empty && page == 0 && e[3] == 1,
                2 => (partial && page != 0) || (depth(hi) && e[1] == NEG_INF_BITS),
                _ => lower && depth(hi) && depth(lo) && lo <= hi,
            };
            if !shape || page > cap || (page != 0) != (code != 0) {
                return Err(Fault::Check);
            }
            if page != 0 {
                let slot = (page - 1) as usize;
                if seen[slot / 32] >> (slot % 32) & 1 != 0 {
                    return Err(Fault::Check);
                }
                seen[slot / 32] |= 1 << (slot % 32);
            }
            if near != 0 && words[near + ci] != 0 {
                match near_decode(words[near + ci]) {
                    Some(v) if state >= 2 && (partial || v <= hi) => {}
                    _ => return Err(Fault::Check),
                }
            }
            if aux != 0 {
                let a = &words[aux + AUX_WORDS * ci..][..AUX_WORDS];
                let none = a.iter().all(|x| *x == 0);
                let (a0, a1) = (fl(a[0]), fl(a[1]));
                let bits = a[2] | a[3];
                let sane = if state < 2 {
                    none
                } else if mode == AUX_COVER {
                    bits == 0 || (depth(a0) && depth(a1) && a0 <= a1)
                } else {
                    !a0.is_nan() && !a1.is_nan()
                };
                if !sane {
                    return Err(Fault::Check);
                }
            }
        }
        Ok(())
    }
    pub fn bytes(&self) -> &[u8] {
        as_bytes(&self.words)
    }
}

/// Fine pages. A slot is rewritten only while no in-flight directory names it.
/// `next_code` is a page stamp, not a publication epoch: it only keeps a reused
/// slot from being mistaken for the page an older directory expects.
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
    /// Slots the replaced entries named, each exactly once. Release after the
    /// last GPU use of the generation that still names them.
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

/// R1 entry, no all-caster minimum.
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
    commit_strip_with_min(ticket, rect, hi, lo, None, dir, pool, policy, dirty)
}

/// Reference two-level commit of one page-aligned strip of fine planes.
/// `hi` and `lo` are row major over `rect`, produced by S1 and S2 from the
/// points of the ticket's snapshot. `all_min` is row major over `rect.pages()`,
/// +inf for a coarse cell without casters, anything else non-finite for failure.
/// The ticket is the one S6 issued for this job. A stale, zero or foreign
/// ticket is rejected before any write.
///
/// Plane domain. hi: EMPTY[0] or a depth. lo: EMPTY[1] (built, no cover proof)
/// or a depth not above hi. Any other value makes that cell unknown, never
/// empty. -inf in `lo` is a failure, not "no proof".
pub fn commit_strip_with_min(
    ticket: Ticket,
    rect: Rect,
    hi: &[f32],
    lo: &[f32],
    all_min: Option<&[f32]>,
    dir: &mut DirBuf,
    pool: &mut PoolBuf,
    policy: &Policy,
    dirty: &mut Dirty,
) -> Result<(), Fault> {
    if !ticket.live() || ticket != dir.ticket() {
        return Err(Fault::Snapshot);
    }
    let [gw, gh] = dir.fine_grid();
    let n = rect.x1 > rect.x0 && rect.y1 > rect.y0 && rect.x1 <= gw && rect.y1 <= gh;
    if !n || !rect.aligned() || hi.len() != rect.w() * rect.h() || lo.len() != hi.len() {
        return Err(Fault::Grid);
    }
    let pages = rect.pages();
    if all_min.is_some_and(|m| m.len() != pages.w() * pages.h()) {
        return Err(Fault::Grid);
    }
    if pool.page_cap() < dir.words[H_PAGE_CAP] {
        return Err(Fault::Pool);
    }
    let cw = dir.words[H_CW] as usize;
    let lower = dir.words[H_FLAGS] & FLAG_LOWER != 0;
    let mode = dir.words[H_AUX_MODE];
    let w = rect.w();
    for py in pages.y0..pages.y1 {
        for px in pages.x0..pages.x1 {
            let mut ph = [UNKNOWN[0]; PAGE_CELLS];
            let mut pl = [UNKNOWN[1]; PAGE_CELLS];
            let mut valid = 0u64;
            let (mut top, mut least) = (f32::NEG_INFINITY, f32::INFINITY);
            let (mut floor, mut best) = (f32::INFINITY, f32::NEG_INFINITY);
            let mut empty = true;
            // J07-01 column. Only cells written as valid can set a mask bit.
            let mut mask = 0u64;
            let (mut a0, mut a1) = (f32::INFINITY, f32::NEG_INFINITY);
            for k in 0..PAGE_CELLS {
                let x = (px << PAGE_SHIFT) as usize + (k & 7) - rect.x0 as usize;
                let y = (py << PAGE_SHIFT) as usize + (k >> 3) - rect.y0 as usize;
                let (h, raw) = (hi[y * w + x], lo[y * w + x]);
                // Without a lower plane the value is ignored, not trusted.
                let l = if lower { raw } else { EMPTY[1] };
                // Anything unexpected becomes an unknown cell, never an empty one.
                let good = (h == EMPTY[0] || depth(h)) && (l == EMPTY[1] || (depth(l) && l <= h));
                let (h, proof) = if good {
                    (h, if l != EMPTY[1] { l } else { f32::NEG_INFINITY })
                } else {
                    (UNKNOWN[0], UNKNOWN[1])
                };
                if good {
                    valid |= 1 << k;
                    ph[k] = h;
                    pl[k] = l;
                    if mode == AUX_EMPTY {
                        if h == EMPTY[0] {
                            mask |= 1 << k;
                        } else {
                            a0 = a0.min(h);
                        }
                        a1 = a1.max(l);
                    } else if mode == AUX_COVER && l != EMPTY[1] {
                        mask |= 1 << k;
                        a0 = a0.min(l);
                        a1 = a1.max(h);
                    }
                }
                empty &= good && h == EMPTY[0];
                top = top.max(h);
                least = least.min(h);
                floor = floor.min(proof);
                best = best.max(proof);
            }
            let ci = py as usize * cw + px as usize;
            let old = dir.get(ci);
            // An invalidated entry no longer names a page: reported exactly once.
            if old.page != 0 {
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
                } else if top == f32::INFINITY {
                    // Some cell is unknown. The entry makes no claim, the page decides.
                    Coarse {
                        hi: UNKNOWN[0],
                        lo: UNKNOWN[1],
                        page,
                        seal: State::Upper as u32 | code << 2,
                    }
                } else {
                    let state = if floor > f32::NEG_INFINITY {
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
            let built = entry.seal & 3 >= 2;
            let aux = if !built || mode == 0 || (mode == AUX_COVER && mask == 0) {
                [0; AUX_WORDS]
            } else {
                [a0.to_bits(), a1.to_bits(), mask as u32, (mask >> 32) as u32]
            };
            dir.set_aux(ci, aux);
            let near = match all_min {
                Some(m) if built => {
                    let v = m[(py - pages.y0) as usize * pages.w() + (px - pages.x0) as usize];
                    // The nearest caster cannot lie beyond the farthest one.
                    if entry.partial() || v <= entry.hi {
                        near_encode(v)
                    } else {
                        0
                    }
                }
                _ => 0,
            };
            dir.set_near(ci, near);
        }
    }
    dirty.coarse = Some(dirty.coarse.map_or(pages, |r| r.union(pages)));
    Ok(())
}

/// Withdraws every proof of the coarse cells touched by a fine rectangle:
/// the entry becomes `Coarse::UNKNOWN` with no page and no code, its near word
/// and aux entry are cleared, and the slot it named is listed once in
/// `retired`. Run on a forked private directory, then `seal_header`.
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
            let e = dir.get(ci);
            if e.page != 0 {
                retired.push(e.page - 1);
            }
            dir.set(ci, Coarse::UNKNOWN);
            dir.set_near(ci, 0);
            dir.set_aux(ci, [0; AUX_WORDS]);
        }
    }
    p
}

/// C02 `light07::classify` with its bad-number guards. 0 ambiguous, 1 lit,
/// 2 dark. `range` is one fine cell or a complete coarse pair. Every value is
/// checked before the comparisons, so the result does not rely on how NaN or
/// infinity compare.
#[inline(always)]
pub fn classify(range: [f32; 2], z: f32) -> i32 {
    let [hi, lo] = range;
    let known = (hi == EMPTY[0] || depth(hi)) && (lo == EMPTY[1] || depth(lo)) && lo <= hi;
    if !(z.abs() < DEPTH_MAX) || !known {
        return 0;
    }
    if hi < z + LIT_MARGIN {
        1
    } else if lo > z + DARK_NEAR && hi < z + DARK_FAR {
        2
    } else {
        0
    }
}

/// J07-01 column. `Some(1)` and `Some(2)` equal what the fine cell would say.
/// `Some(0)` proves the fine cell cannot certify. `None`: read the page.
fn aux_verdict(dir: &[u32], ci: u32, k: usize, z: f32) -> Option<i32> {
    let (base, mode) = (dir[H_AUX_BASE] as usize, dir[H_AUX_MODE]);
    if base == 0 || base < dir[H_DIR_WORDS] as usize {
        return None;
    }
    let at = base + AUX_WORDS * ci as usize;
    let a = dir.get(at..at + AUX_WORDS)?;
    // A zero entry makes no claim at all.
    if a.iter().all(|x| *x == 0) {
        return None;
    }
    let bit = (a[2] as u64 | (a[3] as u64) << 32) >> k & 1 != 0;
    let (a0, a1) = (fl(a[0]), fl(a[1]));
    if mode == AUX_EMPTY {
        if bit {
            return Some(1);
        }
        let never = a0 >= z + LIT_MARGIN && (a1 <= z + DARK_NEAR || a0 >= z + DARK_FAR);
        return never.then_some(0);
    }
    let cover = mode == AUX_COVER
        && dir[H_FLAGS] & FLAG_LOWER != 0
        && bit
        && depth(a0)
        && depth(a1)
        && a0 <= a1;
    (cover && a0 > z + DARK_NEAR && a1 < z + DARK_FAR).then_some(2)
}

/// CPU reference of the shader lookup, in f32. `frame` is what the host gives:
/// [snapshot, epoch, DIR words really bound, POOL words really bound]. Nothing
/// read from the table is trusted for a length. `o` already includes the
/// 0.12 m lift. -1 outside, 0 ambiguous, 1 lit, 2 dark.
pub fn query(dir: &[u32], pool: &[u32], frame: [u32; 4], o: V, ray: V) -> i32 {
    let [snapshot, epoch, dir_words, pool_words] = frame;
    let Some(dir) = dir.get(..dir_words as usize) else {
        return -1;
    };
    let Some(pool) = pool.get(..pool_words as usize) else {
        return -1;
    };
    if dir.len() < HEAD_WORDS
        || snapshot == 0
        || epoch == 0
        || dir[H_SNAPSHOT] != snapshot
        || dir[H_EPOCH] != epoch
    {
        return -1;
    }
    if dir[H_MAGIC] != MAGIC
        || dir[H_BASE] != (HEAD_WORDS as f32).to_bits()
        || dir[H_PAGE_WORDS] != PAGE_WORDS as u32
        || !flags_legal(dir[H_FLAGS])
    {
        return -1;
    }
    let (cw, ch) = (dir[H_CW], dir[H_CH]);
    if cw == 0 || ch == 0 || cw > COARSE_AXIS_MAX || ch > COARSE_AXIS_MAX {
        return -1;
    }
    let table = HEAD_WORDS as u32 + COARSE_WORDS as u32 * cw * ch;
    if dir[H_DIR_WORDS] != table
        || table > dir_words
        || dir[H_PAGE_CAP] > pool_words / PAGE_WORDS as u32
    {
        return -1;
    }
    if (0..3).any(|i| ray[i].to_bits() != dir[H_SUN + i])
        || !(ray[1] > 0.0)
        || !o.iter().all(|x| x.abs() < DOMAIN)
    {
        return -1;
    }
    if !dir[..16].iter().all(|x| fl(*x).is_finite())
        || !(fl(dir[H_DX]) > 0.0 && fl(dir[H_DY]) > 0.0)
    {
        return -1;
    }
    let u = [fl(dir[H_U]), fl(dir[H_U + 1]), fl(dir[H_U + 2])];
    let v = [fl(dir[H_V]), fl(dir[H_V + 1]), fl(dir[H_V + 2])];
    let cx = (dot32(o, u) - fl(dir[H_U + 3])) / fl(dir[H_DX]);
    let cy = (dot32(o, v) - fl(dir[H_V + 3])) / fl(dir[H_DY]);
    if !(cx >= 0.0 && cy >= 0.0 && cx < fl(dir[H_W]) && cy < fl(dir[H_H])) {
        return -1;
    }
    let z = dot32(o, ray);
    if !(z.abs() < DEPTH_MAX) {
        return -1;
    }
    let (fx, fy) = (cx as u32, cy as u32);
    let ci = (fy >> PAGE_SHIFT) * cw + (fx >> PAGE_SHIFT);
    let at = HEAD_WORDS + COARSE_WORDS * ci as usize;
    let Some(e) = dir.get(at..at + COARSE_WORDS) else {
        return -1;
    };
    let state = e[3] & 3;
    if state == 0 {
        return 0;
    }
    let empty = EMPTY[0].to_bits();
    if state == 1 {
        return (e[0] == empty && e[1] == empty && e[2] == 0 && e[3] == 1) as i32;
    }
    let lower = dir[H_FLAGS] & FLAG_LOWER != 0;
    let partial = state == 2 && e[0] == INF_BITS && e[1] == NEG_INF_BITS;
    if !partial {
        // A built, non-empty coarse entry carries a real depth, never EMPTY.
        let (hi, lo) = (fl(e[0]), fl(e[1]));
        let cover = state == 3 && lower;
        if !depth(hi) || (cover && !depth(lo)) {
            return 0;
        }
        let c = classify([hi, if cover { lo } else { EMPTY[1] }], z);
        if c != 0 {
            return c;
        }
    }
    let k = ((fy & 7) * 8 + (fx & 7)) as usize;
    if let Some(c) = aux_verdict(dir, ci, k, z) {
        return c;
    }
    // A page fault is ambiguous, never empty.
    let (page, code) = (e[2], e[3] >> 2);
    if page == 0 || page > dir[H_PAGE_CAP] || code == 0 {
        return 0;
    }
    let base = (page - 1) as usize * PAGE_WORDS;
    let Some(p) = pool.get(base..base + PAGE_WORDS) else {
        return 0;
    };
    let valid = (p[2] as u64 | (p[3] as u64) << 32) >> k & 1;
    if p[0] != code || p[1] != ci || valid == 0 {
        return 0;
    }
    let (hi, lo) = (p[PAGE_HEAD_WORDS + 2 * k], p[PAGE_HEAD_WORDS + 2 * k + 1]);
    let lo = if lower && lo != NEG_INF_BITS {
        fl(lo)
    } else {
        EMPTY[1]
    };
    classify([fl(hi), lo], z)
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
/// Header and coarse table only.
pub fn dir_bytes(grid: [u32; 2]) -> u64 {
    4 * (HEAD_WORDS as u64
        + COARSE_WORDS as u64 * (grid[0] >> PAGE_SHIFT) as u64 * (grid[1] >> PAGE_SHIFT) as u64)
}
/// Bytes the optional columns add to every directory generation.
pub fn column_bytes(grid: [u32; 2], columns: u32) -> u64 {
    let cells = (grid[0] >> PAGE_SHIFT) as usize * (grid[1] >> PAGE_SHIFT) as usize;
    4 * column_words(cells, columns) as u64
}
/// Upper bound of the bytes this design holds at once for one light profile,
/// without columns. Add `generations * column_bytes` when columns are on.
pub fn peak_bytes(b: &Budget) -> u64 {
    b.generations as u64 * dir_bytes(b.grid)
        + b.page_cap as u64 * PAGE_BYTES as u64
        + b.threads as u64 * b.strip_rows as u64 * b.grid[0] as u64 * 8
        + b.staging_pages as u64 * PAGE_BYTES as u64
}

// R2: written but neither compiled nor run. The R1 file ran its own nine tests.
#[cfg(test)]
mod tests {
    use super::*;

    // Sun straight up: u = X, v = Z, depth = Y. Exact arithmetic for every probe.
    const S: V = [0.0, 1.0, 0.0];
    const T: Ticket = Ticket {
        snapshot: 7,
        epoch: 1,
    };
    fn view(grid: [u32; 2]) -> View {
        View::from_parts(
            S,
            [1.0, 0.0, 0.0],
            [0.0, 0.0, 1.0],
            0.0,
            0.0,
            grid,
            1.0,
            1.0,
        )
        .unwrap()
    }
    fn at(x: u32, y: u32, z: f32) -> V {
        [x as f32 + 0.5, z, y as f32 + 0.5]
    }
    fn frame(dir: &DirBuf, pool: &PoolBuf) -> [u32; 4] {
        let t = dir.ticket();
        [
            t.snapshot,
            t.epoch,
            dir.words.len() as u32,
            pool.words.len() as u32,
        ]
    }
    fn ask(dir: &DirBuf, pool: &PoolBuf, o: V) -> i32 {
        query(&dir.words, &pool.words, frame(dir, pool), o, S)
    }
    fn dense(h: f32, l: f32, z: f32) -> i32 {
        classify([h, l], z)
    }
    const ZS: [f32; 9] = [-2000.0, -990.0, -3.0, 0.0, 4.4, 7.0, 9.52, 20.0, 5000.0];

    fn build_with(
        grid: [u32; 2],
        cap: u32,
        columns: u32,
        hi: &[f32],
        lo: &[f32],
        min: Option<&[f32]>,
    ) -> (DirBuf, PoolBuf, Dirty) {
        let v = view(grid);
        let mut dir = DirBuf::with_columns(&v, T, cap, FLAG_LOWER | FLAG_UPPER, columns).unwrap();
        let mut pool = PoolBuf::new(cap).unwrap();
        let mut dirty = Dirty::default();
        commit_strip_with_min(
            T,
            v.whole(),
            hi,
            lo,
            min,
            &mut dir,
            &mut pool,
            &Policy::default(),
            &mut dirty,
        )
        .unwrap();
        dir.seal_header();
        (dir, pool, dirty)
    }
    fn build(grid: [u32; 2], cap: u32, hi: &[f32], lo: &[f32]) -> (DirBuf, PoolBuf, Dirty) {
        build_with(grid, cap, 0, hi, lo, None)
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
                    let got = ask(dir, pool, at(x, y, z));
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
        assert_eq!(HEAD_WORDS * 4, 128);
        assert_eq!((DIR_SLOT, POOL_SLOT, CONTROL_SLOT), (8, 9, 10));
        assert_eq!(dir_bytes([2048, 2048]), 1_048_704);
        assert_eq!(column_bytes([2048, 2048], 0), 0);
        assert_eq!(column_bytes([2048, 2048], COL_NEAR), 262_144);
        assert_eq!(
            column_bytes([2048, 2048], COL_NEAR | COL_AUX_EMPTY),
            262_144 + 1_048_576
        );
        assert_eq!(column_bytes([3072, 1024], COL_NEAR), 196_608);
        let b = Budget {
            grid: [2048, 2048],
            page_cap: 16384,
            strip_rows: 64,
            threads: 4,
            staging_pages: 0,
            generations: 2,
        };
        assert_eq!(peak_bytes(&b), 14_942_464);
        assert_eq!(PoolBuf::page_bytes(3), 1584..2112);
    }

    #[test]
    fn classify_guards() {
        assert_eq!(classify([10.0, 5.0], 20.0), 1);
        assert_eq!(classify([10.0, 5.0], 0.0), 2);
        assert_eq!(classify([10.0, 5.0], 7.0), 0);
        assert_eq!(classify(EMPTY, -2000.0), 1);
        // Reversed pair, infinities, NaN and a depth outside the domain never certify.
        assert_eq!(classify([0.0, 100.0], 0.0), 0);
        assert_eq!(classify([f32::NEG_INFINITY, f32::NEG_INFINITY], 0.0), 0);
        assert_eq!(classify([10.0, f32::NEG_INFINITY], 20.0), 0);
        assert_eq!(classify(UNKNOWN, 0.0), 0);
        assert_eq!(classify([f32::NAN, 5.0], 0.0), 0);
        assert_eq!(classify([10.0, 5.0], f32::INFINITY), 0);
        assert_eq!(classify([10.0, 5.0], f32::NAN), 0);
        assert_eq!(classify([10.0, 5.0], 70000.0), 0);
        assert_eq!(classify([-80000.0, EMPTY[1]], 0.0), 0);
    }

    #[test]
    fn zero_is_never_a_proof() {
        let v = view([16, 16]);
        let dir = DirBuf::new(&v, 7, 1, 4, 3).unwrap();
        let pool = PoolBuf::new(4).unwrap();
        for z in ZS {
            assert_eq!(ask(&dir, &pool, at(3, 3, z)), 0);
        }
        // A zero buffer, a zero ticket and a short host length are outside.
        let zero = vec![0u32; dir.words.len()];
        assert_eq!(
            query(&zero, &pool.words, frame(&dir, &pool), at(1, 1, 0.0), S),
            -1
        );
        let f = frame(&dir, &pool);
        assert_eq!(
            query(
                &dir.words,
                &pool.words,
                [0, f[1], f[2], f[3]],
                at(1, 1, 0.0),
                S
            ),
            -1
        );
        assert_eq!(
            query(
                &dir.words,
                &pool.words,
                [f[0], 0, f[2], f[3]],
                at(1, 1, 0.0),
                S
            ),
            -1
        );
        assert_eq!(
            query(
                &dir.words,
                &pool.words,
                [f[0], f[1] + 1, f[2], f[3]],
                at(1, 1, 0.0),
                S
            ),
            -1
        );
        assert_eq!(
            query(
                &dir.words,
                &pool.words,
                [f[0], f[1], f[2] - 1, f[3]],
                at(1, 1, 0.0),
                S
            ),
            -1
        );
        assert_eq!(
            query(
                &dir.words,
                &pool.words,
                [f[0], f[1], f[2], f[3] - 1],
                at(1, 1, 0.0),
                S
            ),
            -1
        );
        // A longer host buffer (alignment tail) is fine.
        let mut long = dir.words.clone();
        long.extend_from_slice(&[0; 5]);
        assert_eq!(
            query(
                &long,
                &pool.words,
                [f[0], f[1], f[2] + 5, f[3]],
                at(1, 1, 0.0),
                S
            ),
            0
        );
        // An entry that names a zero page with a valid-looking seal still fails.
        let mut d = DirBuf {
            words: dir.words.clone(),
        };
        d.set(
            0,
            Coarse {
                hi: 50.0,
                lo: f32::NEG_INFINITY,
                page: 1,
                seal: State::Upper as u32 | 9 << 2,
            },
        );
        assert_eq!(ask(&d, &pool, at(3, 3, 0.0)), 0);
        // Outside the table, wrong sun, bad origin.
        assert_eq!(ask(&dir, &pool, [-0.5, 0.0, 1.0]), -1);
        assert_eq!(ask(&dir, &pool, [16.0, 0.0, 1.0]), -1);
        assert_eq!(
            query(&dir.words, &pool.words, f, at(1, 1, 0.0), [0.0, 0.0, 1.0]),
            -1
        );
        assert_eq!(ask(&dir, &pool, [f32::NAN, 0.0, 1.0]), -1);
        assert_eq!(ask(&dir, &pool, [1.0, 40000.0, 1.0]), -1);
        // Zero tickets and illegal flags are refused at construction.
        assert_eq!(DirBuf::new(&v, 0, 1, 4, 3).err(), Some(Fault::Snapshot));
        assert_eq!(DirBuf::new(&v, 7, 0, 4, 3).err(), Some(Fault::Snapshot));
        assert_eq!(DirBuf::new(&v, 7, 1, 4, 1).err(), Some(Fault::Check));
        assert_eq!(DirBuf::new(&v, 7, 1, 4, 7).err(), Some(Fault::Check));
        assert_eq!(
            DirBuf::with_columns(&v, T, 4, 2, COL_AUX_COVER).err(),
            Some(Fault::Check)
        );
        assert_eq!(
            DirBuf::with_columns(&v, T, 4, 3, COL_AUX_COVER | COL_AUX_EMPTY).err(),
            Some(Fault::Check)
        );
        assert_eq!(dir.fork(0, 2).err(), Some(Fault::Snapshot));
        assert_eq!(near_decode(0), None);
        assert_eq!(near_encode(f32::NEG_INFINITY), 0);
        assert_eq!(near_encode(f32::INFINITY), 0);
        assert_eq!(near_encode(f32::NAN), 0);
        assert_eq!(near_decode(near_encode(-12.5)), Some(-12.5));
        assert_eq!(near_decode(near_encode(0.0)), Some(0.0));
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
        assert_eq!(dir.get(2).lo.to_bits(), NEG_INF_BITS);
        assert!(dir.get(2).page != 0 && dir.get(2).code() != 0);
        assert_eq!(dir.get(3).state(), State::Upper);
        assert_eq!((dirty.pages.len(), dirty.dropped), (2, 0));
        let q = |x, y, z| ask(&dir, &pool, at(x, y, z));
        assert_eq!(q(1, 1, -50000.0), -1);
        assert_eq!(q(1, 1, -2000.0), 1);
        assert_eq!(q(9, 1, 20.0), 1);
        assert_eq!(q(9, 1, 0.0), 2);
        assert_eq!(q(9, 1, 7.0), 0);
        assert_eq!(q(1, 9, 0.0), 1);
        assert_eq!(q(5, 9, 0.0), 2);
        assert_eq!(q(5, 9, 9.52), 1);
        assert_eq!(q(5, 9, 9.5), 0);
        assert_eq!(q(13, 9, 0.0), 0);
        assert_eq!(q(9, 9, 0.0), 2);
        assert_eq!(DirBuf::validate(&dir.words, pool.words.len(), S, T), Ok(()));
        let s = sound([16, 16], &dir, &pool, &hi, &lo);
        assert_eq!(s[1], s[2]);
        // Budget: a dropped page is ambiguous, never empty.
        let (dir, pool, dirty) = build([16, 16], 1, &hi, &lo);
        assert_eq!((dirty.pages.len(), dirty.dropped), (1, 1));
        let s = sound([16, 16], &dir, &pool, &hi, &lo);
        assert!(s[1] < s[2]);
        let (dir, pool, _) = build([16, 16], 0, &hi, &lo);
        sound([16, 16], &dir, &pool, &hi, &lo);
        assert_eq!(DirBuf::validate(&dir.words, pool.words.len(), S, T), Ok(()));
    }

    #[test]
    fn bad_planes_are_unknown() {
        let (mut hi, mut lo) = scene();
        hi[0] = f32::NAN;
        hi[9 * 16 + 5] = f32::INFINITY;
        lo[16 + 9] = 11.0; // lower above upper
        lo[16 + 12] = f32::NEG_INFINITY; // a failed lower bound is not "no proof"
        hi[2] = -80000.0; // below the depth domain and not EMPTY
        let (dir, pool, _) = build([16, 16], 8, &hi, &lo);
        assert!(dir.get(0).partial());
        let q = |x, y, z| ask(&dir, &pool, at(x, y, z));
        assert_eq!(q(0, 0, 0.0), 0);
        assert_eq!(q(2, 0, 0.0), 0);
        assert_eq!(q(1, 0, 0.0), 1);
        assert_eq!(q(5, 9, 0.0), 0);
        assert_eq!(q(9, 1, 0.0), 0);
        assert_eq!(q(12, 1, 20.0), 0);
        assert_eq!(q(10, 1, 0.0), 2);
        assert_eq!(DirBuf::validate(&dir.words, pool.words.len(), S, T), Ok(()));
        // Without a page the same coarse cell is wholly unknown.
        let (dir, pool, _) = build([16, 16], 0, &hi, &lo);
        assert_eq!(dir.get(0), Coarse::UNKNOWN);
        assert_eq!(ask(&dir, &pool, at(1, 0, 0.0)), 0);
    }

    #[test]
    fn page_fault_code_owner_valid() {
        let (hi, lo) = scene();
        let (dir, pool, _) = build([16, 16], 8, &hi, &lo);
        let e = dir.get(2);
        let base = (e.page as usize - 1) * PAGE_WORDS;
        let probe = |d: &DirBuf, p: &PoolBuf| ask(d, p, at(5, 9, 0.0));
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
        let mut d = DirBuf {
            words: dir.words.clone(),
        };
        d.words[H_PAGE_CAP] = e.page - 1;
        assert_eq!(probe(&d, &pool), 0);
    }

    #[test]
    fn validate_rejects() {
        let (hi, lo) = scene();
        let (dir, pool, _) = build([16, 16], 8, &hi, &lo);
        let n = pool.words.len();
        let check = |edit: &dyn Fn(&mut DirBuf)| {
            let mut d = DirBuf {
                words: dir.words.clone(),
            };
            edit(&mut d);
            d.seal_header();
            DirBuf::validate(&d.words, n, S, T)
        };
        assert_eq!(check(&|_| {}), Ok(()));
        let other = Ticket {
            snapshot: 7,
            epoch: 2,
        };
        assert_eq!(
            DirBuf::validate(&dir.words, n, S, other),
            Err(Fault::Snapshot)
        );
        assert_eq!(
            DirBuf::validate(
                &dir.words,
                n,
                S,
                Ticket {
                    snapshot: 0,
                    epoch: 1
                }
            ),
            Err(Fault::Snapshot)
        );
        assert_eq!(
            DirBuf::validate(&dir.words, n, [1.0, 0.0, 0.0], T),
            Err(Fault::Sun)
        );
        assert_eq!(DirBuf::validate(&dir.words, 10, S, T), Err(Fault::Pool));
        assert_eq!(
            DirBuf::validate(&dir.words[..40], n, S, T),
            Err(Fault::Size)
        );
        let mut raw = dir.words.clone();
        raw[H_EPOCH] += 1;
        assert_eq!(DirBuf::validate(&raw, n, S, T), Err(Fault::Check));
        // N07-07: malformed coarse entries.
        let up = State::Upper as u32;
        let cover = State::Cover as u32;
        let bad = [
            Coarse {
                hi: f32::NEG_INFINITY,
                lo: f32::NEG_INFINITY,
                page: 0,
                seal: up,
            },
            Coarse {
                hi: 10.0,
                lo: f32::NEG_INFINITY,
                page: 0,
                seal: cover,
            },
            Coarse {
                hi: f32::INFINITY,
                lo: f32::INFINITY,
                page: 0,
                seal: cover,
            },
            Coarse {
                hi: 5.0,
                lo: 10.0,
                page: 0,
                seal: cover,
            },
            Coarse {
                hi: EMPTY[0],
                lo: f32::NEG_INFINITY,
                page: 0,
                seal: up,
            },
            Coarse {
                hi: f32::INFINITY,
                lo: f32::NEG_INFINITY,
                page: 0,
                seal: up,
            },
            Coarse {
                hi: 10.0,
                lo: f32::NEG_INFINITY,
                page: 3,
                seal: up,
            },
            Coarse {
                hi: 10.0,
                lo: f32::NEG_INFINITY,
                page: 0,
                seal: up | 5 << 2,
            },
            Coarse {
                hi: f32::INFINITY,
                lo: f32::NEG_INFINITY,
                page: 4,
                seal: 0,
            },
            Coarse {
                hi: 10.0,
                lo: f32::NEG_INFINITY,
                page: dir.get(2).page,
                seal: up | 5 << 2,
            },
        ];
        for c in bad {
            assert_eq!(check(&|d| d.set(1, c)), Err(Fault::Check), "{c:?}");
        }
        assert_eq!(check(&|d| d.words[H_FLAGS] = 7), Err(Fault::Check));
        assert_eq!(
            check(&|d| d.words[H_SUN + 1] = (-1.0f32).to_bits()),
            Err(Fault::Sun)
        );
    }

    #[test]
    fn stale_ticket_writes_nothing() {
        let (hi, lo) = scene();
        let (dir, mut pool, _) = build([16, 16], 8, &hi, &lo);
        let mut next = dir.fork(8, 2).unwrap();
        let mut dirty = Dirty::default();
        let v = view([16, 16]);
        let before = next.words.clone();
        for t in [
            T,
            Ticket {
                snapshot: 8,
                epoch: 0,
            },
            Ticket {
                snapshot: 0,
                epoch: 2,
            },
        ] {
            let r = commit_strip(
                t,
                v.whole(),
                &hi,
                &lo,
                &mut next,
                &mut pool,
                &Policy::default(),
                &mut dirty,
            );
            assert_eq!(r, Err(Fault::Snapshot));
        }
        assert_eq!(before, next.words);
        assert!(dirty.pages.is_empty() && dirty.retired.is_empty());
        assert_eq!(
            DirBuf::validate(
                &next.words,
                pool.words.len(),
                S,
                Ticket {
                    snapshot: 8,
                    epoch: 2
                }
            ),
            Ok(())
        );
    }

    #[test]
    fn invalidate_cuts_page_and_columns() {
        let (hi, lo) = scene();
        let min = [f32::INFINITY, 4.0, -1.0, 1.5];
        let (dir, mut pool, _) =
            build_with([16, 16], 8, COL_NEAR | COL_AUX_EMPTY, &hi, &lo, Some(&min));
        let v = view([16, 16]);
        assert_eq!(dir.near(0), None); // empty cell: nothing to prove
        assert_eq!(dir.near(1), Some(4.0));
        assert_eq!(dir.near(2), Some(-1.0));
        let foot = v
            .footprint(&[[4.2, 5.0, 9.0], [7.9, 10.0, 15.5]], 0.05)
            .unwrap()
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
        assert_eq!(v.footprint(&[[-9.0, 0.0, 1.0]], 0.05), Ok(None));
        assert_eq!(
            v.footprint(&[[f32::NAN, 0.0, 1.0]], 0.05),
            Err(Fault::NonFinite)
        );
        let slot = dir.get(2).page - 1;
        let t2 = Ticket {
            snapshot: 8,
            epoch: 2,
        };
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
        assert_eq!(retired, vec![slot]);
        assert_eq!(next.get(2), Coarse::UNKNOWN);
        assert_eq!(next.near(2), None);
        let aux = next.words[H_AUX_BASE] as usize + AUX_WORDS * 2;
        assert_eq!(next.words[aux..aux + AUX_WORDS], [0; AUX_WORDS]);
        assert_eq!(
            DirBuf::validate(&next.words, pool.words.len(), S, t2),
            Ok(())
        );
        for z in ZS {
            assert_eq!(ask(&next, &pool, at(5, 9, z)), 0);
            assert_eq!(ask(&next, &pool, at(1, 9, z)), 0);
            for (x, y) in [(1, 1), (9, 1), (9, 9), (13, 9)] {
                assert_eq!(
                    ask(&next, &pool, at(x, y, z)),
                    ask(&dir, &pool, at(x, y, z))
                );
            }
        }
        assert_eq!(next.near(1), Some(4.0));
        // Rebuilding the cell retires nothing a second time.
        let strip = Rect {
            x0: 0,
            y0: 8,
            x1: 8,
            y1: 16,
        };
        let mut dirty = Dirty::default();
        let (h2, l2) = (vec![EMPTY[0]; 64], vec![EMPTY[1]; 64]);
        commit_strip(
            t2,
            strip,
            &h2,
            &l2,
            &mut next,
            &mut pool,
            &Policy::default(),
            &mut dirty,
        )
        .unwrap();
        next.seal_header();
        assert!(dirty.retired.is_empty() && dirty.pages.is_empty());
        assert_eq!(next.get(2).state(), State::Empty);
        assert_eq!(ask(&next, &pool, at(5, 9, 0.0)), 1);
        // The old generation still answers from its untouched page.
        assert_eq!(ask(&dir, &pool, at(5, 9, 0.0)), 2);
    }

    #[test]
    fn near_column() {
        let (hi, lo) = scene();
        // Beyond the upper bound, failed, and out of the domain: no proof.
        let min = [0.0, 11.0, f32::NEG_INFINITY, 70000.0];
        let (dir, pool, _) = build_with([16, 16], 8, COL_NEAR, &hi, &lo, Some(&min));
        for ci in 0..4 {
            assert_eq!(dir.near(ci), None);
        }
        assert_eq!(DirBuf::validate(&dir.words, pool.words.len(), S, T), Ok(()));
        assert_eq!(dir.words[H_TAIL_WORDS] as usize, dir.words.len());
        assert_eq!(dir.words[H_DIR_WORDS], 32 + 16);
        // No strip minimum given: the column stays zero.
        let (dir, pool, _) = build_with([16, 16], 8, COL_NEAR, &hi, &lo, None);
        assert!(dir.words[dir.words[H_NEAR_BASE] as usize..]
            .iter()
            .all(|x| *x == 0));
        // A near word on a cell that is not built and non-empty is refused by validate.
        let mut d = DirBuf {
            words: dir.words.clone(),
        };
        let base = d.words[H_NEAR_BASE] as usize;
        d.words[base] = near_encode(1.0);
        d.seal_header();
        assert_eq!(
            DirBuf::validate(&d.words, pool.words.len(), S, T),
            Err(Fault::Check)
        );
        // Base queries ignore the column.
        sound([16, 16], &dir, &pool, &hi, &lo);
    }

    #[test]
    fn aux_masks_agree_with_pages() {
        let (hi, lo) = scene();
        for columns in [COL_AUX_EMPTY, COL_AUX_COVER] {
            for cap in [8, 1, 0] {
                let (dir, pool, _) = build_with([16, 16], cap, columns, &hi, &lo, None);
                assert_eq!(DirBuf::validate(&dir.words, pool.words.len(), S, T), Ok(()));
                sound([16, 16], &dir, &pool, &hi, &lo);
            }
        }
        // Day: an empty cell of a mixed page certifies without any page.
        let (dir, pool, _) = build_with([16, 16], 0, COL_AUX_EMPTY, &hi, &lo, None);
        assert_eq!(ask(&dir, &pool, at(1, 9, 0.0)), 1);
        assert_eq!(ask(&dir, &pool, at(5, 9, 0.0)), 0);
        // Dusk: a covered cell of a mixed page certifies without any page.
        let (dir, pool, _) = build_with([16, 16], 0, COL_AUX_COVER, &hi, &lo, None);
        assert_eq!(ask(&dir, &pool, at(5, 9, 0.0)), 2);
        assert_eq!(ask(&dir, &pool, at(1, 9, 0.0)), 0);
        assert_eq!(ask(&dir, &pool, at(9, 9, 0.0)), 2);
        assert_eq!(ask(&dir, &pool, at(13, 9, 0.0)), 0);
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
        for round in 0..300 {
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
            let columns = [0, COL_AUX_EMPTY, COL_AUX_COVER, COL_NEAR][round / 3 % 4];
            let (dir, pool, dirty) = build_with(grid, cap, columns, &hi, &lo, None);
            assert!(dirty.pages.len() as u32 <= cap);
            assert_eq!(DirBuf::validate(&dir.words, pool.words.len(), S, T), Ok(()));
            sound(grid, &dir, &pool, &hi, &lo);
        }
    }
}
