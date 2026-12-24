// RT03 fragment helper draft. Bind separately from blocks. No slot assigned.
// sc = (authoritative count, actual ref elements, globals, tail_base)
// hc = actual Head elements. indexOK is host-approved for this immutable frame.
// All counts must fit the actual bound ranges. A missing authority blocks publish.
// The full-only pipeline may omit indexing entirely.
#include <metal_stdlib>
using namespace metal;

struct LocalSpan { uint first, count, tail, mode; };
struct Walk { uint localPos, globalPos, prev; bool started; };

inline bool rt03_span(float2 p, uint4 sc, uint hc, bool indexOK,
                      device const LocalSpan *heads, thread LocalSpan &h) {
    if (!indexOK || !all(isfinite(p)) || any(abs(p) >= float2(24576.0f))) return false;
    if (sc.z > sc.w || sc.w > sc.y || sc.z > sc.x) return false;
    uint2 tile = uint2((p + 24576.0f) / 64.0f);
    if (any(tile >= uint2(768u))) return false; // even for a rounded-in X
    float2 lo = float2(tile) * 64.0f - 24576.0f;
    if (any(p < lo) || any(p > lo + 64.0f)) return false;
    uint at = tile.x + 768u * tile.y;
    if (at >= hc) return false;
    h = heads[at];
    if (h.mode != 0u || h.count > sc.x - sc.z) return false;
    uint a = min(4u, h.count);
    if (h.first < sc.z || h.first > sc.w || a > sc.w - h.first) return false;
    if (h.tail < sc.w || h.tail > sc.y || h.count - a > sc.y - h.tail) return false;
    return true;
}

// Both streams are strictly increasing snapshot ordinals, never hashed IDs.
// Call exactly (h.count + sc.z) times after rt03_span. A collision rejects
// the entire walk. UINT_MAX can never be an ordinal even for UINT_MAX lights.
inline bool rt03_next(thread Walk &w, LocalSpan h, uint4 sc,
                      device const uint *refs, thread uint &id) {
    uint a = 0xffffffffu, b = 0xffffffffu;
    if (w.localPos < h.count) {
        uint i = w.localPos < 4u ? h.first + w.localPos : h.tail + (w.localPos - 4u);
        a = refs[i];
        if (a >= sc.x) return false;
    }
    if (w.globalPos < sc.z) {
        b = refs[w.globalPos];
        if (b >= sc.x) return false;
    }
    if (a == b) return false;
    id = min(a, b);
    if (w.started && id <= w.prev) return false;
    if (a < b) ++w.localPos;
    else ++w.globalPos;
    w.started = true;
    w.prev = id;
    return true;
}

// Existing street family only. Preserve the arithmetic and original clamp.
// Integrator must use the exact frozen sat implementation and FP compiler mode.
inline float rt03_sat(float x) { return clamp(x, 0.0f, 1.0f); }
inline void rt03_add(float3 p, float3 n, bool wall, float4 lamp, thread float &pool) {
    float3 d = lamp.xyz - p;
    if (wall) {
        float r2 = dot(d.xz, d.xz);
        if (r2 >= 1156.0f) return;
        float face = rt03_sat(dot(n.xz, d.xz) * rsqrt(max(0.01f, r2)));
        float pole = lamp.y - lamp.w;
        float reach = 4.0f * (pole + min(12.0f, sqrt(1156.0f - r2)));
        float h = rt03_sat((p.y - lamp.w) / reach);
        float fade = (1.0f - h) * (1.0f - smoothstep(0.28f, 1.0f, h));
        pool += face * (1.0f - smoothstep(225.0f, 1156.0f, r2)) * fade * 26.0f
                / (36.0f + r2 + pole * pole);
    } else {
        float d2 = dot(d, d);
        float facing = rt03_sat(dot(n, d) * rsqrt(max(0.01f, d2)));
        pool += facing * (1.0f - smoothstep(225.0f, 1156.0f, d2))
                * smoothstep(-12.0f, 1.0f, d.y) * 26.0f / (36.0f + d2);
    }
}

inline float3 rt03_street(float3 p, float3 n, bool wall,
                           device const float4 *authority, uint4 sc,
                           device const LocalSpan *heads, uint hc,
                           device const uint *refs, bool indexOK) {
    if ((!wall && p.y > 100.0f) || any(abs(p.xz) >= float2(24576.0f))) return float3(0.0f);
    LocalSpan h = {};
    bool indexed = rt03_span(p.xz, sc, hc, indexOK, heads, h);
    float pool = 0.0f;
    if (indexed) {
        Walk w = {};
        uint total = h.count + sc.z;
        for (uint k = 0u; k < total; ++k) {
            uint id;
            if (!rt03_next(w, h, sc, refs, id)) { indexed = false; break; }
            rt03_add(p, n, wall, authority[id], pool);
        }
    }
    // Only a private, pure accumulator is speculative. No shared writes.
    if (!indexed) {
        pool = 0.0f;
        for (uint id = 0u; id < sc.x; ++id)
            rt03_add(p, n, wall, authority[id], pool);
    }
    return min(pool, 0.6f) * float3(1.0f, 0.50f, 0.18f);
}

// Future emitters with RNG, counters, HW queries or other side effects:
// validate the COMPLETE merge before evaluation, then replay the same immutable
// streams, or run authority [0,sc.x) once. Never call rt03_add for those lights.
// Their evaluator keeps original sample ordinals, ray semantics and consumers.
inline bool rt03_preflight(float2 point, uint4 sc, uint hc, bool indexOK,
                           device const LocalSpan *heads, device const uint *refs,
                           thread LocalSpan &h) {
    if (!rt03_span(point, sc, hc, indexOK, heads, h)) return false;
    Walk w = {};
    for (uint k = 0u; k < h.count + sc.z; ++k) {
        uint id;
        if (!rt03_next(w, h, sc, refs, id)) return false;
    }
    return true;
}
