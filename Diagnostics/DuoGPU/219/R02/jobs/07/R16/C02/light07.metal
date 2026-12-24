// ---- 07 C02 light07 semantics v9 (mirror of light07.rs v9; keep in lock step) ----
// NOT compiled in R3/R4 (static rounds). Certificates only choose the hit distance fed
// into the byte-identical original town_sun return expression.
// -1 outside, 0 ambiguous -> original city_query; 1 lit (d=1150); 2 dark (d=0.58);
// 3 near-only (one nativeHit, same d as original). Every validity test is integer
// work on IEEE bits first, so fast-math (nnan/ninf/FTZ) cannot certify a bad operand;
// float compares run only on operands already proven to be finite depths.
// v4: normal-positive sun.y / sun.w gates, below horizon never "dusk" (N07-R3-02);
// fine-cell lo = -inf always falls back, coarse -inf only via state metadata
// (N07-R3-03); zero-pair poison (N07-R3-06); zero-weight gate helper (JM-R3-01).
#ifndef L07_SEMANTICS
#define L07_SEMANTICS 9
#define L07_LIT_MARGIN 0.49f
#define L07_DARK_NEAR 0.67f
#define L07_DARK_FAR 965.85f
#define L07_NEAR_FREE 966.15f
#define L07_EXP_MASK 0x7f800000u
#define L07_ABS_MASK 0x7fffffffu
#define L07_NORMAL_MIN_BITS 0x00800000u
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
// Positive, normal, finite.
inline bool l07_normal_pos(float x) {
    const uint b = as_type<uint>(x);
    return b >= L07_NORMAL_MIN_BITS && b < L07_EXP_MASK;
}
// ±0 or normal finite (subnormal rejected: FTZ).
inline bool l07_comp_ok(float x) {
    const uint a = as_type<uint>(x) & L07_ABS_MASK;
    return a == 0u || (a >= L07_NORMAL_MIN_BITS && a < L07_EXP_MASK);
}
inline bool l07_zero_pair(uint hiBits, uint loBits) { return ((hiBits | loBits) & L07_ABS_MASK) == 0u; }
inline bool l07_in_domain(metal::float3 o) {
    const metal::uint3 b = as_type<metal::uint3>(o) & metal::uint3(L07_ABS_MASK);
    return metal::all(b < metal::uint3(L07_DOMAIN_BITS));
}
// Components ±0/normal finite and s.y positive normal (above the horizon).
inline bool l07_sun_ok(metal::float3 s) {
    return l07_comp_ok(s.x) && l07_comp_ok(s.z) && l07_normal_pos(s.y);
}
// Day selector (`ray.y > 0.5`), integer only. -1 = bad / at or below horizon.
inline int l07_day(metal::float3 s) {
    if (!l07_sun_ok(s)) return -1;
    return as_type<uint>(s.y) > L07_HALF_BITS ? 1 : 0;
}
// Positive, finite and > 0.5, pure integer compare on bits (no float semantics).
inline bool l07_rt_gate_bits(float optics) {
    const uint b = as_type<uint>(optics);
    return b > L07_HALF_BITS && b < L07_EXP_MASK;
}
inline bool l07_rt_on(float optics) { return l07_rt_gate_bits(optics); }
// sun.w gate (no_direct_sun mirror): positive normal finite.
inline bool l07_sun_w_on(float w) { return l07_normal_pos(w); }

