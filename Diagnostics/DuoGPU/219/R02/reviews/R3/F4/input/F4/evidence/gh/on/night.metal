// F4 R3. One terrain hit, one immutable mip-zero grid. Round each world
// offset before scaling. Do not derive any neighbor from center UV.
struct F4BedCross {
    float h;
    float dx;
    float dz;
};

inline metal::float2 f4BedUV(metal::float2 xz, float edge) {
    return metal::clamp((xz * (edge / 49152.0)) + metal::float2(0.5 * edge),
                        metal::float2(0.0), metal::float2(edge - 0.001));
}

inline float f4BedTriangle(metal::float2 uv, float a, float b, float c, float e) {
    metal::float2 d = metal::fract(uv);
    return ((d.x + d.y) > 1.0)
        ? ((e + ((c - e) * (1.0 - d.x))) + ((b - e) * (1.0 - d.y)))
        : ((a + ((b - a) * d.x)) + ((c - a) * d.y));
}

inline F4BedCross f4GlassBed(metal::float2 xz, metal::texture2d<float, metal::access::sample> height_tex) {
    // Identical square R32Float binding contract to A1 bed(). Sharing is
    // guarded separately. Never publish an invalid or incomplete grid.
    const metal::int2 x = metal::int2(1, 0);
    const metal::int2 z = metal::int2(0, 1);
    metal::uint2 size = metal::uint2(height_tex.get_width(0), height_tex.get_height(0));
    float edge = static_cast<float>(size.x - 1u);
    bool share = size.x == size.y && size.x >= 3u;
    metal::float2 center = f4BedUV(xz, edge);
    metal::int2 m = static_cast<metal::int2>(center);
    float a = height_tex.read(metal::uint2(m), 0).x;
    float b = height_tex.read(metal::uint2(m + x), 0).x;
    float c = height_tex.read(metal::uint2(m + z), 0).x;
    float e = height_tex.read(metal::uint2(m + x + z), 0).x;
    float h = f4BedTriangle(center, a, b, c, e);
    float dx;
    {
        float xp;
        {
            volatile float rounded = xz.x + 16.0;
            metal::float2 uv = f4BedUV(metal::float2(rounded, xz.y), edge);
            metal::int2 cell = static_cast<metal::int2>(uv);
            bool adjacent = share && metal::all(cell == (m + x));
            float v0 = adjacent ? b : height_tex.read(metal::uint2(cell), 0).x;
            float v1 = height_tex.read(metal::uint2(cell + x), 0).x;
            float v2 = adjacent ? e : height_tex.read(metal::uint2(cell + z), 0).x;
            float v3 = height_tex.read(metal::uint2(cell + x + z), 0).x;
            xp = f4BedTriangle(uv, v0, v1, v2, v3);
        }
        float xm;
        {
            volatile float rounded = xz.x - 16.0;
            metal::float2 uv = f4BedUV(metal::float2(rounded, xz.y), edge);
            metal::int2 cell = static_cast<metal::int2>(uv);
            bool adjacent = share && metal::all(cell == (m - x));
            float v0 = height_tex.read(metal::uint2(cell), 0).x;
            float v1 = adjacent ? a : height_tex.read(metal::uint2(cell + x), 0).x;
            float v2 = height_tex.read(metal::uint2(cell + z), 0).x;
            float v3 = adjacent ? c : height_tex.read(metal::uint2(cell + x + z), 0).x;
            xm = f4BedTriangle(uv, v0, v1, v2, v3);
        }
        dx = xp - xm;
    }
    float dz;
    {
        float zp;
        {
            volatile float rounded = xz.y + 16.0;
            metal::float2 uv = f4BedUV(metal::float2(xz.x, rounded), edge);
            metal::int2 cell = static_cast<metal::int2>(uv);
            bool adjacent = share && metal::all(cell == (m + z));
            float v0 = adjacent ? c : height_tex.read(metal::uint2(cell), 0).x;
            float v1 = adjacent ? e : height_tex.read(metal::uint2(cell + x), 0).x;
            float v2 = height_tex.read(metal::uint2(cell + z), 0).x;
            float v3 = height_tex.read(metal::uint2(cell + x + z), 0).x;
            zp = f4BedTriangle(uv, v0, v1, v2, v3);
        }
        float zm;
        {
            volatile float rounded = xz.y - 16.0;
            metal::float2 uv = f4BedUV(metal::float2(xz.x, rounded), edge);
            metal::int2 cell = static_cast<metal::int2>(uv);
            bool adjacent = share && metal::all(cell == (m - z));
            float v0 = height_tex.read(metal::uint2(cell), 0).x;
            float v1 = height_tex.read(metal::uint2(cell + x), 0).x;
            float v2 = adjacent ? a : height_tex.read(metal::uint2(cell + z), 0).x;
            float v3 = adjacent ? b : height_tex.read(metal::uint2(cell + x + z), 0).x;
            zm = f4BedTriangle(uv, v0, v1, v2, v3);
        }
        dz = zp - zm;
    }
    return F4BedCross {h, dx, dz};
}

