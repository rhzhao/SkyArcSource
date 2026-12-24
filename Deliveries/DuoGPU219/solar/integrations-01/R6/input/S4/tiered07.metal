// R6 independent scalar evaluator. Assembled after s4_prepare07. There is
// no cross-lane state. All offsets are words inside the two sealed buffers.
// A page reference is one-based in DIR and zero-based only inside POOL.
inline int s4_tier_super07(device const uint* dir, uint base, metal::uint2 c,
                           uint cw, S4Work07 q, bool day) {
    const uint tile = (c.y >> 2u) * ((cw + 3u) >> 2u) + (c.x >> 2u);
    const uint row = base + 4u * tile;
    const uint map = dir[row + 2u];
    if (map == 0u) return 4;
    const uint sub = (c.y & 3u) * 4u + (c.x & 3u);
    const uint state = (map >> (2u * sub)) & 3u;
    if (state == 0u) return 0;
    if (state == 3u && !q.lower) return -1;

    // An enabled tile must pass all its numeric checks even for Empty.
    const uint first = dir[row + (day ? 0u : 1u)];
    const uint second = dir[row + (day ? 1u : 0u)];
    const uint overall = day ? first : second;
    const uint low = day ? second : first;
    const bool bounded = s4_depth07(overall);
    if ((!bounded && overall != 0x7f800000u) || !s4_depth07(low)) return -1;
    const uint high = dir[row + 3u];
    if (!s4_depth07(high)) return -1;
    if (state == 1u) return 1;
    const float maximum = as_type<float>(bounded ? overall : 0u);
    if (state == 3u) {
        const float lo = as_type<float>(low);
        const float hi = as_type<float>(high);
        if (lo > hi || (bounded && hi > maximum)) return -1;
        if (s4_zero_pair07(low, high)) return 4;
        if (day && bounded && maximum < q.z + 0.49f) return 1;
        if (lo > q.z + 0.67f && hi < q.z + 965.85f) return 2;
    }
    if (bounded && maximum < q.z + 0.49f) return 1;
    return 4;
}

// Look at this cell's mask word first. The other half only enters the
// shared predicate through "both halves empty". That fact matters for
// disabled records, the dusk presence check and the day Cover invariant.
inline int s4_tier_aux07(device const uint* dir, uint base, S4Work07 q, bool day) {
    const uint row = base + 4u * q.ci;
    const uint halfIndex = q.k >> 5u;
    const uint mask = dir[row + 2u + halfIndex];
    const bool marked = (mask & (1u << (q.k & 31u))) != 0u;
    // A page-less, unmarked cell has no fine continuation. If NEAR is
    // absent, disabled, rejected and unresolved all end at public 0.
    if (q.code == 0u && !marked && q.nearBase == 0u) return 0;
    if (day && q.state == 3u && mask != 0u) return 0;
    const uint a = dir[row];
    const uint b = dir[row + 1u];
    uint other = 0u;
    if (mask == 0u && (!day || q.state == 3u || (a | b) == 0u)) {
        other = dir[row + 3u - halfIndex];
    }
    const uint low = halfIndex == 0u ? mask : other;
    const uint high = halfIndex == 0u ? other : mask;
    return s4_summary07(metal::uint4(a, b, low, high), q, q.state,
                        as_type<float>(q.coarseHiBits), day);
}

// For an ordered pair lo <= hi, either bound in one of these two
// intervals rules out BOTH certificates. For hi, lo cannot be larger.
// For lo, hi cannot be smaller. Never convert this exclusion into a hit.
inline bool s4_no_pair07(float bound, float z) {
    return bound >= z + 0.49f &&
           (bound <= z + 0.67f || bound >= z + 965.85f);
}

// Only reached with 1 <= page <= cap <= frame.w / 132 and a nonzero
// stamp. No address for an absent page is formed, including on failure.
template<typename Evidence>
inline int s4_tier_fine07(device const uint* pool, S4Work07 q,
                          thread Evidence& ctx, bool day) {
    const uint base = 132u * q.slot;
    if (pool[base] != q.code) return 0;
    if (pool[base + 1u] != q.ci) return 0;
    const uint valid = pool[base + 2u + (q.k >> 5u)];
    if ((valid & (1u << (q.k & 31u))) == 0u) return 0;

    const uint addr = base + 4u + 2u * q.k;
    const uint emptyBits = as_type<uint>(-100000.0f);
    const uint first = pool[addr + (day ? 0u : 1u)];
    if (first != emptyBits && (!s4_depth07(first) || (!day && !q.lower))) return 0;
    // No remaining consumer can use hi on this branch. A malformed
    // second word would also mean unresolved. EMPTY always needs its mate.
    if (first != emptyBits && (!q.complete || q.nearBase == 0u)) {
        const float bound = as_type<float>(first);
        if (s4_no_pair07(bound, q.z) ||
            (day && !q.lower && bound >= q.z + 0.49f)) return 0;
    }
    const uint second = pool[addr + (day ? 1u : 0u)];
    const uint h = day ? first : second;
    const uint l = day ? second : first;
    if (l != emptyBits && (!q.lower || !s4_depth07(l))) return 0;
    if (h == emptyBits) return l == emptyBits ? 1 : 0;
    if (!s4_depth07(h) || s4_zero_pair07(h, l)) return 0;
    const float hi = as_type<float>(h);
    const int cert = l == emptyBits ? (hi < q.z + 0.49f ? 1 : 0)
                                  : s4_pair07(hi, as_type<float>(l), q.z, day);
    if (cert == 0) s4_candidate07(ctx, q, hi);
    return cert;
}

