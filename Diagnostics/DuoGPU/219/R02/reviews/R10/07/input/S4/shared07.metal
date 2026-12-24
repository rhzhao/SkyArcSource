// R9. The only period-specializable continuation is downstream of the
// common DIR read. It cannot fetch a header, coarse record or page number.
// The return value 5 is private: only a validated fine pair can issue it.
inline int s4_shared_tail07(device const uint* pool, uint addr, float z, bool lower,
                            bool keep, thread float& hi, bool day) {
    if (day) return s4_day_cell07(pool + addr, z, lower, keep, hi);
    return s4_dusk_cell07(pool + addr, z, lower, keep, hi);
}

// Single, non-template producer for visibility, compact and compatibility
// callers. No re-entry from the fine read, an ambiguous result or S5.
inline int s4_shared_read07(device const uint* dir, device const uint* pool,
                            metal::float3 o, metal::float3 ray, metal::uint4 frame,
                            uint version, bool wantFloor, thread S4Work07& q,
                            thread float& hi) {
    if (!s4_binding07(dir, frame, version)) return -1;
    const bool day = as_type<uint>(ray.y) > 0x3f000000u;
    uint page;
    {
        S4Head07 head = {};
        metal::uint2 coarse;
        if (s4_prepare07(dir, o, ray, frame, head, coarse, q) != 4) return -1;
        if (head.columns.y != 0u) {
            const int tile = s4_order_super07(dir, head.columns.y, coarse, head.grid.x,
                                             q.z, q.lower, day);
            if (tile != 4) return tile;
        }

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

        if (q.complete && head.columns.x != 0u && (page != 0u || head.columns.z != 0u)) {
            const int aux = s4_order_aux07(dir + head.columns.x + 4u * q.ci, q, day);
            if (aux == 5) return 0; // no checked page
            if (aux != 4) return aux;
        }
    }

    if (page == 0u) return 0;
    const uint addr = s4_cell_address07(pool, page, q.code, q.ci, q.k);
    if (addr == 0u) return 0;
    const bool keep = q.complete && q.nearBase != 0u;
    return s4_shared_tail07(pool, addr, q.z, q.lower, keep, hi, day);
}

// The only type-dependent work is selecting the consumer and exporting
// its result. No DIR or POOL read is permitted outside the common call.
template<typename Evidence>
inline int s4_lookup07(device const uint* dir, device const uint* pool,
                       metal::float3 o, metal::float3 ray, metal::uint4 frame,
                       thread Evidence& ctx, uint version) {
    S4Work07 q = {};
    float hi = 0.0f;
    const bool wantFloor = s4_order_near07(ctx, 1u) != 0u;
    const int verdict = s4_shared_read07(dir, pool, o, ray, frame, version, wantFloor, q, hi);
    if (verdict != 5) return verdict;
    if (q.nearBase != 0u) s4_candidate07(ctx, q, hi);
    return 0;
}
