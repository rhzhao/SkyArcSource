// 07 S5, Build 218. Insert after city_query and before town_sun.
// allMin bounds EVERY potential caster from below over the padded cell.
// The lower bound for ONE full-cover face (range.y) cannot be used here.
// Only the lookup owning the validated light, AS and page key may call this.
inline bool s5_no_near(float allMin, float allMax, float z) {
    // Reject NaN, infinity and out-of-domain sentinels even with fast math.
    // Within |coordinate| <= 32768 and |sun| ~ 1, |projection| < 65536.
    const metal::uint3 mag = as_type<metal::uint3>(
        metal::float3(allMin, allMax, z)) & metal::uint3(0x7fffffffu);
    if (metal::any(mag >= metal::uint3(0x47800000u))) return false;
    // Mirror C02's guard at the start of the fade, with strict inequality.
    return allMin <= allMax && allMin > z + 966.15f;
}

// Optional near_floor.rs extension. A missing/zero word decodes as +Inf.
// P1 v1 has no floor words. In v1 pass false to s5_distance directly.
inline bool s5_from_floor(uint word, float allMax, float z) {
    return s5_no_near(as_type<float>(word ^ 0x7f800000u), allMax, z);
}

// Optional adapter for the validated-but-ambiguous S4 leaf only.
// ci is the coarse index used for the current S4 lookup. The two stamps
// come independently from the bound floor and the current frame (AS, epoch).
// The caller validates the complete S6 key before enabling a floor binding.
inline bool s5_checked_floor(
    device const uint* words, uint wordCount, uint ci, bool usable,
    metal::uint2 floorStamp, metal::uint2 frameStamp, float allMax, float z
) {
    if (!usable || ci >= wordCount || metal::any(frameStamp == metal::uint2(0u)) ||
        metal::any(floorStamp != frameStamp)) return false;
    return s5_from_floor(words[ci], allMax, z);
}

inline float s5_distance(
    metal::float3 o, metal::float3 ray, bool noNear,
    constant Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    constant _mslBufferSizes& _buffer_sizes
) {
    if (noNear && g.optics.x >= 0.5f) {
        // Same opaque intersector, bias, limit and miss as 218.
        // Do not move the origin or clip the hardware interval to the fade.
        return nativeHit(o, ray, 1150.0, 0.58, nativeScene).x;
    }
    return city_query(o, ray, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes).d;
}
