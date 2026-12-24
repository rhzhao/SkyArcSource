// R02 07/S4 R23. The only inputs are the two immutable P1 buffers, lifted
// origin, exact sun direction and the trusted S6 binding for this frame.
// C02 public result: -1 invalid, 0 unresolved, 1 lit, 2 near dark.
// 4 continues lookup. 5 is internal and cannot authorize a floor by itself.
// Neither internal code is ever a ray verdict.
inline bool s4_depth07(uint bits) {
    const uint a = bits & 0x7fffffffu;
    return a == 0u || (a >= 0x00800000u && a < 0x47800000u);
}

inline bool s4_zero_pair07(uint a, uint b) {
    // Both signs count as zero for a geometric pair. In contrast a
    // disabled AUX record must be four literal zero words.
    return ((a | b) & 0x7fffffffu) == 0u;
}

inline bool s4_finite4_07(metal::uint4 bits) {
    const metal::uint4 a = bits & metal::uint4(0x7fffffffu);
    return metal::all((a == metal::uint4(0u)) |
                      ((a >= metal::uint4(0x00800000u)) & (a < metal::uint4(0x7f800000u))));
}

// C02 comp_ok for unit vectors. Both signed zeros are valid components,
// but a subnormal would change the projection under flush-to-zero.
inline bool s4_axis07(metal::uint3 bits) {
    const metal::uint3 a = bits & metal::uint3(0x7fffffffu);
    return metal::all((a == metal::uint3(0u)) |
                      ((a >= metal::uint3(0x00800000u)) & (a < metal::uint3(0x40000000u))));
}

// Both lanes have been checked as integer bits. For ordered finite
// bounds, a near-cover proof and an empty-ray proof are disjoint.
inline int s4_pair07(float upper, float lower, float z, bool day) {
    if (lower > upper) return -1;
    if (day) {
        if (upper < z + 0.49f) return 1;
        if (lower > z + 0.67f && upper < z + 965.85f) return 2;
    } else {
        if (lower > z + 0.67f && upper < z + 965.85f) return 2;
        if (upper < z + 0.49f) return 1;
    }
    return 0;
}

// JM-R3-01. Private to this ray. All paths except a checked unresolved
// candidate leave ci invalid and nearBase zero. S5 alone reads allMin.
struct S07NearCtx {
    uint ci, nearBase, coarseHiBits, coarseLoBits, state;
    float hi, z;
    bool lower;
};

// S5 compact input. Zero cannot be a NEAR address (even the header
// occupies 32 words). An invalid candidate never triggers a NEAR read.
struct S07NearMin { uint address; float ceiling, z; };
typedef S07NearMin S07NearLite;

struct S4Work07 {
    uint ci;
    uint k;
    uint slot;
    uint pageCap;
    uint code;
    float z;
    uint nearBase, coarseHiBits, coarseLoBits, state;
    bool lower;
    bool complete;
    bool readRows;
};

// Only the control selects a representation. The host binds both buffers
// from a single approved ticket. A missing or revoked binding is not a
// representation, and DIR may not select the reader by itself.
inline bool s4_binding07(device const uint* dir, metal::uint4 frame, uint version) {
    const bool allowRows = false; // S4_ABI_ROWS
    if (version != 0x07219001u && !(allowRows && version == 0x07219002u)) return false;
    // At least one 4-word coarse record follows the header. An empty
    // physical page set still has the four-word M2 placeholder binding.
    if (frame.x == 0u || frame.y == 0u || frame.z < 36u || frame.w < 4u) return false;
    return dir[20] == version;
}

// P1 e2, common to both read orders. A sealed S3 row is a property
// of a complete, allocated Upper. Partial Upper is rejected below when
// its depth words are available. Never treat missing validity as empty.
inline bool s4_page07(uint encoded, uint code, uint state, uint cap, bool readRows,
                      thread uint& page, thread uint& rows) {
    page = encoded & 0x00ffffffu;
    rows = encoded >> 24u;
    if (page > cap || ((page == 0u) != (code == 0u))) return false;
    if (rows == 0u) return true;
    return readRows && rows != 0xffu && state == 2u && page != 0u;
}

inline bool s4_row_empty07(uint rows, uint k) {
    return k < 64u && (rows & (1u << (k >> 3u))) != 0u;
}

