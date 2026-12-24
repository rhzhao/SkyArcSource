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
    metal::uint4 audit;
    metal::float2 winner = reflectedHit(r.originBound.xyz, r.directionBias.xyz,
        r.originBound.w, r.directionBias.w, nativeScene, surfaceColors, sizes.size15, audit);
    uint id = winner.y < 0.0f ? 0xffffffffu : uint(winner.y);
    uint mat = id == 0xffffffffu ? 0u : as_type<uint>(surfaceColors[id].w);
    results[lane].audit = audit;
    results[lane].answer = metal::uint4(id, as_type<uint>(winner.x), mat, lane);
}