template<typename Evidence>
inline int s4_eval07(device const uint* dir, device const uint* pool,
                     S4Head07 head, metal::uint2 coarse, S4Work07 q, thread Evidence& ctx, bool day) {
    if (head.columns.y != 0u) {
        const int tile = s4_tier_super07(dir, head.columns.y, coarse, head.grid.x, q, day);
        if (tile != 4) return tile;
    }

    const uint row = 32u + 4u * q.ci;
    const uint seal = dir[row + 3u];
    q.state = seal & 3u;
    if (q.state == 0u) return 0;
    q.code = seal >> 2u;
    const bool readRows = false; // S4_ABI_ROWS
    const uint encoded = dir[row + 2u];
    const uint page = readRows ? (encoded & 0x00ffffffu) : encoded;
    const uint rows = readRows ? (encoded >> 24u) : 0u;
    if (page > head.grid.y || ((page == 0u) != (q.code == 0u))) return -1;
    // EMPTY is a whole-block state. A solid Cover cannot also contain
    // an empty row. A full eight-row mask would have to be EMPTY.
    // Follow S3's narrower publication contract. Even if a different P1
    // writer supports independent row certificates without page storage,
    // never accept such masks here or on a partial block.
    if (rows == 0xffu || (rows != 0u && (q.state != 2u || page == 0u))) return -1;
    const bool emptyRow = (rows & (1u << (q.k >> 3u))) != 0u;

    const uint emptyBits = as_type<uint>(-100000.0f);
    if (q.state == 1u) {
        if (page != 0u || dir[row] != emptyBits) return -1;
        return dir[row + 1u] == emptyBits ? 1 : -1;
    }
    if (q.state == 3u && !q.lower) return -1;

    // Complete block verdicts precede any AUX or POOL access. Day looks
    // for a small upper, dusk for a covering lower. Read both for proof.
    const bool upperFirst = day || q.state == 2u;
    const uint first = dir[row + (upperFirst ? 0u : 1u)];
    // A failed proof can stop here only if no row, SOLO, NEAR or
    // fine continuation could be used. Success still requires both words.
    if (page == 0u && !emptyRow && head.columns.z == 0u &&
        q.nearBase == 0u && s4_depth07(first)) {
        const float bound = as_type<float>(first);
        if (q.state == 2u ? bound >= q.z + 0.49f : s4_no_pair07(bound, q.z)) return 0;
    }
    const uint second = dir[row + (upperFirst ? 1u : 0u)];
    const uint h = upperFirst ? first : second;
    const uint l = upperFirst ? second : first;
    q.complete = true;
    if (q.state == 2u) {
        if (l != 0xff800000u) return -1;
        if (h == 0x7f800000u) {
            if (rows != 0u) return -1;
            q.complete = false;
        } else {
            if (!s4_depth07(h)) return -1;
            if (as_type<float>(h) < q.z + 0.49f) return 1;
        }
    } else {
        if (!s4_depth07(h) || !s4_depth07(l) || s4_zero_pair07(h, l)) return -1;
        const int cert = s4_pair07(as_type<float>(h), as_type<float>(l), q.z, day);
        if (cert != 0) return cert;
    }
    // P1 binds this independent eight-cell proof to the current DIR.
    // The high byte is never included in slot arithmetic. A clear bit
    // is unknown; it cannot erase an independent AUX or fine proof.
    if (emptyRow) return 1;
    q.coarseHiBits = h;
    q.coarseLoBits = l;

    if (page == 0u) {
        if (!q.complete) return 0;
        if (head.columns.z != 0u && head.columns.x != 0u) {
            // Day Cover has no empty bits. Without NEAR all possible
            // masks (including malformed ones) are unresolved here.
            if (day && q.state == 3u && q.nearBase == 0u) return 0;
            const int aux = s4_tier_aux07(dir, head.columns.x, q, day);
            if (aux != 4 && aux != 5) return aux;
        }
        if (q.nearBase != 0u) s4_candidate07(ctx, q, as_type<float>(h));
        return 0;
    }

    if (q.complete && head.columns.x != 0u) {
        const int aux = s4_tier_aux07(dir, head.columns.x, q, day);
        if (aux == 5) {
            if (q.nearBase != 0u) s4_candidate07(ctx, q, as_type<float>(h));
            return 0;
        }
        if (aux != 4) return aux;
    }
    q.slot = page - 1u;
    return s4_tier_fine07(pool, q, ctx, day);
}
