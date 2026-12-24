// 07/S5 R16. The fallback is the one original city_query in town_sun.
// A helper may decline a certificate, never rerun the lookup or fallback.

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
        metal::any(mag.xz >= metal::uint2(0x40000000u)) ||
        metal::any(bits != as_type<metal::uint3>(sun.xyz)) ||
        metal::any((as_type<metal::uint3>(o) & mask) >= metal::uint3(0x47000000u)))
        return false;
    return metal::abs(metal::dot(ray, ray) - 1.0f) <= 4.0e-6f;
}

inline bool s5_depth07(uint bits) {
    const uint mag = bits & 0x7fffffffu;
    // Neither a flushed allMin nor a flushed ceiling can prove separation.
    return mag == 0u || (mag >= 0x00800000u && mag < 0x47800000u);
}

// Lazy assembly isolates this single word load. No POOL, page, frame,
// origin, direction or S4 record is needed beyond this boundary.
inline int s5_min_at07(device const uint* value, float cut, float ceiling) {
    const uint word = *value;
    const uint bits = word ^ 0xff800000u;
    // A missing word (0) decodes to 0xff800000 (-inf), rejected here too.
    if (!s5_depth07(bits)) return 0;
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
    uint address;
    float ceiling, cut;
    {
        S07NearMin evidence = {};
        const int c = sun219_residual_min_abi(dir, pool, o, ray, frame, version, evidence);
        if (c != 0) return (c == 1 || c == 2) ? c : -1;
        address = evidence.address;
        if (address < 36u || address >= frame.z) return 0;
        // S5_LAZY if (!sameField) return 0;
        ceiling = evidence.ceiling;
        const float z = evidence.z;
        if (!s5_depth07(as_type<uint>(ceiling)) ||
            !s5_depth07(as_type<uint>(z))) return 0;
        cut = z + 966.15f;
        // An empty interval rejects this optimization, never the ray.
        // S5_PRUNE if (ceiling <= cut) return 0;
    }
    return s5_min_at07(dir + address, cut, ceiling);
}

// Both frozen AS builders cap the triangle count at 2^24. The hardware
// produces +0 or an exact positive integer in [1, 2^24). Inspect bits
// before any conversion so malformed float IDs never reach a uint cast.
inline bool s5_exact_id07(uint bits) {
    if (bits == 0u) return true;
    if (bits < 0x3f800000u || bits >= 0x4b800000u) return false;
    const uint exponent = (bits >> 23u) - 127u; // 0..23
    return (bits & (0x007fffffu >> exponent)) == 0u;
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
    if (id == as_type<uint>(-1.0f)) {
        if (raw == as_type<uint>(1150.0f)) return hit.x;
    } else if (raw > as_type<uint>(0.84f * 1150.0f) &&
               raw <= as_type<uint>(1150.0f) && s5_exact_id07(id)) {
        return hit.x;
    }
    return -1.0f;
}

// S5_DISPATCH_BEGIN
// Unscoped comparison only. A negative result requests the original call.
inline float s5_distance(
    metal::float3 o, metal::float3 ray, int cert,
    constant Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {
    if (cert != 3 || !s5_ray_ok(o, ray, g)) return -1.0f;
    return s5_far_checked07(o, ray, nativeScene);
}
