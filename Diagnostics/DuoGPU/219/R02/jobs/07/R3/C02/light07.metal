// ---- 07 C02 light07 semantics v3 (mirror of light07.rs v3; keep in lock step) ----
// NOT compiled in R3 (static round). Certificates only choose the hit distance fed
// into the byte-identical original town_sun return expression.
// -1 outside, 0 ambiguous -> original city_query; 1 lit (d=1150); 2 dark (d=0.58);
// 3 near-only (one nativeHit, same d as original). Every validity test is integer
// work on IEEE bits first, so fast-math (nnan/ninf) cannot certify a bad operand;
// float compares run only on operands already proven to be finite depths.
#ifndef L07_SEMANTICS
#define L07_SEMANTICS 3
#define L07_LIT_MARGIN 0.49f
#define L07_DARK_NEAR 0.67f
#define L07_DARK_FAR 965.85f
#define L07_NEAR_FREE 966.15f
#define L07_EXP_MASK 0x7f800000u
#define L07_ABS_MASK 0x7fffffffu
#define L07_Z_LIMIT_BITS 0x47800000u   // 65536.0f, strict <
#define L07_DOMAIN_BITS 0x47000000u    // 32768.0f, strict <
#define L07_EMPTY_BITS 0xc7c35000u     // -100000.0f
#define L07_NEG_INF_BITS 0xff800000u
#define L07_HALF_BITS 0x3f000000u      // 0.5f
#define L07_DARK_D 0.58f

inline bool l07_fin(float x) { return (as_type<uint>(x) & L07_EXP_MASK) != L07_EXP_MASK; }
inline bool l07_depth_ok(float x) { return (as_type<uint>(x) & L07_ABS_MASK) < L07_Z_LIMIT_BITS; }
inline bool l07_zok(float z) { return l07_depth_ok(z); }
inline bool l07_hi_ok(float hi) { return as_type<uint>(hi) == L07_EMPTY_BITS || l07_depth_ok(hi); }
inline bool l07_in_domain(metal::float3 o) {
    const metal::uint3 b = as_type<metal::uint3>(o) & metal::uint3(L07_ABS_MASK);
    return metal::all(b < metal::uint3(L07_DOMAIN_BITS));
}
inline bool l07_sun_ok(metal::float3 s) {
    const metal::uint3 b = as_type<metal::uint3>(s) & metal::uint3(L07_EXP_MASK);
    return metal::all(b != metal::uint3(L07_EXP_MASK));
}
// Day selector (`ray.y > 0.5`) only after the vector is proven finite. -1 = bad.
inline int l07_day(metal::float3 s) { return l07_sun_ok(s) ? (s.y > 0.5f ? 1 : 0) : -1; }
// Positive, finite and > 0.5, pure integer compare on bits (no float semantics).
inline bool l07_rt_gate_bits(float optics) {
    const uint b = as_type<uint>(optics);
    return b > L07_HALF_BITS && b < L07_EXP_MASK;
}
inline bool l07_rt_on(float optics) { return l07_rt_gate_bits(optics); }

// 0 ambiguous, 1 lit, 2 dark.
inline int l07_classify(float hi, float lo, float z) {
    if (!l07_depth_ok(z) || !l07_hi_ok(hi)) return 0;
    const uint lb = as_type<uint>(lo);
    const bool noProof = lb == L07_EMPTY_BITS || lb == L07_NEG_INF_BITS;
    const bool proof = !noProof && l07_depth_ok(lo);
    if (!noProof && !proof) return 0;            // bad lo -> whole cell ambiguous
    if (proof && !(lo <= hi)) return 0;          // inverted
    if (hi < z + L07_LIT_MARGIN) return 1;
    if (proof && lo > z + L07_DARK_NEAR && hi < z + L07_DARK_FAR) return 2;
    return 0;
}
// + 3 near-only: complete allMin (optional plane; a page is not required) <= hi.
inline int l07_classify_ext(float hi, float lo, float allMin, bool hasAllMin, float z) {
    const int c = l07_classify(hi, lo, z);
    if (c != 0 || !hasAllMin) return c;
    if (!l07_depth_ok(z) || !l07_hi_ok(hi) || !l07_depth_ok(allMin)) return 0;
    if (allMin <= hi && allMin > z + L07_NEAR_FREE) return 3;
    return 0;
}
// frame = (AS snapshot, published epoch, DIR words, POOL words) from S6 checked_binding.
// Zero fine pages are legal: POOL words may be a small placeholder (no % 132 rule).
inline bool l07_frame_ok(metal::uint4 frame) { return frame.x != 0u && frame.y != 0u; }
inline bool l07_key_match(metal::float3 headSun, metal::float3 sun) {
    return metal::all(as_type<metal::uint3>(headSun) == as_type<metal::uint3>(sun));
}
#ifndef L07_CERT
#define L07_CERT(o, s) (-1)
#endif
#endif
// ---- end light07 v3 ----
