// R19. The shared reader already consumed SUPER. Both period branches
// enter with a checked projection and the same raw record contract.
// Decode the seal once. Only Upper and Cover continue. An Empty record
// must have a zero encoded page (including rows), zero code and two sentinels.
inline int s4_period_entry07(device const uint* e, thread S4Work07& q) {
    const uint seal = e[3];
    const uint state = seal & 3u;
    if (state == 0u) return 0;
    if (state == 1u) return s4_empty_record07(e[2], seal >> 2u, e[0], e[1]);
    q.state = state;
    q.code = seal >> 2u;
    return 4;
}

inline int s4_period_upper07(device const uint* e, uint cap, bool rowsABI,
                             bool solo, thread S4Work07& q, thread uint& page) {
    const uint h = e[0];
    if (q.code == 0u && !solo && s4_depth07(h) && as_type<float>(h) >= q.z + 0.49f) return 0;
    uint rows;
    if (!s4_page07(e[2], q.code, q.state, cap, rowsABI, page, rows)) return -1;
    const int upper = s4_upper07(h, e[1], rows, page != 0u, q);
    if (upper != 4 || !q.complete) return upper;
    // Upper caps every admissible fine hi. Losing a floor consumer does
    // not settle visibility: AUX and POOL still use the original bounds.
    if (q.nearBase != 0u && as_type<float>(h) <= q.z + 966.15f) q.nearBase = 0u;
    return 4;
}

// Cover caps the independent floor at lo. Below the far boundary it
// cannot pass the stricter floor cut, but a cell can still prove a hit.
// At or beyond the boundary only a potential floor needs the page.
inline bool s4_defer_cover07(float lo, thread S4Work07& q) {
    if (lo < q.z + 965.85f) {
        q.nearBase = 0u;
        return false;
    }
    return q.nearBase == 0u || lo <= q.z + 966.15f;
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
    const float lo = as_type<float>(l);
    const int verdict = s4_pair07(hi, lo, q.z, true);
    if (verdict != 0 || q.code == 0u) return verdict;
    if (s4_defer_cover07(lo, q)) return 0;
    if (lo >= q.z + 0.49f && hi <= q.z + 0.67f) return 0;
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
    if (s4_defer_cover07(lo, q)) return 0;
    if (q.code == 0u && lo >= q.z + 0.49f && lo <= q.z + 0.67f) return 0;
    const uint h = e[0];
    if (!s4_depth07(h) || s4_zero_pair07(h, l)) return -1;
    const float hi = as_type<float>(h);
    if (lo > hi) return -1;
    if (lo > q.z + 0.67f && hi < q.z + 965.85f) return 2;
    if (hi < q.z + 0.49f) return 1;
    if (q.code == 0u) return 0;
    if (lo >= q.z + 0.49f && hi <= q.z + 0.67f) return 0;
    q.coarseHiBits = h;
    q.coarseLoBits = l;
    return 4;
}

inline int s4_period_coarse07(device const uint* dir, thread S4Head07& head,
                              bool day, bool rowsABI,
                              bool wantFloor, thread S4Work07& q, thread uint& page) {
    device const uint* e = dir + 32u + 4u * q.ci;
    if (!wantFloor || q.code == 0u) q.nearBase = 0u;
    if (q.state == 2u) {
        return s4_period_upper07(e, head.grid.y, rowsABI, head.columns.z != 0u, q, page);
    }
    if (!q.lower) return -1;
    const int verdict = day ? s4_day_empty07(e, q) : s4_dusk_range07(e, q);
    if (verdict <= 0) return verdict;
    uint rows;
    if (!s4_page07(e[2], q.code, q.state, head.grid.y, rowsABI, page, rows)) return -1;
    if (verdict != 4) return verdict;

    // Both readers reject the closed bias gap before storing a span.
    // Every positive verdict and continuation required the page word.
    q.complete = true;
    // Keep a declared AUX column visible even on a dusk Cover. The
    // record may be disabled, but damaged repeated bounds must reject.
    return 4;
}

// S4_LEAN_PAGE
// The first level consumes only the checked projection and tile fields.
// Delay the cell index, page cap and near base until a nonempty record.
inline int s4_first07(device const uint* dir, metal::float3 o, metal::float3 ray,
                      metal::uint4 frame, bool day, thread S4Head07& head,
                      thread S4Work07& q) {
    metal::uint2 fine;
    float z;
    if (s4_project07(dir, o, ray, frame, head, fine, z) != 4) return -1;
    const metal::uint2 coarse = fine >> 3u;
    const bool lower = (head.grid.z & 1u) != 0u;
    if (head.columns.y != 0u) {
        const int tile = s4_order_super07(dir, head.columns.y, coarse, head.grid.x, z, lower, day);
        if (tile != 4) return tile;
    }
    const uint ci = coarse.y * head.grid.x + coarse.x;
    const int entry = s4_period_entry07(dir + 32u + 4u * ci, q);
    if (entry != 4) return entry;
    q.ci = ci;
    q.k = ((fine.y & 7u) << 3u) | (fine.x & 7u);
    q.z = z;
    q.lower = lower;
    q.pageCap = head.grid.y;
    q.nearBase = head.grid.w;
    return 4;
}

// Complete Upper or Cover, no floor. An inconclusive cell skips AUX.
// Positive claims are checked against the already fetched pair.
inline int s4_lean_page07(device const uint* dir, device const uint* pool,
                          uint auxBase, uint page, S4Work07 q, bool day) {
    const uint addr = s4_cell_address07(pool, page, q);
    if (addr == 0u) return 0;
    const uint empty = as_type<uint>(-100000.0f);
    const uint first = pool[addr + (day ? 0u : 1u)];
    if (first == empty && q.state == 3u) return 0;
    if (first != empty) {
        if (!s4_depth07(first) || (!day && !q.lower)) return 0;
        const float bound = as_type<float>(first);
        if (q.lower ? s4_excludes07(bound, q.z) : bound >= q.z + 0.49f) return 0;
    }
    const uint second = pool[addr + (day ? 1u : 0u)];
    const uint h = day ? first : second, l = day ? second : first;
    if (!s4_within07(s4_span07(q), h, l) || (l != empty && !q.lower)) return 0;
    const int fine = l == empty ? (h == empty || as_type<float>(h) < q.z + 0.49f ? 1 : 0)
                                : s4_pair07(as_type<float>(h), as_type<float>(l), q.z, day);
    if (fine <= 0) return fine;
    // The shape gate already proved both words; fine == 2 includes the
    // ordered strict dark interval. A merely lit cell is not an empty bit.
    const int witness = h == empty || fine == 2 ? fine : 0;
    const int aux = s4_order_aux07(dir + auxBase + 4u * q.ci, q, day);
    if (aux == 4) return fine;
    return aux == witness ? witness : 0;
}
