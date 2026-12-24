// 07/S5 R10. Insert after city_query and S4. The reference and fallback
// both execute the original opaque any-hit, then closest-hit if needed.
// No certificate, table contents or unverified query API enter this call.
inline float s5_full_query07(
    metal::float3 o, metal::float3 ray, constant Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    constant _mslBufferSizes& _buffer_sizes
) {
    return city_query(o, ray, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes).d;
}

// S5_NEAR_BEGIN
// M2 independently gates ALL table queries, even when S5 is absent.
inline bool s5_ray_ok(metal::float3 o, metal::float3 ray, constant Globals& g) {
    const uint optics = as_type<uint>(g.optics.x);
    const metal::float4 sun = g.sun;
    const uint power = as_type<uint>(sun.w);
    if (optics <= 0x3f000000u || optics >= 0x7f800000u ||
        power < 0x00800000u || power >= 0x7f800000u) return false;
    const metal::uint3 mask(0x7fffffffu);
    const metal::uint3 bits = as_type<metal::uint3>(ray);
    const metal::uint3 mag = bits & mask;
    // Mirror the C02 low-sun admission and reject disagreement between
    // the direction profile and the original blocks field selection.
    if (bits.y < as_type<uint>(0.0523f) || bits.y >= 0x40000000u ||
        ((bits.y > 0x3f000000u) != (power > 0x3f000000u)) ||
        (mag.x != 0u && mag.x < 0x00800000u) ||
        (mag.z != 0u && mag.z < 0x00800000u) ||
        metal::any(mag >= metal::uint3(0x40000000u)) ||
        metal::any(bits != as_type<metal::uint3>(sun.xyz)) ||
        metal::any((as_type<metal::uint3>(o) & mask) >= metal::uint3(0x47000000u)))
        return false;
    return metal::abs(metal::dot(ray, ray) - 1.0f) <= 4.0e-6f;
}

inline bool s5_depth07(uint bits) {
    return (bits & 0x7fffffffu) < 0x47800000u;
}

// Lazy assembly isolates this single word load. No POOL, page, frame,
// origin, direction or S4 record is needed beyond this boundary.
inline int s5_min_at07(device const uint* value, float cut, float ceiling) {
    const uint word = *value;
    const uint bits = word ^ 0xff800000u;
    if (word == 0u || !s5_depth07(bits)) return 0;
    const float allMin = as_type<float>(bits);
    return allMin > cut && allMin <= ceiling ? 3 : 0;
}

// S4 validates the actual control version against DIR and the bound pair.
// Only this invocation may consume its three-word result. An address of
// zero means no proof, including incomplete cells and missing allocations.
inline int s5_lookup_min07(device const uint* dir, device const uint* pool,
                           metal::float3 o, metal::float3 ray, metal::uint4 frame,
                           uint version/*S5_GAIN*/) {
    if (version != 0x07219001u && version != 0x07219002u) return -1;
    if (frame.x == 0u || frame.y == 0u || frame.z < 32u || frame.w < 4u) return -1;
    S07NearMin evidence = {};
    const int c = sun219_residual_min_abi(dir, pool, o, ray, frame, version, evidence);
    if (c == 1 || c == 2) return c;
    if (c != 0) return -1;
    if (evidence.address < 36u || evidence.address >= frame.z) return 0;
    // S5_LAZY if (!sameField) return 0;
    if (!s5_depth07(as_type<uint>(evidence.ceiling)) ||
        !s5_depth07(as_type<uint>(evidence.z))) return 0;

    const float cut = evidence.z + 966.15f;
    // For ceiling <= cut there is no value in (cut, ceiling]. This can
    // only reject an optimization, never prove a miss or a near blocker.
    // S5_PRUNE if (evidence.ceiling <= cut) return 0;
    return s5_min_at07(dir + evidence.address, cut, evidence.ceiling);
}

// Only for verdict 3 and an admitted ray. No bound or page is an RT
// argument. Keep the ID local and report a contradiction as negative.
inline float s5_far_checked07(
    metal::float3 o, metal::float3 ray,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {
    const metal::float2 hit = nativeHit(o, ray, 1150.0, 0.58, nativeScene);
    const uint raw = as_type<uint>(hit.x);
    const uint id = as_type<uint>(hit.y);
    // Preserve the miss pair and distinguish it from a hit at tMax.
    // The 218 primitive AS is capped at 2^24 entries (exact float IDs).
    if (id == as_type<uint>(-1.0f)) {
        if (raw == as_type<uint>(1150.0f)) return hit.x;
    } else if (id < as_type<uint>(16777216.0f) &&
               raw > as_type<uint>(0.84f * 1150.0f) && raw <= as_type<uint>(1150.0f)) {
        if (as_type<uint>(float(uint(hit.y))) == id) return hit.x;
    }
    return -1.0f;
}

// S5_WIDE_BEGIN
inline float s5_closest07(
    metal::float3 o, metal::float3 ray, constant Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    constant _mslBufferSizes& _buffer_sizes
) {
    if (s5_ray_ok(o, ray, g)) {
        const float d = s5_far_checked07(o, ray, nativeScene);
        if (d >= 0.0f) return d;
    }
    return s5_full_query07(o, ray, g, nativeScene, surfaceColors, _buffer_sizes);
}

// S5_DISPATCH_BEGIN
// Unscoped comparison only. Both variants share the two RT implementations.
inline float s5_distance(
    metal::float3 o, metal::float3 ray, int cert,
    constant Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    constant _mslBufferSizes& _buffer_sizes
) {
    if (cert == 3)
        return s5_closest07(o, ray, g, nativeScene, surfaceColors, _buffer_sizes);
    return s5_full_query07(o, ray, g, nativeScene, surfaceColors, _buffer_sizes);
}
