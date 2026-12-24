// R6 opt-in entry points for P1 COL_ROWS. The control comes from the
// bound lease, never from DIR itself. S4's legacy unversioned calls are
// deliberately inert in this variant, including the old S5 recheck path.
inline int sun219_checked_abi(device const uint* dir, device const uint* pool,
                              metal::float3 o, metal::float3 ray, metal::uint4 frame,
                              uint version) {
    uint unused = 0u;
    return s4_lookup07(dir, pool, o, ray, frame, unused, version);
}

inline int sun219_residual_min_abi(device const uint* dir, device const uint* pool,
                                   metal::float3 o, metal::float3 ray, metal::uint4 frame,
                                   uint version, thread S07NearMin& outMin) {
    outMin = S07NearMin{};
    return s4_lookup07(dir, pool, o, ray, frame, outMin, version);
}
