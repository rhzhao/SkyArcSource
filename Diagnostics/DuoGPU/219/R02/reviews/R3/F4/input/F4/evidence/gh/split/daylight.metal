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
    float sun_2 = {};
    metal::float3 shade = {};
    metal::float3 h_4 = p_19 + (hi * r_2);
    float _e7 = bed(h_4.xz, height_tex);
    metal::float2 step = metal::float2(16.0, 0.0);
    float _e13 = bed(h_4.xz + step, height_tex);
    float _e16 = bed(h_4.xz - step, height_tex);
    float dx = _e13 - _e16;
    float _e21 = bed(h_4.xz + step.yx, height_tex);
    float _e25 = bed(h_4.xz - step.yx, height_tex);
    float dz = _e21 - _e25;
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