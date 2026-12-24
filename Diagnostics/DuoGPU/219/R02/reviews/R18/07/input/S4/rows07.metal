// R7. M2 and S5 always pass the approved control version. Both
// entry points use the same s4_binding07 gate for both layouts.
// The unversioned compatibility functions only accept the base ABI.
inline int sun219_checked_abi(device const uint* dir, device const uint* pool,
                              metal::float3 o, metal::float3 ray, metal::uint4 frame,
                              uint version) {
    uint unused = 0u;
    return s4_public07(s4_lookup07(dir, pool, o, ray, frame, unused, version));
}

inline int sun219_residual_min_abi(device const uint* dir, device const uint* pool,
                                   metal::float3 o, metal::float3 ray, metal::uint4 frame,
                                   uint version, thread S07NearMin& outMin) {
    outMin = S07NearMin{};
    const int result = s4_lookup07(dir, pool, o, ray, frame, outMin, version);
    return s4_finish_min07(result, frame.z, outMin);
}
