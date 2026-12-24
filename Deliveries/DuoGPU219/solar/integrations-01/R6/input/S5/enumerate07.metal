// 07/S5 R6. Isolated source only, after residual07.metal and city_query.
// Never included by the M2 transform. No supplied build defines this macro.
// This describes the actual bound primitive AS, not material display alpha.
// The producer must source the IDs and shape from the immutable frame lease.
struct S5QueryFacts07 {
    metal::uint2 bound;       // nonzero snapshot, epoch
    metal::uint2 geometry;    // actual city AS
    metal::uint2 surfaces;    // matching immutable primitive order
    uint primitives;
    uint surfaceCount;
    bool admittedForThisPass;
    bool singleOpaqueTriangleGeometry;
    bool unfilteredShadow;
    bool completeCandidateStream;
    bool sameDistanceAndEndpoints;
};

#if defined(S5_ISOLATED_CANDIDATES) && S5_ISOLATED_CANDIDATES == 1
// valid=false cancels this experiment for the lane. A real hit at tMax
// must remain distinguishable from a miss until the shadow distance sink.
struct S5Candidate07 {
    float distance;
    uint primitive;
    bool valid;
    bool hit;
};

// Keep the query out of the fallback traversal's scope. The primitive AS
// must have exactly one descriptor with opaque=true, triangle geometry,
// no instance indirection, no alpha test and no custom intersection.
__attribute__((noinline)) S5Candidate07 s5_try_enumerate(
    metal::float3 o, metal::float3 direction,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    thread const S5QueryFacts07& facts
) {
    const S5Candidate07 invalid = {1150.0f, 0xffffffffu, false, false};
    if (facts.bound.x == 0u || facts.bound.y == 0u ||
        metal::any(facts.bound != facts.geometry) ||
        metal::any(facts.bound != facts.surfaces) ||
        facts.primitives == 0u || facts.primitives > (1u << 24u) ||
        facts.surfaceCount != facts.primitives ||
        !facts.admittedForThisPass || !facts.singleOpaqueTriangleGeometry ||
        !facts.unfilteredShadow ||
        !facts.completeCandidateStream || !facts.sameDistanceAndEndpoints)
        return invalid;

    using namespace metal::raytracing;
    ray r;
    r.origin = o;
    r.direction = direction;
    r.min_distance = 0.58f;
    r.max_distance = 1150.0f;
    intersection_params params;
    params.assume_geometry_type(geometry_type::triangle);
    // Expose all intersections to next(). This override changes traversal
    // reporting only. It cannot establish that the original AS was opaque.
    params.force_opacity(forced_opacity::non_opaque);
    intersection_query<triangle_data> query;
    query.reset(r, nativeScene, params);

    const uint first = as_type<uint>(r.min_distance);
    const uint last = as_type<uint>(r.max_distance);
    const uint plateau = as_type<uint>(0.84f * 1150.0f);
    uint best = last;
    uint owner = 0xffffffffu;
    while (query.next()) {
        const uint id = query.get_candidate_primitive_id();
        const float d = query.get_candidate_triangle_distance();
        const uint t = as_type<uint>(d);
        // Positive finite FP32 endpoints give an exact integer range check.
        // Bad candidates invalidate the entire reduction, including any
        // previous far hit. Never drop the record and continue as a miss.
        if (id >= facts.primitives || t < first || t > last) return invalid;
        if (t <= plateau) return S5Candidate07{d, id, true, true};

        // No commit, candidate limit, shortened ray or far early success.
        // A first hit at the upper endpoint is a hit. Equal far distances
        // need no ID tie break for a shadow, but traversal still continues.
        if (owner == 0xffffffffu || t < best) {
            owner = id;
            best = t;
        }
    }
    return S5Candidate07{as_type<float>(best), owner, true, owner != 0xffffffffu};
}
#endif

inline float s5_enumerated_distance(
    metal::float3 o, metal::float3 direction, float viewDistance,
    thread const S5QueryFacts07& facts, constant Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    constant _mslBufferSizes& _buffer_sizes
) {
#if defined(S5_ISOLATED_CANDIDATES) && S5_ISOLATED_CANDIDATES == 1
    if (as_type<uint>(viewDistance) <= as_type<uint>(3250.0f) && s5_ray_ok(o, direction, g)) {
        const S5Candidate07 result = s5_try_enumerate(o, direction, nativeScene, facts);
        if (result.valid) {
            if (result.hit) return result.distance;
            return 1150.0f;
        }
    }
#endif
    return city_query(o, direction, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes).d;
}