// Only State::Empty can call this. Zero page alone has no visibility.
inline int s4_empty_record07(uint page, uint code, uint h, uint l) {
    const uint empty = as_type<uint>(-100000.0f);
    return page == 0u && code == 0u && h == empty && l == empty ? 1 : -1;
}

// After s4_page07: a row can settle visibility only on a complete
// allocated Upper. Partial has no such proof, and cannot export NEAR.
inline int s4_upper07(uint h, uint l, uint rows, bool allocated, thread S4Work07& q) {
    if (l != 0xff800000u) return -1;
    if (h == 0x7f800000u) {
        if (!allocated || rows != 0u) return -1;
        q.complete = false;
        q.nearBase = 0u;
        return 4;
    }
    if (!s4_depth07(h)) return -1;
    if (as_type<float>(h) < q.z + 0.49f || s4_row_empty07(rows, q.k)) return 1;
    q.complete = true;
    q.coarseHiBits = h;
    q.coarseLoBits = l;
    return 4;
}

// The cap already fits the actual POOL binding. Require a tagged slot
// and a cell in this page before multiplying an offset or fetching a word.
inline bool s4_slot07(uint slot, uint cap, uint code, uint k) {
    return slot < cap && code != 0u && k < 64u;
}

// Internal continuations (4, 5) and S5's far-only result (3) cannot be
// observed through a public S4 call, even if a reader declines a record.
inline int s4_public07(int c) {
    return c == 0 || c == 1 || c == 2 ? c : -1;
}

// Both compact exporters arrive with a checked fine pair. An Upper
// caps the independent minimum at fine hi, a Cover at coarse lo.
inline void s4_write_min07(thread S07NearMin& dst, uint address, uint bottom,
                           float hi, float z) {
    if (address < 36u || !s4_depth07(as_type<uint>(hi)) ||
        !s4_depth07(as_type<uint>(z))) return;
    if (bottom != 0xff800000u) {
        if (!s4_depth07(bottom) || as_type<float>(bottom) > hi) return;
        hi = as_type<float>(bottom);
    }
    // A closed interval cannot support S5. Do not even export its address.
    // The consumer still checks its own cut and the actual allMin word.
    if (hi <= z + 966.15f) return;
    dst.ceiling = hi;
    dst.z = z;
    dst.address = address;
}

inline int s4_finish_min07(int result, uint words, thread S07NearMin& dst) {
    const int c = s4_public07(result);
    if (c != 0 || dst.address < 36u || dst.address >= words) dst = S07NearMin{};
    return c;
}

inline void s4_candidate07(thread S07NearCtx& ctx, S4Work07 q, float hi) {
    if (!q.complete || q.code == 0u || q.nearBase < 36u || !s4_depth07(q.coarseHiBits) ||
        !s4_depth07(as_type<uint>(hi)) || hi > as_type<float>(q.coarseHiBits)) return;
    ctx.ci = q.ci;
    ctx.nearBase = q.nearBase;
    ctx.coarseHiBits = q.coarseHiBits;
    ctx.coarseLoBits = q.coarseLoBits;
    ctx.state = q.state;
    ctx.hi = hi;
    ctx.z = q.z;
    ctx.lower = q.lower;
}

// Only checked fine cells reach this overload. Rejected cells, no page
// and AUX-only conclusions leave the three words zero. S5 owns the cut.
inline void s4_candidate07(thread S07NearMin& lite, S4Work07 q, float hi) {
    if (!q.complete || q.code == 0u || q.nearBase < 36u || !s4_depth07(q.coarseHiBits) ||
        !s4_depth07(as_type<uint>(hi)) || hi > as_type<float>(q.coarseHiBits)) return;
    if (q.state == 2u) {
        if (q.coarseLoBits != 0xff800000u) return;
    } else if (q.state == 3u) {
        if (!q.lower || q.coarseLoBits == 0xff800000u ||
            s4_zero_pair07(q.coarseHiBits, q.coarseLoBits)) return;
    } else return;
    s4_write_min07(lite, q.nearBase + q.ci, q.coarseLoBits, hi, q.z);
}

// A plain visibility query has no residual payload at all.
inline void s4_candidate07(thread uint&, S4Work07, float) {}

