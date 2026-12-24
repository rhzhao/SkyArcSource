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
    // QUERY
    uint id = winner.y < 0.0f ? none : uint(winner.y);
    if (id != none && id >= sizes.x) return;
    uint mat = id == none ? 0u : as_type<uint>(surfaceColors[id].w);
    results[lane].audit = audit;
    results[lane].answer = metal::uint4(id, as_type<uint>(winner.x), mat, lane);
}
