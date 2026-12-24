// R4 / J07-R2-02. Replacement reader for the coalesced shader only.
// Each call site has one immutable binding. Use absolute word offsets
// within that binding as keys. No execution width, lane index, helper
// coverage, derivative or reconvergence at the caller is assumed.
//
// Each participant takes all rounds. Select the next pending address and
// elect the first *matching* active participant by exclusive prefix sum.
// Only that participant loads. OR with zero preserves all bits, including
// sentinel values and signed zero. Never broadcast z, k or a verdict.
inline metal::uint4 s4_record07(device const uint* base, uint offset) {
    bool done = false;
    metal::uint4 result = metal::uint4(0u);
    for (uint i = 0u; i < 2u; ++i) {
        const uint key = metal::simd_min(done ? 0xffffffffu : offset);
        if (key == 0xffffffffu) break;
        const bool match = !done && offset == key;
        const uint prior = metal::simd_prefix_exclusive_sum(uint(match));
        const bool elected = match && prior == 0u;
        metal::uint4 words = metal::uint4(0u);
        if (elected) words = s4_load4_07(base + offset);
        const uint writers = metal::simd_sum(uint(elected));
        const uint source = metal::simd_or(elected ? offset : 0u);
        const metal::uint4 fetched = metal::uint4(metal::simd_or(words.x), metal::simd_or(words.y),
                                                   metal::simd_or(words.z), metal::simd_or(words.w));
        if (match && writers == 1u && source == offset) {
            result = fetched;
            done = true;
        }
    }
    if (!done) result = s4_load4_07(base + offset);
    return result;
}

inline metal::uint2 s4_cell07(device const uint* base, uint offset, bool day) {
    // slot * 132 + 4 + 2*k is injective on 0 <= k < 64. The cap and
    // the page code, owner and valid bit have already passed per lane.
    bool done = false;
    metal::uint2 result = metal::uint2(0u);
    for (uint i = 0u; i < 2u /* S4_FINE_ROUNDS */; ++i) {
        const uint key = metal::simd_min(done ? 0xffffffffu : offset);
        if (key == 0xffffffffu) break;
        const bool match = !done && offset == key;
        const uint prior = metal::simd_prefix_exclusive_sum(uint(match));
        const bool elected = match && prior == 0u;
        metal::uint2 words = metal::uint2(0u);
        if (elected) words = s4_load2_07(base + offset, day);
        const uint writers = metal::simd_sum(uint(elected));
        const uint source = metal::simd_or(elected ? offset : 0u);
        const metal::uint2 fetched = metal::uint2(metal::simd_or(words.x), metal::simd_or(words.y));
        if (match && writers == 1u && source == offset) {
            result = fetched;
            done = true;
        }
    }
    if (!done) result = s4_load2_07(base + offset, day);
    return result;
}

// S4_GROUP_HEADER
inline bool s4_group_head07(device const uint* dir, metal::float3 ray,
                            metal::uint4 frame, thread S4Head07& head) {
    // The same Metal buffer is bound for the entire draw. Even with a
    // varying sun or binding descriptor the scalar validation remains valid.
    const metal::uint3 bits = as_type<metal::uint3>(ray);
    const metal::uint3 firstRay = metal::simd_broadcast_first(bits);
    const metal::uint4 firstFrame = metal::simd_broadcast_first(frame);
    const bool same = metal::simd_all(metal::all(bits == firstRay) &&
                                      metal::all(frame == firstFrame));
    if (!same) return s4_decode07(dir, ray, frame, head);

    S4Head07 localHead = {};
    uint status = 0u;
    if (metal::simd_is_first()) {
        status = s4_decode07(dir, ray, frame, localHead) ? 1u : 2u;
    }
    const uint checked = metal::simd_broadcast_first(status);
    if (checked == 0u) return s4_decode07(dir, ray, frame, head);
    if (checked != 1u) return false;
    head.u = metal::simd_broadcast_first(localHead.u);
    head.v = metal::simd_broadcast_first(localHead.v);
    head.dim = metal::simd_broadcast_first(localHead.dim);
    head.grid = metal::simd_broadcast_first(localHead.grid);
    head.columns = metal::simd_broadcast_first(localHead.columns);
    return true;
}