// Preserve the S5 anchor. No caller, including the old diagnostic path,
// may inherit an address or a cell id from a skipped fine read.
inline void s4_coarse_only07(thread S07NearCtx&, S4Work07, float) {}
inline void s4_coarse_only07(thread S07NearMin&, S4Work07, float) {}
inline void s4_coarse_only07(thread uint&, S4Work07, float) {}

// Presence of a NEAR column alone never requests a second depth word.
inline uint s4_order_near07(thread uint&, uint) { return 0u; }
inline uint s4_order_near07(thread S07NearMin&, uint base) { return base; }
inline uint s4_order_near07(thread S07NearCtx&, uint base) { return base; }

struct S4Head07 {
    metal::uint4 u, v, dim;
    metal::uint4 grid; // cw, cap, flags, near base
    metal::uint4 columns; // aux base, super base, AUX_SOLO, checked light mode
};

// P1 super_reduce. A missing member has no verdict. A silent tile must
// be four zero words. Validate even the lanes unused by an Empty proof.
inline int s4_tile_proof07(uint map, uint state, uint top, uint low, uint high,
                           float z, bool lower, bool day) {
    if (map == 0u) return (top | low | high) == 0u ? 4 : -1;
    const uint built = (map >> 1u) & 0x55555555u;
    const uint cover = built & map;
    if (!s4_depth07(low) || !s4_depth07(high)) return -1;
    if (cover == 0u) {
        if ((low | high) != 0u) return -1;
    } else if (!lower || s4_zero_pair07(low, high) ||
               as_type<float>(low) > as_type<float>(high)) return -1;
    // Only a partial Upper can introduce +inf. Require the raw record
    // for this member instead of certifying from an unbounded tile.
    if (top == 0x7f800000u) return (built & ~map) != 0u ? 4 : -1;
    if (!s4_depth07(top) || (built == 0u && top != 0u)) return -1;
    const float maximum = as_type<float>(top);
    if (cover != 0u && as_type<float>(high) > maximum) return -1;
    if (cover != 0u && built == cover && top != high) return -1;
    if (state == 1u) return 1;
    if (day && maximum < z + 0.49f) return 1;
    if (state == 3u && as_type<float>(low) > z + 0.67f &&
        as_type<float>(high) < z + 965.85f) return 2;
    return !day && maximum < z + 0.49f ? 1 : 4;
}

// Only these two coarse words are needed to check a fine pair. In a
// partial Upper the sentinels suppress both comparisons, never prove a hit.
inline metal::uint2 s4_span07(S4Work07 q) {
    return q.complete ? metal::uint2(q.coarseHiBits, q.coarseLoBits)
                      : metal::uint2(0x7f800000u, 0xff800000u);
}

inline bool s4_hi_fits07(uint top, uint h) {
    return s4_depth07(h) && (top == 0x7f800000u || as_type<float>(h) <= as_type<float>(top));
}

inline bool s4_lo_fits07(uint bottom, uint l) {
    if (l == as_type<uint>(-100000.0f)) return bottom == 0xff800000u;
    return s4_depth07(l) && (bottom == 0xff800000u || as_type<float>(l) >= as_type<float>(bottom));
}

inline bool s4_within07(metal::uint2 span, uint h, uint l) {
    const uint emptyBits = as_type<uint>(-100000.0f);
    if (h == emptyBits) return l == emptyBits && span.y == 0xff800000u;
    return s4_hi_fits07(span.x, h) && s4_lo_fits07(span.y, l) && !s4_zero_pair07(h, l);
}

// S4_BASE_READERS
inline metal::uint4 s4_load4_07(device const uint* p) {
    return metal::uint4(p[0], p[1], p[2], p[3]);
}

inline metal::uint2 s4_load2_07(device const uint* p, bool day) {
    const uint a = p[day ? 0u : 1u];
    const uint b = p[day ? 1u : 0u];
    return day ? metal::uint2(a, b) : metal::uint2(b, a);
}

// S4_READ_BEGIN
inline metal::uint4 s4_record07(device const uint* base, uint offset) {
    return s4_load4_07(base + offset);
}

inline metal::uint2 s4_cell07(device const uint* base, uint offset, bool day) {
    return s4_load2_07(base + offset, day);
}
// S4_READ_END

