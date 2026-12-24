
// 07/M2 R2. City sun-visibility certificate call site glue (C02 semantics).
// dir07 = fragment buffer 8 (P1 DIR), pool07 = 9 (P1 POOL, or the DIR buffer with
// frame.w = 0 when page_cap is 0), k07 = 10 (host control). frame is exactly the
// S6 checked_binding result (AS snapshot, S6 epoch, real DIR words, real POOL words);
// flags bit0 day, bit1 dusk, set by the host only when S6 routes UseTable, sun.w > 0
// and the sun matches bit for bit. Codes: -1 outside, 0 ambiguous, 1 lit, 2 near-dark.
struct M2Control07 { metal::uint4 frame; uint flags; uint pad0; uint pad1; uint pad2; };
inline int m2_lookup07(device const uint* dir07, device const uint* pool07, constant M2Control07& k07,
                       metal::float3 o, metal::float3 ray, float optics) {
    if (!(optics > 0.5f)) return -1;
    const bool day = ray.y > 0.5f;
    /*M2_PERIOD*/
    if ((k07.flags & (day ? 1u : 2u)) == 0u) return -1;
    /*M2_READ*/
}
