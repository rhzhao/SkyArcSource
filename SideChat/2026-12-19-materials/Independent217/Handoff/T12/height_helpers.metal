// Isolated W2 draft for frozen 216 Arc49, derived from MB's T12.
// Place once before terrainReturn. No new resource binding or ray query.
inline metal::float2 mfW_t12_uv(metal::float2 xz, float edge) {
    return metal::clamp((xz * (edge / 49152.0)) + metal::float2(0.5 * edge),
                        metal::float2(0.0), metal::float2(edge - 0.001));
}

inline float mfW_t12_tri(float a, float b, float c, float e, metal::float2 d) {
    return ((d.x + d.y) > 1.0)
        ? ((e + ((c - e) * (1.0 - d.x))) + ((b - e) * (1.0 - d.y)))
        : ((a + ((b - a) * d.x)) + ((c - a) * d.y));
}

inline float mfW_t12_texel(metal::texture2d<float, metal::access::sample> height_tex,
                           metal::int2 m) {
    return height_tex.read(metal::uint2(m), 0).x;
}

inline bool mfW_t12_cross(metal::float2 h,
                          metal::texture2d<float, metal::access::sample> height_tex,
                          thread metal::float3& out_values) {
    // The caller must still supply valid finite hit positions, as bed requires.
    if (height_tex.get_width(0) != 3073u || height_tex.get_height(0) != 3073u ||
        !metal::all(metal::isfinite(h))) {
        return false;
    }
    float edge = static_cast<float>(height_tex.get_width(0) - 1u);
    metal::float2 step = metal::float2(16.0, 0.0);
    metal::float2 u0 = mfW_t12_uv(h, edge);
    metal::float2 u1 = mfW_t12_uv(h + step, edge);
    metal::float2 u2 = mfW_t12_uv(h - step, edge);
    metal::float2 u3 = mfW_t12_uv(h + step.yx, edge);
    metal::float2 u4 = mfW_t12_uv(h - step.yx, edge);
    metal::int2 m0 = static_cast<metal::int2>(u0);
    metal::int2 m1 = static_cast<metal::int2>(u1);
    metal::int2 m2 = static_cast<metal::int2>(u2);
    metal::int2 m3 = static_cast<metal::int2>(u3);
    metal::int2 m4 = static_cast<metal::int2>(u4);
    if (!metal::all(m0 >= metal::int2(1)) || !metal::all(m0 <= metal::int2(3070)) ||
        !metal::all(m1 == m0 + metal::int2(1, 0)) ||
        !metal::all(m2 == m0 - metal::int2(1, 0)) ||
        !metal::all(m3 == m0 + metal::int2(0, 1)) ||
        !metal::all(m4 == m0 - metal::int2(0, 1))) {
        return false;
    }

    // Only raw texels are shared. Each triangle keeps its own fractional UV.
    float t00 = mfW_t12_texel(height_tex, m0);
    float t10 = mfW_t12_texel(height_tex, m0 + metal::int2(1, 0));
    float t01 = mfW_t12_texel(height_tex, m0 + metal::int2(0, 1));
    float t11 = mfW_t12_texel(height_tex, m0 + metal::int2(1, 1));
    float level = mfW_t12_tri(t00, t10, t01, t11, metal::fract(u0));
    float t20 = mfW_t12_texel(height_tex, m0 + metal::int2(2, 0));
    float t21 = mfW_t12_texel(height_tex, m0 + metal::int2(2, 1));
    float xp = mfW_t12_tri(t10, t20, t11, t21, metal::fract(u1));
    float tm0 = mfW_t12_texel(height_tex, m0 + metal::int2(-1, 0));
    float tm1 = mfW_t12_texel(height_tex, m0 + metal::int2(-1, 1));
    float xm = mfW_t12_tri(tm0, t00, tm1, t01, metal::fract(u2));
    float t02 = mfW_t12_texel(height_tex, m0 + metal::int2(0, 2));
    float t12 = mfW_t12_texel(height_tex, m0 + metal::int2(1, 2));
    float zp = mfW_t12_tri(t01, t11, t02, t12, metal::fract(u3));
    float t0m = mfW_t12_texel(height_tex, m0 + metal::int2(0, -1));
    float t1m = mfW_t12_texel(height_tex, m0 + metal::int2(1, -1));
    float zm = mfW_t12_tri(t0m, t1m, t00, t10, metal::fract(u4));
    out_values = metal::float3(level, xp - xm, zp - zm);
    return true;
}