// P1 v3, COL_SUPER. Before publication P1 re-reduces every nonzero
// summary from the same DIR. No state is inherited from a neighbour.
inline int s4_super07(device const uint* dir, uint base, metal::uint2 c,
                      uint cw, float z, bool lower, bool day) {
    const uint tile = (c.y >> 2u) * ((cw + 3u) >> 2u) + (c.x >> 2u);
    const uint sub = ((c.y & 3u) << 2u) | (c.x & 3u);
    const metal::uint4 s = s4_record07(dir, base + 4u * tile);
    const uint state = (s.z >> (2u * sub)) & 3u;
    if (s.z != 0u && state == 0u) return 0;
    return s4_tile_proof07(s.z, state, s.x, s.y, s.w, z, lower, day);
}

// S4_SHARED_AUX
// 0 is a rejected record. Only a valid negative shortcut returns 5.
// Both outcomes skip the fine read and prohibit a residual address.
inline int s4_summary07(metal::uint4 aux, S4Work07 q, uint state, float ceiling, bool day) {
    const uint a = aux[0], b = aux[1];
    const uint low = aux[2], high = aux[3];
    if ((a | b | low | high) == 0u) return 4;
    const uint word = q.k < 32u ? low : high;
    const bool marked = (word & (1u << (q.k & 31u))) != 0u;
    if (day) {
        if (!s4_depth07(a) || s4_zero_pair07(a, b)) return 0;
        if (b == as_type<uint>(-100000.0f) ? state == 3u : (!q.lower || !s4_depth07(b))) return 0;
        const float minOccupied = as_type<float>(a);
        const float maxCover = as_type<float>(b);
        if (minOccupied > ceiling || maxCover > ceiling ||
            (state == 3u && (low | high) != 0u)) return 0;
        if (marked) return 1;
        if (minOccupied >= q.z + 0.49f &&
            (maxCover <= q.z + 0.67f || minOccupied >= q.z + 965.85f)) return 5;
    } else {
        if ((low | high) == 0u || !s4_depth07(a) || !s4_depth07(b) || s4_zero_pair07(a, b)) return 0;
        const float coverLo = as_type<float>(a);
        const float coverHi = as_type<float>(b);
        if (coverLo > coverHi || coverHi > ceiling) return 0;
        if (state == 3u && (a != q.coarseLoBits || b != q.coarseHiBits ||
                            low != 0xffffffffu || high != 0xffffffffu)) return 0;
        if (marked && q.lower && coverLo > q.z + 0.67f && coverHi < q.z + 965.85f) return 2;
    }
    return 4;
}

// S4_SCALAR_AUX
// Read each requested word once. A suppressed half is irrelevant to the
// selected bit and to every whole-mask test in s4_summary07.
inline int s4_order_aux07(device const uint* a, S4Work07 q, bool day) {
    const uint side = q.k >> 5u;
    const uint mask = a[2u + side];
    if (q.code == 0u && (mask & (1u << (q.k & 31u))) == 0u) return 0;
    const bool cover = q.state == 3u;
    if (day && cover && mask != 0u) return 0;
    // A dusk Cover reaching AUX was already inconclusive. A live record
    // must repeat both checked bounds exactly, so it cannot improve that
    // verdict. Validate the repetition even on the fine-first route.
    if (!day && cover) {
        if (mask != 0u && mask != 0xffffffffu) return 0;
        if (a[3u - side] != mask) return 0;
        if (mask == 0u) return (a[0] | a[1]) == 0u ? 4 : 0;
        if (a[0] != q.coarseLoBits || a[1] != q.coarseHiBits) return 0;
        return 4;
    }
    const uint first = a[0];
    const uint second = a[1];
    // The other half cannot rescue an invalid pair. Preserve a possibly
    // disabled record until its other half has actually been observed.
    if (s4_zero_pair07(first, second)) {
        if ((first | second | mask) != 0u) return 0;
        return a[3u - side] == 0u ? 4 : 0;
    }
    // Both halves are significant on Cover. Upper needs the other
    // half only for a disabled record or a possibly empty dusk mask.
    const bool both = cover || (!day && mask == 0u);
    const uint other = both ? a[3u - side] : 0u;
    const uint low = side == 0u ? mask : other;
    const uint high = side == 0u ? other : mask;
    return s4_summary07(metal::uint4(first, second, low, high), q, q.state,
                        as_type<float>(q.coarseHiBits), day);
}

