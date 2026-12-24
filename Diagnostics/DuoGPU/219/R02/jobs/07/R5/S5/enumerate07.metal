// 07 / S5 R5 independent research arm only. Requires residual07.metal.
// Only for 218's opaque, triangle-only city primitive AS. No alpha filters,
// reflection tie-breaking, custom intersections or instance indirection.
// Keep the query lifetime separate from any fallback traversal.
inline bool s5_try_enumerate(
    metal::float3 o, metal::float3 direction,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    thread float& result
) {
    using namespace metal::raytracing;
    ray r;
    r.origin = o;
    r.direction = direction;
    r.min_distance = 0.58f;
    r.max_distance = 1150.0f;
    intersection_params params;
    params.assume_geometry_type(geometry_type::triangle);
    // Expose every opaque triangle as a candidate. No implicit commitment,
    // shortening the interval, candidate budget or first-far-hit shortcut.
    params.force_opacity(forced_opacity::non_opaque);
    intersection_query<triangle_data> query;
    query.reset(r, nativeScene, params);
    const uint first = as_type<uint>(0.58f);
    const uint last = as_type<uint>(1150.0f);
    const uint plateau = as_type<uint>(0.84f * 1150.0f);
    uint closest = last;
    while (query.next()) {
        const float d = query.get_candidate_triangle_distance();
        const uint raw = as_type<uint>(d);
        // Positive FP32 distances sort in unsigned bit order. Reject malformed
        // candidates (including NaN/Inf and negative) before accepting a hit.
        if (raw < first || raw > last) return false;
        if (raw <= plateau) {
            result = d;
            return true;
        }
        // The first far candidate, an equal-distance pair and even a hit
        // exactly at the ray limit all leave the remaining candidates live.
        if (raw < closest) closest = raw;
    }
    result = as_type<float>(closest);
    return true;
}

// Explicit opt-in from an independent, coherent frame only. Never selected
// by the ordinary day/dusk flags or by a missing or ambiguous certificate.
inline float s5_enumerated_distance(
    metal::float3 o, metal::float3 direction, bool allowEnumeration,
    constant Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    constant _mslBufferSizes& _buffer_sizes
) {
    float d;
    if (allowEnumeration && s5_ray_ok(o, direction, g) &&
        s5_try_enumerate(o, direction, nativeScene, d)) return d;
    return city_query(o, direction, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes).d;
}
