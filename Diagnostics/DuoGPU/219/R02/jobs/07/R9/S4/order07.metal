// R8 scalar alternative. The two real readers below use fixed offsets.
// A plain query cannot consume a floor, even if the table includes one.
inline uint s4_order_near07(thread uint&, uint) { return 0u; }
inline uint s4_order_near07(thread S07NearMin&, uint base) { return base; }
inline uint s4_order_near07(thread S07NearCtx&, uint base) { return base; }

// Inspect only this coarse cell's two bits. A disabled map has no proof.
inline int s4_order_super07(device const uint* dir, uint base, metal::uint2 c,
                            uint cw, float z, bool lower, bool day) {
    const uint tile = (c.y >> 2u) * ((cw + 3u) >> 2u) + (c.x >> 2u);
    device const uint* t = dir + base + 4u * tile;
    const uint map = t[2];
    if (map == 0u) return 4;
    const uint sub = ((c.y & 3u) << 2u) | (c.x & 3u);
    const uint state = (map >> (2u * sub)) & 3u;
    if (state == 0u) return 0;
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
    const bool bounded = s4_depth07(top);
    if ((!bounded && top != 0x7f800000u) || !s4_depth07(low) || !s4_depth07(high)) return -1;
    if (state == 1u) return 1;
    const float maximum = as_type<float>(bounded ? top : 0u);
    if (state != 3u) return bounded && maximum < z + 0.49f ? 1 : 4;
    const float lo = as_type<float>(low);
    const float hi = as_type<float>(high);
    if (lo > hi || (bounded && hi > maximum)) return -1;
    if (s4_zero_pair07(low, high)) return 4;
    if (day) {
        if (bounded && maximum < z + 0.49f) return 1;
        if (lo > z + 0.67f && hi < z + 965.85f) return 2;
    } else {
        if (lo > z + 0.67f && hi < z + 965.85f) return 2;
        if (bounded && maximum < z + 0.49f) return 1;
    }
    return 4;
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
    if (h == 0x7f800000u) {
        if (rows != 0u || e[1] != 0xff800000u) return -1;
        if (q.code == 0u) return 0;
        q.complete = false;
        q.nearBase = 0u;
        return 4;
    }
    if (!s4_depth07(h)) return -1;
    const bool lit = as_type<float>(h) < q.z + 0.49f;
    if (!lit && terminal) return 0;
    if (e[1] != 0xff800000u) return -1;
    if (lit || s4_row_empty07(rows, q.k)) return 1;
    q.coarseHiBits = h;
    q.coarseLoBits = 0xff800000u;
    return 4;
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

// The selected mask is consumed in place. No reconstructed uint4 or
// second extraction. Only presence/disabled checks need the other word.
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
        if (second != as_type<uint>(-100000.0f) && !s4_depth07(second)) return 0;
        const float y = as_type<float>(second);
        if (x > ceiling || y > ceiling) return 0;
        if (marked) return 1;
        if (x >= q.z + 0.49f && (y <= q.z + 0.67f || x >= q.z + 965.85f)) return 5;
    } else {
        if (!s4_depth07(second) || s4_zero_pair07(first, second)) return 0;
        const float y = as_type<float>(second);
        if (x > y || y > ceiling) return 0;
        if (marked && q.lower && x > q.z + 0.67f && y < q.z + 965.85f) return 2;
    }
    return 4;
}

// Called only for a validated nonzero page. The page index, stamp,
// owner and validity word are dead before the first depth is requested.
inline uint s4_cell_address07(device const uint* pool, uint page, uint code, uint ci, uint k) {
    const uint base = 132u * (page - 1u);
    if (pool[base] != code || pool[base + 1u] != ci) return 0u;
    if ((pool[base + 2u + (k >> 5u)] & (1u << (k & 31u))) == 0u) return 0u;
    return base + 4u + 2u * k;
}