// J07-R7-02. Called only after an inconclusive but well-formed coarse
// record. Partial Upper has no finite span and must reach its own cell.
// A true result rejects the optimization, never the original ray.
inline bool s4_dead_tail07(thread S4Work07& q) {
    if (!q.complete) return false;
    const float hi = as_type<float>(q.coarseHiBits);
    if (q.state == 2u) {
        if (hi <= q.z + 966.15f) q.nearBase = 0u;
        return false;
    }
    const float lo = as_type<float>(q.coarseLoBits);
    if (lo <= q.z + 966.15f) q.nearBase = 0u;
    // A whole Cover bounds every fine pair. Far Cover still needs
    // a checked page when an independent all-caster floor could help.
    return (lo >= q.z + 0.49f && hi <= q.z + 0.67f) ||
           (lo >= q.z + 965.85f && q.nearBase == 0u);
}

// S4_SLOT
// Every caller has validated the encoded page/code pair. A zero page
// therefore has zero code. Only SOLO can authorize its own AUX record.
inline bool s4_aux_open07(uint base, uint page, bool solo, bool complete) {
    return complete && base != 0u && (page != 0u || solo);
}

// A rejected page has no payload address. Slot zero is real.
inline uint s4_slot_address07(device const uint* pool, uint slot, uint cap,
                              uint code, uint ci, uint k, bool complete) {
    if (!s4_slot07(slot, cap, code, k)) return 0u;
    const uint base = slot * 132u;
    if (pool[base] != code || pool[base + 1u] != ci) return 0u;
    // P1 page_agrees: a whole page supports a whole-cell floor only
    // with both halves valid. Partial metadata promises no such floor.
    if (complete) {
        if ((pool[base + 2u] & pool[base + 3u]) != 0xffffffffu) return 0u;
    } else if ((pool[base + 2u + (k >> 5u)] & (1u << (k & 31u))) == 0u) return 0u;
    return base + 4u + 2u * k;
}

// For a real page an AUX hit must describe this very cell. A daylight
// Empty mask cannot be corroborated by a nonempty but lit pair.
inline int s4_claim_pair07(int claim, uint h, uint l, S4Work07 q) {
    if (!s4_within07(s4_span07(q), h, l)) return 0;
    const uint empty = as_type<uint>(-100000.0f);
    if (claim == 1) return h == empty && l == empty ? 1 : 0;
    if (claim != 2 || !q.lower || h == empty || l == empty) return 0;
    const float lo = as_type<float>(l), hi = as_type<float>(h);
    return lo <= hi && lo > q.z + 0.67f && hi < q.z + 965.85f ? 2 : 0;
}

// Call only after the column gate. Only an explicitly authorized SOLO
// may attest without a page. Neither refusal nor exclusion exports NEAR.
inline int s4_confirm07(device const uint* pool, uint page, bool solo,
                        S4Work07 q, int claim) {
    if (!q.complete || (claim != 1 && claim != 2)) return 0;
    if (page == 0u) return solo && q.code == 0u ? claim : 0;
    const uint addr = s4_slot_address07(pool, page - 1u, q.pageCap, q.code, q.ci, q.k, true);
    if (addr == 0u) return 0;
    return s4_claim_pair07(claim, pool[addr], pool[addr + 1u], q);
}

