//! SkyArc 219 · 07 · P1 · sun-space index layout, R27 (v27).
//!
//! R27 on top of R26: no format, addressing, switch, rule or existing
//! signature change. (A) J07-R26-01: the reader depth rule has one source,
//! the constants `DEPTH_ABS_MASK`, `DEPTH_NORMAL_MIN`, `DEPTH_LIMIT` here and
//! the guarded fragment `P1_DEPTH_READ07` in `layout219.metal` with the same
//! three numbers; `depth_read`, `subnormal` and MSL `s219_depth` are defined
//! by them. Every reader check stays: no sealed variant, no `gate_seal`.
//! (B) J07-R16-03: `invalidate`, `invalidate_ids`, `invalidate_cursor` and
//! `withdraw_rect` count the slots they will hand out and size `retired`
//! once, so it never doubles while old and new storage coexist.
//! R27 was written by hand and has NOT been formatted, compiled or run.
//!
//! R26 on top of R25: no format, addressing, switch or existing signature
//! change, and no new rule. The conditions the gate and the reference writer
//! applied to optional metadata in R25 are now five public predicates, so a
//! writer in another module can ask exactly what the gate will ask:
//! `subnormal`, `depth_read` (a depth a reader takes, bit for bit S4
//! `s4_depth07`), `rows_usable`, `near_usable`, `aux_usable`. The gate, the
//! reference writer and `DirBuf::near` call them. `depth` stays the writer
//! rule and still accepts a subnormal.
//! R26 was written by hand and has NOT been formatted, compiled or run.
//!
//! R25 on top of R24: no format, addressing, switch or signature change, no
//! new function. The gate no longer lets through optional metadata that
//! every reader is bound to refuse. A subnormal value stays a legal depth of
//! an entry or a cell (writers accept it, as C02 `zok` does), and a table
//! containing one still passes; but a row mask, a mask-column record or a
//! near word attached to a subnormal bound, or carrying one, can never be
//! used by a reader, so `validate_gate` refuses it and the reference writer
//! no longer writes it. `DirBuf::near` reads as MSL `near219_abi` does.
//! R25 was written by hand and has NOT been formatted, compiled or run.
//!
//! R24 on top of R23: no format, addressing, switch or existing signature
//! change. One new entry, `DirBuf::verify_claims`: a claim bitmap exported
//! by its builder is checked against the SEALED directory it is said to
//! belong to, by content and bit for bit, together with the whole
//! publication gate for the caller's pool length, sun, ticket and ABI. No
//! second bitmap is built and nothing is allocated at any capacity; the
//! directory is not written; on success the bitmap is as it came in, on any
//! error it is void. The consuming pass of `seal_claims` moved into the
//! private `consume_claims`, which both use.
//! R24 was written by hand and has NOT been formatted, compiled or run.
//!
//! R23 on top of R22: no format, addressing or switch change, no existing
//! signature changed. (A) The builder now applies the rule of the gate and
//! of the readers: a mask column of the wrong kind for the view's sun is
//! refused by `DirBuf::with_columns` / `with_abi`; `aux_column_for` tells a
//! caller which kind a sun carries. (B) The CPU reference reader refuses a
//! subnormal value as a depth, as MSL `s219_depth` and S4 do; writers and
//! the gate still accept it, as C02 `zok` does. (C) `DirBuf::precheck_frame`
//! is the read-only gate for a caller that holds only the frame and the ABI.
//! R23 was written by hand and has NOT been formatted, compiled or run.
//!
//! R22 on top of R21: the gap R21 left open, and the R11 to R14 review items
//! of this station. No format, addressing, switch or public signature
//! change. The mask kind of the aux column must follow the sun of its own
//! table, as S4 decodes it: the empty mask by day (y above 0.5), the cover
//! mask below. `validate_gate` refuses a table whose kind does not match
//! (`Fault::Check`) and the reference reader answers -1 for it (`query_abi`,
//! MSL `sun219_ref_abi`). MSL `s219_depth` refuses subnormals as S4 does.
//! The builder is unchanged and still makes such a table; it fails at the
//! gate. Tests that built a cover mask under the day sun were rewritten.
//! R22 was written by hand and has NOT been formatted, compiled or run.
//!
//! R21 on top of R20: the R7 to R10 review items of this station, no format,
//! addressing, switch or public signature change, no new public function.
//! (A) N07-R9-05: a dirty cluster belongs to a local rebuild and is placed
//! page by page, `DirtyCluster::placement` never answers `Run`; co-location
//! stays a full-build matter. (B) N07-R9-05: every entry that writes a
//! directory checks its shape first (`dir_shape`), so a truncated table or
//! a tail column out of place is neither read past its end nor written.
//! (C) N07-R9-09: the publication gate applies to a non-zero aux record the
//! very rule of the reference reader and of S4 (`aux_sound`), instead of the
//! wider R3 check. Not done: the gate does not tie the aux mode to the sun.
//! R21 was written by hand and has NOT been formatted, compiled or run.
//!
//! R20 on top of R19: the R5 and R6 review items of this station, no format,
//! addressing, switch or public signature change and nothing added for row
//! compaction. (A) N07-R6-06: a row mask is legal only on a whole Upper
//! entry that names its page and carries its stamp, the rule S3 writes by
//! and S4 and S6 read by; `validate_gate`, `set_rows`, `query_abi` and MSL
//! `rows219` now agree, so a page-less, partial or Cover entry is never lit
//! by a mask. (B) N07-R5-06: every commit checks the shape of the directory
//! first (`dir_shape`) and answers `Fault::Grid` for a truncated one instead
//! of panicking. (C) `DirBuf::precheck`, every read-only check in one call,
//! for a step that must change nothing (the frame-serial-0 CPU precheck).
//! R20 was written by hand and has NOT been formatted, compiled or run.
//!
//! R19 on top of R18: the R4 review item N07-R4-05, no format, ABI,
//! addressing, switch or public signature change. The reference lookup
//! (`query_abi`, MSL `sun219_ref_abi`) now reads the mask column only for a
//! whole entry, beside its page or page-less under the solo modifier with no
//! stamp; a partial entry never reads it. `aux_verdict` (MSL `aux219`) takes
//! the coarse entry and applies the record checks of S4 `s4_summary07`:
//! depths, no zero pair, both values within the coarse upper bound, the
//! cover-entry rules; a record that is not all zero and fails one is a bad
//! record and answers 0. "Known empty, proven by metadata" is kept: an Empty
//! entry, a row bit, a set mask bit of a sound day record and an Empty tile
//! cell still answer 1 without a page. The reference writer no longer writes
//! a record whose two bounds are both zero, in either mode.
//! R19 was written by hand and has NOT been formatted, compiled or run.
//!
//! R18 on top of R17: no format, ABI, addressing, shader, switch or existing
//! signature change; the two-level index is as it was. Two entries, each in
//! place of work that exists today. `claimed_slice` seeds a claim bitmap in a
//! slice the caller owns (a stack array, a held buffer) and shares its loop
//! with `claimed_into`, so a builder that keeps the bitmap for a whole build
//! scans the table for it once. `DirBuf::seal_claims` is `seal_header` for
//! such a builder: one pass that also proves the directory names exactly the
//! slots the bitmap held, each once, and consumes the bitmap.
//! `DirBuf::seal_validated` is that seal followed by every other check of
//! `validate_abi`, for a full build, without a second duplicate bitmap: the
//! body of `validate_abi` became the private `validate_gate` with one flag
//! that skips the duplicate-slot check, and `validate_abi` passes false.
//! R18 was written by hand and has NOT been formatted, compiled or run.
//!
//! R17 on top of R16: no format, ABI, addressing, shader, switch or signature
//! change, and no new abstraction. `claimed` no longer has an implementation
//! of its own: it runs through `claimed_into`, so the reusable bitmap path is
//! the one path, exercised by every existing caller, with the same bits,
//! faults and allocation size. The bitmap helper reserves exactly, so a fresh
//! bitmap has the capacity the peak charges. `validate_scratch_bytes` states
//! the one allocation of `validate_abi` (above 16384 pages) that no budget
//! item covered.
//! R17 was written by hand and has NOT been formatted, compiled or run.
//!
//! R16 on top of R15: additions only, no existing function body changed, no
//! format, ABI, addressing, shader or switch change. `budget_items_aligned`
//! is the R15 budget entry on the rounding P2 really uses (a u64 granule, 0
//! or 1 for none, any multiple); `BudgetItems::rebound` and `excess_bytes`
//! charge the buffers really obtained, over-allocation included;
//! `budget_check` tells after the build whether a directory is the one that
//! was budgeted (ABI, grid, columns, flags, capacity, length);
//! `claimed_reusing` hands a slot bitmap back for reuse instead of
//! allocating one per job. None of the budget functions can write anything.
//! R16 was written by hand and has NOT been formatted, compiled or run.
//!
//! R15 on top of R14: no format, ABI, addressing, shader or switch change and
//! no signature changed. (A) One new entry, `budget_items` (`BudgetAsk` ->
//! `BudgetItems`), with `budget_bound` for the buffers really obtained:
//! checked, allocation-free, one direction; column words, DIR and POOL
//! logical and bound-to-granule sizes, mirror and its free list as separate
//! items. It refuses illegal columns or flags, a wrong ABI, an illegal
//! granule and any truncation, and it reuses `dir_items` and `tail_words`.
//! (B) The only existing body touched: `validate_abi` keeps its slot bitmap
//! on the stack up to 16384 pages instead of allocating it per call.
//! R15 was written by hand and has NOT been formatted, compiled or run.
//!
//! R14 on top of R13: additions only, no existing function body changed, no
//! format, ABI, addressing, shader or switch change. (A) Checked byte
//! formulas item by item, to be shared with P2: `DirItems`, `dir_items`,
//! `dir_items_of` for one DIR; `PoolUse`, `pool_use`, `pool_use_union` for
//! the three sizes of a pool (pages really named, logical capacity, bound
//! buffer) and their ratios in thousandths. (B) Twins that allocate nothing:
//! `claimed_into` with `claim_words`, `each_named`, `DirtyCursor::runs_left`.
//! (C) One candidate that nothing calls, `invalidate_cursor_with`. The
//! bad-cell rule and the withdrawal order of R13 are untouched.
//! R14 was written by hand and has NOT been formatted, compiled or run.
//!
//! R13 on top of R12: a close-out, no new format, no new switch, no signature
//! changed. (A) One withdrawal order everywhere, also for a misshapen entry:
//! summary tile, then the entry in one write, then near and aux, and the old
//! slot is handed out last and only when it lies below the header capacity
//! (`retire_entry`, `invalidate`, `invalidate_ids`, `invalidate_cursor`,
//! `withdraw_rect`; `entry_ref` names what is wrong with a reference).
//! (B) `page_agrees`: a whole entry needs every cell of its page valid;
//! `pages_intact` checks it. (C) Shared counters cannot overflow
//! (`peak_bytes`, `named_slots`, `truncate_pages`, `Dirty::dropped`).
//! (D) Fewer repeated reads on the paths S3 and S6 really use
//! (`withdrawn_run`, `invalidate_cursor`, one tile clear per tile).
//! (E) `handoff_bytes`, the physical tally term by term with P2.
//! R13 was written by hand and has NOT been formatted, compiled or run.
//!
//! R12 on top of R11, additions only, no existing function body changed and
//! no new switch. Checks that P2 and S3 carried privately now have one home:
//! the slot bound (`SLOT_LIMIT`, `slot_bound`, `slot_ok`, `named_slots`; zero
//! pages stay legal), the per-cell rule by which a bad cell falls back to the
//! original query (`cell_good`, `page_cells`), and the check that a
//! certificate was really withdrawn (`withdrawn`, `withdrawn_run`,
//! `withdraw_rect`). `Tally` / `switch_bytes` state the logical bytes of
//! several directions and generations alive at once. Both ABIs, header,
//! coarse entry, fine page, tail columns, addressing and shader are
//! unchanged; the R11 row-compact experiment is kept as it was, unused.
//! R12 was written by hand and has NOT been formatted, compiled or run.
//!
//! R11 on top of R10, additions only, no existing function body changed.
//! (A) Defences so that no coarse state certifies through a reference to a
//! page that is not there: `DirtyCursor::finish_exact` (zero pieces pass only
//! when the ticket authorised zero pages), `detach_page` and `truncate_pages`
//! (a lost page or a shortened pool leaves no dangling reference),
//! `pages_intact` (whole-pool check of every named page against the CPU
//! mirror), `revoke` / `revoked` (a withdrawn candidate is refused by every
//! entry). (B) An experiment that nothing here calls: row-compact pages
//! (`stored_rows`, `compact_len`, `compact_row`, `compact_cell`,
//! `compact_pack`, `compact_unpack`). Both ABIs, header, coarse entry, fine
//! page, tail columns, addressing and shader are unchanged.
//! R11 was written by hand and has NOT been formatted, compiled or run.
//!
//! R10 on top of R9: `DirtyCursor`, an ordered cursor over the exact dirty
//! region. The whole list is validated before a cursor exists; pieces are
//! consumed strictly in order as prefixes of the next run; `finish` succeeds
//! only on an exact cover. `invalidate_cursor` is the one invalidation of a
//! local rebuild and `commit_exact` / `commit_exact_with` commit the next
//! piece only after it has been invalidated. Coarse certificate, page
//! reference, row mask, summary tile and tail columns are still withdrawn
//! together. No ABI, format, addressing or shader change.
//! R10 was written by hand and has NOT been formatted, compiled or run.
//!
//! R9 on top of R8: one shared iteration interface over the exact dirty
//! pages of a local rebuild. `dirty_runs` walks the ascending list of dirty
//! coarse indices as runs inside a coarse row (rasterise and commit exactly
//! those pages), `dirty_clusters` as 2x2 clusters with member masks (place
//! the rebuilt pages, odd edges and partly dirty clusters fall back to single
//! pages), and `invalidate_ids` withdraws certificate, page reference, row
//! mask, near, aux and summary tile for exactly those pages. No allocation,
//! no dense bitmap, no ABI, format, addressing or shader change.
//! R9 was written by hand and has NOT been formatted, compiled or run.
//!
//! R8 on top of R7: nothing but a set of pure helpers for an optional 2x2
//! local page order (`cluster_*`, `Placement`). They compute which of a run
//! of consecutive slots each page of a 2x2 block of coarse cells takes,
//! covering odd edges, a missing page, fragmentation fallback and the
//! rebuild of a single page. Both ABIs, the coarse addressing, the page
//! format and the shader are unchanged, and no commit here calls them: row
//! order remains the default.
//! R8 was written by hand and has NOT been formatted, compiled or run.
//!
//! R7 on top of R6, no new format. (A) Every entry that reads, checks or
//! builds a table has a variant with an explicit `abi`; the bare entries
//! accept the base ABI only, `frame_fits` now included; `abi_agree` states
//! the rule that all sources must name the same ABI. (B) Three contracts are
//! functions now: exclusive allocation (`claimed`, `claim`, `unclaim`, used
//! inside every commit), scrubbing wrong rows (`rows_justified`,
//! `scrub_rows`, `drop_row`, `clear_rows`) and retirement (`retire_entry`,
//! `names_slot`, `retirable`).
//! R7 was written by hand and has NOT been formatted, compiled or run.
//!
//! R6 on top of R5. (A) An optional ABI variant, `MAGIC_ROWS`, keeps an 8-bit
//! mask of rows known to be empty in the free high byte of the coarse page
//! word, so a query on such a row is lit without touching its page. A table
//! of one ABI is refused by every reader of the other. (B) The direct seam
//! `commit_strip_with` never records `dirty.pages` or `dirty.retired` and
//! refuses a candidate that brings any. (C) One page encoder, `page_words`,
//! behind `encode_page`, `write_page_to` and `PoolBuf::write`.
//! The base layout is unchanged and remains the default.
//! R6 was written by hand and has NOT been formatted, compiled or run.
//!
//! R5 on top of R4, formats and gates unchanged: a mirror-free, fallible page
//! write (`PageSink`, `write_page_to`, `clear_private`, `page_at`) and a
//! layout seam (`commit_strip_with` and its `PageWrite` callback) so the
//! two-level commit no longer needs a CPU copy of the pool. The original
//! `PoolBuf` and its commit entries remain and behave as before. Nothing here
//! reads the page destination. Not using the new functions switches them off.
//! R5 was written by hand and has NOT been formatted, compiled or run.
//!
//! R4 on top of R3, base ABI still unchanged: one bit-level sun gate
//! (`sun_ok`, `is_day`); a fine lower bound of -inf is a bad value that falls
//! back, never "no cover"; a (0, 0) pair is zero fill, never a proof; s, u, v
//! orthonormal within 4e-6 with `View::new` working in f64; an optional
//! `COL_AUX_SOLO` lets a whole entry that needs no page keep its mask;
//! `encode_page` and `take_code` serve a mirrorless slot ledger.
//! R4 was written by hand and has NOT been formatted, compiled or run.
//!
//! R3 on top of R2, base ABI still unchanged: every depth is strictly inside
//! +/-65536; the aux column is written only beside an allocated, fully valid
//! page and validated value by value; the near column follows the S3/S4/S5
//! rule for whole entries; a third optional column `super` (header word 30)
//! summarises 4x4 coarse cells and is accepted by `validate` only when it is
//! silent or bit-identical to the canonical reduction of the coarse table;
//! `frame_fits` separates logical capacity from bound buffer length.
//! R3 was written by hand and has NOT been formatted, compiled or run.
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
//! No external crates. Thresholds belong to C02 (`light07`).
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
/// R6 row-mask ABI: same header, pages and columns, but the high byte of the
/// coarse page word carries the mask of rows known to be empty.
pub const MAGIC_ROWS: u32 = 0x0721_9002;
/// Low 24 bits of the coarse page word: 0 = no page, otherwise slot + 1.
pub const PAGE_MASK: u32 = 0x00ff_ffff;
/// High 8 bits of the coarse page word under `MAGIC_ROWS`: bit r = row r of
/// the page (fy & 7 == r) is completely valid and completely EMPTY.
pub const ROWS_SHIFT: u32 = 24;
// Words of a fine page, the same for both ABIs.
pub const P_CODE: usize = 0;
pub const P_OWNER: usize = 1;
pub const P_VALID: usize = 2;
pub const P_CELLS: usize = 4;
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
/// J07-R2-01: one four-word summary per 4x4 block of coarse cells.
pub const COL_SUPER: u32 = 8;
pub const SUPER_WORDS: usize = 4;
pub const SUPER_SHIFT: u32 = 2;
/// J07-R3-03 modifier of an aux column: a whole entry that never needed a
/// page may carry its mask without one. A page lost to the budget may not.
pub const COL_AUX_SOLO: u32 = 32;
/// R6 request bit, not a tail column: build the directory under `MAGIC_ROWS`.
pub const COL_ROWS: u32 = 64;
pub const AUX_EMPTY: u32 = 1;
pub const AUX_COVER: u32 = 2;
/// Modifier bit of header word 29. Legal aux modes are 0, 1, 2, 5 and 6.
pub const AUX_SOLO: u32 = 4;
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
/// 0 = no J07-R2-01 summary column, otherwise its first word.
pub const H_SUPER_BASE: usize = 30;
pub const H_CHECK: usize = 31;

// C02 constants. Replace with `light07::*` once both modules share a tree.
const LIT_MARGIN: f32 = 0.49;
const DARK_NEAR: f32 = 0.67;
const DARK_FAR: f32 = 965.85;
const DOMAIN: f32 = 32768.0;
const DIR_UNIT_EPS: f64 = 4e-6;
/// Unit length and mutual orthogonality of s, u, v: the value C02 unified in
/// R4 (`ORTHO_EPS`, equal to `DIR_UNIT_EPS`). P1, S1 and S6 use the same one.
pub const BASIS_EPS: f64 = 4e-6;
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
    x.abs() < DEPTH_MAX
}
/// R7: the two layout versions that exist. Anything else is refused everywhere.
pub fn abi_known(abi: u32) -> bool {
    abi == MAGIC || abi == MAGIC_ROWS
}
/// R7: the ABI a column configuration asks for. The column configuration (part
/// of the S6 key) is the single source of the ABI; the directory header, the
/// control block and every `abi` argument must equal this value.
pub fn columns_abi(columns: u32) -> u32 {
    if columns & COL_ROWS != 0 {
        MAGIC_ROWS
    } else {
        MAGIC
    }
}
/// R7: all sources must agree. Some(abi) when the list is not empty, every
/// element is the same and that value is a known ABI. Typical call:
/// `abi_agree(&[columns_abi(columns), dir.abi(), control_version])`.
/// None means: bind nothing, use the original path.
pub fn abi_agree(sources: &[u32]) -> Option<u32> {
    let first = *sources.first()?;
    (abi_known(first) && sources.iter().all(|s| *s == first)).then_some(first)
}
/// Both values are zero of either sign. Real planes never produce such a pair
/// (hi >= lo + 2 PAD), so it is treated as zero fill: no proof.
#[inline(always)]
pub fn zero_pair(hi: f32, lo: f32) -> bool {
    hi == 0.0 && lo == 0.0
}
/// C02 `comp_ok`: zero of either sign, or a normal finite number. A subnormal
/// component is refused because it may flush to zero under fast-math.
pub fn comp_ok(x: f32) -> bool {
    let m = x.to_bits() & 0x7fff_ffff;
    m == 0 || (m >= 0x0080_0000 && m < 0x7f80_0000)
}
/// C02 `normal_pos`: positive, normal and finite, on the bit pattern.
pub fn normal_pos(x: f32) -> bool {
    let b = x.to_bits();
    b >= 0x0080_0000 && b < 0x7f80_0000
}
/// Shared bit-level sun gate (N07-R3-02), the rule C02 fixed for R4 and the
/// same integer tests as M2 and S2 to S6: every component `comp_ok`, and y
/// `normal_pos`. A sun at or below the horizon, a zero, subnormal, infinite
/// or NaN y all fail.
pub fn sun_ok(s: V) -> bool {
    comp_ok(s[0]) && comp_ok(s[2]) && normal_pos(s[1])
}
/// Day when the sun is above 30 degrees (y > 0.5), dusk otherwise. None for a
/// sun that fails `sun_ok`, which includes every sun at or below the horizon.
pub fn is_day(s: V) -> Option<bool> {
    sun_ok(s).then_some(s[1].to_bits() > 0x3f00_0000)
}
/// Writes one fine page into `dst`, exactly PAGE_WORDS long, in the order a
/// reader of shared memory needs: clear the code, 64 pairs, valid mask, owner,
/// then the code. Returns false and writes nothing for a zero code or a wrong
/// length. Only a slot that no published or in-flight directory names may be
/// written this way.
pub fn encode_page(
    dst: &mut [u32],
    code: u32,
    owner: u32,
    valid: u64,
    hi: &[f32; PAGE_CELLS],
    lo: &[f32; PAGE_CELLS],
) -> bool {
    if dst.len() != PAGE_WORDS {
        return false;
    }
    let Some(page) = page_words(code, owner, valid, hi, lo) else {
        return false;
    };
    dst[P_CODE] = 0;
    dst[P_CELLS..].copy_from_slice(&page[P_CELLS..]);
    dst[P_VALID] = page[P_VALID];
    dst[P_VALID + 1] = page[P_VALID + 1];
    dst[P_OWNER] = page[P_OWNER];
    dst[P_CODE] = page[P_CODE];
    true
}
/// R6: the one place a fine page is encoded, for both ABIs. 132 words:
/// [P_CODE] stamp in 1..CODE_LIMIT, [P_OWNER] owner coarse index, [P_VALID]
/// and the next word the 64-bit valid mask (low word first, bit k for cell
/// k = (fy & 7) * 8 + (fx & 7)), then from [P_CELLS] the pairs hi, lo of cells
/// 0..64. None for a stamp outside its range. Nothing is written anywhere.
pub fn page_words(
    code: u32,
    owner: u32,
    valid: u64,
    hi: &[f32; PAGE_CELLS],
    lo: &[f32; PAGE_CELLS],
) -> Option<[u32; PAGE_WORDS]> {
    if code == 0 || code >= CODE_LIMIT {
        return None;
    }
    let mut page = [0u32; PAGE_WORDS];
    page[P_CODE] = code;
    page[P_OWNER] = owner;
    page[P_VALID] = valid as u32;
    page[P_VALID + 1] = (valid >> 32) as u32;
    for k in 0..PAGE_CELLS {
        page[P_CELLS + 2 * k] = hi[k].to_bits();
        page[P_CELLS + 2 * k + 1] = lo[k].to_bits();
    }
    Some(page)
}
/// R6 row mask: bit r is set when the eight cells of row r are all valid and
/// all EMPTY, that is, when the row certainly has no caster. Rows with any
/// caster, any unknown cell or any other value keep a zero bit.
pub fn empty_rows(valid: u64, hi: &[f32; PAGE_CELLS]) -> u8 {
    let mut rows = 0u8;
    for r in 0..8usize {
        let all_valid = (valid >> (8 * r)) & 0xff == 0xff;
        if all_valid && (0..8usize).all(|c| hi[8 * r + c].to_bits() == EMPTY[0].to_bits()) {
            rows |= 1 << r;
        }
    }
    rows
}
/// Page stamps live in 1..CODE_LIMIT: thirty bits, never zero.
pub const CODE_LIMIT: u32 = 1 << 30;

/// R5: a write-only destination for fine pages, for example shared memory that
/// a GPU also maps. There is deliberately no read method: nothing in this
/// module ever reads the destination back. `at` is a word offset.
/// Every method returns false on failure and must then have written nothing
/// beyond the destination's own guarantees.
pub trait PageSink {
    /// Length of the destination in u32 words, known to the host. Not read
    /// from the destination.
    fn sink_words(&self) -> usize;
    /// Writes the single word `at`, the stamp word of a page.
    fn put_code(&mut self, at: usize, code: u32) -> bool;
    /// Writes `body.len()` consecutive words starting at `at`.
    fn put_body(&mut self, at: usize, body: &[u32]) -> bool;
}

/// Reference sink over memory the caller provides. Write only.
pub struct SliceSink<'a> {
    pub words: &'a mut [u32],
}
impl PageSink for SliceSink<'_> {
    fn sink_words(&self) -> usize {
        self.words.len()
    }
    fn put_code(&mut self, at: usize, code: u32) -> bool {
        match self.words.get_mut(at) {
            Some(w) => {
                *w = code;
                true
            }
            None => false,
        }
    }
    fn put_body(&mut self, at: usize, body: &[u32]) -> bool {
        let Some(end) = at.checked_add(body.len()) else {
            return false;
        };
        match self.words.get_mut(at..end) {
            Some(dst) => {
                dst.copy_from_slice(body);
                true
            }
            None => false,
        }
    }
}

/// First word of a slot, or None for every extreme: no capacity at all, a
/// capacity beyond the 24-bit page index, a slot outside the capacity, an
/// offset that overflows, or a destination too short to hold the whole page.
/// A destination longer than `cap` pages is fine.
pub fn page_at(slot: u32, cap: u32, sink_words: usize) -> Option<usize> {
    if cap == 0 || cap >= 1 << 24 || slot >= cap {
        return None;
    }
    let at = (slot as usize).checked_mul(PAGE_WORDS)?;
    let end = at.checked_add(PAGE_WORDS)?;
    (end <= sink_words).then_some(at)
}

/// Mirror-free, fallible write of one whole page (132 words) into a PRIVATE
/// slot: one that no published or in-flight directory names. The owner of the
/// slots guarantees that, not this function. Nothing is read back.
/// Order: every check first, then stamp := 0, then the 131 body words, and
/// the stamp LAST. On any failure the function returns false, the slot stays
/// private with an undefined body, and the caller neither retries it nor
/// refers to it. The page is encoded on the stack, no heap memory is used.
pub fn write_page_to(
    sink: &mut dyn PageSink,
    cap: u32,
    slot: u32,
    code: u32,
    owner: u32,
    valid: u64,
    hi: &[f32; PAGE_CELLS],
    lo: &[f32; PAGE_CELLS],
) -> bool {
    if code == 0 || code >= CODE_LIMIT {
        return false;
    }
    let Some(at) = page_at(slot, cap, sink.sink_words()) else {
        return false;
    };
    let Some(page) = page_words(code, owner, valid, hi, lo) else {
        return false;
    };
    if !sink.put_code(at, 0) {
        return false;
    }
    if !sink.put_body(at + 1, &page[1..]) {
        return false;
    }
    if !sink.put_code(at, code) {
        // Best effort: leave the slot hidden rather than half stamped.
        let _ = sink.put_code(at, 0);
        return false;
    }
    true
}

/// Revocation: hides every listed private slot by writing a zero stamp, and
/// returns how many could not be reached or written. Call it for the slots of
/// a cancelled, failed or refused candidate before they return to the free
/// list. Never call it for a slot a published or in-flight directory names.
/// A failure here cannot make a query wrong, because nothing names the slot.
pub fn clear_private(sink: &mut dyn PageSink, cap: u32, slots: &[u32]) -> u32 {
    let words = sink.sink_words();
    let mut failed = 0u32;
    for slot in slots {
        let ok = match page_at(*slot, cap, words) {
            Some(at) => sink.put_code(at, 0),
            None => false,
        };
        if !ok {
            failed = failed.saturating_add(1);
        }
    }
    failed
}

