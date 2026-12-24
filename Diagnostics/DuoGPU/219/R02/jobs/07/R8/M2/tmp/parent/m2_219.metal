// 07/M2 R7. City sun-visibility certificate call site glue (C02 semantics).
// dir07 = fragment buffer 8 (P1 DIR), pool07 = 9 (P1 POOL, >= 4 words, never read
// when the logical page count is 0), k07 = 10 (host control). frame is exactly the
// S6 checked_binding_abi result (AS snapshot, S6 epoch, real DIR words, real POOL
// words); flags bit0 day, bit1 dusk, set by the host once per command buffer;
// version = the DIR ABI the host bound (0x07219001 base, 0x07219002 row mask),
// never read from the DIR. S4 re-checks DIR[20] == version.
// Gates are integer tests on IEEE bits, safe under the default fast-math:
// optics finite and > 0.5, sun.w and ray.y positive normal finite.
// Codes: -1 outside, 0 ambiguous, 1 lit, 2 near-dark.
struct M2Control07 { metal::uint4 frame; uint flags; uint version; uint pad1; uint pad2; };
inline int m2_lookup07(device const uint* dir07, device const uint* pool07, constant M2Control07& k07,
                       metal::float3 o, metal::float3 ray, float sunw, float optics) {
    const uint ob = as_type<uint>(optics);
    if (ob <= 0x3f000000u || ob >= 0x7f800000u) return -1;
    const uint wb = as_type<uint>(sunw);
    if (wb < 0x00800000u || wb >= 0x7f800000u) return -1;
    const uint ry = as_type<uint>(ray.y);
    if (ry < 0x00800000u || ry >= 0x7f800000u) return -1;
    const bool day = ry > 0x3f000000u;
    /*M2_PERIOD*/
    if ((k07.flags & (day ? 1u : 2u)) == 0u) return -1;
    /*M2_ABI*/
    /*M2_READ*/
}
