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
    bool day;
    uint addr;
    {
        S4Work07 q = {};
        uint page;
        S4Head07 head = {};
        metal::uint2 coarse;
        if (s4_prepare07(dir, o, ray, frame, head, coarse, q) != 4) return -1;
        day = head.columns.w == 1u;
        // S4_SUPER_BEGIN
        if (head.columns.y != 0u) {
            const int tile = s4_order_super07(dir, head.columns.y, coarse, head.grid.x,
                                             q.z, q.lower, day);
            if (tile != 4) return tile;
        }
        // S4_SUPER_END

        // S4_PERIOD_BEGIN
        if (!wantFloor) q.nearBase = 0u;
        const int verdict = s4_order_coarse07(dir, head.columns.z != 0u,
                                               version == 0x07219002u, day, q, page);
        if (verdict != 4) return verdict;
        if (s4_dead_tail07(q)) return 0;

        // S4_PERIOD_END
        // S4_AUX_BEGIN
        if (s4_aux_open07(head.columns.x, page, head.columns.z != 0u, q.complete)) {
            const int aux = s4_order_aux07(dir + head.columns.x + 4u * q.ci, q, day);
            if (aux != 4) return s4_confirm07(pool, page, head.columns.z != 0u, q, aux);
        }
        // S4_AUX_END
        if (page == 0u) return 0;
        addr = s4_cell_address07(pool, page, q);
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
    s4_write_min07(dst, f.nearWord, f.span.y, hi, f.z);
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
