// 07/S5 R3. Insert after city_query. No additional resources or tickets.
// M2 independently gates ALL table queries, even when S5 is absent.
inline bool s5_ray_ok(metal::float3 o, metal::float3 ray, constant Globals& g) {
    const uint optics = as_type<uint>(g.optics.x);
    const metal::float4 sun = g.sun;
    const uint power = as_type<uint>(sun.w);
    if (optics <= 0x3f000000u || optics >= 0x7f800000u ||
        power < 0x00800000u || power >= 0x7f800000u) return false;
    const metal::uint3 mask(0x7fffffffu);
    const metal::uint3 bits = as_type<metal::uint3>(ray);
    if (bits.y < 0x00800000u || bits.y >= 0x40000000u ||
        metal::any((bits & mask) >= metal::uint3(0x40000000u)) ||
        metal::any(bits != as_type<metal::uint3>(sun.xyz)) ||
        metal::any((as_type<metal::uint3>(o) & mask) >= metal::uint3(0x47000000u)))
        return false;
    return metal::abs(metal::dot(ray, ray) - 1.0f) <= 4.0e-6f;
}

inline bool s5_depth07(uint bits) {
    return (bits & 0x7fffffffu) < 0x47800000u;
}

// Only sun219_residual may supply ci, hi and z. S4 exports them together
// for this lane's ambiguous complete coarse-only cell or validated fine
// sample. Partial, stale, failed, skipped and unknown cells keep UINT_MAX.
inline bool s5_checked_floor(
    device const uint* dir, metal::uint4 frame, int cert, uint ci, float hi, float z
) {
    if (cert != 0 || ci == 0xffffffffu || frame.x == 0u || frame.y == 0u ||
        frame.z < 32u || frame.w < 4u || !s5_depth07(as_type<uint>(hi)) ||
        !s5_depth07(as_type<uint>(z))) return false;

    // Logical capacity is independent of padding in the real POOL binding.
    // In particular a zero-capacity pool with a four-word binding is legal.
    const uint base = dir[26], cap = dir[21];
    if (base == 0u || dir[16] != frame.x || dir[17] != frame.y ||
        dir[20] != 0x07219001u || dir[22] != 132u ||
        (dir[23] & ~1u) != 2u || cap > frame.w / 132u) return false;
    const uint cw = dir[18], ch = dir[19];
    if (cw == 0u || ch == 0u || cw > 2048u || ch > 2048u) return false;
    const uint count = cw * ch;
    if (ci >= count || base != 32u + 4u * count || dir[24] != base) return false;

    // Validate all offsets before reading even one NEAR word. Never read
    // a SUPER/AUX value to establish a lower bound. 2048^2 cells max.
    const uint aux = dir[27], mode = dir[29], superBase = dir[30];
    const uint ry = dir[1];
    if (ry < 0x00800000u || ry >= 0x40000000u ||
        (mode == 2u && (dir[23] & 1u) == 0u) ||
        (aux == 0u) != (mode == 0u) ||
        (aux != 0u && (aux != base + count ||
                       mode != (ry > 0x3f000000u ? 1u : 2u)))) return false;
    const uint afterAux = base + count + (aux == 0u ? 0u : 4u * count);
    if (superBase != 0u && superBase != afterAux) return false;
    const uint tiles = ((cw + 3u) >> 2u) * ((ch + 3u) >> 2u);
    const uint end = afterAux + (superBase == 0u ? 0u : 4u * tiles);
    if (end > frame.z || dir[28] != end) return false;

    device const uint* entry = dir + 32u + 4u * ci;
    const uint page = entry[2], seal = entry[3];
    const uint state = seal & 3u, code = seal >> 2u;
    const uint h = entry[0], l = entry[1];
    if (state < 2u || !s5_depth07(h) || page > cap ||
        (page == 0u) != (code == 0u)) return false;
    if (page == 0u && h != as_type<uint>(hi)) return false;
    if (state == 2u) {
        // Tagged upper-only metadata. Partial (+inf,-inf) already failed h.
        if (l != 0xff800000u) return false;
    } else if ((dir[23] & 1u) == 0u || !s5_depth07(l) ||
               as_type<float>(l) > as_type<float>(h)) return false;

    // Complete ALL-caster minimum, never one face's coverage bound. S3
    // clears this word on page exhaustion, invalidation and incomplete input.
    const uint word = dir[base + ci];
    const uint bits = word ^ 0xff800000u;
    if (word == 0u || !s5_depth07(bits)) return false;
    const float allMin = as_type<float>(bits);
    if (state == 3u && allMin > as_type<float>(l)) return false;
    return allMin <= hi && hi <= as_type<float>(h) && allMin > z + 966.15f;
}

// Only the compact C02 verdict crosses the lookup/RT boundary. All other
// arguments are the original shadow query inputs, with the origin lifted once.
inline float s5_distance(
    metal::float3 o, metal::float3 ray, int cert,
    constant Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    constant _mslBufferSizes& _buffer_sizes
) {
    if (cert == 3 && s5_ray_ok(o, ray, g)) {
        const float d = nativeHit(o, ray, 1150.0, 0.58, nativeScene).x;
        const uint raw = as_type<uint>(d);
        if (raw >= as_type<uint>(0.58f) && raw <= as_type<uint>(1150.0f))
            return d;
    }
    return city_query(o, ray, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes).d;
}
