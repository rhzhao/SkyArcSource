// 07/M2 R9. City sun-visibility certificate call site glue (C02 semantics).
// dir07 = fragment buffer 8 (P1 DIR), pool07 = 9 (P1 POOL, >= 4 words, never read
// when the logical page count is 0), k07 = 10 (host control). frame is exactly the
// S6 checked_binding_abi result (AS snapshot, S6 epoch, real DIR words, real POOL
// words); flags bit0 day, bit1 dusk, set by the host once per command buffer from
// the C02 frozen effective light; version = the DIR ABI the host bound this frame
// (0x07219001 base, 0x07219002 row mask), never read from the DIR. S4 re-checks
// DIR[20] == version.
// R9: the ONLY enabling domain gate is C02 l07_site_open(o07, _e57, g.optics.x,
// dist_5) in front of this call (RT, sun.w, direction / horizon, view distance,
// |o07| < 32768, all integer bit tests); o is C02 l07_origin(p_24), lifted once.
// This function keeps only the period selector, the host flags and the ABI gate;
// sunw / optics stay in the signature (S5 anchor, seven arguments).
// Codes: -1 outside, 0 ambiguous, 1 lit, 2 near-dark.
struct M2Control07 { metal::uint4 frame; uint flags; uint version; uint pad1; uint pad2; };
inline int m2_lookup07(device const uint* dir07, device const uint* pool07, constant M2Control07& k07,
                       metal::float3 o, metal::float3 ray, float sunw, float optics) {
    const bool day = as_type<uint>(ray.y) > 0x3f000000u;
    /*M2_PERIOD*/
    if ((k07.flags & (day ? 1u : 2u)) == 0u) return -1;
    /*M2_ABI*/
    /*M2_READ*/
}