/// Worst-case CPU bytes of the page store for one light profile, the shared
/// pool itself (cap * 528 bytes, one copy either way) not counted.
/// Mirrored: the `PoolBuf` words plus its free stack. Direct: one page on the
/// stack per writer, and nothing in this module that grows with `cap`. The
/// owner's slot ledger is counted by its owner.
pub fn pool_cpu_bytes(cap: u32, mirrored: bool, writers: u32) -> u64 {
    if mirrored {
        cap as u64 * (PAGE_BYTES as u64 + 4)
    } else {
        writers as u64 * PAGE_BYTES as u64
    }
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
        // The sun passes the shared bit-level gate (positive normal y, no
        // subnormal component) and the three axes are orthonormal. The axes
        // obey the same component rule.
        if !(uf.iter().all(|x| comp_ok(*x)) && vf.iter().all(|x| comp_ok(*x))) {
            return Err(Fault::Sun);
        }
        let unit = (dot64(sw, sw) - 1.0).abs() <= DIR_UNIT_EPS
            && (dot64(uw, uw) - 1.0).abs() <= BASIS_EPS
            && (dot64(vw, vw) - 1.0).abs() <= BASIS_EPS;
        let square = dot64(sw, uw).abs() <= BASIS_EPS
            && dot64(sw, vw).abs() <= BASIS_EPS
            && dot64(uw, vw).abs() <= BASIS_EPS;
        if !sun_ok(s) || !unit || !square {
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
    /// u = normalize(Y x s), v = normalize(s x u), table centred on `centre`.
    /// Both axes are computed and normalised in f64 and only then rounded to
    /// f32, so they meet `BASIS_EPS` even when `s` is off unit length by the
    /// permitted 4e-6. The low bits differ from glam and from R3. Only self
    /// consistency is required, because the header carries exactly the
    /// coefficients used here.
    pub fn new(s: V, centre: [f64; 3], grid: [u32; 2], dx: f32, dy: f32) -> Result<View, Fault> {
        if !sun_ok(s) || !centre.iter().all(|x| x.is_finite()) {
            return Err(Fault::Sun);
        }
        let sw = wide(s);
        let n = (sw[2] * sw[2] + sw[0] * sw[0]).sqrt();
        if !(n > 1e-3) {
            return Err(Fault::Sun);
        }
        let uw = [sw[2] / n, 0.0, -sw[0] / n];
        let cross = [
            sw[1] * uw[2] - sw[2] * uw[1],
            sw[2] * uw[0] - sw[0] * uw[2],
            sw[0] * uw[1] - sw[1] * uw[0],
        ];
        let m = dot64(cross, cross).sqrt();
        if !(m > 0.5) {
            return Err(Fault::Sun);
        }
        let uf = [uw[0] as f32, 0.0, uw[2] as f32];
        let vf = [
            (cross[0] / m) as f32,
            (cross[1] / m) as f32,
            (cross[2] / m) as f32,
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

/// Words of the optional columns for a coarse grid of `cw` x `ch` entries,
/// in their fixed order: near, aux, super.
fn column_words(cw: u32, ch: u32, columns: u32) -> usize {
    let cells = cw as usize * ch as usize;
    let near = if columns & COL_NEAR != 0 { cells } else { 0 };
    let aux = if columns & (COL_AUX_EMPTY | COL_AUX_COVER) != 0 {
        AUX_WORDS * cells
    } else {
        0
    };
    let [mw, mh] = super_grid(cw, ch);
    let sup = if columns & COL_SUPER != 0 {
        SUPER_WORDS * mw as usize * mh as usize
    } else {
        0
    };
    near + aux + sup
}
fn columns_legal(flags: u32, columns: u32) -> bool {
    let both = COL_AUX_EMPTY | COL_AUX_COVER;
    columns & !(COL_NEAR | both | COL_SUPER | COL_AUX_SOLO | COL_ROWS) == 0
        && (columns & COL_AUX_SOLO == 0 || columns & both != 0)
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
        // R23: the builder applies the rule of the gate and of the readers.
        // A mask column must be of the kind this view's sun carries: the
        // empty mask by day (y above 0.5), the cover mask below. The wrong
        // kind is refused here, before anything is allocated, instead of at
        // the seal after a whole build.
        let masks = COL_AUX_EMPTY | COL_AUX_COVER;
        if columns & masks != 0 && Some(columns & masks) != aux_column_for(view.s) {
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
        let total = table + column_words(cw, ch, columns);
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
        // The row-mask ABI changes only this word and the meaning of the high
        // byte of each coarse page word. It is a request bit, not a column.
        a[H_MAGIC] = if columns & COL_ROWS != 0 { MAGIC_ROWS } else { MAGIC };
        let columns = columns & !COL_ROWS;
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
                let mode = if columns & COL_AUX_EMPTY != 0 {
                    AUX_EMPTY
                } else {
                    AUX_COVER
                };
                let solo = if columns & COL_AUX_SOLO != 0 { AUX_SOLO } else { 0 };
                a[H_AUX_MODE] = mode | solo;
                next += AUX_WORDS * cells;
            }
            if columns & COL_SUPER != 0 {
                a[H_SUPER_BASE] = next as u32;
            }
            a[H_TAIL_WORDS] = total as u32;
        }
        let mut d = DirBuf { words: a };
        d.seal_header();
        Ok(d)
    }
    /// R7: construction with an explicit ABI. `columns` may or may not carry
    /// `COL_ROWS`, but it may not contradict `abi`: the base ABI with
    /// `COL_ROWS` set, or an unknown ABI, is `Fault::Magic`. The header of the
    /// result always carries exactly `abi`.
    pub fn with_abi(
        view: &View,
        ticket: Ticket,
        page_cap: u32,
        flags: u32,
        columns: u32,
        abi: u32,
    ) -> Result<DirBuf, Fault> {
        if !abi_known(abi) || (abi == MAGIC && columns & COL_ROWS != 0) {
            return Err(Fault::Magic);
        }
        let columns = if abi == MAGIC_ROWS { columns | COL_ROWS } else { columns };
        let dir = DirBuf::with_columns(view, ticket, page_cap, flags, columns)?;
        if dir.abi() != abi {
            return Err(Fault::Magic);
        }
        Ok(dir)
    }
    /// R7: `validate_abi` on this directory. The gate before publication, with
    /// the ABI taken from the caller's configuration, never from `self`.
    pub fn check(&self, pool_words: usize, sun: V, ticket: Ticket, abi: u32) -> Result<(), Fault> {
        DirBuf::validate_abi(&self.words, pool_words, sun, ticket, abi)
    }
    /// R7: withdraws the whole row mask of an entry. Page number, stamp and
    /// state stay. A no-op under the base ABI, where the byte is zero anyway.
    pub fn clear_rows(&mut self, ci: usize) {
        if ci < self.cells() {
            self.words[HEAD_WORDS + COARSE_WORDS * ci + 2] &= PAGE_MASK;
        }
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
    /// `page` is always the page number alone (low 24 bits). Under the base
    /// ABI the high byte is zero anyway; under `MAGIC_ROWS` the row mask is
    /// read with `rows`.
    pub fn get(&self, ci: usize) -> Coarse {
        let e = &self.words[HEAD_WORDS + COARSE_WORDS * ci..][..COARSE_WORDS];
        Coarse {
            hi: f32::from_bits(e[0]),
            lo: f32::from_bits(e[1]),
            page: e[2] & PAGE_MASK,
            seal: e[3],
        }
    }
    /// Writes the entry with an empty row mask. A caller that knows nothing of
    /// row masks therefore withdraws the mask whenever it rewrites an entry,
    /// which is always safe.
    pub fn set(&mut self, ci: usize, c: Coarse) {
        let e = &mut self.words[HEAD_WORDS + COARSE_WORDS * ci..][..COARSE_WORDS];
        e.copy_from_slice(&[c.hi.to_bits(), c.lo.to_bits(), c.page & PAGE_MASK, c.seal]);
    }
    /// The ABI this directory was built under: `MAGIC` or `MAGIC_ROWS`.
    pub fn abi(&self) -> u32 {
        self.words[H_MAGIC]
    }
    /// Mask of rows known to be empty. Always zero under the base ABI.
    pub fn rows(&self, ci: usize) -> u8 {
        if self.words[H_MAGIC] != MAGIC_ROWS {
            return 0;
        }
        (self.words[HEAD_WORDS + COARSE_WORDS * ci + 2] >> ROWS_SHIFT) as u8
    }
    /// Stores the mask of rows known to be empty beside the page number.
    /// Only under `MAGIC_ROWS` and only for a built, non-empty entry
    /// (state >= 2). A mask of all eight rows is refused: that is an empty
    /// entry, not a mask. Returns whether the word was written; when it was
    /// not, the entry keeps an empty mask.
    pub fn set_rows(&mut self, ci: usize, rows: u8) -> bool {
        if self.words[H_MAGIC] != MAGIC_ROWS || rows == 0xff {
            return false;
        }
        let e = &mut self.words[HEAD_WORDS + COARSE_WORDS * ci..][..COARSE_WORDS];
        // R20 (N07-R6-06): a non-zero mask only on a whole Upper entry that
        // names its page and carries its stamp. An empty mask may still be
        // written on any built entry, which only clears.
        let whole_paged_upper = e[3] & 3 == 2
            && !(e[0] == INF_BITS && e[1] == NEG_INF_BITS)
            && e[2] & PAGE_MASK != 0
            && e[3] >> 2 != 0;
        if e[3] & 3 < 2 || (rows != 0 && !whole_paged_upper) {
            return false;
        }
        e[2] = (e[2] & PAGE_MASK) | (rows as u32) << ROWS_SHIFT;
        true
    }
    /// The complete all-caster minimum of a coarse cell, when one was proven.
    pub fn near(&self, ci: usize) -> Option<f32> {
        let base = self.words[H_NEAR_BASE] as usize;
        if base == 0 || ci >= self.cells() {
            return None;
        }
        let e = self.get(ci);
        let v = near_decode(*self.words.get(base + ci)?)?;
        // R25: a reader, like MSL `near219_abi` (`s219_depth` on both the
        // bound and the proof): a subnormal on either side is no proof.
        // R26: the shared predicate, the one the gate and writers apply.
        near_usable(e, v).then_some(v)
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
        // R21: nothing to seal in less than a header, and no panic.
        if self.words.len() < HEAD_WORDS {
            return;
        }
        let end = (self.words[H_DIR_WORDS] as usize).min(self.words.len());
        let used = self.words[HEAD_WORDS..end]
            .chunks_exact(COARSE_WORDS)
            .filter(|e| e[3] & 3 != 0 && e[2] & PAGE_MASK != 0)
            .count();
        self.words[H_PAGES_USED] = used as u32;
        self.words[H_CHECK] = fnv(&self.words[..H_CHECK]);
    }
    /// CPU gate on the private mirror before the frame gate of S6. Necessary,
    /// not sufficient: S6 must still accept the frame. On any error the host
    /// selects the original library, nothing of 07 is bound.
    /// `ticket` is the S6 ticket of the request, `sun` the frame's sun vector.
    /// This entry accepts the base ABI only: a `MAGIC_ROWS` table is refused
    /// here, as an old table is refused by `validate_abi(.., MAGIC_ROWS)`.
    pub fn validate(words: &[u32], pool_words: usize, sun: V, ticket: Ticket) -> Result<(), Fault> {
        DirBuf::validate_abi(words, pool_words, sun, ticket, MAGIC)
    }
    /// R6: the same gate for an explicit ABI. `abi` comes from the caller's
    /// configuration (the S6 key and the control block), never from the table.
    /// Only a table whose magic is exactly `abi` passes, so switching ABI
    /// rejects every table built under the other one. Under `MAGIC_ROWS` the
    /// high byte of each coarse page word is a row mask: zero unless the entry
    /// is built and non-empty, and never all eight rows. Under the base ABI it
    /// must be zero.
    pub fn validate_abi(
        words: &[u32],
        pool_words: usize,
        sun: V,
        ticket: Ticket,
        abi: u32,
    ) -> Result<(), Fault> {
        // R18: the gate itself is `validate_gate`. This entry runs all of it.
        DirBuf::validate_gate(words, pool_words, sun, ticket, abi, false)
    }
    /// R18: every check of `validate_abi`. With `unique` true the one check
    /// "no slot is named by two entries" is skipped together with its
    /// bitmap, because the caller has just proven it on these very words
    /// (`seal_claims`). Nothing else changes with the flag. Private: the
    /// only caller that may pass true is `seal_validated`.
    fn validate_gate(
        words: &[u32],
        pool_words: usize,
        sun: V,
        ticket: Ticket,
        abi: u32,
        unique: bool,
    ) -> Result<(), Fault> {
        if words.len() < HEAD_WORDS {
            return Err(Fault::Size);
        }
        if (abi != MAGIC && abi != MAGIC_ROWS)
            || words[H_MAGIC] != abi
            || words[H_BASE] != (HEAD_WORDS as f32).to_bits()
        {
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
        if !flags_legal(flags) {
            return Err(Fault::Check);
        }
        let cells = cw as usize * ch as usize;
        let table = HEAD_WORDS + COARSE_WORDS * cells;
        let (near, aux, raw_mode) = (
            words[H_NEAR_BASE] as usize,
            words[H_AUX_BASE] as usize,
            words[H_AUX_MODE],
        );
        // Mode 1 or 2, optionally with the page-less modifier. Nothing else.
        let (mode, solo) = (raw_mode & 3, raw_mode & AUX_SOLO != 0);
        if raw_mode & !(3 | AUX_SOLO) != 0 || mode == 3 || (solo && mode == 0) {
            return Err(Fault::Check);
        }
        let mut total = table;
        if near != 0 {
            if near != total {
                return Err(Fault::Check);
            }
            total += cells;
        }
        let lower = flags & FLAG_LOWER != 0;
        if (aux != 0) != (mode != 0) || (mode == AUX_COVER && !lower) {
            return Err(Fault::Check);
        }
        // R22 (N07-R9-09): the mask kind follows the sun of this very table,
        // as S4 decodes it: a day sun (y above 0.5) carries the empty mask, a
        // lower sun the cover mask. A table whose kind does not match would
        // be refused by every ray on the GPU, so it is refused here.
        if aux != 0 && mode != aux_mode_for(words[H_SUN + 1]) {
            return Err(Fault::Check);
        }
        if aux != 0 {
            if aux != total {
                return Err(Fault::Check);
            }
            total += AUX_WORDS * cells;
        }
        let sup = words[H_SUPER_BASE] as usize;
        let [mw, mh] = super_grid(cw, ch);
        if sup != 0 {
            if sup != total {
                return Err(Fault::Check);
            }
            total += SUPER_WORDS * mw as usize * mh as usize;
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
        // R15: up to SEEN_STACK_PAGES pages the bitmap lives on the stack
        // (2 KiB), so the gate before every publication allocates nothing
        // for the usual capacity. A larger capacity still uses the heap.
        // R18: no bitmap at all when uniqueness was proven by the caller.
        let seen_words = if unique { 0 } else { (cap as usize + 31) / 32 };
        let mut seen_small = [0u32; SEEN_STACK_PAGES / 32];
        let mut seen_large: Vec<u32>;
        let seen: &mut [u32] = if seen_words <= seen_small.len() {
            &mut seen_small[..seen_words]
        } else {
            seen_large = zeroed(seen_words).ok_or(Fault::Size)?;
            &mut seen_large[..]
        };
        let empty = EMPTY[0].to_bits();
        for (ci, e) in words[HEAD_WORDS..table]
            .chunks_exact(COARSE_WORDS)
            .enumerate()
        {
            let (state, page, code) = (e[3] & 3, e[2] & PAGE_MASK, e[3] >> 2);
            let rows = e[2] >> ROWS_SHIFT;
            // Base ABI: the high byte is zero. Row ABI: a mask only on a built
            // non-empty entry, and never all eight rows (that is an empty entry).
            // R20 (N07-R6-06): and only on a whole Upper entry that names its
            // page, the rule S3 writes by and S4 and S6 read by. A page-less,
            // partial or Cover entry with a mask is refused.
            // R26: the entry as a `Coarse`, for the shared predicates below.
            let entry = Coarse {
                hi: fl(e[0]),
                lo: fl(e[1]),
                page,
                seal: e[3],
            };
            // R25: every reader refuses a subnormal upper bound before it
            // looks at the mask, so a mask there can never be used.
            // R26: `rows_usable` is that whole rule (Upper, a readable upper
            // bound and so not partial, a page and its stamp), the function
            // writers call too.
            let masked_ok = abi == MAGIC_ROWS && rows != 0xff && rows_usable(entry);
            if rows != 0 && !masked_ok {
                return Err(Fault::Check);
            }
            let (hi, lo) = (fl(e[0]), fl(e[1]));
            let partial = state == 2 && e[0] == INF_BITS && e[1] == NEG_INF_BITS;
            let shape = match state {
                // Unknown never keeps a page or a code alive.
                0 => page == 0 && e[3] == 0,
                1 => e[0] == empty && e[1] == empty && page == 0 && e[3] == 1,
                2 => (partial && page != 0) || (depth(hi) && e[1] == NEG_INF_BITS),
                // A (0, 0) cover pair is zero fill, not a caster at depth zero.
                _ => lower && depth(hi) && depth(lo) && lo <= hi && !zero_pair(hi, lo),
            };
            if !shape || page > cap || (page != 0) != (code != 0) {
                return Err(Fault::Check);
            }
            if page != 0 && !unique {
                let slot = (page - 1) as usize;
                if seen[slot / 32] >> (slot % 32) & 1 != 0 {
                    return Err(Fault::Check);
                }
                seen[slot / 32] |= 1 << (slot % 32);
            }
            if near != 0 && words[near + ci] != 0 {
                // A proof needs a whole built entry and a depth not above its bound.
                match near_decode(words[near + ci]) {
                    // R25: and neither the proof nor the bound it is held
                    // against may be subnormal. No reader accepts either, so
                    // such a word is a near proof nobody can use.
                    // R26: `near_usable` is that rule, shared with writers
                    // and with `DirBuf::near`.
                    Some(v) if near_usable(entry, v) => {}
                    _ => return Err(Fault::Check),
                }
            }
            if aux != 0 {
                let a = &words[aux + AUX_WORDS * ci..][..AUX_WORDS];
                let none = a.iter().all(|x| *x == 0);
                // Without a page the mask is legal only under the page-less
                // modifier (J07-R3-03). A dropped page must have left zeros.
                // R21 (N07-R9-09): a record that is not all zero must pass
                // the very rule the reference reader and S4 apply to it
                // (`aux_sound`): depths, no zero pair, both values within the
                // coarse upper bound, the cover-entry rules. The gate is no
                // longer wider than the readers.
                // R25: and no bound of the record, nor the entry's own upper
                // bound, is subnormal: the readers call such a record bad, so
                // its known-empty bits could never count.
                // R26: `aux_usable` is all of that in one function, the one
                // writers call too (whole entry; a page, or page-less without
                // a stamp under the solo modifier; `aux_sound`; no subnormal).
                let sane = none || aux_usable(mode, lower, solo, entry, [a[0], a[1], a[2], a[3]]);
                if !sane {
                    return Err(Fault::Check);
                }
            }
        }
        // J07-R2-01: a summary tile is either silent or exactly the canonical
        // reduction of the coarse table. A stale, forged or independently
        // miscomputed tile can therefore never certify anything.
        if sup != 0 {
            for my in 0..mh {
                for mx in 0..mw {
                    let at = sup + SUPER_WORDS * (my as usize * mw as usize + mx as usize);
                    let t = &words[at..at + SUPER_WORDS];
                    let want = super_reduce(words, mx, my);
                    if t.iter().any(|x| *x != 0) && t != &want[..] {
                        return Err(Fault::Check);
                    }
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
        // R6: a slot outside the mirror no longer panics. It returns 0, which
        // is not a stamp, and every commit treats a zero stamp as a breach.
        let Some(at) = (slot as usize).checked_mul(PAGE_WORDS) else {
            return 0;
        };
        let Some(end) = at.checked_add(PAGE_WORDS) else {
            return 0;
        };
        if end > self.words.len() {
            return 0;
        }
        let code = self.take_code();
        if encode_page(&mut self.words[at..end], code, owner, valid, hi, lo) {
            code
        } else {
            0
        }
    }
    /// True when the slot exists in the mirror and its code word is zero: free
    /// or never written. Lets a builder check a slot without touching `words`.
    pub fn slot_blank(&self, slot: u32) -> bool {
        self.words.get(slot as usize * PAGE_WORDS) == Some(&0)
    }
    /// The next page stamp, never zero, without writing any page. For a ledger
    /// that writes pages straight into shared memory with `encode_page`.
    pub fn take_code(&mut self) -> u32 {
        let code = if self.next_code == 0 || self.next_code >= 1 << 30 {
            1
        } else {
            self.next_code
        };
        self.next_code = if code >= (1 << 30) - 1 { 1 } else { code + 1 };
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
    // R20 (N07-R5-06): a truncated directory is an error, never a panic.
    dir_shape(dir)?;
    // The original mirror path, unchanged in behaviour: pages go into
    // `PoolBuf.words` and the slots written are listed in `dirty.pages`.
    let cap = dir.words[H_PAGE_CAP];
    if pool.page_cap() < cap {
        return Err(Fault::Pool);
    }
    let mut written: Vec<u32> = Vec::new();
    let result = {
        let mut write = |ci: u32,
                         valid: u64,
                         ph: &[f32; PAGE_CELLS],
                         pl: &[f32; PAGE_CELLS]|
         -> Result<Option<(u32, u32)>, Fault> {
            match pool.alloc() {
                Some(slot) if slot < cap => {
                    let code = pool.write(slot, ci, valid, ph, pl);
                    written.push(slot);
                    Ok(Some((slot + 1, code)))
                }
                Some(slot) => {
                    pool.free.push(slot);
                    Ok(None)
                }
                None => Ok(None),
            }
        };
        commit_core(ticket, rect, hi, lo, all_min, dir, &mut write, policy, dirty, true)
    };
    // Whole pool only: every page written is registered, one by one.
    dirty.pages.extend_from_slice(&written);
    result
}

/// Page-write callback of the layout seam, the same shape as S3's direct
/// entry. Arguments: owner coarse index, valid mask, 64 upper and 64 lower
/// bounds. Results:
///   Ok(Some((page, code)))  the whole page is written; page = slot + 1,
///                           code is its nonzero 30-bit stamp
///   Ok(None)                no free slot, and only that: the page is not
///                           built and the coarse entry keeps its bounds
///   Err(fault)              cancelled, out of memory, truncated, failed
///                           write or wrong ticket: the whole candidate is void
pub type PageWrite<'a> =
    dyn FnMut(u32, u64, &[f32; PAGE_CELLS], &[f32; PAGE_CELLS]) -> Result<Option<(u32, u32)>, Fault> + 'a;

/// The two-level commit behind the seam (R5). It no longer knows where pages
/// live: every page it wants is handed to `write`. With a direct, mirror-free
/// writer the slots it obtains are private to the job, `dirty.pages` stays
/// empty (the only page record is the owner's ledger) and an `Err` from the
/// callback is returned at once, leaving a partly written private directory
/// that the caller must discard together with its private slots.
/// A reference outside the table's page capacity or a stamp outside
/// 1..CODE_LIMIT breaks the contract and yields `Fault::Pool`.
///
/// R6, direct mode is strict about the page record: the candidate's
/// `dirty.pages` and `dirty.retired` must be empty on entry (`Fault::Check`,
/// nothing written) and stay empty, because the owner's ledger (S6) is the
/// only record of direct pages. An entry that still names a page when it is
/// about to be rewritten yields `Fault::Pool`: the caller must invalidate
/// through the ledger first, the layout neither records nor silently drops
/// the old slot. Only the whole-pool path registers pages one by one.
pub fn commit_strip_with(
    ticket: Ticket,
    rect: Rect,
    hi: &[f32],
    lo: &[f32],
    all_min: Option<&[f32]>,
    dir: &mut DirBuf,
    write: &mut PageWrite<'_>,
    policy: &Policy,
    dirty: &mut Dirty,
) -> Result<(), Fault> {
    if !dirty.pages.is_empty() || !dirty.retired.is_empty() {
        return Err(Fault::Check);
    }
    commit_core(ticket, rect, hi, lo, all_min, dir, write, policy, dirty, false)
}

/// Shared body of the whole-pool and the direct commit. `whole` selects who
/// keeps the record of replaced pages: the candidate's `dirty.retired`
/// (whole pool) or nobody here (direct, where a replaced page is an error).
fn commit_core(
    ticket: Ticket,
    rect: Rect,
    hi: &[f32],
    lo: &[f32],
    all_min: Option<&[f32]>,
    dir: &mut DirBuf,
    write: &mut PageWrite<'_>,
    policy: &Policy,
    dirty: &mut Dirty,
    whole: bool,
) -> Result<(), Fault> {
    // R20 (N07-R5-06): before the first header word is read.
    dir_shape(dir)?;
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
    // R7 exclusive allocation: the slots this directory already names. Every
    // page the callback returns must claim a slot nobody in this directory
    // holds, in the whole-pool and in the direct path alike.
    let mut held = claimed(&dir.words)?;
    let cw = dir.words[H_CW] as usize;
    let lower = dir.words[H_FLAGS] & FLAG_LOWER != 0;
    let mode = dir.words[H_AUX_MODE] & 3;
    let solo = dir.words[H_AUX_MODE] & AUX_SOLO != 0;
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
                let good = (h == EMPTY[0] || depth(h))
                    && (l == EMPTY[1] || (depth(l) && l <= h))
                    && !zero_pair(h, l);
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
            // An invalidated entry no longer names a page. Whole pool: a page
            // still named here is reported exactly once. Direct: the ledger
            // owns old pages, so a page still named here is a breach.
            if old.page != 0 {
                if !whole {
                    return Err(Fault::Pool);
                }
                dirty.retired.push(old.page - 1);
                // This entry is about to be rewritten and no longer holds it.
                unclaim(&mut held, old.page - 1);
            }
            // A page was wanted and the budget refused it.
            let mut missed = false;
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
                let wanted = valid != 0 && g1.max(g2) > policy.min_gain;
                if wanted {
                    match write(ci as u32, valid, &ph, &pl)? {
                        Some((p, c)) => {
                            if p == 0 || p > dir.words[H_PAGE_CAP] || c == 0 || c >= CODE_LIMIT {
                                return Err(Fault::Pool);
                            }
                            // A slot another entry of this directory holds is a breach.
                            if !claim(&mut held, dir.words[H_PAGE_CAP], p - 1) {
                                return Err(Fault::Pool);
                            }
                            page = p;
                            code = c;
                        }
                        None => dirty.dropped = dirty.dropped.saturating_add(1),
                    }
                }
                missed = wanted && page == 0;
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
            // R6 row mask, only under MAGIC_ROWS (a no-op otherwise): rows whose
            // eight cells were all seen valid and EMPTY in this very commit.
            // The reference writer keeps it only beside the page it has just
            // written, the rule S4 reads by and S6 accepts in direct mode.
            // An entry without a page therefore keeps an empty mask: a missing
            // page stays ambiguous and can never look like an empty row.
            // R25: the optional metadata of an entry (row mask, mask column,
            // near word) is written only when a reader can use it. A
            // subnormal bound is a legal value of the entry itself, but every
            // reader refuses it, so nothing is attached to such an entry.
            // R26: decided by the shared predicates `rows_usable`,
            // `aux_usable` and `near_usable`, the ones the gate applies.
            if rows_usable(entry) {
                // R7: through the checked setter, the same one S3 may use.
                let _ = set_rows_checked(dir, ci, empty_rows(valid, &ph), valid, &ph);
            }
            // Built, non-empty and without a single unknown cell.
            let complete = entry.seal & 3 >= 2 && !entry.partial();
            // The mask needs all 64 cells valid, and then either an allocated
            // page (same rule as S3) or, under the page-less modifier, an entry
            // that never asked for one. A page the budget refused leaves zeros.
            // In both cases a0 is a depth.
            // R19 / R25 / R26: the record is written only when `aux_usable`
            // accepts it, which is what the gate will ask: a page or the solo
            // case, the record rule of the readers (no zero pair, both values
            // within the coarse bound, the cover-entry rules) and no
            // subnormal bound. Anything else leaves four zero words and the
            // page answers. Without a mask column (`mode == 0`) it is never
            // accepted.
            let record = [a0.to_bits(), a1.to_bits(), mask as u32, (mask >> 32) as u32];
            let masked = complete
                && valid == u64::MAX
                && aux_usable(mode, lower, solo && !missed, entry, record);
            let aux = if masked { record } else { [0; AUX_WORDS] };
            dir.set_aux(ci, aux);
            // The all-caster minimum is kept for a whole entry that either has
            // its page or never needed one. A page lost to the budget, a
            // partial page, an empty or unknown entry keep no near word.
            let near = match all_min {
                Some(m) if complete && !missed => {
                    let v = m[(py - pages.y0) as usize * pages.w() + (px - pages.x0) as usize];
                    // The nearest caster cannot lie beyond the farthest one.
                    // R25 / R26: and both must be values a reader accepts.
                    if near_usable(entry, v) {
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
    // Rebuild the 4x4 summaries this strip touches, neighbours included.
    write_super(dir, pages, false);
    dirty.coarse = Some(dirty.coarse.map_or(pages, |r| r.union(pages)));
    Ok(())
}

/// Withdraws every proof of the coarse cells touched by a fine rectangle:
/// the entry becomes `Coarse::UNKNOWN` with no page and no code, its near word
/// and aux entry are cleared, and the slot it named is listed once in
/// `retired`. Run on a forked private directory, then `seal_header`.
pub fn invalidate(dir: &mut DirBuf, rect: Rect, retired: &mut Vec<u32>) -> Rect {
    // R21 (N07-R9-05): a truncated directory or a tail column out of place is
    // not touched. This function cannot report it: it withdraws nothing and
    // returns the empty rectangle. `withdraw_rect` returns `Fault::Grid`.
    if dir_shape(dir).is_err() {
        return Rect {
            x0: 0,
            y0: 0,
            x1: 0,
            y1: 0,
        };
    }
    let [cw, ch] = dir.coarse_grid();
    let p = rect.pages();
    let p = Rect {
        x0: p.x0.min(cw),
        y0: p.y0.min(ch),
        x1: p.x1.min(cw),
        y1: p.y1.min(ch),
    };
    // Every summary tile that intersects the rectangle makes no claim until a
    // commit rebuilds it. A caster spanning several tiles clears all of them.
    // R13: the tiles go first, then each entry in one write, then its
    // columns, and the old slot is reported last and only when the page
    // number lies inside the header capacity.
    // R27 (J07-R16-03): the slots are counted first and `retired` is sized
    // once, so it never doubles while old and new storage coexist. If it
    // cannot be sized, nothing is withdrawn and the empty rectangle says so.
    if retired.try_reserve_exact(rect_slots(dir, p)).is_err() {
        return Rect {
            x0: 0,
            y0: 0,
            x1: 0,
            y1: 0,
        };
    }
    write_super(dir, p, true);
    let cap = dir.words[H_PAGE_CAP];
    for y in p.y0..p.y1 {
        for x in p.x0..p.x1 {
            let ci = (y * cw + x) as usize;
            let page = dir.get(ci).page;
            dir.set(ci, Coarse::UNKNOWN);
            dir.set_near(ci, 0);
            dir.set_aux(ci, [0; AUX_WORDS]);
            if page != 0 && page <= cap {
                retired.push(page - 1);
            }
        }
    }
    p
}

// ---- R7 contracts as functions: exclusive allocation -----------------------

/// Bitmap, one bit per slot, of the slots the entries of one directory name.
/// `Fault::Check` when two entries name the same slot, a page number exceeds
/// the header capacity, or the capacity itself is out of range; `Fault::Size`
/// for a truncated table. Page numbers are the low 24 bits of the page word.
/// Exclusive inside ONE directory. Whether an older directory still names a
/// slot is the retirement question, see `retirable`.
pub fn claimed(words: &[u32]) -> Result<Vec<u64>, Fault> {
    // R17: one implementation. This is `claimed_into` on a fresh vector: the
    // same checks in the same order, the same exact reservation of
    // `claim_words(page_cap)` words, the same bits. A caller that wants to
    // keep the storage calls `claimed_reusing` or `claimed_into` instead.
    claimed_reusing(words, Vec::new())
}
/// Takes a slot for one entry. False when the slot is already held, lies
/// outside the capacity or outside the bitmap. The caller must treat false
/// as a breach and must not write that slot into an entry.
pub fn claim(held: &mut [u64], cap: u32, slot: u32) -> bool {
    if slot >= cap {
        return false;
    }
    let bit = 1u64 << (slot % 64);
    match held.get_mut((slot / 64) as usize) {
        Some(w) if *w & bit == 0 => {
            *w |= bit;
            true
        }
        _ => false,
    }
}
/// Gives a slot back inside the bitmap, when the entry that held it is
/// rewritten or retired. Says nothing about when the slot may be reused.
pub fn unclaim(held: &mut [u64], slot: u32) {
    if let Some(w) = held.get_mut((slot / 64) as usize) {
        *w &= !(1u64 << (slot % 64));
    }
}

// ---- R7 contracts as functions: scrubbing wrong rows -----------------------

/// A row bit is justified by one thing only: the eight cells of that row were
/// all valid and all EMPTY when the page was written. True when `rows` claims
/// nothing beyond that.
pub fn rows_justified(rows: u8, valid: u64, hi: &[f32; PAGE_CELLS]) -> bool {
    rows & !empty_rows(valid, hi) == 0
}
/// The checked way to set a row mask: only bits that `valid` and `hi` of the
/// page justify, only on an entry that already names its page, and under the
/// rules of `set_rows` (row ABI, built non-empty entry, never all eight rows).
/// Returns whether the mask was written. On false the entry keeps its mask.
pub fn set_rows_checked(
    dir: &mut DirBuf,
    ci: usize,
    rows: u8,
    valid: u64,
    hi: &[f32; PAGE_CELLS],
) -> bool {
    if ci >= dir.cells() || !rows_justified(rows, valid, hi) || dir.get(ci).page == 0 {
        return false;
    }
    dir.set_rows(ci, rows)
}
/// Keeps only the justified bits of an entry's row mask, given the valid mask
/// and upper bounds of its page as written. Clears, never sets. Returns the
/// mask that remains. Zero and no write under the base ABI or out of range.
pub fn scrub_rows(dir: &mut DirBuf, ci: usize, valid: u64, hi: &[f32; PAGE_CELLS]) -> u8 {
    if dir.abi() != MAGIC_ROWS || ci >= dir.cells() {
        return 0;
    }
    let keep = dir.rows(ci) & empty_rows(valid, hi);
    let at = HEAD_WORDS + COARSE_WORDS * ci + 2;
    dir.words[at] = (dir.words[at] & PAGE_MASK) | (keep as u32) << ROWS_SHIFT;
    keep
}
/// Withdraws one row: a cell of it is no longer certain, so the shortcut for
/// the whole row is void. Returns whether the bit was set. Never sets a bit.
pub fn drop_row(dir: &mut DirBuf, ci: usize, row: u32) -> bool {
    if dir.abi() != MAGIC_ROWS || ci >= dir.cells() || row >= 8 {
        return false;
    }
    let at = HEAD_WORDS + COARSE_WORDS * ci + 2;
    let bit = 1u32 << (ROWS_SHIFT + row);
    let was = dir.words[at] & bit != 0;
    dir.words[at] &= !bit;
    was
}

// ---- R7 contracts as functions: retirement ---------------------------------

/// Retires one coarse entry of a PRIVATE directory: the entry becomes
/// `Coarse::UNKNOWN` with no page and no stamp, its row mask, near word and
/// aux entry are cleared, and the summary tile above it makes no claim until
/// a commit rebuilds it. Returns the slot the entry named, once; R13: None
/// when the page number lies above the header capacity. The pool is
/// not touched and nothing here decides when the slot may be reused.
pub fn retire_entry(dir: &mut DirBuf, ci: usize) -> Option<u32> {
    // R21 (N07-R9-05): a misshapen directory is not touched.
    if dir_shape(dir).is_err() || ci >= dir.cells() {
        return None;
    }
    let page = dir.get(ci).page;
    let cap = dir.words[H_PAGE_CAP];
    let cw = dir.words[H_CW];
    let (x, y) = (ci as u32 % cw, ci as u32 / cw);
    let cell = Rect {
        x0: x,
        y0: y,
        x1: x + 1,
        y1: y + 1,
    };
    // R13 order, whatever shape the entry had: the summary above it first,
    // then the entry in one write, then its columns. The slot comes last and
    // only when it is one: a page number above the capacity names no slot.
    write_super(dir, cell, true);
    dir.set(ci, Coarse::UNKNOWN);
    dir.set_near(ci, 0);
    dir.set_aux(ci, [0; AUX_WORDS]);
    if page != 0 && page <= cap {
        Some(page - 1)
    } else {
        None
    }
}
/// Whether any entry of a directory names the slot. The state of the entry is
/// not consulted: a named slot counts even on an entry that claims nothing.
pub fn names_slot(words: &[u32], slot: u32) -> bool {
    if words.len() < HEAD_WORDS || slot >= PAGE_MASK {
        return false;
    }
    let cells = (words[H_CW] as usize).saturating_mul(words[H_CH] as usize);
    let end = HEAD_WORDS
        .saturating_add(cells.saturating_mul(COARSE_WORDS))
        .min(words.len());
    words[HEAD_WORDS..end]
        .chunks_exact(COARSE_WORDS)
        .any(|e| e[2] & PAGE_MASK == slot + 1)
}
/// Half of the retirement rule: true when none of the listed directories
/// names the slot any more. The caller lists every directory that is live,
/// kept as previous, or still referenced by a frame in flight. The other
/// half, that the last GPU use of the last directory naming the slot has
/// completed, is the owner's completion watermark. Both must hold before a
/// slot returns to the free list or its stamp is cleared.
pub fn retirable(slot: u32, in_flight: &[&[u32]]) -> bool {
    !in_flight.iter().any(|w| names_slot(w, slot))
}

// ---- R8: optional 2x2 local page order, pure helpers -----------------------
//
// Which physical slot a page lands in is invisible to every reader: a coarse
// entry names its page explicitly. These helpers only compute an order, so
// that the pages of neighbouring coarse cells can sit in neighbouring slots.
// They allocate nothing, write no table and read no pool. Both ABIs, the
// coarse addressing (ci = cy * CW + cx) and the shader are untouched, and the
// commits of this module do not call them: row order stays the default.

/// Offset of a cluster member that gets no page.
pub const CLUSTER_NONE: u8 = 0xff;

/// Member number of a coarse cell inside its 2x2 cluster: 0 upper left,
/// 1 upper right, 2 lower left, 3 lower right. Clusters are anchored on even
/// coarse coordinates of the table itself, independent of strips and cameras.
pub fn cluster_index(cx: u32, cy: u32) -> u32 {
    ((cy & 1) << 1) | (cx & 1)
}

/// Coarse indices of the four members of the cluster that contains (cx, cy),
/// in member order. None for a member outside the grid: the odd last column
/// has members 0 and 2 only, the odd last row members 0 and 1 only.
pub fn cluster_members(cx: u32, cy: u32, cw: u32, ch: u32) -> [Option<u32>; 4] {
    let (x0, y0) = (cx & !1, cy & !1);
    let mut out = [None; 4];
    for i in 0..4u32 {
        let (x, y) = (x0 + (i & 1), y0 + (i >> 1));
        if x < cw && y < ch {
            out[i as usize] = y.checked_mul(cw).and_then(|row| row.checked_add(x));
        }
    }
    out
}

/// Coarse indices of the wanted members that exist, packed in member order
/// (upper left, upper right, lower left, lower right), and how many there
/// are. Missing corners and members without a `want` bit are skipped. The
/// k-th index of the list takes offset k of the cluster's run, the same
/// packing as `cluster_run` when `want` only names members that exist.
pub fn cluster_cis(cx: u32, cy: u32, cw: u32, ch: u32, want: u8) -> ([u32; 4], usize) {
    let members = cluster_members(cx, cy, cw, ch);
    let mut out = [0u32; 4];
    let mut n = 0usize;
    for i in 0..4usize {
        if (want >> i) & 1 != 0 {
            if let Some(ci) = members[i] {
                out[n] = ci;
                n += 1;
            }
        }
    }
    (out, n)
}

/// The run of consecutive slots one cluster asks for: how many, and the
/// position of each member in it (`CLUSTER_NONE` for a member without a page).
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct ClusterRun {
    pub count: u32,
    pub offset: [u8; 4],
}

/// Bit i of `want` set = member i wants a page. Members are packed in member
/// order with no hole, so a cluster with one page missing asks for three
/// slots, an edge cluster for one or two.
pub fn cluster_run(want: u8) -> ClusterRun {
    let mut run = ClusterRun {
        count: 0,
        offset: [CLUSTER_NONE; 4],
    };
    for i in 0..4usize {
        if (want >> i) & 1 != 0 {
            run.offset[i] = run.count as u8;
            run.count += 1;
        }
    }
    run
}

/// Slot of one member when the run starts at `first`. None when the member
/// has no page, the member number is out of range, the sum overflows or the
/// slot lies at or beyond the capacity. None means: this page was not placed.
pub fn cluster_slot(run: &ClusterRun, first: u32, cap: u32, member: u32) -> Option<u32> {
    let off = *run.offset.get(member as usize)?;
    if off == CLUSTER_NONE || u32::from(off) >= run.count {
        return None;
    }
    let slot = first.checked_add(u32::from(off))?;
    if slot >= cap {
        return None;
    }
    Some(slot)
}

/// First step back when no run of the whole cluster is free: the upper row
/// (members 0 and 1) and the lower row (members 2 and 3) as two requests, each
/// of which is the row run that already exists. After that, single slots in
/// member order. Scattered slots cost locality only, never correctness.
pub fn cluster_halves(want: u8) -> [u8; 2] {
    [want & 0b0011, want & 0b1100]
}

/// What to do with one cluster in one build.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Placement {
    /// Nothing of this cluster is written. Existing pages stay where they are.
    Keep,
    /// Each member of `want & rebuild` takes one single slot, in member
    /// order. The other members are neither moved nor rewritten.
    Single,
    /// The whole cluster is new: ask for this many consecutive slots.
    Run(u32),
}

/// `want`: members that need a page. `rebuild`: members this build writes.
/// A run is proposed only for a full build that writes every wanted member
/// and at least two of them. Rebuilding one page of a cluster is always
/// `Single`: its neighbours keep their slots.
pub fn cluster_placement(want: u8, rebuild: u8, full_build: bool) -> Placement {
    let want = want & 0x0f;
    let write = want & rebuild;
    if write == 0 {
        return Placement::Keep;
    }
    let n = write.count_ones();
    if full_build && write == want && n >= 2 {
        Placement::Run(n)
    } else {
        Placement::Single
    }
}

/// Width and height of a rectangle of coarse cells that can be walked in
/// cluster order: not empty and starting on even coarse coordinates, so that
/// no cluster is cut by its upper or left edge.
fn cluster_dims(pages: Rect) -> Option<(u64, u64)> {
    if pages.x1 <= pages.x0 || pages.y1 <= pages.y0 || (pages.x0 | pages.y0) & 1 != 0 {
        return None;
    }
    Some((u64::from(pages.x1 - pages.x0), u64::from(pages.y1 - pages.y0)))
}

/// The n-th coarse cell (cx, cy) of a rectangle of coarse cells in cluster
/// order: cluster rows first, clusters left to right, members in member
/// order. An odd last column or row yields clusters of two or one members.
/// None when n is out of range or the rectangle does not start on even
/// coordinates; the caller then keeps row order.
pub fn cluster_walk(pages: Rect, n: u32) -> Option<(u32, u32)> {
    let (w, h) = cluster_dims(pages)?;
    let n = u64::from(n);
    if n >= w * h {
        return None;
    }
    let pair_rows = h / 2;
    let rx: u64;
    let ry: u64;
    if n < 2 * w * pair_rows {
        let ky = n / (2 * w);
        let rem = n % (2 * w);
        let full = w / 2;
        if rem < 4 * full {
            let i = rem % 4;
            rx = 2 * (rem / 4) + (i & 1);
            ry = 2 * ky + (i >> 1);
        } else {
            // Odd last column: one member per row.
            rx = 2 * full;
            ry = 2 * ky + (rem - 4 * full);
        }
    } else {
        // Odd last row: a single row, left to right.
        rx = n - 2 * w * pair_rows;
        ry = 2 * pair_rows;
    }
    Some((pages.x0 + rx as u32, pages.y0 + ry as u32))
}

/// Inverse of `cluster_walk`: the position of (cx, cy) in cluster order.
pub fn cluster_rank(pages: Rect, cx: u32, cy: u32) -> Option<u32> {
    let (w, h) = cluster_dims(pages)?;
    if cx < pages.x0 || cy < pages.y0 || cx >= pages.x1 || cy >= pages.y1 {
        return None;
    }
    let (rx, ry) = (u64::from(cx - pages.x0), u64::from(cy - pages.y0));
    let (kx, ky) = (rx / 2, ry / 2);
    let rows_here: u64 = if 2 * ky + 1 < h { 2 } else { 1 };
    let cols_here: u64 = if 2 * kx + 1 < w { 2 } else { 1 };
    let rank = 2 * w * ky + 2 * rows_here * kx + (ry & 1) * cols_here + (rx & 1);
    u32::try_from(rank).ok()
}

/// Page numbers for a whole rectangle of coarse cells when one run of slots
/// starting at `first` is available. `wanted` and `out` are row major over
/// the rectangle. The k-th wanted cell in cluster order gets slot `first + k`;
/// `out` receives its page number (slot + 1), or 0 for a cell without a page.
/// Returns the number of pages. None, with `out` untouched, when the
/// rectangle cannot be walked, a length is wrong or the run would pass `cap`.
pub fn cluster_assign(pages: Rect, wanted: &[bool], first: u32, cap: u32, out: &mut [u32]) -> Option<u32> {
    let (w, h) = cluster_dims(pages)?;
    let total = w * h;
    if total > u64::from(u32::MAX) || wanted.len() as u64 != total || out.len() as u64 != total {
        return None;
    }
    let count = wanted.iter().filter(|x| **x).count() as u64;
    if cap >= 1 << 24 || u64::from(first) + count > u64::from(cap) {
        return None;
    }
    for o in out.iter_mut() {
        *o = 0;
    }
    let mut next = first;
    for n in 0..total as u32 {
        if let Some((cx, cy)) = cluster_walk(pages, n) {
            let i = (cy - pages.y0) as usize * w as usize + (cx - pages.x0) as usize;
            if wanted[i] {
                out[i] = next + 1;
                next += 1;
            }
        }
    }
    Some(count as u32)
}

// ---- R9: exact dirty-page shards, one shared iteration interface -----------
//
// Input everywhere: the global coarse indices of the dirty pages, strictly
// ascending (ci = cy * CW + cx), the list S6 hands out. Two views walk that
// list without allocating and without any dense bitmap: runs inside one
// coarse row, for rasterising and committing exactly the dirty pages, and
// 2x2 clusters, for deciding where rebuilt pages may sit. `invalidate_ids`
// withdraws, for exactly those pages, the coarse certificate, the page
// reference with its stamp, the row mask, near, aux and the summary tile.
// No ABI, format, addressing or shader change.

/// The list must be strictly ascending (so free of duplicates) and every
/// index must lie inside a legal coarse grid. `Fault::Grid` for the grid,
/// `Fault::Check` for the list. On an error the caller rebuilds everything.
pub fn dirty_check(ids: &[u32], cw: u32, ch: u32) -> Result<(), Fault> {
    if cw == 0 || ch == 0 || cw > COARSE_AXIS_MAX || ch > COARSE_AXIS_MAX {
        return Err(Fault::Grid);
    }
    let cells = cw * ch;
    let mut last: Option<u32> = None;
    for id in ids {
        if *id >= cells || last.is_some_and(|p| p >= *id) {
            return Err(Fault::Check);
        }
        last = Some(*id);
    }
    Ok(())
}

/// A maximal run of dirty pages inside one coarse row: cells [x0, x1) of row cy.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct PageRun {
    pub cy: u32,
    pub x0: u32,
    pub x1: u32,
}
impl PageRun {
    pub fn len(self) -> u32 {
        self.x1 - self.x0
    }
    /// The run as a rectangle of coarse cells, one row high.
    pub fn pages(self) -> Rect {
        Rect {
            x0: self.x0,
            y0: self.cy,
            x1: self.x1,
            y1: self.cy + 1,
        }
    }
    /// The run as a page-aligned rectangle of fine cells: eight rows high and
    /// exactly the dirty pages wide. Planes for it hold 64 * len cells, an
    /// all-caster minimum plane holds len values. Committing this rectangle
    /// writes these coarse entries and no neighbour.
    pub fn fine(self) -> Rect {
        Rect {
            x0: self.x0 << PAGE_SHIFT,
            y0: self.cy << PAGE_SHIFT,
            x1: self.x1 << PAGE_SHIFT,
            y1: (self.cy + 1) << PAGE_SHIFT,
        }
    }
    /// Coarse index of the first cell of the run.
    pub fn first_ci(self, cw: u32) -> u32 {
        self.cy * cw + self.x0
    }
}

/// Iterator over the runs of a checked dirty list. Borrows the list, holds
/// two integers, allocates nothing.
pub struct DirtyRuns<'a> {
    ids: &'a [u32],
    cw: u32,
    at: usize,
}
/// View one: maximal runs of consecutive dirty pages, never across a row end.
/// The same partition as S6 `exact_dirty_strips`, without the vector.
pub fn dirty_runs(ids: &[u32], cw: u32, ch: u32) -> Result<DirtyRuns<'_>, Fault> {
    dirty_check(ids, cw, ch)?;
    Ok(DirtyRuns { ids, cw, at: 0 })
}
impl<'a> Iterator for DirtyRuns<'a> {
    type Item = PageRun;
    fn next(&mut self) -> Option<PageRun> {
        let first = *self.ids.get(self.at)?;
        let (cy, x0) = (first / self.cw, first % self.cw);
        // Extend while the next index is the next cell of the same row.
        let mut n = 1u32;
        loop {
            let Some(next) = self.ids.get(self.at + n as usize) else {
                break;
            };
            if *next != first + n || x0 + n >= self.cw {
                break;
            }
            n += 1;
        }
        self.at += n as usize;
        Some(PageRun { cy, x0, x1: x0 + n })
    }
}

/// One 2x2 cluster that holds at least one dirty page. Member bits as in R8:
/// bit 0 upper left, 1 upper right, 2 lower left, 3 lower right.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct DirtyCluster {
    pub kx: u32,
    pub ky: u32,
    /// Members named by the dirty list.
    pub dirty: u8,
    /// Members inside the grid: fewer than four on an odd last row or column.
    pub exist: u8,
}
impl DirtyCluster {
    /// Coarse coordinates of the upper left member.
    pub fn anchor(self) -> (u32, u32) {
        (self.kx * 2, self.ky * 2)
    }
    /// All four members exist and all four are dirty.
    pub fn whole(self) -> bool {
        self.exist == 0x0f && self.dirty == 0x0f
    }
    /// Where the rebuilt pages of this cluster may go. `want`: members that
    /// need a page after the rebuild. `Run(n)` only when the cluster has all
    /// four members, every wanted member is rewritten now and there are at
    /// least two. An odd-edge cluster, or a cluster with a wanted member that
    /// is not dirty (its page must not move), is `Single`: one slot for each
    /// member of `want & dirty`. Nothing to write is `Keep`.
    pub fn placement(self, want: u8) -> Placement {
        let want = want & self.exist & 0x0f;
        if want & self.dirty == 0 {
            return Placement::Keep;
        }
        if self.exist != 0x0f {
            return Placement::Single;
        }
        // R21 (N07-R9-05): a dirty cluster belongs to a local rebuild, and a
        // local rebuild places page by page. Never `Run` here: co-location is
        // for a full build only, through `cluster_placement(.., true)`.
        cluster_placement(want, self.dirty, false)
    }
}

/// Iterator over the dirty clusters of a checked dirty list, cluster rows
/// first, cluster columns ascending. Borrows the list, holds a few integers,
/// allocates nothing: the two rows of a cluster row are located in the list
/// by two binary searches, then merged with two cursors.
pub struct DirtyClusters<'a> {
    ids: &'a [u32],
    cw: u32,
    ch: u32,
    i: usize,
    i_end: usize,
    j: usize,
    j_end: usize,
    ky: u32,
}
/// View two: every 2x2 cluster with a dirty member, for slot placement only.
/// Rasterise and commit by `dirty_runs`, which never touches a clean page.
pub fn dirty_clusters(ids: &[u32], cw: u32, ch: u32) -> Result<DirtyClusters<'_>, Fault> {
    dirty_check(ids, cw, ch)?;
    Ok(DirtyClusters {
        ids,
        cw,
        ch,
        i: 0,
        i_end: 0,
        j: 0,
        j_end: 0,
        ky: 0,
    })
}
impl<'a> Iterator for DirtyClusters<'a> {
    type Item = DirtyCluster;
    fn next(&mut self) -> Option<DirtyCluster> {
        let (ids, cw) = (self.ids, self.cw);
        if self.i >= self.i_end && self.j >= self.j_end {
            // Open the next cluster row: it starts where the last one ended.
            let start = self.j_end;
            let first = *ids.get(start)?;
            self.ky = first / cw / 2;
            let lower = (2 * u64::from(self.ky) + 1) * u64::from(cw);
            let after = lower + u64::from(cw);
            let rest = &ids[start..];
            let n_upper = rest.partition_point(|id| u64::from(*id) < lower);
            let n_both = rest.partition_point(|id| u64::from(*id) < after);
            self.i = start;
            self.i_end = start + n_upper;
            self.j = self.i_end;
            self.j_end = start + n_both;
        }
        let up = self.i < self.i_end;
        let down = self.j < self.j_end;
        let kx = if up && down {
            (ids[self.i] % cw / 2).min(ids[self.j] % cw / 2)
        } else if up {
            ids[self.i] % cw / 2
        } else if down {
            ids[self.j] % cw / 2
        } else {
            return None;
        };
        let mut dirty = 0u8;
        while self.i < self.i_end && ids[self.i] % cw / 2 == kx {
            dirty |= 1 << (ids[self.i] % cw & 1);
            self.i += 1;
        }
        while self.j < self.j_end && ids[self.j] % cw / 2 == kx {
            dirty |= 4 << (ids[self.j] % cw & 1);
            self.j += 1;
        }
        let right = 2 * kx + 1 < cw;
        let below = 2 * self.ky + 1 < self.ch;
        let exist = 1 | (right as u8) << 1 | (below as u8) << 2 | ((right && below) as u8) << 3;
        Some(DirtyCluster {
            kx,
            ky: self.ky,
            dirty,
            exist,
        })
    }
}

/// Exact invalidation by the same list, on a PRIVATE directory. For each
/// listed page and for no other: the coarse certificate (the entry becomes
/// `Coarse::UNKNOWN`), the page reference and its stamp (the slot goes to
/// `retired`, once), the row mask, the near word, the aux entry, and the 4x4
/// summary tile above it (cleared as a whole; its clean neighbours keep their
/// own entries and get their tile back when a commit rebuilds it).
/// Returns the number of slots added to `retired`. Nothing is written when
/// the list fails `dirty_check`. Order of a local rebuild: this first, then
/// rasterise and commit run by run, then `seal_header` and `check`.
pub fn invalidate_ids(dir: &mut DirBuf, ids: &[u32], retired: &mut Vec<u32>) -> Result<u32, Fault> {
    // R21 (N07-R9-05): shape first, `Fault::Grid`, nothing read or written.
    dir_shape(dir)?;
    let [cw, ch] = dir.coarse_grid();
    dirty_check(ids, cw, ch)?;
    // R27 (J07-R16-03): count, size once, then withdraw.
    reserve_for_ids(dir, ids, retired)?;
    Ok(retire_sorted(dir, ids, retired))
}
/// R27 (J07-R16-03): how many slots a withdrawal of this page rectangle will
/// hand out: entries whose page number is not zero and inside the capacity.
/// `p` lies inside the table. Read-only.
fn rect_slots(dir: &DirBuf, p: Rect) -> usize {
    let (cw, cap) = (dir.words[H_CW], dir.words[H_PAGE_CAP]);
    let mut n = 0usize;
    for y in p.y0..p.y1 {
        for x in p.x0..p.x1 {
            let page = dir.get((y * cw + x) as usize).page;
            if page != 0 && page <= cap {
                n += 1;
            }
        }
    }
    n
}
/// R27 (J07-R16-03): sizes `retired` once for the slots a validated id list
/// will hand out, so no push in the withdrawal can make it grow.
/// `Fault::Size` when it cannot be sized; nothing has been changed then.
fn reserve_for_ids(dir: &DirBuf, ids: &[u32], retired: &mut Vec<u32>) -> Result<(), Fault> {
    let cap = dir.words[H_PAGE_CAP];
    let n = ids
        .iter()
        .filter(|id| {
            let page = dir.get(**id as usize).page;
            page != 0 && page <= cap
        })
        .count();
    retired.try_reserve_exact(n).map_err(|_| Fault::Size)
}
/// R13: the loop behind `invalidate_ids` and `invalidate_cursor`. `ids` must
/// already be a validated list for this directory's grid (ascending, in
/// range). Same order as `retire_entry` for every entry; a summary tile is
/// cleared once per stretch of ids below it instead of once per id. Returns
/// the number of slots reported.
fn retire_sorted(dir: &mut DirBuf, ids: &[u32], retired: &mut Vec<u32>) -> u32 {
    let cw = dir.words[H_CW];
    let cap = dir.words[H_PAGE_CAP];
    let mut last_tile = None;
    let mut slots = 0u32;
    for id in ids {
        let ci = *id as usize;
        let (x, y) = (*id % cw, *id / cw);
        let tile = (x >> SUPER_SHIFT, y >> SUPER_SHIFT);
        if last_tile != Some(tile) {
            let cell = Rect {
                x0: x,
                y0: y,
                x1: x + 1,
                y1: y + 1,
            };
            write_super(dir, cell, true);
            last_tile = Some(tile);
        }
        let page = dir.get(ci).page;
        dir.set(ci, Coarse::UNKNOWN);
        dir.set_near(ci, 0);
        dir.set_aux(ci, [0; AUX_WORDS]);
        if page != 0 && page <= cap {
            retired.push(page - 1);
            slots += 1;
        }
    }
    slots
}

// ---- R10: an ordered cursor over the exact dirty region --------------------
//
// The cursor borrows the same ascending list of dirty coarse indices. It is
// handed out only after the whole list has been validated, it lets the caller
// consume the dirty pages strictly in order, piece by piece, and `finish`
// succeeds only when every dirty page was consumed exactly once. A page that
// is not in the list can never be consumed, so over-coverage is impossible
// and under-coverage is an error. No ABI, format, addressing or shader change.

/// Ordered cursor over a validated dirty list. Borrows the list and holds
/// three integers. Several cursors may borrow the same list at once.
pub struct DirtyCursor<'a> {
    ids: &'a [u32],
    cw: u32,
    ch: u32,
    at: usize,
}
impl<'a> DirtyCursor<'a> {
    /// Validation first: a legal grid, strictly ascending indices (so no
    /// duplicate), every index inside the grid. Only then a cursor exists.
    /// An empty list is legal and is already complete.
    pub fn new(ids: &'a [u32], cw: u32, ch: u32) -> Result<DirtyCursor<'a>, Fault> {
        dirty_check(ids, cw, ch)?;
        Ok(DirtyCursor { ids, cw, ch, at: 0 })
    }
    /// The same, with the grid taken from the directory the pages belong to.
    pub fn for_dir(ids: &'a [u32], dir: &DirBuf) -> Result<DirtyCursor<'a>, Fault> {
        let [cw, ch] = dir.coarse_grid();
        DirtyCursor::new(ids, cw, ch)
    }
    /// A fresh cursor over the same borrowed list, at the start. The list was
    /// validated when this cursor was made and cannot have changed since.
    pub fn restart(&self) -> DirtyCursor<'a> {
        DirtyCursor {
            ids: self.ids,
            cw: self.cw,
            ch: self.ch,
            at: 0,
        }
    }
    pub fn ids(&self) -> &'a [u32] {
        self.ids
    }
    pub fn grid(&self) -> [u32; 2] {
        [self.cw, self.ch]
    }
    /// Number of dirty pages.
    pub fn total(&self) -> usize {
        self.ids.len()
    }
    pub fn consumed(&self) -> usize {
        self.at
    }
    pub fn is_done(&self) -> bool {
        self.at == self.ids.len()
    }
    /// The next run: the longest stretch of consecutive dirty pages of one
    /// coarse row that starts at the cursor. The same partition as
    /// `dirty_runs` when runs are taken whole. Consumes nothing.
    pub fn peek(&self) -> Option<PageRun> {
        let first = *self.ids.get(self.at)?;
        let (cy, x0) = (first / self.cw, first % self.cw);
        let mut n = 1u32;
        loop {
            let Some(next) = self.ids.get(self.at + n as usize) else {
                break;
            };
            if *next != first + n || x0 + n >= self.cw {
                break;
            }
            n += 1;
        }
        Some(PageRun { cy, x0, x1: x0 + n })
    }
    /// Checks a rectangle of fine cells as the next piece without consuming
    /// it. A piece is page aligned, not empty, inside the table, exactly one
    /// coarse row high, starts exactly at the cursor and ends no later than
    /// the next run: a prefix of that run, or all of it.
    /// `Fault::Grid`: misaligned, empty or outside the table.
    /// `Fault::Check`: not the next piece (skipped, reordered, overlapping
    /// something consumed, reaching a clean page, spanning rows) or nothing left.
    pub fn expect(&self, rect: Rect) -> Result<PageRun, Fault> {
        if rect.x1 <= rect.x0 || rect.y1 <= rect.y0 || !rect.aligned() {
            return Err(Fault::Grid);
        }
        let p = rect.pages();
        if p.x1 > self.cw || p.y1 > self.ch {
            return Err(Fault::Grid);
        }
        let Some(run) = self.peek() else {
            return Err(Fault::Check);
        };
        if p.y1 - p.y0 != 1 || p.y0 != run.cy || p.x0 != run.x0 || p.x1 > run.x1 {
            return Err(Fault::Check);
        }
        Ok(PageRun {
            cy: run.cy,
            x0: p.x0,
            x1: p.x1,
        })
    }
    /// Consumes exactly this piece, which must still be a legal prefix of the
    /// next run. On an error the cursor does not move.
    pub fn advance(&mut self, piece: PageRun) -> Result<(), Fault> {
        let Some(run) = self.peek() else {
            return Err(Fault::Check);
        };
        if piece.cy != run.cy || piece.x0 != run.x0 || piece.x1 <= piece.x0 || piece.x1 > run.x1 {
            return Err(Fault::Check);
        }
        self.at += (piece.x1 - piece.x0) as usize;
        Ok(())
    }
    /// `expect` and `advance` in one step.
    pub fn take(&mut self, rect: Rect) -> Result<PageRun, Fault> {
        let piece = self.expect(rect)?;
        self.advance(piece)?;
        Ok(piece)
    }
    /// The end of a local rebuild. Ok(total) only when every dirty page was
    /// consumed, each exactly once. Anything less is `Fault::Check`: the
    /// candidate must not be sealed or published.
    pub fn finish(self) -> Result<usize, Fault> {
        if self.at == self.ids.len() {
            Ok(self.at)
        } else {
            Err(Fault::Check)
        }
    }
    /// R11: whether the list is empty. A fact about the list, not a permission:
    /// whether an empty list is allowed is decided by the ticket, see
    /// `finish_exact`.
    pub fn is_empty(&self) -> bool {
        self.ids.is_empty()
    }
    /// R11: `finish` plus the zero-piece defence. Ok(total) only when every
    /// dirty page was consumed exactly once AND the number of pages equals
    /// `authorized`, the page count the S6 ticket authorised for this local
    /// rebuild. An empty list therefore passes only when the ticket explicitly
    /// authorised zero pages; a list that is shorter or longer than the
    /// authorisation is `Fault::Check` even when it was covered exactly.
    pub fn finish_exact(self, authorized: usize) -> Result<usize, Fault> {
        if self.at == self.ids.len() && self.ids.len() == authorized {
            Ok(self.at)
        } else {
            Err(Fault::Check)
        }
    }
}

/// The one invalidation of a local rebuild, through the cursor: exactly
/// `invalidate_ids` over the cursor's list, and only while nothing has been
/// consumed and the cursor's grid is the directory's. For each dirty page and
/// no other: coarse certificate, page reference and stamp (slot into
/// `retired`, once), row mask, near and aux columns, and the summary tile.
/// Use this or S6 `prepare_local`, never both for one candidate.
pub fn invalidate_cursor(
    dir: &mut DirBuf,
    cursor: &DirtyCursor<'_>,
    retired: &mut Vec<u32>,
) -> Result<u32, Fault> {
    // R21 (N07-R9-05): shape first, `Fault::Grid`, nothing read or written.
    dir_shape(dir)?;
    if cursor.grid() != dir.coarse_grid() {
        return Err(Fault::Grid);
    }
    if cursor.consumed() != 0 {
        return Err(Fault::Check);
    }
    // R13: the list was validated when the cursor was made, for this very
    // grid, and cannot have changed while borrowed. No second validation.
    // R27 (J07-R16-03): count, size once, then withdraw.
    reserve_for_ids(dir, cursor.ids(), retired)?;
    Ok(retire_sorted(dir, cursor.ids(), retired))
}

/// Shared gate of the exact commits: the rectangle is the next piece of the
/// cursor, the grids agree, and every entry of the piece has been invalidated
/// (unknown, no page). Nothing is consumed or written here.
fn exact_piece(cursor: &DirtyCursor<'_>, rect: Rect, dir: &DirBuf) -> Result<PageRun, Fault> {
    if cursor.grid() != dir.coarse_grid() {
        return Err(Fault::Grid);
    }
    let piece = cursor.expect(rect)?;
    let cw = cursor.grid()[0];
    for x in piece.x0..piece.x1 {
        let e = dir.get((piece.cy * cw + x) as usize);
        if e.seal & 3 != 0 || e.page != 0 {
            return Err(Fault::Check);
        }
    }
    Ok(piece)
}

/// Whole-pool commit of the next piece of a local rebuild. The piece is
/// consumed only when the commit succeeded. On an error the cursor has not
/// moved, but the private directory may be partly written: discard it.
pub fn commit_exact(
    cursor: &mut DirtyCursor<'_>,
    ticket: Ticket,
    rect: Rect,
    hi: &[f32],
    lo: &[f32],
    all_min: Option<&[f32]>,
    dir: &mut DirBuf,
    pool: &mut PoolBuf,
    policy: &Policy,
    dirty: &mut Dirty,
) -> Result<PageRun, Fault> {
    let piece = exact_piece(cursor, rect, dir)?;
    commit_strip_with_min(ticket, rect, hi, lo, all_min, dir, pool, policy, dirty)?;
    cursor.advance(piece)?;
    Ok(piece)
}

/// Direct commit of the next piece of a local rebuild, through the page-write
/// callback. Same gate and same consumption rule as `commit_exact`. The
/// candidate's `dirty.pages` and `dirty.retired` stay empty.
pub fn commit_exact_with(
    cursor: &mut DirtyCursor<'_>,
    ticket: Ticket,
    rect: Rect,
    hi: &[f32],
    lo: &[f32],
    all_min: Option<&[f32]>,
    dir: &mut DirBuf,
    write: &mut PageWrite<'_>,
    policy: &Policy,
    dirty: &mut Dirty,
) -> Result<PageRun, Fault> {
    let piece = exact_piece(cursor, rect, dir)?;
    commit_strip_with(ticket, rect, hi, lo, all_min, dir, write, policy, dirty)?;
    cursor.advance(piece)?;
    Ok(piece)
}

// ---- R11 (A): no certificate through a dangling page reference -------------
//
// "Dangling": the page word of a coarse entry names a slot that does not
// exist, is not this entry's, or carries another stamp. Readers already fall
// back per cell in that case. These functions let a builder remove the
// reference before publishing instead of relying on the reader, and let it
// refuse or withdraw a candidate. All of them work on a PRIVATE directory (or
// read-only on words) and never read a GPU buffer.

/// The page of an entry is gone while the entry's content is still current
/// (a page write was given up, the pool was shortened, the slot is missing).
/// A whole Upper or Cover entry keeps `hi`, `lo` and its state: they were
/// reduced from all 64 cells when the entry was built and do not depend on
/// the page being present. A partial entry claims nothing without its page
/// and becomes `Coarse::UNKNOWN`. In both cases page number and stamp are
/// cleared together, and so are the row mask, the aux entry and, to stay
/// conservative, the near word. Returns the slot the entry named, once.
/// NOT for content that went stale (an edit, a new sun): that is
/// `invalidate*` / `retire_entry`. The pool is not touched and nothing here
/// decides when the slot may be reused.
pub fn detach_page(dir: &mut DirBuf, ci: usize) -> Option<u32> {
    // R21 (N07-R9-05): a misshapen directory is not touched.
    if dir_shape(dir).is_err() || ci >= dir.cells() {
        return None;
    }
    let e = dir.get(ci);
    if e.page == 0 {
        return None;
    }
    let cw = dir.words[H_CW];
    let (x, y) = (ci as u32 % cw, ci as u32 / cw);
    let cell = Rect {
        x0: x,
        y0: y,
        x1: x + 1,
        y1: y + 1,
    };
    let keep = e.seal & 3 >= 2 && !e.partial();
    if keep {
        // `set` also clears the row mask in the high byte of the page word.
        dir.set(
            ci,
            Coarse {
                hi: e.hi,
                lo: e.lo,
                page: 0,
                seal: e.seal & 3,
            },
        );
    } else {
        dir.set(ci, Coarse::UNKNOWN);
    }
    dir.set_near(ci, 0);
    dir.set_aux(ci, [0; AUX_WORDS]);
    write_super(dir, cell, !keep);
    Some(e.page - 1)
}
/// The pool that will really be bound is shorter than the logical capacity.
/// Every reference to a slot at or beyond `new_cap` is detached with
/// `detach_page`, the slots are appended to `detached` in coarse order, and
/// the header capacity becomes `new_cap`. Returns how many were detached.
/// `Fault::Pool` when `new_cap` is larger than the current capacity (growing
/// is not done here), `Fault::Size` when `detached` cannot grow; in both
/// cases nothing was changed. `new_cap == 0` is legal and leaves a directory
/// without any page reference. The header check is NOT rewritten: call
/// `seal_header` and then `check` before the directory goes anywhere.
pub fn truncate_pages(
    dir: &mut DirBuf,
    new_cap: u32,
    detached: &mut Vec<u32>,
) -> Result<u32, Fault> {
    // R21 (N07-R9-05): shape first, `Fault::Grid`, nothing read or written.
    dir_shape(dir)?;
    if new_cap > dir.words[H_PAGE_CAP] {
        return Err(Fault::Pool);
    }
    let cells = dir.cells();
    let beyond = (0..cells).filter(|ci| dir.get(*ci).page > new_cap).count();
    // R13: the count is checked before anything changes.
    let count = u32::try_from(beyond).map_err(|_| Fault::Size)?;
    detached.try_reserve(beyond).map_err(|_| Fault::Size)?;
    for ci in 0..cells {
        if dir.get(ci).page > new_cap {
            if let Some(slot) = detach_page(dir, ci) {
                detached.push(slot);
            }
        }
    }
    dir.words[H_PAGE_CAP] = new_cap;
    Ok(count)
}
/// Whole-pool mode only, where a CPU mirror of the pool exists: every page a
/// coarse entry names is present in `pool`, carries the stamp of the entry's
/// seal (never zero), is owned by that entry and has at least one valid
/// cell; under the row ABI the entry's row mask claims nothing the page does
/// not justify. `validate_abi` checks the pool's length only, this checks its
/// content. `Fault::Size` for a truncated table, `Fault::Magic` for an
/// unknown ABI, `Fault::Pool` for a missing, foreign or restamped page,
/// `Fault::Check` for an unjustified row bit. Direct mode has no mirror and
/// must not read the GPU buffer: there the same guarantee is the ledger's.
pub fn pages_intact(words: &[u32], pool: &[u32]) -> Result<(), Fault> {
    if words.len() < HEAD_WORDS {
        return Err(Fault::Size);
    }
    let abi = words[H_MAGIC];
    if !abi_known(abi) {
        return Err(Fault::Magic);
    }
    let cells = (words[H_CW] as usize)
        .checked_mul(words[H_CH] as usize)
        .ok_or(Fault::Size)?;
    let end = cells
        .checked_mul(COARSE_WORDS)
        .and_then(|n| n.checked_add(HEAD_WORDS))
        .ok_or(Fault::Size)?;
    if end > words.len() {
        return Err(Fault::Size);
    }
    let cap = words[H_PAGE_CAP];
    for (ci, e) in words[HEAD_WORDS..end]
        .chunks_exact(COARSE_WORDS)
        .enumerate()
    {
        let (page, code, rows) = (e[2] & PAGE_MASK, e[3] >> 2, (e[2] >> ROWS_SHIFT) as u8);
        if page == 0 {
            // A row mask stands only beside a page (S4 / S6 writer rule).
            if rows != 0 {
                return Err(Fault::Check);
            }
            continue;
        }
        if page > cap || code == 0 {
            return Err(Fault::Pool);
        }
        let at = (page - 1) as usize * PAGE_WORDS;
        let Some(p) = pool.get(at..at + PAGE_WORDS) else {
            return Err(Fault::Pool);
        };
        let valid = p[P_VALID] as u64 | (p[P_VALID + 1] as u64) << 32;
        if p[P_CODE] != code || p[P_OWNER] as usize != ci || valid == 0 {
            return Err(Fault::Pool);
        }
        // R13: the entry and the valid mask of its page must agree. A whole
        // entry bounds all 64 cells, so every one of them must be valid.
        let entry = Coarse {
            hi: fl(e[0]),
            lo: fl(e[1]),
            page,
            seal: e[3],
        };
        if !page_agrees(entry, valid) {
            return Err(Fault::Check);
        }
        if rows != 0 {
            if abi != MAGIC_ROWS {
                return Err(Fault::Check);
            }
            let mut hi = [0f32; PAGE_CELLS];
            for k in 0..PAGE_CELLS {
                hi[k] = f32::from_bits(p[P_CELLS + 2 * k]);
            }
            if !rows_justified(rows, valid, &hi) {
                return Err(Fault::Check);
            }
        }
    }
    Ok(())
}
/// Tombstone for a candidate that must never be published (cancelled, seal
/// refused, private pages that could not be cleared). Magic, snapshot and
/// epoch become zero and the header is sealed again, so `validate*` answers
/// `Fault::Magic`, `frame_fits*` false, `query*` -1, every commit
/// `Fault::Snapshot`, and a `fork` of it is refused the same way. Not
/// reversible: build a new directory. Page references are deliberately left
/// in place, `claimed` and `names_slot` still see which private slots the
/// candidate holds, so the owner can clear and return them. Works on the
/// caller's private copy only; a generation already bound is not affected.
pub fn revoke(dir: &mut DirBuf) {
    if dir.words.len() < HEAD_WORDS {
        return;
    }
    dir.words[H_MAGIC] = 0;
    dir.words[H_SNAPSHOT] = 0;
    dir.words[H_EPOCH] = 0;
    dir.seal_header();
}
/// Whether these words are a revoked directory: a header whose magic is zero.
pub fn revoked(words: &[u32]) -> bool {
    words.len() >= HEAD_WORDS && words[H_MAGIC] == 0
}

// ---- R11 (B): row-compact pages, an experiment nothing here calls ----------
//
// A page that stores only the rows that are not certainly empty, located by a
// population count. It pairs with the row ABI: stored = !row mask. These are
// pure functions on words. No directory, no pool, no commit, no query and no
// shader uses them; the 132-word page, its addressing and the packaged path
// are exactly as before. Variable-length slots, a word offset in the coarse
// entry and a new ABI id would be needed to switch this on, none of which
// exists here.
//
// Compact page = [stamp, owner, valid low, valid high] then ROW_WORDS words
// per stored row, rows in ascending order.

/// One row of a page: eight cells, hi and lo each.
pub const ROW_WORDS: usize = 2 * PAGE_SIDE as usize;

/// Rows a compact page must store: every row that `empty_rows` does not prove
/// empty. `empty_rows` looks at `hi` only; `compact_pack` checks `lo` too and
/// refuses rather than lose a value.
pub fn stored_rows(valid: u64, hi: &[f32; PAGE_CELLS]) -> u8 {
    !empty_rows(valid, hi)
}
/// Words of a compact page with these stored rows: 4 to 132.
pub fn compact_len(stored: u8) -> usize {
    PAGE_HEAD_WORDS + ROW_WORDS * stored.count_ones() as usize
}
/// Word offset of a row inside a compact page. None for a row that is not
/// stored (certainly empty, read nothing) and for `row >= 8`.
pub fn compact_row(stored: u8, row: u32) -> Option<usize> {
    if row >= 8 || (stored >> row) & 1 == 0 {
        return None;
    }
    let below = stored & ((1u8 << row) - 1);
    Some(PAGE_HEAD_WORDS + ROW_WORDS * below.count_ones() as usize)
}
/// Word offset of the `hi` of cell k = (fy & 7) * 8 + (fx & 7); `lo` is the
/// next word. None when the row is not stored or `k >= 64`.
pub fn compact_cell(stored: u8, k: usize) -> Option<usize> {
    if k >= PAGE_CELLS {
        return None;
    }
    Some(compact_row(stored, (k >> 3) as u32)? + 2 * (k & 7))
}
/// Packs a full 132-word page into `out`. Every row that is not stored must
/// be all valid and hold the EMPTY pair in all eight cells, both words, so
/// nothing is lost; otherwise None and `out` is untouched. None as well when
/// `out` is shorter than `compact_len(stored)`. Writes stamp last, like every
/// page write. Returns the number of words written.
pub fn compact_pack(stored: u8, page: &[u32; PAGE_WORDS], out: &mut [u32]) -> Option<usize> {
    let n = compact_len(stored);
    if out.len() < n {
        return None;
    }
    let valid = page[P_VALID] as u64 | (page[P_VALID + 1] as u64) << 32;
    let empty = EMPTY[0].to_bits();
    for r in 0..8usize {
        if (stored >> r) & 1 == 0 {
            let row = &page[P_CELLS + ROW_WORDS * r..][..ROW_WORDS];
            if (valid >> (8 * r)) & 0xff != 0xff || row.iter().any(|w| *w != empty) {
                return None;
            }
        }
    }
    out[P_CODE] = 0;
    let mut at = PAGE_HEAD_WORDS;
    for r in 0..8usize {
        if (stored >> r) & 1 != 0 {
            out[at..at + ROW_WORDS].copy_from_slice(&page[P_CELLS + ROW_WORDS * r..][..ROW_WORDS]);
            at += ROW_WORDS;
        }
    }
    out[P_VALID] = page[P_VALID];
    out[P_VALID + 1] = page[P_VALID + 1];
    out[P_OWNER] = page[P_OWNER];
    out[P_CODE] = page[P_CODE];
    Some(n)
}
/// The full 132-word page a compact page stands for: stored rows copied,
/// the others filled with the EMPTY pair. None when `src` is shorter than
/// `compact_len(stored)` or the valid mask says a row that is not stored was
/// not entirely valid (such a row can never have been dropped).
pub fn compact_unpack(stored: u8, src: &[u32]) -> Option<[u32; PAGE_WORDS]> {
    let n = compact_len(stored);
    if src.len() < n {
        return None;
    }
    let valid = src[P_VALID] as u64 | (src[P_VALID + 1] as u64) << 32;
    let empty = EMPTY[0].to_bits();
    let mut page = [0u32; PAGE_WORDS];
    page[..PAGE_HEAD_WORDS].copy_from_slice(&src[..PAGE_HEAD_WORDS]);
    let mut at = PAGE_HEAD_WORDS;
    for r in 0..8usize {
        let dst = &mut page[P_CELLS + ROW_WORDS * r..][..ROW_WORDS];
        if (stored >> r) & 1 != 0 {
            dst.copy_from_slice(&src[at..at + ROW_WORDS]);
            at += ROW_WORDS;
        } else {
            if (valid >> (8 * r)) & 0xff != 0xff {
                return None;
            }
            dst.fill(empty);
        }
    }
    Some(page)
}

// ---- R12: slot bound, bad cells, withdrawal check, logical bytes -----------
//
// Rules that P2 and S3 each carried privately, stated once. Nothing above
// calls these and no existing function was changed to use them. Read-only on
// words except `withdraw_rect`, which works on a PRIVATE directory.

/// The largest legal `page_cap`. A slot number is always below the capacity.
pub const SLOT_LIMIT: u32 = (1 << 24) - 1;

/// The exclusive upper bound of the slot numbers this directory may name in a
/// pool of `pool_words` bound words: the header capacity, when it is legal and
/// the pool is long enough to hold it. `Ok(0)` is a legal answer: no pages,
/// every slot number is out of range and the coarse table works alone.
/// Nothing is taken modulo the page size; the pool may be longer.
/// `Fault::Size` for a truncated header, `Fault::Pool` otherwise.
pub fn slot_bound(words: &[u32], pool_words: usize) -> Result<u32, Fault> {
    if words.len() < HEAD_WORDS {
        return Err(Fault::Size);
    }
    let cap = words[H_PAGE_CAP];
    if cap > SLOT_LIMIT {
        return Err(Fault::Pool);
    }
    match (cap as usize).checked_mul(PAGE_WORDS) {
        Some(need) if need <= pool_words => Ok(cap),
        _ => Err(Fault::Pool),
    }
}
/// Whether a slot is below `slot_bound`. False on any fault.
pub fn slot_ok(words: &[u32], pool_words: usize, slot: u32) -> bool {
    matches!(slot_bound(words, pool_words), Ok(cap) if slot < cap)
}
/// Appends, in coarse order, the slot of every entry that names a page (low
/// 24 bits of the page word; the state is not consulted, like `names_slot`).
/// A page number above the header capacity is `Fault::Pool`, not skipped.
/// `Fault::Size` for a truncated table or when `out` cannot grow. On any
/// error `out` is unchanged. Returns how many were appended. Duplicates are
/// not looked for here, that is `claimed`.
pub fn named_slots(words: &[u32], out: &mut Vec<u32>) -> Result<u32, Fault> {
    if words.len() < HEAD_WORDS {
        return Err(Fault::Size);
    }
    let cap = words[H_PAGE_CAP];
    if cap > SLOT_LIMIT {
        return Err(Fault::Pool);
    }
    let cells = (words[H_CW] as usize)
        .checked_mul(words[H_CH] as usize)
        .ok_or(Fault::Size)?;
    let end = cells
        .checked_mul(COARSE_WORDS)
        .and_then(|n| n.checked_add(HEAD_WORDS))
        .ok_or(Fault::Size)?;
    if end > words.len() {
        return Err(Fault::Size);
    }
    let table = &words[HEAD_WORDS..end];
    let mut n = 0usize;
    for e in table.chunks_exact(COARSE_WORDS) {
        let page = e[2] & PAGE_MASK;
        if page > cap {
            return Err(Fault::Pool);
        }
        if page != 0 {
            n += 1;
        }
    }
    // R13: the count is checked before anything is appended.
    let count = u32::try_from(n).map_err(|_| Fault::Size)?;
    out.try_reserve(n).map_err(|_| Fault::Size)?;
    for e in table.chunks_exact(COARSE_WORDS) {
        let page = e[2] & PAGE_MASK;
        if page != 0 {
            out.push(page - 1);
        }
    }
    Ok(count)
}

/// The per-cell rule of every commit in this file, for writers that build a
/// page themselves. A good cell is EMPTY or a depth above, and EMPTY or a
/// depth not above it below, and never a (0, 0) pair. With `lower` false the
/// lower value is ignored, not trusted. NaN, an infinity, a value outside the
/// depth domain, `lo > hi` and zero fill are all bad.
pub fn cell_good(hi: f32, lo: f32, lower: bool) -> bool {
    let l = if lower { lo } else { EMPTY[1] };
    (hi == EMPTY[0] || depth(hi))
        && (l == EMPTY[1] || (depth(l) && l <= hi))
        && !zero_pair(hi, l)
}
/// The 64 cells of one page as they must be written, and their valid mask.
/// A good cell keeps its values (the lower one is EMPTY when `lower` is
/// false) and gets its valid bit. A bad cell gets NO valid bit and the
/// UNKNOWN pair, so every reader returns to the original query for it: it is
/// never lit, never dark and never the value an older page held. Write the
/// whole returned page; patching only the good cells into an old page would
/// keep stale values. Zero means no cell is good: write no page.
pub fn page_cells(
    hi: &[f32; PAGE_CELLS],
    lo: &[f32; PAGE_CELLS],
    lower: bool,
    ph: &mut [f32; PAGE_CELLS],
    pl: &mut [f32; PAGE_CELLS],
) -> u64 {
    let mut valid = 0u64;
    for k in 0..PAGE_CELLS {
        if cell_good(hi[k], lo[k], lower) {
            valid |= 1u64 << k;
            ph[k] = hi[k];
            pl[k] = if lower { lo[k] } else { EMPTY[1] };
        } else {
            ph[k] = UNKNOWN[0];
            pl[k] = UNKNOWN[1];
        }
    }
    valid
}

/// Whether the certificate of one entry was withdrawn completely: its four
/// raw words are exactly the UNKNOWN pair, no page and no seal (the raw page
/// word, so a row mask that `get` would hide counts), and its near word and
/// aux entry are zero where those columns exist. False out of range.
pub fn withdrawn(dir: &DirBuf, ci: usize) -> bool {
    if ci >= dir.cells() {
        return false;
    }
    let at = HEAD_WORDS + COARSE_WORDS * ci;
    let Some(e) = dir.words.get(at..at + COARSE_WORDS) else {
        return false;
    };
    if e != &[INF_BITS, NEG_INF_BITS, 0, 0][..] {
        return false;
    }
    let near = dir.words[H_NEAR_BASE] as usize;
    if near != 0 && dir.words.get(near + ci) != Some(&0) {
        return false;
    }
    let aux = dir.words[H_AUX_BASE] as usize;
    if aux != 0 {
        match dir.words.get(aux + AUX_WORDS * ci..aux + AUX_WORDS * (ci + 1)) {
            Some(a) if a.iter().all(|x| *x == 0) => {}
            _ => return false,
        }
    }
    true
}
/// Whether a whole run was withdrawn: every entry is `withdrawn`, and every
/// summary tile above the run is silent or exactly the canonical reduction of
/// the table as it stands (which claims nothing for a withdrawn entry; a tile
/// an earlier piece of the same rebuild refreshed is therefore accepted).
/// False for an empty run or one that leaves the table.
pub fn withdrawn_run(dir: &DirBuf, run: PageRun) -> bool {
    let [cw, ch] = dir.coarse_grid();
    if run.x1 <= run.x0 || run.x1 > cw || run.cy >= ch {
        return false;
    }
    // R13: the header is read once and each table is scanned as one
    // contiguous slice, instead of `withdrawn` per cell. Same answer.
    let first = run.cy as usize * cw as usize + run.x0 as usize;
    let n = (run.x1 - run.x0) as usize;
    let at = HEAD_WORDS + COARSE_WORDS * first;
    let Some(records) = dir.words.get(at..at + COARSE_WORDS * n) else {
        return false;
    };
    let unknown = [INF_BITS, NEG_INF_BITS, 0, 0];
    if records.chunks_exact(COARSE_WORDS).any(|e| e != &unknown[..]) {
        return false;
    }
    let zero = |a: usize, len: usize| {
        matches!(dir.words.get(a..a + len), Some(s) if s.iter().all(|x| *x == 0))
    };
    let near = dir.words[H_NEAR_BASE] as usize;
    if near != 0 && !zero(near + first, n) {
        return false;
    }
    let aux = dir.words[H_AUX_BASE] as usize;
    if aux != 0 && !zero(aux + AUX_WORDS * first, AUX_WORDS * n) {
        return false;
    }
    let base = dir.words[H_SUPER_BASE] as usize;
    if base == 0 {
        return true;
    }
    let mw = super_grid(cw, ch)[0];
    let up = (1 << SUPER_SHIFT) - 1;
    let my = run.cy >> SUPER_SHIFT;
    for mx in (run.x0 >> SUPER_SHIFT)..((run.x1 + up) >> SUPER_SHIFT) {
        let at = base + SUPER_WORDS * (my as usize * mw as usize + mx as usize);
        let Some(t) = dir.words.get(at..at + SUPER_WORDS) else {
            return false;
        };
        if t.iter().any(|x| *x != 0) && t != &super_reduce(&dir.words, mx, my)[..] {
            return false;
        }
    }
    true
}
/// The withdrawal of a rectangle that also reports a bad directory. The
/// rectangle of fine cells must be non-empty and inside the table
/// (`Fault::Grid`; `invalidate` alone clips silently), and `retired` must be
/// able to grow (`Fault::Size`); in both cases nothing was changed.
/// R13: one pass in the order of `retire_entry`, nothing is read back. Every
/// entry of the page rectangle ends `withdrawn` whatever shape it had, and a
/// slot below the header capacity goes to `retired`. Only after that:
/// `Fault::Pool` when some entry named a page above the capacity,
/// `Fault::Check` when some entry was misshapen in another way (`entry_ref`).
/// On those two errors the withdrawal is complete and the legal slots were
/// reported; the private directory is to be discarded all the same.
/// Returns the withdrawn rectangle in coarse cells.
pub fn withdraw_rect(dir: &mut DirBuf, rect: Rect, retired: &mut Vec<u32>) -> Result<Rect, Fault> {
    // R21 (N07-R9-05): shape first, `Fault::Grid`, nothing read or written.
    dir_shape(dir)?;
    let [gw, gh] = dir.fine_grid();
    if rect.x1 <= rect.x0 || rect.y1 <= rect.y0 || rect.x1 > gw || rect.y1 > gh {
        return Err(Fault::Grid);
    }
    let p = rect.pages();
    let (cw, cap) = (dir.words[H_CW], dir.words[H_PAGE_CAP]);
    // R27 (J07-R16-03): the exact number, counted first, in one reservation.
    retired
        .try_reserve_exact(rect_slots(dir, p))
        .map_err(|_| Fault::Size)?;
    write_super(dir, p, true);
    let (mut beyond, mut misshapen) = (false, false);
    for y in p.y0..p.y1 {
        for x in p.x0..p.x1 {
            let ci = (y * cw + x) as usize;
            let at = HEAD_WORDS + COARSE_WORDS * ci;
            let shape = entry_ref(&dir.words[at..at + COARSE_WORDS], cap);
            let page = dir.words[at + 2] & PAGE_MASK;
            dir.set(ci, Coarse::UNKNOWN);
            dir.set_near(ci, 0);
            dir.set_aux(ci, [0; AUX_WORDS]);
            match shape {
                Ok(_) => {}
                Err(Fault::Pool) => beyond = true,
                Err(_) => misshapen = true,
            }
            if page != 0 && page <= cap {
                retired.push(page - 1);
            }
        }
    }
    if beyond {
        Err(Fault::Pool)
    } else if misshapen {
        Err(Fault::Check)
    } else {
        Ok(p)
    }
}

/// R13: the reference part of one raw coarse entry (its four words) against a
/// capacity. Ok(None): names no page. Ok(Some(slot)): a sound reference.
/// `Fault::Pool`: the page number lies above the capacity and names no slot.
/// `Fault::Check`: a page without a stamp, a stamp without a page, or a page
/// on an entry whose state is Unknown or Empty. `Fault::Size`: not four words.
/// The row mask in the high byte of the page word is not part of this.
pub fn entry_ref(entry: &[u32], cap: u32) -> Result<Option<u32>, Fault> {
    if entry.len() != COARSE_WORDS {
        return Err(Fault::Size);
    }
    let (page, state, code) = (entry[2] & PAGE_MASK, entry[3] & 3, entry[3] >> 2);
    if page > cap {
        return Err(Fault::Pool);
    }
    if (page != 0) != (code != 0) || (page != 0 && state < 2) {
        return Err(Fault::Check);
    }
    Ok(if page != 0 { Some(page - 1) } else { None })
}
/// R13: whether an entry and the valid mask of the page it names agree.
/// No page: true when there is no stamp either (`valid` is not consulted).
/// A partial entry (it claims nothing, the page decides): at least one valid
/// cell. A whole Upper or Cover entry: all 64 cells valid, because its bounds
/// speak for every cell and an invalid cell would leave them without basis.
/// An Unknown or Empty entry with a page never agrees.
pub fn page_agrees(entry: Coarse, valid: u64) -> bool {
    if entry.page == 0 {
        return entry.code() == 0;
    }
    if entry.seal & 3 < 2 || entry.code() == 0 || valid == 0 {
        return false;
    }
    entry.partial() || valid == !0
}

/// Logical bytes of several directions and generations alive at once.
/// Logical = declared words x 4: no allocator rounding, no page alignment,
/// no placeholder buffer for a pool of zero pages.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Tally {
    /// GPU: directions x generations x one DIR (header, coarse table, columns).
    pub dir: u64,
    /// GPU: directions x page_cap x 528. One pool per direction, shared by
    /// its generations (copy-on-write), so not multiplied by generations.
    pub pool: u64,
    /// CPU: the private copy of every DIR, the same number as `dir`.
    pub cpu_dir: u64,
    /// CPU: the pool mirror in whole-pool mode, zero in direct mode.
    pub cpu_pool: u64,
}
impl Tally {
    pub fn gpu(&self) -> u64 {
        self.dir.saturating_add(self.pool)
    }
    pub fn cpu(&self) -> u64 {
        self.cpu_dir.saturating_add(self.cpu_pool)
    }
    pub fn total(&self) -> u64 {
        self.gpu().saturating_add(self.cpu())
    }
}
/// `grid` is the fine grid (multiples of 8, coarse axes 1..=2048), `columns`
/// the `COL_*` bits, `page_cap` the slots of ONE pool. Not counted: raster
/// planes, strip staging, thread stacks, claim bitmaps, the slot ledger, the
/// control block, `PoolBuf::free`. Those belong to their owners' formulas and
/// to `peak_bytes`, which measures a different thing (one direction while it
/// is built) and must not be added to this. None for an illegal grid or
/// capacity or on overflow. A definition, not a measurement.
pub fn switch_bytes(
    grid: [u32; 2],
    columns: u32,
    page_cap: u32,
    directions: u32,
    generations: u32,
    mirrored: bool,
) -> Option<Tally> {
    let (cw, ch) = (grid[0] >> PAGE_SHIFT, grid[1] >> PAGE_SHIFT);
    let aligned = grid[0] & (PAGE_SIDE - 1) == 0 && grid[1] & (PAGE_SIDE - 1) == 0;
    if !aligned
        || cw == 0
        || ch == 0
        || cw > COARSE_AXIS_MAX
        || ch > COARSE_AXIS_MAX
        || page_cap > SLOT_LIMIT
    {
        return None;
    }
    let one = dir_bytes(grid) + column_bytes(grid, columns);
    let dir = one
        .checked_mul(directions as u64)?
        .checked_mul(generations as u64)?;
    let pool = (page_cap as u64 * PAGE_BYTES as u64).checked_mul(directions as u64)?;
    Some(Tally {
        dir,
        pool,
        cpu_dir: dir,
        cpu_pool: if mirrored { pool } else { 0 },
    })
}
/// R13: the physical tally, term by term with the GPU and CPU lines of P2's
/// two-generation peak, on the same base as `switch_bytes` (one DIR, one
/// pool per direction shared by its generations, 132-word pages).
///   dir      = directions x ring x DIR            (P2 RING_MAX = 4)
///   pool     = directions x max(16, page_cap x 528)   (placeholder included)
///   cpu_dir  = directions x cpu_dirs x DIR        (ring copies plus the staged one)
///   cpu_pool = directions x (mirror: the pool; direct: writers x 528, one
///              encoded page per writer)
/// Two generations do not double the pool; they show only in how many ring
/// entries are held. Not counted: raster planes, binning, claim bitmaps, the
/// ledger, the control block, `PoolBuf::free`. None for an illegal grid or
/// capacity or on overflow. A definition, not a measurement.
pub fn handoff_bytes(
    grid: [u32; 2],
    columns: u32,
    page_cap: u32,
    directions: u32,
    ring: u32,
    cpu_dirs: u32,
    mirrored: bool,
    writers: u32,
) -> Option<Tally> {
    let one = switch_bytes(grid, columns, page_cap, 1, 1, false)?;
    let n = directions as u64;
    let pool_one = one.pool.max(16);
    let cpu_one = if mirrored {
        pool_one
    } else {
        writers as u64 * PAGE_BYTES as u64
    };
    Some(Tally {
        dir: one.dir.checked_mul(ring as u64)?.checked_mul(n)?,
        pool: pool_one.checked_mul(n)?,
        cpu_dir: one.dir.checked_mul(cpu_dirs as u64)?.checked_mul(n)?,
        cpu_pool: cpu_one.checked_mul(n)?,
    })
}

/// C02 `light07::classify` with its bad-number guards. 0 ambiguous, 1 lit,
/// 2 dark. `range` is one fine cell or a complete coarse pair. Every value is
/// checked before the comparisons, so the result does not rely on how NaN or
/// infinity compare.
#[inline(always)]
pub fn classify(range: [f32; 2], z: f32) -> i32 {
    let [hi, lo] = range;
    let known = (hi == EMPTY[0] || depth(hi)) && (lo == EMPTY[1] || depth(lo)) && lo <= hi;
    if !(z.abs() < DEPTH_MAX) || !known || zero_pair(hi, lo) {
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

fn total_max(a: f32, b: f32) -> f32 {
    if a.total_cmp(&b) == std::cmp::Ordering::Less {
        b
    } else {
        a
    }
}
fn total_min(a: f32, b: f32) -> f32 {
    if b.total_cmp(&a) == std::cmp::Ordering::Less {
        b
    } else {
        a
    }
}

/// [ceil(cw / 4), ceil(ch / 4)] summary tiles for a coarse grid.
pub fn super_grid(cw: u32, ch: u32) -> [u32; 2] {
    let up = (1 << SUPER_SHIFT) - 1;
    [(cw + up) >> SUPER_SHIFT, (ch + up) >> SUPER_SHIFT]
}

/// Canonical J07-R2-01 summary of one 4x4 block of coarse cells, taken from
/// the header and the coarse table alone, the same for day and dusk.
///   [0] maximum coarse hi over built cells (state >= 2); +inf bits when one of
///       them is a partial page; 0 when there is none
///   [1] minimum coarse lo over cover cells (state == 3); 0 when there is none
///   [2] state map, two bits per cell, sub = ((cy & 3) << 2) | (cx & 3)
///   [3] maximum coarse hi over cover cells; 0 when there is none
/// Maximum and minimum follow IEEE totalOrder, so two independent builders
/// agree bit for bit, and every word is the unchanged bit pattern of a stored
/// coarse value. A tile whose state map is zero is all zero: no claim.
pub fn super_reduce(words: &[u32], mx: u32, my: u32) -> [u32; SUPER_WORDS] {
    let (cw, ch) = (words[H_CW], words[H_CH]);
    let mut map = 0u32;
    let mut partial = false;
    let mut top: Option<f32> = None;
    let mut floor: Option<f32> = None;
    let mut roof: Option<f32> = None;
    for sub in 0..16u32 {
        let cx = (mx << SUPER_SHIFT) + (sub & 3);
        let cy = (my << SUPER_SHIFT) + (sub >> 2);
        if cx >= cw || cy >= ch {
            continue;
        }
        let at = HEAD_WORDS + COARSE_WORDS * (cy as usize * cw as usize + cx as usize);
        let Some(e) = words.get(at..at + COARSE_WORDS) else {
            continue;
        };
        let state = e[3] & 3;
        map |= state << (2 * sub);
        if state < 2 {
            continue;
        }
        if state == 2 && e[0] == INF_BITS && e[1] == NEG_INF_BITS {
            partial = true;
            continue;
        }
        let (hi, lo) = (fl(e[0]), fl(e[1]));
        top = Some(top.map_or(hi, |t| total_max(t, hi)));
        if state == 3 {
            floor = Some(floor.map_or(lo, |t| total_min(t, lo)));
            roof = Some(roof.map_or(hi, |t| total_max(t, hi)));
        }
    }
    if map == 0 {
        return [0; SUPER_WORDS];
    }
    let s0 = if partial {
        INF_BITS
    } else {
        top.map_or(0, |t| t.to_bits())
    };
    [
        s0,
        floor.map_or(0, |t| t.to_bits()),
        map,
        roof.map_or(0, |t| t.to_bits()),
    ]
}

/// Rewrites every summary tile that intersects a coarse rectangle: zero when
/// `clear`, otherwise the canonical reduction of the table as it stands,
/// neighbours of the rectangle inside those tiles included.
fn write_super(dir: &mut DirBuf, coarse: Rect, clear: bool) {
    let base = dir.words[H_SUPER_BASE] as usize;
    if base == 0 {
        return;
    }
    let [mw, mh] = super_grid(dir.words[H_CW], dir.words[H_CH]);
    let up = (1 << SUPER_SHIFT) - 1;
    let x1 = ((coarse.x1 + up) >> SUPER_SHIFT).min(mw);
    let y1 = ((coarse.y1 + up) >> SUPER_SHIFT).min(mh);
    for my in (coarse.y0 >> SUPER_SHIFT)..y1 {
        for mx in (coarse.x0 >> SUPER_SHIFT)..x1 {
            let tile = if clear {
                [0; SUPER_WORDS]
            } else {
                super_reduce(&dir.words, mx, my)
            };
            let at = base + SUPER_WORDS * (my as usize * mw as usize + mx as usize);
            if let Some(dst) = dir.words.get_mut(at..at + SUPER_WORDS) {
                dst.copy_from_slice(&tile);
            }
        }
    }
}
/// Recomputes the summary tiles that intersect a rectangle of coarse cells.
/// A no-op without the column. Call after any direct change to coarse entries.
pub fn refresh_super(dir: &mut DirBuf, coarse: Rect) {
    write_super(dir, coarse, false);
}

/// J07-R2-01 column. Every `Some` equals what the coarse entry of this very
/// cell would answer: 0 for an unknown entry, 1 for an empty one or a bound
/// below the ray, 2 only for a cover entry. `None`: read the coarse entry.
fn super_verdict(dir: &[u32], cx: u32, cy: u32, z: f32) -> Option<i32> {
    let base = dir[H_SUPER_BASE] as usize;
    if base == 0 || base < dir[H_DIR_WORDS] as usize {
        return None;
    }
    let [mw, _] = super_grid(dir[H_CW], dir[H_CH]);
    let mi = (cy >> SUPER_SHIFT) as usize * mw as usize + (cx >> SUPER_SHIFT) as usize;
    let at = base + SUPER_WORDS * mi;
    let t = dir.get(at..at + SUPER_WORDS)?;
    if t[2] == 0 {
        return None;
    }
    let sub = ((cy & 3) << 2) | (cx & 3);
    let st = (t[2] >> (2 * sub)) & 3;
    if st == 0 {
        return Some(0);
    }
    if st == 1 {
        return Some(1);
    }
    let (s0, s1, s3) = (fl(t[0]), fl(t[1]), fl(t[3]));
    // R23: a subnormal tile value is not a depth for a reader (MSL
    // `s219_depth`, S4): it certifies nothing.
    if depth(s0) && !subnormal(t[0]) && s0 < z + LIT_MARGIN {
        return Some(1);
    }
    let cover = st == 3
        && dir[H_FLAGS] & FLAG_LOWER != 0
        && !subnormal(t[1])
        && !subnormal(t[3])
        && depth(s1)
        && depth(s3)
        && s1 <= s3
        && !zero_pair(s3, s1);
    (cover && s1 > z + DARK_NEAR && s3 < z + DARK_FAR).then_some(2)
}

/// J07-01 column. `Some(1)` and `Some(2)` equal what the fine cell would say.
/// `Some(0)` proves the fine cell cannot certify. `None`: read the page.
/// R19 (N07-R4-05): `e` is the raw coarse entry of this cell, and the caller
/// has already established that it is a WHOLE entry (state 2 or 3, not
/// partial, upper bound a depth) and that the column may be read for it (a
/// page, or page-less under the solo modifier). `None`: no claim, read the
/// page. `Some(0)`: a record that is not all zero and fails a check below is
/// a bad record, the original query, no page read; so is the valid negative
/// shortcut. The checks are those of S4 `s4_summary07`, one for one.
fn aux_verdict(dir: &[u32], ci: u32, k: usize, z: f32, e: &[u32]) -> Option<i32> {
    // The low two bits select the mask kind, bit 2 only permits page-less entries.
    let (base, mode) = (dir[H_AUX_BASE] as usize, dir[H_AUX_MODE] & 3);
    if base == 0 || base < dir[H_DIR_WORDS] as usize {
        return None;
    }
    let at = base + AUX_WORDS * ci as usize;
    let a = dir.get(at..at + AUX_WORDS)?;
    // A zero entry makes no claim at all.
    if a.iter().all(|x| *x == 0) {
        return None;
    }
    let mask = a[2] as u64 | (a[3] as u64) << 32;
    let bit = mask >> k & 1 != 0;
    let (a0, a1) = (fl(a[0]), fl(a[1]));
    let lower = dir[H_FLAGS] & FLAG_LOWER != 0;
    if mode != AUX_EMPTY && mode != AUX_COVER {
        return None;
    }
    // R21: the record rule is `aux_sound`, shared with the gate.
    // R23: and for a reader a subnormal bound makes the record a bad one.
    if !aux_sound(mode, lower, e, a) || subnormal(a[0]) || subnormal(a[1]) {
        return Some(0);
    }
    if mode == AUX_EMPTY {
        // Known empty, proven by this metadata alone: no page is read.
        if bit {
            return Some(1);
        }
        let never = a0 >= z + LIT_MARGIN && (a1 <= z + DARK_NEAR || a0 >= z + DARK_FAR);
        return never.then_some(0);
    }
    (bit && lower && a0 > z + DARK_NEAR && a1 < z + DARK_FAR).then_some(2)
}
/// R23: the one mask column a table built for this sun may carry,
/// `COL_AUX_EMPTY` by day and `COL_AUX_COVER` below, or None for a sun that
/// fails the sun gate. For whoever chooses the columns of a direction: ask
/// this instead of repeating the threshold. The builder, the gate and both
/// reference readers use the same comparison (`aux_mode_for`).
pub fn aux_column_for(sun: V) -> Option<u32> {
    is_day(sun).map(|day| if day { COL_AUX_EMPTY } else { COL_AUX_COVER })
}
/// R23: a subnormal bit pattern, neither zero nor a normal number. The GPU
/// readers refuse it as a depth because fast-math may flush it to zero; the
/// reference reader does the same. Writers and the gate keep accepting it,
/// as C02 `zok` does.
pub fn subnormal(bits: u32) -> bool {
    let m = bits & DEPTH_ABS_MASK;
    m != 0 && m < DEPTH_NORMAL_MIN
}
/// R27 (J07-R26-01): the single source of the reader depth rule on the Rust
/// side. `layout219.metal` carries the same three numbers in its
/// `P1_DEPTH_READ07` fragment, for S4 and S5 to call instead of keeping
/// copies. Magnitude mask, the smallest normal number, and 65536.0 as the
/// exclusive upper limit.
pub const DEPTH_ABS_MASK: u32 = 0x7fff_ffff;
pub const DEPTH_NORMAL_MIN: u32 = 0x0080_0000;
pub const DEPTH_LIMIT: u32 = 0x4780_0000;
/// R26: a depth a READER can use: zero of either sign, or a normal number
/// with |x| < 65536. A subnormal, an infinity, NaN and anything outside the
/// domain are not. Bit for bit S4 `s4_depth07` and MSL `s219_depth`. `depth`
/// stays the WRITER rule (C02 `zok`), which also accepts a subnormal: that
/// one says a value may be stored, this one says a reader will take it.
pub fn depth_read(x: f32) -> bool {
    let m = x.to_bits() & DEPTH_ABS_MASK;
    m == 0 || (m >= DEPTH_NORMAL_MIN && m < DEPTH_LIMIT)
}
/// R26: may this entry carry a row mask. An Upper entry whose upper bound a
/// reader can use (which also rules out a partial entry, whose bound is
/// +inf), naming its page and carrying its stamp. The mask itself (not all
/// eight rows, row ABI only) is judged by `set_rows` and by the gate. For
/// writers and the gate alike; false means: write no mask, which is always
/// legal and never an error.
pub fn rows_usable(entry: Coarse) -> bool {
    entry.seal & 3 == 2 && depth_read(entry.hi) && entry.page != 0 && entry.code() != 0
}
/// R26: may this entry carry `v` as its all-caster minimum. A built entry
/// whose upper bound a reader can use (so not partial), a proof a reader can
/// use, and the proof not above the bound. S5 reads by the same rule (neither
/// value may flush to zero, `allMin <= ceiling`). False means: write no near
/// word.
pub fn near_usable(entry: Coarse, v: f32) -> bool {
    entry.seal & 3 >= 2 && depth_read(entry.hi) && depth_read(v) && v <= entry.hi
}
/// R26: may this entry carry this mask-column record (a record of four zero
/// words carries nothing and needs no check). A whole entry; beside its page,
/// or page-less without a stamp when `solo` (the modifier of the header,
/// and for a writer also "no page was asked for and refused"); the record
/// rule of S4 `s4_summary07` (`aux_sound`); and no subnormal among a0, a1
/// and the entry's upper bound. `mode` is the low two bits of the header aux
/// mode, `lower` whether the table has a lower plane. False means: write
/// four zero words.
pub fn aux_usable(mode: u32, lower: bool, solo: bool, entry: Coarse, record: [u32; 4]) -> bool {
    let whole = entry.seal & 3 >= 2 && !entry.partial();
    let placed = entry.page != 0 || (solo && entry.code() == 0);
    let e = [
        entry.hi.to_bits(),
        entry.lo.to_bits(),
        entry.page,
        entry.seal,
    ];
    whole
        && placed
        && aux_sound(mode, lower, &e, &record)
        && !subnormal(record[0])
        && !subnormal(record[1])
        && !subnormal(e[0])
}
/// R22 (N07-R9-09): the mask kind a sun of this height carries, from the bits
/// of its y component: `AUX_EMPTY` by day (y above 0.5), `AUX_COVER` below.
/// The same comparison as `is_day` and as S4 (`sun.y > 0x3f000000`). The
/// caller has gated the sun elsewhere; a non-positive y never gets this far.
fn aux_mode_for(sun_y_bits: u32) -> u32 {
    if sun_y_bits > 0x3f00_0000 {
        AUX_EMPTY
    } else {
        AUX_COVER
    }
}
/// R21 (N07-R9-09): the one rule for an aux record that is not all zero,
/// used by the publication gate and by the reference reader, and the rule of
/// S4 `s4_summary07`. `e` is the raw coarse entry, already known to be whole
/// (state 2 or 3, not partial), so its upper bound is a depth and no value of
/// its page lies above it. `a` is the four-word record.
/// Day mask: a0 is the least upper bound of an occupied cell, a1 the greatest
/// lower bound or EMPTY when no cell has one, which a cover entry cannot say;
/// a cover entry has no empty cell, so its mask is zero.
/// Dusk mask: a0 is the least lower bound of a covered cell, a1 their
/// greatest upper bound; a cover entry covers all 64 cells with its own two
/// bounds, bit for bit.
fn aux_sound(mode: u32, lower: bool, e: &[u32], a: &[u32]) -> bool {
    let mask = a[2] as u64 | (a[3] as u64) << 32;
    let (a0, a1) = (fl(a[0]), fl(a[1]));
    let cover_entry = e[3] & 3 == 3;
    let ceiling = fl(e[0]);
    if mode == AUX_EMPTY {
        let a1_ok = if a[1] == EMPTY[1].to_bits() {
            !cover_entry
        } else {
            lower && depth(a1)
        };
        return depth(a0)
            && !zero_pair(a0, a1)
            && a1_ok
            && a0 <= ceiling
            && a1 <= ceiling
            && !(cover_entry && mask != 0);
    }
    if mode == AUX_COVER {
        return mask != 0
            && depth(a0)
            && depth(a1)
            && !zero_pair(a1, a0)
            && a0 <= a1
            && a1 <= ceiling
            && (!cover_entry || (a[0] == e[1] && a[1] == e[0] && mask == !0));
    }
    false
}

/// CPU reference of the shader lookup, in f32. `frame` is what the host gives:
/// [snapshot, epoch, DIR words really bound, POOL words really bound]. Nothing
/// read from the table is trusted for a length. `o` already includes the
/// 0.12 m lift. -1 outside, 0 ambiguous, 1 lit, 2 dark.
pub fn query(dir: &[u32], pool: &[u32], frame: [u32; 4], o: V, ray: V) -> i32 {
    query_abi(dir, pool, frame, MAGIC, o, ray)
}

/// R6: the same reference lookup for an explicit ABI. `abi` is what the host
/// put into the control block, `MAGIC` or `MAGIC_ROWS`. A table whose magic is
/// not exactly `abi` is outside (-1), so an old table is refused after an ABI
/// switch and a row-mask table is refused by a base reader.
pub fn query_abi(dir: &[u32], pool: &[u32], frame: [u32; 4], abi: u32, o: V, ray: V) -> i32 {
    if abi != MAGIC && abi != MAGIC_ROWS {
        return -1;
    }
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
    if dir[H_MAGIC] != abi
        || dir[H_BASE] != (HEAD_WORDS as f32).to_bits()
        || dir[H_PAGE_WORDS] != PAGE_WORDS as u32
        || !flags_legal(dir[H_FLAGS])
    {
        return -1;
    }
    // R22 (N07-R9-09): a mask column whose kind does not follow this table's
    // sun makes the whole table unusable, as in S4 `s4_decode07`.
    if dir[H_AUX_BASE] != 0 && dir[H_AUX_MODE] & 3 != aux_mode_for(dir[H_SUN + 1]) {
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
        || !sun_ok(ray)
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
    // Optional 4x4 summary. Each of its answers equals the coarse answer below.
    if let Some(c) = super_verdict(dir, fx >> PAGE_SHIFT, fy >> PAGE_SHIFT, z) {
        return c;
    }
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
        // R23: a subnormal bound is not a depth for a reader (S4 s4_depth07).
        if subnormal(e[0]) || (cover && subnormal(e[1])) {
            return 0;
        }
        let c = classify([hi, if cover { lo } else { EMPTY[1] }], z);
        if c != 0 {
            return c;
        }
    }
    // R6 row mask. Base ABI: the high byte of the page word must be zero, a
    // set bit is a malformed entry and falls back. Row ABI: a row known to be
    // empty is lit without its page, exactly what any cell of that row would
    // answer. A zero bit claims nothing: the row needs its page, and without
    // a page it is ambiguous. A missing page is never an empty row.
    let rows = e[2] >> ROWS_SHIFT;
    if abi == MAGIC {
        if rows != 0 {
            return 0;
        }
    } else if rows != 0
        && (rows == 0xff
            || state != 2
            || partial
            || e[2] & PAGE_MASK == 0
            || e[3] >> 2 == 0)
    {
        // All eight rows would be an empty entry, never a mask. R20
        // (N07-R6-06): nor is a mask on a page-less, partial or Cover entry.
        // Malformed either way: the original query, never lit by the mask.
        return 0;
    } else if (rows >> (fy & 7)) & 1 == 1 {
        return 1;
    }
    let k = ((fy & 7) * 8 + (fx & 7)) as usize;
    // The page number is the low 24 bits only.
    let (page, code) = (e[2] & PAGE_MASK, e[3] >> 2);
    // R19 (N07-R4-05): the mask column is read only for a whole entry, and
    // only beside its page or, page-less, under the solo modifier with no
    // stamp. A partial entry never reads it: its page decides.
    let solo = dir[H_AUX_MODE] & AUX_SOLO != 0;
    if !partial && (page != 0 || (solo && code == 0)) {
        if let Some(c) = aux_verdict(dir, ci, k, z, e) {
            return c;
        }
    }
    // A page fault is ambiguous, never empty. Offset, capacity, stamp and
    // owner are all checked below.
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
    // N07-R3-03: the stored lower bound goes to `classify` unchanged. -inf is a
    // failed bound and falls back, it is never read as "no cover". Without a
    // lower plane the word is not read at all.
    // R23: a subnormal value in the cell is refused, as the GPU readers do.
    if subnormal(hi) || (lower && subnormal(lo)) {
        return 0;
    }
    let lo = if lower { fl(lo) } else { EMPTY[1] };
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
    4 * column_words(grid[0] >> PAGE_SHIFT, grid[1] >> PAGE_SHIFT, columns) as u64
}
/// Host-side length gate shared by P2, S6 and M2. `words` is the private CPU
/// mirror of the directory with all its columns, `frame` what will be handed
/// to the shader: [snapshot, epoch, DIR words bound, POOL words bound].
/// Logical capacity and bound length are separate things: a buffer may be
/// longer than the table, a pool of zero pages is legal with any placeholder,
/// and nothing is taken modulo the page size.
pub fn frame_fits(words: &[u32], frame: [u32; 4]) -> bool {
    // R7: the bare entry accepts the base ABI only. A row-mask table fits
    // nothing here and needs `frame_fits_abi(.., MAGIC_ROWS)`.
    frame_fits_abi(words, frame, MAGIC)
}
/// R7: the same length gate for an explicit ABI. `abi` comes from the caller's
/// configuration. A directory whose header does not carry exactly `abi`, or
/// an unknown `abi`, fits nothing.
pub fn frame_fits_abi(words: &[u32], frame: [u32; 4], abi: u32) -> bool {
    let [snapshot, epoch, dir_words, pool_words] = frame;
    abi_known(abi)
        && words.len() >= HEAD_WORDS
        && words[H_MAGIC] == abi
        && snapshot != 0
        && epoch != 0
        && words[H_SNAPSHOT] == snapshot
        && words[H_EPOCH] == epoch
        && words.len() <= dir_words as usize
        && words[H_PAGE_CAP] <= pool_words / PAGE_WORDS as u32
}
/// Upper bound of the bytes this design holds at once for one light profile,
/// without columns. Add `generations * column_bytes` when columns are on.
pub fn peak_bytes(b: &Budget) -> u64 {
    // R13: saturating. Three u32 factors times 8 can exceed u64.
    let planes = (b.threads as u64)
        .saturating_mul(b.strip_rows as u64)
        .saturating_mul(b.grid[0] as u64)
        .saturating_mul(8);
    (b.generations as u64)
        .saturating_mul(dir_bytes(b.grid))
        .saturating_add(b.page_cap as u64 * PAGE_BYTES as u64)
        .saturating_add(planes)
        .saturating_add(b.staging_pages as u64 * PAGE_BYTES as u64)
}

// ---- R14: checked itemised bytes, allocation-free twins, one candidate ------
//
// Additions only. No function above was changed and none of them calls these.
// Every byte count is for the fixed 132-word page.

/// One DIR, item by item, in bytes. An absent column is zero.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct DirItems {
    /// 32-word header.
    pub head: u64,
    /// 16 bytes per coarse cell.
    pub coarse: u64,
    /// 4 bytes per coarse cell, with `COL_NEAR`.
    pub near: u64,
    /// 16 bytes per coarse cell, with either aux mode.
    pub aux: u64,
    /// 16 bytes per 4x4 summary tile, with `COL_SUPER`.
    pub summary: u64,
}
impl DirItems {
    /// The tail columns together. None on overflow.
    pub fn tail(&self) -> Option<u64> {
        self.near.checked_add(self.aux)?.checked_add(self.summary)
    }
    /// The whole DIR. None on overflow.
    pub fn total(&self) -> Option<u64> {
        self.head.checked_add(self.coarse)?.checked_add(self.tail()?)
    }
}
fn items_for(cw: u32, ch: u32, near: bool, aux: bool, summary: bool) -> Option<DirItems> {
    if cw == 0 || ch == 0 || cw > COARSE_AXIS_MAX || ch > COARSE_AXIS_MAX {
        return None;
    }
    let cells = (cw as u64).checked_mul(ch as u64)?;
    let [mw, mh] = super_grid(cw, ch);
    let tiles = (mw as u64).checked_mul(mh as u64)?;
    let word = 4u64;
    Some(DirItems {
        head: word * HEAD_WORDS as u64,
        coarse: cells.checked_mul(word * COARSE_WORDS as u64)?,
        near: if near { cells.checked_mul(word)? } else { 0 },
        aux: if aux {
            cells.checked_mul(word * AUX_WORDS as u64)?
        } else {
            0
        },
        summary: if summary {
            tiles.checked_mul(word * SUPER_WORDS as u64)?
        } else {
            0
        },
    })
}
/// The items of a DIR for a fine grid (both axes multiples of 8, coarse axes
/// 1..=2048) and a set of `COL_*` bits. Every product is checked. For a legal
/// input `total()` equals `dir_bytes(grid) + column_bytes(grid, columns)`.
/// How many copies exist (ring, staged, mirror) is the owner's multiplier.
pub fn dir_items(grid: [u32; 2], columns: u32) -> Option<DirItems> {
    if grid[0] & (PAGE_SIDE - 1) != 0 || grid[1] & (PAGE_SIDE - 1) != 0 {
        return None;
    }
    items_for(
        grid[0] >> PAGE_SHIFT,
        grid[1] >> PAGE_SHIFT,
        columns & COL_NEAR != 0,
        columns & (COL_AUX_EMPTY | COL_AUX_COVER) != 0,
        columns & COL_SUPER != 0,
    )
}
/// Words of the tail columns of one DIR for a fine grid and `COL_*` bits: the
/// number P2's `PeakInput::columns_words` asks for. Checked; None for an
/// illegal grid. Zero without columns.
pub fn tail_words(grid: [u32; 2], columns: u32) -> Option<usize> {
    usize::try_from(dir_items(grid, columns)?.tail()? / 4).ok()
}
/// The items of an actual directory, from its header: the grid and which of
/// the three tail columns exist (a zero base word means absent). Arithmetic
/// only, no substitute for `validate_abi`. `Fault::Size` for a truncated
/// header, `Fault::Grid` for an illegal grid.
pub fn dir_items_of(words: &[u32]) -> Result<DirItems, Fault> {
    if words.len() < HEAD_WORDS {
        return Err(Fault::Size);
    }
    items_for(
        words[H_CW],
        words[H_CH],
        words[H_NEAR_BASE] != 0,
        words[H_AUX_BASE] != 0,
        words[H_SUPER_BASE] != 0,
    )
    .ok_or(Fault::Grid)
}

/// Three different sizes of one pool, counted in pages first.
/// Active: pages the coarse table really names. Logical capacity: the header
/// `page_cap`. Bound: the words of the buffer the caller binds. They are
/// counted from references, not measured, and "active" says a page is named,
/// not that its write succeeded.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct PoolUse {
    pub active_pages: u32,
    pub cap_pages: u32,
    pub bound_words: u64,
}
impl PoolUse {
    pub fn active_bytes(&self) -> u64 {
        self.active_pages as u64 * PAGE_BYTES as u64
    }
    pub fn logical_bytes(&self) -> u64 {
        self.cap_pages as u64 * PAGE_BYTES as u64
    }
    /// None on overflow.
    pub fn bound_bytes(&self) -> Option<u64> {
        self.bound_words.checked_mul(4)
    }
    pub fn idle_pages(&self) -> u32 {
        self.cap_pages.saturating_sub(self.active_pages)
    }
    /// Logical capacity over active bytes, in thousandths. None without an
    /// active page: zero pages are legal and the multiple is then undefined.
    pub fn capacity_milli(&self) -> Option<u64> {
        milli(self.logical_bytes(), self.active_bytes())
    }
    /// Bound bytes over active bytes, in thousandths. None without an active
    /// page or on overflow.
    pub fn bound_milli(&self) -> Option<u64> {
        milli(self.bound_bytes()?, self.active_bytes())
    }
}
fn milli(amount: u64, active: u64) -> Option<u64> {
    if active == 0 {
        return None;
    }
    // 128 bits, so the scaling itself cannot overflow.
    u64::try_from(amount as u128 * 1000 / active as u128).ok()
}
/// The coarse table of a directory as one slice. `Fault::Size` when the
/// header or the table is truncated.
fn coarse_table(words: &[u32]) -> Result<&[u32], Fault> {
    if words.len() < HEAD_WORDS {
        return Err(Fault::Size);
    }
    let cells = (words[H_CW] as usize)
        .checked_mul(words[H_CH] as usize)
        .ok_or(Fault::Size)?;
    let end = cells
        .checked_mul(COARSE_WORDS)
        .and_then(|n| n.checked_add(HEAD_WORDS))
        .ok_or(Fault::Size)?;
    words.get(HEAD_WORDS..end).ok_or(Fault::Size)
}
/// The pool as one directory sees it. Passes `slot_bound` first (zero pages
/// are legal), then counts the entries whose state is not Unknown and whose
/// page number is not zero; the header's own `H_PAGES_USED` is not trusted.
/// A page number above the capacity is `Fault::Pool`, never skipped.
pub fn pool_use(words: &[u32], pool_words: usize) -> Result<PoolUse, Fault> {
    let cap = slot_bound(words, pool_words)?;
    let mut active = 0u32;
    for e in coarse_table(words)?.chunks_exact(COARSE_WORDS) {
        let page = e[2] & PAGE_MASK;
        if page > cap {
            return Err(Fault::Pool);
        }
        if page != 0 && e[3] & 3 != 0 {
            active = active.checked_add(1).ok_or(Fault::Size)?;
        }
    }
    Ok(PoolUse {
        active_pages: active,
        cap_pages: cap,
        bound_words: pool_words as u64,
    })
}
/// Number of `u64` words of a claim bitmap for a capacity.
pub fn claim_words(cap: u32) -> usize {
    (cap as usize + 63) / 64
}
/// Clears a caller-owned bitmap and sizes it for a capacity, growing its
/// storage only when it is too small.
fn reset_bitmap(held: &mut Vec<u64>, cap: u32) -> Result<(), Fault> {
    let n = claim_words(cap);
    held.clear();
    // R17: exact, so a freshly allocated bitmap has the capacity the peak
    // charges for it, 8 * claim_words(cap) bytes, and not more.
    held.try_reserve_exact(n).map_err(|_| Fault::Size)?;
    held.resize(n, 0);
    Ok(())
}
/// The pool as several generations that share it see it together: a slot
/// named by more than one directory counts once. All directories must carry
/// the same capacity (`Fault::Pool` otherwise). `held` is the caller's
/// scratch bitmap, cleared and sized here, so nothing is allocated when it is
/// already large enough. `Fault::Size` for no directory at all. Repeated
/// references inside one directory are not looked for, that is `claimed`.
pub fn pool_use_union(
    dirs: &[&[u32]],
    pool_words: usize,
    held: &mut Vec<u64>,
) -> Result<PoolUse, Fault> {
    let Some(first) = dirs.first() else {
        return Err(Fault::Size);
    };
    let cap = slot_bound(first, pool_words)?;
    reset_bitmap(held, cap)?;
    let mut active = 0u32;
    for words in dirs {
        if slot_bound(words, pool_words)? != cap {
            return Err(Fault::Pool);
        }
        for e in coarse_table(words)?.chunks_exact(COARSE_WORDS) {
            let page = e[2] & PAGE_MASK;
            if page > cap {
                return Err(Fault::Pool);
            }
            if page != 0 && e[3] & 3 != 0 {
                let slot = page - 1;
                let (w, bit) = ((slot / 64) as usize, 1u64 << (slot % 64));
                if held[w] & bit == 0 {
                    held[w] |= bit;
                    active += 1;
                }
            }
        }
    }
    Ok(PoolUse {
        active_pages: active,
        cap_pages: cap,
        bound_words: pool_words as u64,
    })
}

/// `claimed` into a bitmap the caller owns and reuses: the same bits and the
/// same faults, without a fresh vector per call. On success
/// `held.len() == claim_words(page_cap)`. On an error the content of `held`
/// is void.
pub fn claimed_into(words: &[u32], held: &mut Vec<u64>) -> Result<(), Fault> {
    let table = coarse_table(words)?;
    let cap = words[H_PAGE_CAP];
    if cap >= 1 << 24 {
        return Err(Fault::Check);
    }
    reset_bitmap(held, cap)?;
    // R18: the loop is shared with `claimed_slice`.
    fill_claims(table, cap, &mut held[..])
}
/// The one loop that turns a coarse table into a claim bitmap. `bits` is
/// zeroed and of the right length. Page numbers are the low 24 bits of the
/// page word and the state of an entry is not consulted. `Fault::Check` for a
/// slot named twice or a page number above the capacity.
fn fill_claims(table: &[u32], cap: u32, bits: &mut [u64]) -> Result<(), Fault> {
    for e in table.chunks_exact(COARSE_WORDS) {
        let page = e[2] & PAGE_MASK;
        if page != 0 && !claim(bits, cap, page - 1) {
            return Err(Fault::Check);
        }
    }
    Ok(())
}
/// R18: `claimed_into` for a slice the caller owns, a stack array or a held
/// buffer, without a `Vec`. `bits.len()` must be exactly
/// `claim_words(page_cap)` (`Fault::Size` otherwise); the slice is zeroed
/// first, so nothing of an earlier directory or ticket survives. The other
/// checks and faults are those of `claimed_into`. On an error the content of
/// `bits` is void. Afterwards `claim` and `unclaim` keep it up to date, so
/// one build scans the table for this once.
pub fn claimed_slice(words: &[u32], bits: &mut [u64]) -> Result<(), Fault> {
    let table = coarse_table(words)?;
    let cap = words[H_PAGE_CAP];
    if cap >= 1 << 24 {
        return Err(Fault::Check);
    }
    if bits.len() != claim_words(cap) {
        return Err(Fault::Size);
    }
    bits.fill(0);
    fill_claims(table, cap, bits)
}
impl DirBuf {
    /// R18: `seal_header` for a builder that kept a claim bitmap for the
    /// whole build. One pass over the coarse table, nothing allocated: every
    /// entry's reference must be well formed (`entry_ref`), every named slot
    /// must be set in `bits` and is cleared there, and at the end `bits` must
    /// be all zero. So the directory names exactly the slots the bitmap held,
    /// each once. Then `H_PAGES_USED` and the header check are written as
    /// `seal_header` writes them, and the number of pages is returned. The
    /// bitmap is consumed: on success it is all zero.
    /// `Fault::Pool`: an illegal capacity, a pool shorter than it, or a page
    /// number above it. `Fault::Size`: a truncated table, a header whose
    /// `H_DIR_WORDS` is not the coarse table, or a bitmap of the wrong
    /// length. `Fault::Check`: a misshapen reference (a page on an Unknown or
    /// Empty entry, a page without a stamp or a stamp without a page), a slot
    /// named twice, a named slot the bitmap did not hold, or a slot the
    /// bitmap held that no entry names.
    /// On an error the header is NOT written, so the directory cannot pass
    /// `validate_abi`; no entry was changed; `bits` is void. No slot is
    /// returned to anyone here: that stays with the owner of the cleanup list.
    pub fn seal_claims(&mut self, pool_words: usize, bits: &mut [u64]) -> Result<u32, Fault> {
        // R24: the consuming pass is `consume_claims`, shared with
        // `verify_claims`. Same checks, same order, same faults as before.
        let used = consume_claims(&self.words, pool_words, bits)?;
        self.words[H_PAGES_USED] = used;
        self.words[H_CHECK] = fnv(&self.words[..H_CHECK]);
        Ok(used)
    }
    /// R24: checks a claim bitmap that was exported elsewhere against this
    /// SEALED directory, without building a second bitmap and without any
    /// allocation at any capacity. Ok(pages) means: `held` is exactly the set
    /// of slots this directory names, bit for bit, and the directory passes
    /// every check of `validate_abi` for this pool length, sun, ticket and
    /// ABI. On success `held` holds what it held on entry.
    ///
    /// The steps: `consume_claims` (length, every named slot set and cleared,
    /// nothing left over, so a tail bit beyond the capacity, a reserved slot
    /// no entry names, a slot named twice and a bitmap of another table are
    /// all refused by content, not by address or count); the page count must
    /// be the `H_PAGES_USED` written at the seal; the whole publication gate
    /// (the duplicate check is not repeated, it has just been proven); then
    /// the bitmap is set again from the directory.
    ///
    /// The directory is not written: `&self`. On any error `held` is void (it
    /// may be partly cleared) and nothing may be published on its strength.
    /// "Same pool" can only mean a capacity and a bound length that fit; two
    /// different buffers of one length cannot be told apart here.
    pub fn verify_claims(
        &self,
        pool_words: usize,
        sun: V,
        ticket: Ticket,
        abi: u32,
        held: &mut [u64],
    ) -> Result<u32, Fault> {
        let used = consume_claims(&self.words, pool_words, held)?;
        if self.words[H_PAGES_USED] != used {
            return Err(Fault::Check);
        }
        DirBuf::validate_gate(&self.words, pool_words, sun, ticket, abi, true)?;
        // Put the bits back. After the pass above every reference is well
        // formed, in range and unique, and `held` is all zero.
        let cap = self.words[H_PAGE_CAP];
        fill_claims(coarse_table(&self.words)?, cap, held)?;
        Ok(used)
    }
}
/// R24: the consuming pass over a claim bitmap, read-only on the directory.
/// The capacity must be legal and the pool long enough (`slot_bound`), the
/// bitmap exactly `claim_words(page_cap)` words, the header's `H_DIR_WORDS`
/// the coarse table. Every entry's reference must be well formed
/// (`entry_ref`); every named slot must be set in `bits` and is cleared; at
/// the end `bits` must be all zero. Returns the number of pages. On an error
/// `bits` is void. Faults as documented at `seal_claims`.
fn consume_claims(words: &[u32], pool_words: usize, bits: &mut [u64]) -> Result<u32, Fault> {
    let cap = slot_bound(words, pool_words)?;
    if bits.len() != claim_words(cap) {
        return Err(Fault::Size);
    }
    let table = coarse_table(words)?;
    if words[H_DIR_WORDS] as usize != HEAD_WORDS + table.len() {
        return Err(Fault::Size);
    }
    let mut used = 0u32;
    for e in table.chunks_exact(COARSE_WORDS) {
        if let Some(slot) = entry_ref(e, cap)? {
            let (w, bit) = ((slot / 64) as usize, 1u64 << (slot % 64));
            if bits[w] & bit == 0 {
                return Err(Fault::Check);
            }
            bits[w] &= !bit;
            used += 1;
        }
    }
    if bits.iter().any(|w| *w != 0) {
        return Err(Fault::Check);
    }
    Ok(used)
}
impl DirBuf {
    /// R18: the whole gate of a full build in one call, in place of
    /// `seal_header` followed by `validate_abi`. First `seal_claims` (the
    /// bitmap is consumed, entry by entry; an unbuilt reference, a slot named
    /// twice, a page out of range and a leftover bit are refused; the header
    /// is sealed), then every remaining check of `validate_abi` on the sealed
    /// words: header, ticket, sun, grid, flags, columns, each entry's shape
    /// and values, row masks, near, aux, summary tiles. The duplicate-slot
    /// check of `validate_abi` is the one thing not repeated, and its bitmap
    /// is not created: `seal_claims` has just proven it on the same words.
    /// Returns the number of pages. On an error after the seal step the
    /// header is sealed but the directory is invalid: drop it, as after a
    /// failed `validate_abi` today. In every error case `bits` is void.
    pub fn seal_validated(
        &mut self,
        pool_words: usize,
        sun: V,
        ticket: Ticket,
        abi: u32,
        bits: &mut [u64],
    ) -> Result<u32, Fault> {
        let used = self.seal_claims(pool_words, bits)?;
        DirBuf::validate_gate(&self.words, pool_words, sun, ticket, abi, true)?;
        Ok(used)
    }
}
/// `named_slots` without a vector: calls `f` with every named slot in coarse
/// order and returns how many. The whole table is checked before the first
/// call, so on an error (`Fault::Pool` for a page number above the capacity,
/// `Fault::Size` for a truncated table) `f` was never called.
pub fn each_named(words: &[u32], f: &mut dyn FnMut(u32)) -> Result<u32, Fault> {
    let table = coarse_table(words)?;
    let cap = words[H_PAGE_CAP];
    if cap > SLOT_LIMIT {
        return Err(Fault::Pool);
    }
    if table
        .chunks_exact(COARSE_WORDS)
        .any(|e| e[2] & PAGE_MASK > cap)
    {
        return Err(Fault::Pool);
    }
    let mut n = 0u32;
    for e in table.chunks_exact(COARSE_WORDS) {
        let page = e[2] & PAGE_MASK;
        if page != 0 {
            f(page - 1);
            n = n.saturating_add(1);
        }
    }
    Ok(n)
}
impl<'a> DirtyCursor<'a> {
    /// R14: how many maximal runs remain from the cursor's position, what a
    /// caller would get by taking every `peek` whole. Read-only; lets a list
    /// of strips be reserved once instead of growing.
    pub fn runs_left(&self) -> usize {
        let mut c = DirtyCursor {
            ids: self.ids,
            cw: self.cw,
            ch: self.ch,
            at: self.at,
        };
        let mut n = 0usize;
        while let Some(run) = c.peek() {
            c.at += run.len() as usize;
            n += 1;
        }
        n
    }
}

/// CANDIDATE, not a replacement for `invalidate_cursor` and called by nothing.
/// The same checks and the same withdrawal order, but each old slot is handed
/// to `sink` instead of being pushed to a vector. The sink runs while the
/// withdrawal is in progress: it must not read or write this directory and
/// must not fail. Whoever adopts it has to prove that for their sink.
pub fn invalidate_cursor_with(
    dir: &mut DirBuf,
    cursor: &DirtyCursor<'_>,
    sink: &mut dyn FnMut(u32),
) -> Result<u32, Fault> {
    dir_shape(dir)?;
    if cursor.grid() != dir.coarse_grid() {
        return Err(Fault::Grid);
    }
    if cursor.consumed() != 0 {
        return Err(Fault::Check);
    }
    // The loop of `retire_sorted`, repeated here so that the function S6
    // calls today stays byte for byte what it was. Keep the two in step.
    let cw = dir.words[H_CW];
    let cap = dir.words[H_PAGE_CAP];
    let mut last_tile = None;
    let mut slots = 0u32;
    for id in cursor.ids() {
        let ci = *id as usize;
        let (x, y) = (*id % cw, *id / cw);
        let tile = (x >> SUPER_SHIFT, y >> SUPER_SHIFT);
        if last_tile != Some(tile) {
            let cell = Rect {
                x0: x,
                y0: y,
                x1: x + 1,
                y1: y + 1,
            };
            write_super(dir, cell, true);
            last_tile = Some(tile);
        }
        let page = dir.get(ci).page;
        dir.set(ci, Coarse::UNKNOWN);
        dir.set_near(ci, 0);
        dir.set_aux(ci, [0; AUX_WORDS]);
        if page != 0 && page <= cap {
            sink(page - 1);
            slots += 1;
        }
    }
    Ok(slots)
}

// ---- R15: one checked, allocation-free budget entry -------------------------
//
// One direction, one DIR, one pool, asked before anything is allocated. It
// reuses `dir_items` and `tail_words` (R14), `SLOT_LIMIT` (R12) and the very
// legality functions of the builder. How many copies exist (ring, staged,
// both directions) is the owner's multiplier. Fixed 132-word pages only.

/// Pages up to which `validate_abi` keeps its slot bitmap on the stack.
const SEEN_STACK_PAGES: usize = 16384;
/// The buffer really bound for a pool of zero pages.
pub const POOL_PLACEHOLDER_BYTES: u64 = 16;

/// What a builder is about to allocate for one direction. Plain data.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct BudgetAsk {
    /// Fine grid, both axes multiples of 8, coarse axes 1..=2048.
    pub grid: [u32; 2],
    /// `FLAG_UPPER`, optionally with `FLAG_LOWER`.
    pub flags: u32,
    /// `COL_*` request bits.
    pub columns: u32,
    /// `MAGIC` or `MAGIC_ROWS`. `MAGIC` must not come with `COL_ROWS`.
    pub abi: u32,
    /// Slots of the one pool. Zero is legal.
    pub page_cap: u32,
    /// Granule in bytes of the buffers really bound: a power of two, >= 4.
    pub align: u32,
    /// Whole-pool mode keeps a CPU mirror of the pool; direct mode does not.
    pub mirrored: bool,
}
/// The answer, item by item. A field ending in `_words` counts u32 words, one
/// ending in `_bytes` counts bytes. Logical = declared size; bound = rounded
/// up to the granule, with the placeholder for a pool of zero pages.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct BudgetItems {
    /// One DIR in logical bytes, item by item.
    pub dir: DirItems,
    /// Words of the tail columns, the number `PeakInput::columns_words` wants.
    pub tail_words: usize,
    /// Logical words of one DIR, the length of `DirBuf::words`.
    pub dir_words: u32,
    pub dir_bound_bytes: u64,
    /// `page_cap * 132`.
    pub pool_words: u32,
    /// `page_cap * 528`, zero for zero pages.
    pub pool_bytes: u64,
    pub pool_bound_bytes: u64,
    /// CPU mirror of the pool in whole-pool mode, zero in direct mode.
    pub mirror_bytes: u64,
    /// `PoolBuf::free` in whole-pool mode, 4 bytes per slot; zero in direct mode.
    pub mirror_free_bytes: u64,
}
impl BudgetItems {
    /// One DIR, logical bytes.
    pub fn dir_bytes(&self) -> Option<u64> {
        self.dir.total()
    }
    /// One bound DIR plus the bound pool.
    pub fn gpu_bytes(&self) -> Option<u64> {
        self.dir_bound_bytes.checked_add(self.pool_bound_bytes)
    }
    /// One CPU copy of the DIR plus the mirror and its free list.
    pub fn cpu_bytes(&self) -> Option<u64> {
        self.dir
            .total()?
            .checked_add(self.mirror_bytes)?
            .checked_add(self.mirror_free_bytes)
    }
    /// `frame[2]` and `frame[3]` for buffers of exactly the bound sizes.
    pub fn frame_words(&self) -> Option<[u32; 2]> {
        Some([
            u32::try_from(self.dir_bound_bytes / 4).ok()?,
            u32::try_from(self.pool_bound_bytes / 4).ok()?,
        ])
    }
}
/// `align` must be a power of two.
fn align_up(bytes: u64, align: u64) -> Option<u64> {
    Some(bytes.checked_add(align - 1)? & !(align - 1))
}
/// The one budget entry. Allocates nothing and touches no buffer.
/// `Fault::Check`: illegal flags or columns, by the builder's own rules.
/// `Fault::Magic`: an unknown ABI, or `MAGIC` together with `COL_ROWS`
/// (`MAGIC_ROWS` without the bit is accepted, as `DirBuf::with_abi` does).
/// `Fault::Pool`: a capacity above `SLOT_LIMIT`. `Fault::Budget`: a granule
/// that is not a power of two or below 4. `Fault::Grid`: an illegal grid.
/// `Fault::Size`: any overflow.
pub fn budget_items(ask: &BudgetAsk) -> Result<BudgetItems, Fault> {
    if !flags_legal(ask.flags) || !columns_legal(ask.flags, ask.columns) {
        return Err(Fault::Check);
    }
    if !abi_known(ask.abi) || (ask.abi == MAGIC && ask.columns & COL_ROWS != 0) {
        return Err(Fault::Magic);
    }
    if ask.page_cap > SLOT_LIMIT {
        return Err(Fault::Pool);
    }
    if ask.align < 4 || !ask.align.is_power_of_two() {
        return Err(Fault::Budget);
    }
    let dir = dir_items(ask.grid, ask.columns).ok_or(Fault::Grid)?;
    let tail = tail_words(ask.grid, ask.columns).ok_or(Fault::Size)?;
    let dir_bytes = dir.total().ok_or(Fault::Size)?;
    let dir_words = u32::try_from(dir_bytes / 4).map_err(|_| Fault::Size)?;
    let align = ask.align as u64;
    let dir_bound_bytes = align_up(dir_bytes, align).ok_or(Fault::Size)?;
    let pool_words = ask
        .page_cap
        .checked_mul(PAGE_WORDS as u32)
        .ok_or(Fault::Size)?;
    let pool_bytes = ask.page_cap as u64 * PAGE_BYTES as u64;
    let pool_bound_bytes =
        align_up(pool_bytes.max(POOL_PLACEHOLDER_BYTES), align).ok_or(Fault::Size)?;
    let (mirror_bytes, mirror_free_bytes) = if ask.mirrored {
        (pool_bytes, 4 * ask.page_cap as u64)
    } else {
        (0, 0)
    };
    Ok(BudgetItems {
        dir,
        tail_words: tail,
        dir_words,
        dir_bound_bytes,
        pool_words,
        pool_bytes,
        pool_bound_bytes,
        mirror_bytes,
        mirror_free_bytes,
    })
}
/// After allocating: the two buffers really obtained, in BYTES, against the
/// budget. Returns the two word counts for the frame. `Fault::Size`: a size
/// that is not a multiple of 4, a DIR buffer shorter than the logical DIR (a
/// word count passed as bytes lands here, being four times too small), or a
/// word count beyond u32. `Fault::Pool`: a pool buffer shorter than the
/// logical pool or than the placeholder.
pub fn budget_bound(
    items: &BudgetItems,
    dir_bound_bytes: u64,
    pool_bound_bytes: u64,
) -> Result<[u32; 2], Fault> {
    if dir_bound_bytes % 4 != 0 || pool_bound_bytes % 4 != 0 {
        return Err(Fault::Size);
    }
    let dir_bytes = items.dir.total().ok_or(Fault::Size)?;
    if dir_bound_bytes < dir_bytes {
        return Err(Fault::Size);
    }
    if pool_bound_bytes < items.pool_bytes.max(POOL_PLACEHOLDER_BYTES) {
        return Err(Fault::Pool);
    }
    Ok([
        u32::try_from(dir_bound_bytes / 4).map_err(|_| Fault::Size)?,
        u32::try_from(pool_bound_bytes / 4).map_err(|_| Fault::Size)?,
    ])
}

// ---- R16: the budget entry on P2's real arithmetic, and after the build -----
//
// Additions only. `budget_items` and `budget_bound` are exactly what they were
// in R15. Nothing here takes a mutable directory, pool or sink: a refusal
// cannot touch anything, published or private, and allocates nothing.

/// P2's rounding: a granule of 0 or 1 means none, otherwise up to the next
/// multiple (no power of two required). The result must still be a multiple
/// of 4, because buffers are bound in u32 words: `Fault::Budget` otherwise.
/// `Fault::Size` on overflow.
fn round_multiple(bytes: u64, align: u64) -> Result<u64, Fault> {
    let r = if align <= 1 {
        bytes
    } else {
        bytes.div_ceil(align).checked_mul(align).ok_or(Fault::Size)?
    };
    if r % 4 != 0 {
        return Err(Fault::Budget);
    }
    Ok(r)
}
/// `budget_items` with the granule P2 really uses (`Overheads::gpu_align`, a
/// u64 where 0 or 1 mean no rounding and any multiple is allowed) instead of
/// `ask.align`, which is ignored here. Every legality check and every logical
/// item is that of `budget_items`; only the two bound sizes are rounded this
/// way: the DIR from its logical bytes, the pool from `max(16, logical)`.
pub fn budget_items_aligned(ask: &BudgetAsk, gpu_align: u64) -> Result<BudgetItems, Fault> {
    // With a granule of 4 the strict entry rounds nothing: every logical size
    // is a multiple of 4 already. The bound fields then hold the unrounded
    // values, which are rounded once, here.
    let mut items = budget_items(&BudgetAsk { align: 4, ..*ask })?;
    items.dir_bound_bytes = round_multiple(items.dir_bound_bytes, gpu_align)?;
    items.pool_bound_bytes = round_multiple(items.pool_bound_bytes, gpu_align)?;
    Ok(items)
}
impl BudgetItems {
    /// After allocating: the same items with the two bound sizes replaced by
    /// the bytes really obtained, once they pass every check of
    /// `budget_bound`. An allocator that hands out more than was asked is
    /// accepted and charged in full. The logical items do not change.
    pub fn rebound(
        &self,
        dir_bound_bytes: u64,
        pool_bound_bytes: u64,
    ) -> Result<BudgetItems, Fault> {
        budget_bound(self, dir_bound_bytes, pool_bound_bytes)?;
        Ok(BudgetItems {
            dir_bound_bytes,
            pool_bound_bytes,
            ..*self
        })
    }
    /// Bound minus logical bytes of DIR and pool together: what rounding, the
    /// placeholder and any over-allocation cost. None when a bound size is
    /// below its logical size or on overflow.
    pub fn excess_bytes(&self) -> Option<u64> {
        let dir = self.dir_bound_bytes.checked_sub(self.dir.total()?)?;
        let pool = self.pool_bound_bytes.checked_sub(self.pool_bytes)?;
        dir.checked_add(pool)
    }
}
/// After building: is this directory the one the budget was computed for.
/// Read-only, shape only, no substitute for `validate_abi`. Returns the
/// unrounded items of `ask` on success.
/// `Fault::Magic`: another ABI than asked. `Fault::Grid`: another grid.
/// `Fault::Check`: a tail column present or absent against the ask, another
/// aux mode, other flags. `Fault::Pool`: another capacity. `Fault::Size`: a
/// truncated header or a length other than the logical DIR words. Any fault
/// of `budget_items` for the ask itself comes first.
pub fn budget_check(ask: &BudgetAsk, words: &[u32]) -> Result<BudgetItems, Fault> {
    let items = budget_items_aligned(ask, 0)?;
    if words.len() < HEAD_WORDS {
        return Err(Fault::Size);
    }
    if words[H_MAGIC] != ask.abi {
        return Err(Fault::Magic);
    }
    let coarse = [ask.grid[0] >> PAGE_SHIFT, ask.grid[1] >> PAGE_SHIFT];
    if [words[H_CW], words[H_CH]] != coarse {
        return Err(Fault::Grid);
    }
    // The aux mode word as the builder writes it for these request bits.
    let mode = if ask.columns & COL_AUX_EMPTY != 0 {
        AUX_EMPTY
    } else if ask.columns & COL_AUX_COVER != 0 {
        AUX_COVER
    } else {
        0
    };
    let solo = if mode != 0 && ask.columns & COL_AUX_SOLO != 0 {
        AUX_SOLO
    } else {
        0
    };
    if dir_items_of(words)? != items.dir
        || words[H_AUX_MODE] != (mode | solo)
        || words[H_FLAGS] != ask.flags
    {
        return Err(Fault::Check);
    }
    if words[H_PAGE_CAP] != ask.page_cap {
        return Err(Fault::Pool);
    }
    if words.len() != items.dir_words as usize {
        return Err(Fault::Size);
    }
    Ok(items)
}
/// `claimed` that takes back an older bitmap and reuses its storage: the same
/// bits and the same faults, and no allocation when the storage is large
/// enough. Pass `Vec::new()` the first time. On an error the old bitmap is
/// dropped with it. A by-value wrapper of `claimed_into`.
pub fn claimed_reusing(words: &[u32], old: Vec<u64>) -> Result<Vec<u64>, Fault> {
    let mut held = old;
    claimed_into(words, &mut held)?;
    Ok(held)
}

// ---- R17: the allocation `validate_abi` makes that no budget item covers ----

/// Heap bytes one call of `validate_abi` / `DirBuf::check` holds while it
/// runs, for a directory of this capacity: zero up to `SEEN_STACK_PAGES`
/// pages (the bitmap is on the stack, 2 KiB), `4 * ceil(page_cap / 32)`
/// above. Freed when the call returns. Not part of `BudgetItems` and not the
/// claim bitmap (`8 * claim_words(page_cap)`), which is a different one.
pub fn validate_scratch_bytes(page_cap: u32) -> u64 {
    if page_cap as usize <= SEEN_STACK_PAGES {
        0
    } else {
        4 * ((page_cap as u64 + 31) / 32)
    }
}

// ---- R20: a commit never panics on a short table; a read-only whole gate ----

/// R20 (N07-R5-06): `DirBuf::words` is a public vector, so every commit first
/// makes sure it is a complete directory: a whole header, a legal grid, the
/// coarse table where the header says, each tail column that exists exactly
/// behind the previous one, and a total length that is their sum. Anything
/// else is `Fault::Grid` and nothing was read beyond the header or written.
fn dir_shape(dir: &DirBuf) -> Result<(), Fault> {
    let w = &dir.words;
    if w.len() < HEAD_WORDS {
        return Err(Fault::Grid);
    }
    let (cw, ch) = (w[H_CW], w[H_CH]);
    if cw == 0 || ch == 0 || cw > COARSE_AXIS_MAX || ch > COARSE_AXIS_MAX {
        return Err(Fault::Grid);
    }
    let cells = cw as usize * ch as usize;
    let mut next = HEAD_WORDS + COARSE_WORDS * cells;
    if w[H_DIR_WORDS] as usize != next {
        return Err(Fault::Grid);
    }
    let near = w[H_NEAR_BASE] as usize;
    if near != 0 {
        if near != next {
            return Err(Fault::Grid);
        }
        next += cells;
    }
    let aux = w[H_AUX_BASE] as usize;
    if aux != 0 {
        if aux != next {
            return Err(Fault::Grid);
        }
        next += AUX_WORDS * cells;
    }
    let sup = w[H_SUPER_BASE] as usize;
    if sup != 0 {
        if sup != next {
            return Err(Fault::Grid);
        }
        let [mw, mh] = super_grid(cw, ch);
        next += SUPER_WORDS * mw as usize * mh as usize;
    }
    if w.len() != next {
        return Err(Fault::Grid);
    }
    Ok(())
}
impl DirBuf {
    /// R20: every read-only check in one call, for a step that must not
    /// change anything, such as the CPU-only precheck of a first build under
    /// frame serial 0. `validate_abi` against the pool words of `frame`, then
    /// `frame_fits_abi` (`Fault::Size` when it does not fit), then, when a
    /// CPU mirror of the pool is given (whole-pool mode), `pages_intact`.
    /// It takes `&self`: no header is sealed, no bitmap consumed, no word
    /// written. It certifies nothing: whether the table may be bound, shown
    /// or counted towards a watermark is decided elsewhere. `ticket` is the
    /// S6 ticket and must be live as always; the frame serial is not a
    /// ticket and is not seen here.
    pub fn precheck(
        &self,
        pool: Option<&[u32]>,
        frame: [u32; 4],
        sun: V,
        ticket: Ticket,
        abi: u32,
    ) -> Result<(), Fault> {
        DirBuf::validate_abi(&self.words, frame[3] as usize, sun, ticket, abi)?;
        if !frame_fits_abi(&self.words, frame, abi) {
            return Err(Fault::Size);
        }
        if let Some(mirror) = pool {
            pages_intact(&self.words, mirror)?;
        }
        Ok(())
    }
    /// R23: `precheck` for a caller that holds only the frame and the ABI,
    /// as P2 does where it certifies a ring entry under frame serial 0: the
    /// ticket is the frame's (`frame[0]`, `frame[1]`) and the sun is the one
    /// stored in this very table. So this proves the table is well formed
    /// and consistent with itself and with the bound lengths; that its sun
    /// is the sun of the current frame is NOT checked here and stays with
    /// the frame gate. Read-only like `precheck`: `&self`, nothing sealed,
    /// nothing consumed, nothing written. `Fault::Size` for a truncated
    /// header.
    pub fn precheck_frame(
        &self,
        pool: Option<&[u32]>,
        frame: [u32; 4],
        abi: u32,
    ) -> Result<(), Fault> {
        if self.words.len() < HEAD_WORDS {
            return Err(Fault::Size);
        }
        let sun = [
            fl(self.words[H_SUN]),
            fl(self.words[H_SUN + 1]),
            fl(self.words[H_SUN + 2]),
        ];
        let ticket = Ticket {
            snapshot: frame[0],
            epoch: frame[1],
        };
        self.precheck(pool, frame, sun, ticket, abi)
    }
}

// R3 to R27: written by hand, never formatted, compiled or run. Only the R1
// file ever ran tests (its own nine). Treat everything below as unverified.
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
        // R22: under this day sun only the empty mask is legal. The cover
        // mask is exercised under a dusk sun in `r22_mask_kind_follows_the_sun`.
        for columns in [COL_AUX_EMPTY] {
            for cap in [8, 1, 0] {
                let (dir, pool, _) = build_with([16, 16], cap, columns, &hi, &lo, None);
                assert_eq!(DirBuf::validate(&dir.words, pool.words.len(), S, T), Ok(()));
                sound([16, 16], &dir, &pool, &hi, &lo);
            }
        }
        // R3: the mask exists only beside an allocated, fully valid page.
        // Without a page there is no aux entry and therefore no claim.
        // R22: under this day sun only the empty mask is legal. The cover
        // mask is exercised under a dusk sun in `r22_mask_kind_follows_the_sun`.
        for columns in [COL_AUX_EMPTY] {
            let (dir, pool, _) = build_with([16, 16], 0, columns, &hi, &lo, None);
            let base = dir.words[H_AUX_BASE] as usize;
            assert!(dir.words[base..].iter().all(|x| *x == 0));
            assert_eq!(ask(&dir, &pool, at(1, 9, 0.0)), 0);
            assert_eq!(ask(&dir, &pool, at(5, 9, 0.0)), 0);
        }
        // An infinite or out-of-domain aux value never passes the gate.
        let (dir, pool, _) = build_with([16, 16], 8, COL_AUX_EMPTY, &hi, &lo, None);
        let at2 = dir.words[H_AUX_BASE] as usize + AUX_WORDS * 2;
        for (word, bits) in [(0, INF_BITS), (0, NEG_INF_BITS), (1, INF_BITS), (0, 70000.0f32.to_bits())] {
            let mut d = DirBuf { words: dir.words.clone() };
            d.words[at2 + word] = bits;
            d.seal_header();
            assert_eq!(DirBuf::validate(&d.words, pool.words.len(), S, T), Err(Fault::Check));
        }
    }

    #[test]
    fn super_summary_equals_coarse() {
        let (hi, lo) = scene();
        for cap in [8, 1, 0] {
            let (dir, pool, _) = build_with([16, 16], cap, COL_SUPER, &hi, &lo, None);
            assert_eq!(DirBuf::validate(&dir.words, pool.words.len(), S, T), Ok(()));
            // One 4x4 tile covers the 2x2 coarse grid.
            let base = dir.words[H_SUPER_BASE] as usize;
            assert_eq!(dir.words.len(), base + SUPER_WORDS);
            assert_eq!(dir.words[base..], super_reduce(&dir.words, 0, 0));
            sound([16, 16], &dir, &pool, &hi, &lo);
            // Same answers as the table without the column.
            let (plain, pool2, _) = build([16, 16], cap, &hi, &lo);
            for y in 0..16 {
                for x in 0..16 {
                    for z in ZS {
                        assert_eq!(ask(&dir, &pool, at(x, y, z)), ask(&plain, &pool2, at(x, y, z)));
                    }
                }
            }
        }
        let (dir, mut pool, _) = build_with([16, 16], 8, COL_SUPER, &hi, &lo, None);
        let base = dir.words[H_SUPER_BASE] as usize;
        // State map: cell 0 empty, 1 cover, 2 upper, 3 upper.
        assert_eq!(dir.words[base + 2], 1 | 3 << 2 | 2 << 8 | 2 << 10);
        assert_eq!(dir.words[base], 18.0f32.to_bits());
        assert_eq!(dir.words[base + 1], 5.0f32.to_bits());
        assert_eq!(dir.words[base + 3], 10.0f32.to_bits());
        // A stale or forged summary is refused before it can reach a shader.
        for (word, bits) in [(2, 3u32 | 3 << 2 | 3 << 8 | 3 << 10), (1, 9.0f32.to_bits()), (3, 6.0f32.to_bits()), (0, 1.0f32.to_bits())] {
            let mut d = DirBuf { words: dir.words.clone() };
            d.words[base + word] = bits;
            d.seal_header();
            assert_eq!(DirBuf::validate(&d.words, pool.words.len(), S, T), Err(Fault::Check));
        }
        // Changing a coarse entry without touching its tile is caught too.
        let mut d = DirBuf { words: dir.words.clone() };
        d.set(1, Coarse::UNKNOWN);
        d.seal_header();
        assert_eq!(DirBuf::validate(&d.words, pool.words.len(), S, T), Err(Fault::Check));
        // invalidate clears the whole tile, a commit rebuilds it from the table.
        let t2 = Ticket { snapshot: 8, epoch: 2 };
        let mut next = dir.fork(8, 2).unwrap();
        let mut retired = Vec::new();
        invalidate(&mut next, Rect { x0: 4, y0: 8, x1: 8, y1: 16 }, &mut retired);
        next.seal_header();
        assert_eq!(next.words[base..], [0; SUPER_WORDS]);
        assert_eq!(DirBuf::validate(&next.words, pool.words.len(), S, t2), Ok(()));
        assert_eq!(ask(&next, &pool, at(9, 1, 0.0)), 2);
        assert_eq!(ask(&next, &pool, at(5, 9, 0.0)), 0);
        let mut dirty = Dirty::default();
        let (h2, l2) = (vec![EMPTY[0]; 64], vec![EMPTY[1]; 64]);
        let strip = Rect { x0: 0, y0: 8, x1: 8, y1: 16 };
        commit_strip(t2, strip, &h2, &l2, &mut next, &mut pool, &Policy::default(), &mut dirty).unwrap();
        next.seal_header();
        assert_eq!(next.words[base + 2], 1 | 3 << 2 | 1 << 8 | 2 << 10);
        assert_eq!(DirBuf::validate(&next.words, pool.words.len(), S, t2), Ok(()));
        assert_eq!(ask(&next, &pool, at(5, 9, 0.0)), 1);
    }

    #[test]
    fn r4_gates() {
        // Sun: positive normal y only, no subnormal component.
        assert!(sun_ok(S));
        assert_eq!(is_day(S), Some(true));
        assert_eq!(is_day([0.0, 0.4, 0.9165151]), Some(false));
        for bad in [
            [0.0, 0.0, 1.0],
            [0.0, -0.5, 0.8660254],
            [0.0, f32::from_bits(1), 1.0],
            [0.0, f32::NAN, 1.0],
            [0.0, f32::INFINITY, 0.0],
            [f32::from_bits(5), 0.5, 0.8660254],
            [0.8660254, 0.5, f32::NAN],
        ] {
            assert!(!sun_ok(bad));
            assert_eq!(is_day(bad), None);
        }
        // Zero fill is never a proof.
        assert!(zero_pair(0.0, -0.0));
        assert_eq!(classify([0.0, 0.0], -5.0), 0);
        assert_eq!(classify([0.0, EMPTY[1]], 5.0), 1);
        // A fine lower bound of -inf falls back, even where the upper bound
        // alone would have been lit. Cell (9, 9): page of coarse cell 3, k = 9.
        let (hi, lo) = scene();
        let (dir, pool, _) = build([16, 16], 8, &hi, &lo);
        let e = dir.get(3);
        let cell = (e.page as usize - 1) * PAGE_WORDS + PAGE_HEAD_WORDS + 2 * 9;
        let mut p = PoolBuf {
            words: pool.words.clone(),
            free: vec![],
            next_code: 99,
        };
        assert_eq!(ask(&dir, &p, at(9, 9, 11.6)), 1);
        assert_eq!(ask(&dir, &p, at(9, 9, 0.0)), 2);
        p.words[cell + 1] = NEG_INF_BITS;
        assert_eq!(ask(&dir, &p, at(9, 9, 11.6)), 0);
        assert_eq!(ask(&dir, &p, at(9, 9, 0.0)), 0);
        // encode_page: a zero code or a wrong length writes nothing.
        let mut page = [7u32; PAGE_WORDS];
        assert!(!encode_page(&mut page, 0, 1, !0, &[1.0; 64], &[0.5; 64]));
        assert!(!encode_page(&mut page[..100], 3, 1, !0, &[1.0; 64], &[0.5; 64]));
        assert!(page.iter().all(|x| *x == 7));
        assert!(encode_page(&mut page, 3, 9, !0, &[1.0; 64], &[0.5; 64]));
        assert_eq!((page[0], page[1], page[2], page[3]), (3, 9, !0, !0));
        let mut ledger = PoolBuf::new(1).unwrap();
        ledger.next_code = 0;
        assert_eq!(ledger.take_code(), 1);
        assert_eq!(ledger.take_code(), 2);
    }

    #[test]
    fn aux_solo_is_not_a_dropped_page() {
        let (hi, lo) = scene();
        let v = view([16, 16]);
        // A policy that never asks for a page: every whole entry may keep its mask.
        let never = Policy {
            min_gain: f32::INFINITY,
        };
        // R22: the cover kind moved to `r22_mask_kind_follows_the_sun`, it is
        // not legal under this day sun any more.
        let kinds = [(COL_AUX_EMPTY | COL_AUX_SOLO, AUX_EMPTY | AUX_SOLO)];
        for (columns, mode) in kinds {
            let mut dir = DirBuf::with_columns(&v, T, 0, 3, columns).unwrap();
            let mut pool = PoolBuf::new(0).unwrap();
            let mut dirty = Dirty::default();
            commit_strip(T, v.whole(), &hi, &lo, &mut dir, &mut pool, &never, &mut dirty).unwrap();
            dir.seal_header();
            assert_eq!(dir.words[H_AUX_MODE], mode);
            assert_eq!(dirty.dropped, 0);
            assert_eq!(DirBuf::validate(&dir.words, 0, S, T), Ok(()));
            sound([16, 16], &dir, &pool, &hi, &lo);
            let a = dir.words[H_AUX_BASE] as usize + AUX_WORDS * 2;
            assert!(dir.words[a..a + AUX_WORDS].iter().any(|x| *x != 0));
            // Day: an empty cell of the mixed entry. Dusk: a covered one.
            let lit = ask(&dir, &pool, at(1, 9, 0.0));
            let dark = ask(&dir, &pool, at(5, 9, 0.0));
            assert_eq!((lit, dark), if mode & 3 == AUX_EMPTY { (1, 0) } else { (0, 2) });
        }
        // A page the budget refused keeps zeros, with or without the modifier.
        let (lost, pool, d) = build_with([16, 16], 0, COL_AUX_EMPTY | COL_AUX_SOLO, &hi, &lo, None);
        assert_eq!(d.dropped, 2);
        let aux = |ci: usize| {
            let b = lost.words[H_AUX_BASE] as usize + AUX_WORDS * ci;
            lost.words[b..b + AUX_WORDS].to_vec()
        };
        assert_eq!(aux(2), vec![0; AUX_WORDS]);
        assert_eq!(aux(3), vec![0; AUX_WORDS]);
        assert!(aux(1).iter().any(|x| *x != 0));
        assert_eq!(ask(&lost, &pool, at(1, 9, 0.0)), 0);
        assert_eq!(DirBuf::validate(&lost.words, 0, S, T), Ok(()));
        // The modifier needs an aux column.
        assert_eq!(DirBuf::with_columns(&v, T, 0, 3, COL_AUX_SOLO).err(), Some(Fault::Check));
        // A page-less mask without the modifier is refused.
        let mut dir = DirBuf::with_columns(&v, T, 0, 3, COL_AUX_EMPTY | COL_AUX_SOLO).unwrap();
        let mut pool0 = PoolBuf::new(0).unwrap();
        let mut dirty = Dirty::default();
        commit_strip(T, v.whole(), &hi, &lo, &mut dir, &mut pool0, &never, &mut dirty).unwrap();
        dir.words[H_AUX_MODE] = AUX_EMPTY;
        dir.seal_header();
        assert_eq!(DirBuf::validate(&dir.words, 0, S, T), Err(Fault::Check));
    }

    /// A sink that records every call and fails on the n-th one (1 based, 0 = never).
    struct Flaky {
        ops: Vec<(usize, u32, usize)>,
        fail_at: usize,
    }
    impl PageSink for Flaky {
        fn sink_words(&self) -> usize {
            4 * PAGE_WORDS
        }
        fn put_code(&mut self, at: usize, code: u32) -> bool {
            self.ops.push((at, code, 0));
            self.ops.len() != self.fail_at
        }
        fn put_body(&mut self, at: usize, body: &[u32]) -> bool {
            self.ops.push((at, 0, body.len()));
            self.ops.len() != self.fail_at
        }
    }

    #[test]
    fn direct_page_writes() {
        // Extreme capacities are refused before any word is written.
        assert_eq!(page_at(0, 0, 1 << 20), None);
        assert_eq!(page_at(0, 1 << 24, usize::MAX), None);
        assert_eq!(page_at(4, 4, usize::MAX), None);
        assert_eq!(page_at(3, 4, 4 * PAGE_WORDS - 1), None);
        assert_eq!(page_at(3, 4, 4 * PAGE_WORDS), Some(3 * PAGE_WORDS));
        assert_eq!(page_at(3, 4, 4 * PAGE_WORDS + 37), Some(3 * PAGE_WORDS));
        let mut mem = vec![0xdead_beef_u32; 2 * PAGE_WORDS];
        let (h, l) = ([1.0f32; 64], [0.5f32; 64]);
        {
            let mut sink = SliceSink { words: &mut mem };
            assert!(!write_page_to(&mut sink, 2, 1, 0, 9, !0, &h, &l));
            assert!(!write_page_to(&mut sink, 2, 1, CODE_LIMIT, 9, !0, &h, &l));
            assert!(!write_page_to(&mut sink, 2, 2, 5, 9, !0, &h, &l));
            assert!(!write_page_to(&mut sink, 0, 0, 5, 9, !0, &h, &l));
        }
        assert!(mem.iter().all(|x| *x == 0xdead_beef));
        {
            let mut sink = SliceSink { words: &mut mem };
            assert!(write_page_to(&mut sink, 2, 1, 5, 9, !0, &h, &l));
        }
        // Word for word what the mirror path writes, and the other slot untouched.
        let mut pool = PoolBuf::new(2).unwrap();
        pool.next_code = 5;
        assert_eq!(pool.write(1, 9, !0, &h, &l), 5);
        assert_eq!(mem[PAGE_WORDS..], pool.words[PAGE_WORDS..]);
        assert!(mem[..PAGE_WORDS].iter().all(|x| *x == 0xdead_beef));
        // Revocation hides the private slot and reports what it could not reach.
        {
            let mut sink = SliceSink { words: &mut mem };
            assert_eq!(clear_private(&mut sink, 2, &[1, 7]), 1);
            assert_eq!(clear_private(&mut sink, 0, &[]), 0);
        }
        assert_eq!(mem[PAGE_WORDS], 0);
        assert_eq!(pool_cpu_bytes(16384, true, 1), 8_716_288);
        assert_eq!(pool_cpu_bytes(16384, false, 1), 528);
        // Order: hide, body, stamp last. A failure never leaves a stamp behind.
        let at = 2 * PAGE_WORDS;
        let run = |fail_at: usize| {
            let mut s = Flaky { ops: Vec::new(), fail_at };
            let ok = write_page_to(&mut s, 4, 2, 77, 9, !0, &h, &l);
            (ok, s.ops)
        };
        assert_eq!(run(0), (true, vec![(at, 0, 0), (at + 1, 0, PAGE_WORDS - 1), (at, 77, 0)]));
        assert_eq!(run(1), (false, vec![(at, 0, 0)]));
        assert_eq!(run(2), (false, vec![(at, 0, 0), (at + 1, 0, PAGE_WORDS - 1)]));
        assert_eq!(
            run(3),
            (false, vec![(at, 0, 0), (at + 1, 0, PAGE_WORDS - 1), (at, 77, 0), (at, 0, 0)])
        );
    }

    #[test]
    fn seam_callback() {
        let (hi, lo) = scene();
        let v = view([16, 16]);
        let fresh = || DirBuf::new(&v, 7, 1, 8, 3).unwrap();
        type Out = Result<Option<(u32, u32)>, Fault>;
        // Direct pages into caller memory through the callback.
        let mut mem = vec![0u32; 8 * PAGE_WORDS];
        let mut dir = fresh();
        let mut dirty = Dirty::default();
        let mut next = 0u32;
        {
            let mut sink = SliceSink { words: &mut mem };
            let mut write = |ci: u32, valid: u64, h: &[f32; PAGE_CELLS], l: &[f32; PAGE_CELLS]| -> Out {
                let slot = next;
                next += 1;
                if write_page_to(&mut sink, 8, slot, slot + 1, ci, valid, h, l) {
                    Ok(Some((slot + 1, slot + 1)))
                } else {
                    Err(Fault::Pool)
                }
            };
            commit_strip_with(T, v.whole(), &hi, &lo, None, &mut dir, &mut write, &Policy::default(), &mut dirty).unwrap();
        }
        dir.seal_header();
        // The direct path leaves the page record to the owner's ledger.
        assert!(dirty.pages.is_empty());
        assert_eq!(DirBuf::validate(&dir.words, mem.len(), S, T), Ok(()));
        // Same answers as the mirror path.
        let (plain, pool, _) = build([16, 16], 8, &hi, &lo);
        let f = [7, 1, dir.words.len() as u32, mem.len() as u32];
        for y in 0..16 {
            for x in 0..16 {
                for z in ZS {
                    let direct = query(&dir.words, &mem, f, at(x, y, z), S);
                    assert_eq!(direct, ask(&plain, &pool, at(x, y, z)));
                }
            }
        }
        // No free slot: the pages are not built, the coarse proofs survive.
        let mut dir = fresh();
        let mut dirty = Dirty::default();
        let mut none = |_: u32, _: u64, _: &[f32; PAGE_CELLS], _: &[f32; PAGE_CELLS]| -> Out { Ok(None) };
        commit_strip_with(T, v.whole(), &hi, &lo, None, &mut dir, &mut none, &Policy::default(), &mut dirty).unwrap();
        assert_eq!(dirty.dropped, 2);
        assert_eq!(dir.get(1).state(), State::Cover);
        assert_eq!((dir.get(2).state(), dir.get(2).page), (State::Upper, 0));
        // A failed write voids the whole candidate with the writer's own fault.
        let mut dir = fresh();
        let mut dirty = Dirty::default();
        let mut fail = |_: u32, _: u64, _: &[f32; PAGE_CELLS], _: &[f32; PAGE_CELLS]| -> Out { Err(Fault::Budget) };
        let r = commit_strip_with(T, v.whole(), &hi, &lo, None, &mut dir, &mut fail, &Policy::default(), &mut dirty);
        assert_eq!(r, Err(Fault::Budget));
        // A reference outside the capacity or a stamp outside its range breaks the contract.
        for bad in [(0u32, 1u32), (9, 1), (1, 0), (1, CODE_LIMIT)] {
            let mut dir = fresh();
            let mut dirty = Dirty::default();
            let mut breach = |_: u32, _: u64, _: &[f32; PAGE_CELLS], _: &[f32; PAGE_CELLS]| -> Out { Ok(Some(bad)) };
            let r = commit_strip_with(T, v.whole(), &hi, &lo, None, &mut dir, &mut breach, &Policy::default(), &mut dirty);
            assert_eq!(r, Err(Fault::Pool));
        }
    }

    #[test]
    fn row_mask_abi() {
        let (mut hi, mut lo) = scene();
        let v = view([16, 16]);
        // Coarse cell 2 (x < 8, y >= 8): make rows 0 and 5 of its page empty
        // and put one unknown cell into the otherwise empty row 6.
        for r in [0usize, 5, 6] {
            for x in 0..8 {
                hi[(8 + r) * 16 + x] = EMPTY[0];
                lo[(8 + r) * 16 + x] = EMPTY[1];
            }
        }
        // `clean` keeps row 6 wholly empty, `hi` gets an unknown cell there.
        let clean = hi.clone();
        hi[(8 + 6) * 16 + 3] = f32::NAN;
        let make = |h: &[f32], cap: u32, columns: u32| {
            let mut dir = DirBuf::with_columns(&v, T, cap, 3, columns).unwrap();
            let mut pool = PoolBuf::new(cap).unwrap();
            let mut dirty = Dirty::default();
            commit_strip(T, v.whole(), h, &lo, &mut dir, &mut pool, &Policy::default(), &mut dirty).unwrap();
            dir.seal_header();
            (dir, pool)
        };
        // Since R20 even a single unknown in a page suppresses all its row hints.
        let (mut partial, ppool) = make(&hi, 8, COL_ROWS);
        assert!(partial.get(2).partial());
        assert_eq!(partial.rows(2), 0);
        assert!(!partial.set_rows(2, 0b0010_0001));
        assert_eq!(DirBuf::validate_abi(&partial.words, ppool.words.len(), S, T, MAGIC_ROWS), Ok(()));
        let mut complete = clean.clone();
        complete[(8 + 6) * 16 + 3] = 10.0;
        let (rows, rpool) = make(&complete, 8, COL_ROWS);
        let (base, bpool) = make(&complete, 8, 0);
        assert_eq!((rows.abi(), base.abi()), (MAGIC_ROWS, MAGIC));
        // A request bit, not a column: same size, no tail.
        assert_eq!(rows.words.len(), base.words.len());
        assert_eq!(rows.words[H_TAIL_WORDS], 0);
        // Rows 0 and 5 are known empty. Row 6 has one finite upper bound.
        assert_eq!(rows.rows(2), 0b0010_0001);
        assert_eq!(base.rows(2), 0);
        assert_eq!(rows.rows(0), 0); // the wholly empty entry uses its state, not a mask
        assert_eq!(rows.get(2).page, base.get(2).page);
        assert!(rows.get(2).page != 0 && rows.get(2).page <= PAGE_MASK);
        let n = rpool.words.len();
        assert_eq!(DirBuf::validate_abi(&rows.words, n, S, T, MAGIC_ROWS), Ok(()));
        // Each ABI refuses the other one's table, and an unknown ABI refuses all.
        assert_eq!(DirBuf::validate(&rows.words, n, S, T), Err(Fault::Magic));
        assert_eq!(DirBuf::validate_abi(&base.words, n, S, T, MAGIC_ROWS), Err(Fault::Magic));
        assert_eq!(DirBuf::validate_abi(&rows.words, n, S, T, 5), Err(Fault::Magic));
        let f = [7, 1, rows.words.len() as u32, n as u32];
        assert_eq!(query(&rows.words, &rpool.words, f, at(1, 8, 0.0), S), -1);
        assert_eq!(query_abi(&base.words, &bpool.words, f, MAGIC_ROWS, at(1, 8, 0.0), S), -1);
        assert_eq!(query_abi(&rows.words, &rpool.words, f, 5, at(1, 8, 0.0), S), -1);
        // With pages present the mask changes no answer at all.
        for y in 0..16 {
            for x in 0..16 {
                for z in ZS {
                    let a = query_abi(&rows.words, &rpool.words, f, MAGIC_ROWS, at(x, y, z), S);
                    assert_eq!(a, ask(&base, &bpool, at(x, y, z)), "cell {x},{y} z {z}");
                }
            }
        }
        // A missing page is never read as empty. Built from `clean`: all 64
        // cells valid, the page was wanted and the budget refused it. The
        // entry keeps its coarse bound, the reference writer keeps no mask,
        // and every cell of it is ambiguous, the rows that were empty included.
        let (lean, lpool) = make(&clean, 0, COL_ROWS);
        assert_eq!((lean.get(2).state(), lean.get(2).page), (State::Upper, 0));
        assert_eq!(lean.rows(2), 0);
        let f0 = [7, 1, lean.words.len() as u32, 0];
        let q = |d: &DirBuf, x, y| query_abi(&d.words, &lpool.words, f0, MAGIC_ROWS, at(x, y, 0.0), S);
        assert_eq!((q(&lean, 1, 8), q(&lean, 6, 13), q(&lean, 1, 9), q(&lean, 5, 9)), (0, 0, 0, 0));
        assert_eq!(DirBuf::validate_abi(&lean.words, 0, S, T, MAGIC_ROWS), Ok(()));
        // R20 (N07-R6-06): a mask is legal only on a whole Upper entry that
        // names its page. The setter refuses a page-less entry, and a mask
        // forced onto one is refused by validation and lights nothing.
        // (Up to R19 the layout permitted it and the reader lit those rows.)
        let mut kept = DirBuf { words: lean.words.clone() };
        assert!(!kept.set_rows(2, 0b0110_0001));
        kept.words[HEAD_WORDS + COARSE_WORDS * 2 + 2] |= 0b0110_0001 << ROWS_SHIFT;
        kept.seal_header();
        let refused = DirBuf::validate_abi(&kept.words, 0, S, T, MAGIC_ROWS);
        assert_eq!(refused, Err(Fault::Check));
        assert_eq!((q(&kept, 1, 8), q(&kept, 6, 13), q(&kept, 3, 14)), (0, 0, 0));
        assert_eq!((q(&kept, 1, 9), q(&kept, 5, 9), q(&kept, 1, 10)), (0, 0, 0));
        // With an unknown cell and no page the whole entry is unknown: no mask.
        let (dark, _) = make(&hi, 0, COL_ROWS);
        assert_eq!((dark.get(2), dark.rows(2)), (Coarse::UNKNOWN, 0));
        // Malformed masks are refused: on an empty entry, all eight rows, or
        // any set high byte under the base ABI.
        let e2 = |ci: usize| HEAD_WORDS + COARSE_WORDS * ci + 2;
        for (ci, byte) in [(0usize, 1u32), (2, 0xff)] {
            let mut d = DirBuf { words: rows.words.clone() };
            d.words[e2(ci)] = (d.words[e2(ci)] & PAGE_MASK) | byte << ROWS_SHIFT;
            d.seal_header();
            assert_eq!(DirBuf::validate_abi(&d.words, n, S, T, MAGIC_ROWS), Err(Fault::Check));
        }
        let mut d = DirBuf { words: base.words.clone() };
        d.words[e2(2)] |= 1 << ROWS_SHIFT;
        d.seal_header();
        assert_eq!(DirBuf::validate(&d.words, n, S, T), Err(Fault::Check));
        assert_eq!(ask(&d, &bpool, at(1, 9, 0.0)), 0);
        // Accessors: `set` withdraws the mask, `set_rows` refuses what `validate` would.
        let mut d = DirBuf { words: rows.words.clone() };
        assert!(!d.set_rows(0, 1));
        assert!(!d.set_rows(2, 0xff));
        assert!(d.set_rows(2, 0b1000_0001));
        assert_eq!(d.rows(2), 0b1000_0001);
        let e = d.get(2);
        d.set(2, e);
        assert_eq!((d.rows(2), d.get(2)), (0, e));
        let mut b = DirBuf { words: base.words.clone() };
        assert!(!b.set_rows(2, 1));
        assert_eq!(rows.fork(8, 2).unwrap().abi(), MAGIC_ROWS);
        assert_eq!(empty_rows(!0, &[EMPTY[0]; 64]), 0xff);
        assert_eq!(empty_rows(!0 ^ 1, &[EMPTY[0]; 64]), 0xfe);
        assert_eq!(empty_rows(!0, &[1.0; 64]), 0);
    }

    #[test]
    fn direct_keeps_no_page_record() {
        let (hi, lo) = scene();
        let v = view([16, 16]);
        type Out = Result<Option<(u32, u32)>, Fault>;
        let mut none = |_: u32, _: u64, _: &[f32; PAGE_CELLS], _: &[f32; PAGE_CELLS]| -> Out { Ok(None) };
        // A candidate that already lists pages or retired slots is refused untouched.
        for (pages, retired) in [(vec![1u32], vec![]), (vec![], vec![2u32])] {
            let mut dir = DirBuf::new(&v, 7, 1, 8, 3).unwrap();
            let before = dir.words.clone();
            let mut dirty = Dirty {
                pages,
                retired,
                coarse: None,
                dropped: 0,
            };
            let r = commit_strip_with(T, v.whole(), &hi, &lo, None, &mut dir, &mut none, &Policy::default(), &mut dirty);
            assert_eq!(r, Err(Fault::Check));
            assert_eq!(dir.words, before);
        }
        // Rewriting an entry that still names a page is a breach in direct mode,
        // and still nothing is recorded.
        let (mut dir, _pool, _) = build([16, 16], 8, &hi, &lo);
        let mut dirty = Dirty::default();
        let r = commit_strip_with(T, v.whole(), &hi, &lo, None, &mut dir, &mut none, &Policy::default(), &mut dirty);
        assert_eq!(r, Err(Fault::Pool));
        assert!(dirty.pages.is_empty() && dirty.retired.is_empty());
        // The whole-pool path registers both lists, page by page.
        let (mut dir, mut pool, first) = build([16, 16], 8, &hi, &lo);
        assert_eq!((first.pages.len(), first.retired.len()), (2, 0));
        let mut dirty = Dirty::default();
        commit_strip(T, v.whole(), &hi, &lo, &mut dir, &mut pool, &Policy::default(), &mut dirty).unwrap();
        assert_eq!((dirty.pages.len(), dirty.retired.len()), (2, 2));
        // One encoder. A stamp outside its range encodes nothing, and a slot
        // outside the mirror returns the zero stamp instead of panicking.
        let (h, l) = ([1.0f32; 64], [0.5f32; 64]);
        assert_eq!(page_words(0, 1, !0, &h, &l), None);
        assert_eq!(page_words(CODE_LIMIT, 1, !0, &h, &l), None);
        let p = page_words(3, 9, 1 << 63 | 5, &h, &l).unwrap();
        assert_eq!((p[P_CODE], p[P_OWNER], p[P_VALID], p[P_VALID + 1]), (3, 9, 5, 1 << 31));
        assert_eq!((p[P_CELLS], p[P_CELLS + 1]), (1.0f32.to_bits(), 0.5f32.to_bits()));
        let mut small = PoolBuf::new(1).unwrap();
        assert_eq!(small.write(1, 0, !0, &h, &l), 0);
        assert_eq!(small.write(0, 0, !0, &h, &l), 1);
        assert_eq!(small.words[..], p_as(&small, 1, 0, !0, &h, &l)[..]);
    }
    fn p_as(_: &PoolBuf, code: u32, owner: u32, valid: u64, h: &[f32; 64], l: &[f32; 64]) -> [u32; PAGE_WORDS] {
        page_words(code, owner, valid, h, l).unwrap()
    }

    #[test]
    fn explicit_abi_everywhere() {
        let (hi, lo) = scene();
        let v = view([16, 16]);
        assert!(abi_known(MAGIC) && abi_known(MAGIC_ROWS) && !abi_known(0) && !abi_known(MAGIC + 2));
        assert_eq!((columns_abi(0), columns_abi(COL_NEAR | COL_ROWS)), (MAGIC, MAGIC_ROWS));
        assert_eq!(abi_agree(&[MAGIC_ROWS, MAGIC_ROWS, MAGIC_ROWS]), Some(MAGIC_ROWS));
        assert_eq!(abi_agree(&[MAGIC, MAGIC_ROWS]), None);
        assert_eq!(abi_agree(&[]), None);
        assert_eq!(abi_agree(&[5, 5]), None);
        // Construction: the header always carries exactly the requested ABI.
        assert_eq!(DirBuf::with_abi(&v, T, 8, 3, 0, MAGIC_ROWS).unwrap().abi(), MAGIC_ROWS);
        assert_eq!(DirBuf::with_abi(&v, T, 8, 3, COL_ROWS, MAGIC_ROWS).unwrap().abi(), MAGIC_ROWS);
        assert_eq!(DirBuf::with_abi(&v, T, 8, 3, 0, MAGIC).unwrap().abi(), MAGIC);
        assert_eq!(DirBuf::with_abi(&v, T, 8, 3, COL_ROWS, MAGIC).err(), Some(Fault::Magic));
        assert_eq!(DirBuf::with_abi(&v, T, 8, 3, 0, 5).err(), Some(Fault::Magic));
        // Every gate takes the ABI from the caller. The bare gates are base only.
        let mut rows = DirBuf::with_abi(&v, T, 8, 3, 0, MAGIC_ROWS).unwrap();
        let mut pool = PoolBuf::new(8).unwrap();
        let mut dirty = Dirty::default();
        commit_strip(T, v.whole(), &hi, &lo, &mut rows, &mut pool, &Policy::default(), &mut dirty).unwrap();
        rows.seal_header();
        let n = pool.words.len();
        let f = [7, 1, rows.words.len() as u32, n as u32];
        assert_eq!(rows.check(n, S, T, MAGIC_ROWS), Ok(()));
        assert_eq!(rows.check(n, S, T, MAGIC), Err(Fault::Magic));
        assert!(frame_fits_abi(&rows.words, f, MAGIC_ROWS));
        assert!(!frame_fits(&rows.words, f));
        assert!(!frame_fits_abi(&rows.words, f, MAGIC));
        assert!(!frame_fits_abi(&rows.words, f, 5));
        let (base, bpool, _) = build([16, 16], 8, &hi, &lo);
        let fb = frame(&base, &bpool);
        assert!(frame_fits(&base.words, fb) && frame_fits_abi(&base.words, fb, MAGIC));
        assert!(!frame_fits_abi(&base.words, fb, MAGIC_ROWS));
        // All sources must agree before anything is bound.
        assert_eq!(abi_agree(&[columns_abi(COL_ROWS), rows.abi(), MAGIC_ROWS]), Some(MAGIC_ROWS));
        assert_eq!(abi_agree(&[columns_abi(COL_ROWS), base.abi(), MAGIC_ROWS]), None);
        assert_eq!(abi_agree(&[columns_abi(COL_ROWS), rows.abi(), MAGIC]), None);
    }

    #[test]
    fn contracts_as_functions() {
        let (hi, lo) = scene();
        let v = view([16, 16]);
        let (dir, pool, _) = build([16, 16], 8, &hi, &lo);
        // Exclusive allocation inside one directory.
        let mut held = claimed(&dir.words).unwrap();
        assert_eq!(held, vec![0b11u64]);
        assert!(!claim(&mut held, 8, 0) && !claim(&mut held, 8, 1));
        assert!(claim(&mut held, 8, 5) && !claim(&mut held, 8, 5));
        assert!(!claim(&mut held, 8, 8));
        unclaim(&mut held, 5);
        assert!(claim(&mut held, 8, 5));
        let mut twice = DirBuf { words: dir.words.clone() };
        let e = twice.get(2);
        twice.set(
            1,
            Coarse {
                hi: 10.0,
                lo: f32::NEG_INFINITY,
                page: e.page,
                seal: State::Upper as u32 | 9 << 2,
            },
        );
        assert_eq!(claimed(&twice.words).err(), Some(Fault::Check));
        // A callback that hands out a slot the directory already holds is refused.
        type Out = Result<Option<(u32, u32)>, Fault>;
        let mut part = DirBuf::new(&v, 7, 1, 8, 3).unwrap();
        let mut dirty = Dirty::default();
        let mut same = |_: u32, _: u64, _: &[f32; PAGE_CELLS], _: &[f32; PAGE_CELLS]| -> Out { Ok(Some((1, 7))) };
        let r = commit_strip_with(T, v.whole(), &hi, &lo, None, &mut part, &mut same, &Policy::default(), &mut dirty);
        assert_eq!(r, Err(Fault::Pool));
        // Retirement of an entry, and when its slot may go back.
        assert!(names_slot(&dir.words, 0) && names_slot(&dir.words, 1) && !names_slot(&dir.words, 2));
        let mut next = dir.fork(8, 2).unwrap();
        assert_eq!(retire_entry(&mut next, 2), Some(0));
        assert_eq!(retire_entry(&mut next, 2), None);
        assert_eq!(retire_entry(&mut next, 99), None);
        assert_eq!(next.get(2), Coarse::UNKNOWN);
        next.seal_header();
        let t2 = Ticket { snapshot: 8, epoch: 2 };
        assert_eq!(DirBuf::validate(&next.words, pool.words.len(), S, t2), Ok(()));
        // The old generation still names the slot: not retirable until it is gone.
        assert!(!retirable(0, &[&dir.words[..], &next.words[..]]));
        assert!(retirable(0, &[&next.words[..]]));
        assert!(!retirable(1, &[&next.words[..]]));
        assert!(retirable(0, &[]));
        // Scrubbing rows: clears, never sets.
        let mut r = DirBuf::with_abi(&v, T, 8, 3, 0, MAGIC_ROWS).unwrap();
        let mut rp = PoolBuf::new(8).unwrap();
        let mut d = Dirty::default();
        commit_strip(T, v.whole(), &hi, &lo, &mut r, &mut rp, &Policy::default(), &mut d).unwrap();
        assert!(r.set_rows(2, 0b0000_0111));
        let mut cells = [10.0f32; 64];
        for cell in cells.iter_mut().take(16) {
            *cell = EMPTY[0]; // rows 0 and 1 are empty
        }
        assert!(rows_justified(0b11, !0, &cells) && !rows_justified(0b111, !0, &cells));
        assert!(!rows_justified(0b11, !0 ^ 1, &cells)); // one unknown cell voids row 0
        assert_eq!(scrub_rows(&mut r, 2, !0, &cells), 0b11);
        assert_eq!(r.rows(2), 0b11);
        assert!(drop_row(&mut r, 2, 0) && !drop_row(&mut r, 2, 0) && !drop_row(&mut r, 2, 8));
        assert_eq!(r.rows(2), 0b10);
        let page = r.get(2).page;
        r.clear_rows(2);
        assert_eq!((r.rows(2), r.get(2).page), (0, page));
        // Under the base ABI these do nothing.
        let mut b = DirBuf { words: dir.words.clone() };
        assert_eq!(scrub_rows(&mut b, 2, !0, &cells), 0);
        assert!(!drop_row(&mut b, 2, 0));
        b.clear_rows(2);
        assert_eq!(b.words, dir.words);
    }

    #[test]
    fn cluster_order_helpers() {
        let quad = (cluster_index(4, 6), cluster_index(5, 6), cluster_index(4, 7), cluster_index(5, 7));
        assert_eq!(quad, (0, 1, 2, 3));
        // Odd last row and column of a 3 x 3 grid.
        assert_eq!(cluster_members(1, 1, 3, 3), [Some(0), Some(1), Some(3), Some(4)]);
        assert_eq!(cluster_members(2, 0, 3, 3), [Some(2), None, Some(5), None]);
        assert_eq!(cluster_members(0, 2, 3, 3), [Some(6), Some(7), None, None]);
        assert_eq!(cluster_members(2, 2, 3, 3), [Some(8), None, None, None]);
        // Packed global indices for a ledger request, missing corners skipped.
        assert_eq!(cluster_cis(1, 1, 3, 3, 0b1011), ([0, 1, 4, 0], 3));
        assert_eq!(cluster_cis(2, 0, 3, 3, 0b1111), ([2, 5, 0, 0], 2));
        assert_eq!(cluster_cis(2, 2, 3, 3, 0b1110), ([0, 0, 0, 0], 0));
        // Runs: four pages, one page missing, a single page, none.
        let none = CLUSTER_NONE;
        assert_eq!(cluster_run(0b1111), ClusterRun { count: 4, offset: [0, 1, 2, 3] });
        assert_eq!(cluster_run(0b1011), ClusterRun { count: 3, offset: [0, 1, none, 2] });
        assert_eq!(cluster_run(0b0100), ClusterRun { count: 1, offset: [none, none, 0, none] });
        assert_eq!(cluster_run(0).count, 0);
        let run = cluster_run(0b1011);
        assert_eq!((cluster_slot(&run, 10, 16, 0), cluster_slot(&run, 10, 16, 3)), (Some(10), Some(12)));
        assert_eq!(cluster_slot(&run, 10, 16, 2), None);
        assert_eq!(cluster_slot(&run, 14, 16, 3), None); // 14 + 2 reaches the capacity
        assert_eq!(cluster_slot(&run, u32::MAX, u32::MAX, 3), None);
        assert_eq!(cluster_slot(&run, 0, 16, 4), None);
        assert_eq!(cluster_halves(0b1011), [0b0011, 0b1000]);
        // Placement: a full build runs, one rebuilt page never moves its neighbours.
        assert_eq!(cluster_placement(0b1111, 0b1111, true), Placement::Run(4));
        assert_eq!(cluster_placement(0b1011, 0b1011, true), Placement::Run(3));
        assert_eq!(cluster_placement(0b0100, 0b0100, true), Placement::Single);
        assert_eq!(cluster_placement(0b1111, 0b0010, true), Placement::Single);
        assert_eq!(cluster_placement(0b1111, 0b1111, false), Placement::Single);
        assert_eq!(cluster_placement(0b1111, 0, true), Placement::Keep);
        assert_eq!(cluster_placement(0, 0b1111, true), Placement::Keep);
        // Walk and rank are inverse and visit every cell once, odd edges included.
        for (w, h) in [(4u32, 4u32), (3, 3), (5, 2), (1, 1), (2, 7), (8, 8)] {
            let pages = Rect {
                x0: 6,
                y0: 10,
                x1: 6 + w,
                y1: 10 + h,
            };
            let mut seen = vec![false; (w * h) as usize];
            for n in 0..w * h {
                let (cx, cy) = cluster_walk(pages, n).unwrap();
                assert_eq!(cluster_rank(pages, cx, cy), Some(n));
                let i = ((cy - 10) * w + (cx - 6)) as usize;
                assert!(!seen[i]);
                seen[i] = true;
            }
            assert_eq!(cluster_walk(pages, w * h), None);
        }
        let p3 = Rect {
            x0: 0,
            y0: 0,
            x1: 3,
            y1: 3,
        };
        let order: Vec<(u32, u32)> = (0..9).map(|n| cluster_walk(p3, n).unwrap()).collect();
        let expect = vec![(0, 0), (1, 0), (0, 1), (1, 1), (2, 0), (2, 1), (0, 2), (1, 2), (2, 2)];
        assert_eq!(order, expect);
        // A rectangle that does not start on even coarse coordinates cuts clusters.
        let odd = Rect {
            x0: 1,
            y0: 0,
            x1: 4,
            y1: 3,
        };
        assert_eq!(cluster_walk(odd, 0), None);
        assert_eq!(cluster_rank(p3, 3, 0), None);
        // Whole-rectangle assignment: row major in, page numbers out, slots in cluster order.
        let wanted = [true, true, false, true, true, true, false, false, true];
        let mut out = [9u32; 9];
        assert_eq!(cluster_assign(p3, &wanted, 20, 64, &mut out), Some(6));
        assert_eq!(out, [21, 22, 0, 23, 24, 25, 0, 0, 26]);
        // Refusals leave `out` untouched.
        let mut keep = [7u32; 9];
        assert_eq!(cluster_assign(p3, &wanted, 60, 64, &mut keep), None); // 60 + 6 > 64
        assert_eq!(cluster_assign(p3, &wanted[..8], 0, 64, &mut keep), None);
        assert_eq!(cluster_assign(odd, &wanted, 0, 64, &mut keep), None);
        assert_eq!(keep, [7u32; 9]);
    }

    #[test]
    fn dirty_shards() {
        // 5 x 3 coarse grid. Dirty: row 0 cells 1, 2, 4; row 1 cells 0, 4; row 2 cell 3.
        let ids = [1u32, 2, 4, 5, 9, 13];
        assert_eq!(dirty_check(&ids, 5, 3), Ok(()));
        assert_eq!(dirty_check(&[2, 2], 5, 3), Err(Fault::Check));
        assert_eq!(dirty_check(&[3, 1], 5, 3), Err(Fault::Check));
        assert_eq!(dirty_check(&[15], 5, 3), Err(Fault::Check));
        assert_eq!(dirty_check(&[0], 0, 3), Err(Fault::Grid));
        assert_eq!(dirty_check(&[], 5, 3), Ok(()));
        // Runs never cross a row end: 4 ends row 0 and 5 starts row 1.
        let runs: Vec<PageRun> = dirty_runs(&ids, 5, 3).unwrap().collect();
        let r = |cy, x0, x1| PageRun { cy, x0, x1 };
        assert_eq!(runs, vec![r(0, 1, 3), r(0, 4, 5), r(1, 0, 1), r(1, 4, 5), r(2, 3, 4)]);
        assert_eq!(runs[0].len(), 2);
        let fine = Rect {
            x0: 8,
            y0: 0,
            x1: 24,
            y1: 8,
        };
        assert_eq!(runs[0].fine(), fine);
        assert_eq!(runs[0].fine().pages(), runs[0].pages());
        assert_eq!((runs[3].first_ci(5), runs[4].first_ci(5)), (9, 13));
        assert!(runs.iter().all(|x| x.fine().aligned()));
        assert_eq!(dirty_runs(&[], 5, 3).unwrap().count(), 0);
        assert!(dirty_runs(&[3, 1], 5, 3).is_err());
        // Clusters: member masks, odd last column and odd last row.
        let cl: Vec<DirtyCluster> = dirty_clusters(&ids, 5, 3).unwrap().collect();
        let c = |kx, ky, dirty, exist| DirtyCluster { kx, ky, dirty, exist };
        let expect = vec![
            c(0, 0, 0b0110, 0b1111),
            c(1, 0, 0b0001, 0b1111),
            c(2, 0, 0b0101, 0b0101),
            c(1, 1, 0b0010, 0b0011),
        ];
        assert_eq!(cl, expect);
        assert_eq!(cl[2].anchor(), (4, 0));
        // A partly dirty cluster and an odd-edge cluster place single pages.
        assert_eq!(cl[0].placement(0b1111), Placement::Single); // clean members keep their slots
        // R21 (N07-R9-05): a local rebuild never co-locates, even when only the
        // rebuilt members need pages (this was Run(2) up to R20).
        assert_eq!(cl[0].placement(0b0110), Placement::Single);
        assert_eq!(cl[0].placement(0b1001), Placement::Keep);
        assert_eq!(cl[2].placement(0b0101), Placement::Single); // odd last column
        assert_eq!(cl[3].placement(0b0011), Placement::Single); // odd last row
        assert!(!cl[0].whole());
        let full: Vec<DirtyCluster> = dirty_clusters(&[0, 1, 5, 6], 5, 3).unwrap().collect();
        assert_eq!(full, vec![c(0, 0, 0b1111, 0b1111)]);
        assert!(full[0].whole());
        // R21: still Single from a dirty list, whole cluster or not. A full
        // build asks `cluster_placement(.., true)` itself.
        assert_eq!(full[0].placement(0b1011), Placement::Single);
        assert_eq!(cluster_placement(0b1011, 0b1111, true), Placement::Run(3)); // one page missing
        assert_eq!(full[0].placement(0b0100), Placement::Single);
        assert_eq!(dirty_clusters(&[], 5, 3).unwrap().count(), 0);

        // Exact invalidation on a real directory: 2 x 2 coarse cells, row ABI,
        // near and summary columns. Only the listed page loses anything.
        let (hi, lo) = scene();
        let v = view([16, 16]);
        let mut dir = DirBuf::with_abi(&v, T, 8, 3, COL_NEAR | COL_SUPER, MAGIC_ROWS).unwrap();
        let mut pool = PoolBuf::new(8).unwrap();
        let mut dirty = Dirty::default();
        let min = [f32::INFINITY, 4.0, -1.0, 1.5];
        let whole = v.whole();
        commit_strip_with_min(T, whole, &hi, &lo, Some(&min), &mut dir, &mut pool, &Policy::default(), &mut dirty).unwrap();
        dir.seal_header();
        let slot = dir.get(2).page - 1;
        let neighbour = dir.get(1);
        let mut next = dir.fork(8, 2).unwrap();
        let mut retired = Vec::new();
        assert_eq!(invalidate_ids(&mut next, &[2], &mut retired), Ok(1));
        assert_eq!(retired, vec![slot]);
        assert_eq!((next.get(2), next.rows(2), next.near(2)), (Coarse::UNKNOWN, 0, None));
        assert_eq!((next.get(1), next.near(1)), (neighbour, Some(4.0)));
        let base = next.words[H_SUPER_BASE] as usize;
        assert_eq!(next.words[base..base + SUPER_WORDS], [0; SUPER_WORDS]);
        next.seal_header();
        let t2 = Ticket { snapshot: 8, epoch: 2 };
        assert_eq!(next.check(pool.words.len(), S, t2, MAGIC_ROWS), Ok(()));
        // A bad list writes nothing.
        let words = next.words.clone();
        assert_eq!(invalidate_ids(&mut next, &[3, 1], &mut retired), Err(Fault::Check));
        assert_eq!(invalidate_ids(&mut next, &[4], &mut retired), Err(Fault::Check));
        assert_eq!((next.words == words, retired.len()), (true, 1));
        // Rebuild exactly that page through its run: nothing else is rewritten.
        let run = dirty_runs(&[2], 2, 2).unwrap().next().unwrap();
        let page = Rect {
            x0: 0,
            y0: 8,
            x1: 8,
            y1: 16,
        };
        assert_eq!(run.fine(), page);
        let (h2, l2) = (vec![EMPTY[0]; 64], vec![EMPTY[1]; 64]);
        let mut d2 = Dirty::default();
        commit_strip(t2, run.fine(), &h2, &l2, &mut next, &mut pool, &Policy::default(), &mut d2).unwrap();
        next.seal_header();
        assert_eq!((next.get(2).state(), next.get(1)), (State::Empty, neighbour));
        assert_eq!(next.check(pool.words.len(), S, t2, MAGIC_ROWS), Ok(()));
    }

    #[test]
    fn dirty_cursor_exact_cover() {
        // The 5 x 3 grid of `dirty_shards`.
        let ids = [1u32, 2, 4, 5, 9, 13];
        assert!(DirtyCursor::new(&[2, 2], 5, 3).is_err());
        assert!(DirtyCursor::new(&[3, 1], 5, 3).is_err());
        assert!(DirtyCursor::new(&[15], 5, 3).is_err());
        assert!(DirtyCursor::new(&ids, 0, 3).is_err());
        let mut c = DirtyCursor::new(&ids, 5, 3).unwrap();
        assert_eq!((c.total(), c.consumed(), c.is_done()), (6, 0, false));
        let first = PageRun { cy: 0, x0: 1, x1: 3 };
        assert_eq!(c.peek(), Some(first));
        let fine = |cy: u32, x0: u32, x1: u32| Rect {
            x0: x0 * 8,
            y0: cy * 8,
            x1: x1 * 8,
            y1: cy * 8 + 8,
        };
        // Not the next piece: a later run, a clean page, past the run, two rows.
        assert_eq!(c.expect(fine(0, 4, 5)), Err(Fault::Check));
        assert_eq!(c.expect(fine(0, 0, 2)), Err(Fault::Check));
        assert_eq!(c.expect(fine(0, 1, 4)), Err(Fault::Check));
        let tall = Rect {
            x0: 8,
            y0: 0,
            x1: 24,
            y1: 16,
        };
        assert_eq!(c.expect(tall), Err(Fault::Check));
        // Not a legal rectangle: misaligned, outside the table, empty.
        let ragged = Rect {
            x0: 8,
            y0: 0,
            x1: 20,
            y1: 8,
        };
        assert_eq!(c.expect(ragged), Err(Fault::Grid));
        assert_eq!(c.expect(fine(0, 1, 6)), Err(Fault::Grid));
        assert_eq!(c.expect(fine(0, 1, 1)), Err(Fault::Grid));
        assert_eq!(c.consumed(), 0);
        // A prefix, then the rest of the run. Nothing can be taken twice.
        assert_eq!(c.take(fine(0, 1, 2)), Ok(PageRun { cy: 0, x0: 1, x1: 2 }));
        assert_eq!(c.take(fine(0, 1, 2)), Err(Fault::Check));
        assert_eq!(c.take(fine(0, 2, 3)), Ok(PageRun { cy: 0, x0: 2, x1: 3 }));
        // A second pass over the same borrowed list is independent, and an
        // unfinished pass is not an exact cover.
        let second = c.restart();
        assert_eq!(second.consumed(), 0);
        assert_eq!(second.finish(), Err(Fault::Check));
        while let Some(run) = c.peek() {
            c.take(run.fine()).unwrap();
        }
        assert!(c.is_done());
        assert_eq!(c.expect(fine(2, 3, 4)), Err(Fault::Check));
        assert_eq!(c.finish(), Ok(6));
        // Zero pieces: a cursor exists and is already complete.
        assert_eq!(DirtyCursor::new(&[], 5, 3).unwrap().finish(), Ok(0));

        // On a real directory: validate, invalidate once, commit in order, cover exactly.
        let (hi, lo) = scene();
        let (dir, mut pool, _) = build([16, 16], 8, &hi, &lo);
        let t2 = Ticket { snapshot: 8, epoch: 2 };
        let mut next = dir.fork(8, 2).unwrap();
        let dirty_ids = [2u32, 3];
        let mut cur = DirtyCursor::for_dir(&dirty_ids, &next).unwrap();
        let rect = cur.peek().unwrap().fine(); // coarse row 1, both pages
        let (h2, l2) = (vec![EMPTY[0]; 128], vec![EMPTY[1]; 128]);
        let policy = Policy::default();
        let mut d = Dirty::default();
        // Not invalidated yet: refused, nothing consumed.
        let early = commit_exact(&mut cur, t2, rect, &h2, &l2, None, &mut next, &mut pool, &policy, &mut d);
        assert_eq!((early, cur.consumed()), (Err(Fault::Check), 0));
        let mut retired = Vec::new();
        // A cursor made for another grid cannot be used on this directory.
        let foreign = DirtyCursor::new(&dirty_ids, 5, 3).unwrap();
        assert_eq!(invalidate_cursor(&mut next, &foreign, &mut retired), Err(Fault::Grid));
        assert_eq!(invalidate_cursor(&mut next, &cur, &mut retired), Ok(2));
        let done = commit_exact(&mut cur, t2, rect, &h2, &l2, None, &mut next, &mut pool, &policy, &mut d);
        assert_eq!(done, Ok(PageRun { cy: 1, x0: 0, x1: 2 }));
        // Once consumption has begun the list cannot be invalidated again.
        assert_eq!(invalidate_cursor(&mut next, &cur, &mut retired), Err(Fault::Check));
        assert_eq!(cur.finish(), Ok(2));
        next.seal_header();
        assert_eq!(next.check(pool.words.len(), S, t2, MAGIC), Ok(()));
        let states = (next.get(2).state(), next.get(3).state());
        assert_eq!((states, next.get(1), retired.len()), ((State::Empty, State::Empty), dir.get(1), 2));
    }

    #[test]
    fn r11_defences() {
        // Zero pieces pass only with an explicit authorisation of zero pages.
        let none: [u32; 0] = [];
        let c = DirtyCursor::new(&none, 5, 3).unwrap();
        assert!(c.is_empty());
        assert_eq!(c.restart().finish_exact(0), Ok(0));
        assert_eq!(c.finish_exact(2), Err(Fault::Check));
        let two = [1u32, 2];
        let mut c = DirtyCursor::new(&two, 5, 3).unwrap();
        let run = c.peek().unwrap();
        c.advance(run).unwrap();
        assert_eq!(c.finish_exact(2), Ok(2));
        let mut c = DirtyCursor::new(&two, 5, 3).unwrap();
        let run = c.peek().unwrap();
        c.advance(run).unwrap();
        assert_eq!(c.finish_exact(0), Err(Fault::Check));
        let uncovered = DirtyCursor::new(&two, 5, 3).unwrap();
        assert_eq!(uncovered.finish_exact(2), Err(Fault::Check));

        let (hi, lo) = scene();
        let (mut dir, pool, _) = build([16, 16], 8, &hi, &lo);
        assert_eq!(pages_intact(&dir.words, &pool.words), Ok(()));
        let paged: Vec<usize> = (0..dir.cells()).filter(|ci| dir.get(*ci).page != 0).collect();
        assert!(!paged.is_empty());
        // A missing or restamped page is caught against the mirror.
        assert_eq!(pages_intact(&dir.words, &pool.words[..0]), Err(Fault::Pool));
        let mut forged = pool.words.clone();
        let slot = (dir.get(paged[0]).page - 1) as usize;
        forged[slot * PAGE_WORDS + P_CODE] ^= 1;
        assert_eq!(pages_intact(&dir.words, &forged), Err(Fault::Pool));
        // Truncation to zero pages leaves no reference and a table that still validates.
        let before: Vec<Coarse> = paged.iter().map(|ci| dir.get(*ci)).collect();
        let mut detached = Vec::new();
        assert_eq!(truncate_pages(&mut dir, 9, &mut detached), Err(Fault::Pool));
        assert_eq!(truncate_pages(&mut dir, 0, &mut detached), Ok(paged.len() as u32));
        assert_eq!(detached.len(), paged.len());
        dir.seal_header();
        assert_eq!(dir.check(0, S, T, MAGIC), Ok(()));
        assert_eq!(pages_intact(&dir.words, &[]), Ok(()));
        for (ci, old) in paged.iter().zip(&before) {
            let now = dir.get(*ci);
            assert_eq!((now.page, now.code()), (0, 0));
            if old.partial() {
                assert_eq!(now, Coarse::UNKNOWN);
            } else {
                assert_eq!((now.hi, now.lo, now.state()), (old.hi, old.lo, old.state()));
            }
        }
        assert_eq!(detach_page(&mut dir, paged[0]), None);
        // A revoked candidate is refused everywhere, and so is a fork of it.
        assert!(!revoked(&dir.words));
        revoke(&mut dir);
        assert!(revoked(&dir.words));
        assert_eq!(dir.check(0, S, T, MAGIC), Err(Fault::Magic));
        let n = dir.words.len() as u32;
        assert!(!frame_fits(&dir.words, [7, 1, n, 0]));
        let t2 = Ticket { snapshot: 8, epoch: 2 };
        assert_eq!(dir.fork(8, 2).unwrap().check(0, S, t2, MAGIC), Err(Fault::Magic));
    }

    #[test]
    fn r11_compact_rows() {
        let mut hi = [EMPTY[0]; 64];
        let mut lo = [EMPTY[1]; 64];
        (hi[19], lo[19]) = (5.0, 4.0);
        (hi[48], lo[48]) = (9.0, 8.0);
        let valid = !0u64;
        let stored = stored_rows(valid, &hi);
        assert_eq!(stored, 0b0100_0100);
        assert_eq!(compact_len(stored), 4 + 2 * 16);
        assert_eq!(compact_row(stored, 2), Some(4));
        assert_eq!(compact_row(stored, 6), Some(20));
        assert_eq!(compact_row(stored, 0), None);
        assert_eq!(compact_row(stored, 8), None);
        assert_eq!(compact_cell(stored, 19), Some(10));
        assert_eq!(compact_cell(stored, 48), Some(20));
        assert_eq!(compact_cell(stored, 5), None);
        assert_eq!(compact_cell(stored, 64), None);
        let page = page_words(9, 3, valid, &hi, &lo).unwrap();
        let mut out = [0u32; PAGE_WORDS];
        assert_eq!(compact_pack(stored, &page, &mut out[..35]), None);
        assert_eq!(compact_pack(stored, &page, &mut out), Some(36));
        assert_eq!(out[10], 5.0f32.to_bits());
        assert_eq!(out[11], 4.0f32.to_bits());
        assert_eq!(compact_unpack(stored, &out[..36]), Some(page));
        assert_eq!(compact_unpack(stored, &out[..35]), None);
        // A row that holds a value, or an unknown cell, can never be dropped.
        assert_eq!(compact_pack(stored & !0b100, &page, &mut out), None);
        let holed = page_words(9, 3, valid ^ 1, &hi, &lo).unwrap();
        assert_eq!(compact_pack(stored, &holed, &mut out), None);
        assert_eq!(stored_rows(valid ^ 1, &hi), stored | 1);
        // Extremes: nothing stored is the head alone, everything stored is the page.
        assert_eq!((compact_len(0), compact_len(0xff)), (4, PAGE_WORDS));
        assert_eq!(compact_pack(0xff, &page, &mut out), Some(PAGE_WORDS));
        assert_eq!(out, page);
    }

    #[test]
    fn r12_primitives() {
        let (hi, lo) = scene();
        let (mut dir, pool, _) = build([16, 16], 8, &hi, &lo);
        // Slot bound: the capacity when the pool holds it, a fault when not. Zero is legal.
        assert_eq!(slot_bound(&dir.words, pool.words.len()), Ok(8));
        assert_eq!(slot_bound(&dir.words, 8 * PAGE_WORDS - 1), Err(Fault::Pool));
        assert!(slot_ok(&dir.words, pool.words.len(), 7));
        assert!(!slot_ok(&dir.words, pool.words.len(), 8));
        let (zero, _, _) = build([16, 16], 0, &hi, &lo);
        assert_eq!(slot_bound(&zero.words, 0), Ok(0));
        assert!(!slot_ok(&zero.words, 4, 0));
        let mut named = Vec::new();
        assert_eq!(named_slots(&zero.words, &mut named), Ok(0));
        let n = named_slots(&dir.words, &mut named).unwrap() as usize;
        assert_eq!(n, (0..dir.cells()).filter(|ci| dir.get(*ci).page != 0).count());
        assert_eq!(named.len(), n);
        assert!(named.iter().all(|s| *s < 8));

        // Bad cells never get a valid bit.
        assert!(cell_good(EMPTY[0], EMPTY[1], true));
        assert!(cell_good(10.0, 5.0, true));
        assert!(cell_good(10.0, 20.0, false));
        assert!(!cell_good(10.0, 20.0, true));
        assert!(!cell_good(f32::NAN, 5.0, true));
        assert!(!cell_good(f32::INFINITY, EMPTY[1], true));
        assert!(!cell_good(0.0, 0.0, true));
        assert!(!cell_good(70000.0, EMPTY[1], true));
        let mut h = [10.0f32; 64];
        let l = [5.0f32; 64];
        h[3] = f32::NAN;
        let (mut ph, mut pl) = ([0f32; 64], [0f32; 64]);
        let valid = page_cells(&h, &l, true, &mut ph, &mut pl);
        assert_eq!(valid, !0u64 ^ (1 << 3));
        assert_eq!((ph[3].to_bits(), pl[3].to_bits()), (INF_BITS, NEG_INF_BITS));
        assert_eq!((ph[4], pl[4]), (10.0, 5.0));

        // Withdrawal: entry 1 is the uniform cover, entry 0 is empty.
        assert!(!withdrawn(&dir, 1));
        let mut retired = Vec::new();
        let rect = Rect {
            x0: 8,
            y0: 0,
            x1: 16,
            y1: 8,
        };
        let page = Rect {
            x0: 1,
            y0: 0,
            x1: 2,
            y1: 1,
        };
        assert_eq!(withdraw_rect(&mut dir, rect, &mut retired), Ok(page));
        assert!(withdrawn(&dir, 1));
        assert!(withdrawn_run(&dir, PageRun { cy: 0, x0: 1, x1: 2 }));
        assert!(!withdrawn_run(&dir, PageRun { cy: 0, x0: 0, x1: 2 }));
        assert!(!withdrawn_run(&dir, PageRun { cy: 0, x0: 1, x1: 3 }));
        let outside = Rect {
            x0: 8,
            y0: 0,
            x1: 24,
            y1: 8,
        };
        assert_eq!(withdraw_rect(&mut dir, outside, &mut retired), Err(Fault::Grid));

        // Logical bytes: 16384 pages, two directions, two generations.
        let t = switch_bytes([1024, 1024], 0, 16384, 2, 2, false).unwrap();
        assert_eq!((t.dir, t.pool, t.cpu()), (1_049_088, 17_301_504, 1_049_088));
        assert_eq!(t.gpu(), 18_350_592);
        let all = COL_NEAR | COL_AUX_EMPTY | COL_SUPER;
        let whole = switch_bytes([1024, 1024], all, 16384, 2, 2, true).unwrap();
        assert_eq!((whole.dir, whole.cpu_pool), (4 * 606_336, 17_301_504));
        assert_eq!(switch_bytes([1024, 1020], 0, 16384, 2, 2, false), None);
        assert_eq!(switch_bytes([16, 16], 0, 0, 2, 2, true).map(|t| t.pool), Some(0));
    }

    #[test]
    fn r13_closeout() {
        let (hi, lo) = scene();
        // A page number above the capacity is not a slot, and the entry is withdrawn anyway.
        let (mut dir, _, _) = build([16, 16], 8, &hi, &lo);
        let at = HEAD_WORDS + COARSE_WORDS;
        dir.words[at + 2] = 200;
        dir.words[at + 3] = 3 | 5 << 2;
        assert_eq!(entry_ref(&dir.words[at..at + 4], 8), Err(Fault::Pool));
        assert_eq!(entry_ref(&dir.words[at..at + 3], 8), Err(Fault::Size));
        assert_eq!(retire_entry(&mut dir, 1), None);
        assert!(withdrawn(&dir, 1));
        assert_eq!(entry_ref(&dir.words[at..at + 4], 8), Ok(None));

        // A misshapen entry (Empty, yet naming a page): withdrawn, reported, then the fault.
        let (mut dir, _, _) = build([16, 16], 8, &hi, &lo);
        let paged = (0..4).filter(|ci| dir.get(*ci).page != 0).count();
        dir.words[HEAD_WORDS + 2] = 8;
        dir.words[HEAD_WORDS + 3] = 1 | 7 << 2;
        assert_eq!(entry_ref(&dir.words[HEAD_WORDS..HEAD_WORDS + 4], 8), Err(Fault::Check));
        let mut retired = Vec::new();
        let all = Rect {
            x0: 0,
            y0: 0,
            x1: 16,
            y1: 16,
        };
        assert_eq!(withdraw_rect(&mut dir, all, &mut retired), Err(Fault::Check));
        assert!((0..4).all(|ci| withdrawn(&dir, ci)));
        assert_eq!(retired.len(), paged + 1);
        assert!(retired.contains(&7));
        // The same with a page above the capacity: nothing out of range is reported.
        let (mut dir, _, _) = build([16, 16], 8, &hi, &lo);
        dir.words[at + 2] = 9;
        dir.words[at + 3] = 3 | 5 << 2;
        let mut retired = Vec::new();
        assert_eq!(withdraw_rect(&mut dir, all, &mut retired), Err(Fault::Pool));
        assert!((0..4).all(|ci| withdrawn(&dir, ci)));
        assert!(retired.iter().all(|s| *s < 8));
        let mut retired = Vec::new();
        let (mut dir, _, _) = build([16, 16], 8, &hi, &lo);
        dir.words[at + 2] = 9;
        dir.words[at + 3] = 3 | 5 << 2;
        invalidate(&mut dir, all, &mut retired);
        assert!(retired.iter().all(|s| *s < 8));

        // Entry and valid mask.
        let whole = Coarse {
            hi: 10.0,
            lo: 5.0,
            page: 1,
            seal: 3 | 4 << 2,
        };
        let partial = Coarse {
            hi: UNKNOWN[0],
            lo: UNKNOWN[1],
            page: 1,
            seal: 2 | 4 << 2,
        };
        assert!(page_agrees(whole, !0));
        assert!(!page_agrees(whole, !0 ^ 1));
        assert!(page_agrees(partial, 1));
        assert!(page_agrees(partial, !0));
        assert!(!page_agrees(partial, 0));
        assert!(page_agrees(Coarse { page: 0, seal: 3, ..whole }, 0));
        assert!(!page_agrees(Coarse { page: 0, ..whole }, !0));
        assert!(!page_agrees(Coarse { seal: 1 | 4 << 2, ..whole }, !0));

        // Physical tally, 16384 pages, two directions, ring of four, five CPU directories.
        let w = handoff_bytes([1024, 1024], 0, 16384, 2, 4, 5, true, 0).unwrap();
        assert_eq!((w.dir, w.pool), (2_098_176, 17_301_504));
        assert_eq!((w.cpu_dir, w.cpu_pool), (2_622_720, 17_301_504));
        assert_eq!((w.gpu(), w.cpu()), (19_399_680, 19_924_224));
        let d = handoff_bytes([1024, 1024], 0, 16384, 2, 4, 5, false, 4).unwrap();
        assert_eq!((d.cpu_pool, d.cpu()), (4_224, 2_626_944));
        assert_eq!(handoff_bytes([16, 16], 0, 0, 1, 1, 1, true, 0).map(|t| t.pool), Some(16));
        assert_eq!(handoff_bytes([16, 12], 0, 0, 1, 1, 1, true, 0), None);
        // Counters saturate instead of wrapping.
        let b = Budget {
            grid: [u32::MAX & !7, 8],
            page_cap: 0,
            strip_rows: u32::MAX,
            threads: u32::MAX,
            staging_pages: 0,
            generations: 1,
        };
        assert_eq!(peak_bytes(&b), u64::MAX);
    }

    #[test]
    fn r14_items() {
        let all = COL_NEAR | COL_AUX_EMPTY | COL_SUPER;
        let it = dir_items([1024, 1024], all).unwrap();
        assert_eq!((it.head, it.coarse, it.near), (128, 262_144, 65_536));
        assert_eq!((it.aux, it.summary), (262_144, 16_384));
        assert_eq!(it.total(), Some(606_336));
        assert_eq!(it.total(), Some(dir_bytes([1024, 1024]) + column_bytes([1024, 1024], all)));
        assert_eq!(dir_items([1024, 1020], 0), None);
        assert_eq!(dir_items([16, 16], 0).unwrap().tail(), Some(0));
        assert_eq!(tail_words([1024, 1024], all), Some(86_016));
        assert_eq!((tail_words([16, 16], 0), tail_words([16, 12], 0)), (Some(0), None));
        let (hi, lo) = scene();
        let (dir, pool, _) = build([16, 16], 8, &hi, &lo);
        assert_eq!(dir_items_of(&dir.words), Ok(dir_items([16, 16], 0).unwrap()));

        // Active, logical and bound are three different numbers.
        let paged = (0..dir.cells()).filter(|ci| dir.get(*ci).page != 0).count() as u32;
        assert!(paged != 0);
        let mut long = pool.words.clone();
        long.extend_from_slice(&[0; 132]);
        let u = pool_use(&dir.words, long.len()).unwrap();
        assert_eq!((u.active_pages, u.cap_pages, u.bound_words), (paged, 8, 9 * 132));
        assert_eq!((u.active_bytes(), u.logical_bytes()), (paged as u64 * 528, 4224));
        assert_eq!((u.bound_bytes(), u.idle_pages()), (Some(4752), 8 - paged));
        assert_eq!(u.capacity_milli(), Some(8000 / paged as u64));
        assert_eq!(u.bound_milli(), Some(9000 / paged as u64));
        assert_eq!(pool_use(&dir.words, 8 * 132 - 1), Err(Fault::Pool));
        // Zero pages: legal, and the multiples are undefined rather than zero.
        let (zero, _, _) = build([16, 16], 0, &hi, &lo);
        let z = pool_use(&zero.words, 4).unwrap();
        assert_eq!((z.active_pages, z.logical_bytes(), z.bound_bytes()), (0, 0, Some(16)));
        assert_eq!((z.capacity_milli(), z.bound_milli()), (None, None));
        // Two generations that share their pages count each slot once.
        let next = dir.fork(8, 2).unwrap();
        let mut held = Vec::new();
        let n = pool.words.len();
        let both = pool_use_union(&[&dir.words[..], &next.words[..]], n, &mut held).unwrap();
        assert_eq!(both.active_pages, paged);
        assert_eq!(pool_use_union(&[], 0, &mut held), Err(Fault::Size));
        let mixed = pool_use_union(&[&dir.words[..], &zero.words[..]], n, &mut held);
        assert_eq!(mixed, Err(Fault::Pool));

        // The reused bitmap and the visitor equal their allocating originals.
        assert_eq!((claim_words(0), claim_words(8), claim_words(65)), (0, 1, 2));
        claimed_into(&dir.words, &mut held).unwrap();
        assert_eq!(held, claimed(&dir.words).unwrap());
        let (mut seen, mut list) = (Vec::new(), Vec::new());
        let count = each_named(&dir.words, &mut |s| seen.push(s)).unwrap();
        assert_eq!(named_slots(&dir.words, &mut list), Ok(count));
        assert_eq!(seen, list);

        // Runs left, and the candidate against the function in use.
        let ids = [0u32, 1, 3];
        let mut c = DirtyCursor::for_dir(&ids, &dir).unwrap();
        assert_eq!(c.runs_left(), 2);
        let run = c.peek().unwrap();
        c.advance(run).unwrap();
        assert_eq!((c.runs_left(), c.consumed()), (1, 2));
        let (mut a, mut b) = (dir.fork(8, 2).unwrap(), dir.fork(8, 2).unwrap());
        let fresh = c.restart();
        let (mut r1, mut r2) = (Vec::new(), Vec::new());
        let n1 = invalidate_cursor(&mut a, &fresh, &mut r1).unwrap();
        let n2 = invalidate_cursor_with(&mut b, &fresh, &mut |s| r2.push(s)).unwrap();
        assert_eq!((n1, r1), (n2, r2));
        assert_eq!(a.words, b.words);
    }

    #[test]
    fn r15_budget() {
        let ask = BudgetAsk {
            grid: [1024, 1024],
            flags: FLAG_LOWER | FLAG_UPPER,
            columns: 0,
            abi: MAGIC,
            page_cap: 16384,
            align: 16384,
            mirrored: true,
        };
        let it = budget_items(&ask).unwrap();
        assert_eq!((it.tail_words, it.dir_words, it.dir_bound_bytes), (0, 65_568, 278_528));
        assert_eq!((it.pool_words, it.pool_bytes), (2_162_688, 8_650_752));
        assert_eq!((it.pool_bound_bytes, it.mirror_bytes), (8_650_752, 8_650_752));
        assert_eq!((it.mirror_free_bytes, it.dir_bytes()), (65_536, Some(262_272)));
        assert_eq!((it.gpu_bytes(), it.cpu_bytes()), (Some(8_929_280), Some(8_978_560)));
        assert_eq!(it.frame_words(), Some([69_632, 2_162_688]));
        let all = COL_NEAR | COL_AUX_EMPTY | COL_SUPER;
        let cols = budget_items(&BudgetAsk { columns: all, ..ask }).unwrap();
        assert_eq!((cols.tail_words, cols.dir_bytes()), (86_016, Some(606_336)));
        assert_eq!(cols.dir_bound_bytes, 622_592);

        // The numbers are those of a directory and a pool really built that way.
        let small = BudgetAsk {
            grid: [16, 16],
            page_cap: 8,
            align: 4,
            ..ask
        };
        let s = budget_items(&small).unwrap();
        let built = DirBuf::with_columns(&view([16, 16]), T, 8, small.flags, 0).unwrap();
        assert_eq!(s.dir_words as usize, built.words.len());
        assert_eq!(s.pool_words as usize, PoolBuf::new(8).unwrap().words.len());
        assert_eq!(s.frame_words(), Some([built.words.len() as u32, 8 * 132]));

        // Direct mode and zero pages: no mirror, the placeholder is what gets bound.
        let direct = BudgetAsk {
            page_cap: 0,
            mirrored: false,
            ..ask
        };
        let d = budget_items(&direct).unwrap();
        assert_eq!((d.pool_bytes, d.pool_bound_bytes), (0, 16_384));
        assert_eq!((d.mirror_bytes, d.mirror_free_bytes), (0, 0));
        let tight = budget_items(&BudgetAsk { align: 16, ..direct }).unwrap();
        assert_eq!(tight.pool_bound_bytes, 16);

        // Refusals: grid, columns and flags, ABI, capacity, granule.
        let bad = |a: BudgetAsk| budget_items(&a).err();
        assert_eq!(bad(BudgetAsk { grid: [1024, 1020], ..ask }), Some(Fault::Grid));
        let both = COL_AUX_EMPTY | COL_AUX_COVER;
        assert_eq!(bad(BudgetAsk { columns: both, ..ask }), Some(Fault::Check));
        assert_eq!(bad(BudgetAsk { columns: COL_AUX_SOLO, ..ask }), Some(Fault::Check));
        assert_eq!(bad(BudgetAsk { columns: 1 << 20, ..ask }), Some(Fault::Check));
        let upper_only = BudgetAsk {
            flags: FLAG_UPPER,
            columns: COL_AUX_COVER,
            ..ask
        };
        assert_eq!(bad(upper_only), Some(Fault::Check));
        assert_eq!(bad(BudgetAsk { flags: FLAG_LOWER, ..ask }), Some(Fault::Check));
        assert_eq!(bad(BudgetAsk { columns: COL_ROWS, ..ask }), Some(Fault::Magic));
        assert_eq!(bad(BudgetAsk { abi: 7, ..ask }), Some(Fault::Magic));
        assert_eq!(bad(BudgetAsk { abi: MAGIC_ROWS, ..ask }), None);
        assert_eq!(bad(BudgetAsk { page_cap: 1 << 24, ..ask }), Some(Fault::Pool));
        assert_eq!(bad(BudgetAsk { align: 24, ..ask }), Some(Fault::Budget));
        assert_eq!(bad(BudgetAsk { align: 2, ..ask }), Some(Fault::Budget));

        // The buffers really obtained, in bytes.
        assert_eq!(budget_bound(&it, 278_528, 8_650_752), Ok([69_632, 2_162_688]));
        assert_eq!(budget_bound(&it, 262_272, 8_667_136), Ok([65_568, 2_166_784]));
        // A word count passed as bytes, an odd size, a short pool.
        assert_eq!(budget_bound(&it, 65_568, 8_650_752), Err(Fault::Size));
        assert_eq!(budget_bound(&it, 262_274, 8_650_752), Err(Fault::Size));
        assert_eq!(budget_bound(&it, 278_528, 8_650_748), Err(Fault::Pool));
        assert_eq!(budget_bound(&d, 278_528, 12), Err(Fault::Pool));
        assert_eq!(budget_bound(&d, 278_528, 16), Ok([69_632, 4]));

        // `validate_abi` on both sides of its stack bitmap.
        let (hi, lo) = scene();
        let (big, big_pool, _) = build([16, 16], 20_000, &hi, &lo);
        assert_eq!(big.check(big_pool.words.len(), S, T, MAGIC), Ok(()));
        let (usual, usual_pool, _) = build([16, 16], 16_384, &hi, &lo);
        assert_eq!(usual.check(usual_pool.words.len(), S, T, MAGIC), Ok(()));
    }

    #[test]
    fn r16_budget_on_real_arithmetic() {
        let ask = BudgetAsk {
            grid: [1024, 1024],
            flags: FLAG_LOWER | FLAG_UPPER,
            columns: 0,
            abi: MAGIC,
            page_cap: 16384,
            align: 16384,
            mirrored: true,
        };
        // No rounding: bound equals logical, as P2 computes with gpu_align 0 or 1.
        for none in [0u64, 1] {
            let it = budget_items_aligned(&ask, none).unwrap();
            assert_eq!((it.dir_bound_bytes, it.pool_bound_bytes), (262_272, 8_650_752));
            assert_eq!(it.excess_bytes(), Some(0));
        }
        // A power of two gives what the strict entry gives.
        let strict = budget_items(&ask).unwrap();
        assert_eq!(budget_items_aligned(&ask, 16384), Ok(strict));
        // Any multiple of 4 is allowed, a granule that leaves a non-word size is not.
        let odd = budget_items_aligned(&ask, 1000).unwrap();
        assert_eq!((odd.dir_bound_bytes, odd.pool_bound_bytes), (263_000, 8_651_000));
        assert_eq!(budget_items_aligned(&ask, 262_274).err(), Some(Fault::Budget));
        // The legality checks are those of the strict entry.
        let rows_on_base = BudgetAsk { columns: COL_ROWS, ..ask };
        assert_eq!(budget_items_aligned(&rows_on_base, 0).err(), Some(Fault::Magic));
        // Base and row ABI cost the same bytes.
        let rows = BudgetAsk { columns: COL_ROWS, abi: MAGIC_ROWS, ..ask };
        assert_eq!(budget_items_aligned(&rows, 0).unwrap().dir, strict.dir);
        // A logically empty pool: zero logical, the placeholder bound, no mirror.
        let empty = budget_items_aligned(&BudgetAsk { page_cap: 0, ..ask }, 0).unwrap();
        assert_eq!((empty.pool_words, empty.pool_bytes, empty.pool_bound_bytes), (0, 0, 16));
        assert_eq!((empty.mirror_bytes, empty.excess_bytes()), (0, Some(16)));

        // Over-allocation is accepted and charged, truncation is refused.
        let real = strict.rebound(294_912, 8_667_136).unwrap();
        assert_eq!((real.dir_bound_bytes, real.pool_bound_bytes), (294_912, 8_667_136));
        assert_eq!(real.gpu_bytes(), Some(8_962_048));
        assert_eq!(real.excess_bytes(), Some(32_640 + 16_384));
        assert_eq!(real.frame_words(), Some([73_728, 2_166_784]));
        assert_eq!(real.dir, strict.dir);
        assert_eq!(strict.rebound(262_268, 8_650_752).err(), Some(Fault::Size));
        assert_eq!(strict.rebound(278_528, 8_650_748).err(), Some(Fault::Pool));

        // After the build: the directory must be the one that was budgeted.
        let all = COL_NEAR | COL_AUX_EMPTY | COL_SUPER;
        let small = BudgetAsk {
            grid: [16, 16],
            columns: all,
            page_cap: 8,
            ..ask
        };
        let v = view([16, 16]);
        let dir = DirBuf::with_columns(&v, T, 8, small.flags, all).unwrap();
        let got = budget_check(&small, &dir.words).unwrap();
        assert_eq!(got.dir_words as usize, dir.words.len());
        let wrong = |a: BudgetAsk| budget_check(&a, &dir.words).err();
        assert_eq!(wrong(BudgetAsk { abi: MAGIC_ROWS, ..small }), Some(Fault::Magic));
        assert_eq!(wrong(BudgetAsk { grid: [16, 24], ..small }), Some(Fault::Grid));
        assert_eq!(wrong(BudgetAsk { columns: COL_NEAR, ..small }), Some(Fault::Check));
        let other_mode = COL_NEAR | COL_AUX_COVER | COL_SUPER;
        assert_eq!(wrong(BudgetAsk { columns: other_mode, ..small }), Some(Fault::Check));
        assert_eq!(wrong(BudgetAsk { page_cap: 9, ..small }), Some(Fault::Pool));
        assert_eq!(budget_check(&small, &dir.words[..dir.words.len() - 1]).err(), Some(Fault::Size));
        assert_eq!(budget_check(&small, &dir.words[..8]).err(), Some(Fault::Size));

        // The reused bitmap equals a fresh one, twice over.
        let (hi, lo) = scene();
        let (built, _, _) = build([16, 16], 8, &hi, &lo);
        let first = claimed_reusing(&built.words, Vec::new()).unwrap();
        assert_eq!(first, claimed(&built.words).unwrap());
        let second = claimed_reusing(&built.words, first).unwrap();
        assert_eq!(second, claimed(&built.words).unwrap());
    }

    #[test]
    fn r17_one_bitmap_path() {
        let (hi, lo) = scene();
        let (dir, _, _) = build([16, 16], 8, &hi, &lo);
        // `claimed` is `claimed_into` on a fresh vector: same bits, exact size.
        let fresh = claimed(&dir.words).unwrap();
        assert_eq!(fresh.len(), claim_words(8));
        let mut held = vec![!0u64; 7];
        claimed_into(&dir.words, &mut held).unwrap();
        assert_eq!(held, fresh);
        let paged = (0..dir.cells()).filter(|ci| dir.get(*ci).page != 0).count() as u32;
        assert_eq!(fresh.iter().map(|w| w.count_ones()).sum::<u32>(), paged);
        // The faults of the old implementation, in the old order.
        assert_eq!(claimed(&dir.words[..8]).err(), Some(Fault::Size));
        assert_eq!(claimed(&dir.words[..HEAD_WORDS + 3]).err(), Some(Fault::Size));
        let mut twice = dir.words.clone();
        let first = (0..dir.cells()).find(|ci| dir.get(*ci).page != 0).unwrap();
        let other = (0..dir.cells()).find(|ci| *ci != first).unwrap();
        twice[HEAD_WORDS + COARSE_WORDS * other + 2] = dir.get(first).page;
        assert_eq!(claimed(&twice).err(), Some(Fault::Check));
        let mut wild = dir.words.clone();
        wild[H_PAGE_CAP] = 1 << 24;
        assert_eq!(claimed(&wild).err(), Some(Fault::Check));
        // Zero pages: an empty bitmap, nothing to allocate.
        let (zero, _, _) = build([16, 16], 0, &hi, &lo);
        assert_eq!(claimed(&zero.words), Ok(Vec::new()));

        // The validation scratch: on the stack up to 16384 pages, heap above.
        assert_eq!(validate_scratch_bytes(0), 0);
        assert_eq!(validate_scratch_bytes(16_384), 0);
        assert_eq!(validate_scratch_bytes(16_385), 4 * 513);
        assert_eq!(validate_scratch_bytes(20_000), 2_500);
    }

    #[test]
    fn r18_bitmap_across_bands_and_seal() {
        let (hi, lo) = scene();
        let (dir, pool, _) = build([16, 16], 8, &hi, &lo);
        let n = pool.words.len();
        // A slice seeded once equals the vector, whatever the slice held before.
        let mut bits = [!0u64; 1];
        claimed_slice(&dir.words, &mut bits).unwrap();
        assert_eq!(bits.to_vec(), claimed(&dir.words).unwrap());
        assert_eq!(claimed_slice(&dir.words, &mut [0u64; 2]), Err(Fault::Size));
        let paged: Vec<usize> = (0..dir.cells()).filter(|ci| dir.get(*ci).page != 0).collect();
        assert!(paged.len() >= 2);

        // The seal writes what `seal_header` writes and consumes the bitmap.
        let mut sealed = dir.fork(7, 1).unwrap();
        sealed.words[H_PAGES_USED] = 77;
        sealed.words[H_CHECK] ^= 1;
        assert_eq!(sealed.seal_claims(n, &mut bits), Ok(paged.len() as u32));
        assert_eq!(sealed.words, dir.words);
        assert_eq!(bits, [0u64; 1]);
        assert_eq!(sealed.check(n, S, T, MAGIC), Ok(()));
        // The whole gate in one call: sealed, validated, bitmap consumed.
        let mut full = dir.fork(7, 1).unwrap();
        full.words[H_CHECK] ^= 1;
        claimed_slice(&dir.words, &mut bits).unwrap();
        assert_eq!(full.seal_validated(n, S, T, MAGIC, &mut bits), Ok(paged.len() as u32));
        assert_eq!((full.words == dir.words, bits), (true, [0u64; 1]));
        // It still refuses what only the validation refuses: another ticket, another ABI.
        let other = Ticket {
            snapshot: 8,
            epoch: 2,
        };
        claimed_slice(&dir.words, &mut bits).unwrap();
        let stale = dir.fork(7, 1).unwrap().seal_validated(n, S, other, MAGIC, &mut bits);
        assert_eq!(stale, Err(Fault::Snapshot));
        claimed_slice(&dir.words, &mut bits).unwrap();
        let wrong = dir.fork(7, 1).unwrap().seal_validated(n, S, T, MAGIC_ROWS, &mut bits);
        assert_eq!(wrong, Err(Fault::Magic));
        // The plain validation still finds a slot named twice on its own.
        let mut dup = dir.fork(7, 1).unwrap();
        let at = |ci: usize| HEAD_WORDS + COARSE_WORDS * ci + 2;
        dup.words[at(paged[1])] = dup.words[at(paged[0])];
        dup.seal_header();
        assert_eq!(dup.check(n, S, T, MAGIC), Err(Fault::Check));

        // Each refusal leaves the header unsealed and the entries as they were.
        let refuse = |edit: &dyn Fn(&mut DirBuf, &mut [u64])| {
            let mut d = dir.fork(7, 1).unwrap();
            d.words[H_CHECK] ^= 1;
            let mut b = [0u64; 1];
            claimed_slice(&dir.words, &mut b).unwrap();
            edit(&mut d, &mut b);
            let before = d.words.clone();
            let got = d.seal_claims(n, &mut b);
            assert_eq!(d.words, before);
            assert!(d.check(n, S, T, MAGIC).is_err());
            got
        };
        let (a, b2) = (paged[0], paged[1]);
        let page_word = |ci: usize| HEAD_WORDS + COARSE_WORDS * ci + 2;
        // A slot the bitmap holds and nobody names; a named slot it does not hold.
        assert_eq!(refuse(&|_, b| b[0] |= 1 << 7), Err(Fault::Check));
        assert_eq!(refuse(&|_, b| b[0] = 0), Err(Fault::Check));
        // The same slot twice, a page above the capacity, a page on an unknown entry.
        let twice = |d: &mut DirBuf, _: &mut [u64]| d.words[page_word(b2)] = d.words[page_word(a)];
        assert_eq!(refuse(&twice), Err(Fault::Check));
        assert_eq!(refuse(&|d, _| d.words[page_word(a)] = 9), Err(Fault::Pool));
        assert_eq!(refuse(&|d, _| d.words[page_word(a) + 1] &= !3), Err(Fault::Check));
        // A header that counts tail words as coarse entries, a short pool.
        assert_eq!(refuse(&|d, _| d.words[H_DIR_WORDS] += 4), Err(Fault::Size));
        let mut short = dir.fork(7, 1).unwrap();
        assert_eq!(short.seal_claims(8 * 132 - 1, &mut bits), Err(Fault::Pool));
        assert_eq!(short.seal_claims(n, &mut [0u64; 2]), Err(Fault::Size));

        // An empty pool behind a four-word placeholder: an empty bitmap, zero pages.
        let (zero, _, _) = build([16, 16], 0, &hi, &lo);
        let mut z = zero.fork(7, 1).unwrap();
        let mut none: [u64; 0] = [];
        claimed_slice(&z.words, &mut none).unwrap();
        assert_eq!(z.seal_claims(4, &mut none), Ok(0));
        assert_eq!(z.words, zero.words);
        // Tail columns are not entries: the seal of a table with all three is its own.
        let all = COL_NEAR | COL_AUX_EMPTY | COL_SUPER;
        let (cols, cpool, _) = build_with([16, 16], 8, all, &hi, &lo, None);
        let mut c = cols.fork(7, 1).unwrap();
        let mut cb = [0u64; 1];
        claimed_slice(&c.words, &mut cb).unwrap();
        assert!(c.seal_claims(cpool.words.len(), &mut cb).is_ok());
        assert_eq!(c.words, cols.words);
    }

    #[test]
    fn r19_aux_gate_and_record_checks() {
        let (hi, lo) = scene();
        // Entry 2 of the scene: columns 0..4 empty, columns 4..8 covered (10, 5).
        let probe = |d: &DirBuf, p: &PoolBuf| (ask(d, p, at(1, 9, 0.0)), ask(d, p, at(5, 9, 0.0)));
        let with = |base: &DirBuf, edits: &[(usize, u32)]| {
            let mut d = DirBuf {
                words: base.words.clone(),
            };
            for (i, word) in edits {
                d.words[*i] = *word;
            }
            d
        };
        let e = HEAD_WORDS + COARSE_WORDS * 2;

        let (day, pool, _) = build_with([16, 16], 8, COL_AUX_EMPTY, &hi, &lo, None);
        let a = day.words[H_AUX_BASE] as usize + AUX_WORDS * 2;
        assert!(day.get(2).page != 0 && day.words[a + 2] != 0);
        // Known empty from the mask alone, dark from the page.
        assert_eq!(probe(&day, &pool), (1, 2));
        // A bad depth, a value above the coarse bound, an infinite lower bound:
        // a bad record answers the original query and reads no page.
        let bad = [
            (a, f32::NAN.to_bits()),
            (a, 70000.0f32.to_bits()),
            (a, 11.0f32.to_bits()),
            (a + 1, INF_BITS),
        ];
        for edit in bad {
            assert_eq!(probe(&with(&day, &[edit]), &pool), (0, 0));
        }
        // A partial entry never reads the column, whatever it claims: the page decides.
        let claims_all = [(e, INF_BITS), (e + 1, NEG_INF_BITS), (a + 2, !0), (a + 3, !0)];
        assert_eq!(probe(&with(&day, &claims_all), &pool), (1, 2));
        // Neither does a page-less entry without the solo modifier.
        assert_eq!(probe(&with(&day, &[(e + 2, 0), (e + 3, 2)]), &pool), (0, 0));

        // R22: the cover-mask half of this test needs a dusk sun now and lives
        // in `r22_mask_kind_follows_the_sun`.
    }

    #[test]
    fn r20_rows_rule_precheck_and_short_tables() {
        let (hi, lo) = scene();
        let (rows, pool, _) = build_with([16, 16], 8, COL_ROWS, &hi, &lo, None);
        let n = pool.words.len();
        let frame = [7, 1, rows.words.len() as u32, n as u32];
        // Entry 2 is a whole Upper entry beside its page, entry 1 a page-less Cover entry.
        assert_eq!((rows.get(2).state(), rows.get(2).page != 0), (State::Upper, true));
        assert_eq!((rows.get(1).state(), rows.get(1).page), (State::Cover, 0));
        let forged = |ci: usize| {
            let mut d = DirBuf {
                words: rows.words.clone(),
            };
            d.words[HEAD_WORDS + COARSE_WORDS * ci + 2] |= 1 << ROWS_SHIFT;
            d.seal_header();
            d
        };
        // A mask is legal beside the page of the whole Upper entry only.
        assert_eq!(forged(2).check(n, S, T, MAGIC_ROWS), Ok(()));
        assert_eq!(forged(1).check(n, S, T, MAGIC_ROWS), Err(Fault::Check));
        let mut d = DirBuf {
            words: rows.words.clone(),
        };
        assert!(d.set_rows(2, 1) && !d.set_rows(1, 1) && d.set_rows(1, 0));
        // Row 0 of entry 2 is lit by its bit; a bit on the Cover entry lights nothing.
        let q = |t: &DirBuf, o: V| query_abi(&t.words, &pool.words, frame, MAGIC_ROWS, o, S);
        assert_eq!(q(&forged(2), at(1, 8, 0.0)), 1);
        assert_eq!(q(&forged(1), at(9, 0, 8.0)), 0);

        // The read-only whole gate: nothing is written, nothing is certified.
        let before = rows.words.clone();
        assert_eq!(rows.precheck(Some(&pool.words), frame, S, T, MAGIC_ROWS), Ok(()));
        assert_eq!(rows.precheck(None, frame, S, T, MAGIC_ROWS), Ok(()));
        assert_eq!(rows.words, before);
        assert_eq!(rows.precheck(None, frame, S, T, MAGIC), Err(Fault::Magic));
        let short_pool = [7, 1, frame[2], frame[3] - 1];
        assert_eq!(rows.precheck(None, short_pool, S, T, MAGIC_ROWS), Err(Fault::Pool));
        let short_dir = [7, 1, frame[2] - 1, frame[3]];
        assert_eq!(rows.precheck(None, short_dir, S, T, MAGIC_ROWS), Err(Fault::Size));
        let mut torn = pool.words.clone();
        let slot = (rows.get(2).page - 1) as usize;
        torn[slot * PAGE_WORDS + P_CODE] ^= 1;
        assert_eq!(rows.precheck(Some(&torn), frame, S, T, MAGIC_ROWS), Err(Fault::Pool));

        // A truncated directory is an error for every commit, not a panic.
        let v = view([16, 16]);
        for keep in [0, 20, HEAD_WORDS, HEAD_WORDS + 5, rows.words.len() - 1] {
            let mut cut = DirBuf {
                words: rows.words[..keep].to_vec(),
            };
            let mut p = PoolBuf::new(8).unwrap();
            let mut dirty = Dirty::default();
            let policy = Policy::default();
            let got = commit_strip(T, v.whole(), &hi, &lo, &mut cut, &mut p, &policy, &mut dirty);
            assert_eq!(got, Err(Fault::Grid));
        }
    }

    #[test]
    fn r21_shape_guards_and_aux_gate() {
        let (hi, lo) = scene();
        let columns = COL_NEAR | COL_AUX_EMPTY | COL_SUPER;
        let (dir, pool, _) = build_with([16, 16], 8, columns, &hi, &lo, None);
        let n = pool.words.len();
        assert_eq!(dir.check(n, S, T, MAGIC), Ok(()));

        // No mutating entry touches a truncated directory, or one whose tail
        // column is out of place. Nothing is read beyond the header, nothing
        // is written, nothing is reported as retired.
        let mut shifted = DirBuf {
            words: dir.words.clone(),
        };
        shifted.words[H_AUX_BASE] += 1;
        let mut bad = vec![
            DirBuf { words: Vec::new() },
            DirBuf {
                words: dir.words[..20].to_vec(),
            },
            DirBuf {
                words: dir.words[..dir.words.len() - 1].to_vec(),
            },
            shifted,
        ];
        let all = Rect {
            x0: 0,
            y0: 0,
            x1: 16,
            y1: 16,
        };
        let nothing = Rect {
            x0: 0,
            y0: 0,
            x1: 0,
            y1: 0,
        };
        let ids = [0u32, 1];
        let cursor = DirtyCursor::new(&ids, 2, 2).unwrap();
        for d in bad.iter_mut() {
            let before = d.words.clone();
            let mut retired = Vec::new();
            assert_eq!(invalidate(d, all, &mut retired), nothing);
            assert_eq!(invalidate_ids(d, &ids, &mut retired), Err(Fault::Grid));
            assert_eq!(invalidate_cursor(d, &cursor, &mut retired), Err(Fault::Grid));
            assert_eq!(withdraw_rect(d, all, &mut retired), Err(Fault::Grid));
            assert_eq!(truncate_pages(d, 0, &mut retired), Err(Fault::Grid));
            assert_eq!((retire_entry(d, 0), detach_page(d, 2)), (None, None));
            assert!(retired.is_empty());
            assert_eq!(d.words, before);
        }
        let mut tiny = DirBuf { words: vec![7; 8] };
        tiny.seal_header();
        assert_eq!(tiny.words, vec![7; 8]);

        // The gate refuses an aux record the readers would call bad: here a
        // value above the coarse upper bound of entry 2 (10), which the gate
        // of R20 let through.
        let a = dir.words[H_AUX_BASE] as usize + AUX_WORDS * 2;
        assert!(dir.words[a..a + AUX_WORDS].iter().any(|x| *x != 0));
        for word in [a, a + 1] {
            let mut d = DirBuf {
                words: dir.words.clone(),
            };
            d.words[word] = 11.0f32.to_bits();
            d.seal_header();
            assert_eq!(d.check(n, S, T, MAGIC), Err(Fault::Check));
        }
    }

    // R22: a low sun for the cover mask. y = 0.28 is below the 0.5 that
    // separates day from dusk. u = X, v and s span the Y-Z plane, with the
    // same handedness as the day frame above (u x v = -s).
    const SD: V = [0.0, 0.28, 0.96];
    fn view_dusk(grid: [u32; 2]) -> View {
        View::from_parts(
            SD,
            [1.0, 0.0, 0.0],
            [0.0, -0.96, 0.28],
            0.0,
            0.0,
            grid,
            1.0,
            1.0,
        )
        .unwrap()
    }
    /// The centre of fine cell (x, y) at depth z along the dusk sun.
    fn at_dusk(x: u32, y: u32, z: f32) -> V {
        let (a, b) = (x as f32 + 0.5, y as f32 + 0.5);
        [a, -0.96 * b + 0.28 * z, 0.28 * b + 0.96 * z]
    }

    #[test]
    fn r22_mask_kind_follows_the_sun() {
        assert_eq!((is_day(S), is_day(SD)), (Some(true), Some(false)));
        let (hi, lo) = scene();
        let flags = FLAG_LOWER | FLAG_UPPER;
        let make = |v: &View, cap: u32, columns: u32, policy: &Policy| {
            let mut dir = DirBuf::with_columns(v, T, cap, flags, columns).unwrap();
            let mut pool = PoolBuf::new(cap).unwrap();
            let mut dirty = Dirty::default();
            commit_strip(T, v.whole(), &hi, &lo, &mut dir, &mut pool, policy, &mut dirty).unwrap();
            dir.seal_header();
            (dir, pool)
        };
        let usual = Policy::default();
        let vd = view_dusk([16, 16]);
        let vs = view([16, 16]);

        // The cover mask under a dusk sun: legal, and it answers.
        let (dusk, pool) = make(&vd, 8, COL_AUX_COVER, &usual);
        let n = pool.words.len();
        assert_eq!(DirBuf::validate(&dusk.words, n, SD, T), Ok(()));
        let frame = [7, 1, dusk.words.len() as u32, n as u32];
        let probe = |d: &DirBuf| {
            let q = |o: V| query(&d.words, &pool.words, frame, o, SD);
            (q(at_dusk(1, 9, 0.0)), q(at_dusk(5, 9, 0.0)))
        };
        let a = dusk.words[H_AUX_BASE] as usize + AUX_WORDS * 2;
        assert!(dusk.get(2).page != 0 && dusk.words[a + 2] != 0);
        // Entry 2: columns 0..4 empty, lit from the page; columns 4..8 covered
        // (10, 5), dark from the mask.
        assert_eq!(probe(&dusk), (1, 2));
        // Above the coarse bound, bounds out of order, a mask of no cell: a
        // bad record, the original query for the whole entry.
        let bad = [
            vec![(a + 1, 11.0f32.to_bits())],
            vec![(a, 12.0f32.to_bits())],
            vec![(a + 2, 0), (a + 3, 0)],
        ];
        for edits in bad {
            let mut d = DirBuf {
                words: dusk.words.clone(),
            };
            for (i, word) in edits {
                d.words[i] = word;
            }
            assert_eq!(probe(&d), (0, 0));
        }
        // Page-less under the solo modifier, a policy that never asks for a page.
        let never = Policy {
            min_gain: f32::INFINITY,
        };
        let (solo, spool) = make(&vd, 0, COL_AUX_COVER | COL_AUX_SOLO, &never);
        assert_eq!(solo.words[H_AUX_MODE], AUX_COVER | AUX_SOLO);
        assert_eq!(DirBuf::validate(&solo.words, 0, SD, T), Ok(()));
        let f0 = [7, 1, solo.words.len() as u32, 0];
        let q0 = |o: V| query(&solo.words, &spool.words, f0, o, SD);
        assert_eq!((q0(at_dusk(1, 9, 0.0)), q0(at_dusk(5, 9, 0.0))), (0, 2));

        // The wrong kind for the sun. R23: the builder refuses it outright,
        // and whoever chooses columns can ask for the right one.
        let wrong_day = DirBuf::with_columns(&vs, T, 8, flags, COL_AUX_COVER);
        assert_eq!(wrong_day.err(), Some(Fault::Check));
        let wrong_dusk = DirBuf::with_columns(&vd, T, 8, flags, COL_AUX_EMPTY);
        assert_eq!(wrong_dusk.err(), Some(Fault::Check));
        assert_eq!(aux_column_for(S), Some(COL_AUX_EMPTY));
        assert_eq!(aux_column_for(SD), Some(COL_AUX_COVER));
        assert_eq!(aux_column_for([0.0, -0.28, 0.96]), None);
        // A table whose mode word was changed afterwards: the gate refuses it
        // and the reference reader refuses the whole table.
        let mut forged = DirBuf {
            words: dusk.words.clone(),
        };
        forged.words[H_AUX_MODE] = AUX_EMPTY;
        forged.seal_header();
        assert_eq!(DirBuf::validate(&forged.words, n, SD, T), Err(Fault::Check));
        assert_eq!(probe(&forged), (-1, -1));
        let (day, day_pool) = make(&vs, 8, COL_AUX_EMPTY, &usual);
        let mut forged = DirBuf {
            words: day.words.clone(),
        };
        forged.words[H_AUX_MODE] = AUX_COVER;
        forged.seal_header();
        let dn = day_pool.words.len();
        assert_eq!(DirBuf::validate(&forged.words, dn, S, T), Err(Fault::Check));
        assert_eq!(ask(&forged, &day_pool, at(5, 9, 0.0)), -1);
        // Without the column the sun does not matter.
        let (plain, ppool) = make(&vd, 8, 0, &usual);
        assert_eq!(DirBuf::validate(&plain.words, ppool.words.len(), SD, T), Ok(()));
    }

    #[test]
    fn r23_reader_subnormals_and_frame_precheck() {
        let (hi, lo) = scene();
        let (dir, pool, _) = build([16, 16], 8, &hi, &lo);
        let n = pool.words.len();
        let frame = [7, 1, dir.words.len() as u32, n as u32];
        // The read-only gate from the frame and the ABI alone.
        let before = dir.words.clone();
        assert_eq!(dir.precheck_frame(Some(&pool.words), frame, MAGIC), Ok(()));
        assert_eq!(dir.precheck_frame(None, frame, MAGIC), Ok(()));
        assert_eq!(dir.words, before);
        assert_eq!(dir.precheck_frame(None, frame, MAGIC_ROWS), Err(Fault::Magic));
        let other_ticket = [8, 2, frame[2], frame[3]];
        assert_eq!(dir.precheck_frame(None, other_ticket, MAGIC), Err(Fault::Snapshot));
        let short_dir = [7, 1, frame[2] - 1, frame[3]];
        assert_eq!(dir.precheck_frame(None, short_dir, MAGIC), Err(Fault::Size));
        let cut = DirBuf {
            words: dir.words[..8].to_vec(),
        };
        assert_eq!(cut.precheck_frame(None, frame, MAGIC), Err(Fault::Size));

        // A subnormal value is a depth for writers and for the gate, not for
        // a reader. Fine cell (5, 9) of entry 2 is cell 13 of its page.
        assert!(cell_good(f32::from_bits(1), EMPTY[1], true));
        let slot = (dir.get(2).page - 1) as usize;
        let cell = slot * PAGE_WORDS + P_CELLS + 2 * 13;
        let mut tiny = pool.words.clone();
        tiny[cell] = 1;
        tiny[cell + 1] = EMPTY[1].to_bits();
        let q = |p: &[u32], x: u32| query(&dir.words, p, frame, at(x, 9, 0.0), S);
        // The page as built: dark. With the subnormal upper bound an exact
        // comparison would call the cell lit; the reader answers 0 instead.
        assert_eq!((q(&pool.words, 5), q(&tiny, 5), q(&tiny, 6)), (2, 0, 2));
    }

    #[test]
    fn r24_verify_exported_claims() {
        let (hi, lo) = scene();
        let (dir, pool, _) = build([16, 16], 8, &hi, &lo);
        let n = pool.words.len();
        let paged = (0..dir.cells()).filter(|ci| dir.get(*ci).page != 0).count() as u32;
        let mut held = [0u64; 1];
        claimed_slice(&dir.words, &mut held).unwrap();
        let exported = held;
        // The exported bitmap is that of this sealed table, and comes back intact.
        let before = dir.words.clone();
        assert_eq!(dir.verify_claims(n, S, T, MAGIC, &mut held), Ok(paged));
        assert_eq!((held, dir.words == before), (exported, true));

        // Refused by content: a reserved slot no entry names, a tail bit
        // beyond the capacity of 8, a slot that is missing.
        for bits in [exported[0] | 1 << 7, exported[0] | 1 << 40, 0] {
            let mut b = [bits];
            assert_eq!(dir.verify_claims(n, S, T, MAGIC, &mut b), Err(Fault::Check));
        }
        // A short and a long slice.
        let mut short: [u64; 0] = [];
        assert_eq!(dir.verify_claims(n, S, T, MAGIC, &mut short), Err(Fault::Size));
        let mut long = [exported[0], 0];
        assert_eq!(dir.verify_claims(n, S, T, MAGIC, &mut long), Err(Fault::Size));
        // Another table under the same ticket: one entry names another slot.
        let ci = (0..dir.cells()).find(|ci| dir.get(*ci).page != 0).unwrap();
        let mut other = DirBuf {
            words: dir.words.clone(),
        };
        other.words[HEAD_WORDS + COARSE_WORDS * ci + 2] = 8;
        other.seal_header();
        let mut b = exported;
        assert_eq!(other.verify_claims(n, S, T, MAGIC, &mut b), Err(Fault::Check));
        // A header changed after the seal.
        let mut loose = DirBuf {
            words: dir.words.clone(),
        };
        loose.words[H_PAGES_USED] += 1;
        let mut b = exported;
        assert_eq!(loose.verify_claims(n, S, T, MAGIC, &mut b), Err(Fault::Check));
        // Another ticket, another ABI, a pool too short for the capacity.
        let t2 = Ticket {
            snapshot: 8,
            epoch: 2,
        };
        let mut b = exported;
        assert_eq!(dir.verify_claims(n, S, t2, MAGIC, &mut b), Err(Fault::Snapshot));
        let mut b = exported;
        assert_eq!(dir.verify_claims(n, S, T, MAGIC_ROWS, &mut b), Err(Fault::Magic));
        let mut b = exported;
        assert_eq!(dir.verify_claims(n - 1, S, T, MAGIC, &mut b), Err(Fault::Pool));
        // Zero pages behind a placeholder: an empty bitmap, zero pages.
        let (zero, _, _) = build([16, 16], 0, &hi, &lo);
        let mut none: [u64; 0] = [];
        assert_eq!(zero.verify_claims(4, S, T, MAGIC, &mut none), Ok(0));
        // `seal_claims` behaves as before the loop moved.
        let mut again = dir.fork(7, 1).unwrap();
        let mut b = exported;
        assert_eq!(again.seal_claims(n, &mut b), Ok(paged));
        assert_eq!((b, again.words == dir.words), ([0u64; 1], true));
    }

    #[test]
    fn r25_no_metadata_a_reader_must_refuse() {
        let (hi, lo) = scene();
        let tiny = 1u32; // the smallest subnormal bit pattern
        let (dir, pool, _) = build_with([16, 16], 8, COL_NEAR | COL_AUX_EMPTY, &hi, &lo, None);
        let n = pool.words.len();
        let near_at = dir.words[H_NEAR_BASE] as usize + 2;
        let aux_at = dir.words[H_AUX_BASE] as usize + AUX_WORDS * 2;
        assert!(dir.words[aux_at..aux_at + AUX_WORDS].iter().any(|x| *x != 0));
        let forged = |at: usize, word: u32| {
            let mut d = DirBuf {
                words: dir.words.clone(),
            };
            d.words[at] = word;
            d.seal_header();
            d
        };
        // A normal near proof passes the gate and is read back.
        let good = forged(near_at, near_encode(3.0));
        assert_eq!((good.check(n, S, T, MAGIC), good.near(2)), (Ok(()), Some(3.0)));
        // A subnormal one is a proof no reader accepts: refused, and not read.
        let bad = forged(near_at, near_encode(f32::from_bits(tiny)));
        assert_eq!((bad.check(n, S, T, MAGIC), bad.near(2)), (Err(Fault::Check), None));
        // A mask record with a subnormal bound: its known-empty bits could never count.
        assert_eq!(forged(aux_at, tiny).check(n, S, T, MAGIC), Err(Fault::Check));

        // A subnormal coarse upper bound alone is legal input: the table
        // passes, and a reader simply falls back for that coarse cell.
        let (rows, rpool, _) = build_with([16, 16], 8, COL_ROWS, &hi, &lo, None);
        let rn = rpool.words.len();
        let e = HEAD_WORDS + COARSE_WORDS * 2;
        let mut d = DirBuf {
            words: rows.words.clone(),
        };
        d.words[e] = tiny;
        d.seal_header();
        assert_eq!(d.check(rn, S, T, MAGIC_ROWS), Ok(()));
        let frame = [7, 1, d.words.len() as u32, rn as u32];
        let fell_back = query_abi(&d.words, &rpool.words, frame, MAGIC_ROWS, at(1, 9, 0.0), S);
        assert_eq!(fell_back, 0);
        // A row mask on such an entry could never be read: refused.
        d.words[e + 2] |= 1 << ROWS_SHIFT;
        d.seal_header();
        assert_eq!(d.check(rn, S, T, MAGIC_ROWS), Err(Fault::Check));

        // The reference writer attaches nothing to an entry no reader can
        // use: every cell occupied at a subnormal depth, page-less solo mask.
        let v = view([16, 16]);
        let (top, none) = (vec![f32::from_bits(tiny); 256], vec![EMPTY[1]; 256]);
        let mut solo = DirBuf::with_columns(&v, T, 0, 3, COL_AUX_EMPTY | COL_AUX_SOLO).unwrap();
        let mut empty_pool = PoolBuf::new(0).unwrap();
        let never = Policy {
            min_gain: f32::INFINITY,
        };
        let mut dirty = Dirty::default();
        commit_strip(T, v.whole(), &top, &none, &mut solo, &mut empty_pool, &never, &mut dirty)
            .unwrap();
        solo.seal_header();
        let base = solo.words[H_AUX_BASE] as usize;
        assert!(solo.words[base..].iter().all(|x| *x == 0));
        assert_eq!(solo.get(0).state(), State::Upper);
        assert_eq!(solo.check(0, S, T, MAGIC), Ok(()));
    }

    #[test]
    fn r26_shared_predicates() {
        let tiny = f32::from_bits(1);
        assert!(subnormal(1) && subnormal(0x8000_0001));
        assert!(!subnormal(0) && !subnormal(0x8000_0000) && !subnormal(0x0080_0000));
        // The writer rule and the reader rule differ on subnormals only.
        for x in [0.0f32, -0.0, 1.0, -65535.0, f32::MIN_POSITIVE] {
            assert!(depth(x) && depth_read(x));
        }
        assert!(depth(tiny) && !depth_read(tiny));
        for x in [65536.0f32, f32::INFINITY, f32::NEG_INFINITY, f32::NAN, EMPTY[0]] {
            assert!(!depth(x) && !depth_read(x));
        }

        // A whole Upper entry beside its page, with its stamp.
        let upper = Coarse {
            hi: 10.0,
            lo: f32::NEG_INFINITY,
            page: 3,
            seal: 2 | 9 << 2,
        };
        let bare = Coarse {
            page: 0,
            seal: 2,
            ..upper
        };
        let partial = Coarse {
            hi: f32::INFINITY,
            ..upper
        };
        let faint = Coarse { hi: tiny, ..upper };
        let cover = Coarse {
            lo: 5.0,
            seal: 3 | 9 << 2,
            ..upper
        };
        assert!(rows_usable(upper));
        assert!(!rows_usable(bare) && !rows_usable(partial) && !rows_usable(faint));
        assert!(!rows_usable(cover) && !rows_usable(Coarse { seal: 2, ..upper }));

        assert!(near_usable(upper, 3.0) && near_usable(upper, -0.0) && near_usable(upper, 10.0));
        assert!(near_usable(bare, 3.0) && near_usable(cover, 3.0));
        assert!(!near_usable(upper, 10.5) && !near_usable(upper, tiny));
        assert!(!near_usable(upper, f32::NAN) && !near_usable(faint, 0.0));
        assert!(!near_usable(partial, 3.0) && !near_usable(Coarse { seal: 1, ..upper }, 3.0));

        // A day record: least occupied upper bound 10, greatest lower bound 5.
        let rec = [10.0f32.to_bits(), 5.0f32.to_bits(), 0x0f, 0];
        assert!(aux_usable(AUX_EMPTY, true, false, upper, rec));
        assert!(!aux_usable(AUX_EMPTY, true, false, bare, rec));
        assert!(aux_usable(AUX_EMPTY, true, true, bare, rec));
        // Page-less but still stamped is no solo entry.
        assert!(!aux_usable(AUX_EMPTY, true, true, Coarse { page: 0, ..upper }, rec));
        assert!(!aux_usable(AUX_EMPTY, true, false, partial, rec));
        assert!(!aux_usable(AUX_EMPTY, true, false, faint, rec));
        assert!(!aux_usable(AUX_EMPTY, true, false, upper, [1, rec[1], rec[2], 0]));
        let above = [11.0f32.to_bits(), rec[1], rec[2], 0];
        assert!(!aux_usable(AUX_EMPTY, true, false, upper, above));
        assert!(!aux_usable(0, true, false, upper, rec));
        // A dusk record on the cover entry must repeat its two bounds and cover all cells.
        let dusk = [5.0f32.to_bits(), 10.0f32.to_bits(), !0, !0];
        assert!(aux_usable(AUX_COVER, true, false, cover, dusk));
        assert!(!aux_usable(AUX_COVER, true, false, cover, [dusk[0], dusk[1], !0, 1]));
        assert!(!aux_usable(AUX_COVER, true, false, upper, [dusk[0], dusk[1], 0, 0]));
    }

    #[test]
    fn r27_depth_single_source_and_sized_retirement() {
        // The three numbers of the single source, and the writer limit they share.
        assert_eq!(DEPTH_ABS_MASK, 0x7fff_ffff);
        assert_eq!((DEPTH_NORMAL_MIN, DEPTH_LIMIT), (0x0080_0000, 0x4780_0000));
        assert_eq!(DEPTH_LIMIT, DEPTH_MAX.to_bits());
        // The boundary table of J07-R26-01: bits, reader depth, subnormal.
        let table = [
            (0x0000_0000u32, true, false),
            (0x8000_0000, true, false),
            (0x0000_0001, false, true),
            (0x007f_ffff, false, true),
            (0x807f_ffff, false, true),
            (0x0080_0000, true, false),
            (0x8080_0000, true, false),
            (0x477f_ffff, true, false),
            (0x4780_0000, false, false),
            (0xc780_0000, false, false),
            (0x7f80_0000, false, false),
            (0xff80_0000, false, false),
            (0x7fc0_0000, false, false),
        ];
        for (bits, readable, sub) in table {
            let got = (depth_read(f32::from_bits(bits)), subnormal(bits));
            assert_eq!(got, (readable, sub), "{bits:#010x}");
        }

        // Withdrawal sizes `retired` once from a count, by every entry.
        let (hi, lo) = scene();
        let (dir, _, _) = build([16, 16], 8, &hi, &lo);
        let paged = (0..dir.cells()).filter(|ci| dir.get(*ci).page != 0).count();
        let all = Rect {
            x0: 0,
            y0: 0,
            x1: 16,
            y1: 16,
        };
        let pages = Rect {
            x0: 0,
            y0: 0,
            x1: 2,
            y1: 2,
        };
        let mut a = dir.fork(8, 2).unwrap();
        let mut r1 = Vec::new();
        assert_eq!(invalidate(&mut a, all, &mut r1), pages);
        assert_eq!(r1.len(), paged);
        // Nothing left to hand out: the second pass reserves nothing.
        let held = r1.capacity();
        assert_eq!(invalidate(&mut a, all, &mut r1), pages);
        assert_eq!((r1.len(), r1.capacity()), (paged, held));
        let mut b = dir.fork(8, 2).unwrap();
        let mut r2 = Vec::new();
        assert_eq!(invalidate_ids(&mut b, &[0, 1, 2, 3], &mut r2), Ok(paged as u32));
        let mut c = dir.fork(8, 2).unwrap();
        let mut r3 = Vec::new();
        assert_eq!(withdraw_rect(&mut c, all, &mut r3), Ok(pages));
        assert_eq!((r2 == r1, r3 == r1), (true, true));
        assert_eq!((a.words == b.words, b.words == c.words), (true, true));
    }

    #[test]
    fn frame_lengths() {
        let (hi, lo) = scene();
        // Zero fine pages: logical pool of 0 words, a 16-byte placeholder bound.
        let (dir, _, _) = build([16, 16], 0, &hi, &lo);
        let n = dir.words.len() as u32;
        assert!(frame_fits(&dir.words, [7, 1, n, 4]));
        assert!(frame_fits(&dir.words, [7, 1, n + 1000, 4]));
        assert!(!frame_fits(&dir.words, [7, 1, n - 1, 4]));
        assert!(!frame_fits(&dir.words, [0, 1, n, 4]));
        assert!(!frame_fits(&dir.words, [7, 2, n, 4]));
        let placeholder = [0u32; 4];
        assert_eq!(query(&dir.words, &placeholder, [7, 1, n, 4], at(9, 1, 0.0), S), 2);
        // Pages: the bound pool may be longer than cap * 132 and need not divide.
        let (dir, pool, _) = build([16, 16], 8, &hi, &lo);
        let n = dir.words.len() as u32;
        let mut long = pool.words.clone();
        long.extend_from_slice(&[0; 37]);
        assert!(frame_fits(&dir.words, [7, 1, n, long.len() as u32]));
        assert!(!frame_fits(&dir.words, [7, 1, n, 8 * 132 - 1]));
        assert_eq!(query(&dir.words, &long, [7, 1, n, long.len() as u32], at(5, 9, 0.0), S), 2);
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
            let all = COL_NEAR | COL_AUX_EMPTY | COL_SUPER;
            // R22: no cover mask under this day sun, the gate refuses it.
            let near_mask = COL_AUX_EMPTY | COL_NEAR;
            let columns = [0, COL_AUX_EMPTY, near_mask, COL_NEAR, COL_SUPER, all][round / 3 % 6];
            let (dir, pool, dirty) = build_with(grid, cap, columns, &hi, &lo, None);
            assert!(dirty.pages.len() as u32 <= cap);
            assert_eq!(DirBuf::validate(&dir.words, pool.words.len(), S, T), Ok(()));
            sound(grid, &dir, &pool, &hi, &lo);
        }
    }
}
