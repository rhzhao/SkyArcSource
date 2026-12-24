// R11. Keep the page address local. No page index, stamp, row, state,
// column base or projection basis is needed beyond the page gate.
struct S4Fine07 {
    metal::uint2 span;
    float z;
    bool lower;
    uint nearWord;
    uint owner; // consumed only by the legacy context
};

inline int s4_shared_tail07(device const uint* pool, uint addr, S4Fine07 f,
                            thread float& hi, bool day) {
    const bool keep = f.nearWord != 0u;
    if (day) return s4_day_cell07(pool + addr, f.span, f.z, f.lower, keep,
                                  false /* S4_DAY_UPPER */, hi);
    return s4_dusk_cell07(pool + addr, f.span, f.z, f.lower, keep,
                          false /* S4_DUSK_UPPER */, hi);
}

// Single, non-template producer for visibility, compact and compatibility
// callers. No re-entry from the fine read, an ambiguous result or S5.
inline int s4_shared_read07(device const uint* dir, device const uint* pool,
                            metal::float3 o, metal::float3 ray, metal::uint4 frame,
                            uint version, bool wantFloor, thread S4Fine07& f,
                            thread float& hi) {
    if (!s4_binding07(dir, frame, version)) return -1;
    const bool day = as_type<uint>(ray.y) > 0x3f000000u;
    uint addr;
    {
        S4Work07 q = {};
        uint page;
        S4Head07 head = {};
        metal::uint2 coarse;
        if (s4_prepare07(dir, o, ray, frame, head, coarse, q) != 4) return -1;
        if (head.columns.y != 0u) {
            const int tile = s4_order_super07(dir, head.columns.y, coarse, head.grid.x,
                                             q.z, q.lower, day);
            if (tile != 4) return tile;
        }

        // S4_PERIOD_BEGIN
        // The selected logical cell owns this record even for a 2x2 run.
        // Seal, page and row bits are consumed once before depth dispatch.
        device const uint* e = dir + 32u + 4u * q.ci;
        const uint seal = e[3];
        q.state = seal & 3u;
        if (q.state == 0u) return 0;
        if (q.state == 3u && !q.lower) return -1;
        q.code = seal >> 2u;
        uint rows;
        if (!s4_page07(e[2], q.code, q.state, head.grid.y, version == 0x07219002u,
                       page, rows)) return -1;
        if (q.state == 1u) {
            const uint emptyBits = as_type<uint>(-100000.0f);
            return page == 0u && e[0] == emptyBits && e[1] == emptyBits ? 1 : -1;
        }

        // No compact continuation without a real page. Page-less SOLO
        // can still settle visibility independently, never a floor.
        if (!wantFloor || page == 0u) q.nearBase = 0u;
        const bool terminal = page == 0u && (head.columns.z == 0u || (day && q.state == 3u));
        q.complete = true;
        int verdict;
        if (q.state == 2u) verdict = s4_order_upper07(e, rows, terminal, q);
        else if (day) verdict = s4_day_cover07(e, terminal, q);
        else verdict = s4_dusk_cover07(e, terminal, q);
        if (verdict != 4) return verdict;

        // S4_PERIOD_END
        if (q.complete && head.columns.x != 0u && (page != 0u || head.columns.z != 0u)) {
            const int aux = s4_order_aux07(dir + head.columns.x + 4u * q.ci, q, day);
            if (aux == 5) return 0; // no checked page
            if (aux != 4) return aux;
        }
        if (page == 0u) return 0;
        addr = s4_cell_address07(pool, page, q.pageCap, q.code, q.ci, q.k);
        if (addr == 0u) return 0;
        f.span = s4_span07(q);
        f.z = q.z;
        f.lower = q.lower;
        f.nearWord = q.complete && q.nearBase >= 36u ? q.nearBase + q.ci : 0u;
        f.owner = q.ci;
    }
    return s4_shared_tail07(pool, addr, f, hi, day);
}

// Only private verdict 5 reaches here. The fine pair is valid, ordered
// and within the coarse span. An Upper contributes no lower witness.
inline void s4_export07(thread uint&, S4Fine07, float) {}
inline void s4_export07(thread S07NearMin& dst, S4Fine07 f, float hi) {
    if (f.nearWord == 0u) return;
    dst.ceiling = f.span.y == 0xff800000u ? hi : as_type<float>(f.span.y);
    dst.z = f.z;
    dst.address = f.nearWord;
}
inline void s4_export07(thread S07NearCtx& dst, S4Fine07 f, float hi) {
    if (f.nearWord == 0u) return;
    dst.ci = f.owner;
    dst.nearBase = f.nearWord - f.owner;
    dst.coarseHiBits = f.span.x;
    dst.coarseLoBits = f.span.y;
    dst.state = f.span.y == 0xff800000u ? 2u : 3u;
    dst.hi = hi;
    dst.z = f.z;
    dst.lower = f.lower;
}

// The only type-dependent work is selecting the consumer and exporting
// its result. No DIR or POOL read is permitted outside the common call.
template<typename Evidence>
inline int s4_lookup07(device const uint* dir, device const uint* pool,
                       metal::float3 o, metal::float3 ray, metal::uint4 frame,
                       thread Evidence& ctx, uint version) {
    S4Fine07 f = {};
    float hi = 0.0f;
    const bool wantFloor = s4_order_near07(ctx, 1u) != 0u;
    const int verdict = s4_shared_read07(dir, pool, o, ray, frame, version, wantFloor, f, hi);
    if (verdict != 5) return verdict;
    s4_export07(ctx, f, hi);
    return 0;
}
