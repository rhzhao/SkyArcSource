// SkyArc 219 · 07 · P1 · sun-space index layout v27 (R27), MSL side.
// R27 (J07-R26-01): no format or rule change. The reader depth rule moved
// into the guarded fragment P1_DEPTH_READ07; s219_depth calls it.
// R22: no format change. The mask kind must follow the table's sun (day 1,
// dusk 2) or the table answers -1; `s219_depth` refuses subnormals as S4 does.
// R20 (N07-R6-06): no format change. `rows219` accepts a row mask only on a
// whole Upper entry that names its page; anywhere else a mask answers 0.
// R19 (N07-R4-05): no format change. `sun219_ref_abi` reads the mask column
// only for a whole entry beside its page (or page-less under the solo
// modifier), never for a partial entry; `aux219` takes the coarse entry and
// applies the record checks of S4 s4_summary07 (depths, range against the
// coarse upper bound, cover-entry rules); a bad record answers 0.
// R7: no new format. Every entry has an explicit-ABI form (sun219_ref_abi,
// near219_abi); the bare entries (sun219_ref, near219) accept the base ABI
// only. super219, aux219 and rows219 are helpers called after that check.
// R6: optional row-mask ABI (S219_MAGIC_ROWS). `sun219_ref_abi` takes the
// ABI from the control block and refuses any table of the other ABI;
// `rows219` reads the mask of rows known to be empty from the coarse entry.
// R4: shared bit-level sun gate, no rewrite of a fine -inf lower bound,
// (0, 0) pairs make no claim, aux mode read through `& 3`.
// Layout constants, the near-column reader for S5, the two optional column
// readers (aux, super) and a step-by-step reference lookup that mirrors
// layout.rs `query`. NOT compiled, never run on a GPU. S4 owns the production
// kernel (`sun219_checked`). This file defines no bindings: DIR is buffer 8,
// POOL buffer 9, the M2 control block buffer 10.
//
// frame = (snapshot, epoch, DIR words really bound, POOL words really bound),
// supplied by the host from S6. No length is ever taken from the table, and
// no length is taken modulo the page size: a pool of zero pages is legal.
//
// Fast-math rule of this file: a value reaches a floating point comparison
// only after its bit pattern proved it finite and inside the depth domain
// (|x| < 65536) or equal to the EMPTY marker. No comparison ever sees NaN or
// an infinity, including ray.y, the aux column and the summary column.

static constant uint S219_MAGIC = 0x07219001u;
static constant uint S219_MAGIC_ROWS = 0x07219002u;  // R6 row-mask ABI, optional
static constant uint S219_PAGE_MASK = 0x00ffffffu;   // page number in the coarse page word
static constant uint S219_ROWS_SHIFT = 24u;          // row mask above it, row ABI only
static constant uint S219_HEAD = 32u;
static constant uint S219_PAGE_WORDS = 132u;
static constant uint S219_AXIS_MAX = 2048u;
static constant uint S219_H_SNAPSHOT = 16u;
static constant uint S219_H_EPOCH = 17u;
static constant uint S219_H_CW = 18u;
static constant uint S219_H_CH = 19u;
static constant uint S219_H_MAGIC = 20u;
static constant uint S219_H_PAGE_CAP = 21u;
static constant uint S219_H_PAGE_WORDS = 22u;
static constant uint S219_H_FLAGS = 23u;      // 2 or 3 only
static constant uint S219_H_DIR_WORDS = 24u;  // 32 + 4*CW*CH, columns not counted
static constant uint S219_H_NEAR_BASE = 26u;  // 0 = no all-caster minimum column
static constant uint S219_H_AUX_BASE = 27u;   // 0 = no J07-01 mask column
static constant uint S219_H_AUX_MODE = 29u;   // 1 day empty mask, 2 dusk cover mask
static constant uint S219_H_SUPER_BASE = 30u; // 0 = no J07-R2-01 summary column
static constant uint S219_NEAR_XOR = 0xff800000u;
static constant uint S219_EMPTY = 0xc7c35000u;   // -100000.0f
static constant uint S219_INF = 0x7f800000u;
static constant uint S219_NEG_INF = 0xff800000u;

