// RT04 | standalone MSL design fragment. Requires host validation of the
// complete descriptor/map/AS tuple. SDK overloads and ABI still to be checked.
#include <metal_stdlib>
#include <metal_raytracing>
namespace rt04 {
using namespace metal;
using namespace metal::raytracing;

// Host proves slot < instanceCount, local < row[1], mode in {0,1},
// checked word spans and final id < count <= 2^24. One geometry per BLAS.
inline uint original(device const uint *map, uint slot, uint local) {
    const uint row = slot * 4u;
    const uint pos = map[row] + local;
    if (map[row + 2u] == 0u) return pos;
    return map[pos];
}

inline ray make_ray(float3 start, float3 direction, float bound, float bias) {
    ray r;
    r.origin = start;
    r.direction = direction;
    r.min_distance = bias;
    r.max_distance = max(bound, bias + 0.001f);
    return r;
}

// Instantiate with true for nativeAny and false for nativeHit.
template<bool Any>
inline float2 trace(float3 start, float3 direction, float bound, float bias,
                    instance_acceleration_structure scene, device const uint *map) {
    ray r = make_ray(start, direction, bound, bias);
    intersector<triangle_data, instancing> tracer;
    if (Any) tracer.accept_any_intersection(true);
    auto h = tracer.intersect(r, scene, 0xffu);
    if (h.type == intersection_type::none) return float2(bound, -1.0f);
    return float2(h.distance, float(original(map, h.instance_id, h.primitive_id)));
}

__attribute__((noinline)) float2 reflected(float3 start, float3 direction,
        float bound, float bias, instance_acceleration_structure scene,
        device const uint *map) {
    ray r = make_ray(start, direction, bound, bias);
    intersector<triangle_data, instancing> opaque;
    auto h = opaque.intersect(r, scene, 0xffu);
    if (h.type == intersection_type::none) return float2(bound, -1.0f);
    float closest = h.distance;
    uint index = original(map, h.instance_id, h.primitive_id);
    r.min_distance = max(bias, h.distance - 0.002f);
    r.max_distance = min(r.max_distance, h.distance + 0.002f);
    intersection_params params;
    params.assume_geometry_type(geometry_type::triangle);
    params.force_opacity(forced_opacity::non_opaque);
    intersection_query<triangle_data, instancing> q;
    q.reset(r, scene, 0xffu, params);
    while (q.next()) {
        float d = q.get_candidate_triangle_distance();
        uint g = original(map, q.get_candidate_instance_id(), q.get_candidate_primitive_id());
        if (d < closest || (d == closest && g < index)) {
            closest = d;
            index = g;
        }
        // Never commit. A later equal-distance face may have a smaller global id.
    }
    return float2(closest, float(index));
}

// Equivalent caller contract for reefHit once both arms have a guarded lookup.
// Keep the original nativeHit closest query. No new ordering of reef ties.
inline bool reef_tint(float2 h, device const float4 *colors, thread float3 &rgb) {
    if (h.y < 0.0f) return false;
    float4 value = colors[uint(h.y)];
    if (value.w < 0.0f) { rgb = value.xyz; return true; }
    return false;
}
}
