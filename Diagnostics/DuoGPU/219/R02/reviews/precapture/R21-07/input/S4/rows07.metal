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

// JM-R6-01. One lookup on this invocation's immutable DIR/POOL. The tag
// replaces the separate result and address at the S5 boundary. 3 means
// invalid here, never permission for far-only RT. S5 alone may load NEAR.
struct S07Hit07 { uint tagAddr; float ceiling, z; };

inline S07Hit07 sun219_residual_tag_abi(device const uint* dir, device const uint* pool,
                                        metal::float3 o, metal::float3 ray,
                                        metal::uint4 frame, uint version) {
    S07NearMin proof = {};
    const int result = s4_lookup07(dir, pool, o, ray, frame, proof, version);
    const int c = s4_finish_min07(result, frame.z, proof);
    if (c != 0) return S07Hit07{c == 1 || c == 2 ? uint(c) : 3u, 0.0f, 0.0f};
    return S07Hit07{proof.address, proof.ceiling, proof.z};
}