Bounce f4GlassReturn(
    metal::float3 p_19,
    metal::float3 r_2,
    float hi,
    bool water,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> ridge_mask
) {
    if (water) {
        return terrainReturn(p_19, r_2, hi, water, g, noise_tex, repeat_samp, height_tex, ridge_mask);
    }
    float sun_2 = {};
    metal::float3 shade = {};
    metal::float3 h_4 = p_19 + (hi * r_2);
    F4BedCross heights = f4GlassBed(h_4.xz, height_tex);
    float _e7 = heights.h;
    float dx = heights.dx;
    float dz = heights.dz;
    metal::float3 n_30 = metal::normalize(metal::float3(-(dx), 32.0, -(dz)));
    float rock_1 = metal::smoothstep(0.1, 0.58, 1.0 - n_30.y);
    float _e41 = noise(h_4.xz * 0.0059, noise_tex, repeat_samp);
    float _e45 = noise(h_4.xz * 0.023, noise_tex, repeat_samp);
    float variation_1 = _e41 + (0.46 * _e45);
    float _e50 = snow_coverage(h_4.xz, _e7, noise_tex, repeat_samp);
    metal::float3 _e54 = slope_albedo(h_4.xz, metal::min(970.0, _e7), noise_tex, repeat_samp);
    metal::float3 albedo_3 = metal::mix(metal::mix(_e54, metal::float3(0.173, 0.162, 0.161), rock_1), metal::float3(0.73, 0.81, 0.87), _e50);
    metal::float4 _e67 = g.sun;
    float _e70 = sat(metal::dot(n_30, _e67.xyz));
    bool _e72 = no_direct_sun(g);
    sun_2 = _e72 ? 0.0 : _e70;
    bool _e76 = period_has(PERIOD_SUNSET_RIDGES, g);
    float _e78 = sun_2;
    if ((water && _e76) && (_e78 > 0.0)) {
        metal::float2 dim_1 = static_cast<metal::float2>(metal::uint2(ridge_mask.get_width(), ridge_mask.get_height()));
        metal::float2 uv_11 = ((metal::clamp((h_4.xz / metal::float2(49152.0)) + metal::float2(0.5), metal::float2(0.0), metal::float2(1.0)) * (dim_1 - metal::float2(1.0))) + metal::float2(0.5)) / dim_1;
        metal::float4 _e108 = ridge_mask.sample(repeat_samp, uv_11, metal::level(0.0));
        float _e114 = sun_2;
        sun_2 = _e114 * (1.0 - (0.97 * _e108.x));
    }
    metal::float3 _e120 = sunColor(g);
    float _e121 = sun_2;
    shade = (albedo_3 * (metal::float3(0.145, 0.194, 0.25) + (_e120 * _e121))) * (0.73 + (0.39 * variation_1));
    if (_e7 < 0.2) {
        metal::float3 _e137 = horizon(g);
        float _e140 = sat(-(r_2.y));
        shade = metal::mix(metal::float3(0.015, 0.079, 0.109), _e137, 0.29 * metal::pow(1.0 - _e140, 3.0));
    }
    float urban = 1.0 - metal::smoothstep(0.71, 1.22, metal::length((h_4.xz - metal::float2(2160.0, -2430.0)) / metal::float2(1730.0, 3370.0)));
    if (((_e7 > 0.2) && (_e7 < 90.0)) && (urban > 0.0)) {
        float _e174 = noise(h_4.xz * 0.013, noise_tex, repeat_samp);
        float _e178 = noise(h_4.xz * 0.09, noise_tex, repeat_samp);
        float block = _e174 + (0.38 * _e178);
        metal::float3 paving = metal::mix(metal::float3(0.071, 0.117, 0.104), metal::float3(0.262, 0.269, 0.271), metal::smoothstep(0.24, 0.66, block));
        metal::float3 _e194 = shade;
        float _e195 = sun_2;
        shade = metal::mix(_e194, paving * (0.31 + (0.61 * _e195)), urban);
    }
    float _e206 = g.climate.x;
    float haze_4 = metal::exp(-(hi) * (0.000092 + (0.00024 * _e206)));
    metal::float3 _e213 = horizon(g);
    metal::float3 _e214 = shade;
    return Bounce {hi, {}, metal::mix(_e213, _e214, haze_4), 1.0 - metal::smoothstep(8200.0, 12600.0, hi)};
}