// R19 / J07-R4-03. Coalesced and uniform readers are mutually exclusive.
// Each call site has one immutable binding. Use absolute word offsets
// within that binding as keys. No execution width, lane index, helper
// coverage, derivative or reconvergence at the caller is assumed.
//
// Select the next pending address across the active set. Only lanes
// requesting that exact offset participate in the raw-word broadcast.
// Never broadcast a projection, validity decision or visibility result.
inline metal::uint4 s4_record07(device const uint* base, uint offset) {
    bool done = false;
    metal::uint4 result = metal::uint4(0u);
    for (uint i = 0u; i < 2u; ++i) {
        const uint key = metal::simd_min(done ? 0xffffffffu : offset);
        if (key == 0xffffffffu) break;
        if (!done && offset == key) {
            metal::uint4 words = metal::uint4(0u);
            if (metal::simd_is_first()) words = s4_load4_07(base + offset);
            result = metal::simd_broadcast_first(words);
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
        if (!done && offset == key) {
            metal::uint2 words = metal::uint2(0u);
            if (metal::simd_is_first()) words = s4_load2_07(base + offset, day);
            result = metal::simd_broadcast_first(words);
            done = true;
        }
    }
    if (!done) result = s4_load2_07(base + offset, day);
    return result;
}

// S4_UNIFORM_WORDS
// Independent wave reader. Each call site uses one immutable binding.
// Compare word offsets only within that binding and this active set.
// Never elect a lane to validate another ray, frame or page.
inline metal::uint4 s4_record07(device const uint* base, uint offset) {
    const uint key = metal::simd_broadcast_first(offset);
    const bool same = metal::simd_all(offset == key);
    metal::uint4 raw = metal::uint4(0u);
    if (!same || metal::simd_is_first()) raw = s4_load4_07(base + offset);
    if (same) return metal::simd_broadcast_first(raw);
    return raw;
}

inline metal::uint2 s4_cell07(device const uint* base, uint offset, bool day) {
    const uint key = metal::simd_broadcast_first(offset);
    const bool same = metal::simd_all(offset == key);
    metal::uint2 raw = metal::uint2(0u);
    if (!same || metal::simd_is_first()) raw = s4_load2_07(base + offset, day);
    if (same) return metal::simd_broadcast_first(raw);
    return raw;
}
