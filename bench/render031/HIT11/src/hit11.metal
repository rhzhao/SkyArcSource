#include <metal_raytracing>
#include <metal_stdlib>
// HIT11 (Metal217) · test-only hardware probe for the offscreen DYN rebuild.
// Not part of any production library. The three query functions between the
// markers are inserted byte-for-byte from proof/AA/clear_dusk.metal by
// K/HIT11/patch.py (sha256 checked there). The probe reads only the city
// acceleration structure that Trace::bind_for binds at fragment buffer(2);
// its own inputs use otherwise unused slots 10 and 11 of this probe pipeline.
using metal::uint;

// ---- AA queries begin ----
//@@AA_QUERIES@@
// ---- AA queries end ----

struct Hit11Ray {
    metal::float4 o; // xyz origin, w min_distance (bias)
    metal::float4 d; // xyz direction, w max_distance (bound)
};
struct Hit11Out {
    metal::uint4 a [[color(0)]];
    metal::uint4 b [[color(1)]];
};

vertex metal::float4 hit11_vs(uint vid [[vertex_id]]) {
    metal::float2 p = metal::float2(float((vid << 1u) & 2u), float(vid & 2u));
    return metal::float4(p * 2.0f - 1.0f, 0.0f, 1.0f);
}

static uint hit11_id(float primitive) {
    return primitive < 0.0f ? 0xffffffffu : uint(primitive);
}

fragment Hit11Out hit11_fs(
    metal::float4 pos [[position]],
    metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]],
    device const Hit11Ray* rays [[buffer(10)]],
    device const uint* meta [[buffer(11)]]
) {
    uint x = uint(pos.x);
    uint i = uint(pos.y) * meta[1] + x;
    Hit11Out out;
    out.a = metal::uint4(0xffffffffu);
    out.b = metal::uint4(0xffffffffu);
    if (x >= meta[1] || i >= meta[0]) {
        return out;
    }
    Hit11Ray r = rays[i];
    // Same argument order as AA city_query: (start, vector, bound, bias).
    metal::float2 any = nativeAny(r.o.xyz, r.d.xyz, r.d.w, r.o.w, nativeScene);
    metal::float2 hit = nativeHit(r.o.xyz, r.d.xyz, r.d.w, r.o.w, nativeScene);
    metal::float2 refl = reflectedHit(r.o.xyz, r.d.xyz, r.d.w, r.o.w, nativeScene);
    out.a = metal::uint4(metal::as_type<uint>(any.x), hit11_id(any.y),
                         metal::as_type<uint>(hit.x), hit11_id(hit.y));
    out.b = metal::uint4(metal::as_type<uint>(refl.x), hit11_id(refl.y), i, 0x31314948u);
    return out;
}
