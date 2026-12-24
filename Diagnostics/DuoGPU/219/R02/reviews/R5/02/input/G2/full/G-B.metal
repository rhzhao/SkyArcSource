#include <metal_raytracing>
#include <metal_stdlib>
using metal::uint;
// G-B: proposal only. The diagnostic never commits hits or replaces the
// original +/- 0.002 query. No hardware precision contract is assumed.
inline uint gb219Proposal(device metal::uint4 const* table, metal::uint4 sizes,
                          uint id, float distance, metal::float2 uv,
                          metal::float3 origin, metal::float3 direction,
                          float lo, float hi) {
    if (id >= sizes.x) return 32u;
    if (sizes.y == 0u) return 0u;
    uint rows = (sizes.x + 63u) / 64u;
    if (sizes.y != 16u * (rows + 2u)) return 32u;
    metal::uint4 h = table[rows];
    metal::uint4 g = table[rows + 1u];
    if (h.x != 0x47423232u || h.w != ~0x47423232u || h.y != sizes.x ||
        h.z != rows || g.x != sizes.z || g.y != ~sizes.z || g.z != 0u || g.w != 0u)
        return 32u;
    if (!(distance >= 0.0f && distance <= 8192.0f &&
          lo <= distance && distance <= hi &&
          distance - lo <= 0.00390625f && hi - distance <= 0.00390625f &&
          metal::all(metal::abs(origin) <= metal::float3(65536.0f)) &&
          metal::all(metal::abs(direction) <= metal::float3(2.0f)))) return 4u;
    metal::uint4 mask = table[id >> 6u];
    uint code = (mask[(id >> 4u) & 3u] >> (2u * (id & 15u))) & 3u;
    if (code == 3u) return 32u;
    if (code == 1u) return 5u;
    if (code == 2u && uv.x >= 0.125f && uv.y >= 0.125f &&
        uv.x + uv.y <= 0.875f) return 6u;
    return 4u;
}

__attribute__((noinline)) metal::float2 gb219ReflectedHit(
    metal::float3 rayStart_3,
    metal::float3 rayVector_3,
    float rayBound_3,
    float rayBias_3,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device metal::uint4 const* gbMask, metal::uint4 gbSizes, thread metal::uint4& gbAudit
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
    gbAudit = metal::uint4(0xffffffffu, 0u, 0xffffffffu, 0u);
    auto hit = opaque.intersect(r, nativeScene);
    if (hit.type == intersection_type::none) return metal::float2(rayBound_3, -1.0f);
    r.min_distance = metal::max(rayBias_3, hit.distance - 0.002f);
    r.max_distance = metal::min(r.max_distance, hit.distance + 0.002f);
    gbAudit.x = hit.primitive_id;
    gbAudit.y = as_type<uint>(hit.distance);
    gbAudit.w = gb219Proposal(gbMask, gbSizes, hit.primitive_id, hit.distance,
                               hit.triangle_barycentric_coord, r.origin, r.direction,
                               r.min_distance, r.max_distance);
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
        if (candidate != hit.primitive_id) gbAudit.z = metal::min(gbAudit.z, candidate);
        if (distance < closest || (distance == closest && candidate < index)) {
            closest = distance;
            index = candidate;
        }
    }
    if (index != gbAudit.x) gbAudit.w |= 8u;
    if (as_type<uint>(closest) != gbAudit.y) gbAudit.w |= 16u;
    return metal::float2(closest, float(index));
}

// Independent diagnostic only. Slots 2 and 3 belong to ONE retained Trace.
// Sizes = {actual primitive count, surface bytes, generation, ray count}.
struct GB219Ray {
    metal::float4 originBound;
    metal::float4 directionBias;
    metal::uint4 stamp; // recording Trace generation, frame token, row, reserved
};
struct GB219Result {
    metal::uint4 audit;
    metal::uint4 answer;
    metal::uint4 stamp;
};
kernel void gb219Replay(
    device GB219Ray const* rays [[buffer(0)]],
    device GB219Result* results [[buffer(1)]],
    metal::raytracing::primitive_acceleration_structure nativeScene [[buffer(2)]],
    device metal::float4 const* surfaceColors [[buffer(3)]],
    device metal::uint4 const* mask [[buffer(4)]],
    constant metal::uint2& proof [[buffer(5)]], // mask bytes (zero if absent), expected frame
    constant metal::uint4& sizes [[buffer(20)]],
    uint lane [[thread_position_in_grid]]
) {
    if (lane >= sizes.w) return;
    GB219Ray r = rays[lane];
    const uint none = 0xffffffffu;
    results[lane].stamp = metal::uint4(sizes.z, r.stamp.x, r.stamp.y, sizes.x);
    results[lane].audit = metal::uint4(none, 0u, none, 32u);
    results[lane].answer = metal::uint4(none, 0u, 0u, lane);
    if (sizes.z == 0u || r.stamp.x != sizes.z || r.stamp.y == 0u || r.stamp.y != proof.y ||
        r.stamp.z != lane || r.stamp.w != 0u || sizes.x == 0u ||
        sizes.x > 16777216u || sizes.y != 16u * sizes.x) return;
    metal::uint4 audit = metal::uint4(0u);
    metal::float2 winner = gb219ReflectedHit(r.originBound.xyz, r.directionBias.xyz, r.originBound.w, r.directionBias.w, nativeScene, mask, metal::uint4(sizes.x, proof.x, sizes.z, sizes.w), audit);
    uint id = winner.y < 0.0f ? none : uint(winner.y);
    if (id != none && id >= sizes.x) return;
    uint mat = id == none ? 0u : as_type<uint>(surfaceColors[id].w);
    results[lane].audit = audit;
    results[lane].answer = metal::uint4(id, as_type<uint>(winner.x), mat, lane);
}
