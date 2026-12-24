// R8 scalar alternative. The two real readers below use fixed offsets.

// Inspect only this coarse cell's two bits. A disabled map has no proof.
inline int s4_order_super07(device const uint* dir, uint base, metal::uint2 c,
                            uint cw, float z, bool lower, bool day) {
    const uint tile = (c.y >> 2u) * ((cw + 3u) >> 2u) + (c.x >> 2u);
    device const uint* t = dir + base + 4u * tile;
    const uint map = t[2];
    const uint sub = ((c.y & 3u) << 2u) | (c.x & 3u);
    const uint state = (map >> (2u * sub)) & 3u;
    if (map != 0u && state == 0u) return 0;
    if (state == 3u && !lower) return -1;

    uint top, low, high;
    if (day || state != 3u) {
        top = t[0];
        low = t[1];
        high = t[3];
    } else {
        low = t[1];
        high = t[3];
        top = t[0];
    }
    return s4_tile_proof07(map, sub, top, low, high, z, lower, day);
}

// Either endpoint in these intervals excludes both verdicts for lo <= hi.
// Use this only to return unresolved, and only without another consumer.
inline bool s4_excludes07(float bound, float z) {
    return bound >= z + 0.49f && (bound <= z + 0.67f || bound >= z + 965.85f);
}

// Upper has no covering lower in either period. The negative infinity
// belongs to coarse metadata only. A partial record has no row or floor.
inline int s4_order_upper07(device const uint* e, uint rows, bool terminal,
                            thread S4Work07& q) {
    const uint h = e[0];
    if (terminal && s4_depth07(h) && as_type<float>(h) >= q.z + 0.49f) return 0;
    return s4_upper07(h, e[1], rows, q.code != 0u, q);
}

// Cover: both bounds must be checked even if the first suggests a hit.
// Only unresolved, well-formed entries forward the pair to the tail.
inline int s4_day_cover07(device const uint* e, bool terminal, thread S4Work07& q) {
    const uint h = e[0];
    if (!s4_depth07(h)) return -1;
    const float hi = as_type<float>(h);
    if (terminal && s4_excludes07(hi, q.z)) return 0;
    const uint l = e[1];
    if (!s4_depth07(l) || s4_zero_pair07(h, l)) return -1;
    const int result = s4_pair07(hi, as_type<float>(l), q.z, true);
    if (result != 0 || terminal) return result;
    q.coarseHiBits = h;
    q.coarseLoBits = l;
    return 4;
}

inline int s4_dusk_cover07(device const uint* e, bool terminal, thread S4Work07& q) {
    const uint l = e[1];
    if (!s4_depth07(l)) return -1;
    const float lo = as_type<float>(l);
    if (terminal && s4_excludes07(lo, q.z)) return 0;
    const uint h = e[0];
    if (!s4_depth07(h) || s4_zero_pair07(h, l)) return -1;
    const int result = s4_pair07(as_type<float>(h), lo, q.z, false);
    if (result != 0 || terminal) return result;
    q.coarseHiBits = h;
    q.coarseLoBits = l;
    return 4;
}

// A nonzero dusk Cover also has to cover the other 32 cells.
inline int s4_order_aux07(device const uint* a, S4Work07 q, bool day) {
    const uint side = q.k >> 5u;
    const uint mask = a[2u + side];
    const bool marked = (mask & (1u << (q.k & 31u))) != 0u;
    if (!marked && q.code == 0u && q.nearBase == 0u) return 0;
    if (day && q.state == 3u && mask != 0u) return 0;
    const uint first = a[0];
    if (!s4_depth07(first)) return 0;
    const uint second = a[1];
    if (mask == 0u && (!day || q.state == 3u || (first | second) == 0u)) {
        const bool anyOther = a[3u - side] != 0u;
        if (!anyOther && (first | second) == 0u) return 4;
        if (day ? (q.state == 3u && anyOther) : !anyOther) return 0;
    }
    const float ceiling = as_type<float>(q.coarseHiBits);
    const float x = as_type<float>(first);
    if (day) {
        if (s4_zero_pair07(first, second)) return 0;
        if (second == as_type<uint>(-100000.0f) ? q.state == 3u : (!q.lower || !s4_depth07(second))) return 0;
        const float y = as_type<float>(second);
        if (x > ceiling || y > ceiling) return 0;
        if (marked) return 1;
        if (x >= q.z + 0.49f && (y <= q.z + 0.67f || x >= q.z + 965.85f)) return 5;
    } else {
        if (!s4_depth07(second) || s4_zero_pair07(first, second)) return 0;
        const float y = as_type<float>(second);
        if (x > y || y > ceiling) return 0;
        if (q.state == 3u && (first != q.coarseLoBits || second != q.coarseHiBits ||
                              mask != 0xffffffffu || a[3u - side] != 0xffffffffu)) return 0;
        if (marked && q.lower && x > q.z + 0.67f && y < q.z + 965.85f) return 2;
    }
    return 4;
}

// Called only for a validated nonzero page. The page index, stamp,
// owner and validity word are dead before the first depth is requested.
inline uint s4_cell_address07(device const uint* pool, uint page, uint cap, uint code, uint ci, uint k) {
    if (page == 0u) return 0u;
    return s4_slot_address07(pool, page - 1u, cap, code, ci, k);
}

