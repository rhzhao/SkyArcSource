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
metal::float2 nativeAny(
    metal::float3 rayStart_1,
    metal::float3 rayVector_1,
    float rayBound_1,
    float rayBias_1,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_1;
    r.direction = rayVector_1;
    r.min_distance = rayBias_1;
    r.max_distance = metal::max(rayBound_1, rayBias_1 + 0.001f);
    intersector<triangle_data> tracer;
    tracer.accept_any_intersection(true);
    auto hit = tracer.intersect(r, nativeScene);
    if (hit.type == intersection_type::none) return metal::float2(rayBound_1, -1.0f);
    return metal::float2(hit.distance, float(hit.primitive_id));
}

metal::float2 nativeHit(
    metal::float3 rayStart_2,
    metal::float3 rayVector_2,
    float rayBound_2,
    float rayBias_2,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_2;
    r.direction = rayVector_2;
    r.min_distance = rayBias_2;
    r.max_distance = metal::max(rayBound_2, rayBias_2 + 0.001f);
    intersector<triangle_data> tracer;
    auto hit = tracer.intersect(r, nativeScene);
    if (hit.type == intersection_type::none) return metal::float2(rayBound_2, -1.0f);
    return metal::float2(hit.distance, float(hit.primitive_id));
}

__attribute__((noinline)) metal::float2 reflectedHit(
    metal::float3 rayStart_3,
    metal::float3 rayVector_3,
    float rayBound_3,
    float rayBias_3,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {    // A closest opaque hit may choose either face of a coplanar pair.
    // Keep hardware traversal, but order its triangle candidates by distance
    // then by the immutable index into this snapshot's surface table.
    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_3;
    r.direction = rayVector_3;
    r.min_distance = rayBias_3;
    r.max_distance = metal::max(rayBound_3, rayBias_3 + 0.001f);
    intersector<triangle_data> opaque;
    auto hit = opaque.intersect(r, nativeScene);
    if (hit.type == intersection_type::none) return metal::float2(rayBound_3, -1.0f);
    r.min_distance = metal::max(rayBias_3, hit.distance - 0.002f);
    r.max_distance = metal::min(r.max_distance, hit.distance + 0.002f);
    intersection_params params;
    params.assume_geometry_type(geometry_type::triangle);
    params.force_opacity(forced_opacity::non_opaque);
    intersection_query<triangle_data> query;
    query.reset(r, nativeScene, params);
    float closest = hit.distance;
    uint index = hit.primitive_id;
    // Committing a hit could prune equal-distance candidates.
    while (query.next()) {
        float distance = query.get_candidate_triangle_distance();
        uint candidate = query.get_candidate_primitive_id();
        if (distance < closest || (distance == closest && candidate < index)) {
            closest = distance;
            index = candidate;
        }
    }
    return metal::float2(closest, float(index));
}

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
