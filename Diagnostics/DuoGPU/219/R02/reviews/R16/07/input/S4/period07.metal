// R15. The shared reader already consumed SUPER. Both period branches
// enter with a checked projection and the same raw record contract.
// Upper and explicit Empty have no covering witness. Read the upper
// before the page word. A negative exit from seal + upper can only
// defer to RT. Every positive raw record still checks its entire shape.
inline int s4_empty_or_upper07(device const uint* e, uint cap, bool rowsABI,
                               bool solo, thread S4Work07& q, thread uint& page) {
    const uint h = e[0];
    // Empty requires the entire encoded page/row word to be zero.
    if (q.state == 1u) return s4_empty_record07(e[2], q.code, h, e[1]);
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

    // Both readers reject the closed bias gap before storing a span.
    // Every positive verdict and continuation required the page word.
    q.complete = true;
    // For a full Cover the dusk AUX mask is all ones and its min/max
    // repeat this very pair (or the record is disabled). Remaining
    // candidates still require the checked fine continuation.
    if (!day) head.columns.x = 0u;
    return 4;
}
