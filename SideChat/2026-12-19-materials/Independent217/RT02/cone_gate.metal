// RT02. Independent fragment helper draft, strict FP32 only. No ray replacement.
// Host must bind a valid buffer even when disabled, or specialize this out.
// Reference flags default to 0. A diagnostic "empty" must still trace in shadow mode.
#include <metal_stdlib>
using namespace metal;
namespace rt02 {
enum Route : uint { Inland = 1u, Ocean = 2u, NightWater = 4u, Glass = 8u };
struct Contract {
    uint2 expected;       // from currently bound AS / committed coverage
    uint2 actual;         // from grid allocation, never copied from expected
    uint cellCount;       // exact validated allocation length in float2s
    uint complete;        // fresh, all stores, same space, full validation
    uint enabledRoutes;   // default 0
    uint certified;       // default 0, see error contract in report
};
struct Cone { float3 oLo, oHi, dLo, dHi; float farT; };
inline bool ordinary(float3 x, float bound) {
    uint3 u = as_type<uint3>(x) & uint3(0x7fffffffu);
    return all(u <= uint3(as_type<uint>(bound))) &&
           !any((u != uint3(0u)) & (u < uint3(0x00800000u)));
}
inline float3 packetMin(float3 v) {
    return float3(simd_min(v.x),simd_min(v.y),simd_min(v.z));
}
inline float3 packetMax(float3 v) {
    return float3(simd_max(v.x),simd_max(v.y),simd_max(v.z));
}
inline uint2 cell(float2 xz) {
    return uint2(int2(xz) + int2(32768)) >> 6u;
}
inline bool sliceEmpty(Cone c, float a, float b, device const float2 *grid) {
    // Nonnegative t. Outward margin applied only to the proof, never to the ray.
    float3 L = fma(c.dLo, float3(a), c.oLo);
    float3 H = fma(c.dHi, float3(a), c.oHi);
    float3 lo = min(L, fma(c.dLo, float3(b), c.oLo)) - float3(0.25f);
    float3 hi = max(H, fma(c.dHi, float3(b), c.oHi)) + float3(0.25f);
    if (!all(lo <= hi) || any(lo.xz < float2(-32768.f)) ||
        any(hi.xz >= float2(32768.f))) return false;
    uint2 p = cell(lo.xz), q = cell(hi.xz);
    uint base = 0u, n = 1024u;
    // Every covered base cell maps into the inclusive rectangle [p,q].
    while (any((q-p) > uint2(1u))) {
        base += n*n;
        n >>= 1u;
        p >>= 1u;
        q >>= 1u;
    }
    for (uint z=p.y; z<=q.y; ++z) {
        for (uint x=p.x; x<=q.x; ++x) {
            float2 y = grid[base + z*n + x];
            if (all(y == float2(65536.f,-65536.f))) continue;
            if (!all(isfinite(y)) || y.x > y.y) return false;
            if (!(hi.y < y.x || lo.y > y.y)) return false;
        }
    }
    return true;
}
// Call inside the existing city branch, after flying and limit calculation.
// Never call on shadow / vehicle / relief / planar rays. Require supported
// subgroup semantics for this call site. Use a scalar specialization otherwise.
inline bool geometricMiss(float3 o, float3 d, float limit, Route route,
                          device const float2 *grid, constant Contract &k) {
    if (k.complete != 1u || k.cellCount != 1398101u ||
        all(k.expected == uint2(0u)) || any(k.expected != k.actual)) return false;
    if (route != Inland && route != Ocean && route != NightWater && route != Glass)
        return false;
    if (!ordinary(o,32768.f) || !ordinary(d,2.f) || all(d == float3(0.f)) ||
        !(limit >= 0.f && limit <= 2048.f)) return false;
    float T = max(limit, 0.11f + 0.001f);
    Cone c = {o,o,d,d,T};
    if (route != Glass) {
        c.oLo = packetMin(o); c.oHi = packetMax(o);
        c.dLo = packetMin(d); c.dHi = packetMax(d);
        c.farT = simd_max(T);
    }
    // Verify containment per consumer. No elected lane or broadcast.
    if (!ordinary(c.oLo,32768.f) || !ordinary(c.oHi,32768.f) ||
        !ordinary(c.dLo,2.f) || !ordinary(c.dHi,2.f) ||
        !all(c.oLo <= o) || !all(o <= c.oHi) ||
        !all(c.dLo <= d) || !all(d <= c.dHi) ||
        !(T <= c.farT && c.farT <= 2048.f)) return false;
    float a = 0.f;
    for (uint i=1u; i<=4u; ++i) {
        float b = (i == 4u) ? c.farT : c.farT*(float(i)*0.25f);
        if (!(a <= b && b <= c.farT) || !sliceEmpty(c,a,b,grid)) return false;
        a = b;
    }
    return true;
}
inline bool maySkipCity(float3 o, float3 d, float limit, Route route,
                        device const float2 *grid, constant Contract &k) {
    if (k.certified != 1u || (k.enabledRoutes & uint(route)) == 0u) return false;
    return geometricMiss(o,d,limit,route,grid,k);
}
} // namespace rt02
