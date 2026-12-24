// R10. Optional entry points inside s4_shared_read07, after the common
// binding and projection checks. SUPER is the same-ticket canonical
// P1 reduction. A zero map authorizes nothing, including at ragged edges.
inline int s4_period_super07(device const uint* dir, uint base, metal::uint2 c,
                             uint cw, float z, bool lower, bool day) {
    const uint tile = (c.y >> 2u) * ((cw + 3u) >> 2u) + (c.x >> 2u);
    device const uint* t = dir + base + 4u * tile;
    const uint map = t[2];
    if (map == 0u) return 4;
    const uint sub = ((c.y & 3u) << 2u) | (c.x & 3u);
    const uint state = (map >> (2u * sub)) & 3u;
    if (state == 0u) return 0;
    if (state == 1u) return 1; // explicit Empty, independent of other members
    if (state == 3u && !lower) return -1;

    // Day and non-Cover cells use the all-caster maximum first. A partial
    // member disables this bound but not the independent Cover reduction.
    if (day || state == 2u) {
        const uint top = t[0];
        if (top != 0x7f800000u) {
            if (!s4_depth07(top)) return -1;
            if (as_type<float>(top) < z + 0.49f) return 1;
        }
        if (state == 2u) return 4;
    }

    // Dusk Cover: minimum first. Only a minimum below the light cut
    // leaves an all-caster bright proof possible. Near proof uses the
    // Cover maximum, never the all-caster maximum of unrelated cells.
    const uint low = t[1];
    if (!s4_depth07(low)) return -1;
    const float lo = as_type<float>(low);
    if (!day && lo < z + 0.49f) {
        const uint top = t[0];
        if (top == 0x7f800000u) return 4;
        if (!s4_depth07(top) || as_type<float>(top) < lo) return -1;
        return as_type<float>(top) < z + 0.49f ? 1 : 4;
    }
    if (lo <= z + 0.67f || lo >= z + 965.85f) return 4;
    const uint high = t[3];
    if (!s4_depth07(high) || s4_zero_pair07(low, high)) return -1;
    const float hi = as_type<float>(high);
    if (hi < lo) return -1;
    return hi < z + 965.85f ? 2 : 4;
}

// Upper and explicit Empty have no covering witness. Read the upper
// before the page word. A negative exit from seal + upper can only
// defer to RT. Every positive raw record still checks its entire shape.
inline int s4_empty_or_upper07(device const uint* e, uint cap, bool rowsABI,
                               bool solo, thread S4Work07& q, thread uint& page) {
    const uint h = e[0];
    if (q.state == 1u) {
        const uint emptyBits = as_type<uint>(-100000.0f);
        return q.code == 0u && h == emptyBits && e[1] == emptyBits && e[2] == 0u ? 1 : -1;
    }
    const bool partial = h == 0x7f800000u;
    if (!partial && !s4_depth07(h)) return -1;
    const bool lit = !partial && as_type<float>(partial ? 0u : h) < q.z + 0.49f;
    if (!lit && q.code == 0u && !solo) return 0;
    if (e[1] != 0xff800000u) return -1;
    uint rows;
    if (!s4_page07(e[2], q.code, q.state, cap, rowsABI, page, rows)) return -1;
    if (partial) {
        if (rows != 0u || page == 0u) return -1;
        q.complete = false;
        q.nearBase = 0u;
        return 4;
    }
    if (lit || s4_row_empty07(rows, q.k)) return 1;
    q.complete = true;
    q.coarseHiBits = h;
    q.coarseLoBits = 0xff800000u;
    return 4;
}

// Only complete Cover reaches these two readers. The caller consumes
// e[2] once before accepting a verdict or continuing to a page.
inline int s4_day_empty07(device const uint* e, thread S4Work07& q) {
    const uint h = e[0];
    if (!s4_depth07(h)) return -1;
    const float hi = as_type<float>(h);
    // A Cover has no empty lanes, so day SOLO cannot turn this into light.
    if (q.code == 0u && s4_excludes07(hi, q.z)) return 0;
    const uint l = e[1];
    if (!s4_depth07(l) || s4_zero_pair07(h, l)) return -1;
    const int verdict = s4_pair07(hi, as_type<float>(l), q.z, true);
    if (verdict != 0 || q.code == 0u) return verdict;
    q.coarseHiBits = h;
    q.coarseLoBits = l;
    return 4;
}

inline int s4_dusk_range07(device const uint* e, thread S4Work07& q) {
    const uint l = e[1];
    if (!s4_depth07(l)) return -1;
    const float lo = as_type<float>(l);
    // S3 Cover stores the minimum of 64 complete lower witnesses. At
    // the far edge every fine upper is >= lo. No bright/near proof can
    // exist. Keep the page when S5 could still use an independent floor.
    if (lo >= q.z + 965.85f &&
        (q.code == 0u || q.nearBase == 0u || lo <= q.z + 966.15f)) return 0;
    if (q.code == 0u && lo >= q.z + 0.49f && lo <= q.z + 0.67f) return 0;
    const bool nearRange = lo > q.z + 0.67f && lo < q.z + 965.85f;
    const uint h = e[0];
    if (!s4_depth07(h) || s4_zero_pair07(h, l)) return -1;
    const float hi = as_type<float>(h);
    if (lo > hi) return -1;
    if (nearRange && hi < q.z + 965.85f) return 2;
    if (hi < q.z + 0.49f) return 1;
    if (q.code == 0u) return 0;
    q.coarseHiBits = h;
    q.coarseLoBits = l;
    return 4;
}

inline int s4_period_coarse07(device const uint* dir, thread S4Head07& head,
                              metal::uint2 coarse, bool day, bool rowsABI,
                              bool wantFloor, thread S4Work07& q, thread uint& page) {
    if (head.columns.y != 0u) {
        const int tile = s4_period_super07(dir, head.columns.y, coarse, head.grid.x,
                                           q.z, q.lower, day);
        if (tile != 4) return tile;
    }
    device const uint* e = dir + 32u + 4u * q.ci;
    const uint seal = e[3];
    q.state = seal & 3u;
    if (q.state == 0u) return 0;
    q.code = seal >> 2u;
    if (!wantFloor || q.code == 0u) q.nearBase = 0u;
    if (q.state != 3u) {
        return s4_empty_or_upper07(e, head.grid.y, rowsABI, head.columns.z != 0u, q, page);
    }
    if (!q.lower) return -1;
    const int verdict = day ? s4_day_empty07(e, q) : s4_dusk_range07(e, q);
    if (verdict <= 0) return verdict;
    uint rows;
    if (!s4_page07(e[2], q.code, q.state, head.grid.y, rowsABI, page, rows)) return -1;
    if (verdict != 4) return verdict;
    q.complete = true;
    // For a full Cover the dusk AUX mask is all ones and its min/max
    // repeat this very pair (or the record is disabled). Skip only AUX,
    // never the checked fine continuation or its three-word export.
    if (!day) head.columns.x = 0u;
    return 4;
}