// Zero of either sign, or a NORMAL number with |x| < 65536. R22 (N07-R13-05):
// a subnormal is refused, as in S4 s4_depth07: under fast-math it may flush
// to zero and move a comparison across a threshold.
// R27 (J07-R26-01): the reader depth rule has one source. The fragment below
// is self-contained, delimited by the two marker lines and guarded, so that
// S4 and S5 can take it as it is and call p1_depth_read07 instead of keeping
// their own copies. The three numbers are those of layout.rs DEPTH_ABS_MASK,
// DEPTH_NORMAL_MIN and DEPTH_LIMIT.
// P1_DEPTH_READ07 BEGIN
#ifndef P1_DEPTH_READ07
#define P1_DEPTH_READ07 1
static constant uint P1_DEPTH_ABS_MASK07 = 0x7fffffffu;
static constant uint P1_DEPTH_NORMAL_MIN07 = 0x00800000u;
static constant uint P1_DEPTH_LIMIT07 = 0x47800000u;
inline bool p1_depth_read07(uint bits) {
    const uint m = bits & P1_DEPTH_ABS_MASK07;
    return m == 0u || (m >= P1_DEPTH_NORMAL_MIN07 && m < P1_DEPTH_LIMIT07);
}
#endif
// P1_DEPTH_READ07 END
inline bool s219_depth(uint bits) { return p1_depth_read07(bits); }
inline bool s219_finite(uint bits) { return (bits & 0x7fffffffu) < 0x7f800000u; }
// Both words are zero of either sign: zero fill, never a proof.
inline bool s219_zero_pair(uint a, uint b) { return ((a | b) & 0x7fffffffu) == 0u; }
// Shared sun gate (N07-R3-02, the rule C02 fixed for R4): every component is
// zero of either sign or a normal finite number, and y is a positive normal
// number. A subnormal may flush to zero under fast-math, so it is refused.
inline bool s219_comp_ok(uint bits) {
    const uint m = bits & 0x7fffffffu;
    return m == 0u || (m >= 0x00800000u && m < 0x7f800000u);
}
inline bool s219_sun_ok(metal::uint3 s) {
    return s219_comp_ok(s.x) && s219_comp_ok(s.z) && s.y >= 0x00800000u && s.y < 0x7f800000u;
}

// C02 classify on a pair whose members are each EMPTY or a depth.
// 0 ambiguous, 1 lit, 2 dark. `cover` false ignores the lower bound.
inline int s219_classify(uint hiBits, uint loBits, float z, bool cover) {
    if (!(hiBits == S219_EMPTY || s219_depth(hiBits))) return 0;
    const float hi = as_type<float>(hiBits);
    if (!cover || loBits == S219_EMPTY) return hi < z + 0.49f ? 1 : 0;
    // A lower bound that is neither EMPTY nor a depth (-inf included) is a bad
    // value: fall back. So is a (0, 0) pair.
    if (!s219_depth(loBits) || s219_zero_pair(hiBits, loBits)) return 0;
    const float lo = as_type<float>(loBits);
    if (lo > hi) return 0;
    if (hi < z + 0.49f) return 1;
    if (lo > z + 0.67f && hi < z + 965.85f) return 2;
    return 0;
}

// Complete all-caster minimum of coarse cell `ci`, for S5 only. Call it after
// the lookup returned 0 for the same ray and gave this `ci`. false: no proof.
// Valid for a whole built entry, with or without a page. Never for a partial
// page. The stored zero word decodes to -inf and is refused.
// R7: explicit ABI. `abi` is the control block's version. A directory whose
// magic is not exactly `abi`, or an unknown `abi`, gives no proof.
inline bool near219_abi(device const uint* dir, metal::uint4 frame, uint abi, uint ci, thread float& allMin) {
    if ((abi != S219_MAGIC && abi != S219_MAGIC_ROWS) || frame.z < S219_HEAD ||
        dir[S219_H_MAGIC] != abi) return false;
    const uint base = dir[S219_H_NEAR_BASE];
    const uint cw = dir[S219_H_CW], ch = dir[S219_H_CH];
    if (base == 0u || cw == 0u || ch == 0u || cw > S219_AXIS_MAX || ch > S219_AXIS_MAX) return false;
    const uint cells = cw * ch;
    if (ci >= cells || base < dir[S219_H_DIR_WORDS] || base > frame.z || cells > frame.z - base) return false;
    device const uint* e = dir + S219_HEAD + 4u * ci;
    if ((e[3] & 3u) < 2u || !s219_depth(e[0])) return false;   // unknown, empty, partial (+inf) or malformed
    const uint word = dir[base + ci];
    const uint bits = word ^ S219_NEAR_XOR;
    if (word == 0u || !s219_depth(bits)) return false;
    if (as_type<float>(bits) > as_type<float>(e[0])) return false;
    allMin = as_type<float>(bits);
    return true;
}
// Bare entry, base ABI only (R7: it now checks the magic). The row-mask path
// calls near219_abi with the control block's version.
inline bool near219(device const uint* dir, metal::uint4 frame, uint ci, thread float& allMin) {
    return near219_abi(dir, frame, S219_MAGIC, ci, allMin);
}

