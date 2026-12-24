#include <metal_raytracing>
#include <metal_stdlib>
using metal::uint;
typedef metal::float4 type_15[1];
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

// Separate diagnostic program only. Never append this kernel to the five
// render libraries. Dispatch exactly one thread per input, using the same
// immutable Trace as the recorded rays. No cross-snapshot queue or reuse.
struct GB219Sizes { uint size12; uint size15; uint size18; uint count; };
struct GB219Ray {
    metal::float4 originBound; // world origin xyz, original limit
    metal::float4 directionBias; // exact direction xyz, 0.11 for city_query
};
struct GB219Result {
    metal::uint4 audit; // first ID, first t bits, lowest foreign ID, flags
    metal::uint4 answer; // A winner ID, t bits, material.w bits, row index
};
kernel void gb219Replay(
    device GB219Ray const* rays [[buffer(0)]],
    device GB219Result* results [[buffer(1)]],
    metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]],
    device type_15 const& surfaceColors [[buffer(3)]],
    constant GB219Sizes& sizes [[buffer(20)]],
    uint lane [[thread_position_in_grid]]
) {
    if (lane >= sizes.count) return;
    GB219Ray r = rays[lane];
    metal::uint4 audit = metal::uint4(0u);
    metal::float2 winner = reflectedHit(r.originBound.xyz, r.directionBias.xyz,
        r.originBound.w, r.directionBias.w, nativeScene);
    uint id = winner.y < 0.0f ? 0xffffffffu : uint(winner.y);
    uint mat = id == 0xffffffffu ? 0u : as_type<uint>(surfaceColors[id].w);
    results[lane].audit = audit;
    results[lane].answer = metal::uint4(id, as_type<uint>(winner.x), mat, lane);
}