// 5 here means that both fine words were valid but undecided. The
// caller may use hi for a floor candidate. Never issue a one-word hit.
inline int s4_day_cell07(device const uint* cell, float z, bool lower,
                         bool keep, thread float& hi) {
    const uint h = cell[0];
    const uint emptyBits = as_type<uint>(-100000.0f);
    if (h == emptyBits) return cell[1] == emptyBits ? 1 : 0;
    if (!s4_depth07(h)) return 0;
    hi = as_type<float>(h);
    if (!keep && (lower ? s4_excludes07(hi, z) : hi >= z + 0.49f)) return 0;
    const uint l = cell[1];
    if (l == emptyBits) return hi < z + 0.49f ? 1 : 5;
    if (!lower || !s4_depth07(l) || s4_zero_pair07(h, l)) return 0;
    const int verdict = s4_pair07(hi, as_type<float>(l), z, true);
    return verdict == 0 ? 5 : verdict;
}

inline int s4_dusk_cell07(device const uint* cell, float z, bool lower,
                          bool keep, thread float& hi) {
    const uint l = cell[1];
    const uint emptyBits = as_type<uint>(-100000.0f);
    if (l != emptyBits) {
        if (!lower || !s4_depth07(l)) return 0;
        if (!keep && s4_excludes07(as_type<float>(l), z)) return 0;
    }
    const uint h = cell[0];
    if (h == emptyBits) return l == emptyBits ? 1 : 0;
    if (!s4_depth07(h)) return 0;
    hi = as_type<float>(h);
    if (l == emptyBits) return hi < z + 0.49f ? 1 : 5;
    if (s4_zero_pair07(h, l)) return 0;
    const int verdict = s4_pair07(hi, as_type<float>(l), z, false);
    return verdict == 0 ? 5 : verdict;
}

template<typename Evidence>
inline int s4_eval07(device const uint* dir, device const uint* pool,
                     S4Head07 head, metal::uint2 coarse, S4Work07 q, thread Evidence& ctx, bool day) {
    if (head.columns.y != 0u) {
        const int tile = s4_order_super07(dir, head.columns.y, coarse, head.grid.x, q.z, q.lower, day);
        if (tile != 4) return tile;
    }
    q.nearBase = s4_order_near07(ctx, q.nearBase);
    uint page;
    {
        device const uint* e = dir + 32u + 4u * q.ci;
        const uint seal = e[3];
        q.state = seal & 3u;
        if (q.state == 0u) return 0;
        if (q.state == 3u && !q.lower) return -1;
        q.code = seal >> 2u;
        uint rows;
        if (!s4_page07(e[2], q.code, q.state, head.grid.y, q.readRows, page, rows)) return -1;
        if (q.state == 1u) {
            const uint emptyBits = as_type<uint>(-100000.0f);
            return page == 0u && e[0] == emptyBits && e[1] == emptyBits ? 1 : -1;
        }
        q.complete = true;
        const bool terminal = page == 0u && q.nearBase == 0u &&
                              (head.columns.z == 0u || (day && q.state == 3u));
        int result;
        if (q.state == 2u) result = s4_order_upper07(e, rows, terminal, q);
        else if (day) result = s4_day_cover07(e, terminal, q);
        else result = s4_dusk_cover07(e, terminal, q);
        if (result != 4) return result;
    }
    if (q.complete && head.columns.x != 0u && (page != 0u || head.columns.z != 0u)) {
        const int aux = s4_order_aux07(dir + head.columns.x + 4u * q.ci, q, day);
        if (aux == 5) {
            if (q.nearBase != 0u) s4_coarse_only07(ctx, q, as_type<float>(q.coarseHiBits));
            return 0;
        }
        if (aux != 4) return aux;
    }
    if (page == 0u) {
        if (q.nearBase != 0u) s4_coarse_only07(ctx, q, as_type<float>(q.coarseHiBits));
        return 0;
    }
    float hi;
    {
        const uint addr = s4_cell_address07(pool, page, q.code, q.ci, q.k);
        if (addr == 0u) return 0;
        const bool keep = q.nearBase != 0u;
        int result;
        if (day) result = s4_day_cell07(pool + addr, q.z, q.lower, keep, hi);
        else result = s4_dusk_cell07(pool + addr, q.z, q.lower, keep, hi);
        if (result != 5) return result;
    }
    if (q.nearBase != 0u) s4_candidate07(ctx, q, hi);
    return 0;
}
