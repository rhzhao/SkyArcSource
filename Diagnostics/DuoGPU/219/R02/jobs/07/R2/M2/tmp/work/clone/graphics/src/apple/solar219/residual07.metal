// 07 / S5 R2. Insert after the unmodified 218 city_query.
// No table binding, ticket generation or light-factor arithmetic here.
inline bool s5_ray_ok(metal::float3 o, metal::float3 ray, constant Globals& g) {
    // Compare raw bits before floating-point tests under fast math.
    // Strictly positive, finite sun power and strictly > .5 finite optics.
    // At .5 or on bad input defer to the original shader, including RT off.
    const uint optics = as_type<uint>(g.optics.x);
    const metal::float4 sun = g.sun;
    const uint power = as_type<uint>(sun.w);
    if (optics <= 0x3f000000u || optics >= 0x7f800000u ||
        power < 0x00800000u || power >= 0x7f800000u) return false;
    const metal::uint3 magnitude = metal::uint3(0x7fffffffu);
    if (metal::any((as_type<metal::uint3>(o) & magnitude) >= metal::uint3(0x47000000u)))
        return false;
    const metal::uint3 bits = as_type<metal::uint3>(ray);
    if (metal::any(bits != as_type<metal::uint3>(sun.xyz)) ||
        metal::any((bits & magnitude) >= metal::uint3(0x40000000u)) ||
        bits.y < 0x00800000u || bits.y >= 0x40000000u) return false;
    return metal::abs(metal::dot(ray, ray) - 1.0f) <= 4.0e-6f;
}

// Only for a COMPLETE lower bound across ALL possible opaque casters.
// A single covering face, an anti-bound or absence of a page is insufficient.
inline bool s5_no_near(float allMin, float allMax, float z) {
    const metal::uint3 mag = as_type<metal::uint3>(metal::float3(allMin, allMax, z))
                           & metal::uint3(0x7fffffffu);
    if (metal::any(mag >= metal::uint3(0x47800000u))) return false;
    return allMin <= allMax && allMin > z + 966.15f;
}

// Caller must pass *this ray's* sun219_residual outputs, unmodified.
// Only S4 can establish a complete coarse entry and an ambiguous, valid
// fine sample (page stamp, owner, bit and pair). Its other exits leave ci
// at UINT_MAX. No read of the optional column until its extent is proven.
inline bool s5_checked_floor(
    device const uint* dir, metal::uint4 frame, int cert, uint ci, float hi, float z
) {
    if (cert != 0 || ci == 0xffffffffu || frame.x == 0u || frame.y == 0u ||
        frame.z < 32u) return false;
    const uint base = dir[26];
    if (base == 0u || dir[16] != frame.x || dir[17] != frame.y ||
        dir[20] != 0x07219001u || dir[22] != 132u ||
        (dir[23] & ~1u) != 2u || dir[21] > frame.w / 132u) return false;

    const uint cw = dir[18], ch = dir[19];
    if (cw == 0u || ch == 0u || cw > 2048u || ch > 2048u) return false;
    const uint count = cw * ch;  // <= 2^22. Even both columns fit in uint.
    if (ci >= count || base != 32u + 4u * count || dir[24] != base) return false;
    const uint aux = dir[27], mode = dir[29];
    if (dir[30] != 0u || mode > 2u || (aux == 0u) != (mode == 0u) ||
        (aux != 0u && aux != base + count)) return false;
    const uint end = base + count + (aux == 0u ? 0u : 4u * count);
    if (end > frame.z || dir[28] != end) return false;

    device const uint* entry = dir + 32u + 4u * ci;
    const uint seal = entry[3];
    const uint upper = entry[0];
    if ((seal & 3u) < 2u || (seal >> 2u) == 0u ||
        entry[2] == 0u || entry[2] > dir[21] ||
        (upper & 0x7fffffffu) >= 0x47800000u) return false;
    const uint word = dir[base + ci];
    if (word == 0u) return false;
    const float floorZ = as_type<float>(word ^ 0xff800000u); // P1 NEAR_XOR
    return s5_no_near(floorZ, hi, z) && hi <= as_type<float>(upper);
}

// noNear defaults to false in the caller and may only be raised for the
// current ray after S4 and the same-ticket floor have succeeded.
inline float s5_distance(
    metal::float3 o, metal::float3 ray, bool noNear,
    constant Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    constant _mslBufferSizes& _buffer_sizes
) {
    if (noNear && s5_ray_ok(o, ray, g)) {
        // Keep the ENTIRE original interval. nativeHit also supplies 1150 on miss.
        return nativeHit(o, ray, 1150.0, 0.58, nativeScene).x;
    }
    return city_query(o, ray, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes).d;
}