// R6 row mask in the high byte of the coarse page word `e2`.
//  1: the row of this pixel is known empty (row ABI only) -> lit.
//  0: malformed for this ABI -> ambiguous, the original query.
// -2: no claim, carry on with the mask column and the page.
// Call it only for a built, non-empty entry (state >= 2), after its coarse
// bounds failed to decide. It reads nothing.
// R20 (N07-R6-06): a mask is legal only on a whole Upper entry that names its
// page and carries its stamp (`paged`). On a page-less, partial or Cover
// entry it is malformed: 0, never lit by the mask.
inline int rows219(uint e2, uint abi, uint fy, uint state, bool partial, bool paged) {
    const uint rows = e2 >> S219_ROWS_SHIFT;
    if (abi != S219_MAGIC_ROWS) return rows != 0u ? 0 : -2;
    if (rows == 0u) return -2;
    if (rows == 0xffu || state != 2u || partial || !paged) return 0;
    return ((rows >> (fy & 7u)) & 1u) != 0u ? 1 : -2;
}

// J07-R2-01 summary column, one entry per 4x4 coarse cells. (cx, cy) is the
// coarse cell of this very pixel. 1 / 2 / 0: exactly what its coarse entry
// would answer. -2: no claim, read the coarse entry. Only a cover cell (map
// value 3) can ever return 2.
inline int super219(device const uint* dir, metal::uint4 frame, uint cx, uint cy, float z) {
    const uint base = dir[S219_H_SUPER_BASE];
    const uint mw = (dir[S219_H_CW] + 3u) >> 2u, mh = (dir[S219_H_CH] + 3u) >> 2u;
    if (base == 0u || base < dir[S219_H_DIR_WORDS] || base > frame.z || 4u * mw * mh > frame.z - base) return -2;
    device const uint* t = dir + base + 4u * ((cy >> 2u) * mw + (cx >> 2u));
    if (t[2] == 0u) return -2;
    const uint st = (t[2] >> (2u * (((cy & 3u) << 2u) | (cx & 3u)))) & 3u;
    if (st == 0u) return 0;
    if (st == 1u) return 1;
    if (s219_depth(t[0]) && as_type<float>(t[0]) < z + 0.49f) return 1;
    if (st == 3u && (dir[S219_H_FLAGS] & 1u) != 0u && s219_depth(t[1]) && s219_depth(t[3])) {
        const float s1 = as_type<float>(t[1]), s3 = as_type<float>(t[3]);
        if (!s219_zero_pair(t[1], t[3]) && s1 <= s3 && s1 > z + 0.67f && s3 < z + 965.85f) return 2;
    }
    return -2;
}

// J07-01 mask column. 1 or 2: the same answer the fine cell would give.
// 0: the fine cell cannot certify, skip the page. -2: no claim, read the page.
// An entry exists only for a whole entry with 64 valid cells: beside its page,
// or page-less when header bit 2 of the aux mode permits it (J07-R3-03). The
// mask kind is the low two bits of the mode.
// R19 (N07-R4-05): the caller passes the coarse entry of this cell (hiBits,
// loBits, state) and calls only for a WHOLE entry (state 2 or 3, not partial,
// hiBits a depth) that may read the column. A record that is not all zero and
// fails a check is a bad record: 0, the original query, no page read. The
// checks are those of S4 s4_summary07 and of layout.rs aux_verdict, one for
// one. Returning 1 here is "known empty, proven by this metadata alone".
inline int aux219(device const uint* dir, metal::uint4 frame, uint ci, uint k, float z,
                  uint hiBits, uint loBits, uint state) {
    const uint base = dir[S219_H_AUX_BASE], mode = dir[S219_H_AUX_MODE] & 3u;
    if (base == 0u || base < dir[S219_H_DIR_WORDS] || base > frame.z || 4u * ci + 4u > frame.z - base) return -2;
    device const uint* a = dir + base + 4u * ci;
    if ((a[0] | a[1] | a[2] | a[3]) == 0u) return -2;
    const bool bit = ((k < 32u ? a[2] >> k : a[3] >> (k - 32u)) & 1u) != 0u;
    const bool lower = (dir[S219_H_FLAGS] & 1u) != 0u;
    const bool coverEntry = state == 3u;
    // The upper bound of a whole entry: no value of its page lies above it.
    const float ceiling = as_type<float>(hiBits);
    if (mode == 1u) {
        // a0: least upper bound of an occupied cell. a1: greatest lower bound,
        // or EMPTY when no cell has one, which a cover entry cannot say.
        if (!s219_depth(a[0]) || s219_zero_pair(a[0], a[1])) return 0;
        if (a[1] == S219_EMPTY ? coverEntry : (!lower || !s219_depth(a[1]))) return 0;
        const float a0 = as_type<float>(a[0]), a1 = as_type<float>(a[1]);
        if (a0 > ceiling || a1 > ceiling || (coverEntry && (a[2] | a[3]) != 0u)) return 0;
        if (bit) return 1;
        return (a0 >= z + 0.49f && (a1 <= z + 0.67f || a0 >= z + 965.85f)) ? 0 : -2;
    }
    if (mode == 2u) {
        // a0: least lower bound of a covered cell. a1: their greatest upper
        // bound. A cover entry covers all 64 cells with its own two bounds.
        if ((a[2] | a[3]) == 0u || !s219_depth(a[0]) || !s219_depth(a[1]) || s219_zero_pair(a[0], a[1])) return 0;
        const float a0 = as_type<float>(a[0]), a1 = as_type<float>(a[1]);
        if (a0 > a1 || a1 > ceiling) return 0;
        if (coverEntry && (a[0] != loBits || a[1] != hiBits || a[2] != 0xffffffffu || a[3] != 0xffffffffu)) return 0;
        if (bit && lower && a0 > z + 0.67f && a1 < z + 965.85f) return 2;
    }
    return -2;
}