// S4_BASE_COARSE
// Only a complete coarse certificate can skip the POOL. The paired
// infinity sentinel in a partial page is metadata, never a float bound.
inline int s4_coarse07(device const uint* dir, device const uint* pool, uint cap, uint auxBase, bool solo,
                       thread S4Work07& q, bool day) {
    const metal::uint4 entry = s4_record07(dir, 32u + 4u * q.ci);
    const uint seal = entry[3];
    const uint state = seal & 3u;
    if (state == 0u) return 0;
    const uint code = seal >> 2u;
    uint page, rows;
    if (!s4_page07(entry[2], code, state, cap, q.readRows, page, rows)) return -1;
    if (state == 1u) return s4_empty_record07(page, code, entry.x, entry.y);

    // Read the promising lane first. A tagged UPPER never implies cover.
    if (state == 2u) {
        const int upper = s4_upper07(entry.x, entry.y, rows, page != 0u, q);
        if (upper != 4) return upper;
    } else {
        if (!q.lower) return -1;
        const uint a = entry[day ? 0u : 1u];
        if (!s4_depth07(a)) return -1;
        const uint b = entry[day ? 1u : 0u];
        if (!s4_depth07(b) || s4_zero_pair07(a, b)) return -1;
        const int cert = s4_pair07(as_type<float>(day ? a : b),
                                   as_type<float>(day ? b : a), q.z, day);
        if (cert != 0) return cert;
        q.complete = true;
        q.coarseHiBits = entry.x;
        q.coarseLoBits = entry.y;
    }
    q.state = state;
    q.code = code;
    // SOLO grants access to an independently reduced DIR record, never
    // to a missing page. Evictions clear both AUX and NEAR before publish.
    if (s4_aux_open07(auxBase, page, solo, q.complete)) {
        const int summary = s4_summary07(s4_record07(dir, auxBase + 4u * q.ci), q,
                                         q.state, as_type<float>(q.coarseHiBits), day);
        if (summary != 4) return s4_confirm07(pool, page, solo, q, summary);
    }
    if (page == 0u) return 0;
    q.slot = page - 1u;
    return 4;
}

// S4_SHARED_PROJECTION
// Called only after s4_binding07. The host has validated the sealed CPU
// DIR including the projection basis and pinned the pair for all passes.
inline bool s4_decode07(device const uint* dir, metal::float3 ray,
                        metal::uint4 frame, thread S4Head07& head) {
    // Reject unsupported directions before touching the grid or columns.
    // Positive y in the admitted interval is already normal and finite.
    const metal::uint3 sun = as_type<metal::uint3>(ray);
    if (sun.y < as_type<uint>(0.0523f) || sun.y >= 0x40000000u) return false;
    const metal::uint2 xz = sun.xz & metal::uint2(0x7fffffffu);
    if (metal::any((xz >= metal::uint2(0x40000000u)) |
                   ((xz != metal::uint2(0u)) & (xz < metal::uint2(0x00800000u))))) return false;
    if (dir[16] != frame.x || dir[17] != frame.y ||
        dir[3] != as_type<uint>(32.0f) ||
        dir[22] != 132u) return false;
    if (metal::any(sun != metal::uint3(dir[0], dir[1], dir[2])) ||
        metal::abs(metal::dot(ray, ray) - 1.0f) > 4e-6f) return false;
    const uint flags = dir[23];
    if ((flags & ~1u) != 2u) return false;
    const uint logical = dir[24], cap = dir[21];
    if (logical < 32u || logical > frame.z || cap >= (1u << 24u)) return false;
    // With the page-number cap above, 132 * cap fits a uint.
    if (cap * 132u > frame.w) return false;
    const uint cw = dir[18], ch = dir[19];
    const uint widthBits = dir[12], heightBits = dir[13];
    if (cw == 0u || ch == 0u || cw > 2048u || ch > 2048u) return false;
    const uint count = cw * ch;
    if (logical != 32u + 4u * count ||
        widthBits != as_type<uint>(float(cw << 3u)) ||
        heightBits != as_type<uint>(float(ch << 3u))) return false;

    // Validate the optional columns against actual capacity AND each
    // other. At most 2048^2 entries; every computed end fits in uint.
    // The mode belongs to this ray, including when there is no AUX column.
    // No raw header bit selects a different period or changes the projection.
    const uint expected = sun.y > 0x3f000000u ? 1u : 2u;
    // S4_TAIL_BEGIN
    const uint used = dir[28];
    if (used != 0u && (used <= logical || used > frame.z)) return false;
    const uint nearBase = dir[26], auxBase = dir[27], rawMode = dir[29];
    const uint superBase = dir[30];
    if (used == 0u) {
        if ((nearBase | auxBase | rawMode | superBase) != 0u) return false;
    } else {
        uint end = logical;
        if (nearBase != 0u) {
            if (nearBase != end) return false;
            end += count;
        }
        if (auxBase != 0u) {
            if (auxBase != end || (rawMode & ~4u) != expected ||
                (expected == 2u && (flags & 1u) == 0u)) return false;
            end += 4u * count;
        } else if (rawMode != 0u) return false;
        if (superBase != 0u) {
            if (superBase != end) return false;
            end += 4u * ((cw + 3u) >> 2u) * ((ch + 3u) >> 2u);
        }
        if (end != used) return false;
    }
    // S4_TAIL_END
    const metal::uint4 ub(dir[4], dir[5], dir[6], dir[7]);
    const metal::uint4 vb(dir[8], dir[9], dir[10], dir[11]);
    const metal::uint4 db(widthBits, heightBits, dir[14], dir[15]);
    // The axes already passed the stronger bounded check. Width and
    // height matched exact positive integers. Only four fields remain.
    if (!s4_axis07(ub.xyz) || !s4_axis07(vb.xyz) ||
        !s4_finite4_07(metal::uint4(ub.w, vb.w, db.zw))) return false;
    const metal::float4 dim = as_type<metal::float4>(db);
    if (metal::any(dim.zw < metal::float2(0.125f)) ||
        metal::any(dim.zw > metal::float2(16.0f)) ||
        metal::any(dim.xy * dim.zw > metal::float2(65536.0f))) return false;
    head.u = ub;
    head.v = vb;
    head.dim = db;
    head.grid = metal::uint4(cw, cap, flags, nearBase);
    head.columns = metal::uint4(auxBase, superBase, rawMode & 4u, expected);
    return true;
}