// Fine-cell / generic: 0 ambiguous, 1 lit, 2 dark. Same as P1 classify / S4 s4_fine07.
inline int l07_classify(float hi, float lo, float z) {
    if (!l07_depth_ok(z)) return 0;
    const uint hb = as_type<uint>(hi), lb = as_type<uint>(lo);
    if (hb == L07_EMPTY_BITS) return lb == L07_EMPTY_BITS ? 1 : 0;   // known-empty pair only
    if (!l07_depth_ok(hi) || l07_zero_pair(hb, lb)) return 0;
    const bool noProof = lb == L07_EMPTY_BITS;
    const bool proof = !noProof && l07_depth_ok(lo);
    if (!noProof && !proof) return 0;            // -inf, NaN, Inf, out of range -> fall back
    if (proof && !(lo <= hi)) return 0;          // inverted
    if (hi < z + L07_LIT_MARGIN) return 1;
    if (proof && lo > z + L07_DARK_NEAR && hi < z + L07_DARK_FAR) return 2;
    return 0;
}
// Coarse entry by P1 seal state (low 2 bits): 1 Empty, 2 Upper (lo = -inf), 3 Cover.
inline int l07_classify_coarse(uint state, float hi, float lo, float z) {
    if (!l07_depth_ok(z)) return 0;
    const uint hb = as_type<uint>(hi), lb = as_type<uint>(lo);
    if (state == 1u) return (hb == L07_EMPTY_BITS && lb == L07_EMPTY_BITS) ? 1 : 0;
    if (state == 2u) {
        if (!l07_depth_ok(hi) || lb != L07_NEG_INF_BITS) return 0;
        return hi < z + L07_LIT_MARGIN ? 1 : 0;
    }
    if (state == 3u) {
        if (!l07_depth_ok(hi) || !l07_depth_ok(lo)) return 0;
        return l07_classify(hi, lo, z);
    }
    return 0;
}
// + 3 near-only: complete allMin (optional plane; a page is not required) <= hi.
inline int l07_classify_ext(float hi, float lo, float allMin, bool hasAllMin, float z) {
    const int c = l07_classify(hi, lo, z);
    if (c != 0 || !hasAllMin) return c;
    if (!l07_depth_ok(z) || !l07_depth_ok(hi) || !l07_depth_ok(allMin)) return 0;
    if (allMin <= hi && allMin > z + L07_NEAR_FREE) return 3;
    return 0;
}
// frame = (AS snapshot, published epoch, DIR words, POOL words) from S6 checked_binding.
// Zero fine pages are legal: POOL words may be a small placeholder (no % 132 rule).
inline bool l07_frame_ok(metal::uint4 frame) { return frame.x != 0u && frame.y != 0u; }
inline bool l07_key_match(metal::float3 headSun, metal::float3 sun) {
    return metal::all(as_type<metal::uint3>(headSun) == as_type<metal::uint3>(sun));
}
// JM-R3-01: `w * town_sun(..)` may skip town_sun only when w is exactly ±0; keep the
// multiply with 1.0 substituted so the sign of zero is preserved.
inline bool l07_zero_weight(float w) { return (as_type<uint>(w) & L07_ABS_MASK) == 0u; }
// v5 view-distance gate: +0 <= dist <= 3250.0f and finite, unsigned compare on bits
// (rejects -0, negatives, NaN, Inf). dist > 3250 never reaches the site (town_sun early-out).
#define L07_VIEW_MAX_BITS 0x454b2000u
inline bool l07_view_ok(float dist) { return as_type<uint>(dist) <= L07_VIEW_MAX_BITS; }
// v5 low-cost return shared by the day and dusk paths (patch switch fast_ret, default off).
// MSL smoothstep returns exactly 0.0 for x <= edge0 and 1.0 for x >= edge1, so the
// short cuts equal the original; inside 966 < d < 1150 and 2250 < dist < 3250 the
// original smoothstep with the original arguments runs. No derivative, no sampling,
// only the town_sun return line changes; callers and every non-direct term are untouched.
// v6: written in A's term order 1.0 - ((0.94 * near) * keep); DARK uses near = (1.0 - 0.0).
inline float l07_direct_fast(int cert, float d, float dist) {
    if (cert == 1) return 1.0;
    const float keep = (dist <= 2250.0) ? 1.0 : (1.0 - metal::smoothstep(2250.0, 3250.0, dist));
    if (cert == 2) return 1.0 - ((0.94 * (1.0 - 0.0)) * keep);
    const float near = (d <= 0.84 * 1150.0) ? 1.0
                     : ((d >= 1150.0) ? 0.0 : (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, d)));
    return 1.0 - ((0.94 * near) * keep);
}
// R5 name kept as an alias.
inline float l07_town_factor(int cert, float d, float dist) { return l07_direct_fast(cert, d, dist); }
// v6: A's town_sun return expression, token for token (d = _e60.d, dist = dist_5).
// For S5 residual paths / references; M2 keeps A's own return line when fast_ret is off.
inline float l07_direct_a(float d, float dist) {
    return 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, d))) * (1.0 - metal::smoothstep(2250.0, 3250.0, dist)));
}
// v6: every fragment-side gate in one place, all integer work on IEEE bits:
// RT positive finite > 0.5, sun.w positive normal, sun.xz ±0/normal and sun.y positive
// normal, view distance +0..3250. M2: c07 = l07_gate(g.optics.x, _e57.w, _e57.xyz, dist_5) ? CERT : -1;
inline bool l07_gate(float optics, float sunW, metal::float3 ray, float dist) {
    return l07_rt_gate_bits(optics) && l07_sun_w_on(sunW) && l07_sun_ok(ray) && l07_view_ok(dist);
}
// v8: plus the origin precision domain |o| < 32768 on bits, so an origin outside the
// z error budget never reaches a certificate (never classified lit or dark).
// M2: c07 = l07_gate_o(g.optics.x, _e57.w, _e57.xyz, dist_5, o07) ? CERT : -1;
inline bool l07_gate_o(float optics, float sunW, metal::float3 ray, float dist, metal::float3 o) {
    return l07_gate(optics, sunW, ray, dist) && l07_in_domain(o);
}
// ---- v9: the one site entry M2 embeds (see patch.site_block) ----
// The only place the 0.12 m origin lift happens; A's exact expression. Lookups (S4)
// take this o07 as given and never add 0.12 again.
inline metal::float3 l07_origin(metal::float3 p) { return p + metal::float3(0.0, 0.12, 0.0); }
// The single domain gate folded from l07_gate_o: RT bits, sun.w positive normal,
// direction ±0/normal with y positive normal, view +0..3250, |o07| < 32768. Integer
// work on IEEE bits only. false -> c07 = -1 -> original city_query.
inline bool l07_site_open(metal::float3 o07, metal::float4 sun, float optics, float dist) {
    return l07_gate_o(optics, sun.w, sun.xyz, dist, o07);
}
// Hit distance fed to A's return: LIT -> miss value 1150.0, DARK -> 0.58 (< 966,
// smoothstep exactly 0), otherwise the distance the original query returned.
inline float l07_site_d(int cert, float queried) {
    return (cert == 1) ? 1150.0 : ((cert == 2) ? L07_DARK_D : queried);
}
// Old-style lighting folded in: A's return expression on the substituted distance.
// Optional single-function tail (replace the return line after S5); the default trunk
// keeps A's own return line, which computes exactly this.
inline float l07_site_light(int cert, float queried, float dist) {
    return l07_direct_a(l07_site_d(cert, queried), dist);
}
#ifndef L07_CERT
#define L07_CERT(o, s) (-1)
#endif
#endif
// ---- end light07 v9 ----