// -1 outside, 0 ambiguous, 1 certainly lit, 2 certainly dark.
// `o` is the shaded point already lifted by 0.12 m, `ray` is g.sun.xyz of this frame.
// The caller (M2) has already gated optics and sun.w on their bit patterns.
// R6: `abi` is the layout version the host put into the control block,
// S219_MAGIC or S219_MAGIC_ROWS. DIR, POOL and control must agree: a table
// whose magic is not exactly `abi` is refused, so an old table never survives
// an ABI switch and a row-mask table is never read by a base reader.
inline int sun219_ref_abi(device const uint* dir, device const uint* pool, metal::uint4 frame,
                          uint abi, metal::float3 o, metal::float3 ray) {
    if (abi != S219_MAGIC && abi != S219_MAGIC_ROWS) return -1;
    // 1. Host key and lengths first. Nothing below reads beyond frame.z / frame.w.
    if (frame.x == 0u || frame.y == 0u || frame.z < S219_HEAD) return -1;
    if (dir[S219_H_SNAPSHOT] != frame.x || dir[S219_H_EPOCH] != frame.y ||
        dir[S219_H_MAGIC] != abi || dir[3] != as_type<uint>(32.0f) ||
        dir[S219_H_PAGE_WORDS] != S219_PAGE_WORDS || (dir[S219_H_FLAGS] & ~1u) != 2u) return -1;
    const uint cw = dir[S219_H_CW], ch = dir[S219_H_CH];
    if (cw == 0u || ch == 0u || cw > S219_AXIS_MAX || ch > S219_AXIS_MAX) return -1;
    const uint table = S219_HEAD + 4u * cw * ch;
    // Logical capacity against the bound length, integer division, no modulo.
    if (dir[S219_H_DIR_WORDS] != table || table > frame.z ||
        dir[S219_H_PAGE_CAP] > frame.w / S219_PAGE_WORDS) return -1;
    // 2. All sixteen header floats finite BEFORE anything is compared. The sun
    //    must match bit for bit, so ray is finite too once this passes.
    for (uint i = 0u; i < 16u; ++i) if (!s219_finite(dir[i])) return -1;
    if (metal::any(as_type<metal::uint3>(ray) != metal::uint3(dir[0], dir[1], dir[2]))) return -1;
    // Above the horizon: y a positive NORMAL number, no subnormal component
    // (a subnormal may flush to zero under fast-math). Tested on the bits.
    if (!s219_sun_ok(as_type<metal::uint3>(ray))) return -1;
    // R22 (N07-R9-09): the mask kind follows this table's sun, day (y above
    // 0.5) the empty mask 1, below it the cover mask 2. Otherwise the whole
    // table is unusable, as in S4 s4_decode07.
    if (dir[S219_H_AUX_BASE] != 0u &&
        (dir[S219_H_AUX_MODE] & 3u) != (dir[1] > 0x3f000000u ? 1u : 2u)) return -1;
    if (metal::any((as_type<metal::uint3>(o) & metal::uint3(0x7fffffffu)) >= metal::uint3(0x47000000u))) return -1;
    const metal::float4 u = as_type<metal::float4>(metal::uint4(dir[4], dir[5], dir[6], dir[7]));
    const metal::float4 v = as_type<metal::float4>(metal::uint4(dir[8], dir[9], dir[10], dir[11]));
    const metal::float4 dim = as_type<metal::float4>(metal::uint4(dir[12], dir[13], dir[14], dir[15]));
    if (!metal::all(dim.zw > metal::float2(0.0f))) return -1;
    // 3. Fine cell, same expression and order as SS07 solar31. dx and dy are independent.
    const metal::float2 cell = (metal::float2(metal::dot(o, u.xyz), metal::dot(o, v.xyz)) - metal::float2(u.w, v.w)) / dim.zw;
    if (metal::any((as_type<metal::uint2>(cell) & metal::uint2(0x7fffffffu)) >= metal::uint2(S219_INF))) return -1;
    if (!metal::all((cell >= metal::float2(0.0f)) & (cell < dim.xy))) return -1;
    const metal::uint2 f = metal::uint2(cell);
    const float z = metal::dot(o, ray);
    if (!s219_depth(as_type<uint>(z))) return -1;
    const metal::uint2 c2 = f >> metal::uint2(3u);
    // 4. Optional summary, then one 16-byte coarse read. Coarse cell = fine cell >> 3, exact.
    const int s = super219(dir, frame, c2.x, c2.y, z);
    if (s != -2) return s;
    const uint ci = c2.y * cw + c2.x;
    device const uint* e = dir + S219_HEAD + 4u * ci;
    const uint seal = e[3], state = seal & 3u;
    if (state == 0u) return 0;                             // unknown: no bounds, no page, no columns
    if (state == 1u) return (e[0] == S219_EMPTY && e[1] == S219_EMPTY && e[2] == 0u && seal == 1u) ? 1 : 0;
    const bool lower = (dir[S219_H_FLAGS] & 1u) != 0u;
    const bool partial = state == 2u && e[0] == S219_INF && e[1] == S219_NEG_INF;
    if (!partial) {
        // A built non-empty coarse entry carries a real depth, never EMPTY.
        const bool cover = state == 3u && lower;
        if (!s219_depth(e[0]) || (cover && !s219_depth(e[1]))) return 0;
        const int c = s219_classify(e[0], e[1], z, cover);
        if (c != 0) return c;
    }
    // 5. Optional mask column, then the page. A page fault is ambiguous, never empty.
    // 5a. R6 row mask, from the 16 bytes already read. Base ABI: a set high
    //     byte is malformed, fall back. Row ABI: bit (f.y & 7) set means the
    //     whole row is known empty, which is what any of its cells would say.
    //     A zero bit claims nothing. A missing page is never an empty row.
    const int r = rows219(e[2], abi, f.y, state, partial,
                          (e[2] & S219_PAGE_MASK) != 0u && (seal >> 2u) != 0u);
    if (r != -2) return r;
    const uint k = (f.y & 7u) * 8u + (f.x & 7u);
    // The page number is the low 24 bits only.
    const uint page = e[2] & S219_PAGE_MASK, code = seal >> 2u;
    // 5b. R19 (N07-R4-05): the mask column is read only for a whole entry, and
    //     only beside its page or, page-less, under the solo modifier (bit 2 of
    //     the aux mode) with no stamp. A partial entry never reads it.
    const bool solo = (dir[S219_H_AUX_MODE] & 4u) != 0u;
    if (!partial && (page != 0u || (solo && code == 0u))) {
        const int m = aux219(dir, frame, ci, k, z, e[0], e[1], state);
        if (m != -2) return m;
    }
    // Offset, capacity, stamp and owner are all checked before the fine cell is read.
    if (page == 0u || page > dir[S219_H_PAGE_CAP] || code == 0u) return 0;
    device const uint* p = pool + (page - 1u) * S219_PAGE_WORDS;
    const uint bit = (k < 32u ? p[2] >> k : p[3] >> (k - 32u)) & 1u;
    if (p[0] != code || p[1] != ci || bit == 0u) return 0;
    // 6. Fine cell. The stored lower bound is passed on unchanged: -inf is a
    //    failed bound and falls back inside s219_classify (N07-R3-03). Known
    //    empty is only ever the EMPTY bit pattern under a set valid bit.
    return s219_classify(p[4u + 2u * k], p[5u + 2u * k], z, lower);
}

// Base ABI entry, unchanged behaviour: a row-mask table is refused here.
inline int sun219_ref(device const uint* dir, device const uint* pool, metal::uint4 frame,
                      metal::float3 o, metal::float3 ray) {
    return sun219_ref_abi(dir, pool, frame, S219_MAGIC, o, ray);
}