inline int s4_project07(device const uint* dir, metal::float3 o, metal::float3 ray,
                        metal::uint4 frame, thread S4Head07& head,
                        thread metal::uint2& fine, thread float& z) {
    const metal::uint3 mag = as_type<metal::uint3>(o) & metal::uint3(0x7fffffffu);
    if (metal::any((mag >= metal::uint3(0x47000000u)) |
                   ((mag != metal::uint3(0u)) & (mag < metal::uint3(0x00800000u))))) return -1;
    if (!s4_decode07(dir, ray, frame, head)) return -1;
    const metal::float4 u = as_type<metal::float4>(head.u);
    const metal::float4 v = as_type<metal::float4>(head.v);
    const metal::float4 dim = as_type<metal::float4>(head.dim);

    // Preserve SS07 FP32 arithmetic, including independent pitches.
    const metal::float2 cell = (metal::float2(metal::dot(o, u.xyz), metal::dot(o, v.xyz))
                               - metal::float2(u.w, v.w)) / dim.zw;
    const metal::uint2 coord = as_type<metal::uint2>(cell);
    if (!s4_depth07(coord.x) || !s4_depth07(coord.y) ||
        !metal::all((cell >= metal::float2(0.0f)) & (cell < dim.xy))) return -1;
    fine = static_cast<metal::uint2>(cell);
    if (metal::any(fine >= static_cast<metal::uint2>(dim.xy))) return -1;
    z = metal::dot(o, ray);
    if (!s4_depth07(as_type<uint>(z))) return -1;
    return 4;
}

inline int s4_prepare07(device const uint* dir, metal::float3 o, metal::float3 ray,
                        metal::uint4 frame, thread S4Head07& head,
                        thread metal::uint2& coarse, thread S4Work07& q) {
    metal::uint2 fine;
    if (s4_project07(dir, o, ray, frame, head, fine, q.z) != 4) return -1;
    const uint cw = head.grid.x;
    coarse = fine >> 3u;
    q.ci = coarse.y * cw + coarse.x;
    q.k = ((fine.y & 7u) << 3u) | (fine.x & 7u);
    q.pageCap = head.grid.y;
    q.lower = (head.grid.z & 1u) != 0u;
    q.nearBase = head.grid.w;
    return 4;
}

inline uint s4_base_address07(device const uint* pool, S4Work07 q) {
    return s4_slot_address07(pool, q.slot, q.pageCap, q.code, q.ci, q.k, q.complete);
}

