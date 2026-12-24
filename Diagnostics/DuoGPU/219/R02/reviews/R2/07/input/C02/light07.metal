// ---- 07 C02 light07 semantics v2 (mirror of light07.rs v2; keep in lock step) ----
// Certificates only choose the hit distance fed into the byte-identical original
// town_sun return expression. -1 outside, 0 ambiguous -> original city_query;
// 1 lit (d=1150), 2 dark (d=0.58), 3 near-only (one nativeHit, same d as original).
// Edge tests are decided on bits first, so fast-math (nnan/ninf) cannot turn a
// non-finite operand into a certificate (N07-06). Float compares run only on
// operands already proven finite.
#ifndef L07_SEMANTICS
#define L07_SEMANTICS 2
#define L07_LIT_MARGIN 0.49f
#define L07_DARK_NEAR 0.67f
#define L07_DARK_FAR 965.85f
#define L07_NEAR_FREE 966.15f
#define L07_EXP_MASK 0x7f800000u
#define L07_ABS_MASK 0x7fffffffu
#define L07_Z_LIMIT_BITS 0x47800000u
#define L07_DOMAIN_BITS 0x47000000u
#define L07_DARK_D 0.58f

inline bool l07_fin(float x) { return (as_type<uint>(x) & L07_EXP_MASK) != L07_EXP_MASK; }
inline bool l07_zok(float z) { return (as_type<uint>(z) & L07_ABS_MASK) < L07_Z_LIMIT_BITS; }
inline bool l07_in_domain(metal::float3 o) {
    const metal::uint3 b = as_type<metal::uint3>(o) & metal::uint3(L07_ABS_MASK);
    return metal::all(b < metal::uint3(L07_DOMAIN_BITS));
}
// 0 ambiguous, 1 lit, 2 dark.
inline int l07_classify(float hi, float lo, float z) {
    if (!l07_zok(z) || !l07_fin(hi)) return 0;
    const bool loOk = l07_fin(lo);
    if (loOk && !(lo <= hi)) return 0;
    if (hi < z + L07_LIT_MARGIN) return 1;
    if (loOk && lo > z + L07_DARK_NEAR && hi < z + L07_DARK_FAR) return 2;
    return 0;
}
// + 3 near-only, only with a complete allMin plane (P1 optional) not above hi.
inline int l07_classify_ext(float hi, float lo, float allMin, bool hasAllMin, float z) {
    const int c = l07_classify(hi, lo, z);
    if (c != 0 || !hasAllMin) return c;
    if (!l07_zok(z) || !l07_fin(hi) || !l07_fin(allMin)) return 0;
    if (allMin <= hi && allMin > z + L07_NEAR_FREE) return 3;
    return 0;
}
// frame = (AS snapshot, published epoch, DIR words, POOL words) from S6 checked_binding.
inline bool l07_frame_ok(metal::uint4 frame) { return frame.x != 0u && frame.y != 0u; }
// Conservative RT gate: only optics.x > 0.5 certifies (0.5 / NaN -> original).
inline bool l07_rt_on(float optics) { return l07_fin(optics) && optics > 0.5f; }
inline bool l07_key_match(metal::float3 headSun, metal::float3 sun) {
    return metal::all(as_type<metal::uint3>(headSun) == as_type<metal::uint3>(sun));
}
#ifndef L07_CERT
#define L07_CERT(o, s) (-1)
#endif
#endif
// ---- end light07 v2 ----