// An Upper can only export the checked fine hi. Cover eligibility is
// already known from the coarse lo. No DIR or POOL reads in this gate.
inline bool s4_keep_cell07(bool keep, bool trimUpper, uint bottom, float top, float z) {
    return keep && (!trimUpper || bottom != 0xff800000u || top > z + 966.15f);
}

// Only a checked, undecided pair with a consumer writes the output.
inline int s4_finish_cell07(float top, uint l, float z, bool day, bool keep,
                            thread float& hi) {
    if (l == as_type<uint>(-100000.0f)) {
        if (top < z + 0.49f) return 1;
    } else {
        const int verdict = s4_pair07(top, as_type<float>(l), z, day);
        if (verdict != 0) return verdict;
    }
    if (!keep) return 0;
    hi = top;
    return 5;
}

inline int s4_day_cell07(device const uint* cell, metal::uint2 span, float z, bool lower,
                         bool keep, bool trimUpper, thread float& hi) {
    const uint h = cell[0];
    const uint emptyBits = as_type<uint>(-100000.0f);
    if (h == emptyBits) return span.y == 0xff800000u && cell[1] == emptyBits ? 1 : 0;
    if (!s4_hi_fits07(span.x, h)) return 0;
    const float top = as_type<float>(h);
    keep = s4_keep_cell07(keep, trimUpper, span.y, top, z);
    if (!keep && (lower ? s4_excludes07(top, z) : top >= z + 0.49f)) return 0;
    const uint l = cell[1];
    if (!s4_lo_fits07(span.y, l) || s4_zero_pair07(h, l)) return 0;
    if (l != emptyBits && !lower) return 0;
    return s4_finish_cell07(top, l, z, true, keep, hi);
}

inline int s4_dusk_cell07(device const uint* cell, metal::uint2 span, float z, bool lower,
                          bool keep, bool trimUpper, thread float& hi) {
    const uint l = cell[1];
    const uint emptyBits = as_type<uint>(-100000.0f);
    if (!s4_lo_fits07(span.y, l)) return 0;
    if (l != emptyBits) {
        if (!lower) return 0;
        if (!keep && s4_excludes07(as_type<float>(l), z)) return 0;
    }
    const uint h = cell[0];
    if (h == emptyBits) return l == emptyBits ? 1 : 0;
    if (!s4_hi_fits07(span.x, h) || s4_zero_pair07(h, l)) return 0;
    const float top = as_type<float>(h);
    keep = s4_keep_cell07(keep, trimUpper, span.y, top, z);
    return s4_finish_cell07(top, l, z, false, keep, hi);
}

// Single scalar DIR path for order and the unspecialized shared arm.
// The high byte never participates in POOL address arithmetic.
inline int s4_order_coarse07(device const uint* dir, bool solo, bool rowsABI, bool day,
                              thread S4Work07& q, thread uint& page) {
    device const uint* e = dir + 32u + 4u * q.ci;
    const uint seal = e[3];
    q.state = seal & 3u;
    if (q.state == 0u) return 0;
    if (q.state == 3u && !q.lower) return -1;
    q.code = seal >> 2u;
    uint rows;
    if (!s4_page07(e[2], q.code, q.state, q.pageCap, rowsABI, page, rows)) return -1;
    if (q.state == 1u) return s4_empty_record07(page, q.code, e[0], e[1]);
    if (page == 0u) q.nearBase = 0u;
    const bool terminal = page == 0u && (!solo || (day && q.state == 3u));
    if (q.state == 2u) return s4_order_upper07(e, rows, terminal, q);
    q.complete = true;
    return day ? s4_day_cover07(e, terminal, q) : s4_dusk_cover07(e, terminal, q);
}

// S4_ORDER_EVAL
template<typename Evidence>
inline int s4_eval07(device const uint* dir, device const uint* pool,
                     S4Head07 head, metal::uint2 coarse, S4Work07 q, thread Evidence& ctx, bool day) {
    if (head.columns.y != 0u) {
        const int tile = s4_order_super07(dir, head.columns.y, coarse, head.grid.x, q.z, q.lower, day);
        if (tile != 4) return tile;
    }
    q.nearBase = s4_order_near07(ctx, q.nearBase);
    uint page;
    const int stage = s4_order_coarse07(dir, head.columns.z != 0u, q.readRows, day, q, page);
    if (stage != 4) return stage;
    if (q.complete && head.columns.x != 0u && (page != 0u || head.columns.z != 0u)) {
        const int aux = s4_order_aux07(dir + head.columns.x + 4u * q.ci, q, day);
        if (aux != 4) return s4_confirm07(pool, page, head.columns.z != 0u, q, aux);
    }
    if (page == 0u) return 0;
    float hi;
    {
        const uint addr = s4_cell_address07(pool, page, q.pageCap, q.code, q.ci, q.k);
        if (addr == 0u) return 0;
        const bool keep = q.nearBase != 0u;
        int result;
        const metal::uint2 span = s4_span07(q);
        if (day) result = s4_day_cell07(pool + addr, span, q.z, q.lower, keep, false, hi);
        else result = s4_dusk_cell07(pool + addr, span, q.z, q.lower, keep, false, hi);
        if (result != 5) return result;
    }
    if (q.nearBase != 0u) s4_candidate07(ctx, q, hi);
    return 0;
}