// S4_BASE_EVAL
// Only valid unresolved pairs on complete pages export a fine candidate.
template<typename Evidence>
inline int s4_fine07(device const uint* pool, S4Work07 q, thread Evidence& ctx, bool day) {
    uint h, l;
    {
        const uint addr = s4_base_address07(pool, q);
        if (addr == 0u) return 0;
        const metal::uint2 pair = s4_cell07(pool, addr, day);
        h = pair.x;
        l = pair.y;
    }
    const uint emptyBits = as_type<uint>(-100000.0f);
    // A failed lower build (-Inf) is not the finite no-cover sentinel.
    if (!s4_within07(s4_span07(q), h, l) || (l != emptyBits && !q.lower)) return 0;
    if (h == emptyBits) return 1;
    const float upper = as_type<float>(h);
    int cert;
    if (l == emptyBits) {
        cert = upper < q.z + 0.49f ? 1 : 0;
    } else {
        cert = s4_pair07(upper, as_type<float>(l), q.z, day);
    }
    if (cert == 0) s4_candidate07(ctx, q, upper);
    return cert;
}

template<typename Evidence>
inline int s4_eval07(device const uint* dir, device const uint* pool,
                     S4Head07 head, metal::uint2 coarse, S4Work07 q, thread Evidence& ctx, bool day) {
    if (head.columns.y != 0u) {
        const int summary = s4_super07(dir, head.columns.y, coarse, head.grid.x, q.z, q.lower, day);
        if (summary != 4) return summary;
    }
    const int stage = s4_coarse07(dir, pool, head.grid.y, head.columns.x, head.columns.z != 0u, q, day);
    if (stage != 4) return stage;
    return s4_fine07(pool, q, ctx, day);
}

// S4_SHARED_ABI
template<typename Evidence>
inline int s4_lookup07(device const uint* dir, device const uint* pool,
                       metal::float3 o, metal::float3 ray, metal::uint4 frame,
                       thread Evidence& ctx, uint version) {
    if (!s4_binding07(dir, frame, version)) return -1;
    S4Head07 head = {};
    S4Work07 q = {};
    metal::uint2 coarse = metal::uint2(0u);
    if (s4_prepare07(dir, o, ray, frame, head, coarse, q) != 4) return -1;
    q.readRows = version == 0x07219002u;
    const bool day = head.columns.w == 1u;
    return s4_eval07(dir, pool, head, coarse, q, ctx, day);
}

// S4_PUBLIC_ABI
inline int sun219_residual_min(device const uint* dir, device const uint* pool,
                               metal::float3 o, metal::float3 ray, metal::uint4 frame,
                               thread S07NearMin& outMin) {
    outMin = S07NearMin{};
    const int result = s4_lookup07(dir, pool, o, ray, frame, outMin, 0x07219001u);
    return s4_finish_min07(result, frame.z, outMin);
}

inline int sun219_residual_lite(device const uint* dir, device const uint* pool,
                                metal::float3 o, metal::float3 ray, metal::uint4 frame,
                                thread S07NearLite& lite) {
    return sun219_residual_min(dir, pool, o, ray, frame, lite);
}

inline int sun219_residual_ctx(device const uint* dir, device const uint* pool,
                               metal::float3 o, metal::float3 ray, metal::uint4 frame,
                               thread S07NearCtx& ctx) {
    ctx = S07NearCtx{};
    ctx.ci = 0xffffffffu;
    return s4_public07(s4_lookup07(dir, pool, o, ray, frame, ctx, 0x07219001u));
}

inline int sun219_residual(device const uint* dir, device const uint* pool,
                           metal::float3 o, metal::float3 ray, metal::uint4 frame,
                           thread uint& ci, thread float& hi, thread float& z) {
    S07NearCtx ctx = {};
    const int cert = sun219_residual_ctx(dir, pool, o, ray, frame, ctx);
    ci = ctx.ci;
    hi = ctx.hi;
    z = ctx.z;
    return cert;
}

inline int sun219_checked(device const uint* dir, device const uint* pool,
                          metal::float3 o, metal::float3 ray, metal::uint4 frame) {
    uint unused = 0u;
    return s4_public07(s4_lookup07(dir, pool, o, ray, frame, unused, 0x07219001u));
}

// Same checked ABI for callers using the shorter name.
inline int sun219(device const uint* dir, device const uint* pool,
                  metal::float3 o, metal::float3 ray, metal::uint4 frame) {
    return sun219_checked(dir, pool, o, ray, frame);
}
