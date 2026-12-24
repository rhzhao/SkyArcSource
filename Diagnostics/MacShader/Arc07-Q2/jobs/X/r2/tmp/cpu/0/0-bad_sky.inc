metal::float2 rotate_x(
    metal::float2 v_11,
    float a_4
) {
    return metal::mkfloat2((metal::cos(a_4) * v_11.x) - (metal::sin(a_4) * v_11.y), (metal::sin(a_4) * v_11.x) + (metal::cos(a_4) * v_11.y));
}

float sat_x(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}

float sq_x(
    float v_13
) {
    return v_13 * v_13;
}

float noise_x(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::mkfloat2(3.0f) - (2.0f * v_22)))) + metal::mkfloat2(0.5f)) / metal::mkfloat2(256.0f), metal::level(0.0f));
    return _e20.x;
}

float noise3__x(
    metal::float3 p_3,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 i_18 = metal::floor(p_3);
    metal::float3 f_5 = metal::fract(p_3);
    metal::float3 a_10 = (f_5 * f_5) * (metal::mkfloat3(3.0f) - (2.0f * f_5));
    metal::float2 u_4 = ((i_18.xy + (metal::mkfloat2(37.0f, 17.0f) * i_18.z)) + a_10.xy) + metal::mkfloat2(0.5f);
    metal::float4 _e28 = noise_tex.sample(repeat_samp, u_4 / metal::mkfloat2(256.0f), metal::level(0.0f));
    metal::float2 v_23 = _e28.xy;
    return metal::mix(v_23.x, v_23.y, a_10.z);
}

float fbm_x(
    metal::float2 p_4,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 u = {};
    float s_19 = 0.0f;
    float k_1 = 0.53f;
    int i_6 = 0;
    metal::float2x2 r_8 = metal::mkfloat2x2(metal::mkfloat2(1.58f, 1.29f), metal::mkfloat2(-1.29f, 1.58f));
    u = p_4;
    bool loop_init = true;
    while(true) {
        if (!loop_init) {
            int _e33 = i_6;
            i_6 = _e33 + 1;
        }
        loop_init = false;
        int _e15 = i_6;
        if (_e15 < 5) {
        } else {
            break;
        }
        {
            float _e18 = k_1;
            metal::float2 _e19 = u;
            float _e20 = noise_x(_e19, noise_tex, repeat_samp);
            float _e22 = s_19;
            s_19 = _e22 + (_e18 * _e20);
            metal::float2 _e24 = u;
            u = (r_8 * _e24) + metal::mkfloat2(1.43f);
            float _e30 = k_1;
            k_1 = _e30 * 0.5f;
        }
        LOOP_IS_BOUNDED
    }
    float _e35 = s_19;
    return _e35;
}

float bed_x(
    metal::float2 xz_1,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    float edge = static_cast<float>(metal::mkuint2(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv_5 = metal::clamp((xz_1 * (edge / 49152.0f)) + metal::mkfloat2(0.5f * edge), metal::mkfloat2(0.0f), metal::mkfloat2(edge - 0.001f));
    metal::int2 m = metal::cv<metal::int2>(uv_5);
    metal::float2 d_6 = metal::fract(uv_5);
    metal::float4 _e25 = height_tex.read(metal::mkuint2(m), 0);
    float a_11 = _e25.x;
    metal::float4 _e33 = height_tex.read(metal::mkuint2(m + metal::mkint2(1, 0)), 0);
    float b_3 = _e33.x;
    metal::float4 _e41 = height_tex.read(metal::mkuint2(m + metal::mkint2(0, 1)), 0);
    float c_25 = _e41.x;
    metal::float4 _e48 = height_tex.read(metal::mkuint2(m + metal::mkint2(1)), 0);
    float e = _e48.x;
    return ((d_6.x + d_6.y) > 1.0f) ? ((e + ((c_25 - e) * (1.0f - d_6.x))) + ((b_3 - e) * (1.0f - d_6.y))) : ((a_11 + ((b_3 - a_11) * d_6.x)) + ((c_25 - a_11) * d_6.y));
}

bool no_direct_sun_x(
    const Globals& g
) {
    return false;
}

float district_shadow_x(
    metal::float3 p_5,
    const Globals& g,
    metal::sampler shadow_sampler,
    metal::depth2d<float, metal::access::sample> district_depth
) {
    bool _e1 = no_direct_sun_x(g);
    if (_e1) {
        return 1.0f;
    }
    float _e6 = g.optics.x;
    if (_e6 > 0.5f) {
        return 1.0f;
    }
    metal::float4x4 _e12 = g.district;
    metal::float4 v_24 = _e12 * metal::mkfloat4(p_5, 1.0f);
    metal::float2 uv_6 = (v_24.xy * metal::mkfloat2(0.5f, -0.5f)) + metal::mkfloat2(0.5f);
    float edge_1 = metal::max(metal::abs(uv_6.x - 0.5f), metal::abs(uv_6.y - 0.5f));
    if (((edge_1 > 0.498f) || (v_24.z <= 0.0f)) || (v_24.z >= 1.0f)) {
        return 1.0f;
    }
    float visibility_1 = district_depth.sample_compare(site(0,shadow_sampler), uv_6, v_24.z - 0.00049f, metal::level(0.0f));
    return metal::mix(0.26f + (0.74f * visibility_1), 1.0f, metal::smoothstep(0.424f, 0.495f, edge_1));
}

metal::float4 tonemap_x(
    metal::float3 c_8
) {
    metal::float3 x_1 = metal::max(metal::mkfloat3(0.0f), c_8 * 1.02f);
    return metal::mkfloat4(metal::clamp((x_1 * ((2.51f * x_1) + metal::mkfloat3(0.03f))) / ((x_1 * ((2.43f * x_1) + metal::mkfloat3(0.59f))) + metal::mkfloat3(0.14f)), metal::mkfloat3(0.0f), metal::mkfloat3(1.0f)), 1.0f);
}

bool period_has_x(
    uint bit,
    const Globals& g
) {
    return false;
}

bool sunset_x(
    const Globals& g
) {
    bool _e1 = period_has_x(PERIOD_PURPLE_SKY, g);
    return _e1;
}

metal::float3 late_fill_x(
    const Globals& g
) {
    float _e9 = g.atmosphere.y;
    float _e13 = g.climate.x;
    float _e14 = sat_x(_e13);
    return metal::mix(metal::mkfloat3(1.0f), metal::mkfloat3(0.81f, 0.66f, 1.08f), _e9 * (1.0f - (0.4f * _e14)));
}

bool at_night_x(
    const Globals& g
) {
    return false;
}

bool afterglow_x(
    const Globals& g
) {
    bool _e0 = sunset_x(g);
    bool _e1 = no_direct_sun_x(g);
    return _e0 && _e1;
}

float twilight_x(
    const Globals& g
) {
    float _e4 = g.climate.x;
    float _e5 = sat_x(_e4);
    float _e13 = g.sun.w;
    float _e19 = g.sun.w;
    bool _e23 = afterglow_x(g);
    return (((_e13 > 0.0f) && (_e19 < 0.5f)) || _e23) ? (1.0f - (0.78f * _e5)) : 0.0f;
}

float city_halo_x(
    metal::float2 p_6
) {
    metal::float2 core = (p_6 - metal::mkfloat2(2250.0f, -2970.0f)) * metal::mkfloat2(0.0003f, 0.00023f);
    metal::float2 port = (p_6 - metal::mkfloat2(1010.0f, 6200.0f)) * metal::mkfloat2(0.00049f, 0.00034f);
    return metal::exp2(-(metal::dot(core, core))) + (0.46f * metal::exp2(-(metal::dot(port, port))));
}

metal::float3 sunColor_x(
    const Globals& g
) {
    bool _e0 = no_direct_sun_x(g);
    if (_e0) {
        return metal::mkfloat3(0.0f);
    }
    float _e14 = g.sun.w;
    bool _e20 = sunset_x(g);
    metal::float3 dry = _e20 ? metal::mkfloat3(1.08f, 0.465f, 0.216f) : metal::mix(metal::mkfloat3(1.0f, 0.592f, 0.303f), metal::mkfloat3(1.05f, 0.959f, 0.833f), _e14);
    float _e25 = g.climate.x;
    float _e33 = g.climate.x;
    float _e36 = sat_x(_e33 - 1.0f);
    return dry * ((1.0f - (0.105f * _e25)) - (0.16f * _e36));
}

metal::float3 horizon_x(
    const Globals& g
) {
    bool _e0 = at_night_x(g);
    if (_e0) {
        return metal::mkfloat3(0.008f, 0.017f, 0.042f);
    }
    bool _e5 = sunset_x(g);
    if (_e5) {
        float _e17 = g.climate.x;
        float _e20 = sat_x(_e17 * 0.46f);
        return metal::mix(metal::mkfloat3(0.205f, 0.137f, 0.26f), metal::mkfloat3(0.168f, 0.142f, 0.191f), _e20);
    }
    float _e33 = g.sun.w;
    metal::float3 clear = metal::mix(metal::mkfloat3(0.49f, 0.339f, 0.241f), metal::mkfloat3(0.399f, 0.528f, 0.682f), _e33);
    float _e46 = g.sun.w;
    metal::float3 overcast = metal::mix(metal::mkfloat3(0.287f, 0.237f, 0.216f), metal::mkfloat3(0.336f, 0.407f, 0.462f), _e46);
    float _e51 = g.climate.x;
    float _e54 = sat_x(_e51 * 0.46f);
    return metal::mix(clear, overcast, _e54);
}

metal::float2 marine_drift_x(
    const Globals& g
) {
    metal::float4 _e2 = g.optics;
    return _e2.zw;
}

metal::float3 marine_scatter_x(
    metal::float3 rd,
    const Globals& g
) {
    metal::float4 _e3 = g.sun;
    float _e6 = sat_x(metal::dot(rd, _e3.xyz));
    float _e7 = sq_x(_e6);
    float _e8 = sq_x(_e7);
    bool _e9 = sunset_x(g);
    if (_e9) {
        float _e27 = g.climate.x;
        float _e30 = sat_x(_e27 * 0.5f);
        return metal::mkfloat3(0.081f, 0.11f, 0.176f) + (((metal::mkfloat3(0.235f, 0.101f, 0.044f) * _e8) * (0.32f + (0.68f * _e8))) * (1.0f - (0.8f * _e30)));
    }
    metal::float3 _e37 = horizon_x(g);
    metal::float3 _e43 = sunColor_x(g);
    return (_e37 * metal::mkfloat3(0.8f, 0.853f, 0.914f)) + ((_e43 * _e8) * (0.043f + (0.13f * _e8)));
}

metal::float3 twilight_sky_x(
    metal::float3 rd_1,
    const Globals& g
) {
    metal::float3 c_9 = {};
    float y_1 = metal::max(rd_1.y, 0.0f);
    metal::float4 _e7 = g.sun;
    float az = metal::dot(rd_1.xz, metal::normalize(_e7.xz));
    float _e11 = sat_x(az);
    float _e13 = sat_x(-(az));
    float _e17 = g.sun.y;
    float dep = metal::max(-(_e17), 0.0f);
    float _e24 = g.climate.x;
    float _e27 = sat_x(_e24 * 0.5f);
    float _e33 = g.origin.y;
    float _e37 = g.eye.y;
    float haze = _e27 * (1.0f - metal::smoothstep(2300.0f, 4200.0f, _e33 + _e37));
    metal::float3 zenith = metal::mix(metal::mkfloat3(0.065f, 0.095f, 0.183f), metal::mkfloat3(0.036f, 0.061f, 0.156f), metal::smoothstep(0.3f, 0.96f, y_1));
    c_9 = metal::mix(metal::mkfloat3(0.18f, 0.17f, 0.222f), zenith, 1.0f - metal::exp(-(y_1) * 4.3f));
    metal::float3 _e79 = c_9;
    c_9 = _e79 + ((((metal::mkfloat3(0.95f, 0.195f, 0.008f) * metal::exp(-(y_1) * 36.0f)) * _e11) * _e11) * _e11);
    float _e89 = sq_x((y_1 - 0.046f) * 18.0f);
    metal::float3 _e95 = c_9;
    c_9 = _e95 + (((metal::mkfloat3(0.44f, 0.148f, 0.01f) * metal::exp(-(_e89))) * _e11) * _e11);
    float _e105 = sq_x((y_1 - 0.145f) * 8.5f);
    metal::float3 _e115 = c_9;
    c_9 = _e115 + (((metal::mkfloat3(0.15f, 0.058f, 0.074f) * metal::exp(-(_e105))) * _e11) * (0.4f + (0.6f * _e11)));
    float _e125 = sq_x((y_1 - 0.29f) * 5.0f);
    metal::float3 _e134 = c_9;
    c_9 = _e134 + ((metal::mkfloat3(0.039f, 0.027f, 0.05f) * metal::exp(-(_e125))) * (0.35f + (0.65f * _e11)));
    float top = 0.016f + (0.95f * dep);
    float reach_1 = metal::smoothstep(0.05f, 0.85f, _e13);
    float shadow_1 = 1.0f - metal::smoothstep(top - 0.028f, top + 0.025f, y_1);
    metal::float3 _e150 = c_9;
    c_9 = metal::mix(_e150, metal::mkfloat3(0.055f, 0.134f, 0.215f), (shadow_1 * reach_1) * 0.94f);
    float _e168 = sq_x(((y_1 - top) - 0.062f) / 0.048f);
    metal::float3 _e173 = c_9;
    c_9 = _e173 + ((metal::mkfloat3(0.125f, 0.047f, 0.062f) * metal::exp(-(_e168))) * reach_1);
    metal::float3 _e175 = c_9;
    return metal::mix(_e175, metal::mkfloat3(0.148f, 0.122f, 0.19f), haze * 0.85f);
}

float tw_sun_reach_x(
    metal::float3 p_7,
    const Globals& g
) {
    float _e4 = g.sun.y;
    metal::float4 _e9 = g.sun;
    float dep_1 = -(_e4) - (metal::dot(p_7.xz, metal::normalize(_e9.xz)) / EARTH_RADIUS);
    return metal::smoothstep(-0.0046f, 0.0046f, metal::sqrt((2.0f * metal::max(p_7.y, 0.0f)) / EARTH_RADIUS) - dep_1);
}

float tw_footprint_x(
    float t_3,
    metal::float3 rd_2,
    const Globals& g
) {
    float _e7 = g.size.y;
    return ((t_3 * 1.1f) / metal::max(_e7, 240.0f)) / metal::max(metal::abs(rd_2.y), 0.06f);
}

metal::float3 tw_sheet_x(
    metal::float3 c_10,
    metal::float3 eye,
    metal::float3 rd_3,
    float limit,
    bool high,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    float alt = high ? TW_HIGH_ALT : TW_MID_ALT;
    float t_6 = (alt - eye.y) / (((rd_3.y >= 0.0f) ? 1.0f : -1.0f) * metal::max(metal::abs(rd_3.y), 0.00001f));
    metal::float2 far_1 = high ? metal::mkfloat2(42000.0f, 88000.0f) : metal::mkfloat2(24000.0f, 52000.0f);
    if (((t_6 <= 0.0f) || (t_6 >= limit)) || (t_6 >= far_1.y)) {
        return c_10;
    }
    metal::float2 w_2 = eye.xz + (rd_3.xz * t_6);
    float _e40 = tw_footprint_x(t_6, rd_3, g);
    metal::float2 uv_7 = (w_2 / metal::mkfloat2(245760.0f)) + metal::mkfloat2(0.5f);
    if (metal::any(metal::abs(uv_7 - metal::mkfloat2(0.5f)) > metal::mkfloat2(0.499f))) {
        return c_10;
    }
    metal::float4 _e58 = twilight_map.sample(repeat_samp, uv_7, metal::level(0.0f));
    metal::float2 cover = _e58.xy;
    float amount = high ? cover.x : cover.y;
    if (amount < 0.002f) {
        return c_10;
    }
    metal::float2 _e66 = rotate_x(w_2, -0.47f);
    float _e71 = noise_x(_e66 * metal::mkfloat2(0.003f, 0.009f), noise_tex, repeat_samp);
    float _e74 = noise_x(w_2 * 0.0137f, noise_tex, repeat_samp);
    float dens = amount * metal::mix((0.52f + (0.65f * _e71)) + (0.3f * _e74), 1.0f, metal::smoothstep(48.0f, 260.0f, _e40));
    float alpha_2 = (dens * metal::smoothstep(0.0f, 60.0f, t_6)) * (1.0f - metal::smoothstep(far_1.x, far_1.y, t_6));
    if (alpha_2 < 0.002f) {
        return c_10;
    }
    float _e103 = tw_sun_reach_x(metal::mkfloat3(w_2.x, alt, w_2.y), g);
    float _e107 = g.climate.x;
    float _e110 = sat_x(_e107 * 0.5f);
    float lit_2 = _e103 * (1.0f - (0.62f * _e110));
    metal::float4 _e118 = g.sun;
    float _e121 = sat_x(metal::dot(rd_3, _e118.xyz));
    float thin = 1.0f - metal::smoothstep(0.12f, 0.68f, dens);
    metal::float3 shade_1 = high ? metal::mkfloat3(0.118f, 0.09f, 0.156f) : metal::mkfloat3(0.074f, 0.06f, 0.132f);
    float _e144 = sq_x(_e121);
    float _e145 = sq_x(_e144);
    metal::float3 warm = metal::mix(metal::mkfloat3(0.64f, 0.24f, 0.27f), metal::mkfloat3(0.9f, 0.47f, 0.23f), _e145);
    metal::float3 light_3 = (shade_1 * (0.86f + (0.14f * thin))) + (((warm * lit_2) * (0.3f + (0.42f * thin))) * (0.55f + (((0.95f * _e121) * _e121) * _e121)));
    metal::float3 _e166 = marine_scatter_x(rd_3, g);
    return metal::mix(c_10, metal::mix(light_3, _e166, 0.75f * (1.0f - metal::exp(-(t_6) / 46000.0f))), alpha_2);
}

metal::float3 twilight_clouds_x(
    metal::float3 c_11,
    metal::float3 eye_1,
    metal::float3 rd_4,
    float limit_1,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    if (eye_1.y < 5750.0f) {
        metal::float3 _e8 = tw_sheet_x(c_11, eye_1, rd_4, limit_1, true, g, noise_tex, repeat_samp, twilight_map);
        metal::float3 _e10 = tw_sheet_x(_e8, eye_1, rd_4, limit_1, false, g, noise_tex, repeat_samp, twilight_map);
        return _e10;
    }
    metal::float3 _e12 = tw_sheet_x(c_11, eye_1, rd_4, limit_1, false, g, noise_tex, repeat_samp, twilight_map);
    metal::float3 _e14 = tw_sheet_x(_e12, eye_1, rd_4, limit_1, true, g, noise_tex, repeat_samp, twilight_map);
    return _e14;
}

metal::float3 twilight_veil_x(
    metal::float3 c_12,
    metal::float3 ray,
    float d,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    bool _e3 = afterglow_x(g);
    if (!(_e3)) {
        return c_12;
    }
    metal::float4 _e7 = g.origin;
    metal::float4 _e11 = g.eye;
    metal::float3 _e18 = twilight_clouds_x(c_12, _e7.xyz + _e11.xyz, ray / metal::mkfloat3(metal::max(0.001f, d)), d, g, noise_tex, repeat_samp, twilight_map);
    return _e18;
}

metal::float3 twilight_distance_x(
    metal::float3 rd_5,
    metal::float3 eye_2,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    float dep_2 = metal::sqrt((2.0f * metal::max(eye_2.y, 0.0f)) / EARTH_RADIUS);
    float sea = metal::smoothstep(metal::max(0.0f, dep_2 - 0.005f), dep_2 + 0.005f, -(rd_5.y));
    metal::float3 _e19 = twilight_sky_x(rd_5, g);
    metal::float3 _e20 = marine_scatter_x(rd_5, g);
    metal::float3 haze_1 = metal::mix(_e19, _e20 * 0.82f, sea);
    metal::float3 _e25 = twilight_clouds_x(haze_1, eye_2, rd_5, 1000000000.0f, g, noise_tex, repeat_samp, twilight_map);
    return _e25;
}

metal::float3 sky_from_x(
    metal::float3 world,
    metal::float3 rd_6,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    metal::float3 c_13 = {};
    bool _e2 = at_night_x(g);
    if (_e2) {
        float y_2 = metal::max(0.0f, rd_6.y);
        float air = metal::exp(-5.2f * y_2);
        metal::float3 _e13 = horizon_x(g);
        return metal::mix(metal::mkfloat3(0.002f, 0.0055f, 0.019f), _e13, air);
    }
    metal::float4 _e17 = g.sun;
    float _e20 = sat_x(metal::dot(rd_6, _e17.xyz));
    float y_3 = metal::max(rd_6.y, 0.0f);
    float _e35 = g.sun.w;
    metal::float3 clear_1 = metal::mix(metal::mkfloat3(0.024f, 0.096f, 0.202f), metal::mkfloat3(0.015f, 0.094f, 0.295f), _e35);
    float _e40 = g.climate.x;
    float _e43 = sat_x(_e40 * 0.5f);
    float _e49 = g.origin.y;
    float _e53 = g.eye.y;
    float above = metal::smoothstep(2300.0f, 4200.0f, _e49 + _e53);
    bool _e56 = afterglow_x(g);
    if (_e56) {
        if ((world.y > 0.0f) && (rd_6.y < 0.0f)) {
            metal::float3 _e64 = twilight_distance_x(rd_6, world, g, noise_tex, repeat_samp, twilight_map);
            return _e64;
        }
        metal::float3 _e65 = twilight_sky_x(rd_6, g);
        metal::float3 _e67 = twilight_clouds_x(_e65, world, rd_6, 1000000000.0f, g, noise_tex, repeat_samp, twilight_map);
        return _e67;
    }
    bool _e68 = sunset_x(g);
    if (_e68) {
        float haze_2 = _e43 * (1.0f - above);
        metal::float3 violet = metal::mix(metal::mkfloat3(0.063f, 0.052f, 0.18f), metal::mkfloat3(0.042f, 0.032f, 0.121f), metal::smoothstep(0.31f, 0.94f, y_3));
        metal::float3 _e84 = horizon_x(g);
        metal::float3 belt = metal::mix(_e84, violet, 1.0f - metal::exp(-(y_3) * 5.7f));
        float _e100 = sq_x((y_3 - 0.115f) * 7.4f);
        metal::float3 rose = metal::mkfloat3(0.075f, 0.019f, 0.027f) * metal::exp(-(_e100));
        metal::float3 glow = (metal::mkfloat3(0.55f, 0.187f, 0.036f) * metal::pow(_e20, 6.0f)) * metal::exp(-(y_3) * 3.2f);
        metal::float3 _e116 = sunColor_x(g);
        metal::float3 disc = _e116 * (((0.295f * metal::pow(_e20, 23.0f)) + (0.65f * metal::pow(_e20, 162.0f))) + (1.22f * metal::pow(_e20, 920.0f)));
        return metal::mix(((belt + rose) + glow) + disc, metal::mkfloat3(0.155f, 0.127f, 0.196f) + (0.24f * disc), haze_2 * 0.88f);
    }
    metal::float3 zenith_1 = metal::mix(clear_1, metal::mkfloat3(0.136f, 0.206f, 0.303f), _e43 * (1.0f - above));
    metal::float3 _e153 = horizon_x(g);
    c_13 = metal::mix(_e153, zenith_1, 1.0f - metal::exp(-(y_3) * metal::mix(6.2f, 3.6f, _e43)));
    metal::float3 _e164 = sunColor_x(g);
    metal::float3 _e185 = c_13;
    c_13 = _e185 + (_e164 * ((((0.166f * metal::pow(_e20, 4.0f)) + (0.454f * metal::pow(_e20, 23.0f))) + (0.81f * metal::pow(_e20, 162.0f))) + (1.02f * metal::pow(_e20, 920.0f))));
    metal::float3 _e187 = c_13;
    return _e187;
}

metal::float3 skyBase_x(
    metal::float3 rd_7,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    metal::float4 _e3 = g.origin;
    metal::float4 _e7 = g.eye;
    metal::float3 _e10 = sky_from_x(_e3.xyz + _e7.xyz, rd_7, g, noise_tex, repeat_samp, twilight_map);
    return _e10;
}

metal::float3 plunge_mist_x(
    metal::float3 c_14,
    metal::float3 eye_3,
    metal::float3 rd_8,
    float d_1,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    type_6 pools = type_6 {metal::mkfloat4(9010.0f, 907.0f, -4660.0f, 92.0f), metal::mkfloat4(5058.0f, 863.0f, -7276.0f, 65.0f), metal::mkfloat4(5625.0f, 502.0f, -4142.0f, 72.0f)};
    metal::float4 pivot = pools.inner[(eye_3.x > 7300.0f) ? 0 : ((eye_3.z < -5710.0f) ? 1 : 2)];
    metal::float3 q_12 = eye_3 - pivot.xyz;
    if (metal::dot(q_12, q_12) > 1260000.0f) {
        return c_14;
    }
    metal::float3 inv = metal::mkfloat3(1.0f) / metal::mkfloat3(98.0f, 55.0f, pivot.w * 1.27f);
    metal::float3 axis = rd_8 * inv;
    metal::float3 origin = q_12 * inv;
    float norm = metal::dot(axis, axis);
    float mid = -(metal::dot(origin, axis)) / norm;
    metal::float3 closest = origin + (mid * axis);
    float delta = 1.0f - metal::dot(closest, closest);
    if (delta <= 0.0f) {
        return c_14;
    }
    float radius = metal::sqrt(delta / norm);
    float enter = metal::max(0.0f, mid - radius);
    float leave = metal::min(d_1, mid + radius);
    if (enter >= leave) {
        return c_14;
    }
    float _e83 = g.eye.w;
    metal::float3 uv_8 = ((q_12 + ((rd_8 * (enter + leave)) * 0.5f)) * 0.049f) + (metal::mkfloat3(0.47f, -0.58f, 0.17f) * _e83);
    float _e86 = noise3__x(uv_8, noise_tex, repeat_samp);
    float _e91 = noise3__x(uv_8 * 2.4f, noise_tex, repeat_samp);
    float plume = (_e86 * 0.67f) + (_e91 * 0.33f);
    float scatter = (1.0f - metal::exp((-0.017f * (leave - enter)) * delta)) * (0.26f + (0.74f * plume));
    float _e114 = g.sun.w;
    return metal::mix(c_14, metal::mkfloat3(0.52f, 0.64f, 0.7f) * (0.49f + (0.51f * _e114)), scatter);
}

metal::float2 interval_x(
    float y,
    float dy,
    float max_dist
) {
    float inv_1 = ((dy >= 0.0f) ? 1.0f : -1.0f) / metal::max(0.00001f, metal::abs(dy));
    float a_12 = (LOW - y) * inv_1;
    float b_4 = (HIGH - y) * inv_1;
    return metal::mkfloat2(metal::max(0.0f, metal::min(a_12, b_4)), metal::min(metal::max(a_12, b_4), max_dist));
}

metal::float3 wind_coord_x(
    metal::float3 p_8,
    const Globals& g
) {
    bool _e1 = afterglow_x(g);
    if (_e1) {
        return (p_8 * metal::mkfloat3(0.00037f, 0.00064f, 0.00037f)) + metal::mkfloat3(0.0f, 42.0f, 3.81f);
    }
    float shear = (p_8.y - 2560.0f) * 0.00034f;
    metal::float2 _e17 = marine_drift_x(g);
    float _e28 = g.eye.w;
    metal::float3 drift = (metal::mkfloat3(9.6f + (shear * 5.0f), 0.25f, -3.2f) * _e28) - (metal::mkfloat3(_e17.x, 0.0f, _e17.y) * 1.54f);
    return ((p_8 + drift) * metal::mkfloat3(0.00037f, 0.00064f, 0.00037f)) + metal::mkfloat3(0.0f, 42.0f, 3.81f);
}

float mass_x(
    metal::float3 q_4,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e1 = noise3__x(q_4, noise_tex, repeat_samp);
    float _e6 = noise3__x(q_4 * 2.16f, noise_tex, repeat_samp);
    float _e12 = noise3__x(q_4 * 4.48f, noise_tex, repeat_samp);
    return ((0.59f * _e1) + (0.26f * _e6)) + (0.125f * _e12);
}

float cloud_density_x(
    metal::float3 pos,
    float ds,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float curl = 0.5f;
    float grit = 0.5f;
    bool _e2 = afterglow_x(g);
    float _e6 = g.climate.x;
    if (_e2 && (_e6 == 0.0f)) {
        return 0.0f;
    }
    metal::float3 _e11 = wind_coord_x(pos, g);
    float h_1 = (pos.y - LOW) / 2100.0f;
    float _e17 = mass_x(_e11, noise_tex, repeat_samp);
    bool _e20 = at_night_x(g);
    float _e28 = sq_x((pos.y - 2660.0f) / 958.0f);
    float _e35 = g.climate.x;
    float bulk = ((_e17 - (_e20 ? 0.536f : 0.576f)) - (0.285f * _e28)) + (0.052f * _e35);
    if (bulk < -0.174f) {
        return 0.0f;
    }
    float _e47 = g.eye.w;
    bool _e52 = afterglow_x(g);
    float _e58 = noise3__x((_e11 * 10.1f) + metal::mkfloat3(0.0f, _e52 ? 0.0f : (-(_e47) * 0.009f), 0.0f), noise_tex, repeat_samp);
    if (ds < 360.0f) {
        float _e69 = noise3__x((_e11 * 23.0f) + metal::mkfloat3(_e58), noise_tex, repeat_samp);
        curl = metal::mix(_e69, 0.5f, metal::smoothstep(96.0f, 360.0f, ds));
    }
    if (ds < 172.0f) {
        float _e79 = curl;
        float _e82 = noise3__x((_e11 * 53.0f) - metal::mkfloat3(_e79), noise_tex, repeat_samp);
        grit = metal::mix(_e82, 0.5f, metal::smoothstep(48.0f, 172.0f, ds));
    }
    float _e90 = curl;
    float _e94 = grit;
    float details = ((0.085f * _e58) + (0.051f * _e90)) + (0.027f * _e94);
    float padding = metal::smoothstep(0.27f, 0.68f, h_1) * (1.0f - metal::smoothstep(0.74f, 0.98f, h_1));
    float _e118 = curl;
    float d_7 = ((bulk + details) - (((1.0f - padding) * 0.031f) * (1.0f - _e58))) + ((0.021f * padding) * (_e118 - 0.5f));
    float _e125 = sat_x(d_7 * 7.8f);
    return (_e125 * metal::smoothstep(0.0f, 0.21f, h_1)) * (1.0f - metal::smoothstep(0.69f, 1.0f, h_1));
}

metal::float3 density_color_x(
    metal::float3 pl,
    float den,
    float sun,
    float ds_1,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float nearMass = {};
    float far = {};
    float _e9 = sat_x((pl.y - 1770.0f) * 0.00056f);
    float _e13 = g.climate.x;
    float _e16 = sat_x(0.5f * _e13);
    bool _e17 = at_night_x(g);
    if (_e17) {
        float _e19 = city_halo_x(pl.xz);
        float lower = (1.0f - metal::smoothstep(0.14f, 0.78f, _e9)) * (0.54f + (0.46f * den));
        return (NIGHT_CLOUD * (0.75f + (0.54f * _e9))) + ((CITY_UPLIGHT * _e19) * lower);
    }
    metal::float4 _e42 = g.sun;
    metal::float3 _e47 = wind_coord_x(pl + (_e42.xyz * 107.0f), g);
    metal::float4 _e50 = g.sun;
    metal::float3 _e55 = wind_coord_x(pl + (_e50.xyz * 415.0f), g);
    float _e56 = noise3__x(_e47, noise_tex, repeat_samp);
    float _e61 = noise3__x(_e47 * 2.16f, noise_tex, repeat_samp);
    nearMass = ((0.59f * _e56) + (0.26f * _e61)) + 0.0625f;
    if (ds_1 < 205.0f) {
        float _e72 = noise3__x(_e47 * 4.48f, noise_tex, repeat_samp);
        float _e83 = nearMass;
        nearMass = _e83 + ((0.125f * (_e72 - 0.5f)) * (1.0f - metal::smoothstep(85.0f, 205.0f, ds_1)));
    }
    float _e85 = nearMass;
    float _e96 = sq_x((pl.y - 2660.0f) / 958.0f);
    float _e102 = sat_x((((_e85 - 0.483f) + (0.102f * _e16)) - (0.285f * _e96)) * 7.4f);
    float _e103 = noise3__x(_e55, noise_tex, repeat_samp);
    far = (0.59f * _e103) + 0.1925f;
    float _e112 = g.origin.w;
    if ((_e112 < 0.5f) && (ds_1 < 520.0f)) {
        float _e125 = noise3__x(_e55 * 2.16f, noise_tex, repeat_samp);
        float _e130 = noise3__x(_e55 * 4.48f, noise_tex, repeat_samp);
        float _e137 = far;
        far = _e137 + ((1.0f - metal::smoothstep(180.0f, 520.0f, ds_1)) * (((0.26f * _e125) + (0.125f * _e130)) - 0.1925f));
    }
    float _e139 = far;
    float _e147 = sat_x(((_e139 - 0.466f) + (0.102f * _e16)) * 5.0f);
    float direct_2 = metal::exp((-1.84f * _e102) - (1.06f * _e147));
    float _e159 = sat_x(0.49f + ((den - _e102) * 0.67f));
    metal::float3 skylight = metal::mix(metal::mkfloat3(0.067f, 0.094f, 0.145f), metal::mkfloat3(0.37f, 0.469f, 0.575f), _e9) * (1.0f - (0.19f * _e16));
    float forward = (0.56f + (metal::pow(sun, 7.0f) * 0.93f)) + (metal::pow(sun, 32.0f) * 1.76f);
    float multiple = metal::exp((-0.46f * _e102) - (0.26f * _e147));
    float silver = (metal::pow(sun, 28.0f) * _e159) * (1.0f - metal::smoothstep(0.19f, 0.91f, den));
    float under = 1.0f - metal::smoothstep(0.05f, 0.53f, _e9);
    metal::float3 scattered = (skylight * (0.81f + (0.19f * multiple))) + (metal::mkfloat3(0.026f, 0.037f, 0.049f) * under);
    bool _e216 = sunset_x(g);
    if (_e216) {
        metal::float3 base_2 = metal::mix(metal::mkfloat3(0.058f, 0.038f, 0.098f), metal::mkfloat3(0.209f, 0.141f, 0.261f), _e9);
        metal::float3 shade_2 = (base_2 * (0.65f + (0.35f * multiple))) + (metal::mkfloat3(0.038f, 0.012f, 0.03f) * under);
        float _e245 = sq_x(sun);
        float _e246 = sq_x(_e245);
        metal::float3 rim = metal::mix(metal::mkfloat3(0.66f, 0.221f, 0.243f), metal::mkfloat3(1.19f, 0.515f, 0.223f), _e246);
        float _e249 = tw_sun_reach_x(pl, g);
        bool _e250 = afterglow_x(g);
        float reach_2 = _e250 ? _e249 : 1.0f;
        float lit_3 = ((((direct_2 * (0.36f + (0.6f * _e159))) * forward) + (0.092f * _e159)) + (0.36f * silver)) * reach_2;
        return metal::mix(shade_2 + (rim * lit_3), (scattered * metal::mkfloat3(0.83f, 0.75f, 0.9f)) + ((rim * lit_3) * 0.35f), _e16);
    }
    float _e286 = g.sun.w;
    metal::float3 warm_1 = metal::mix(metal::mkfloat3(1.26f, 0.71f, 0.4f), metal::mkfloat3(1.0f), _e286);
    metal::float3 _e288 = sunColor_x(g);
    return scattered + ((_e288 * warm_1) * ((((0.169f * multiple) + ((direct_2 * (0.56f + (0.63f * _e159))) * forward)) + (0.142f * _e159)) + (0.48f * silver)));
}

metal::float4 volume_x(
    metal::float3 p_9,
    metal::float3 rd_9,
    metal::float2 span,
    float seed,
    float n_1,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    float trans = 1.0f;
    metal::float3 inscatter = metal::mkfloat3(0.0f);
    float a_5 = {};
    int i_7 = 1;
    bool _e8 = afterglow_x(g);
    float _e12 = g.climate.x;
    if ((span.y <= span.x) || (_e8 && (_e12 == 0.0f))) {
        return metal::mkfloat4(0.0f, 0.0f, 0.0f, 1.0f);
    }
    metal::float4 _e24 = g.sun;
    float _e27 = sat_x(metal::dot(rd_9, _e24.xyz));
    metal::float3 _e28 = skyBase_x(rd_9, g, noise_tex, repeat_samp, twilight_map);
    a_5 = span.x;
    float budget = 1.0f - (0.21f * metal::smoothstep(1800.0f, 6200.0f, span.y - span.x));
    int count_1 = static_cast<int>(metal::ceil(n_1 * budget));
    bool loop_init_1 = true;
    while(true) {
        if (!loop_init_1) {
            int _e119 = i_7;
            i_7 = _e119 + 1;
        }
        loop_init_1 = false;
        int _e51 = i_7;
        if (_e51 <= count_1) {
        } else {
            break;
        }
        {
            int _e53 = i_7;
            float t0_ = metal::min(static_cast<float>(_e53) / n_1, budget);
            float _e67 = sq_x(metal::max(0.0f, t0_ - 0.38f) / (budget - 0.38f));
            float u_5 = metal::min(1.0f, t0_ + ((1.0f - budget) * _e67));
            float b_5 = metal::mix(span.x, span.y, u_5 * (0.18f + (u_5 * 0.82f)));
            float _e79 = a_5;
            float t_7 = metal::mix(_e79, b_5, seed);
            metal::float3 pl_1 = p_9 + (rd_9 * t_7);
            float _e83 = a_5;
            float _e85 = cloud_density_x(pl_1, b_5 - _e83, g, noise_tex, repeat_samp);
            if (_e85 > 0.0005f) {
                float _e88 = a_5;
                metal::float3 _e90 = density_color_x(pl_1, _e85, _e27, b_5 - _e88, g, noise_tex, repeat_samp);
                float _e92 = a_5;
                float alpha_3 = 1.0f - metal::exp((-(_e85) * (b_5 - _e92)) * 0.00425f);
                float _e106 = trans;
                metal::float3 _e109 = inscatter;
                inscatter = _e109 + ((metal::mix(_e90, _e28, metal::smoothstep(3700.0f, 23800.0f, t_7) * 0.91f) * _e106) * alpha_3);
                float _e113 = trans;
                trans = _e113 * (1.0f - alpha_3);
                float _e115 = trans;
                if (_e115 < 0.009f) {
                    break;
                }
            }
            a_5 = b_5;
        }
        LOOP_IS_BOUNDED
    }
    metal::float3 _e121 = inscatter;
    float _e122 = trans;
    return metal::mkfloat4(_e121, _e122);
}

metal::float4 sky_lookup_x(
    metal::float2 uv_1,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> sky_volume
) {
    metal::float2 pad = metal::mkfloat2(0.51f) / metal::cv<metal::float2>(metal::mkuint2(sky_volume.get_width(), sky_volume.get_height()));
    metal::float4 _e14 = sky_volume.sample(repeat_samp, metal::clamp(uv_1, pad, metal::mkfloat2(1.0f) - pad), metal::level(0.0f));
    return _e14;
}

metal::float3 aerial_clouds_x(
    metal::float3 c_15,
    metal::float3 p_10,
    metal::float3 ray_1,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume
) {
    metal::float4 fogbank = metal::mkfloat4(0.0f, 0.0f, 0.0f, 1.0f);
    metal::float4 _e5 = g.origin;
    metal::float4 _e9 = g.eye;
    metal::float3 eye_5 = _e5.xyz + _e9.xyz;
    float _e15 = g.origin.y;
    float y_4 = _e15 + p_10.y;
    float _e21 = g.origin.w;
    if (((_e21 > 0.5f) || (metal::max(eye_5.y, y_4) < LOW)) || (metal::min(eye_5.y, y_4) > HIGH)) {
        return c_15;
    }
    metal::float3 rd_11 = metal::normalize(ray_1);
    metal::float2 _e38 = interval_x(eye_5.y, rd_11.y, 35600.0f);
    float limit_5 = metal::length(ray_1);
    if (limit_5 <= _e38.x) {
        return c_15;
    }
    if (limit_5 < _e38.y) {
        metal::float4 _e54 = volume_x(eye_5, rd_11, metal::mkfloat2(_e38.x, limit_5), 0.5f, 12.0f, g, noise_tex, repeat_samp, twilight_map);
        fogbank = _e54;
    } else {
        metal::float4x4 _e57 = g.vp;
        metal::float4 clip_1 = _e57 * metal::mkfloat4(p_10, 1.0f);
        metal::float4 _e72 = sky_lookup_x(((clip_1.xy / metal::mkfloat2(clip_1.w)) * metal::mkfloat2(0.5f, -0.5f)) + metal::mkfloat2(0.5f), repeat_samp, sky_volume);
        fogbank = _e72;
    }
    float _e74 = fogbank.w;
    metal::float4 _e76 = fogbank;
    return (c_15 * _e74) + _e76.xyz;
}

metal::float3 fog_x(
    metal::float3 c_16,
    metal::float3 p_11,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume
) {
    float extinction = {};
    metal::float3 shaded = {};
    metal::float4 _e4 = g.eye;
    metal::float3 ray_7 = p_11 - _e4.xyz;
    float d_8 = metal::max(0.01f, metal::length(ray_7));
    metal::float3 rd_12 = ray_7 / metal::mkfloat3(d_8);
    float _e16 = g.origin.y;
    float _e20 = g.eye.y;
    float h0_ = metal::max(0.0f, _e16 + _e20);
    float _e27 = g.origin.y;
    float h1_ = metal::max(0.0f, _e27 + p_11.y);
    float h_2 = (h0_ + h1_) * 0.5f;
    float _e37 = g.climate.x;
    float _e38 = sat_x(_e37);
    float _e42 = g.climate.x;
    float _e45 = sat_x(_e42 - 1.0f);
    float falloff = 1.0f / ((435.0f - (_e38 * 260.0f)) + (_e45 * 170.0f));
    float slope_1 = metal::abs(h1_ - h0_) * falloff;
    float path = metal::exp(-(metal::min(h0_, h1_)) * falloff) * ((slope_1 < 0.002f) ? (1.0f - (0.5f * slope_1)) : ((1.0f - metal::exp(-(slope_1))) / metal::max(slope_1, 0.002f)));
    extinction = (0.000051f + (_e38 * 0.00033f)) + (_e45 * 0.00047f);
    if ((_e38 > 0.01f) && (metal::min(h0_, h1_) < 1080.0f)) {
        metal::float4 _e93 = g.origin;
        metal::float4 _e97 = g.eye;
        metal::float2 _e104 = marine_drift_x(g);
        metal::float2 uv_9 = (_e93.xz + ((_e97.xz + p_11.xz) * 0.5f)) - _e104;
        float _e108 = noise_x(uv_9 * 0.00092f, noise_tex, repeat_samp);
        float _e115 = noise_x(uv_9 * 0.0024f, noise_tex, repeat_samp);
        float bank = (0.71f + (0.39f * _e108)) + (0.2f * _e115);
        float _e121 = extinction;
        extinction = _e121 * metal::mix(1.0f, bank, _e38);
    }
    float clear_2 = ((0.000032f + (0.000012f * _e38)) + (0.000043f * _e45)) * metal::exp(-(h_2) * 0.00015f);
    float reach_3 = 1.0f - ((0.26f * (1.0f - _e38)) * metal::smoothstep(1500.0f, 9200.0f, d_8));
    float v_25 = g.atmosphere.x;
    float ratio = (v_25 > 0.0f) ? (d_8 / metal::max(v_25, 1.0f)) : 0.0f;
    float _e156 = extinction;
    float attenuation = metal::max((d_8 * (clear_2 + (path * _e156))) * reach_3, 3.912f * ratio);
    metal::float3 _e164 = marine_scatter_x(rd_12, g);
    float transmittance = metal::exp(-(attenuation)) * (1.0f - metal::smoothstep(0.96f, 1.32f, ratio));
    if (transmittance < 0.002f) {
        metal::float3 _e175 = twilight_veil_x(_e164, ray_7, d_8, g, noise_tex, repeat_samp, twilight_map);
        return _e175;
    }
    metal::float4 _e178 = g.origin;
    metal::float4 _e182 = g.eye;
    metal::float3 eye_6 = _e178.xyz + _e182.xyz;
    shaded = c_16;
    if ((((eye_6.x > 3800.0f) && (eye_6.x < 10300.0f)) && (eye_6.z < -2700.0f)) && (eye_6.z > -8500.0f)) {
        metal::float3 _e201 = plunge_mist_x(c_16, eye_6, rd_12, d_8, g, noise_tex, repeat_samp);
        shaded = _e201;
    }
    metal::float3 _e202 = shaded;
    metal::float3 _e204 = aerial_clouds_x(metal::mix(_e164, _e202, transmittance), p_11, ray_7, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float3 _e205 = twilight_veil_x(_e204, ray_7, d_8, g, noise_tex, repeat_samp, twilight_map);
    return _e205;
}

float sun_visibility_x(
    metal::float3 p_12,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    bool _e1 = no_direct_sun_x(g);
    if (_e1) {
        return 0.0f;
    }
    if (p_12.y >= HIGH) {
        return 1.0f;
    }
    metal::float4 _e9 = g.sun;
    float _e18 = g.sun.y;
    metal::float3 _e23 = wind_coord_x(p_12 + (_e9.xyz * metal::max(0.0f, (2600.0f - p_12.y) / _e18)), g);
    float _e26 = mass_x(_e23, noise_tex, repeat_samp);
    float _e30 = g.climate.x;
    float _e38 = g.climate.x;
    return 1.0f - (metal::smoothstep(0.463f, 0.695f, _e26 + (_e30 * 0.052f)) * (0.43f + (0.058f * _e38)));
}

float snow_coverage_x(
    metal::float2 xz_2,
    float height_1,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    if (height_1 <= SNOW_START) {
        return 0.0f;
    }
    if (height_1 >= 1860.0f) {
        return 1.0f;
    }
    float _e11 = noise_x(xz_2 / metal::mkfloat2(815.0f), noise_tex, repeat_samp);
    float _e19 = noise_x((xz_2 / metal::mkfloat2(173.0f)) + metal::mkfloat2(17.0f, -9.0f), noise_tex, repeat_samp);
    float _e27 = noise_x((xz_2 / metal::mkfloat2(39.0f)) + metal::mkfloat2(-4.0f, 56.0f), noise_tex, repeat_samp);
    float offset_2 = SNOW_MARGIN * metal::clamp(3.1f * ((((0.58f * _e11) + (0.28f * _e19)) + (0.14f * _e27)) - 0.5f), -1.0f, 1.0f);
    return metal::smoothstep(-160.0f, SNOW_BAND, (height_1 - SNOW_BASE) - offset_2);
}

metal::float3 slope_albedo_x(
    metal::float2 xz_3,
    float height_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 inland = metal::mix(metal::mkfloat3(0.49f, 0.355f, 0.196f), metal::mkfloat3(0.086f, 0.158f, 0.077f), metal::smoothstep(1.0f, 19.0f, height_2));
    metal::float3 high_1 = metal::mix(inland, metal::mkfloat3(0.185f, 0.168f, 0.156f), metal::smoothstep(720.0f, 1090.0f, height_2));
    float _e26 = snow_coverage_x(xz_3, height_2, noise_tex, repeat_samp);
    return metal::mix(high_1, metal::mkfloat3(0.76f, 0.803f, 0.84f), _e26);
}

bool architectural_surface_x(
    float part
) {
    return (((((part == 1.0f) || (part == 3.0f)) || (part == 3.5f)) || (part == 8.0f)) || (part == 9.0f)) || (part == 85.0f);
}

metal::float3 ground_radiance_x(
    metal::float3 albedo,
    metal::float3 p_14,
    metal::float3 n_3,
    float dist,
    float sunlit,
    float part_1,
    metal::float3 transfer,
    float jet,
    float contact,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    metal::float3 ambient = {};
    metal::float3 lit = {};
    bool _e9 = no_direct_sun_x(g);
    float visibility_2 = _e9 ? 0.0f : sunlit;
    float _e13 = sat_x(n_3.y);
    float day = g.sun.w;
    float _e21 = g.climate.x;
    float _e24 = sat_x(_e21 - 1.0f);
    metal::float3 sky_1 = metal::mix(metal::mkfloat3(0.149f, 0.157f, 0.196f), metal::mkfloat3(0.157f, 0.207f, 0.271f), day);
    ambient = (sky_1 * (0.53f + (0.47f * _e13))) + metal::mkfloat3(0.038f, 0.042f, 0.043f);
    if (part_1 == 0.0f) {
        metal::float3 _e47 = ambient;
        ambient = _e47 + transfer;
    } else {
        float _e52 = g.optics.x;
        float _e58 = g.origin.w;
        if ((((_e52 > 0.5f) && (_e58 < 0.5f)) && (dist < 1550.0f)) && (n_3.y < 0.9f)) {
            float _e70 = bed_x(p_14.xz, height_tex);
            float dh = metal::max(p_14.y - _e70, 0.0f);
            float blend = 1.0f - metal::smoothstep(740.0f, 1550.0f, dist);
            float foot_1 = (1.0f - metal::smoothstep(0.0f, 5.0f, dh)) * blend;
            metal::float3 _e90 = ambient;
            ambient = _e90 * (1.0f - (0.32f * foot_1));
            metal::float3 pigment = metal::mix(metal::mkfloat3(0.028f, 0.152f, 0.162f), metal::mkfloat3(0.234f, 0.188f, 0.146f), metal::smoothstep(-0.8f, 2.0f, _e70));
            metal::float3 _e106 = sunColor_x(g);
            float _e107 = sat_x(visibility_2);
            metal::float4 _e110 = g.sun;
            float _e113 = sat_x(metal::dot(n_3, _e110.xyz));
            metal::float3 fill = metal::mix(sky_1 * 0.66f, _e106, _e107 * (0.26f + (0.74f * _e113)));
            metal::float3 _e132 = ambient;
            ambient = _e132 + ((pigment * fill) * (((0.29f * blend) * (1.0f - _e13)) / (1.0f + (dh * 0.026f))));
        }
    }
    metal::float4 _e136 = g.sun;
    float _e139 = sat_x(metal::dot(n_3, _e136.xyz));
    float incidence = _e9 ? 0.0f : _e139;
    bool _e142 = architectural_surface_x(part_1);
    if (_e142) {
        float _e148 = g.climate.x;
        float _e153 = sat_x(1.0f - (_e148 * 0.39f));
        float side_3 = (1.0f - _e13) * _e153;
        metal::float3 _e170 = ambient;
        ambient = _e170 * metal::mix(metal::mkfloat3(1.0f), metal::mkfloat3(0.84f, 0.94f, 1.06f), side_3 * (1.0f - metal::smoothstep(0.0f, 0.42f, (incidence * visibility_2) * jet)));
    }
    float _e177 = g.sun.y;
    float _e184 = g.climate.x;
    float _e185 = sat_x(_e184);
    float lowSun = (1.0f - metal::smoothstep(0.13f, 0.59f, _e177)) * (1.0f - _e185);
    float _e189 = twilight_x(g);
    float beam = incidence * visibility_2;
    metal::float3 _e191 = sunColor_x(g);
    metal::float3 diffuse = _e191 * (((1.38f + (0.87f * lowSun)) + (0.59f * _e189)) * beam);
    metal::float3 _e201 = late_fill_x(g);
    metal::float3 _e202 = ambient;
    ambient = _e202 * _e201;
    float _e211 = g.controls.w;
    float _e219 = g.power.w;
    float penumbra = ((1.0f - jet) * metal::smoothstep(0.9f, 0.995f, _e211)) * (1.0f - metal::smoothstep(4.0f, 12.0f, _e219));
    float skyVis = visibility_2 * (jet + penumbra);
    float dusk_loss = _e9 ? 0.1f : (0.51f - (0.42f * metal::smoothstep(0.0f, 0.37f, incidence * skyVis)));
    metal::float3 _e239 = ambient;
    ambient = _e239 * (1.0f - (_e189 * dusk_loss));
    float _e241 = sat_x(skyVis);
    metal::float3 _e253 = ambient;
    ambient = _e253 * (1.0f - ((0.26f * (1.0f - _e241)) * (0.46f + (0.54f * _e13))));
    metal::float3 _e255 = ambient;
    metal::float3 fill_1 = _e255 + (sky_1 * (((0.18f * _e189) * penumbra) * visibility_2));
    lit = albedo * ((metal::max(fill_1, metal::mkfloat3(0.036f)) * contact) + (diffuse * jet));
    if (((_e24 > 0.0f) && (_e13 > 0.58f)) && (dist < 850.0f)) {
        metal::float4 _e280 = g.origin;
        metal::float4 _e284 = g.eye;
        metal::float3 v_26 = metal::normalize((_e280.xyz + _e284.xyz) - p_14);
        float _e290 = sat_x(metal::dot(v_26, n_3));
        float sheen = 0.045f + (0.215f * metal::pow(1.0f - _e290, 4.0f));
        float water_2 = (_e24 * metal::smoothstep(0.58f, 0.97f, _e13)) * (1.0f - metal::smoothstep(180.0f, 850.0f, dist));
        metal::float3 _e309 = lit;
        metal::float3 _e310 = lit;
        metal::float3 _e313 = horizon_x(g);
        lit = metal::mix(_e309, (0.8f * _e310) + ((_e313 * sheen) * 0.56f), water_2);
    }
    metal::float3 _e319 = lit;
    return _e319;
}

metal::float3 land_radiance_x(
    metal::float3 albedo_1,
    metal::float3 p_15,
    metal::float3 n_4,
    float dist_1,
    float sunlit_1,
    float part_2,
    metal::float3 transfer_1,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    metal::float3 _e9 = ground_radiance_x(albedo_1, p_15, n_4, dist_1, sunlit_1, part_2, transfer_1, 1.0f, 1.0f, g, height_tex);
    return _e9;
}

metal::float4 vehicleBox_x(
    uint i_9,
    const metal::float4* vehicleColors,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float4 _e3 = vehicleColors[i_9];
    return _e3;
}

metal::float2 airHit_x(
    metal::float3 rayStart,
    metal::float3 rayVector,
    float rayBound,
    float rayBias,
    metal::raytracing::primitive_acceleration_structure nativeVehicle
) {    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart;
    r.direction = rayVector;
    r.min_distance = rayBias;
    r.max_distance = metal::max(rayBound, rayBias + 0.001f);
    intersector<triangle_data> tracer;
    auto hit = tracer.intersect(r, nativeVehicle);
    if (hit.type == intersection_type::none) return metal::mkfloat2(rayBound, -1.0f);
    return metal::mkfloat2(hit.distance, float(hit.primitive_id));
}

metal::float4 vehiclePaint_x(
    float index_1,
    const metal::float4* vehicleColors,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float4 _e6 = vehicleColors[18u + static_cast<uint>(index_1)];
    return _e6;
}

CityHit surface_hit_x(
    float d_2,
    metal::float3 ray_2,
    metal::float4 tint_2
) {
    metal::float3 n_5 = {};
    uint packed = static_cast<uint>(tint_2.w);
    metal::float2 q_13 = (metal::mkfloat2(static_cast<float>(packed & 255u), static_cast<float>((packed >> 8u) & 255u)) * 0.007843138f) - metal::mkfloat2(1.0f);
    n_5 = metal::mkfloat3(q_13, (1.0f - metal::abs(q_13.x)) - metal::abs(q_13.y));
    float _e29 = n_5.z;
    if (_e29 < 0.0f) {
        metal::float2 xy = (metal::mkfloat2(1.0f) - metal::abs(q_13.yx)) * metal::select(metal::mkfloat2(-1.0f), metal::mkfloat2(1.0f), q_13 >= metal::mkfloat2(0.0f));
        float _e47 = n_5.z;
        n_5 = metal::mkfloat3(xy, _e47);
    }
    metal::float3 _e49 = n_5;
    n_5 = metal::normalize(_e49);
    metal::float3 _e51 = n_5;
    metal::float3 _e52 = n_5;
    metal::float3 _e54 = n_5;
    return CityHit {d_2, {}, (metal::dot(_e54, ray_2) > 0.0f) ? -(_e52) : _e51, metal::mkfloat4(tint_2.xyz, static_cast<float>(packed >> 16u) - 2.0f)};
}

Bounce air_intersection_x(
    uint id_1,
    metal::float3 o,
    metal::float3 r,
    metal::float3 sun_1,
    Bounce best_1,
    bool depthOnly,
    const Globals& g,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 color_3 = {};
    float _e9 = g.flap.w;
    if ((_e9 > 0.5f) && (id_1 > 0u)) {
        return best_1;
    }
    float center_4 = -(metal::dot(o, r)) / metal::max(metal::dot(r, r), 0.00001f);
    float start_1 = metal::max(0.0f, center_4 - 15.0f);
    float span_2 = metal::min(center_4 + 15.0f, best_1.d) - start_1;
    if (span_2 <= 0.035f) {
        return best_1;
    }
    uint group_1 = (id_1 >= 8u) ? (id_1 - 5u) : id_1;
    metal::float4 _e39 = vehicleBox_x(2u * group_1, vehicleColors, _buffer_sizes);
    if (_e39.w < 0.5f) {
        return best_1;
    }
    metal::float3 safe = metal::select(r, metal::mkfloat3(0.0000001f), metal::abs(r) < metal::mkfloat3(0.0000001f));
    metal::float3 a_13 = (_e39.xyz - o) / safe;
    metal::float4 _e57 = vehicleBox_x((2u * group_1) + 1u, vehicleColors, _buffer_sizes);
    metal::float3 b_6 = (_e57.xyz - o) / safe;
    metal::float3 lo = metal::min(a_13, b_6);
    metal::float3 hi_1 = metal::max(a_13, b_6);
    if (metal::max(start_1, metal::max(metal::max(lo.x, lo.y), lo.z)) > metal::min(start_1 + span_2, metal::min(metal::min(hi_1.x, hi_1.y), hi_1.z))) {
        return best_1;
    }
    metal::float2 _e87 = airHit_x((o + (r * start_1)) + metal::mkfloat3(static_cast<float>(group_1) * 64.0f, 0.0f, 0.0f), r, span_2, 0.035f, nativeVehicle);
    if (_e87.y < 0.0f) {
        return best_1;
    }
    float d_9 = start_1 + _e87.x;
    if (depthOnly) {
        return Bounce {d_9, {}, metal::mkfloat3(0.0f), 1.0f};
    }
    metal::float4 _e98 = vehiclePaint_x(_e87.y, vehicleColors, _buffer_sizes);
    CityHit _e99 = surface_hit_x(d_9, r, _e98);
    metal::float3 n_29 = _e99.face;
    metal::float3 paint_1 = _e98.xyz;
    float _e104 = sat_x(-(metal::dot(r, n_29)));
    float edge_2 = metal::pow(1.0f - _e104, 4.0f);
    float _e111 = sat_x(metal::dot(metal::reflect(r, n_29), sun_1));
    float gloss = metal::pow(_e111, 76.0f);
    metal::float3 _e118 = sunColor_x(g);
    float _e120 = sat_x(metal::dot(n_29, sun_1));
    metal::float3 _e124 = horizon_x(g);
    metal::float3 _e131 = sunColor_x(g);
    color_3 = ((paint_1 * (metal::mkfloat3(0.19f, 0.245f, 0.31f) + (_e118 * _e120))) + (_e124 * (0.046f + (0.27f * edge_2)))) + (_e131 * gloss);
    float _e142 = sat_x(-(_e99.face.y));
    metal::float3 _e149 = color_3;
    color_3 = _e149 + (((paint_1 * metal::mkfloat3(0.047f, 0.098f, 0.135f)) * _e142) + metal::mkfloat3(0.009f, 0.023f, 0.032f));
    if (id_1 == 0u) {
        metal::float3 p_68 = o + (r * d_9);

        float radial = metal::max(metal::abs(metal::abs(p_68.x) - 0.925), metal::abs(p_68.y) * 2.78);


        if ((p_68.z > 6.29) && (p_68.z < 6.81) && (radial < 0.66)) {
            float _e222 = g.power.z;
            metal::float3 _e226 = color_3;
            color_3 = _e226 + (metal::mkfloat3(1.0f, 0.237f, 0.046f) * (2.15f * _e222));
        }
    }
    metal::float3 _e228 = color_3;
    return Bounce {d_9, {}, _e228, 1.0f};
}

Bounce flying_x(
    metal::float3 p_16,
    metal::float3 r_1,
    Bounce hit_1,
    const Globals& g,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    const _mslBufferSizes& _buffer_sizes
) {
    Bounce best_2 = {};
    uint id_2 = 0u;
    metal::float3 a_6 = {};
    metal::float3 b_1 = {};
    metal::float3 l = {};
    best_2 = hit_1;
    metal::float4 _e6 = g.origin;
    metal::float3 diff = p_16 - _e6.xyz;
    float _e13 = best_2.d;
    metal::float3 near = diff + (r_1 * metal::clamp(-(metal::dot(diff, r_1)), 0.0f, _e13));

    if (metal::dot(near, near) >= (128.0)) {
        Bounce _e28 = best_2;
        return _e28;
    }
    metal::float4 _e32 = g.body[0];
    metal::float4 _e37 = g.body[1];
    metal::float4 _e42 = g.body[2];
    metal::float3x3 inv_2 = metal::transpose(metal::mkfloat3x3(_e32.xyz, _e37.xyz, _e42.xyz));
    bool loop_init_3 = true;
    while(true) {
        if (!loop_init_3) {
            uint _e112 = id_2;
            id_2 = _e112 + 1u;
        }
        loop_init_3 = false;
        uint _e48 = id_2;
        if (_e48 < 3u) {
        } else {
            break;
        }
        {
            a_6 = inv_2 * diff;
            b_1 = inv_2 * r_1;
            metal::float4 _e57 = g.sun;
            l = inv_2 * _e57.xyz;
            uint _e61 = id_2;
            uint _e64 = id_2;
            if ((_e61 == 1u) || (_e64 == 2u)) {
                uint _e70 = id_2;
                float _e74 = g.tail[_e70 - 1u];
                float angle_1 = -(_e74);
                float _e77 = a_6.x;
                metal::float3 _e78 = a_6;
                metal::float4 _e82 = g.tail;
                metal::float2 _e85 = rotate_x(_e78.yz - _e82.zw, angle_1);
                metal::float4 _e88 = g.tail;
                a_6 = metal::mkfloat3(_e77, _e85 + _e88.zw);
                float _e93 = b_1.x;
                metal::float3 _e94 = b_1;
                metal::float2 _e96 = rotate_x(_e94.yz, angle_1);
                b_1 = metal::mkfloat3(_e93, _e96);
                float _e99 = l.x;
                metal::float3 _e100 = l;
                metal::float2 _e102 = rotate_x(_e100.yz, angle_1);
                l = metal::mkfloat3(_e99, _e102);
            }
            uint _e104 = id_2;
            metal::float3 _e105 = a_6;
            metal::float3 _e106 = b_1;
            metal::float3 _e107 = l;
            Bounce _e108 = best_2;
            Bounce _e110 = air_intersection_x(_e104, _e105, _e106, _e107, _e108, false, g, vehicleColors, nativeVehicle, _buffer_sizes);
            best_2 = _e110;
        }
        LOOP_IS_BOUNDED
    }
    Bounce _e114 = best_2;
    return _e114;
}

metal::float2 nativeAny_x(
    metal::float3 rayStart_1,
    metal::float3 rayVector_1,
    float rayBound_1,
    float rayBias_1,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_1;
    r.direction = rayVector_1;
    r.min_distance = rayBias_1;
    r.max_distance = metal::max(rayBound_1, rayBias_1 + 0.001f);
    intersector<triangle_data> tracer;
    tracer.accept_any_intersection(true);
    auto hit = tracer.intersect(r, nativeScene);
    if (hit.type == intersection_type::none) return metal::mkfloat2(rayBound_1, -1.0f);
    return metal::mkfloat2(hit.distance, float(hit.primitive_id));
}

metal::float2 nativeHit_x(
    metal::float3 rayStart_2,
    metal::float3 rayVector_2,
    float rayBound_2,
    float rayBias_2,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_2;
    r.direction = rayVector_2;
    r.min_distance = rayBias_2;
    r.max_distance = metal::max(rayBound_2, rayBias_2 + 0.001f);
    intersector<triangle_data> tracer;
    auto hit = tracer.intersect(r, nativeScene);
    if (hit.type == intersection_type::none) return metal::mkfloat2(rayBound_2, -1.0f);
    return metal::mkfloat2(hit.distance, float(hit.primitive_id));
}

__attribute__((noinline)) metal::float2 reflectedHit_x(
    metal::float3 rayStart_3,
    metal::float3 rayVector_3,
    float rayBound_3,
    float rayBias_3,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {    // A closest opaque hit may choose either face of a coplanar pair.
    // Keep hardware traversal, but order its triangle candidates by distance
    // then by the immutable index into this snapshot's surface table.
    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_3;
    r.direction = rayVector_3;
    r.min_distance = rayBias_3;
    r.max_distance = metal::max(rayBound_3, rayBias_3 + 0.001f);
    intersector<triangle_data> opaque;
    auto hit = opaque.intersect(r, nativeScene);
    if (hit.type == intersection_type::none) return metal::mkfloat2(rayBound_3, -1.0f);
    r.min_distance = metal::max(rayBias_3, hit.distance - 0.002f);
    r.max_distance = metal::min(r.max_distance, hit.distance + 0.002f);
    intersection_params params;
    params.assume_geometry_type(geometry_type::triangle);
    params.force_opacity(forced_opacity::non_opaque);
    intersection_query<triangle_data> query;
    query.reset(r, nativeScene, params);
    float closest = hit.distance;
    uint index = hit.primitive_id;
    // Committing a hit could prune equal-distance candidates.
    while (query.next()) {
        float distance = query.get_candidate_triangle_distance();
        uint candidate = query.get_candidate_primitive_id();
        if (distance < closest || (distance == closest && candidate < index)) {
            closest = distance;
            index = candidate;
        }
    }
    return metal::mkfloat2(closest, float(index));
}

metal::float4 material_x(
    float index_2,
    const metal::float4* surfaceColors,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float4 _e4 = surfaceColors[static_cast<uint>(index_2)];
    return _e4;
}

CityHit city_query_x(
    metal::float3 p_17,
    metal::float3 ray_3,
    float limit_2,
    bool shadow,
    const Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    const _mslBufferSizes& _buffer_sizes
) {
    CityHit miss = CityHit {limit_2, {}, metal::mkfloat3(0.0f), metal::mkfloat4(0.0f)};
    float _e12 = g.optics.x;
    if (_e12 < 0.5f) {
        return miss;
    }
    if (shadow) {
        metal::float2 _e16 = nativeAny_x(p_17, ray_3, limit_2, 0.58f, nativeScene);
        if (_e16.y < 0.0f) {
            return miss;
        }
        if (_e16.x <= (0.84f * limit_2)) {
            return CityHit {_e16.x, {}, metal::mkfloat3(0.0f), metal::mkfloat4(0.0f)};
        }
        metal::float2 _e31 = nativeHit_x(p_17, ray_3, limit_2, 0.58f, nativeScene);
        return CityHit {_e31.x, {}, metal::mkfloat3(0.0f), metal::mkfloat4(0.0f)};
    }
    metal::float2 _e39 = reflectedHit_x(p_17, ray_3, limit_2, 0.11f, nativeScene);
    if (_e39.y < 0.0f) {
        return miss;
    }
    metal::float4 _e44 = material_x(_e39.y, surfaceColors, _buffer_sizes);
    if (_e44.w < 0.5f) {
        return miss;
    }
    CityHit _e49 = surface_hit_x(_e39.x, ray_3, _e44);
    return _e49;
}

CityHit city_ray_x(
    metal::float3 p_18,
    metal::float3 ray_4,
    float limit_3,
    const Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    const _mslBufferSizes& _buffer_sizes
) {
    CityHit _e4 = city_query_x(p_18, ray_4, limit_3, false, g, nativeScene, surfaceColors, _buffer_sizes);
    return _e4;
}

metal::float3 building_light_x(
    metal::float3 o_1,
    metal::float3 ray_5,
    CityHit hit_2,
    float fp,
    float dist_2,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    metal::float3 result = {};
    metal::float3 q_14 = o_1 + (ray_5 * hit_2.d);
    metal::float4 _e11 = g.sun;
    float _e14 = sat_x(metal::dot(hit_2.face, _e11.xyz));
    bool _e16 = sunset_x(g);
    float sun_4 = _e16 ? 0.0f : _e14;
    metal::float3 _e26 = sunColor_x(g);
    metal::float3 wall_1 = hit_2.color.xyz * (metal::mkfloat3(0.135f, 0.167f, 0.215f) + ((0.95f * sun_4) * _e26));
    if (hit_2.color.w < 0.0f) {
        return wall_1;
    }
    result = wall_1;
    if (metal::abs(hit_2.face.y) < 0.5f) {
        metal::float2 uv_10 = metal::mkfloat2(metal::dot(q_14.xz, metal::mkfloat2(hit_2.face.z, -(hit_2.face.x))), q_14.y) / metal::mkfloat2(3.4f, 3.65f);
        metal::float2 window = metal::abs(metal::fract(uv_10) - metal::mkfloat2(0.5f));
        metal::float2 band_1 = metal::mkfloat2(1.0f) - metal::smoothstep(metal::mkfloat2(0.245f, 0.232f), metal::mkfloat2(0.351f, 0.37f), window);
        if ((hit_2.color.w >= 1.0f) && (hit_2.color.w <= 5.0f)) {
            metal::float3 finish_1 = (hit_2.color.w == 3.0f) ? metal::mkfloat3(0.293f, 0.124f, 0.073f) : metal::mkfloat3(0.35f, 0.323f, 0.275f);
            metal::float3 _e97 = sunColor_x(g);
            result = metal::mix(wall_1, finish_1 * (metal::mkfloat3(0.15f, 0.167f, 0.215f) + ((0.95f * sun_4) * _e97)), 0.64f);
        }
        float filtered = metal::mix(band_1.x * band_1.y, 0.35f, metal::smoothstep(0.48f, 2.7f, fp * (1.0f + (hit_2.d / metal::max(12.0f, dist_2)))));
        metal::float3 _e124 = sky_from_x(q_14, metal::reflect(ray_5, hit_2.face), g, noise_tex, repeat_samp, twilight_map);
        metal::float3 glazing = metal::mkfloat3(0.022f, 0.048f, 0.072f) + (_e124 * 0.19f);
        metal::float3 _e128 = result;
        result = metal::mix(_e128, glazing, filtered * ((hit_2.color.w > 0.0f) ? 0.91f : 0.51f));
    } else {
        result = metal::mix(wall_1, metal::mkfloat3(0.21f, 0.236f, 0.247f) * (0.29f + (0.69f * sun_4)), 0.51f);
    }
    float _e154 = g.climate.x;
    float haze_3 = metal::exp(-(hit_2.d) * (0.00075f + (0.0006f * _e154)));
    metal::float3 _e161 = horizon_x(g);
    metal::float3 _e162 = result;
    return metal::mix(_e161, _e162, haze_3);
}

metal::float2 reliefHit_x(
    metal::float3 rayStart_4,
    metal::float3 rayVector_4,
    float rayBound_4,
    float rayBias_4,
    metal::raytracing::primitive_acceleration_structure nativeRelief
) {    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_4;
    r.direction = rayVector_4;
    r.min_distance = rayBias_4;
    r.max_distance = metal::max(rayBound_4, rayBias_4 + 0.001f);
    intersector<triangle_data> tracer;
    auto hit = tracer.intersect(r, nativeRelief);
    if (hit.type == intersection_type::none) return metal::mkfloat2(rayBound_4, -1.0f);
    return metal::mkfloat2(hit.distance, float(hit.primitive_id));
}

Bounce terrainReturn_x(
    metal::float3 p_19,
    metal::float3 r_2,
    float hi,
    bool water,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> ridge_mask
) {
    float sun_2 = {};
    metal::float3 shade = {};
    metal::float3 h_4 = p_19 + (hi * r_2);
    float _e7 = bed_x(h_4.xz, height_tex);
    metal::float2 step = metal::mkfloat2(16.0f, 0.0f);
    float _e13 = bed_x(h_4.xz + step, height_tex);
    float _e16 = bed_x(h_4.xz - step, height_tex);
    float dx = _e13 - _e16;
    float _e21 = bed_x(h_4.xz + step.yx, height_tex);
    float _e25 = bed_x(h_4.xz - step.yx, height_tex);
    float dz = _e21 - _e25;
    metal::float3 n_30 = metal::normalize(metal::mkfloat3(-(dx), 32.0f, -(dz)));
    float rock_1 = metal::smoothstep(0.1f, 0.58f, 1.0f - n_30.y);
    float _e41 = noise_x(h_4.xz * 0.0059f, noise_tex, repeat_samp);
    float _e45 = noise_x(h_4.xz * 0.023f, noise_tex, repeat_samp);
    float variation_1 = _e41 + (0.46f * _e45);
    float _e50 = snow_coverage_x(h_4.xz, _e7, noise_tex, repeat_samp);
    metal::float3 _e54 = slope_albedo_x(h_4.xz, metal::min(970.0f, _e7), noise_tex, repeat_samp);
    metal::float3 albedo_3 = metal::mix(metal::mix(_e54, metal::mkfloat3(0.173f, 0.162f, 0.161f), rock_1), metal::mkfloat3(0.73f, 0.81f, 0.87f), _e50);
    metal::float4 _e67 = g.sun;
    float _e70 = sat_x(metal::dot(n_30, _e67.xyz));
    bool _e72 = no_direct_sun_x(g);
    sun_2 = _e72 ? 0.0f : _e70;
    bool _e76 = period_has_x(PERIOD_SUNSET_RIDGES, g);
    float _e78 = sun_2;
    if ((water && _e76) && (_e78 > 0.0f)) {
        metal::float2 dim_1 = metal::cv<metal::float2>(metal::mkuint2(ridge_mask.get_width(), ridge_mask.get_height()));
        metal::float2 uv_11 = ((metal::clamp((h_4.xz / metal::mkfloat2(49152.0f)) + metal::mkfloat2(0.5f), metal::mkfloat2(0.0f), metal::mkfloat2(1.0f)) * (dim_1 - metal::mkfloat2(1.0f))) + metal::mkfloat2(0.5f)) / dim_1;
        metal::float4 _e108 = ridge_mask.sample(repeat_samp, uv_11, metal::level(0.0f));
        float _e114 = sun_2;
        sun_2 = _e114 * (1.0f - (0.97f * _e108.x));
    }
    metal::float3 _e120 = sunColor_x(g);
    float _e121 = sun_2;
    shade = (albedo_3 * (metal::mkfloat3(0.145f, 0.194f, 0.25f) + (_e120 * _e121))) * (0.73f + (0.39f * variation_1));
    if (_e7 < 0.2f) {
        metal::float3 _e137 = horizon_x(g);
        float _e140 = sat_x(-(r_2.y));
        shade = metal::mix(metal::mkfloat3(0.015f, 0.079f, 0.109f), _e137, 0.29f * metal::pow(1.0f - _e140, 3.0f));
    }
    float urban = 1.0f - metal::smoothstep(0.71f, 1.22f, metal::length((h_4.xz - metal::mkfloat2(2160.0f, -2430.0f)) / metal::mkfloat2(1730.0f, 3370.0f)));
    if (((_e7 > 0.2f) && (_e7 < 90.0f)) && (urban > 0.0f)) {
        float _e174 = noise_x(h_4.xz * 0.013f, noise_tex, repeat_samp);
        float _e178 = noise_x(h_4.xz * 0.09f, noise_tex, repeat_samp);
        float block = _e174 + (0.38f * _e178);
        metal::float3 paving = metal::mix(metal::mkfloat3(0.071f, 0.117f, 0.104f), metal::mkfloat3(0.262f, 0.269f, 0.271f), metal::smoothstep(0.24f, 0.66f, block));
        metal::float3 _e194 = shade;
        float _e195 = sun_2;
        shade = metal::mix(_e194, paving * (0.31f + (0.61f * _e195)), urban);
    }
    float _e206 = g.climate.x;
    float haze_4 = metal::exp(-(hi) * (0.000092f + (0.00024f * _e206)));
    metal::float3 _e213 = horizon_x(g);
    metal::float3 _e214 = shade;
    return Bounce {hi, {}, metal::mix(_e213, _e214, haze_4), 1.0f - metal::smoothstep(8200.0f, 12600.0f, hi)};
}

Bounce scene_ray_x(
    metal::float3 p_20,
    metal::float3 r_3,
    float fp_1,
    float dist_3,
    bool water_1,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    Bounce hit_3 = Bounce {12600.0f, {}, metal::mkfloat3(0.0f), 0.0f};
    float _e14 = g.optics.x;
    if (_e14 < 0.5f) {
        Bounce _e17 = hit_3;
        return _e17;
    }
    float _e21 = g.canopy_origin.z;
    if (_e21 < 0.5f) {
        Bounce _e24 = hit_3;
        Bounce _e25 = flying_x(p_20, r_3, _e24, g, vehicleColors, nativeVehicle, _buffer_sizes);
        hit_3 = _e25;
    }
    float reach_5 = metal::mix(500.0f, 1100.0f, 1.0f - metal::smoothstep(650.0f, 2450.0f, dist_3));
    if (!(water_1) || (metal::abs(p_20.z) < 7750.0f)) {
        float _e41 = hit_3.d;
        float limit_6 = metal::min(reach_5, _e41);
        CityHit _e43 = city_ray_x(p_20, r_3, limit_6, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e43.d < limit_6) {
            metal::float3 _e47 = building_light_x(p_20, r_3, _e43, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
            hit_3 = Bounce {_e43.d, {}, _e47, 1.0f - metal::smoothstep(0.8f * reach_5, reach_5, _e43.d)};
        }
    }
    float _e65 = hit_3.d;
    if (((r_3.y <= 0.78f) && (!(water_1) || (r_3.y > 0.0f))) && (_e65 > 6.0f)) {
        float _e70 = hit_3.d;
        metal::float2 _e72 = reliefHit_x(p_20, r_3, _e70, 6.0f, nativeRelief);
        if ((_e72.y >= 0.0f) && (!(water_1) || ((p_20.y + (_e72.x * r_3.y)) > (p_20.y + 0.26f)))) {
            Bounce _e89 = terrainReturn_x(p_20, r_3, _e72.x, water_1, g, noise_tex, repeat_samp, height_tex, ridge_mask);
            hit_3 = _e89;
        }
    }
    float _e95 = g.atmosphere.x;
    float _e102 = g.atmosphere.x;
    float extinction_1 = (_e102 > 0.0f) ? (3.912f / metal::max(1.0f, _e95)) : 0.000035f;
    float _e108 = hit_3.d;
    float _e112 = hit_3.weight;
    hit_3.weight = _e112 * metal::exp(-(_e108) * extinction_1);
    Bounce _e114 = hit_3;
    return _e114;
}

metal::float3 water_radiance_x(
    metal::float3 p_21,
    metal::float3 r_4,
    float dist_4,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 _e9 = sky_from_x(p_21, metal::mkfloat3(r_4.x, metal::max(0.018f, r_4.y), r_4.z), g, noise_tex, repeat_samp, twilight_map);
    float _e13 = g.optics.x;
    float _e19 = g.origin.w;
    if ((((_e13 < 0.5f) || (_e19 > 0.5f)) || (dist_4 >= 3900.0f)) || (r_4.y <= 0.0f)) {
        return _e9;
    }
    Bounce _e38 = scene_ray_x(p_21 + metal::mkfloat3(0.0f, 0.04f, 0.0f), r_4, dist_4 * 0.001f, dist_4, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    return metal::mix(_e9, _e38.rgb, _e38.weight * (1.0f - metal::smoothstep(2350.0f, 3900.0f, dist_4)));
}

float flight_sun_x(
    metal::float3 local_2,
    const Globals& g,
    metal::depth2d<float, metal::access::sample> shadow_tex,
    metal::sampler shadow_sampler
) {
    float blocked_1 = 0.0f;
    uint i_10 = 0u;
    float _e4 = g.canopy_origin.z;
    bool _e7 = no_direct_sun_x(g);
    if ((_e4 > 0.5f) || _e7) {
        return 1.0f;
    }
    metal::float4 _e12 = g.sun;
    metal::float3 sun_5 = _e12.xyz;
    float depth_3 = -(metal::dot(local_2, sun_5));
    metal::float3 radial_1 = local_2 + (depth_3 * sun_5);
    float _e28 = sq_x(12.0f + (depth_3 * 0.00465f));
    if (((depth_3 < -12.0f) || (depth_3 > 2200.0f)) || (metal::dot(radial_1, radial_1) > _e28)) {
        return 1.0f;
    }
    metal::float4x4 _e34 = g.light;
    metal::float4 v_27 = _e34 * metal::mkfloat4(local_2, 1.0f);
    metal::float2 uv_13 = (v_27.xy * metal::mkfloat2(0.5f, -0.5f)) + metal::mkfloat2(0.5f);
    float _e52 = g.controls.w;
    float _e59 = g.power.w;
    float _e67 = g.flap.w;
    float landing = (_e67 < 0.5f) ? (metal::smoothstep(0.9f, 0.995f, _e52) * (1.0f - metal::smoothstep(4.0f, 12.0f, _e59))) : 0.0f;
    float spread = landing * (1.0f - metal::smoothstep(35.0f, 65.0f, depth_3));
    metal::float2 texel = metal::mkfloat2(1.0f) / metal::cv<metal::float2>(metal::mkuint2(shadow_tex.get_width(), shadow_tex.get_height()));
    float baseRadius = metal::clamp((depth_3 * 0.00465f) / 24.0f, 0.00093f, 0.135f);
    metal::float2 foot_2 = texel * metal::mix(0.73f, 1.42f, metal::smoothstep(1.0f, 9.0f, depth_3));
    metal::float2 discRadius = metal::mkfloat2(metal::clamp((depth_3 * 0.00465f) / 24.0f, 0.0f, 0.135f));
    metal::float2 radius_1 = metal::mix(metal::mkfloat2(baseRadius), metal::max(foot_2, discRadius), spread);
    float z = v_27.z - metal::mix(0.000037f, (texel.y < 0.001f) ? 0.000008f : 0.000037f, spread);
    float _e123 = g.optics.x;
    if (_e123 < 0.0f) {
        if (metal::any(metal::abs(uv_13 - metal::mkfloat2(0.5f)) >= metal::mkfloat2(0.499f))) {
            return 1.0f;
        }
        float _e137 = shadow_tex.sample_compare(site(1,shadow_sampler), uv_13, z, metal::level(0.0f));
        return metal::mix(_e137, 1.0f, metal::smoothstep(300.0f, 640.0f, depth_3));
    }
    uint count_2 = ((depth_3 > 65.0f) || (spread > 0.0f)) ? 9u : 5u;
    bool loop_init_4 = true;
    while(true) {
        if (!loop_init_4) {
            uint _e202 = i_10;
            i_10 = _e202 + 1u;
        }
        loop_init_4 = false;
        uint _e153 = i_10;
        if (_e153 < count_2) {
        } else {
            break;
        }
        {
            type_18 disc_1 = type_18 {metal::mkfloat2(0.0f), metal::mkfloat2(0.66f, 0.22f), metal::mkfloat2(-0.66f, -0.22f), metal::mkfloat2(-0.22f, 0.66f), metal::mkfloat2(0.22f, -0.66f), metal::mkfloat2(0.44f, 0.77f), metal::mkfloat2(-0.44f, -0.77f), metal::mkfloat2(-0.77f, 0.44f), metal::mkfloat2(0.77f, -0.44f)};
            uint _e182 = i_10;
            metal::float2 tap = uv_13 + (disc_1.inner[_e182] * radius_1);
            if (metal::all(metal::abs(tap - metal::mkfloat2(0.5f)) < metal::mkfloat2(0.499f))) {
                float _e196 = shadow_tex.sample_compare(site(2,shadow_sampler), tap, z, metal::level(0.0f));
                float _e199 = blocked_1;
                blocked_1 = _e199 + (1.0f - _e196);
            }
        }
        LOOP_IS_BOUNDED
    }
    float _e204 = blocked_1;
    return 1.0f - ((_e204 / static_cast<float>(count_2)) * (1.0f - metal::smoothstep(640.0f, 2200.0f, depth_3)));
}

float town_sun_x(
    metal::float3 p_24,
    float dist_5,
    const Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    bool _e2 = no_direct_sun_x(g);
    if (_e2) {
        return 1.0f;
    }
    if ((dist_5 > 3250.0f) || metal::any(metal::abs(p_24.xz) >= metal::mkfloat2(24576.0f))) {
        return 1.0f;
    }
    metal::uint2 cell_1 = metal::cv<metal::uint2>((p_24.xz + metal::mkfloat2(24576.0f)) / metal::mkfloat2(64.0f));
    float _e30 = blocks[cell_1.x + (768u * cell_1.y)].z;
    uint limits = static_cast<uint>(_e30);
    float _e39 = g.sun.w;
    uint packed_1 = (_e39 > 0.5f) ? (limits & 4095u) : (limits >> 12u);
    if (p_24.y >= (static_cast<float>(packed_1) - 8.0f)) {
        return 1.0f;
    }
    metal::float4 _e57 = g.sun;
    CityHit _e60 = city_query_x(p_24 + metal::mkfloat3(0.0f, 0.12f, 0.0f), _e57.xyz, 1150.0f, true, g, nativeScene, surfaceColors, _buffer_sizes);
    return 1.0f - ((0.94f * (1.0f - metal::smoothstep(0.84f * 1150.0f, 1150.0f, _e60.d))) * (1.0f - metal::smoothstep(2250.0f, 3250.0f, dist_5)));
}

metal::float4 leaf_space_x(
    metal::float3 p_25,
    const Globals& g
) {
    metal::float4 _e3 = g.sun;
    metal::float3 sun_6 = _e3.xyz;
    metal::float3 right_1 = metal::normalize(metal::cross(sun_6, metal::mkfloat3(0.0f, 1.0f, 0.0f)));
    metal::float3 up = metal::cross(right_1, sun_6);
    metal::float3 q_15 = metal::mkfloat3(metal::dot(right_1, p_25), metal::dot(up, p_25), metal::dot(sun_6, p_25));
    metal::float4 _e18 = g.leaf_center;
    metal::float3 delta_1 = q_15 - _e18.xyz;
    return metal::mkfloat4(delta_1.xy / metal::mkfloat2(768.0f), 0.5f - (delta_1.z / 4096.0f), 1.0f);
}

float canopy_visibility_x(
    metal::float3 p_26,
    float dist_6,
    metal::float3 owner,
    const Globals& g,
    metal::sampler shadow_sampler,
    metal::depth2d<float, metal::access::sample> leafDepth
) {
    float _e6 = g.optics.x;
    float _e19 = g.origin.w;
    bool _e23 = no_direct_sun_x(g);
    if (((((_e6 < 0.0f) || (dist_6 >= 620.0f)) || (p_26.y > 1450.0f)) || (_e19 > 0.5f)) || _e23) {
        return 1.0f;
    }
    metal::float4 _e26 = leaf_space_x(p_26, g);
    metal::float2 uv_14 = (_e26.xy * metal::mkfloat2(0.5f, -0.5f)) + metal::mkfloat2(0.5f);
    bool tree = owner.x < 100000.0f;
    float bias = tree ? metal::clamp(metal::abs(p_26.y - owner.y) * 0.64f, 1.25f, 9.0f) : 0.35f;
    float light_4 = leafDepth.sample_compare(site(3,shadow_sampler), uv_14, _e26.z - (bias / 4096.0f), metal::level(0.0f));
    return 1.0f - (((tree ? 0.53f : 0.82f) * (1.0f - light_4)) * (1.0f - metal::smoothstep(360.0f, 620.0f, dist_6)));
}

metal::float3 street_contact_x(
    metal::float3 p_29,
    float dist_7,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    float visibility = 1.0f;
    float paved = 0.0f;
    float planted = 0.0f;
    uint j_1 = 0u;
    if (((dist_7 > 2400.0f) || (p_29.y > 126.0f)) || metal::any(metal::abs(p_29.xz) >= metal::mkfloat2(24576.0f))) {
        return metal::mkfloat3(1.0f, 0.0f, 0.0f);
    }
    metal::uint2 tile_2 = metal::cv<metal::uint2>((p_29.xz + metal::mkfloat2(24576.0f)) / metal::mkfloat2(64.0f));
    metal::float4 h_6 = blocks[tile_2.x + (768u * tile_2.y)];
    bool loop_init_6 = true;
    while(true) {
        if (!loop_init_6) {
            uint _e183 = j_1;
            j_1 = _e183 + 1u;
        }
        loop_init_6 = false;
        uint _e43 = j_1;
        if (_e43 < static_cast<uint>(h_6.y)) {
        } else {
            break;
        }
        {
            uint _e50 = j_1;
            uint index_3 = static_cast<uint>(h_6.x) + (3u * _e50);
            metal::float4 b_7 = blocks[index_3];
            float _e61 = blocks[index_3 + 2u].w;
            if (_e61 < 0.0f) {
                continue;
            }
            metal::float4 halfSize = blocks[index_3 + 1u];
            metal::float2 u_6 = metal::mkfloat2(b_7.w, halfSize.w);
            metal::float2 q_16 = p_29.xz - b_7.xz;
            metal::float2 along = metal::mkfloat2(metal::dot(q_16, u_6), metal::dot(q_16, metal::mkfloat2(-(u_6.y), u_6.x)));
            metal::float2 gap = metal::max(metal::abs(along) - halfSize.xz, metal::mkfloat2(0.0f));
            float above_1 = (p_29.y - b_7.y) - halfSize.y;
            float below = (b_7.y - halfSize.y) - p_29.y;
            float weight = (1.0f - metal::smoothstep(0.0f, 1.2f, above_1)) * (1.0f - metal::smoothstep(1.0f, 4.0f, below));
            float edge_3 = metal::max(gap.x, gap.y);
            float key = metal::fract(metal::dot(b_7.xz, metal::mkfloat2(0.1721f, 0.2941f)));
            float apron = ((halfSize.y > 6.0f) || (metal::min(halfSize.x, halfSize.z) > 10.0f)) ? (3.85f + (key * 0.78f)) : (1.22f + (key * 0.94f));
            float path_1 = (1.0f - metal::smoothstep(apron - 0.25f, apron + 0.31f, edge_3)) * weight;
            float _e144 = paved;
            paved = metal::max(_e144, path_1);
            float width_1 = 2.46f + (key * 0.97f);
            float garden = (1.0f - metal::smoothstep(width_1 - 0.38f, width_1, edge_3)) * weight;
            float _e156 = planted;
            planted = metal::max(_e156, garden * (0.52f + (0.48f * key)));
            float reach_8 = metal::clamp(halfSize.y * 0.49f, 1.65f, 4.99f);
            float _e169 = visibility;
            float _e174 = sat_x(metal::length(gap) / reach_8);
            float _e177 = sq_x(1.0f - _e174);
            visibility = metal::min(_e169, 1.0f - ((0.61f * weight) * _e177));
        }
        LOOP_IS_BOUNDED
    }
    float _e185 = visibility;
    float _e186 = paved;
    float _e187 = planted;
    return metal::mix(metal::mkfloat3(_e185, _e186, _e187), metal::mkfloat3(1.0f, 0.0f, 0.0f), metal::smoothstep(1480.0f, 2400.0f, dist_7));
}

metal::float3 city_reflection_x(
    metal::float3 p_30,
    metal::float3 n_8,
    metal::float3 ray_6,
    float fp_2,
    metal::float3 background,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float4 _e7 = g.origin;
    metal::float4 _e12 = g.eye;
    float dist_15 = metal::length((p_30 - _e7.xyz) - _e12.xyz);
    float _e19 = g.optics.x;
    float _e25 = g.origin.w;
    if (((_e19 < 0.5f) || (_e25 > 0.5f)) || (dist_15 >= 3200.0f)) {
        return background;
    }
    metal::float3 o_3 = p_30 + (((metal::dot(n_8, ray_6) > 0.0f) ? n_8 : -(n_8)) * 0.11f);
    Bounce _e41 = scene_ray_x(o_3, ray_6, fp_2, dist_15, false, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    return metal::mix(background, _e41.rgb, _e41.weight * (1.0f - metal::smoothstep(2350.0f, 3200.0f, dist_15)));
}

metal::float2 reliefAny_x(
    metal::float3 rayStart_5,
    metal::float3 rayVector_5,
    float rayBound_5,
    float rayBias_5,
    metal::raytracing::primitive_acceleration_structure nativeRelief
) {    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_5;
    r.direction = rayVector_5;
    r.min_distance = rayBias_5;
    r.max_distance = metal::max(rayBound_5, rayBias_5 + 0.001f);
    intersector<triangle_data> tracer;
    tracer.accept_any_intersection(true);
    auto hit = tracer.intersect(r, nativeRelief);
    if (hit.type == intersection_type::none) return metal::mkfloat2(rayBound_5, -1.0f);
    return metal::mkfloat2(hit.distance, float(hit.primitive_id));
}

float ridge_eclipse_x(
    metal::float3 p_32,
    const Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    bool _e1 = no_direct_sun_x(g);
    float _e5 = g.optics.x;
    bool _e8 = sunset_x(g);
    if (_e1 || ((_e5 < 0.0f) && !(_e8))) {
        return 0.0f;
    }
    bool _e13 = sunset_x(g);
    if (!(_e13)) {
        metal::int2 cell_2 = metal::cv<metal::int2>(metal::floor((p_32.xz + metal::mkfloat2(2048.0f, 7168.0f)) / metal::mkfloat2(64.0f)));
        if (metal::all(cell_2 >= metal::mkint2(0)) && metal::all(cell_2 < metal::mkint2(128))) {
            float _e38 = g.canopy_origin.x;
            metal::float4 h_7 = blocks[(static_cast<uint>(_e38) - 16384u) + static_cast<uint>(cell_2.x + (128 * cell_2.y))];
            float _e57 = g.sun.w;
            if (p_32.y >= ((_e57 > 0.5f) ? h_7.x : h_7.y)) {
                return 0.0f;
            }
        }
    }
    metal::float2 dim_3 = metal::cv<metal::float2>(metal::mkuint2(ridge_mask.get_width(), ridge_mask.get_height()));
    metal::float2 uv_16 = ((metal::clamp((p_32.xz / metal::mkfloat2(49152.0f)) + metal::mkfloat2(0.5f), metal::mkfloat2(0.0f), metal::mkfloat2(1.0f)) * (dim_3 - metal::mkfloat2(1.0f))) + metal::mkfloat2(0.5f)) / dim_3;
    metal::float4 _e89 = ridge_mask.sample(repeat_samp, uv_16, metal::level(0.0f));
    metal::float3 occlusion = _e89.xyz;
    float _e96 = g.sun.w;
    bool _e101 = sunset_x(g);
    return _e101 ? occlusion.x : ((_e96 > 0.5f) ? occlusion.y : occlusion.z);
}

float building_eclipse_x(
    metal::float3 p_33,
    const Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    float _e1 = ridge_eclipse_x(p_33, g, repeat_samp, ridge_mask, blocks, _buffer_sizes);
    float _e7 = g.optics.x;
    if ((_e1 <= 0.0f) || (_e7 < 0.5f)) {
        return _e1;
    }
    float _e14 = bed_x(p_33.xz, height_tex);
    float rise_1 = p_33.y - metal::max(0.0f, _e14);
    if (rise_1 <= 1.5f) {
        return _e1;
    }
    metal::float4 _e26 = g.sun;
    metal::float2 _e30 = reliefAny_x(p_33 + metal::mkfloat3(0.0f, 1.55f, 0.0f), _e26.xyz, 12741.0f, 16.0f, nativeRelief);
    float shadow_2 = (_e30.y >= 0.0f) ? 1.0f : 0.0f;
    return metal::mix(_e1, shadow_2, metal::smoothstep(1.5f, 7.5f, rise_1));
}

float crown_sun_x(
    metal::float3 p_34,
    float dist_8,
    const Globals& g,
    metal::sampler shadow_sampler,
    metal::depth2d<float, metal::access::sample> leafDepth
) {
    float _e4 = canopy_visibility_x(p_34, dist_8, metal::mkfloat3(1000000.0f), g, shadow_sampler, leafDepth);
    return _e4;
}

float detail_sun_x(
    metal::float3 p_35,
    float dist_9,
    const Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {
    bool _e2 = no_direct_sun_x(g);
    if (_e2) {
        return 1.0f;
    }
    float _e7 = g.optics.x;
    float _e16 = g.origin.w;
    if (((_e7 < 0.5f) || (dist_9 > 1650.0f)) || (_e16 > 0.5f)) {
        return 1.0f;
    }
    metal::float4 _e25 = g.pavement.inner[0];
    bool field_1 = metal::all(metal::abs(p_35.xz - _e25.xy) < metal::mkfloat2(850.0f, 2580.0f));
    bool inland_1 = (((p_35.x > 3500.0f) && (p_35.x < 10200.0f)) && (p_35.z < -500.0f)) && (p_35.z > -8600.0f);
    if (!(field_1) && !(inland_1)) {
        if ((p_35.y > 12.0f) || (p_35.y < -9.0f)) {
            return 1.0f;
        }
        metal::float2 q_17 = p_35.xz;
        if (!(((((metal::all(metal::abs(q_17 - metal::mkfloat2(3770.0f, 21620.0f)) < metal::mkfloat2(320.0f, 425.0f)) || metal::all(metal::abs(q_17 - metal::mkfloat2(1685.0f, 11210.0f)) < metal::mkfloat2(480.0f, 250.0f))) || metal::all(metal::abs(q_17 - metal::mkfloat2(3050.0f, 9196.0f)) < metal::mkfloat2(480.0f, 270.0f))) || metal::all(metal::abs(q_17 - metal::mkfloat2(-2165.0f, -4003.0f)) < metal::mkfloat2(520.0f, 300.0f))) || metal::all(metal::abs(q_17 - metal::mkfloat2(2175.0f, -8190.0f)) < metal::mkfloat2(490.0f, 490.0f))))) {
            return 1.0f;
        }
    }
    metal::float4 _e119 = g.sun;
    metal::float3 sun_7 = _e119.xyz;
    metal::float2 _e130 = nativeAny_x(p_35 + (sun_7 * 0.017f), sun_7, field_1 ? 495.0f : 190.0f, field_1 ? 0.58f : 0.07f, nativeScene);
    return 1.0f - ((0.97f * ((_e130.y >= 0.0f) ? 1.0f : 0.0f)) * (1.0f - metal::smoothstep(1180.0f, 1650.0f, dist_9)));
}

metal::float3 park_turf_x(
    metal::float2 p_37,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e5 = noise_x(p_37 * 0.012f, noise_tex, repeat_samp);
    float _e10 = noise_x((p_37 * 0.029f) + metal::mkfloat2(_e5 * 1.7f), noise_tex, repeat_samp);
    float _e13 = noise_x(p_37 * 0.13f, noise_tex, repeat_samp);
    float _e18 = noise_x(p_37 * 0.69f, noise_tex, repeat_samp);
    float _e24 = noise_x(p_37 * 2.7f, noise_tex, repeat_samp);
    float lawn = ((_e13 * 0.54f) + (_e18 * 0.31f)) + (0.15f * _e24);
    metal::float3 leaf_1 = metal::mix(metal::mkfloat3(0.031f, 0.071f, 0.021f), metal::mkfloat3(0.148f, 0.183f, 0.055f), metal::smoothstep(0.23f, 0.81f, _e10));
    return leaf_1 * (0.66f + (0.68f * lawn));
}

float curb_line_x(
    float distance,
    float half_width,
    float pixel
) {
    float radius_2 = metal::max(0.012f, pixel * 0.5f);
    float _e14 = sat_x(half_width / radius_2);
    return (1.0f - metal::smoothstep(half_width - radius_2, half_width + radius_2, metal::abs(distance))) * _e14;
}

metal::float3 district_road_x(
    float tag,
    metal::float3 a_7,
    metal::float3 p_39,
    float fp_4,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 tile = {};
    metal::float3 color_4 = {};
    float center_2 = {};
    float stripe = {};
    float _e7 = noise_x(p_39.xz * 0.43f, noise_tex, repeat_samp);
    float grain_1 = metal::mix(_e7, 0.5f, metal::smoothstep(0.6f, 2.0f, fp_4));
    float _e16 = noise_x(p_39.xz * 0.017f, noise_tex, repeat_samp);
    float near_1 = 1.0f - metal::smoothstep(0.4f, 1.8f, fp_4);
    metal::float2 st = a_7.xy;
    if (tag == 27.0f) {
        bool flagstone = a_7.z > 8.0f;
        bool promenade = a_7.z > 4.0f;
        bool brick = a_7.z < 2.6f;
        metal::float2 spacing = promenade ? (flagstone ? metal::mkfloat2(0.51f, 0.88f) : metal::mkfloat2(0.65f, 1.1f)) : (brick ? metal::mkfloat2(1.72f, 2.31f) : metal::mkfloat2(0.88f, 1.37f));
        tile = st * spacing;
        float _e53 = tile.y;
        float _e60 = tile.x;
        tile.x = _e60 + (0.5f * metal::fract(metal::floor(_e53) * 0.5f));
        metal::float2 _e62 = tile;
        metal::float2 seam = metal::abs(metal::fract(_e62) - metal::mkfloat2(0.5f));
        float _e72 = curb_line_x(metal::min(seam.x, seam.y), 0.027f, fp_4);
        float grout = 0.31f * _e72;
        float _e84 = curb_line_x((metal::abs(st.y) - (a_7.z * 0.5f)) - 0.13f, 0.13f, fp_4);
        if (metal::abs(a_7.z - 8.5f) < 0.01f) {
            float _e96 = curb_line_x(metal::abs(st.y) - 3.55f, 0.25f, fp_4);
            float _e102 = curb_line_x(metal::abs(st.y) - 3.05f, 0.07f, fp_4);
            float _e112 = curb_line_x(metal::fract(st.x / 11.0f) - 0.5f, 0.011f, fp_4 / 11.0f);
            metal::float3 stone_1 = metal::mix(metal::mkfloat3(0.441f, 0.453f, 0.435f), metal::mkfloat3(0.139f, 0.158f, 0.173f), _e96);
            return metal::mix(stone_1, metal::mkfloat3(0.58f, 0.341f, 0.175f), _e102) * (((0.91f + (0.16f * grain_1)) + (0.09f * _e16)) - (near_1 * (grout + (0.23f * _e112))));
        }
        metal::float3 paving_1 = promenade ? (flagstone ? metal::mkfloat3(0.506f, 0.437f, 0.326f) : metal::mkfloat3(0.425f, 0.43f, 0.414f)) : (brick ? metal::mkfloat3(0.36f, 0.235f, 0.172f) : metal::mkfloat3(0.446f, 0.423f, 0.361f));
        float _e168 = curb_line_x((metal::abs(st.y) - (a_7.z * 0.5f)) + 0.52f, 0.126f, fp_4);
        metal::float3 c_26 = paving_1 * (((0.87f + (0.18f * grain_1)) + (0.12f * _e16)) + (near_1 * ((0.16f * _e84) - grout)));
        return metal::mix(c_26, metal::mkfloat3(0.733f, 0.528f, 0.222f), (_e168 * near_1) * (promenade ? 0.79f : 0.19f));
    }
    float half_road = metal::max(1.0f, a_7.z * 0.5f) - 0.57f;
    bool minor = tag == 26.0f;
    bool avenue = a_7.z > 14.5f;
    float lane = avenue ? (half_road * 0.5f) : half_road;
    float lateral = metal::abs(st.y);
    float wheel = metal::abs(metal::fract(lateral / lane) - 0.5f) * lane;
    float _e221 = curb_line_x(wheel - metal::min(0.764f, 0.241f * lane), 0.26f, fp_4);
    float slope_2 = 1.0f - (0.168f * metal::smoothstep(half_road - 0.47f, half_road + 0.4f, lateral));
    bool quay = avenue && (a_7.z < 19.4f);
    bool narrow = a_7.z < 12.3f;
    bool bus = (a_7.z > 13.2f) && !(avenue);
    color_4 = minor ? metal::mkfloat3(0.173f, 0.175f, 0.171f) : metal::mkfloat3(0.122f, 0.138f, 0.152f);
    if (quay) {
        color_4 = metal::mkfloat3(0.132f, 0.142f, 0.145f);
    }
    if (narrow && !(minor)) {
        color_4 = metal::mkfloat3(0.152f, 0.144f, 0.126f);
    }
    if (minor) {
        metal::float2 cobble = metal::fract(st * metal::mkfloat2(1.87f, 2.45f));
        float _e276 = curb_line_x(metal::min(cobble.x, cobble.y), 0.057f, fp_4 * 2.0f);
        metal::float3 _e280 = color_4;
        color_4 = _e280 * (1.0f - ((near_1 * 0.29f) * _e276));
    }
    float _e286 = curb_line_x((lateral - half_road) + 0.21f, 0.18f, fp_4);
    float _e296 = curb_line_x(metal::fract(st.x / 27.0f) - 0.5f, 0.021f, fp_4 / 27.0f);
    metal::float3 _e304 = color_4;
    color_4 = _e304 * (1.0f - (_e286 * (0.12f + (0.45f * _e296))));
    if (bus || quay) {
        float bike = 1.0f - metal::smoothstep(1.35f, 1.6f, half_road - lateral);
        metal::float3 _e313 = color_4;
        color_4 = metal::mix(_e313, quay ? metal::mkfloat3(0.085f, 0.239f, 0.174f) : metal::mkfloat3(0.327f, 0.096f, 0.069f), 0.66f * bike);
    }
    float repair = 1.0f - metal::smoothstep(0.91f, 1.01f, metal::abs(metal::fract((st.x * 0.028f) + (0.009f * grain_1)) - 0.5f) * 2.0f);
    metal::float3 _e351 = color_4;
    color_4 = _e351 * (1.0f - (((0.115f * near_1) * repair) * metal::step(0.69f, _e16)));
    float _e361 = noise_x((st * metal::mkfloat2(0.041f, 0.76f)) + metal::mkfloat2(0.26f * _e16), noise_tex, repeat_samp);
    float _e370 = noise_x(metal::floor(st * metal::mkfloat2(0.054f, 0.34f)) + metal::mkfloat2(0.047f), noise_tex, repeat_samp);
    metal::float3 _e393 = color_4;
    color_4 = _e393 * (slope_2 * ((((0.73f + (0.31f * _e16)) + (0.18f * grain_1)) - (0.18f * _e221)) + (near_1 * ((0.16f * (_e361 - 0.5f)) + (0.19f * (_e370 - 0.5f))))));
    metal::float3 _e403 = color_4;
    color_4 = _e403 * (0.83f + (0.17f * metal::smoothstep(0.0f, 1.35f, half_road - lateral)));
    if (!(minor)) {
        float _e413 = curb_line_x(lateral - ((tag == 24.0f) ? 0.187f : 0.0f), 0.095f, fp_4);
        center_2 = _e413;
        float _e417 = curb_line_x(lateral - half_road, 0.113f, fp_4);
        stripe = _e417;
        if (avenue) {
            float _e421 = curb_line_x(lateral - lane, 0.096f, fp_4);
            float _e431 = curb_line_x(metal::fract(st.x / 8.4f) - 0.5f, 0.226f, fp_4 / 8.4f);
            float _e433 = stripe;
            stripe = _e433 + (_e421 * _e431);
        }
        if (tag == 28.0f) {
            center_2 = 0.0f;
            if (avenue) {
                metal::float3 _e438 = color_4;
                color_4 = metal::mix(_e438, metal::mkfloat3(0.31f, 0.145f, 0.088f), 0.38f);
            }
            float _e454 = curb_line_x(metal::fract(st.y / 1.188f) - 0.5f, 0.245f, fp_4 / 1.188f);
            float _e457 = curb_line_x(lateral, half_road - 0.22f, fp_4);
            stripe = _e454 * _e457;
        }
        if (narrow) {
            float _e468 = curb_line_x(metal::fract(st.x / 6.0f) - 0.5f, 0.23f, fp_4 / 6.0f);
            float _e469 = center_2;
            center_2 = _e469 * _e468;
        }
        if (quay || bus) {
            float _e476 = curb_line_x((lateral - half_road) + 1.5f, 0.086f, fp_4);
            float _e477 = stripe;
            stripe = _e477 + _e476;
        }
        float fresh = 0.72f + (0.16f * grain_1);
        metal::float3 _e483 = color_4;
        float _e488 = stripe;
        float _e490 = sat_x(_e488 * fresh);
        color_4 = metal::mix(_e483, metal::mkfloat3(0.94f, 0.94f, 0.86f), _e490);
        metal::float3 _e492 = color_4;
        float _e497 = center_2;
        color_4 = metal::mix(_e492, metal::mkfloat3(0.98f, 0.66f, 0.14f), _e497 * fresh);
    }
    metal::float3 _e500 = color_4;
    return _e500;
}

metal::float3 window_sky_x(
    metal::float3 p_40,
    metal::float3 dir_1,
    float exposure,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    metal::float4 _e5 = g.sun;
    float _e8 = sat_x(metal::dot(dir_1, _e5.xyz));
    float disc_2 = ((0.454f * metal::pow(_e8, 23.0f)) + (0.81f * metal::pow(_e8, 162.0f))) + (1.02f * metal::pow(_e8, 920.0f));
    metal::float3 _e25 = sky_from_x(p_40, dir_1, g, noise_tex, repeat_samp, twilight_map);
    metal::float3 _e26 = sunColor_x(g);
    float _e28 = sat_x(exposure);
    return metal::max(metal::mkfloat3(0.0f), _e25 - ((_e26 * disc_2) * (1.0f - _e28)));
}

float water_light_x(
    float exposure_1
) {
    return metal::mix(0.18f, 1.0f, metal::smoothstep(0.045f, 0.83f, exposure_1));
}

metal::float3 facade_glass_x(
    metal::float3 p_41,
    metal::float3 n_11,
    metal::float3 tint_3,
    float light,
    float fp_5,
    bool framed,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 environment = {};
    float ridge = -2.0f;
    int i_11 = 0;
    metal::float4 _e8 = g.origin;
    metal::float4 _e13 = g.eye;
    metal::float3 eyeRay = metal::normalize((p_41 - _e8.xyz) - _e13.xyz);
    metal::float3 ray_9 = metal::reflect(eyeRay, n_11);
    bool _e18 = no_direct_sun_x(g);
    metal::float4 _e21 = g.sun;
    float _e24 = sat_x(metal::dot(n_11, _e21.xyz));
    float exposure_2 = _e18 ? 0.0f : (light * _e24);
    metal::float3 _e28 = window_sky_x(p_41, ray_9, exposure_2, g, noise_tex, repeat_samp, twilight_map);
    environment = _e28;
    float _e33 = g.optics.x;
    bool _e40 = afterglow_x(g);
    if (((_e33 > 0.5f) && (ray_9.y > 0.025f)) && !(_e40)) {
        metal::float3 _e52 = wind_coord_x(p_41 + (ray_9 * metal::max(1.0f, (2450.0f - p_41.y) / ray_9.y)), g);
        float _e53 = mass_x(_e52, noise_tex, repeat_samp);
        metal::float3 _e54 = environment;
        float _e62 = g.sun.w;
        float _e73 = g.climate.x;
        environment = metal::mix(_e54, metal::mkfloat3(0.69f, 0.74f, 0.79f) * (0.44f + (0.56f * _e62)), 0.64f * metal::smoothstep(0.43f, 0.68f, _e53 + (0.035f * _e73)));
    }
    float blend_1 = metal::smoothstep(-0.04f, 0.06f, ray_9.y);
    float _e88 = g.optics.x;
    float _e94 = g.optics.x;
    float _e100 = g.origin.w;
    if ((_e88 >= 0.0f) && ((_e94 < 0.5f) || (_e100 > 0.5f))) {
        bool loop_init_7 = true;
        while(true) {
            if (!loop_init_7) {
                int _e135 = i_11;
                i_11 = _e135 + 1;
            }
            loop_init_7 = false;
            int _e109 = i_11;
            if (_e109 < 3) {
            } else {
                break;
            }
            {
                int _e116 = i_11;
                float d_10 = metal::mkfloat3(420.0f, 2250.0f, 6380.0f)[_e116];
                float _e118 = ridge;
                float _e127 = bed_x(p_41.xz + (metal::normalize(ray_9.xz + metal::mkfloat2(0.00001f)) * d_10), height_tex);
                ridge = metal::max(_e118, (metal::max(_e127, 0.0f) - p_41.y) / d_10);
            }
            LOOP_IS_BOUNDED
        }
        float slope_3 = ray_9.y / metal::max(metal::length(ray_9.xz), 0.001f);
        metal::float3 _e147 = environment;
        float _e148 = ridge;
        float _e151 = ridge;
        environment = metal::mix(metal::mkfloat3(0.073f, 0.112f, 0.12f), _e147, metal::smoothstep(_e148 - 0.017f, _e151 + 0.017f, slope_3));
    } else {
        if (ray_9.y < 0.0f) {
            metal::float3 _e163 = environment;
            environment = metal::mix(metal::mkfloat3(0.042f, 0.097f, 0.105f), _e163, blend_1);
        }
    }
    metal::float3 _e165 = environment;
    metal::float3 _e166 = city_reflection_x(p_41, n_11, ray_9, fp_5, _e165, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    float _e169 = sat_x(metal::abs(metal::dot(eyeRay, n_11)));
    float fresnel = 0.055f + (0.945f * metal::pow(1.0f - _e169, 5.0f));
    metal::float4 _e180 = g.sun;
    float _e183 = sat_x(metal::dot(ray_9, _e180.xyz));
    float gloss_1 = _e18 ? 0.0f : metal::pow(_e183, 1650.0f / (1.0f + (metal::min(fp_5, 3.0f) * 2.0f)));
    float _e198 = g.sun.w;
    metal::float3 back = (tint_3 * (0.28f + (0.23f * _e198))) + metal::mkfloat3(0.009f, 0.016f, 0.021f);
    float clear_3 = 1.0f - metal::smoothstep(0.049f, 0.084f, tint_3.x);
    float _e226 = g.optics.x;
    float faceWeight = (_e226 > 0.5f) ? (0.25f + (0.39f * clear_3)) : (0.15f + (0.18f * clear_3));
    float _e235 = twilight_x(g);
    metal::float3 _e250 = sunColor_x(g);
    metal::float4 _e257 = g.sun;
    metal::float3 glass_2 = metal::mix(back * (0.5f + (0.71f * exposure_2)), _e166 * (1.0f - (_e235 * (0.43f - (0.52f * metal::smoothstep(0.0f, 0.46f, exposure_2))))), metal::mix(faceWeight, 0.965f, fresnel)) + (((((_e250 * gloss_1) * light) * metal::smoothstep(0.0f, 0.07f, metal::dot(n_11, _e257.xyz))) * (0.69f + (1.6f * fresnel))) * blend_1);
    if (framed) {
        float _e276 = g.sun.w;
        float _e279 = sq_x(1.0f - _e276);
        float occupied = metal::smoothstep(0.103f, 0.131f, tint_3.x) * _e279;
        return glass_2 + ((metal::mkfloat3(0.63f, 0.34f, 0.14f) * occupied) * (1.0f - fresnel));
    }
    metal::float2 cells = metal::mkfloat2((metal::abs(n_11.x) > metal::abs(n_11.z)) ? p_41.z : p_41.x, p_41.y) / metal::mkfloat2(2.55f, 3.35f);
    metal::float2 joint = metal::abs(metal::fract(cells) - metal::mkfloat2(0.5f));
    float _e313 = curb_line_x(joint.x, 0.009f, fp_5 / 2.55f);
    float _e318 = curb_line_x(joint.y, 0.009f, fp_5 / 3.35f);
    float mullion = metal::max(_e313, _e318);
    return metal::mix(glass_2, metal::mkfloat3(0.024f, 0.036f, 0.051f), (0.67f * mullion) * (1.0f - metal::smoothstep(0.15f, 0.56f, fp_5)));
}

metal::float3 x2_glass_x(
    metal::float3 p_41,
    metal::float3 n_11,
    metal::float3 tint_3,
    float light,
    float fp_5,
    bool framed,
    metal::float3 x2_sky,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 environment = {};
    float ridge = -2.0f;
    int i_11 = 0;
    metal::float4 _e8 = g.origin;
    metal::float4 _e13 = g.eye;
    metal::float3 eyeRay = metal::normalize((p_41 - _e8.xyz) - _e13.xyz);
    metal::float3 ray_9 = metal::reflect(eyeRay, n_11);
    bool _e18 = no_direct_sun_x(g);
    metal::float4 _e21 = g.sun;
    float _e24 = sat_x(metal::dot(n_11, _e21.xyz));
    float exposure_2 = _e18 ? 0.0f : (light * _e24);
    metal::float3 _e28 = metal::mkfloat3(0.0f);
    environment = _e28;
    float _e33 = g.optics.x;
    bool _e40 = afterglow_x(g);
    if (((_e33 > 0.5f) && (ray_9.y > 0.025f)) && !(_e40)) {
        metal::float3 _e52 = wind_coord_x(p_41 + (ray_9 * metal::max(1.0f, (2450.0f - p_41.y) / ray_9.y)), g);
        float _e53 = mass_x(_e52, noise_tex, repeat_samp);
        metal::float3 _e54 = environment;
        float _e62 = g.sun.w;
        float _e73 = g.climate.x;
        environment = metal::mix(_e54, metal::mkfloat3(0.69f, 0.74f, 0.79f) * (0.44f + (0.56f * _e62)), 0.64f * metal::smoothstep(0.43f, 0.68f, _e53 + (0.035f * _e73)));
    }
    float blend_1 = metal::smoothstep(-0.04f, 0.06f, ray_9.y);
    float _e88 = g.optics.x;
    float _e94 = g.optics.x;
    float _e100 = g.origin.w;
    if ((_e88 >= 0.0f) && ((_e94 < 0.5f) || (_e100 > 0.5f))) {
        bool loop_init_7 = true;
        while(true) {
            if (!loop_init_7) {
                int _e135 = i_11;
                i_11 = _e135 + 1;
            }
            loop_init_7 = false;
            int _e109 = i_11;
            if (_e109 < 3) {
            } else {
                break;
            }
            {
                int _e116 = i_11;
                float d_10 = metal::mkfloat3(420.0f, 2250.0f, 6380.0f)[_e116];
                float _e118 = ridge;
                float _e127 = bed_x(p_41.xz + (metal::normalize(ray_9.xz + metal::mkfloat2(0.00001f)) * d_10), height_tex);
                ridge = metal::max(_e118, (metal::max(_e127, 0.0f) - p_41.y) / d_10);
            }
            LOOP_IS_BOUNDED
        }
        float slope_3 = ray_9.y / metal::max(metal::length(ray_9.xz), 0.001f);
        metal::float3 _e147 = environment;
        float _e148 = ridge;
        float _e151 = ridge;
        environment = metal::mix(metal::mkfloat3(0.073f, 0.112f, 0.12f), _e147, metal::smoothstep(_e148 - 0.017f, _e151 + 0.017f, slope_3));
    } else {
        if (ray_9.y < 0.0f) {
            metal::float3 _e163 = environment;
            environment = metal::mix(metal::mkfloat3(0.042f, 0.097f, 0.105f), _e163, blend_1);
        }
    }
    metal::float3 _e165 = environment;
    metal::float3 _e166 = city_reflection_x(p_41, n_11, ray_9, fp_5, _e165, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    float _e169 = sat_x(metal::abs(metal::dot(eyeRay, n_11)));
    float fresnel = 0.055f + (0.945f * metal::pow(1.0f - _e169, 5.0f));
    metal::float4 _e180 = g.sun;
    float _e183 = sat_x(metal::dot(ray_9, _e180.xyz));
    float gloss_1 = _e18 ? 0.0f : metal::pow(_e183, 1650.0f / (1.0f + (metal::min(fp_5, 3.0f) * 2.0f)));
    float _e198 = g.sun.w;
    metal::float3 back = (tint_3 * (0.28f + (0.23f * _e198))) + metal::mkfloat3(0.009f, 0.016f, 0.021f);
    float clear_3 = 1.0f - metal::smoothstep(0.049f, 0.084f, tint_3.x);
    float _e226 = g.optics.x;
    float faceWeight = (_e226 > 0.5f) ? (0.25f + (0.39f * clear_3)) : (0.15f + (0.18f * clear_3));
    float _e235 = twilight_x(g);
    metal::float3 _e250 = sunColor_x(g);
    metal::float4 _e257 = g.sun;
    metal::float3 glass_2 = metal::mix(back * (0.5f + (0.71f * exposure_2)), _e166 * (1.0f - (_e235 * (0.43f - (0.52f * metal::smoothstep(0.0f, 0.46f, exposure_2))))), metal::mix(faceWeight, 0.965f, fresnel)) + (((((_e250 * gloss_1) * light) * metal::smoothstep(0.0f, 0.07f, metal::dot(n_11, _e257.xyz))) * (0.69f + (1.6f * fresnel))) * blend_1);
    if (framed) {
        float _e276 = g.sun.w;
        float _e279 = sq_x(1.0f - _e276);
        float occupied = metal::smoothstep(0.103f, 0.131f, tint_3.x) * _e279;
        return glass_2 + ((metal::mkfloat3(0.63f, 0.34f, 0.14f) * occupied) * (1.0f - fresnel));
    }
    metal::float2 cells = metal::mkfloat2((metal::abs(n_11.x) > metal::abs(n_11.z)) ? p_41.z : p_41.x, p_41.y) / metal::mkfloat2(2.55f, 3.35f);
    metal::float2 joint = metal::abs(metal::fract(cells) - metal::mkfloat2(0.5f));
    float _e313 = curb_line_x(joint.x, 0.009f, fp_5 / 2.55f);
    float _e318 = curb_line_x(joint.y, 0.009f, fp_5 / 3.35f);
    float mullion = metal::max(_e313, _e318);
    return metal::mix(glass_2, metal::mkfloat3(0.024f, 0.036f, 0.051f), (0.67f * mullion) * (1.0f - metal::smoothstep(0.15f, 0.56f, fp_5)));
}

metal::float3 district_paving_x(
    metal::float4 a_8,
    metal::float3 p_42,
    float fp_6,
    metal::float3 n_12,
    float light_1,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 c_19 = {};
    metal::float2 uv_3 = {};
    metal::float2 w = metal::mkfloat2(0.355f, 0.313f);
    metal::float3 glass = {};
    float k_6 = metal::rint(a_8.w);
    c_19 = a_8.xyz;
    if (k_6 == 50.0f) {
        metal::float3 _e12 = park_turf_x(p_42.xz, noise_tex, repeat_samp);
        return _e12;
    }
    if ((k_6 == 66.0f) || (k_6 == 65.0f)) {
        metal::float2 _e20 = rotate_x(p_42.xz, 0.13f);
        metal::float2 uv_17 = _e20 * 0.24f;
        metal::float2 gap_1 = metal::abs(metal::fract(uv_17) - metal::mkfloat2(0.5f));
        float _e34 = curb_line_x(metal::min(gap_1.x, gap_1.y), 0.009f, fp_6 * 0.24f);
        metal::float3 _e35 = c_19;
        float _e37 = noise_x(metal::floor(uv_17), noise_tex, repeat_samp);
        float _e45 = noise_x(p_42.xz * 1.35f, noise_tex, repeat_samp);
        return _e35 * (((0.93f + (0.09f * _e37)) + (0.05f * _e45)) - ((0.23f * _e34) * (1.0f - metal::smoothstep(0.15f, 1.6f, fp_6))));
    }
    if (k_6 == 67.0f) {
        metal::float2 _e63 = rotate_x(p_42.xz, 0.06f);
        uv_3 = _e63 * metal::mkfloat2(1.14f, 2.6f);
        float _e71 = uv_3.y;
        float _e77 = uv_3.x;
        uv_3.x = _e77 + (0.5f * metal::fmod(metal::floor(_e71), 2.0f));
        metal::float2 _e79 = uv_3;
        metal::float2 gap_2 = metal::abs(metal::fract(_e79 + metal::mkfloat2(0.5f)) - metal::mkfloat2(0.5f));
        metal::float3 _e88 = c_19;
        metal::float2 _e89 = uv_3;
        float _e91 = noise_x(metal::floor(_e89), noise_tex, repeat_samp);
        float _e100 = curb_line_x(metal::min(gap_2.x, gap_2.y), 0.042f, fp_6);
        return _e88 * ((0.83f + (0.27f * _e91)) - ((0.28f * _e100) * (1.0f - metal::smoothstep(0.1f, 0.65f, fp_6))));
    }
    if (k_6 == 48.0f) {
        float _e116 = noise_x(p_42.xz * 13.0f, noise_tex, repeat_samp);
        float grain_2 = metal::mix(_e116, 0.5f, metal::smoothstep(0.026f, 0.15f, fp_6));
        metal::float3 _e122 = c_19;
        float _e126 = noise_x(p_42.xz * 0.36f, noise_tex, repeat_samp);
        return _e122 * ((0.79f + (0.24f * _e126)) + (0.19f * grain_2));
    }
    if (k_6 == 46.0f) {
        metal::float2 _e139 = rotate_x(p_42.xz, 0.25f);
        metal::float2 uv_18 = _e139 * metal::mkfloat2(0.74f, 1.57f);
        metal::float2 joint_1 = metal::abs(metal::fract(uv_18) - metal::mkfloat2(0.5f));
        float _e152 = noise_x(p_42.xz * 1.46f, noise_tex, repeat_samp);
        float _e157 = curb_line_x(metal::min(joint_1.x, joint_1.y), 0.036f, fp_6);
        float _e161 = noise_x(metal::floor(uv_18) * 0.28f, noise_tex, repeat_samp);
        metal::float3 _e162 = c_19;
        return _e162 * (((0.84f + (0.28f * _e161)) + (0.19f * (_e152 - 0.5f))) - ((0.28f * _e157) * (1.0f - metal::smoothstep(0.25f, 1.0f, fp_6))));
    }
    if ((k_6 >= 24.0f) && (k_6 <= 28.0f)) {
        metal::float3 _e187 = c_19;
        metal::float3 _e188 = district_road_x(k_6, _e187, p_42, fp_6, noise_tex, repeat_samp);
        return _e188;
    }
    if (k_6 == 31.0f) {
        float _e197 = g.eye.w;
        float _e203 = g.eye.w;
        float _e209 = noise_x((p_42.xz * 0.092f) + metal::mkfloat2(_e197 * 0.094f, -(_e203) * 0.15f), noise_tex, repeat_samp);
        metal::float2 _e212 = rotate_x(p_42.xz, 0.63f);
        float _e218 = g.eye.w;
        float _e224 = noise_x((_e212 * 0.413f) - metal::mkfloat2(_e218 * 0.28f, 0.0f), noise_tex, repeat_samp);
        metal::float3 ripple = metal::normalize(metal::mkfloat3((_e209 - 0.5f) * 0.285f, 1.0f, (_e224 - 0.5f) * 0.153f));
        metal::float4 _e238 = g.origin;
        metal::float4 _e243 = g.eye;
        metal::float3 ray_10 = metal::normalize((p_42 - _e238.xyz) - _e243.xyz);
        metal::float4 _e250 = g.origin;
        metal::float4 _e255 = g.eye;
        metal::float3 _e259 = water_radiance_x(p_42, metal::reflect(ray_10, ripple), metal::length((p_42 - _e250.xyz) - _e255.xyz), g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        float _e262 = sat_x(metal::dot(-(ray_10), ripple));
        float fresnel_1 = 0.041f + (0.122f * metal::pow(1.0f - _e262, 3.0f));
        float wall_2 = metal::smoothstep(0.76f, 1.0f, metal::abs(a_8.y));
        bool _e285 = period_has_x(PERIOD_LIT_WATER, g);
        metal::float3 river = _e285 ? metal::mkfloat3(0.031f, 0.017f, 0.039f) : metal::mkfloat3(0.014f, 0.077f, 0.071f);
        bool _e302 = period_has_x(PERIOD_LIT_WATER, g);
        float _e307 = water_light_x(light_1);
        bool _e309 = period_has_x(PERIOD_LIT_WATER, g);
        bool _e312 = no_direct_sun_x(g);
        return (((river * ((0.72f + (0.43f * _e209)) + (0.19f * _e224))) * metal::mix(0.23f, 1.0f, light_1)) + ((_e259 * (fresnel_1 + (_e302 ? 0.107f : 0.0f))) * (_e312 ? 1.0f : (_e309 ? _e307 : 1.0f)))) * (1.0f - (0.46f * wall_2));
    }
    float near_2 = 1.0f - metal::smoothstep(0.35f, 1.8f, fp_6);
    if (((k_6 >= 1.0f) && (k_6 <= 5.0f)) && (metal::abs(n_12.y) < 0.58f)) {
        metal::float2 tangent = metal::normalize(metal::mkfloat2(n_12.z, -(n_12.x)) + metal::mkfloat2(0.00001f));
        float u_7 = metal::dot(p_42.xz, tangent);
        metal::float2 pitch_2 = (k_6 == 3.0f) ? metal::mkfloat2(4.25f, 3.19f) : metal::mkfloat2(2.45f, 3.63f);
        float _e366 = curb_line_x(metal::fract((p_42.y / 14.3f) + 0.028f) - 0.5f, 0.058f, fp_6 / 14.3f);
        float _e379 = curb_line_x(metal::fract(u_7 / (pitch_2.x * 2.0f)) - 0.5f, 0.071f, fp_6 / (pitch_2.x * 2.0f));
        metal::float2 cells_1 = metal::mkfloat2(u_7, p_42.y) / pitch_2;
        metal::float2 panes = metal::abs(metal::fract(cells_1) - metal::mkfloat2(0.5f));
        if (k_6 == 2.0f) {
            w = metal::mkfloat2(0.332f, 0.31f);
        }
        if (k_6 == 3.0f) {
            w = metal::mkfloat2(0.211f, 0.246f);
        }
        if (k_6 == 4.0f) {
            w = metal::mkfloat2(0.286f, 0.32f);
        }
        if (k_6 == 5.0f) {
            w = metal::mkfloat2(0.401f, 0.362f);
        }
        metal::float3 masonry = (k_6 == 3.0f) ? metal::mkfloat3(0.36f, 0.179f, 0.111f) : metal::mkfloat3(0.35f, 0.338f, 0.3f);
        metal::float3 _e423 = c_19;
        c_19 = metal::mix(_e423, masonry, (k_6 == 5.0f) ? 0.31f : 0.59f);
        metal::float2 aa_1 = metal::clamp(metal::mkfloat2(0.55f * fp_6) / pitch_2, metal::mkfloat2(0.005f), metal::mkfloat2(0.45f));
        metal::float2 _e439 = w;
        metal::float2 _e441 = w;
        metal::float2 band_2 = metal::mkfloat2(1.0f) - metal::smoothstep(_e439 - aa_1, _e441 + aa_1, panes);
        float fade_1 = metal::smoothstep(0.75f, 3.8f, fp_6);
        float _e454 = w.x;
        float _e456 = w.y;
        float mask_1 = metal::mix(band_2.x * band_2.y, (_e454 * _e456) * 4.0f, fade_1);
        metal::float4 _e463 = g.origin;
        metal::float4 _e468 = g.eye;
        metal::float3 dir_2 = metal::reflect(metal::normalize((p_42 - _e463.xyz) - _e468.xyz), n_12);
        metal::float4 _e475 = g.sun;
        float _e478 = sat_x(metal::dot(n_12, _e475.xyz));
        bool _e481 = no_direct_sun_x(g);
        float exposure_3 = _e481 ? 0.0f : (_e478 * light_1);
        metal::float3 _e483 = window_sky_x(p_42, dir_2, exposure_3, g, noise_tex, repeat_samp, twilight_map);
        float _e485 = noise_x(metal::floor(cells_1), noise_tex, repeat_samp);
        float room = metal::mix(_e485, 0.5f, fade_1);
        float _e496 = noise_x(metal::floor(cells_1 * metal::mkfloat2(0.25f, 0.5f)) + metal::mkfloat2(k_6, 12.0f), noise_tex, repeat_samp);
        float _e502 = noise_x(metal::mkfloat2(metal::floor(cells_1.y), k_6 * 7.14f), noise_tex, repeat_samp);
        float lamps = metal::smoothstep(0.589f, 0.78f, ((0.68f * room) + (0.23f * _e496)) + (0.21f * _e502));
        float _e517 = g.sun.w;
        float lit_5 = (1.0f - _e517) * metal::mix(lamps, 0.166f, fade_1);
        metal::float3 shade_3 = metal::mix(metal::mkfloat3(1.0f, 0.436f, 0.153f), metal::mkfloat3(0.7f, 0.844f, 1.0f), metal::smoothstep(0.39f, 0.87f, _e496 + (0.11f * _e502)));
        float horizonFade = metal::smoothstep(17.0f, 102.0f, p_42.y);
        metal::float4 _e544 = g.origin;
        metal::float4 _e549 = g.eye;
        metal::float3 view = metal::normalize((p_42 - _e544.xyz) - _e549.xyz);
        float _e555 = sat_x(metal::abs(metal::dot(n_12, view)));
        float grazing = metal::pow(1.0f - _e555, 3.0f);
        metal::float3 coating = metal::mix(metal::mkfloat3(0.025f, 0.082f, 0.113f), metal::mkfloat3(0.052f, 0.068f, 0.072f), 0.26f + (0.46f * _e502));
        metal::float3 _e573 = c_19;
        glass = (((coating + (_e573 * 0.083f)) * (0.48f + (0.77f * exposure_3))) + (_e483 * (((0.101f + (0.113f * room)) + (0.24f * grazing)) + (0.058f * horizonFade)))) + ((shade_3 * lit_5) * 1.41f);
        if ((a_8.w - k_6) > 0.3125f) {
            metal::float3 _e603 = c_19;
            glass = (((coating + (_e603 * 0.083f)) * (0.52f + (0.53f * exposure_3))) + (_e483 * 0.072f)) + ((shade_3 * lit_5) * 1.41f);
        } else {
            float _e622 = g.optics.x;
            if (((_e622 > 0.5f) && (mask_1 > 0.025f)) && (k_6 != 3.0f)) {
                metal::float3 _e632 = x2_glass_x(p_42, n_12, coating, light_1, fp_6, false, _e483, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
                metal::float3 _e633 = glass;
                glass = metal::mix(_e633, _e632, ((k_6 == 1.0f) || (k_6 == 5.0f)) ? 0.69f : 0.42f) + ((shade_3 * lit_5) * 0.54f);
            }
        }
        float _e649 = w.y;
        float _e654 = curb_line_x(panes.y - _e649, 0.025f, fp_6 / pitch_2.y);
        float _e659 = curb_line_x(panes.x, 0.012f, fp_6 / pitch_2.x);
        metal::float3 frame = (k_6 == 4.0f) ? metal::mkfloat3(0.424f, 0.399f, 0.342f) : metal::mkfloat3(0.203f, 0.217f, 0.231f);
        metal::float4 _e673 = g.origin;
        metal::float4 _e678 = g.eye;
        float d_11 = metal::length((p_42 - _e673.xyz) - _e678.xyz);
        metal::float3 _e682 = c_19;
        metal::float3 _e686 = land_radiance_x(_e682, p_42, n_12, d_11, light_1, 3.5f, metal::mkfloat3(0.0f), g, height_tex);
        metal::float3 _e690 = land_radiance_x(frame, p_42, n_12, d_11, light_1, 3.5f, metal::mkfloat3(0.0f), g, height_tex);
        metal::float3 _e691 = glass;
        metal::float3 surface_1 = metal::mix(_e686, _e691, mask_1 * (1.0f - (0.26f * _e659))) * (1.0f - (0.22f * _e654));
        metal::float3 frontage = metal::mix(surface_1, _e690, _e379 * ((k_6 == 3.0f) ? 0.19f : 0.44f)) * (1.0f - (0.27f * _e366));
        float _e727 = noise_x(metal::floor(cells_1) + metal::mkfloat2(0.91f), noise_tex, repeat_samp);
        float lobby = (((1.0f - metal::smoothstep(25.0f, 38.0f, p_42.y)) * mask_1) * near_2) * _e727;
        float _e746 = g.sun.w;
        return (frontage * (0.88f + (0.12f * metal::smoothstep(23.0f, 85.0f, p_42.y)))) + ((metal::mkfloat3(0.355f, 0.195f, 0.068f) * lobby) * (1.0f - _e746));
    } else {
        if (((((k_6 == 6.0f) || (k_6 == 12.0f)) || (k_6 == 11.0f)) || (k_6 == 7.0f)) || (k_6 == 19.0f)) {
            float _e768 = noise_x(p_42.xz * 0.43f, noise_tex, repeat_samp);
            metal::float2 scale = (k_6 == 12.0f) ? metal::mkfloat2(2.82f, 3.21f) : metal::mkfloat2(0.72f, 1.35f);
            metal::float2 gap_3 = metal::abs(metal::fract(p_42.xz * scale) - metal::mkfloat2(0.5f));
            float _e795 = curb_line_x(metal::min(gap_3.x, gap_3.y), 0.038f, fp_6);
            metal::float3 _e798 = c_19;
            c_19 = _e798 * ((0.86f + (0.19f * _e768)) - ((0.25f * near_2) * _e795));
            if ((k_6 == 6.0f) && (n_12.y > 0.85f)) {
                metal::float2 panels = metal::abs(metal::fract((p_42.xz + metal::mkfloat2(p_42.y, 0.0f)) / metal::mkfloat2(3.77f, 7.55f)) - metal::mkfloat2(0.5f));
                float _e826 = curb_line_x(metal::min(panels.x, panels.y), 0.052f, fp_6 * 0.23f);
                float _e840 = noise_x(metal::floor((p_42.xz + metal::mkfloat2(p_42.y, 0.0f)) / metal::mkfloat2(3.77f, 7.55f)) + metal::mkfloat2(0.13f), noise_tex, repeat_samp);
                float _e846 = noise_x(p_42.xz * 0.23f, noise_tex, repeat_samp);
                float _e852 = noise_x(p_42.xz * 0.064f, noise_tex, repeat_samp);
                float stain = metal::smoothstep(0.54f, 0.86f, (_e846 * 0.54f) + (_e852 * 0.46f));
                float _e860 = noise_x(p_42.xz * 0.069f, noise_tex, repeat_samp);
                metal::float3 _e879 = c_19;
                c_19 = _e879 * (((((0.67f + (0.26f * _e860)) + (0.17f * _e768)) - (0.29f * _e826)) + (0.28f * (_e840 - 0.5f))) - (0.27f * stain));
                metal::float3 _e881 = c_19;
                metal::float3 _e882 = c_19;
                float _e895 = noise_x(metal::mkfloat2(metal::floor(p_42.y * 0.51f), 0.2f), noise_tex, repeat_samp);
                c_19 = metal::mix(_e881, _e882.zyx * metal::mkfloat3(1.26f, 1.09f, 0.81f), 0.53f * _e895);
            }
            if (k_6 == 19.0f) {
                metal::float2 uv_19 = metal::abs(metal::fract(p_42.xz / metal::mkfloat2(2.96f, 12.8f)) - metal::mkfloat2(0.5f));
                float _e917 = curb_line_x(uv_19.x, 0.028f, fp_6 / 3.0f);
                metal::float3 _e924 = c_19;
                c_19 = _e924 + ((metal::mkfloat3(0.63f) * _e917) * metal::smoothstep(0.15f, 0.21f, uv_19.y));
            }
            if (k_6 == 11.0f) {
                metal::float3 _e932 = c_19;
                c_19 = _e932 + metal::mkfloat3(0.021f, 0.052f, 0.085f);
            }
        } else {
            if (k_6 == 23.0f) {
                metal::float3 _e936 = c_19;
                float _e952 = curb_line_x(metal::fract((p_42.x + p_42.z) * 0.54f) - 0.5f, 0.063f, fp_6 * 0.54f);
                c_19 = metal::mix(_e936, metal::mkfloat3(0.039f, 0.091f, 0.137f), 0.61f * (1.0f - _e952));
            } else {
                if (((k_6 == 13.0f) || (k_6 == 20.0f)) || (k_6 == 21.0f)) {
                    metal::float3 _e966 = c_19;
                    float _e977 = g.sun.w;
                    c_19 = ((k_6 != 13.0f) ? metal::mkfloat3(1.0f, 0.22f, 0.07f) : _e966) * (1.0f + (2.7f * (1.0f - _e977)));
                } else {
                    if (((k_6 == 14.0f) || (k_6 == 18.0f)) || (k_6 == 22.0f)) {
                        if ((k_6 == 14.0f) && (n_12.y > 0.8f)) {
                            metal::float2 louver = metal::abs(metal::fract(p_42.xz * 0.237f) - metal::mkfloat2(0.5f));
                            float _e1010 = noise_x(p_42.xz * 0.128f, noise_tex, repeat_samp);
                            float _e1021 = curb_line_x(metal::length(louver) - 0.24f, 0.097f, fp_6 * 0.237f);
                            metal::float3 _e1025 = c_19;
                            c_19 = _e1025 * ((0.76f + (0.21f * _e1010)) - (0.43f * _e1021));
                        } else {
                            float _e1038 = curb_line_x(metal::fract(p_42.y * 2.7f) - 0.5f, 0.11f, fp_6 * 2.7f);
                            metal::float3 _e1042 = c_19;
                            c_19 = _e1042 * (1.0f - ((0.19f * near_2) * _e1038));
                        }
                    } else {
                        if (((k_6 == 30.0f) || (k_6 == 9.0f)) || (k_6 == 16.0f)) {
                            float _e1060 = noise_x((p_42.xz * 0.44f) + metal::mkfloat2(p_42.y * 0.24f), noise_tex, repeat_samp);
                            float _e1069 = noise_x((p_42.xz * 0.96f) - metal::mkfloat2(p_42.y * 0.31f), noise_tex, repeat_samp);
                            float _e1073 = noise_x(p_42.xz * 0.061f, noise_tex, repeat_samp);
                            metal::float3 _e1082 = c_19;
                            c_19 = _e1082 * ((0.53f + (0.63f * _e1060)) + ((0.28f * _e1069) * near_2));
                            if (k_6 == 30.0f) {
                                metal::float3 _e1095 = c_19;
                                c_19 = _e1095 * metal::mix(metal::mkfloat3(0.61f, 0.72f, 0.79f), metal::mkfloat3(1.25f, 1.0f, 0.72f), _e1073);
                                float _e1100 = sat_x(n_12.y + 0.18f);
                                metal::float3 _e1105 = c_19;
                                c_19 = _e1105 * (0.64f + (0.36f * _e1100));
                            }
                        } else {
                            if (k_6 == 29.0f) {
                                metal::float3 _e1109 = c_19;
                                c_19 = metal::mix(_e1109, metal::mkfloat3(0.015f, 0.046f, 0.069f), metal::smoothstep(0.06f, 0.49f, metal::abs(n_12.y)) * (1.0f - metal::smoothstep(0.74f, 0.99f, metal::abs(n_12.y))));
                            } else {
                                float _e1137 = curb_line_x(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise_x(p_42.xz * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y))));
                            }
                        }
                    }
                }
            }
        }
    }
    metal::float3 _e1156 = c_19;
    return _e1156;
}

metal::float3 wall_finish_x(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::mkfloat2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz : metal::mkfloat2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise_x(wood * metal::mkfloat2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise_x(metal::mkfloat2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise_x(wood * metal::mkfloat2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise_x(p_43.xz * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise_x(metal::mkfloat2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::mkfloat3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise_x(p_43.xz * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::mkfloat2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::mkfloat2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::mkfloat2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::mkfloat2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::mkfloat2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line_x(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise_x(metal::floor(cell_3) + metal::mkfloat2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise_x(metal::mkfloat2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise_x(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

metal::float4 kovik_pane_x(
    float k_3
) {
    metal::float2 pitch = metal::mkfloat2(2.39f, 3.36f);
    metal::float2 halfPane = metal::mkfloat2(0.285f, 0.295f);
    if (k_3 == 54.0f) {
        pitch = metal::mkfloat2(2.08f, 3.32f);
        halfPane = metal::mkfloat2(0.282f, 0.325f);
    }
    if (k_3 == 55.0f) {
        pitch = metal::mkfloat2(2.66f, 3.32f);
        halfPane = metal::mkfloat2(0.226f, 0.283f);
    }
    if (k_3 == 57.0f) {
        pitch.x = 3.64f;
        halfPane = metal::mkfloat2(0.385f, 0.31f);
    }
    if (k_3 == 58.0f) {
        pitch = metal::mkfloat2(3.24f, 4.48f);
        halfPane = metal::mkfloat2(0.377f, 0.35f);
    }
    if (k_3 == 59.0f) {
        pitch = metal::mkfloat2(1.62f, 4.06f);
        halfPane = metal::mkfloat2(0.455f, 0.363f);
    }
    metal::float2 _e48 = pitch;
    metal::float2 _e49 = halfPane;
    return metal::mkfloat4(_e48, _e49);
}

metal::float3 kovik_surface_x(
    float k_5,
    metal::float3 albedo_2,
    metal::float3 p_45,
    metal::float3 n_15,
    float d_3,
    float fp_9,
    float sun_3,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float2 tangent_1 = metal::normalize(metal::mkfloat2(n_15.z, -(n_15.x)) + metal::mkfloat2(0.00001f));
    float u_9 = metal::dot(p_45.xz, tangent_1);
    if (k_5 == 60.0f) {
        float rib_1 = metal::abs(metal::fract(u_9 * 2.9f) - 0.5f);
        float seam_2 = metal::abs(metal::fract(p_45.y * 4.6f) - 0.5f);
        float detail_1 = 1.0f - metal::smoothstep(0.07f, 0.38f, fp_9);
        float _e45 = noise_x(metal::floor(metal::mkfloat2(u_9 * 2.9f, p_45.y * 4.6f)), noise_tex, repeat_samp);
        float tile_3 = metal::mix(1.0f, ((0.88f + (0.23f * _e45)) - (0.16f * (1.0f - metal::smoothstep(0.02f, 0.13f, seam_2)))) + (0.1f * metal::smoothstep(0.3f, 0.5f, rib_1)), detail_1);
        metal::float3 _e67 = land_radiance_x(albedo_2 * tile_3, p_45, n_15, d_3, sun_3, 3.5f, albedo_2, g, height_tex);
        return _e67;
    }
    if (k_5 == 59.0f) {
        metal::float2 uv_21 = metal::mkfloat2(u_9 / 1.62f, (p_45.y - 42.69f) / 4.06f);
        metal::float2 cell_4 = metal::abs(metal::fract(uv_21) - metal::mkfloat2(0.5f));
        float _e89 = curb_line_x(0.5f - cell_4.x, 0.029f, fp_9 * 0.58f);
        float apron_1 = metal::smoothstep(0.36f - metal::min(0.15f, fp_9 * 0.21f), 0.41f + metal::min(0.15f, fp_9 * 0.21f), cell_4.y);
        metal::float3 _e105 = facade_glass_x(p_45, n_15, albedo_2, sun_3, fp_9, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        float _e109 = noise_x(metal::floor(uv_21) * 0.47f, noise_tex, repeat_samp);
        metal::float3 glass_3 = _e105 * (0.93f + (0.15f * _e109));
        float band_3 = metal::mix(metal::max(_e89, apron_1), 0.25f, metal::smoothstep(0.32f, 2.1f, fp_9));
        return metal::mix(glass_3, (glass_3 * 0.46f) + (albedo_2 * 0.12f), band_3);
    }
    metal::float4 _e127 = kovik_pane_x(k_5);
    metal::float2 pitch_3 = _e127.xy;
    metal::float2 halfPane_1 = _e127.zw;
    metal::float2 uv_22 = metal::mkfloat2(u_9, p_45.y - 22.25f) / pitch_3;
    metal::float2 f_8 = metal::abs(metal::fract(uv_22) - metal::mkfloat2(0.5f));
    metal::float2 aa_3 = metal::clamp(metal::mkfloat2(0.47f * fp_9) / pitch_3, metal::mkfloat2(0.002f), metal::mkfloat2(0.39f));
    metal::float2 cover_2 = metal::mkfloat2(1.0f) - metal::smoothstep(halfPane_1 - aa_3, halfPane_1 + aa_3, f_8);
    metal::float2 surround = metal::mkfloat2(1.0f) - metal::smoothstep((halfPane_1 + metal::mkfloat2(0.038f)) - aa_3, (halfPane_1 + metal::mkfloat2(0.038f)) + aa_3, f_8);
    float avg = (4.0f * halfPane_1.x) * halfPane_1.y;
    float blur_1 = metal::smoothstep(0.49f, 2.44f, fp_9);
    float mask_3 = metal::mix(cover_2.x * cover_2.y, avg, blur_1);
    float casing = metal::mix(surround.x * surround.y, avg + 0.074f, blur_1);
    metal::float3 frames = (k_5 >= 57.0f) ? metal::mkfloat3(0.075f, 0.084f, 0.085f) : metal::mkfloat3(0.64f, 0.605f, 0.518f);
    metal::float2 bars = metal::mkfloat2(1.0f) - metal::smoothstep(metal::mkfloat2(0.009f) - aa_3, metal::mkfloat2(0.017f) + aa_3, f_8);
    float wood_1 = metal::max(bars.x, bars.y) * (1.0f - metal::smoothstep(0.07f, 0.48f, fp_9));
    float lintel = 1.0f - metal::smoothstep(0.01f, 0.043f + metal::min(0.2f, fp_9 * 0.25f), metal::abs(metal::fract(uv_22.y) - 0.168f));
    float _e234 = noise_x(metal::mkfloat2(u_9, p_45.y) * 0.28f, noise_tex, repeat_samp);
    metal::float3 finish_2 = (albedo_2 * (0.92f + (0.16f * _e234))) * (1.0f - ((0.24f * lintel) * (1.0f - blur_1)));
    metal::float3 _e250 = land_radiance_x(metal::mix(finish_2, frames, casing), p_45, n_15, d_3, sun_3, 3.5f, albedo_2, g, height_tex);
    float _e257 = noise_x(metal::floor(uv_22) + metal::floor(p_45.xz * 0.021f), noise_tex, repeat_samp);
    float cell_5 = metal::mix(_e257, 0.5f, blur_1);
    metal::float4 _e262 = g.sun;
    float _e265 = sat_x(metal::dot(n_15, _e262.xyz));
    bool _e268 = no_direct_sun_x(g);
    float facing = _e268 ? 0.0f : (_e265 * sun_3);
    metal::float3 aperture = (metal::mkfloat3(0.02f, 0.044f, 0.066f) * (0.56f + cell_5)) * (1.0f + (facing * 0.35f));
    metal::float3 sash = frames * (0.135f + (0.68f * facing));
    return metal::mix(_e250, metal::mix(aperture, sash, wood_1), mask_3);
}

float gear_contact_x(
    metal::float3 local_3,
    const Globals& g
) {
    float tire = 0.0f;
    uint i_14 = 0u;
    float _e4 = g.canopy_origin.z;
    float _e10 = g.flap.w;
    float _e17 = g.controls.w;
    float _e24 = g.power.w;
    if ((((((_e4 > 0.5f) || (_e10 > 0.5f)) || (_e17 < 0.9f)) || (_e24 >= 9.0f)) || (local_3.y >= 0.0f)) || (metal::dot(local_3, local_3) > 196.0f)) {
        return 1.0f;
    }
    metal::float4 _e40 = g.body[0];
    metal::float4 _e45 = g.body[1];
    metal::float4 _e50 = g.body[2];
    metal::float3 body_1 = metal::transpose(metal::mkfloat3x3(_e40.xyz, _e45.xyz, _e50.xyz)) * local_3;
    metal::float2 d_13 = body_1.xz / metal::mkfloat2(2.65f, 7.5f);
    float _e61 = sat_x(metal::dot(d_13, d_13));
    float _e64 = sq_x(1.0f - _e61);
    float belly = (0.24f * _e64) * (1.0f - metal::smoothstep(1.8f, 5.8f, -(body_1.y)));
    bool loop_init_9 = true;
    while(true) {
        if (!loop_init_9) {
            uint _e150 = i_14;
            i_14 = _e150 + 1u;
        }
        loop_init_9 = false;
        uint _e79 = i_14;
        if (_e79 < 3u) {
        } else {
            break;
        }
        {
            uint _e82 = i_14;
            bool nose_2 = _e82 == 0u;
            uint _e87 = i_14;
            uint _e98 = i_14;
            float _e100 = g.gear[_e98];
            metal::float3 hub = metal::mkfloat3(nose_2 ? 0.0f : ((_e87 == 1u) ? -2.17f : 2.17f), (nose_2 ? -1.8f : -1.6f) + _e100, nose_2 ? -5.13f : 1.02f);
            metal::float4x4 _e108 = g.body;
            metal::float3 dz_3 = local_3 - (_e108 * metal::mkfloat4(hub, 0.0f)).xyz;
            float gap_6 = -(dz_3.y) - (nose_2 ? 0.3f : 0.4f);
            metal::float2 offset_5 = body_1.xz - hub.xz;
            float falloff_2 = (1.0f - metal::smoothstep(0.015f, 0.46f, gap_6)) * (1.0f - metal::smoothstep(-0.12f, 0.0f, dz_3.y));
            metal::float2 q_22 = offset_5 / metal::mkfloat2(0.56f, 0.76f);
            float _e139 = tire;
            float _e141 = sat_x(metal::dot(q_22, q_22));
            float _e144 = sq_x(1.0f - _e141);
            tire = metal::max(_e139, (0.68f * _e144) * falloff_2);
        }
        LOOP_IS_BOUNDED
    }
    float _e157 = g.controls.w;
    float _e161 = tire;
    return 1.0f - (metal::smoothstep(0.9f, 0.995f, _e157) * (belly + ((1.0f - belly) * _e161)));
}

inline F1Surface f1_forward_x(
    Surface s_22,
    metal::float3 p_72, metal::float3 n_27, float dist_16, float footprint_1,
    float light_5, float vis_3, metal::float3 c_23,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 finish = {};
    if ((s_22.paint.w >= 47.0f) && (s_22.paint.w <= 53.0f)) {
        if (s_22.paint.w == 51.0f) {
            float d_17 = metal::length(p_72.xz - metal::mkfloat2(2462.0f, -3302.0f));
            float _e2222 = g.eye.w;
            float _e2229 = noise_x(p_72.xz * 0.77f, noise_tex, repeat_samp);
            float ripple_2 = metal::sin(((d_17 * 3.1f) - (_e2222 * 3.8f)) + (_e2229 * 5.0f));
            metal::float3 _e2234 = c_23;
            return F1Surface { metal::mkfloat4((_e2234 * (0.86f + (0.18f * ripple_2))) + (metal::mkfloat3(0.11f) * metal::pow(metal::max(0.0f, ripple_2), 9.0f)), 0.0f), true };
        }
        if (s_22.paint.w == 52.0f) {
            float _e2260 = g.eye.w;
            float _e2267 = noise3__x((p_72 * 0.93f) - metal::mkfloat3(0.0f, 4.1f * _e2260, 0.0f), noise_tex, repeat_samp);
            metal::float3 _e2268 = c_23;
            return F1Surface { metal::mkfloat4(_e2268 * (0.55f + (1.1f * _e2267)), 0.0f), true };
        }
        if ((s_22.paint.w == 47.0f) || (s_22.paint.w == 53.0f)) {
            metal::float3 _e2286 = c_23;
            float _e2294 = g.sun.w;
            return F1Surface { metal::mkfloat4(_e2286 * metal::mix(4.2f, 0.79f, metal::smoothstep(0.24f, 0.79f, _e2294)), 0.0f), true };
        }
        if (s_22.paint.w == 49.0f) {
            metal::float4 _e2308 = g.eye;
            metal::float3 _e2312 = n_27;
            metal::float3 ray_12 = metal::reflect(metal::normalize(s_22.p - _e2308.xyz), _e2312);
            metal::float3 _e2314 = sky_from_x(p_72, ray_12, g, noise_tex, repeat_samp, twilight_map);
            metal::float3 soft = (_e2314 * 0.092f) + metal::mkfloat3(0.008f, 0.012f, 0.018f);
            metal::float3 _e2322 = c_23;
            float _e2324 = n_27.y;
            float _e2325 = sat_x(_e2324);
            return F1Surface { metal::mkfloat4(soft + (_e2322 * (0.34f + (0.12f * _e2325))), 0.0f), true };
        }
    }
    float material_1 = metal::rint(s_22.paint.w);
    if (material_1 >= 32.0f) {
        if (((s_22.paint.w == 33.0f) || (s_22.paint.w == 34.0f)) || (s_22.paint.w == 35.0f)) {
            bool metal_ = s_22.paint.w == 33.0f;
            metal::float4 _e2427 = g.eye;
            metal::float3 view_1 = metal::normalize(s_22.p - _e2427.xyz);
            metal::float3 _e2431 = n_27;
            metal::float3 ray_13 = metal::reflect(view_1, _e2431);
            metal::float3 _e2433 = n_27;
            float _e2436 = sat_x(metal::abs(metal::dot(view_1, _e2433)));
            metal::float4 _e2439 = g.sun;
            float _e2442 = sat_x(metal::dot(ray_13, _e2439.xyz));
            metal::float3 _e2445 = n_27;
            metal::float4 _e2448 = g.sun;
            float _e2451 = sat_x(metal::dot(_e2445, _e2448.xyz));
            float glint_1 = metal::pow(_e2442, 68.0f) * _e2451;
            float rim_6 = 0.046f + (0.34f * metal::pow(1.0f - _e2436, 4.0f));
            metal::float3 _e2461 = c_23;
            metal::float3 _e2462 = n_27;
            float _e2463 = vis_3;
            metal::float3 _e2466 = c_23;
            metal::float3 _e2467 = land_radiance_x(_e2461, p_72, _e2462, dist_16, light_5 * _e2463, s_22.part, _e2466, g, height_tex);
            finish = _e2467;
            if (metal_) {
                float _e2480 = sat_x(ray_13.y + 0.28f);
                float _e2486 = g.sun.w;
                metal::float3 _e2488 = finish;
                finish = _e2488 + ((metal::mix(metal::mkfloat3(0.076f, 0.066f, 0.054f), metal::mkfloat3(0.38f, 0.46f, 0.52f), _e2480) * rim_6) * _e2486);
                metal::float3 _e2490 = sunColor_x(g);
                float _e2493 = vis_3;
                metal::float3 _e2497 = finish;
                finish = _e2497 + ((((_e2490 * glint_1) * light_5) * _e2493) * 0.44f);
            } else {
                if (s_22.paint.w == 35.0f) {
                    float _e2511 = noise_x((p_72.xz * 2.4f) + metal::mkfloat2(p_72.y * 1.8f), noise_tex, repeat_samp);
                    metal::float3 _e2516 = finish;
                    finish = _e2516 * (0.71f + (0.48f * _e2511));
                } else {
                    metal::float3 _e2519 = finish;
                    finish = _e2519 * 0.78f;
                }
            }
            metal::float3 _e2521 = finish;
            return F1Surface { metal::mkfloat4(_e2521, 0.0f), true };
        }
        if (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f)) {
            metal::float3 _e2387 = c_23;
            metal::float3 _e2388 = n_27;
            metal::float3 _e2389 = wall_finish_x((material_1 == 64.0f) ? 39.0f : s_22.paint.w, _e2387, p_72, _e2388, footprint_1, noise_tex, repeat_samp);
            metal::float3 _e2390 = n_27;
            float _e2391 = vis_3;
            metal::float3 _e2394 = c_23;
            metal::float3 _e2395 = land_radiance_x(_e2389, p_72, _e2390, dist_16, light_5 * _e2391, s_22.part, _e2394, g, height_tex);
            return F1Surface { metal::mkfloat4(_e2395 * (1.0f - (0.18f * s_22.occlusion.y)), 0.0f), true };
        }
        if ((material_1 >= 54.0f) && (material_1 <= 60.0f)) {
            metal::float3 _e2343 = c_23;
            metal::float3 _e2344 = n_27;
            float _e2345 = vis_3;
            metal::float3 _e2347 = kovik_surface_x(material_1, _e2343, p_72, _e2344, dist_16, footprint_1, light_5 * _e2345, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
            return F1Surface { metal::mkfloat4(_e2347, 0.0f), true };
        }
        if (((material_1 == 32.0f) || (material_1 == 37.0f)) || (material_1 == 63.0f)) {
            metal::float3 _e2359 = n_27;
            metal::float3 _e2360 = c_23;
            float _e2361 = vis_3;
            metal::float3 _e2365 = facade_glass_x(p_72, _e2359, _e2360, light_5 * _e2361, footprint_1, material_1 == 37.0f, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
            return F1Surface { metal::mkfloat4(_e2365, 0.0f), true };
        }
    }
    metal::float3 _e2526 = n_27;
    float _e2527 = vis_3;
    metal::float3 _e2529 = district_paving_x(s_22.paint, p_72, footprint_1, _e2526, light_5 * _e2527, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    c_23 = _e2529;
    if ((((s_22.paint.w >= 24.0f) && (s_22.paint.w <= 28.0f)) || (s_22.paint.w == 46.0f)) || (s_22.paint.w == 48.0f)) {
        metal::float3 _e2549 = street_contact_x(p_72, dist_16, blocks, _buffer_sizes);
        metal::float3 _e2551 = c_23;
        c_23 = _e2551 * _e2549.x;
    }
    float _e2559 = n_27.y;
    if ((((material_1 >= 1.0f) && (material_1 <= 5.0f)) && (metal::abs(_e2559) < 0.58f)) || (s_22.paint.w == 31.0f)) {
        metal::float3 _e2569 = c_23;
        return F1Surface { metal::mkfloat4(_e2569, 0.0f), true };
    }
    return F1Surface { metal::mkfloat4(c_23, 0.0f), false };
}

__attribute__((always_inline)) inline metal::float4 x2_landscape_x(
    Surface s_22,
    metal::float3 x2_normal,
    float x2_footprint,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::depth2d<float, metal::access::sample> shadow_tex,
    metal::sampler shadow_sampler,
    metal::texture2d<float, metal::access::sample> sky_volume,
    metal::depth2d<float, metal::access::sample> district_depth,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const metal::float4* blocks,
    metal::depth2d<float, metal::access::sample> leafDepth,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 n_27 = {};
    float vis_3 = 0.0f;
    float jet_1 = 1.0f;
    metal::float3 c_23 = {};
    float foam_1 = {};
    metal::float3 froth_color = metal::mkfloat3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};
    float exposed = 1.0f;
    metal::float3 reflectedSky = metal::mkfloat3(0.0f);
    float contact_1 = 1.0f;
    metal::float4 _e5 = g.eye;
    metal::float4 _e9 = g.origin;
    metal::float3 p_72 = (s_22.part == 3.5f) ? (s_22.local + (_e5.xyz + _e9.xyz)) : s_22.local;
    metal::float3 _e22 = x2_normal;
    n_27 = _e22;
    metal::float4 _e27 = g.eye;
    float dist_16 = metal::length(s_22.p - _e27.xyz);
    metal::float3 _e44 = n_27;
    if ((((s_22.part == 3.5f) && (s_22.paint.w >= 53.9f)) && (s_22.paint.w < 60.1f)) && (metal::dot(_e44, s_22.local) > 0.0f)) {
        metal::float3 _e50 = n_27;
        n_27 = -(_e50);
    }
    float footprint_1 = x2_footprint;
    bool base_5 = s_22.part < 0.5f;
    bool _e60 = at_night_x(g);
    metal::float4 _e70 = g.pavement.inner[0];
    metal::float2 runway_q = p_72.xz - _e70.xy;
    bool airport_2 = (metal::abs(runway_q.x + 150.0f) < 710.0f) && (metal::abs(runway_q.y) < 2210.0f);
    bool _e90 = no_direct_sun_x(g);
    float _e99 = n_27.y;
    float _e108 = g.flap.w;
    float _e115 = g.controls.w;
    float _e122 = g.power.w;
    bool landing_1 = (((airport_2 && (base_5 || ((s_22.part == 1.0f) && (_e99 > 0.9f)))) && (_e108 < 0.5f)) && (_e115 > 0.9f)) && (_e122 < 12.0f);
    if (!(_e90)) {
        float _e128 = flight_sun_x(s_22.p, g, shadow_tex, shadow_sampler);
        if (landing_1) {
            jet_1 = _e128;
        }
        float _e131 = crown_sun_x(p_72, dist_16, g, shadow_sampler, leafDepth);
        vis_3 = (landing_1 ? 1.0f : _e128) * _e131;
        if ((((((base_5 || (s_22.part == 1.0f)) || (s_22.part == 7.0f)) || (s_22.part == 86.0f)) || (s_22.part == 89.0f)) || (s_22.part == 90.0f)) || (s_22.part == 3.0f)) {
            float _e157 = detail_sun_x(p_72, dist_16, g, nativeScene);
            float _e158 = vis_3;
            vis_3 = _e158 * _e157;
        }
        float _e163 = g.optics.x;
        if (_e163 < 0.5f) {
            float _e167 = district_shadow_x(s_22.p, g, shadow_sampler, district_depth);
            float _e168 = vis_3;
            vis_3 = _e168 * _e167;
        } else {
            float _e173 = g.origin.w;
            if (_e173 < 0.5f) {
                float _e176 = town_sun_x(p_72, dist_16, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
                float _e177 = vis_3;
                vis_3 = _e177 * _e176;
            }
        }
        if (((s_22.part == 7.0f) || (s_22.part == 86.0f)) || (s_22.part == 89.0f)) {
            float _e196 = vis_3;
            vis_3 = _e196 * (1.0f - (0.97f * s_22.occlusion.x));
        }
        bool _e199 = architectural_surface_x(s_22.part);
        float _e200 = vis_3;
        metal::float3 _e204 = n_27;
        metal::float4 _e207 = g.sun;
        if ((_e199 && (_e200 > 0.04f)) && (metal::dot(_e204, _e207.xyz) > 0.0f)) {
            float _e213 = building_eclipse_x(p_72, g, repeat_samp, height_tex, nativeRelief, ridge_mask, blocks, _buffer_sizes);
            float _e218 = vis_3;
            vis_3 = _e218 * (1.0f - (0.97f * _e213));
        }
    }
    c_23 = s_22.paint.xyz;
    float _e226 = fbm_x(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility_x(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    const F1Surface valueF1 = f1_forward_x(s_22, p_72, n_27, dist_16, footprint_1, light_5, vis_3, c_23, g, noise_tex, repeat_samp, height_tex, twilight_map, sky_volume, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, _buffer_sizes);
    c_23 = valueF1.color.xyz;
    if (landing_1) {
        float _e3030 = gear_contact_x(s_22.p, g);
        contact_1 = _e3030;
    }
    metal::float3 lit_9 = c_23;
    if (!(valueF1.complete)) {
        metal::float3 _e3031 = c_23;
        metal::float3 _e3032 = n_27;
        float _e3033 = vis_3;
        float _e3038 = jet_1;
        float _e3039 = contact_1;
        metal::float3 _e3040 = ground_radiance_x(_e3031, p_72, _e3032, dist_16, light_5 * _e3033, s_22.part, s_22.paint.xyz, _e3038, _e3039, g, height_tex);
        lit_9 = _e3040 * (1.0f - (0.18f * (base_5 ? 0.0f : s_22.occlusion.y)));
    }
    metal::float3 _e3051 = fog_x(lit_9, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e3052 = tonemap_x(_e3051);
    return _e3052;
}
#define ARM_LIGHT(s, n, fp) x2_landscape_x(s, n, fp, g, noise_tex, repeat_samp, height_tex, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, leafDepth, _buffer_sizes)
inline facade_fsOutput arm_resolve(X2Screen v, X2G60 q, X2_RESOURCES) {
    const Surface s = { v.pos, q.a.xyz, q.c.xyz, metal::mkfloat4(q.c.w, q.d, q.b.w), q.b.xyz, 3.5f, metal::mkfloat2(0.0f) };
    return facade_fsOutput { ARM_LIGHT(s, q.c.xyz, q.a.w) };
}
metal::float2 rotate_f(
    metal::float2 v_11,
    float a_4
) {
    return metal::mkfloat2((metal::cos(a_4) * v_11.x) - (metal::sin(a_4) * v_11.y), (metal::sin(a_4) * v_11.x) + (metal::cos(a_4) * v_11.y));
}

float sat_f(
    float v_12
) {
    return metal::clamp(v_12, 0.0f, 1.0f);
}

float sq_f(
    float v_13
) {
    return v_13 * v_13;
}

float noise_f(
    metal::float2 p_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 i_17 = metal::floor(p_2);
    metal::float2 v_22 = metal::fract(p_2);
    metal::float4 _e20 = noise_tex.sample(repeat_samp, ((i_17 + ((v_22 * v_22) * (metal::mkfloat2(3.0f) - (2.0f * v_22)))) + metal::mkfloat2(0.5f)) / metal::mkfloat2(256.0f), metal::level(0.0f));
    return _e20.x;
}

float noise3__f(
    metal::float3 p_3,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 i_18 = metal::floor(p_3);
    metal::float3 f_5 = metal::fract(p_3);
    metal::float3 a_10 = (f_5 * f_5) * (metal::mkfloat3(3.0f) - (2.0f * f_5));
    metal::float2 u_4 = ((i_18.xy + (metal::mkfloat2(37.0f, 17.0f) * i_18.z)) + a_10.xy) + metal::mkfloat2(0.5f);
    metal::float4 _e28 = noise_tex.sample(repeat_samp, u_4 / metal::mkfloat2(256.0f), metal::level(0.0f));
    metal::float2 v_23 = _e28.xy;
    return metal::mix(v_23.x, v_23.y, a_10.z);
}

float fbm_f(
    metal::float2 p_4,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 u = {};
    float s_19 = 0.0f;
    float k_1 = 0.53f;
    int i_6 = 0;
    metal::float2x2 r_8 = metal::mkfloat2x2(metal::mkfloat2(1.58f, 1.29f), metal::mkfloat2(-1.29f, 1.58f));
    u = p_4;
    bool loop_init = true;
    while(true) {
        if (!loop_init) {
            int _e33 = i_6;
            i_6 = _e33 + 1;
        }
        loop_init = false;
        int _e15 = i_6;
        if (_e15 < 5) {
        } else {
            break;
        }
        {
            float _e18 = k_1;
            metal::float2 _e19 = u;
            float _e20 = noise_f(_e19, noise_tex, repeat_samp);
            float _e22 = s_19;
            s_19 = _e22 + (_e18 * _e20);
            metal::float2 _e24 = u;
            u = (r_8 * _e24) + metal::mkfloat2(1.43f);
            float _e30 = k_1;
            k_1 = _e30 * 0.5f;
        }
        LOOP_IS_BOUNDED
    }
    float _e35 = s_19;
    return _e35;
}

float bed_f(
    metal::float2 xz_1,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    float edge = static_cast<float>(metal::mkuint2(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
    metal::float2 uv_5 = metal::clamp((xz_1 * (edge / 49152.0f)) + metal::mkfloat2(0.5f * edge), metal::mkfloat2(0.0f), metal::mkfloat2(edge - 0.001f));
    metal::int2 m = metal::cv<metal::int2>(uv_5);
    metal::float2 d_6 = metal::fract(uv_5);
    metal::float4 _e25 = height_tex.read(metal::mkuint2(m), 0);
    float a_11 = _e25.x;
    metal::float4 _e33 = height_tex.read(metal::mkuint2(m + metal::mkint2(1, 0)), 0);
    float b_3 = _e33.x;
    metal::float4 _e41 = height_tex.read(metal::mkuint2(m + metal::mkint2(0, 1)), 0);
    float c_25 = _e41.x;
    metal::float4 _e48 = height_tex.read(metal::mkuint2(m + metal::mkint2(1)), 0);
    float e = _e48.x;
    return ((d_6.x + d_6.y) > 1.0f) ? ((e + ((c_25 - e) * (1.0f - d_6.x))) + ((b_3 - e) * (1.0f - d_6.y))) : ((a_11 + ((b_3 - a_11) * d_6.x)) + ((c_25 - a_11) * d_6.y));
}

bool no_direct_sun_f(
    const Globals& g
) {
    return false;
}

float district_shadow_f(
    metal::float3 p_5,
    const Globals& g,
    metal::sampler shadow_sampler,
    metal::depth2d<float, metal::access::sample> district_depth
) {
    bool _e1 = no_direct_sun_f(g);
    if (_e1) {
        return 1.0f;
    }
    float _e6 = g.optics.x;
    if (_e6 > 0.5f) {
        return 1.0f;
    }
    metal::float4x4 _e12 = g.district;
    metal::float4 v_24 = _e12 * metal::mkfloat4(p_5, 1.0f);
    metal::float2 uv_6 = (v_24.xy * metal::mkfloat2(0.5f, -0.5f)) + metal::mkfloat2(0.5f);
    float edge_1 = metal::max(metal::abs(uv_6.x - 0.5f), metal::abs(uv_6.y - 0.5f));
    if (((edge_1 > 0.498f) || (v_24.z <= 0.0f)) || (v_24.z >= 1.0f)) {
        return 1.0f;
    }
    float visibility_1 = district_depth.sample_compare(site(0,shadow_sampler), uv_6, v_24.z - 0.00049f, metal::level(0.0f));
    return metal::mix(0.26f + (0.74f * visibility_1), 1.0f, metal::smoothstep(0.424f, 0.495f, edge_1));
}

metal::float4 tonemap_f(
    metal::float3 c_8
) {
    metal::float3 x_1 = metal::max(metal::mkfloat3(0.0f), c_8 * 1.02f);
    return metal::mkfloat4(metal::clamp((x_1 * ((2.51f * x_1) + metal::mkfloat3(0.03f))) / ((x_1 * ((2.43f * x_1) + metal::mkfloat3(0.59f))) + metal::mkfloat3(0.14f)), metal::mkfloat3(0.0f), metal::mkfloat3(1.0f)), 1.0f);
}

bool period_has_f(
    uint bit,
    const Globals& g
) {
    return false;
}

bool sunset_f(
    const Globals& g
) {
    bool _e1 = period_has_f(PERIOD_PURPLE_SKY, g);
    return _e1;
}

metal::float3 late_fill_f(
    const Globals& g
) {
    float _e9 = g.atmosphere.y;
    float _e13 = g.climate.x;
    float _e14 = sat_f(_e13);
    return metal::mix(metal::mkfloat3(1.0f), metal::mkfloat3(0.81f, 0.66f, 1.08f), _e9 * (1.0f - (0.4f * _e14)));
}

bool at_night_f(
    const Globals& g
) {
    return false;
}

bool afterglow_f(
    const Globals& g
) {
    bool _e0 = sunset_f(g);
    bool _e1 = no_direct_sun_f(g);
    return _e0 && _e1;
}

float twilight_f(
    const Globals& g
) {
    float _e4 = g.climate.x;
    float _e5 = sat_f(_e4);
    float _e13 = g.sun.w;
    float _e19 = g.sun.w;
    bool _e23 = afterglow_f(g);
    return (((_e13 > 0.0f) && (_e19 < 0.5f)) || _e23) ? (1.0f - (0.78f * _e5)) : 0.0f;
}

float city_halo_f(
    metal::float2 p_6
) {
    metal::float2 core = (p_6 - metal::mkfloat2(2250.0f, -2970.0f)) * metal::mkfloat2(0.0003f, 0.00023f);
    metal::float2 port = (p_6 - metal::mkfloat2(1010.0f, 6200.0f)) * metal::mkfloat2(0.00049f, 0.00034f);
    return metal::exp2(-(metal::dot(core, core))) + (0.46f * metal::exp2(-(metal::dot(port, port))));
}

metal::float3 sunColor_f(
    const Globals& g
) {
    bool _e0 = no_direct_sun_f(g);
    if (_e0) {
        return metal::mkfloat3(0.0f);
    }
    float _e14 = g.sun.w;
    bool _e20 = sunset_f(g);
    metal::float3 dry = _e20 ? metal::mkfloat3(1.08f, 0.465f, 0.216f) : metal::mix(metal::mkfloat3(1.0f, 0.592f, 0.303f), metal::mkfloat3(1.05f, 0.959f, 0.833f), _e14);
    float _e25 = g.climate.x;
    float _e33 = g.climate.x;
    float _e36 = sat_f(_e33 - 1.0f);
    return dry * ((1.0f - (0.105f * _e25)) - (0.16f * _e36));
}

metal::float3 horizon_f(
    const Globals& g
) {
    bool _e0 = at_night_f(g);
    if (_e0) {
        return metal::mkfloat3(0.008f, 0.017f, 0.042f);
    }
    bool _e5 = sunset_f(g);
    if (_e5) {
        float _e17 = g.climate.x;
        float _e20 = sat_f(_e17 * 0.46f);
        return metal::mix(metal::mkfloat3(0.205f, 0.137f, 0.26f), metal::mkfloat3(0.168f, 0.142f, 0.191f), _e20);
    }
    float _e33 = g.sun.w;
    metal::float3 clear = metal::mix(metal::mkfloat3(0.49f, 0.339f, 0.241f), metal::mkfloat3(0.399f, 0.528f, 0.682f), _e33);
    float _e46 = g.sun.w;
    metal::float3 overcast = metal::mix(metal::mkfloat3(0.287f, 0.237f, 0.216f), metal::mkfloat3(0.336f, 0.407f, 0.462f), _e46);
    float _e51 = g.climate.x;
    float _e54 = sat_f(_e51 * 0.46f);
    return metal::mix(clear, overcast, _e54);
}

metal::float2 marine_drift_f(
    const Globals& g
) {
    metal::float4 _e2 = g.optics;
    return _e2.zw;
}

metal::float3 marine_scatter_f(
    metal::float3 rd,
    const Globals& g
) {
    metal::float4 _e3 = g.sun;
    float _e6 = sat_f(metal::dot(rd, _e3.xyz));
    float _e7 = sq_f(_e6);
    float _e8 = sq_f(_e7);
    bool _e9 = sunset_f(g);
    if (_e9) {
        float _e27 = g.climate.x;
        float _e30 = sat_f(_e27 * 0.5f);
        return metal::mkfloat3(0.081f, 0.11f, 0.176f) + (((metal::mkfloat3(0.235f, 0.101f, 0.044f) * _e8) * (0.32f + (0.68f * _e8))) * (1.0f - (0.8f * _e30)));
    }
    metal::float3 _e37 = horizon_f(g);
    metal::float3 _e43 = sunColor_f(g);
    return (_e37 * metal::mkfloat3(0.8f, 0.853f, 0.914f)) + ((_e43 * _e8) * (0.043f + (0.13f * _e8)));
}

metal::float3 twilight_sky_f(
    metal::float3 rd_1,
    const Globals& g
) {
    metal::float3 c_9 = {};
    float y_1 = metal::max(rd_1.y, 0.0f);
    metal::float4 _e7 = g.sun;
    float az = metal::dot(rd_1.xz, metal::normalize(_e7.xz));
    float _e11 = sat_f(az);
    float _e13 = sat_f(-(az));
    float _e17 = g.sun.y;
    float dep = metal::max(-(_e17), 0.0f);
    float _e24 = g.climate.x;
    float _e27 = sat_f(_e24 * 0.5f);
    float _e33 = g.origin.y;
    float _e37 = g.eye.y;
    float haze = _e27 * (1.0f - metal::smoothstep(2300.0f, 4200.0f, _e33 + _e37));
    metal::float3 zenith = metal::mix(metal::mkfloat3(0.065f, 0.095f, 0.183f), metal::mkfloat3(0.036f, 0.061f, 0.156f), metal::smoothstep(0.3f, 0.96f, y_1));
    c_9 = metal::mix(metal::mkfloat3(0.18f, 0.17f, 0.222f), zenith, 1.0f - metal::exp(-(y_1) * 4.3f));
    metal::float3 _e79 = c_9;
    c_9 = _e79 + ((((metal::mkfloat3(0.95f, 0.195f, 0.008f) * metal::exp(-(y_1) * 36.0f)) * _e11) * _e11) * _e11);
    float _e89 = sq_f((y_1 - 0.046f) * 18.0f);
    metal::float3 _e95 = c_9;
    c_9 = _e95 + (((metal::mkfloat3(0.44f, 0.148f, 0.01f) * metal::exp(-(_e89))) * _e11) * _e11);
    float _e105 = sq_f((y_1 - 0.145f) * 8.5f);
    metal::float3 _e115 = c_9;
    c_9 = _e115 + (((metal::mkfloat3(0.15f, 0.058f, 0.074f) * metal::exp(-(_e105))) * _e11) * (0.4f + (0.6f * _e11)));
    float _e125 = sq_f((y_1 - 0.29f) * 5.0f);
    metal::float3 _e134 = c_9;
    c_9 = _e134 + ((metal::mkfloat3(0.039f, 0.027f, 0.05f) * metal::exp(-(_e125))) * (0.35f + (0.65f * _e11)));
    float top = 0.016f + (0.95f * dep);
    float reach_1 = metal::smoothstep(0.05f, 0.85f, _e13);
    float shadow_1 = 1.0f - metal::smoothstep(top - 0.028f, top + 0.025f, y_1);
    metal::float3 _e150 = c_9;
    c_9 = metal::mix(_e150, metal::mkfloat3(0.055f, 0.134f, 0.215f), (shadow_1 * reach_1) * 0.94f);
    float _e168 = sq_f(((y_1 - top) - 0.062f) / 0.048f);
    metal::float3 _e173 = c_9;
    c_9 = _e173 + ((metal::mkfloat3(0.125f, 0.047f, 0.062f) * metal::exp(-(_e168))) * reach_1);
    metal::float3 _e175 = c_9;
    return metal::mix(_e175, metal::mkfloat3(0.148f, 0.122f, 0.19f), haze * 0.85f);
}

float tw_sun_reach_f(
    metal::float3 p_7,
    const Globals& g
) {
    float _e4 = g.sun.y;
    metal::float4 _e9 = g.sun;
    float dep_1 = -(_e4) - (metal::dot(p_7.xz, metal::normalize(_e9.xz)) / EARTH_RADIUS);
    return metal::smoothstep(-0.0046f, 0.0046f, metal::sqrt((2.0f * metal::max(p_7.y, 0.0f)) / EARTH_RADIUS) - dep_1);
}

float tw_footprint_f(
    float t_3,
    metal::float3 rd_2,
    const Globals& g
) {
    float _e7 = g.size.y;
    return ((t_3 * 1.1f) / metal::max(_e7, 240.0f)) / metal::max(metal::abs(rd_2.y), 0.06f);
}

metal::float3 tw_sheet_f(
    metal::float3 c_10,
    metal::float3 eye,
    metal::float3 rd_3,
    float limit,
    bool high,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    float alt = high ? TW_HIGH_ALT : TW_MID_ALT;
    float t_6 = (alt - eye.y) / (((rd_3.y >= 0.0f) ? 1.0f : -1.0f) * metal::max(metal::abs(rd_3.y), 0.00001f));
    metal::float2 far_1 = high ? metal::mkfloat2(42000.0f, 88000.0f) : metal::mkfloat2(24000.0f, 52000.0f);
    if (((t_6 <= 0.0f) || (t_6 >= limit)) || (t_6 >= far_1.y)) {
        return c_10;
    }
    metal::float2 w_2 = eye.xz + (rd_3.xz * t_6);
    float _e40 = tw_footprint_f(t_6, rd_3, g);
    metal::float2 uv_7 = (w_2 / metal::mkfloat2(245760.0f)) + metal::mkfloat2(0.5f);
    if (metal::any(metal::abs(uv_7 - metal::mkfloat2(0.5f)) > metal::mkfloat2(0.499f))) {
        return c_10;
    }
    metal::float4 _e58 = twilight_map.sample(repeat_samp, uv_7, metal::level(0.0f));
    metal::float2 cover = _e58.xy;
    float amount = high ? cover.x : cover.y;
    if (amount < 0.002f) {
        return c_10;
    }
    metal::float2 _e66 = rotate_f(w_2, -0.47f);
    float _e71 = noise_f(_e66 * metal::mkfloat2(0.003f, 0.009f), noise_tex, repeat_samp);
    float _e74 = noise_f(w_2 * 0.0137f, noise_tex, repeat_samp);
    float dens = amount * metal::mix((0.52f + (0.65f * _e71)) + (0.3f * _e74), 1.0f, metal::smoothstep(48.0f, 260.0f, _e40));
    float alpha_2 = (dens * metal::smoothstep(0.0f, 60.0f, t_6)) * (1.0f - metal::smoothstep(far_1.x, far_1.y, t_6));
    if (alpha_2 < 0.002f) {
        return c_10;
    }
    float _e103 = tw_sun_reach_f(metal::mkfloat3(w_2.x, alt, w_2.y), g);
    float _e107 = g.climate.x;
    float _e110 = sat_f(_e107 * 0.5f);
    float lit_2 = _e103 * (1.0f - (0.62f * _e110));
    metal::float4 _e118 = g.sun;
    float _e121 = sat_f(metal::dot(rd_3, _e118.xyz));
    float thin = 1.0f - metal::smoothstep(0.12f, 0.68f, dens);
    metal::float3 shade_1 = high ? metal::mkfloat3(0.118f, 0.09f, 0.156f) : metal::mkfloat3(0.074f, 0.06f, 0.132f);
    float _e144 = sq_f(_e121);
    float _e145 = sq_f(_e144);
    metal::float3 warm = metal::mix(metal::mkfloat3(0.64f, 0.24f, 0.27f), metal::mkfloat3(0.9f, 0.47f, 0.23f), _e145);
    metal::float3 light_3 = (shade_1 * (0.86f + (0.14f * thin))) + (((warm * lit_2) * (0.3f + (0.42f * thin))) * (0.55f + (((0.95f * _e121) * _e121) * _e121)));
    metal::float3 _e166 = marine_scatter_f(rd_3, g);
    return metal::mix(c_10, metal::mix(light_3, _e166, 0.75f * (1.0f - metal::exp(-(t_6) / 46000.0f))), alpha_2);
}

metal::float3 twilight_clouds_f(
    metal::float3 c_11,
    metal::float3 eye_1,
    metal::float3 rd_4,
    float limit_1,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    if (eye_1.y < 5750.0f) {
        metal::float3 _e8 = tw_sheet_f(c_11, eye_1, rd_4, limit_1, true, g, noise_tex, repeat_samp, twilight_map);
        metal::float3 _e10 = tw_sheet_f(_e8, eye_1, rd_4, limit_1, false, g, noise_tex, repeat_samp, twilight_map);
        return _e10;
    }
    metal::float3 _e12 = tw_sheet_f(c_11, eye_1, rd_4, limit_1, false, g, noise_tex, repeat_samp, twilight_map);
    metal::float3 _e14 = tw_sheet_f(_e12, eye_1, rd_4, limit_1, true, g, noise_tex, repeat_samp, twilight_map);
    return _e14;
}

metal::float3 twilight_veil_f(
    metal::float3 c_12,
    metal::float3 ray,
    float d,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    bool _e3 = afterglow_f(g);
    if (!(_e3)) {
        return c_12;
    }
    metal::float4 _e7 = g.origin;
    metal::float4 _e11 = g.eye;
    metal::float3 _e18 = twilight_clouds_f(c_12, _e7.xyz + _e11.xyz, ray / metal::mkfloat3(metal::max(0.001f, d)), d, g, noise_tex, repeat_samp, twilight_map);
    return _e18;
}

metal::float3 twilight_distance_f(
    metal::float3 rd_5,
    metal::float3 eye_2,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    float dep_2 = metal::sqrt((2.0f * metal::max(eye_2.y, 0.0f)) / EARTH_RADIUS);
    float sea = metal::smoothstep(metal::max(0.0f, dep_2 - 0.005f), dep_2 + 0.005f, -(rd_5.y));
    metal::float3 _e19 = twilight_sky_f(rd_5, g);
    metal::float3 _e20 = marine_scatter_f(rd_5, g);
    metal::float3 haze_1 = metal::mix(_e19, _e20 * 0.82f, sea);
    metal::float3 _e25 = twilight_clouds_f(haze_1, eye_2, rd_5, 1000000000.0f, g, noise_tex, repeat_samp, twilight_map);
    return _e25;
}

metal::float3 sky_from_f(
    metal::float3 world,
    metal::float3 rd_6,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    metal::float3 c_13 = {};
    bool _e2 = at_night_f(g);
    if (_e2) {
        float y_2 = metal::max(0.0f, rd_6.y);
        float air = metal::exp(-5.2f * y_2);
        metal::float3 _e13 = horizon_f(g);
        return metal::mix(metal::mkfloat3(0.002f, 0.0055f, 0.019f), _e13, air);
    }
    metal::float4 _e17 = g.sun;
    float _e20 = sat_f(metal::dot(rd_6, _e17.xyz));
    float y_3 = metal::max(rd_6.y, 0.0f);
    float _e35 = g.sun.w;
    metal::float3 clear_1 = metal::mix(metal::mkfloat3(0.024f, 0.096f, 0.202f), metal::mkfloat3(0.015f, 0.094f, 0.295f), _e35);
    float _e40 = g.climate.x;
    float _e43 = sat_f(_e40 * 0.5f);
    float _e49 = g.origin.y;
    float _e53 = g.eye.y;
    float above = metal::smoothstep(2300.0f, 4200.0f, _e49 + _e53);
    bool _e56 = afterglow_f(g);
    if (_e56) {
        if ((world.y > 0.0f) && (rd_6.y < 0.0f)) {
            metal::float3 _e64 = twilight_distance_f(rd_6, world, g, noise_tex, repeat_samp, twilight_map);
            return _e64;
        }
        metal::float3 _e65 = twilight_sky_f(rd_6, g);
        metal::float3 _e67 = twilight_clouds_f(_e65, world, rd_6, 1000000000.0f, g, noise_tex, repeat_samp, twilight_map);
        return _e67;
    }
    bool _e68 = sunset_f(g);
    if (_e68) {
        float haze_2 = _e43 * (1.0f - above);
        metal::float3 violet = metal::mix(metal::mkfloat3(0.063f, 0.052f, 0.18f), metal::mkfloat3(0.042f, 0.032f, 0.121f), metal::smoothstep(0.31f, 0.94f, y_3));
        metal::float3 _e84 = horizon_f(g);
        metal::float3 belt = metal::mix(_e84, violet, 1.0f - metal::exp(-(y_3) * 5.7f));
        float _e100 = sq_f((y_3 - 0.115f) * 7.4f);
        metal::float3 rose = metal::mkfloat3(0.075f, 0.019f, 0.027f) * metal::exp(-(_e100));
        metal::float3 glow = (metal::mkfloat3(0.55f, 0.187f, 0.036f) * metal::pow(_e20, 6.0f)) * metal::exp(-(y_3) * 3.2f);
        metal::float3 _e116 = sunColor_f(g);
        metal::float3 disc = _e116 * (((0.295f * metal::pow(_e20, 23.0f)) + (0.65f * metal::pow(_e20, 162.0f))) + (1.22f * metal::pow(_e20, 920.0f)));
        return metal::mix(((belt + rose) + glow) + disc, metal::mkfloat3(0.155f, 0.127f, 0.196f) + (0.24f * disc), haze_2 * 0.88f);
    }
    metal::float3 zenith_1 = metal::mix(clear_1, metal::mkfloat3(0.136f, 0.206f, 0.303f), _e43 * (1.0f - above));
    metal::float3 _e153 = horizon_f(g);
    c_13 = metal::mix(_e153, zenith_1, 1.0f - metal::exp(-(y_3) * metal::mix(6.2f, 3.6f, _e43)));
    metal::float3 _e164 = sunColor_f(g);
    metal::float3 _e185 = c_13;
    c_13 = _e185 + (_e164 * ((((0.166f * metal::pow(_e20, 4.0f)) + (0.454f * metal::pow(_e20, 23.0f))) + (0.81f * metal::pow(_e20, 162.0f))) + (1.02f * metal::pow(_e20, 920.0f))));
    metal::float3 _e187 = c_13;
    return _e187;
}

metal::float3 skyBase_f(
    metal::float3 rd_7,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    metal::float4 _e3 = g.origin;
    metal::float4 _e7 = g.eye;
    metal::float3 _e10 = sky_from_f(_e3.xyz + _e7.xyz, rd_7, g, noise_tex, repeat_samp, twilight_map);
    return _e10;
}

metal::float3 plunge_mist_f(
    metal::float3 c_14,
    metal::float3 eye_3,
    metal::float3 rd_8,
    float d_1,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    type_6 pools = type_6 {metal::mkfloat4(9010.0f, 907.0f, -4660.0f, 92.0f), metal::mkfloat4(5058.0f, 863.0f, -7276.0f, 65.0f), metal::mkfloat4(5625.0f, 502.0f, -4142.0f, 72.0f)};
    metal::float4 pivot = pools.inner[(eye_3.x > 7300.0f) ? 0 : ((eye_3.z < -5710.0f) ? 1 : 2)];
    metal::float3 q_12 = eye_3 - pivot.xyz;
    if (metal::dot(q_12, q_12) > 1260000.0f) {
        return c_14;
    }
    metal::float3 inv = metal::mkfloat3(1.0f) / metal::mkfloat3(98.0f, 55.0f, pivot.w * 1.27f);
    metal::float3 axis = rd_8 * inv;
    metal::float3 origin = q_12 * inv;
    float norm = metal::dot(axis, axis);
    float mid = -(metal::dot(origin, axis)) / norm;
    metal::float3 closest = origin + (mid * axis);
    float delta = 1.0f - metal::dot(closest, closest);
    if (delta <= 0.0f) {
        return c_14;
    }
    float radius = metal::sqrt(delta / norm);
    float enter = metal::max(0.0f, mid - radius);
    float leave = metal::min(d_1, mid + radius);
    if (enter >= leave) {
        return c_14;
    }
    float _e83 = g.eye.w;
    metal::float3 uv_8 = ((q_12 + ((rd_8 * (enter + leave)) * 0.5f)) * 0.049f) + (metal::mkfloat3(0.47f, -0.58f, 0.17f) * _e83);
    float _e86 = noise3__f(uv_8, noise_tex, repeat_samp);
    float _e91 = noise3__f(uv_8 * 2.4f, noise_tex, repeat_samp);
    float plume = (_e86 * 0.67f) + (_e91 * 0.33f);
    float scatter = (1.0f - metal::exp((-0.017f * (leave - enter)) * delta)) * (0.26f + (0.74f * plume));
    float _e114 = g.sun.w;
    return metal::mix(c_14, metal::mkfloat3(0.52f, 0.64f, 0.7f) * (0.49f + (0.51f * _e114)), scatter);
}

metal::float2 interval_f(
    float y,
    float dy,
    float max_dist
) {
    float inv_1 = ((dy >= 0.0f) ? 1.0f : -1.0f) / metal::max(0.00001f, metal::abs(dy));
    float a_12 = (LOW - y) * inv_1;
    float b_4 = (HIGH - y) * inv_1;
    return metal::mkfloat2(metal::max(0.0f, metal::min(a_12, b_4)), metal::min(metal::max(a_12, b_4), max_dist));
}

metal::float3 wind_coord_f(
    metal::float3 p_8,
    const Globals& g
) {
    bool _e1 = afterglow_f(g);
    if (_e1) {
        return (p_8 * metal::mkfloat3(0.00037f, 0.00064f, 0.00037f)) + metal::mkfloat3(0.0f, 42.0f, 3.81f);
    }
    float shear = (p_8.y - 2560.0f) * 0.00034f;
    metal::float2 _e17 = marine_drift_f(g);
    float _e28 = g.eye.w;
    metal::float3 drift = (metal::mkfloat3(9.6f + (shear * 5.0f), 0.25f, -3.2f) * _e28) - (metal::mkfloat3(_e17.x, 0.0f, _e17.y) * 1.54f);
    return ((p_8 + drift) * metal::mkfloat3(0.00037f, 0.00064f, 0.00037f)) + metal::mkfloat3(0.0f, 42.0f, 3.81f);
}

float mass_f(
    metal::float3 q_4,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e1 = noise3__f(q_4, noise_tex, repeat_samp);
    float _e6 = noise3__f(q_4 * 2.16f, noise_tex, repeat_samp);
    float _e12 = noise3__f(q_4 * 4.48f, noise_tex, repeat_samp);
    return ((0.59f * _e1) + (0.26f * _e6)) + (0.125f * _e12);
}

float cloud_density_f(
    metal::float3 pos,
    float ds,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float curl = 0.5f;
    float grit = 0.5f;
    bool _e2 = afterglow_f(g);
    float _e6 = g.climate.x;
    if (_e2 && (_e6 == 0.0f)) {
        return 0.0f;
    }
    metal::float3 _e11 = wind_coord_f(pos, g);
    float h_1 = (pos.y - LOW) / 2100.0f;
    float _e17 = mass_f(_e11, noise_tex, repeat_samp);
    bool _e20 = at_night_f(g);
    float _e28 = sq_f((pos.y - 2660.0f) / 958.0f);
    float _e35 = g.climate.x;
    float bulk = ((_e17 - (_e20 ? 0.536f : 0.576f)) - (0.285f * _e28)) + (0.052f * _e35);
    if (bulk < -0.174f) {
        return 0.0f;
    }
    float _e47 = g.eye.w;
    bool _e52 = afterglow_f(g);
    float _e58 = noise3__f((_e11 * 10.1f) + metal::mkfloat3(0.0f, _e52 ? 0.0f : (-(_e47) * 0.009f), 0.0f), noise_tex, repeat_samp);
    if (ds < 360.0f) {
        float _e69 = noise3__f((_e11 * 23.0f) + metal::mkfloat3(_e58), noise_tex, repeat_samp);
        curl = metal::mix(_e69, 0.5f, metal::smoothstep(96.0f, 360.0f, ds));
    }
    if (ds < 172.0f) {
        float _e79 = curl;
        float _e82 = noise3__f((_e11 * 53.0f) - metal::mkfloat3(_e79), noise_tex, repeat_samp);
        grit = metal::mix(_e82, 0.5f, metal::smoothstep(48.0f, 172.0f, ds));
    }
    float _e90 = curl;
    float _e94 = grit;
    float details = ((0.085f * _e58) + (0.051f * _e90)) + (0.027f * _e94);
    float padding = metal::smoothstep(0.27f, 0.68f, h_1) * (1.0f - metal::smoothstep(0.74f, 0.98f, h_1));
    float _e118 = curl;
    float d_7 = ((bulk + details) - (((1.0f - padding) * 0.031f) * (1.0f - _e58))) + ((0.021f * padding) * (_e118 - 0.5f));
    float _e125 = sat_f(d_7 * 7.8f);
    return (_e125 * metal::smoothstep(0.0f, 0.21f, h_1)) * (1.0f - metal::smoothstep(0.69f, 1.0f, h_1));
}

metal::float3 density_color_f(
    metal::float3 pl,
    float den,
    float sun,
    float ds_1,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float nearMass = {};
    float far = {};
    float _e9 = sat_f((pl.y - 1770.0f) * 0.00056f);
    float _e13 = g.climate.x;
    float _e16 = sat_f(0.5f * _e13);
    bool _e17 = at_night_f(g);
    if (_e17) {
        float _e19 = city_halo_f(pl.xz);
        float lower = (1.0f - metal::smoothstep(0.14f, 0.78f, _e9)) * (0.54f + (0.46f * den));
        return (NIGHT_CLOUD * (0.75f + (0.54f * _e9))) + ((CITY_UPLIGHT * _e19) * lower);
    }
    metal::float4 _e42 = g.sun;
    metal::float3 _e47 = wind_coord_f(pl + (_e42.xyz * 107.0f), g);
    metal::float4 _e50 = g.sun;
    metal::float3 _e55 = wind_coord_f(pl + (_e50.xyz * 415.0f), g);
    float _e56 = noise3__f(_e47, noise_tex, repeat_samp);
    float _e61 = noise3__f(_e47 * 2.16f, noise_tex, repeat_samp);
    nearMass = ((0.59f * _e56) + (0.26f * _e61)) + 0.0625f;
    if (ds_1 < 205.0f) {
        float _e72 = noise3__f(_e47 * 4.48f, noise_tex, repeat_samp);
        float _e83 = nearMass;
        nearMass = _e83 + ((0.125f * (_e72 - 0.5f)) * (1.0f - metal::smoothstep(85.0f, 205.0f, ds_1)));
    }
    float _e85 = nearMass;
    float _e96 = sq_f((pl.y - 2660.0f) / 958.0f);
    float _e102 = sat_f((((_e85 - 0.483f) + (0.102f * _e16)) - (0.285f * _e96)) * 7.4f);
    float _e103 = noise3__f(_e55, noise_tex, repeat_samp);
    far = (0.59f * _e103) + 0.1925f;
    float _e112 = g.origin.w;
    if ((_e112 < 0.5f) && (ds_1 < 520.0f)) {
        float _e125 = noise3__f(_e55 * 2.16f, noise_tex, repeat_samp);
        float _e130 = noise3__f(_e55 * 4.48f, noise_tex, repeat_samp);
        float _e137 = far;
        far = _e137 + ((1.0f - metal::smoothstep(180.0f, 520.0f, ds_1)) * (((0.26f * _e125) + (0.125f * _e130)) - 0.1925f));
    }
    float _e139 = far;
    float _e147 = sat_f(((_e139 - 0.466f) + (0.102f * _e16)) * 5.0f);
    float direct_2 = metal::exp((-1.84f * _e102) - (1.06f * _e147));
    float _e159 = sat_f(0.49f + ((den - _e102) * 0.67f));
    metal::float3 skylight = metal::mix(metal::mkfloat3(0.067f, 0.094f, 0.145f), metal::mkfloat3(0.37f, 0.469f, 0.575f), _e9) * (1.0f - (0.19f * _e16));
    float forward = (0.56f + (metal::pow(sun, 7.0f) * 0.93f)) + (metal::pow(sun, 32.0f) * 1.76f);
    float multiple = metal::exp((-0.46f * _e102) - (0.26f * _e147));
    float silver = (metal::pow(sun, 28.0f) * _e159) * (1.0f - metal::smoothstep(0.19f, 0.91f, den));
    float under = 1.0f - metal::smoothstep(0.05f, 0.53f, _e9);
    metal::float3 scattered = (skylight * (0.81f + (0.19f * multiple))) + (metal::mkfloat3(0.026f, 0.037f, 0.049f) * under);
    bool _e216 = sunset_f(g);
    if (_e216) {
        metal::float3 base_2 = metal::mix(metal::mkfloat3(0.058f, 0.038f, 0.098f), metal::mkfloat3(0.209f, 0.141f, 0.261f), _e9);
        metal::float3 shade_2 = (base_2 * (0.65f + (0.35f * multiple))) + (metal::mkfloat3(0.038f, 0.012f, 0.03f) * under);
        float _e245 = sq_f(sun);
        float _e246 = sq_f(_e245);
        metal::float3 rim = metal::mix(metal::mkfloat3(0.66f, 0.221f, 0.243f), metal::mkfloat3(1.19f, 0.515f, 0.223f), _e246);
        float _e249 = tw_sun_reach_f(pl, g);
        bool _e250 = afterglow_f(g);
        float reach_2 = _e250 ? _e249 : 1.0f;
        float lit_3 = ((((direct_2 * (0.36f + (0.6f * _e159))) * forward) + (0.092f * _e159)) + (0.36f * silver)) * reach_2;
        return metal::mix(shade_2 + (rim * lit_3), (scattered * metal::mkfloat3(0.83f, 0.75f, 0.9f)) + ((rim * lit_3) * 0.35f), _e16);
    }
    float _e286 = g.sun.w;
    metal::float3 warm_1 = metal::mix(metal::mkfloat3(1.26f, 0.71f, 0.4f), metal::mkfloat3(1.0f), _e286);
    metal::float3 _e288 = sunColor_f(g);
    return scattered + ((_e288 * warm_1) * ((((0.169f * multiple) + ((direct_2 * (0.56f + (0.63f * _e159))) * forward)) + (0.142f * _e159)) + (0.48f * silver)));
}

metal::float4 volume_f(
    metal::float3 p_9,
    metal::float3 rd_9,
    metal::float2 span,
    float seed,
    float n_1,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    float trans = 1.0f;
    metal::float3 inscatter = metal::mkfloat3(0.0f);
    float a_5 = {};
    int i_7 = 1;
    bool _e8 = afterglow_f(g);
    float _e12 = g.climate.x;
    if ((span.y <= span.x) || (_e8 && (_e12 == 0.0f))) {
        return metal::mkfloat4(0.0f, 0.0f, 0.0f, 1.0f);
    }
    metal::float4 _e24 = g.sun;
    float _e27 = sat_f(metal::dot(rd_9, _e24.xyz));
    metal::float3 _e28 = skyBase_f(rd_9, g, noise_tex, repeat_samp, twilight_map);
    a_5 = span.x;
    float budget = 1.0f - (0.21f * metal::smoothstep(1800.0f, 6200.0f, span.y - span.x));
    int count_1 = static_cast<int>(metal::ceil(n_1 * budget));
    bool loop_init_1 = true;
    while(true) {
        if (!loop_init_1) {
            int _e119 = i_7;
            i_7 = _e119 + 1;
        }
        loop_init_1 = false;
        int _e51 = i_7;
        if (_e51 <= count_1) {
        } else {
            break;
        }
        {
            int _e53 = i_7;
            float t0_ = metal::min(static_cast<float>(_e53) / n_1, budget);
            float _e67 = sq_f(metal::max(0.0f, t0_ - 0.38f) / (budget - 0.38f));
            float u_5 = metal::min(1.0f, t0_ + ((1.0f - budget) * _e67));
            float b_5 = metal::mix(span.x, span.y, u_5 * (0.18f + (u_5 * 0.82f)));
            float _e79 = a_5;
            float t_7 = metal::mix(_e79, b_5, seed);
            metal::float3 pl_1 = p_9 + (rd_9 * t_7);
            float _e83 = a_5;
            float _e85 = cloud_density_f(pl_1, b_5 - _e83, g, noise_tex, repeat_samp);
            if (_e85 > 0.0005f) {
                float _e88 = a_5;
                metal::float3 _e90 = density_color_f(pl_1, _e85, _e27, b_5 - _e88, g, noise_tex, repeat_samp);
                float _e92 = a_5;
                float alpha_3 = 1.0f - metal::exp((-(_e85) * (b_5 - _e92)) * 0.00425f);
                float _e106 = trans;
                metal::float3 _e109 = inscatter;
                inscatter = _e109 + ((metal::mix(_e90, _e28, metal::smoothstep(3700.0f, 23800.0f, t_7) * 0.91f) * _e106) * alpha_3);
                float _e113 = trans;
                trans = _e113 * (1.0f - alpha_3);
                float _e115 = trans;
                if (_e115 < 0.009f) {
                    break;
                }
            }
            a_5 = b_5;
        }
        LOOP_IS_BOUNDED
    }
    metal::float3 _e121 = inscatter;
    float _e122 = trans;
    return metal::mkfloat4(_e121, _e122);
}

metal::float4 sky_lookup_f(
    metal::float2 uv_1,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> sky_volume
) {
    metal::float2 pad = metal::mkfloat2(0.51f) / metal::cv<metal::float2>(metal::mkuint2(sky_volume.get_width(), sky_volume.get_height()));
    metal::float4 _e14 = sky_volume.sample(repeat_samp, metal::clamp(uv_1, pad, metal::mkfloat2(1.0f) - pad), metal::level(0.0f));
    return _e14;
}

metal::float3 aerial_clouds_f(
    metal::float3 c_15,
    metal::float3 p_10,
    metal::float3 ray_1,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume
) {
    metal::float4 fogbank = metal::mkfloat4(0.0f, 0.0f, 0.0f, 1.0f);
    metal::float4 _e5 = g.origin;
    metal::float4 _e9 = g.eye;
    metal::float3 eye_5 = _e5.xyz + _e9.xyz;
    float _e15 = g.origin.y;
    float y_4 = _e15 + p_10.y;
    float _e21 = g.origin.w;
    if (((_e21 > 0.5f) || (metal::max(eye_5.y, y_4) < LOW)) || (metal::min(eye_5.y, y_4) > HIGH)) {
        return c_15;
    }
    metal::float3 rd_11 = metal::normalize(ray_1);
    metal::float2 _e38 = interval_f(eye_5.y, rd_11.y, 35600.0f);
    float limit_5 = metal::length(ray_1);
    if (limit_5 <= _e38.x) {
        return c_15;
    }
    if (limit_5 < _e38.y) {
        metal::float4 _e54 = volume_f(eye_5, rd_11, metal::mkfloat2(_e38.x, limit_5), 0.5f, 12.0f, g, noise_tex, repeat_samp, twilight_map);
        fogbank = _e54;
    } else {
        metal::float4x4 _e57 = g.vp;
        metal::float4 clip_1 = _e57 * metal::mkfloat4(p_10, 1.0f);
        metal::float4 _e72 = sky_lookup_f(((clip_1.xy / metal::mkfloat2(clip_1.w)) * metal::mkfloat2(0.5f, -0.5f)) + metal::mkfloat2(0.5f), repeat_samp, sky_volume);
        fogbank = _e72;
    }
    float _e74 = fogbank.w;
    metal::float4 _e76 = fogbank;
    return (c_15 * _e74) + _e76.xyz;
}

metal::float3 fog_f(
    metal::float3 c_16,
    metal::float3 p_11,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume
) {
    float extinction = {};
    metal::float3 shaded = {};
    metal::float4 _e4 = g.eye;
    metal::float3 ray_7 = p_11 - _e4.xyz;
    float d_8 = metal::max(0.01f, metal::length(ray_7));
    metal::float3 rd_12 = ray_7 / metal::mkfloat3(d_8);
    float _e16 = g.origin.y;
    float _e20 = g.eye.y;
    float h0_ = metal::max(0.0f, _e16 + _e20);
    float _e27 = g.origin.y;
    float h1_ = metal::max(0.0f, _e27 + p_11.y);
    float h_2 = (h0_ + h1_) * 0.5f;
    float _e37 = g.climate.x;
    float _e38 = sat_f(_e37);
    float _e42 = g.climate.x;
    float _e45 = sat_f(_e42 - 1.0f);
    float falloff = 1.0f / ((435.0f - (_e38 * 260.0f)) + (_e45 * 170.0f));
    float slope_1 = metal::abs(h1_ - h0_) * falloff;
    float path = metal::exp(-(metal::min(h0_, h1_)) * falloff) * ((slope_1 < 0.002f) ? (1.0f - (0.5f * slope_1)) : ((1.0f - metal::exp(-(slope_1))) / metal::max(slope_1, 0.002f)));
    extinction = (0.000051f + (_e38 * 0.00033f)) + (_e45 * 0.00047f);
    if ((_e38 > 0.01f) && (metal::min(h0_, h1_) < 1080.0f)) {
        metal::float4 _e93 = g.origin;
        metal::float4 _e97 = g.eye;
        metal::float2 _e104 = marine_drift_f(g);
        metal::float2 uv_9 = (_e93.xz + ((_e97.xz + p_11.xz) * 0.5f)) - _e104;
        float _e108 = noise_f(uv_9 * 0.00092f, noise_tex, repeat_samp);
        float _e115 = noise_f(uv_9 * 0.0024f, noise_tex, repeat_samp);
        float bank = (0.71f + (0.39f * _e108)) + (0.2f * _e115);
        float _e121 = extinction;
        extinction = _e121 * metal::mix(1.0f, bank, _e38);
    }
    float clear_2 = ((0.000032f + (0.000012f * _e38)) + (0.000043f * _e45)) * metal::exp(-(h_2) * 0.00015f);
    float reach_3 = 1.0f - ((0.26f * (1.0f - _e38)) * metal::smoothstep(1500.0f, 9200.0f, d_8));
    float v_25 = g.atmosphere.x;
    float ratio = (v_25 > 0.0f) ? (d_8 / metal::max(v_25, 1.0f)) : 0.0f;
    float _e156 = extinction;
    float attenuation = metal::max((d_8 * (clear_2 + (path * _e156))) * reach_3, 3.912f * ratio);
    metal::float3 _e164 = marine_scatter_f(rd_12, g);
    float transmittance = metal::exp(-(attenuation)) * (1.0f - metal::smoothstep(0.96f, 1.32f, ratio));
    if (transmittance < 0.002f) {
        metal::float3 _e175 = twilight_veil_f(_e164, ray_7, d_8, g, noise_tex, repeat_samp, twilight_map);
        return _e175;
    }
    metal::float4 _e178 = g.origin;
    metal::float4 _e182 = g.eye;
    metal::float3 eye_6 = _e178.xyz + _e182.xyz;
    shaded = c_16;
    if ((((eye_6.x > 3800.0f) && (eye_6.x < 10300.0f)) && (eye_6.z < -2700.0f)) && (eye_6.z > -8500.0f)) {
        metal::float3 _e201 = plunge_mist_f(c_16, eye_6, rd_12, d_8, g, noise_tex, repeat_samp);
        shaded = _e201;
    }
    metal::float3 _e202 = shaded;
    metal::float3 _e204 = aerial_clouds_f(metal::mix(_e164, _e202, transmittance), p_11, ray_7, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float3 _e205 = twilight_veil_f(_e204, ray_7, d_8, g, noise_tex, repeat_samp, twilight_map);
    return _e205;
}

float sun_visibility_f(
    metal::float3 p_12,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    bool _e1 = no_direct_sun_f(g);
    if (_e1) {
        return 0.0f;
    }
    if (p_12.y >= HIGH) {
        return 1.0f;
    }
    metal::float4 _e9 = g.sun;
    float _e18 = g.sun.y;
    metal::float3 _e23 = wind_coord_f(p_12 + (_e9.xyz * metal::max(0.0f, (2600.0f - p_12.y) / _e18)), g);
    float _e26 = mass_f(_e23, noise_tex, repeat_samp);
    float _e30 = g.climate.x;
    float _e38 = g.climate.x;
    return 1.0f - (metal::smoothstep(0.463f, 0.695f, _e26 + (_e30 * 0.052f)) * (0.43f + (0.058f * _e38)));
}

float snow_coverage_f(
    metal::float2 xz_2,
    float height_1,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    if (height_1 <= SNOW_START) {
        return 0.0f;
    }
    if (height_1 >= 1860.0f) {
        return 1.0f;
    }
    float _e11 = noise_f(xz_2 / metal::mkfloat2(815.0f), noise_tex, repeat_samp);
    float _e19 = noise_f((xz_2 / metal::mkfloat2(173.0f)) + metal::mkfloat2(17.0f, -9.0f), noise_tex, repeat_samp);
    float _e27 = noise_f((xz_2 / metal::mkfloat2(39.0f)) + metal::mkfloat2(-4.0f, 56.0f), noise_tex, repeat_samp);
    float offset_2 = SNOW_MARGIN * metal::clamp(3.1f * ((((0.58f * _e11) + (0.28f * _e19)) + (0.14f * _e27)) - 0.5f), -1.0f, 1.0f);
    return metal::smoothstep(-160.0f, SNOW_BAND, (height_1 - SNOW_BASE) - offset_2);
}

metal::float3 slope_albedo_f(
    metal::float2 xz_3,
    float height_2,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 inland = metal::mix(metal::mkfloat3(0.49f, 0.355f, 0.196f), metal::mkfloat3(0.086f, 0.158f, 0.077f), metal::smoothstep(1.0f, 19.0f, height_2));
    metal::float3 high_1 = metal::mix(inland, metal::mkfloat3(0.185f, 0.168f, 0.156f), metal::smoothstep(720.0f, 1090.0f, height_2));
    float _e26 = snow_coverage_f(xz_3, height_2, noise_tex, repeat_samp);
    return metal::mix(high_1, metal::mkfloat3(0.76f, 0.803f, 0.84f), _e26);
}

bool architectural_surface_f(
    float part
) {
    return (((((part == 1.0f) || (part == 3.0f)) || (part == 3.5f)) || (part == 8.0f)) || (part == 9.0f)) || (part == 85.0f);
}

metal::float3 ground_radiance_f(
    metal::float3 albedo,
    metal::float3 p_14,
    metal::float3 n_3,
    float dist,
    float sunlit,
    float part_1,
    metal::float3 transfer,
    float jet,
    float contact,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    metal::float3 ambient = {};
    metal::float3 lit = {};
    bool _e9 = no_direct_sun_f(g);
    float visibility_2 = _e9 ? 0.0f : sunlit;
    float _e13 = sat_f(n_3.y);
    float day = g.sun.w;
    float _e21 = g.climate.x;
    float _e24 = sat_f(_e21 - 1.0f);
    metal::float3 sky_1 = metal::mix(metal::mkfloat3(0.149f, 0.157f, 0.196f), metal::mkfloat3(0.157f, 0.207f, 0.271f), day);
    ambient = (sky_1 * (0.53f + (0.47f * _e13))) + metal::mkfloat3(0.038f, 0.042f, 0.043f);
    if (part_1 == 0.0f) {
        metal::float3 _e47 = ambient;
        ambient = _e47 + transfer;
    } else {
        float _e52 = g.optics.x;
        float _e58 = g.origin.w;
        if ((((_e52 > 0.5f) && (_e58 < 0.5f)) && (dist < 1550.0f)) && (n_3.y < 0.9f)) {
            float _e70 = bed_f(p_14.xz, height_tex);
            float dh = metal::max(p_14.y - _e70, 0.0f);
            float blend = 1.0f - metal::smoothstep(740.0f, 1550.0f, dist);
            float foot_1 = (1.0f - metal::smoothstep(0.0f, 5.0f, dh)) * blend;
            metal::float3 _e90 = ambient;
            ambient = _e90 * (1.0f - (0.32f * foot_1));
            metal::float3 pigment = metal::mix(metal::mkfloat3(0.028f, 0.152f, 0.162f), metal::mkfloat3(0.234f, 0.188f, 0.146f), metal::smoothstep(-0.8f, 2.0f, _e70));
            metal::float3 _e106 = sunColor_f(g);
            float _e107 = sat_f(visibility_2);
            metal::float4 _e110 = g.sun;
            float _e113 = sat_f(metal::dot(n_3, _e110.xyz));
            metal::float3 fill = metal::mix(sky_1 * 0.66f, _e106, _e107 * (0.26f + (0.74f * _e113)));
            metal::float3 _e132 = ambient;
            ambient = _e132 + ((pigment * fill) * (((0.29f * blend) * (1.0f - _e13)) / (1.0f + (dh * 0.026f))));
        }
    }
    metal::float4 _e136 = g.sun;
    float _e139 = sat_f(metal::dot(n_3, _e136.xyz));
    float incidence = _e9 ? 0.0f : _e139;
    bool _e142 = architectural_surface_f(part_1);
    if (_e142) {
        float _e148 = g.climate.x;
        float _e153 = sat_f(1.0f - (_e148 * 0.39f));
        float side_3 = (1.0f - _e13) * _e153;
        metal::float3 _e170 = ambient;
        ambient = _e170 * metal::mix(metal::mkfloat3(1.0f), metal::mkfloat3(0.84f, 0.94f, 1.06f), side_3 * (1.0f - metal::smoothstep(0.0f, 0.42f, (incidence * visibility_2) * jet)));
    }
    float _e177 = g.sun.y;
    float _e184 = g.climate.x;
    float _e185 = sat_f(_e184);
    float lowSun = (1.0f - metal::smoothstep(0.13f, 0.59f, _e177)) * (1.0f - _e185);
    float _e189 = twilight_f(g);
    float beam = incidence * visibility_2;
    metal::float3 _e191 = sunColor_f(g);
    metal::float3 diffuse = _e191 * (((1.38f + (0.87f * lowSun)) + (0.59f * _e189)) * beam);
    metal::float3 _e201 = late_fill_f(g);
    metal::float3 _e202 = ambient;
    ambient = _e202 * _e201;
    float _e211 = g.controls.w;
    float _e219 = g.power.w;
    float penumbra = ((1.0f - jet) * metal::smoothstep(0.9f, 0.995f, _e211)) * (1.0f - metal::smoothstep(4.0f, 12.0f, _e219));
    float skyVis = visibility_2 * (jet + penumbra);
    float dusk_loss = _e9 ? 0.1f : (0.51f - (0.42f * metal::smoothstep(0.0f, 0.37f, incidence * skyVis)));
    metal::float3 _e239 = ambient;
    ambient = _e239 * (1.0f - (_e189 * dusk_loss));
    float _e241 = sat_f(skyVis);
    metal::float3 _e253 = ambient;
    ambient = _e253 * (1.0f - ((0.26f * (1.0f - _e241)) * (0.46f + (0.54f * _e13))));
    metal::float3 _e255 = ambient;
    metal::float3 fill_1 = _e255 + (sky_1 * (((0.18f * _e189) * penumbra) * visibility_2));
    lit = albedo * ((metal::max(fill_1, metal::mkfloat3(0.036f)) * contact) + (diffuse * jet));
    if (((_e24 > 0.0f) && (_e13 > 0.58f)) && (dist < 850.0f)) {
        metal::float4 _e280 = g.origin;
        metal::float4 _e284 = g.eye;
        metal::float3 v_26 = metal::normalize((_e280.xyz + _e284.xyz) - p_14);
        float _e290 = sat_f(metal::dot(v_26, n_3));
        float sheen = 0.045f + (0.215f * metal::pow(1.0f - _e290, 4.0f));
        float water_2 = (_e24 * metal::smoothstep(0.58f, 0.97f, _e13)) * (1.0f - metal::smoothstep(180.0f, 850.0f, dist));
        metal::float3 _e309 = lit;
        metal::float3 _e310 = lit;
        metal::float3 _e313 = horizon_f(g);
        lit = metal::mix(_e309, (0.8f * _e310) + ((_e313 * sheen) * 0.56f), water_2);
    }
    metal::float3 _e319 = lit;
    return _e319;
}

metal::float3 land_radiance_f(
    metal::float3 albedo_1,
    metal::float3 p_15,
    metal::float3 n_4,
    float dist_1,
    float sunlit_1,
    float part_2,
    metal::float3 transfer_1,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> height_tex
) {
    metal::float3 _e9 = ground_radiance_f(albedo_1, p_15, n_4, dist_1, sunlit_1, part_2, transfer_1, 1.0f, 1.0f, g, height_tex);
    return _e9;
}

metal::float4 vehicleBox_f(
    uint i_9,
    const metal::float4* vehicleColors,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float4 _e3 = vehicleColors[i_9];
    return _e3;
}

metal::float2 airHit_f(
    metal::float3 rayStart,
    metal::float3 rayVector,
    float rayBound,
    float rayBias,
    metal::raytracing::primitive_acceleration_structure nativeVehicle
) {    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart;
    r.direction = rayVector;
    r.min_distance = rayBias;
    r.max_distance = metal::max(rayBound, rayBias + 0.001f);
    intersector<triangle_data> tracer;
    auto hit = tracer.intersect(r, nativeVehicle);
    if (hit.type == intersection_type::none) return metal::mkfloat2(rayBound, -1.0f);
    return metal::mkfloat2(hit.distance, float(hit.primitive_id));
}

metal::float4 vehiclePaint_f(
    float index_1,
    const metal::float4* vehicleColors,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float4 _e6 = vehicleColors[18u + static_cast<uint>(index_1)];
    return _e6;
}

CityHit surface_hit_f(
    float d_2,
    metal::float3 ray_2,
    metal::float4 tint_2
) {
    metal::float3 n_5 = {};
    uint packed = static_cast<uint>(tint_2.w);
    metal::float2 q_13 = (metal::mkfloat2(static_cast<float>(packed & 255u), static_cast<float>((packed >> 8u) & 255u)) * 0.007843138f) - metal::mkfloat2(1.0f);
    n_5 = metal::mkfloat3(q_13, (1.0f - metal::abs(q_13.x)) - metal::abs(q_13.y));
    float _e29 = n_5.z;
    if (_e29 < 0.0f) {
        metal::float2 xy = (metal::mkfloat2(1.0f) - metal::abs(q_13.yx)) * metal::select(metal::mkfloat2(-1.0f), metal::mkfloat2(1.0f), q_13 >= metal::mkfloat2(0.0f));
        float _e47 = n_5.z;
        n_5 = metal::mkfloat3(xy, _e47);
    }
    metal::float3 _e49 = n_5;
    n_5 = metal::normalize(_e49);
    metal::float3 _e51 = n_5;
    metal::float3 _e52 = n_5;
    metal::float3 _e54 = n_5;
    return CityHit {d_2, {}, (metal::dot(_e54, ray_2) > 0.0f) ? -(_e52) : _e51, metal::mkfloat4(tint_2.xyz, static_cast<float>(packed >> 16u) - 2.0f)};
}

Bounce air_intersection_f(
    uint id_1,
    metal::float3 o,
    metal::float3 r,
    metal::float3 sun_1,
    Bounce best_1,
    bool depthOnly,
    const Globals& g,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 color_3 = {};
    float _e9 = g.flap.w;
    if ((_e9 > 0.5f) && (id_1 > 0u)) {
        return best_1;
    }
    float center_4 = -(metal::dot(o, r)) / metal::max(metal::dot(r, r), 0.00001f);
    float start_1 = metal::max(0.0f, center_4 - 15.0f);
    float span_2 = metal::min(center_4 + 15.0f, best_1.d) - start_1;
    if (span_2 <= 0.035f) {
        return best_1;
    }
    uint group_1 = (id_1 >= 8u) ? (id_1 - 5u) : id_1;
    metal::float4 _e39 = vehicleBox_f(2u * group_1, vehicleColors, _buffer_sizes);
    if (_e39.w < 0.5f) {
        return best_1;
    }
    metal::float3 safe = metal::select(r, metal::mkfloat3(0.0000001f), metal::abs(r) < metal::mkfloat3(0.0000001f));
    metal::float3 a_13 = (_e39.xyz - o) / safe;
    metal::float4 _e57 = vehicleBox_f((2u * group_1) + 1u, vehicleColors, _buffer_sizes);
    metal::float3 b_6 = (_e57.xyz - o) / safe;
    metal::float3 lo = metal::min(a_13, b_6);
    metal::float3 hi_1 = metal::max(a_13, b_6);
    if (metal::max(start_1, metal::max(metal::max(lo.x, lo.y), lo.z)) > metal::min(start_1 + span_2, metal::min(metal::min(hi_1.x, hi_1.y), hi_1.z))) {
        return best_1;
    }
    metal::float2 _e87 = airHit_f((o + (r * start_1)) + metal::mkfloat3(static_cast<float>(group_1) * 64.0f, 0.0f, 0.0f), r, span_2, 0.035f, nativeVehicle);
    if (_e87.y < 0.0f) {
        return best_1;
    }
    float d_9 = start_1 + _e87.x;
    if (depthOnly) {
        return Bounce {d_9, {}, metal::mkfloat3(0.0f), 1.0f};
    }
    metal::float4 _e98 = vehiclePaint_f(_e87.y, vehicleColors, _buffer_sizes);
    CityHit _e99 = surface_hit_f(d_9, r, _e98);
    metal::float3 n_29 = _e99.face;
    metal::float3 paint_1 = _e98.xyz;
    float _e104 = sat_f(-(metal::dot(r, n_29)));
    float edge_2 = metal::pow(1.0f - _e104, 4.0f);
    float _e111 = sat_f(metal::dot(metal::reflect(r, n_29), sun_1));
    float gloss = metal::pow(_e111, 76.0f);
    metal::float3 _e118 = sunColor_f(g);
    float _e120 = sat_f(metal::dot(n_29, sun_1));
    metal::float3 _e124 = horizon_f(g);
    metal::float3 _e131 = sunColor_f(g);
    color_3 = ((paint_1 * (metal::mkfloat3(0.19f, 0.245f, 0.31f) + (_e118 * _e120))) + (_e124 * (0.046f + (0.27f * edge_2)))) + (_e131 * gloss);
    float _e142 = sat_f(-(_e99.face.y));
    metal::float3 _e149 = color_3;
    color_3 = _e149 + (((paint_1 * metal::mkfloat3(0.047f, 0.098f, 0.135f)) * _e142) + metal::mkfloat3(0.009f, 0.023f, 0.032f));
    if (id_1 == 0u) {
        metal::float3 p_68 = o + (r * d_9);

        float radial = metal::max(metal::abs(metal::abs(p_68.x) - 0.925), metal::abs(p_68.y) * 2.78);


        if ((p_68.z > 6.29) && (p_68.z < 6.81) && (radial < 0.66)) {
            float _e222 = g.power.z;
            metal::float3 _e226 = color_3;
            color_3 = _e226 + (metal::mkfloat3(1.0f, 0.237f, 0.046f) * (2.15f * _e222));
        }
    }
    metal::float3 _e228 = color_3;
    return Bounce {d_9, {}, _e228, 1.0f};
}

Bounce flying_f(
    metal::float3 p_16,
    metal::float3 r_1,
    Bounce hit_1,
    const Globals& g,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    const _mslBufferSizes& _buffer_sizes
) {
    Bounce best_2 = {};
    uint id_2 = 0u;
    metal::float3 a_6 = {};
    metal::float3 b_1 = {};
    metal::float3 l = {};
    best_2 = hit_1;
    metal::float4 _e6 = g.origin;
    metal::float3 diff = p_16 - _e6.xyz;
    float _e13 = best_2.d;
    metal::float3 near = diff + (r_1 * metal::clamp(-(metal::dot(diff, r_1)), 0.0f, _e13));

    if (metal::dot(near, near) >= (128.0)) {
        Bounce _e28 = best_2;
        return _e28;
    }
    metal::float4 _e32 = g.body[0];
    metal::float4 _e37 = g.body[1];
    metal::float4 _e42 = g.body[2];
    metal::float3x3 inv_2 = metal::transpose(metal::mkfloat3x3(_e32.xyz, _e37.xyz, _e42.xyz));
    bool loop_init_3 = true;
    while(true) {
        if (!loop_init_3) {
            uint _e112 = id_2;
            id_2 = _e112 + 1u;
        }
        loop_init_3 = false;
        uint _e48 = id_2;
        if (_e48 < 3u) {
        } else {
            break;
        }
        {
            a_6 = inv_2 * diff;
            b_1 = inv_2 * r_1;
            metal::float4 _e57 = g.sun;
            l = inv_2 * _e57.xyz;
            uint _e61 = id_2;
            uint _e64 = id_2;
            if ((_e61 == 1u) || (_e64 == 2u)) {
                uint _e70 = id_2;
                float _e74 = g.tail[_e70 - 1u];
                float angle_1 = -(_e74);
                float _e77 = a_6.x;
                metal::float3 _e78 = a_6;
                metal::float4 _e82 = g.tail;
                metal::float2 _e85 = rotate_f(_e78.yz - _e82.zw, angle_1);
                metal::float4 _e88 = g.tail;
                a_6 = metal::mkfloat3(_e77, _e85 + _e88.zw);
                float _e93 = b_1.x;
                metal::float3 _e94 = b_1;
                metal::float2 _e96 = rotate_f(_e94.yz, angle_1);
                b_1 = metal::mkfloat3(_e93, _e96);
                float _e99 = l.x;
                metal::float3 _e100 = l;
                metal::float2 _e102 = rotate_f(_e100.yz, angle_1);
                l = metal::mkfloat3(_e99, _e102);
            }
            uint _e104 = id_2;
            metal::float3 _e105 = a_6;
            metal::float3 _e106 = b_1;
            metal::float3 _e107 = l;
            Bounce _e108 = best_2;
            Bounce _e110 = air_intersection_f(_e104, _e105, _e106, _e107, _e108, false, g, vehicleColors, nativeVehicle, _buffer_sizes);
            best_2 = _e110;
        }
        LOOP_IS_BOUNDED
    }
    Bounce _e114 = best_2;
    return _e114;
}

metal::float2 nativeAny_f(
    metal::float3 rayStart_1,
    metal::float3 rayVector_1,
    float rayBound_1,
    float rayBias_1,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_1;
    r.direction = rayVector_1;
    r.min_distance = rayBias_1;
    r.max_distance = metal::max(rayBound_1, rayBias_1 + 0.001f);
    intersector<triangle_data> tracer;
    tracer.accept_any_intersection(true);
    auto hit = tracer.intersect(r, nativeScene);
    if (hit.type == intersection_type::none) return metal::mkfloat2(rayBound_1, -1.0f);
    return metal::mkfloat2(hit.distance, float(hit.primitive_id));
}

metal::float2 nativeHit_f(
    metal::float3 rayStart_2,
    metal::float3 rayVector_2,
    float rayBound_2,
    float rayBias_2,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_2;
    r.direction = rayVector_2;
    r.min_distance = rayBias_2;
    r.max_distance = metal::max(rayBound_2, rayBias_2 + 0.001f);
    intersector<triangle_data> tracer;
    auto hit = tracer.intersect(r, nativeScene);
    if (hit.type == intersection_type::none) return metal::mkfloat2(rayBound_2, -1.0f);
    return metal::mkfloat2(hit.distance, float(hit.primitive_id));
}

__attribute__((noinline)) metal::float2 reflectedHit_f(
    metal::float3 rayStart_3,
    metal::float3 rayVector_3,
    float rayBound_3,
    float rayBias_3,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {    // A closest opaque hit may choose either face of a coplanar pair.
    // Keep hardware traversal, but order its triangle candidates by distance
    // then by the immutable index into this snapshot's surface table.
    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_3;
    r.direction = rayVector_3;
    r.min_distance = rayBias_3;
    r.max_distance = metal::max(rayBound_3, rayBias_3 + 0.001f);
    intersector<triangle_data> opaque;
    auto hit = opaque.intersect(r, nativeScene);
    if (hit.type == intersection_type::none) return metal::mkfloat2(rayBound_3, -1.0f);
    r.min_distance = metal::max(rayBias_3, hit.distance - 0.002f);
    r.max_distance = metal::min(r.max_distance, hit.distance + 0.002f);
    intersection_params params;
    params.assume_geometry_type(geometry_type::triangle);
    params.force_opacity(forced_opacity::non_opaque);
    intersection_query<triangle_data> query;
    query.reset(r, nativeScene, params);
    float closest = hit.distance;
    uint index = hit.primitive_id;
    // Committing a hit could prune equal-distance candidates.
    while (query.next()) {
        float distance = query.get_candidate_triangle_distance();
        uint candidate = query.get_candidate_primitive_id();
        if (distance < closest || (distance == closest && candidate < index)) {
            closest = distance;
            index = candidate;
        }
    }
    return metal::mkfloat2(closest, float(index));
}

metal::float4 material_f(
    float index_2,
    const metal::float4* surfaceColors,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float4 _e4 = surfaceColors[static_cast<uint>(index_2)];
    return _e4;
}

CityHit city_query_f(
    metal::float3 p_17,
    metal::float3 ray_3,
    float limit_2,
    bool shadow,
    const Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    const _mslBufferSizes& _buffer_sizes
) {
    CityHit miss = CityHit {limit_2, {}, metal::mkfloat3(0.0f), metal::mkfloat4(0.0f)};
    float _e12 = g.optics.x;
    if (_e12 < 0.5f) {
        return miss;
    }
    if (shadow) {
        metal::float2 _e16 = nativeAny_f(p_17, ray_3, limit_2, 0.58f, nativeScene);
        if (_e16.y < 0.0f) {
            return miss;
        }
        if (_e16.x <= (0.84f * limit_2)) {
            return CityHit {_e16.x, {}, metal::mkfloat3(0.0f), metal::mkfloat4(0.0f)};
        }
        metal::float2 _e31 = nativeHit_f(p_17, ray_3, limit_2, 0.58f, nativeScene);
        return CityHit {_e31.x, {}, metal::mkfloat3(0.0f), metal::mkfloat4(0.0f)};
    }
    metal::float2 _e39 = reflectedHit_f(p_17, ray_3, limit_2, 0.11f, nativeScene);
    if (_e39.y < 0.0f) {
        return miss;
    }
    metal::float4 _e44 = material_f(_e39.y, surfaceColors, _buffer_sizes);
    if (_e44.w < 0.5f) {
        return miss;
    }
    CityHit _e49 = surface_hit_f(_e39.x, ray_3, _e44);
    return _e49;
}

CityHit city_ray_f(
    metal::float3 p_18,
    metal::float3 ray_4,
    float limit_3,
    const Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    const _mslBufferSizes& _buffer_sizes
) {
    CityHit _e4 = city_query_f(p_18, ray_4, limit_3, false, g, nativeScene, surfaceColors, _buffer_sizes);
    return _e4;
}

metal::float3 building_light_f(
    metal::float3 o_1,
    metal::float3 ray_5,
    CityHit hit_2,
    float fp,
    float dist_2,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    metal::float3 result = {};
    metal::float3 q_14 = o_1 + (ray_5 * hit_2.d);
    metal::float4 _e11 = g.sun;
    float _e14 = sat_f(metal::dot(hit_2.face, _e11.xyz));
    bool _e16 = sunset_f(g);
    float sun_4 = _e16 ? 0.0f : _e14;
    metal::float3 _e26 = sunColor_f(g);
    metal::float3 wall_1 = hit_2.color.xyz * (metal::mkfloat3(0.135f, 0.167f, 0.215f) + ((0.95f * sun_4) * _e26));
    if (hit_2.color.w < 0.0f) {
        return wall_1;
    }
    result = wall_1;
    if (metal::abs(hit_2.face.y) < 0.5f) {
        metal::float2 uv_10 = metal::mkfloat2(metal::dot(q_14.xz, metal::mkfloat2(hit_2.face.z, -(hit_2.face.x))), q_14.y) / metal::mkfloat2(3.4f, 3.65f);
        metal::float2 window = metal::abs(metal::fract(uv_10) - metal::mkfloat2(0.5f));
        metal::float2 band_1 = metal::mkfloat2(1.0f) - metal::smoothstep(metal::mkfloat2(0.245f, 0.232f), metal::mkfloat2(0.351f, 0.37f), window);
        if ((hit_2.color.w >= 1.0f) && (hit_2.color.w <= 5.0f)) {
            metal::float3 finish_1 = (hit_2.color.w == 3.0f) ? metal::mkfloat3(0.293f, 0.124f, 0.073f) : metal::mkfloat3(0.35f, 0.323f, 0.275f);
            metal::float3 _e97 = sunColor_f(g);
            result = metal::mix(wall_1, finish_1 * (metal::mkfloat3(0.15f, 0.167f, 0.215f) + ((0.95f * sun_4) * _e97)), 0.64f);
        }
        float filtered = metal::mix(band_1.x * band_1.y, 0.35f, metal::smoothstep(0.48f, 2.7f, fp * (1.0f + (hit_2.d / metal::max(12.0f, dist_2)))));
        metal::float3 _e124 = sky_from_f(q_14, metal::reflect(ray_5, hit_2.face), g, noise_tex, repeat_samp, twilight_map);
        metal::float3 glazing = metal::mkfloat3(0.022f, 0.048f, 0.072f) + (_e124 * 0.19f);
        metal::float3 _e128 = result;
        result = metal::mix(_e128, glazing, filtered * ((hit_2.color.w > 0.0f) ? 0.91f : 0.51f));
    } else {
        result = metal::mix(wall_1, metal::mkfloat3(0.21f, 0.236f, 0.247f) * (0.29f + (0.69f * sun_4)), 0.51f);
    }
    float _e154 = g.climate.x;
    float haze_3 = metal::exp(-(hit_2.d) * (0.00075f + (0.0006f * _e154)));
    metal::float3 _e161 = horizon_f(g);
    metal::float3 _e162 = result;
    return metal::mix(_e161, _e162, haze_3);
}

metal::float2 reliefHit_f(
    metal::float3 rayStart_4,
    metal::float3 rayVector_4,
    float rayBound_4,
    float rayBias_4,
    metal::raytracing::primitive_acceleration_structure nativeRelief
) {    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_4;
    r.direction = rayVector_4;
    r.min_distance = rayBias_4;
    r.max_distance = metal::max(rayBound_4, rayBias_4 + 0.001f);
    intersector<triangle_data> tracer;
    auto hit = tracer.intersect(r, nativeRelief);
    if (hit.type == intersection_type::none) return metal::mkfloat2(rayBound_4, -1.0f);
    return metal::mkfloat2(hit.distance, float(hit.primitive_id));
}

Bounce terrainReturn_f(
    metal::float3 p_19,
    metal::float3 r_2,
    float hi,
    bool water,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> ridge_mask
) {
    float sun_2 = {};
    metal::float3 shade = {};
    metal::float3 h_4 = p_19 + (hi * r_2);
    float _e7 = bed_f(h_4.xz, height_tex);
    metal::float2 step = metal::mkfloat2(16.0f, 0.0f);
    float _e13 = bed_f(h_4.xz + step, height_tex);
    float _e16 = bed_f(h_4.xz - step, height_tex);
    float dx = _e13 - _e16;
    float _e21 = bed_f(h_4.xz + step.yx, height_tex);
    float _e25 = bed_f(h_4.xz - step.yx, height_tex);
    float dz = _e21 - _e25;
    metal::float3 n_30 = metal::normalize(metal::mkfloat3(-(dx), 32.0f, -(dz)));
    float rock_1 = metal::smoothstep(0.1f, 0.58f, 1.0f - n_30.y);
    float _e41 = noise_f(h_4.xz * 0.0059f, noise_tex, repeat_samp);
    float _e45 = noise_f(h_4.xz * 0.023f, noise_tex, repeat_samp);
    float variation_1 = _e41 + (0.46f * _e45);
    float _e50 = snow_coverage_f(h_4.xz, _e7, noise_tex, repeat_samp);
    metal::float3 _e54 = slope_albedo_f(h_4.xz, metal::min(970.0f, _e7), noise_tex, repeat_samp);
    metal::float3 albedo_3 = metal::mix(metal::mix(_e54, metal::mkfloat3(0.173f, 0.162f, 0.161f), rock_1), metal::mkfloat3(0.73f, 0.81f, 0.87f), _e50);
    metal::float4 _e67 = g.sun;
    float _e70 = sat_f(metal::dot(n_30, _e67.xyz));
    bool _e72 = no_direct_sun_f(g);
    sun_2 = _e72 ? 0.0f : _e70;
    bool _e76 = period_has_f(PERIOD_SUNSET_RIDGES, g);
    float _e78 = sun_2;
    if ((water && _e76) && (_e78 > 0.0f)) {
        metal::float2 dim_1 = metal::cv<metal::float2>(metal::mkuint2(ridge_mask.get_width(), ridge_mask.get_height()));
        metal::float2 uv_11 = ((metal::clamp((h_4.xz / metal::mkfloat2(49152.0f)) + metal::mkfloat2(0.5f), metal::mkfloat2(0.0f), metal::mkfloat2(1.0f)) * (dim_1 - metal::mkfloat2(1.0f))) + metal::mkfloat2(0.5f)) / dim_1;
        metal::float4 _e108 = ridge_mask.sample(repeat_samp, uv_11, metal::level(0.0f));
        float _e114 = sun_2;
        sun_2 = _e114 * (1.0f - (0.97f * _e108.x));
    }
    metal::float3 _e120 = sunColor_f(g);
    float _e121 = sun_2;
    shade = (albedo_3 * (metal::mkfloat3(0.145f, 0.194f, 0.25f) + (_e120 * _e121))) * (0.73f + (0.39f * variation_1));
    if (_e7 < 0.2f) {
        metal::float3 _e137 = horizon_f(g);
        float _e140 = sat_f(-(r_2.y));
        shade = metal::mix(metal::mkfloat3(0.015f, 0.079f, 0.109f), _e137, 0.29f * metal::pow(1.0f - _e140, 3.0f));
    }
    float urban = 1.0f - metal::smoothstep(0.71f, 1.22f, metal::length((h_4.xz - metal::mkfloat2(2160.0f, -2430.0f)) / metal::mkfloat2(1730.0f, 3370.0f)));
    if (((_e7 > 0.2f) && (_e7 < 90.0f)) && (urban > 0.0f)) {
        float _e174 = noise_f(h_4.xz * 0.013f, noise_tex, repeat_samp);
        float _e178 = noise_f(h_4.xz * 0.09f, noise_tex, repeat_samp);
        float block = _e174 + (0.38f * _e178);
        metal::float3 paving = metal::mix(metal::mkfloat3(0.071f, 0.117f, 0.104f), metal::mkfloat3(0.262f, 0.269f, 0.271f), metal::smoothstep(0.24f, 0.66f, block));
        metal::float3 _e194 = shade;
        float _e195 = sun_2;
        shade = metal::mix(_e194, paving * (0.31f + (0.61f * _e195)), urban);
    }
    float _e206 = g.climate.x;
    float haze_4 = metal::exp(-(hi) * (0.000092f + (0.00024f * _e206)));
    metal::float3 _e213 = horizon_f(g);
    metal::float3 _e214 = shade;
    return Bounce {hi, {}, metal::mix(_e213, _e214, haze_4), 1.0f - metal::smoothstep(8200.0f, 12600.0f, hi)};
}

Bounce scene_ray_f(
    metal::float3 p_20,
    metal::float3 r_3,
    float fp_1,
    float dist_3,
    bool water_1,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    Bounce hit_3 = Bounce {12600.0f, {}, metal::mkfloat3(0.0f), 0.0f};
    float _e14 = g.optics.x;
    if (_e14 < 0.5f) {
        Bounce _e17 = hit_3;
        return _e17;
    }
    float _e21 = g.canopy_origin.z;
    if (_e21 < 0.5f) {
        Bounce _e24 = hit_3;
        Bounce _e25 = flying_f(p_20, r_3, _e24, g, vehicleColors, nativeVehicle, _buffer_sizes);
        hit_3 = _e25;
    }
    float reach_5 = metal::mix(500.0f, 1100.0f, 1.0f - metal::smoothstep(650.0f, 2450.0f, dist_3));
    if (!(water_1) || (metal::abs(p_20.z) < 7750.0f)) {
        float _e41 = hit_3.d;
        float limit_6 = metal::min(reach_5, _e41);
        CityHit _e43 = city_ray_f(p_20, r_3, limit_6, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e43.d < limit_6) {
            metal::float3 _e47 = building_light_f(p_20, r_3, _e43, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
            hit_3 = Bounce {_e43.d, {}, _e47, 1.0f - metal::smoothstep(0.8f * reach_5, reach_5, _e43.d)};
        }
    }
    float _e65 = hit_3.d;
    if (((r_3.y <= 0.78f) && (!(water_1) || (r_3.y > 0.0f))) && (_e65 > 6.0f)) {
        float _e70 = hit_3.d;
        metal::float2 _e72 = reliefHit_f(p_20, r_3, _e70, 6.0f, nativeRelief);
        if ((_e72.y >= 0.0f) && (!(water_1) || ((p_20.y + (_e72.x * r_3.y)) > (p_20.y + 0.26f)))) {
            Bounce _e89 = terrainReturn_f(p_20, r_3, _e72.x, water_1, g, noise_tex, repeat_samp, height_tex, ridge_mask);
            hit_3 = _e89;
        }
    }
    float _e95 = g.atmosphere.x;
    float _e102 = g.atmosphere.x;
    float extinction_1 = (_e102 > 0.0f) ? (3.912f / metal::max(1.0f, _e95)) : 0.000035f;
    float _e108 = hit_3.d;
    float _e112 = hit_3.weight;
    hit_3.weight = _e112 * metal::exp(-(_e108) * extinction_1);
    Bounce _e114 = hit_3;
    return _e114;
}

metal::float3 water_radiance_f(
    metal::float3 p_21,
    metal::float3 r_4,
    float dist_4,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 _e9 = sky_from_f(p_21, metal::mkfloat3(r_4.x, metal::max(0.018f, r_4.y), r_4.z), g, noise_tex, repeat_samp, twilight_map);
    float _e13 = g.optics.x;
    float _e19 = g.origin.w;
    if ((((_e13 < 0.5f) || (_e19 > 0.5f)) || (dist_4 >= 3900.0f)) || (r_4.y <= 0.0f)) {
        return _e9;
    }
    Bounce _e38 = scene_ray_f(p_21 + metal::mkfloat3(0.0f, 0.04f, 0.0f), r_4, dist_4 * 0.001f, dist_4, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    return metal::mix(_e9, _e38.rgb, _e38.weight * (1.0f - metal::smoothstep(2350.0f, 3900.0f, dist_4)));
}

float flight_sun_f(
    metal::float3 local_2,
    const Globals& g,
    metal::depth2d<float, metal::access::sample> shadow_tex,
    metal::sampler shadow_sampler
) {
    float blocked_1 = 0.0f;
    uint i_10 = 0u;
    float _e4 = g.canopy_origin.z;
    bool _e7 = no_direct_sun_f(g);
    if ((_e4 > 0.5f) || _e7) {
        return 1.0f;
    }
    metal::float4 _e12 = g.sun;
    metal::float3 sun_5 = _e12.xyz;
    float depth_3 = -(metal::dot(local_2, sun_5));
    metal::float3 radial_1 = local_2 + (depth_3 * sun_5);
    float _e28 = sq_f(12.0f + (depth_3 * 0.00465f));
    if (((depth_3 < -12.0f) || (depth_3 > 2200.0f)) || (metal::dot(radial_1, radial_1) > _e28)) {
        return 1.0f;
    }
    metal::float4x4 _e34 = g.light;
    metal::float4 v_27 = _e34 * metal::mkfloat4(local_2, 1.0f);
    metal::float2 uv_13 = (v_27.xy * metal::mkfloat2(0.5f, -0.5f)) + metal::mkfloat2(0.5f);
    float _e52 = g.controls.w;
    float _e59 = g.power.w;
    float _e67 = g.flap.w;
    float landing = (_e67 < 0.5f) ? (metal::smoothstep(0.9f, 0.995f, _e52) * (1.0f - metal::smoothstep(4.0f, 12.0f, _e59))) : 0.0f;
    float spread = landing * (1.0f - metal::smoothstep(35.0f, 65.0f, depth_3));
    metal::float2 texel = metal::mkfloat2(1.0f) / metal::cv<metal::float2>(metal::mkuint2(shadow_tex.get_width(), shadow_tex.get_height()));
    float baseRadius = metal::clamp((depth_3 * 0.00465f) / 24.0f, 0.00093f, 0.135f);
    metal::float2 foot_2 = texel * metal::mix(0.73f, 1.42f, metal::smoothstep(1.0f, 9.0f, depth_3));
    metal::float2 discRadius = metal::mkfloat2(metal::clamp((depth_3 * 0.00465f) / 24.0f, 0.0f, 0.135f));
    metal::float2 radius_1 = metal::mix(metal::mkfloat2(baseRadius), metal::max(foot_2, discRadius), spread);
    float z = v_27.z - metal::mix(0.000037f, (texel.y < 0.001f) ? 0.000008f : 0.000037f, spread);
    float _e123 = g.optics.x;
    if (_e123 < 0.0f) {
        if (metal::any(metal::abs(uv_13 - metal::mkfloat2(0.5f)) >= metal::mkfloat2(0.499f))) {
            return 1.0f;
        }
        float _e137 = shadow_tex.sample_compare(site(1,shadow_sampler), uv_13, z, metal::level(0.0f));
        return metal::mix(_e137, 1.0f, metal::smoothstep(300.0f, 640.0f, depth_3));
    }
    uint count_2 = ((depth_3 > 65.0f) || (spread > 0.0f)) ? 9u : 5u;
    bool loop_init_4 = true;
    while(true) {
        if (!loop_init_4) {
            uint _e202 = i_10;
            i_10 = _e202 + 1u;
        }
        loop_init_4 = false;
        uint _e153 = i_10;
        if (_e153 < count_2) {
        } else {
            break;
        }
        {
            type_18 disc_1 = type_18 {metal::mkfloat2(0.0f), metal::mkfloat2(0.66f, 0.22f), metal::mkfloat2(-0.66f, -0.22f), metal::mkfloat2(-0.22f, 0.66f), metal::mkfloat2(0.22f, -0.66f), metal::mkfloat2(0.44f, 0.77f), metal::mkfloat2(-0.44f, -0.77f), metal::mkfloat2(-0.77f, 0.44f), metal::mkfloat2(0.77f, -0.44f)};
            uint _e182 = i_10;
            metal::float2 tap = uv_13 + (disc_1.inner[_e182] * radius_1);
            if (metal::all(metal::abs(tap - metal::mkfloat2(0.5f)) < metal::mkfloat2(0.499f))) {
                float _e196 = shadow_tex.sample_compare(site(2,shadow_sampler), tap, z, metal::level(0.0f));
                float _e199 = blocked_1;
                blocked_1 = _e199 + (1.0f - _e196);
            }
        }
        LOOP_IS_BOUNDED
    }
    float _e204 = blocked_1;
    return 1.0f - ((_e204 / static_cast<float>(count_2)) * (1.0f - metal::smoothstep(640.0f, 2200.0f, depth_3)));
}

float town_sun_f(
    metal::float3 p_24,
    float dist_5,
    const Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    bool _e2 = no_direct_sun_f(g);
    if (_e2) {
        return 1.0f;
    }
    if ((dist_5 > 3250.0f) || metal::any(metal::abs(p_24.xz) >= metal::mkfloat2(24576.0f))) {
        return 1.0f;
    }
    metal::uint2 cell_1 = metal::cv<metal::uint2>((p_24.xz + metal::mkfloat2(24576.0f)) / metal::mkfloat2(64.0f));
    float _e30 = blocks[cell_1.x + (768u * cell_1.y)].z;
    uint limits = static_cast<uint>(_e30);
    float _e39 = g.sun.w;
    uint packed_1 = (_e39 > 0.5f) ? (limits & 4095u) : (limits >> 12u);
    if (p_24.y >= (static_cast<float>(packed_1) - 8.0f)) {
        return 1.0f;
    }
    metal::float4 _e57 = g.sun;
    CityHit _e60 = city_query_f(p_24 + metal::mkfloat3(0.0f, 0.12f, 0.0f), _e57.xyz, 1150.0f, true, g, nativeScene, surfaceColors, _buffer_sizes);
    return 1.0f - ((0.94f * (1.0f - metal::smoothstep(0.84f * 1150.0f, 1150.0f, _e60.d))) * (1.0f - metal::smoothstep(2250.0f, 3250.0f, dist_5)));
}

metal::float4 leaf_space_f(
    metal::float3 p_25,
    const Globals& g
) {
    metal::float4 _e3 = g.sun;
    metal::float3 sun_6 = _e3.xyz;
    metal::float3 right_1 = metal::normalize(metal::cross(sun_6, metal::mkfloat3(0.0f, 1.0f, 0.0f)));
    metal::float3 up = metal::cross(right_1, sun_6);
    metal::float3 q_15 = metal::mkfloat3(metal::dot(right_1, p_25), metal::dot(up, p_25), metal::dot(sun_6, p_25));
    metal::float4 _e18 = g.leaf_center;
    metal::float3 delta_1 = q_15 - _e18.xyz;
    return metal::mkfloat4(delta_1.xy / metal::mkfloat2(768.0f), 0.5f - (delta_1.z / 4096.0f), 1.0f);
}

float canopy_visibility_f(
    metal::float3 p_26,
    float dist_6,
    metal::float3 owner,
    const Globals& g,
    metal::sampler shadow_sampler,
    metal::depth2d<float, metal::access::sample> leafDepth
) {
    float _e6 = g.optics.x;
    float _e19 = g.origin.w;
    bool _e23 = no_direct_sun_f(g);
    if (((((_e6 < 0.0f) || (dist_6 >= 620.0f)) || (p_26.y > 1450.0f)) || (_e19 > 0.5f)) || _e23) {
        return 1.0f;
    }
    metal::float4 _e26 = leaf_space_f(p_26, g);
    metal::float2 uv_14 = (_e26.xy * metal::mkfloat2(0.5f, -0.5f)) + metal::mkfloat2(0.5f);
    bool tree = owner.x < 100000.0f;
    float bias = tree ? metal::clamp(metal::abs(p_26.y - owner.y) * 0.64f, 1.25f, 9.0f) : 0.35f;
    float light_4 = leafDepth.sample_compare(site(3,shadow_sampler), uv_14, _e26.z - (bias / 4096.0f), metal::level(0.0f));
    return 1.0f - (((tree ? 0.53f : 0.82f) * (1.0f - light_4)) * (1.0f - metal::smoothstep(360.0f, 620.0f, dist_6)));
}

metal::float3 street_contact_f(
    metal::float3 p_29,
    float dist_7,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    float visibility = 1.0f;
    float paved = 0.0f;
    float planted = 0.0f;
    uint j_1 = 0u;
    if (((dist_7 > 2400.0f) || (p_29.y > 126.0f)) || metal::any(metal::abs(p_29.xz) >= metal::mkfloat2(24576.0f))) {
        return metal::mkfloat3(1.0f, 0.0f, 0.0f);
    }
    metal::uint2 tile_2 = metal::cv<metal::uint2>((p_29.xz + metal::mkfloat2(24576.0f)) / metal::mkfloat2(64.0f));
    metal::float4 h_6 = blocks[tile_2.x + (768u * tile_2.y)];
    bool loop_init_6 = true;
    while(true) {
        if (!loop_init_6) {
            uint _e183 = j_1;
            j_1 = _e183 + 1u;
        }
        loop_init_6 = false;
        uint _e43 = j_1;
        if (_e43 < static_cast<uint>(h_6.y)) {
        } else {
            break;
        }
        {
            uint _e50 = j_1;
            uint index_3 = static_cast<uint>(h_6.x) + (3u * _e50);
            metal::float4 b_7 = blocks[index_3];
            float _e61 = blocks[index_3 + 2u].w;
            if (_e61 < 0.0f) {
                continue;
            }
            metal::float4 halfSize = blocks[index_3 + 1u];
            metal::float2 u_6 = metal::mkfloat2(b_7.w, halfSize.w);
            metal::float2 q_16 = p_29.xz - b_7.xz;
            metal::float2 along = metal::mkfloat2(metal::dot(q_16, u_6), metal::dot(q_16, metal::mkfloat2(-(u_6.y), u_6.x)));
            metal::float2 gap = metal::max(metal::abs(along) - halfSize.xz, metal::mkfloat2(0.0f));
            float above_1 = (p_29.y - b_7.y) - halfSize.y;
            float below = (b_7.y - halfSize.y) - p_29.y;
            float weight = (1.0f - metal::smoothstep(0.0f, 1.2f, above_1)) * (1.0f - metal::smoothstep(1.0f, 4.0f, below));
            float edge_3 = metal::max(gap.x, gap.y);
            float key = metal::fract(metal::dot(b_7.xz, metal::mkfloat2(0.1721f, 0.2941f)));
            float apron = ((halfSize.y > 6.0f) || (metal::min(halfSize.x, halfSize.z) > 10.0f)) ? (3.85f + (key * 0.78f)) : (1.22f + (key * 0.94f));
            float path_1 = (1.0f - metal::smoothstep(apron - 0.25f, apron + 0.31f, edge_3)) * weight;
            float _e144 = paved;
            paved = metal::max(_e144, path_1);
            float width_1 = 2.46f + (key * 0.97f);
            float garden = (1.0f - metal::smoothstep(width_1 - 0.38f, width_1, edge_3)) * weight;
            float _e156 = planted;
            planted = metal::max(_e156, garden * (0.52f + (0.48f * key)));
            float reach_8 = metal::clamp(halfSize.y * 0.49f, 1.65f, 4.99f);
            float _e169 = visibility;
            float _e174 = sat_f(metal::length(gap) / reach_8);
            float _e177 = sq_f(1.0f - _e174);
            visibility = metal::min(_e169, 1.0f - ((0.61f * weight) * _e177));
        }
        LOOP_IS_BOUNDED
    }
    float _e185 = visibility;
    float _e186 = paved;
    float _e187 = planted;
    return metal::mix(metal::mkfloat3(_e185, _e186, _e187), metal::mkfloat3(1.0f, 0.0f, 0.0f), metal::smoothstep(1480.0f, 2400.0f, dist_7));
}

metal::float3 city_reflection_f(
    metal::float3 p_30,
    metal::float3 n_8,
    metal::float3 ray_6,
    float fp_2,
    metal::float3 background,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float4 _e7 = g.origin;
    metal::float4 _e12 = g.eye;
    float dist_15 = metal::length((p_30 - _e7.xyz) - _e12.xyz);
    float _e19 = g.optics.x;
    float _e25 = g.origin.w;
    if (((_e19 < 0.5f) || (_e25 > 0.5f)) || (dist_15 >= 3200.0f)) {
        return background;
    }
    metal::float3 o_3 = p_30 + (((metal::dot(n_8, ray_6) > 0.0f) ? n_8 : -(n_8)) * 0.11f);
    Bounce _e41 = scene_ray_f(o_3, ray_6, fp_2, dist_15, false, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    return metal::mix(background, _e41.rgb, _e41.weight * (1.0f - metal::smoothstep(2350.0f, 3200.0f, dist_15)));
}

metal::float2 reliefAny_f(
    metal::float3 rayStart_5,
    metal::float3 rayVector_5,
    float rayBound_5,
    float rayBias_5,
    metal::raytracing::primitive_acceleration_structure nativeRelief
) {    using namespace metal::raytracing;
    ray r;
    r.origin = rayStart_5;
    r.direction = rayVector_5;
    r.min_distance = rayBias_5;
    r.max_distance = metal::max(rayBound_5, rayBias_5 + 0.001f);
    intersector<triangle_data> tracer;
    tracer.accept_any_intersection(true);
    auto hit = tracer.intersect(r, nativeRelief);
    if (hit.type == intersection_type::none) return metal::mkfloat2(rayBound_5, -1.0f);
    return metal::mkfloat2(hit.distance, float(hit.primitive_id));
}

float ridge_eclipse_f(
    metal::float3 p_32,
    const Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    bool _e1 = no_direct_sun_f(g);
    float _e5 = g.optics.x;
    bool _e8 = sunset_f(g);
    if (_e1 || ((_e5 < 0.0f) && !(_e8))) {
        return 0.0f;
    }
    bool _e13 = sunset_f(g);
    if (!(_e13)) {
        metal::int2 cell_2 = metal::cv<metal::int2>(metal::floor((p_32.xz + metal::mkfloat2(2048.0f, 7168.0f)) / metal::mkfloat2(64.0f)));
        if (metal::all(cell_2 >= metal::mkint2(0)) && metal::all(cell_2 < metal::mkint2(128))) {
            float _e38 = g.canopy_origin.x;
            metal::float4 h_7 = blocks[(static_cast<uint>(_e38) - 16384u) + static_cast<uint>(cell_2.x + (128 * cell_2.y))];
            float _e57 = g.sun.w;
            if (p_32.y >= ((_e57 > 0.5f) ? h_7.x : h_7.y)) {
                return 0.0f;
            }
        }
    }
    metal::float2 dim_3 = metal::cv<metal::float2>(metal::mkuint2(ridge_mask.get_width(), ridge_mask.get_height()));
    metal::float2 uv_16 = ((metal::clamp((p_32.xz / metal::mkfloat2(49152.0f)) + metal::mkfloat2(0.5f), metal::mkfloat2(0.0f), metal::mkfloat2(1.0f)) * (dim_3 - metal::mkfloat2(1.0f))) + metal::mkfloat2(0.5f)) / dim_3;
    metal::float4 _e89 = ridge_mask.sample(repeat_samp, uv_16, metal::level(0.0f));
    metal::float3 occlusion = _e89.xyz;
    float _e96 = g.sun.w;
    bool _e101 = sunset_f(g);
    return _e101 ? occlusion.x : ((_e96 > 0.5f) ? occlusion.y : occlusion.z);
}

float building_eclipse_f(
    metal::float3 p_33,
    const Globals& g,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    float _e1 = ridge_eclipse_f(p_33, g, repeat_samp, ridge_mask, blocks, _buffer_sizes);
    float _e7 = g.optics.x;
    if ((_e1 <= 0.0f) || (_e7 < 0.5f)) {
        return _e1;
    }
    float _e14 = bed_f(p_33.xz, height_tex);
    float rise_1 = p_33.y - metal::max(0.0f, _e14);
    if (rise_1 <= 1.5f) {
        return _e1;
    }
    metal::float4 _e26 = g.sun;
    metal::float2 _e30 = reliefAny_f(p_33 + metal::mkfloat3(0.0f, 1.55f, 0.0f), _e26.xyz, 12741.0f, 16.0f, nativeRelief);
    float shadow_2 = (_e30.y >= 0.0f) ? 1.0f : 0.0f;
    return metal::mix(_e1, shadow_2, metal::smoothstep(1.5f, 7.5f, rise_1));
}

float crown_sun_f(
    metal::float3 p_34,
    float dist_8,
    const Globals& g,
    metal::sampler shadow_sampler,
    metal::depth2d<float, metal::access::sample> leafDepth
) {
    float _e4 = canopy_visibility_f(p_34, dist_8, metal::mkfloat3(1000000.0f), g, shadow_sampler, leafDepth);
    return _e4;
}

float detail_sun_f(
    metal::float3 p_35,
    float dist_9,
    const Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {
    bool _e2 = no_direct_sun_f(g);
    if (_e2) {
        return 1.0f;
    }
    float _e7 = g.optics.x;
    float _e16 = g.origin.w;
    if (((_e7 < 0.5f) || (dist_9 > 1650.0f)) || (_e16 > 0.5f)) {
        return 1.0f;
    }
    metal::float4 _e25 = g.pavement.inner[0];
    bool field_1 = metal::all(metal::abs(p_35.xz - _e25.xy) < metal::mkfloat2(850.0f, 2580.0f));
    bool inland_1 = (((p_35.x > 3500.0f) && (p_35.x < 10200.0f)) && (p_35.z < -500.0f)) && (p_35.z > -8600.0f);
    if (!(field_1) && !(inland_1)) {
        if ((p_35.y > 12.0f) || (p_35.y < -9.0f)) {
            return 1.0f;
        }
        metal::float2 q_17 = p_35.xz;
        if (!(((((metal::all(metal::abs(q_17 - metal::mkfloat2(3770.0f, 21620.0f)) < metal::mkfloat2(320.0f, 425.0f)) || metal::all(metal::abs(q_17 - metal::mkfloat2(1685.0f, 11210.0f)) < metal::mkfloat2(480.0f, 250.0f))) || metal::all(metal::abs(q_17 - metal::mkfloat2(3050.0f, 9196.0f)) < metal::mkfloat2(480.0f, 270.0f))) || metal::all(metal::abs(q_17 - metal::mkfloat2(-2165.0f, -4003.0f)) < metal::mkfloat2(520.0f, 300.0f))) || metal::all(metal::abs(q_17 - metal::mkfloat2(2175.0f, -8190.0f)) < metal::mkfloat2(490.0f, 490.0f))))) {
            return 1.0f;
        }
    }
    metal::float4 _e119 = g.sun;
    metal::float3 sun_7 = _e119.xyz;
    metal::float2 _e130 = nativeAny_f(p_35 + (sun_7 * 0.017f), sun_7, field_1 ? 495.0f : 190.0f, field_1 ? 0.58f : 0.07f, nativeScene);
    return 1.0f - ((0.97f * ((_e130.y >= 0.0f) ? 1.0f : 0.0f)) * (1.0f - metal::smoothstep(1180.0f, 1650.0f, dist_9)));
}

metal::float3 district_normal_f(
    metal::float3 raw,
    metal::float3 p_36,
    bool relative,
    const Globals& g
) {
    metal::float3 _e3 = metal::dfdy(p_36);
    metal::float3 _e4 = metal::dfdx(p_36);
    metal::float3 f_6 = metal::cross(_e3, _e4);
    if (metal::all(metal::abs(raw - metal::mkfloat3(0.6f, -0.8f, 0.0f)) < metal::mkfloat3(0.0001f))) {
        metal::float3 normal_2 = f_6 * metal::rsqrt(metal::max(0.000000000000000001f, metal::dot(f_6, f_6)));
        metal::float4 _e24 = g.eye;
        metal::float4 _e28 = g.origin;
        return (metal::dot(normal_2, relative ? -(p_36) : ((_e24.xyz + _e28.xyz) - p_36)) >= 0.0f) ? normal_2 : -(normal_2);
    }
    return metal::normalize(raw);
}

metal::float3 park_turf_f(
    metal::float2 p_37,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e5 = noise_f(p_37 * 0.012f, noise_tex, repeat_samp);
    float _e10 = noise_f((p_37 * 0.029f) + metal::mkfloat2(_e5 * 1.7f), noise_tex, repeat_samp);
    float _e13 = noise_f(p_37 * 0.13f, noise_tex, repeat_samp);
    float _e18 = noise_f(p_37 * 0.69f, noise_tex, repeat_samp);
    float _e24 = noise_f(p_37 * 2.7f, noise_tex, repeat_samp);
    float lawn = ((_e13 * 0.54f) + (_e18 * 0.31f)) + (0.15f * _e24);
    metal::float3 leaf_1 = metal::mix(metal::mkfloat3(0.031f, 0.071f, 0.021f), metal::mkfloat3(0.148f, 0.183f, 0.055f), metal::smoothstep(0.23f, 0.81f, _e10));
    return leaf_1 * (0.66f + (0.68f * lawn));
}

float curb_line_f(
    float distance,
    float half_width,
    float pixel
) {
    float radius_2 = metal::max(0.012f, pixel * 0.5f);
    float _e14 = sat_f(half_width / radius_2);
    return (1.0f - metal::smoothstep(half_width - radius_2, half_width + radius_2, metal::abs(distance))) * _e14;
}

metal::float3 district_road_f(
    float tag,
    metal::float3 a_7,
    metal::float3 p_39,
    float fp_4,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 tile = {};
    metal::float3 color_4 = {};
    float center_2 = {};
    float stripe = {};
    float _e7 = noise_f(p_39.xz * 0.43f, noise_tex, repeat_samp);
    float grain_1 = metal::mix(_e7, 0.5f, metal::smoothstep(0.6f, 2.0f, fp_4));
    float _e16 = noise_f(p_39.xz * 0.017f, noise_tex, repeat_samp);
    float near_1 = 1.0f - metal::smoothstep(0.4f, 1.8f, fp_4);
    metal::float2 st = a_7.xy;
    if (tag == 27.0f) {
        bool flagstone = a_7.z > 8.0f;
        bool promenade = a_7.z > 4.0f;
        bool brick = a_7.z < 2.6f;
        metal::float2 spacing = promenade ? (flagstone ? metal::mkfloat2(0.51f, 0.88f) : metal::mkfloat2(0.65f, 1.1f)) : (brick ? metal::mkfloat2(1.72f, 2.31f) : metal::mkfloat2(0.88f, 1.37f));
        tile = st * spacing;
        float _e53 = tile.y;
        float _e60 = tile.x;
        tile.x = _e60 + (0.5f * metal::fract(metal::floor(_e53) * 0.5f));
        metal::float2 _e62 = tile;
        metal::float2 seam = metal::abs(metal::fract(_e62) - metal::mkfloat2(0.5f));
        float _e72 = curb_line_f(metal::min(seam.x, seam.y), 0.027f, fp_4);
        float grout = 0.31f * _e72;
        float _e84 = curb_line_f((metal::abs(st.y) - (a_7.z * 0.5f)) - 0.13f, 0.13f, fp_4);
        if (metal::abs(a_7.z - 8.5f) < 0.01f) {
            float _e96 = curb_line_f(metal::abs(st.y) - 3.55f, 0.25f, fp_4);
            float _e102 = curb_line_f(metal::abs(st.y) - 3.05f, 0.07f, fp_4);
            float _e112 = curb_line_f(metal::fract(st.x / 11.0f) - 0.5f, 0.011f, fp_4 / 11.0f);
            metal::float3 stone_1 = metal::mix(metal::mkfloat3(0.441f, 0.453f, 0.435f), metal::mkfloat3(0.139f, 0.158f, 0.173f), _e96);
            return metal::mix(stone_1, metal::mkfloat3(0.58f, 0.341f, 0.175f), _e102) * (((0.91f + (0.16f * grain_1)) + (0.09f * _e16)) - (near_1 * (grout + (0.23f * _e112))));
        }
        metal::float3 paving_1 = promenade ? (flagstone ? metal::mkfloat3(0.506f, 0.437f, 0.326f) : metal::mkfloat3(0.425f, 0.43f, 0.414f)) : (brick ? metal::mkfloat3(0.36f, 0.235f, 0.172f) : metal::mkfloat3(0.446f, 0.423f, 0.361f));
        float _e168 = curb_line_f((metal::abs(st.y) - (a_7.z * 0.5f)) + 0.52f, 0.126f, fp_4);
        metal::float3 c_26 = paving_1 * (((0.87f + (0.18f * grain_1)) + (0.12f * _e16)) + (near_1 * ((0.16f * _e84) - grout)));
        return metal::mix(c_26, metal::mkfloat3(0.733f, 0.528f, 0.222f), (_e168 * near_1) * (promenade ? 0.79f : 0.19f));
    }
    float half_road = metal::max(1.0f, a_7.z * 0.5f) - 0.57f;
    bool minor = tag == 26.0f;
    bool avenue = a_7.z > 14.5f;
    float lane = avenue ? (half_road * 0.5f) : half_road;
    float lateral = metal::abs(st.y);
    float wheel = metal::abs(metal::fract(lateral / lane) - 0.5f) * lane;
    float _e221 = curb_line_f(wheel - metal::min(0.764f, 0.241f * lane), 0.26f, fp_4);
    float slope_2 = 1.0f - (0.168f * metal::smoothstep(half_road - 0.47f, half_road + 0.4f, lateral));
    bool quay = avenue && (a_7.z < 19.4f);
    bool narrow = a_7.z < 12.3f;
    bool bus = (a_7.z > 13.2f) && !(avenue);
    color_4 = minor ? metal::mkfloat3(0.173f, 0.175f, 0.171f) : metal::mkfloat3(0.122f, 0.138f, 0.152f);
    if (quay) {
        color_4 = metal::mkfloat3(0.132f, 0.142f, 0.145f);
    }
    if (narrow && !(minor)) {
        color_4 = metal::mkfloat3(0.152f, 0.144f, 0.126f);
    }
    if (minor) {
        metal::float2 cobble = metal::fract(st * metal::mkfloat2(1.87f, 2.45f));
        float _e276 = curb_line_f(metal::min(cobble.x, cobble.y), 0.057f, fp_4 * 2.0f);
        metal::float3 _e280 = color_4;
        color_4 = _e280 * (1.0f - ((near_1 * 0.29f) * _e276));
    }
    float _e286 = curb_line_f((lateral - half_road) + 0.21f, 0.18f, fp_4);
    float _e296 = curb_line_f(metal::fract(st.x / 27.0f) - 0.5f, 0.021f, fp_4 / 27.0f);
    metal::float3 _e304 = color_4;
    color_4 = _e304 * (1.0f - (_e286 * (0.12f + (0.45f * _e296))));
    if (bus || quay) {
        float bike = 1.0f - metal::smoothstep(1.35f, 1.6f, half_road - lateral);
        metal::float3 _e313 = color_4;
        color_4 = metal::mix(_e313, quay ? metal::mkfloat3(0.085f, 0.239f, 0.174f) : metal::mkfloat3(0.327f, 0.096f, 0.069f), 0.66f * bike);
    }
    float repair = 1.0f - metal::smoothstep(0.91f, 1.01f, metal::abs(metal::fract((st.x * 0.028f) + (0.009f * grain_1)) - 0.5f) * 2.0f);
    metal::float3 _e351 = color_4;
    color_4 = _e351 * (1.0f - (((0.115f * near_1) * repair) * metal::step(0.69f, _e16)));
    float _e361 = noise_f((st * metal::mkfloat2(0.041f, 0.76f)) + metal::mkfloat2(0.26f * _e16), noise_tex, repeat_samp);
    float _e370 = noise_f(metal::floor(st * metal::mkfloat2(0.054f, 0.34f)) + metal::mkfloat2(0.047f), noise_tex, repeat_samp);
    metal::float3 _e393 = color_4;
    color_4 = _e393 * (slope_2 * ((((0.73f + (0.31f * _e16)) + (0.18f * grain_1)) - (0.18f * _e221)) + (near_1 * ((0.16f * (_e361 - 0.5f)) + (0.19f * (_e370 - 0.5f))))));
    metal::float3 _e403 = color_4;
    color_4 = _e403 * (0.83f + (0.17f * metal::smoothstep(0.0f, 1.35f, half_road - lateral)));
    if (!(minor)) {
        float _e413 = curb_line_f(lateral - ((tag == 24.0f) ? 0.187f : 0.0f), 0.095f, fp_4);
        center_2 = _e413;
        float _e417 = curb_line_f(lateral - half_road, 0.113f, fp_4);
        stripe = _e417;
        if (avenue) {
            float _e421 = curb_line_f(lateral - lane, 0.096f, fp_4);
            float _e431 = curb_line_f(metal::fract(st.x / 8.4f) - 0.5f, 0.226f, fp_4 / 8.4f);
            float _e433 = stripe;
            stripe = _e433 + (_e421 * _e431);
        }
        if (tag == 28.0f) {
            center_2 = 0.0f;
            if (avenue) {
                metal::float3 _e438 = color_4;
                color_4 = metal::mix(_e438, metal::mkfloat3(0.31f, 0.145f, 0.088f), 0.38f);
            }
            float _e454 = curb_line_f(metal::fract(st.y / 1.188f) - 0.5f, 0.245f, fp_4 / 1.188f);
            float _e457 = curb_line_f(lateral, half_road - 0.22f, fp_4);
            stripe = _e454 * _e457;
        }
        if (narrow) {
            float _e468 = curb_line_f(metal::fract(st.x / 6.0f) - 0.5f, 0.23f, fp_4 / 6.0f);
            float _e469 = center_2;
            center_2 = _e469 * _e468;
        }
        if (quay || bus) {
            float _e476 = curb_line_f((lateral - half_road) + 1.5f, 0.086f, fp_4);
            float _e477 = stripe;
            stripe = _e477 + _e476;
        }
        float fresh = 0.72f + (0.16f * grain_1);
        metal::float3 _e483 = color_4;
        float _e488 = stripe;
        float _e490 = sat_f(_e488 * fresh);
        color_4 = metal::mix(_e483, metal::mkfloat3(0.94f, 0.94f, 0.86f), _e490);
        metal::float3 _e492 = color_4;
        float _e497 = center_2;
        color_4 = metal::mix(_e492, metal::mkfloat3(0.98f, 0.66f, 0.14f), _e497 * fresh);
    }
    metal::float3 _e500 = color_4;
    return _e500;
}

metal::float3 window_sky_f(
    metal::float3 p_40,
    metal::float3 dir_1,
    float exposure,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    metal::float4 _e5 = g.sun;
    float _e8 = sat_f(metal::dot(dir_1, _e5.xyz));
    float disc_2 = ((0.454f * metal::pow(_e8, 23.0f)) + (0.81f * metal::pow(_e8, 162.0f))) + (1.02f * metal::pow(_e8, 920.0f));
    metal::float3 _e25 = sky_from_f(p_40, dir_1, g, noise_tex, repeat_samp, twilight_map);
    metal::float3 _e26 = sunColor_f(g);
    float _e28 = sat_f(exposure);
    return metal::max(metal::mkfloat3(0.0f), _e25 - ((_e26 * disc_2) * (1.0f - _e28)));
}

float water_light_f(
    float exposure_1
) {
    return metal::mix(0.18f, 1.0f, metal::smoothstep(0.045f, 0.83f, exposure_1));
}

metal::float3 facade_glass_f(
    metal::float3 p_41,
    metal::float3 n_11,
    metal::float3 tint_3,
    float light,
    float fp_5,
    bool framed,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 environment = {};
    float ridge = -2.0f;
    int i_11 = 0;
    metal::float4 _e8 = g.origin;
    metal::float4 _e13 = g.eye;
    metal::float3 eyeRay = metal::normalize((p_41 - _e8.xyz) - _e13.xyz);
    metal::float3 ray_9 = metal::reflect(eyeRay, n_11);
    bool _e18 = no_direct_sun_f(g);
    metal::float4 _e21 = g.sun;
    float _e24 = sat_f(metal::dot(n_11, _e21.xyz));
    float exposure_2 = _e18 ? 0.0f : (light * _e24);
    metal::float3 _e28 = window_sky_f(p_41, ray_9, exposure_2, g, noise_tex, repeat_samp, twilight_map);
    environment = _e28;
    float _e33 = g.optics.x;
    bool _e40 = afterglow_f(g);
    if (((_e33 > 0.5f) && (ray_9.y > 0.025f)) && !(_e40)) {
        metal::float3 _e52 = wind_coord_f(p_41 + (ray_9 * metal::max(1.0f, (2450.0f - p_41.y) / ray_9.y)), g);
        float _e53 = mass_f(_e52, noise_tex, repeat_samp);
        metal::float3 _e54 = environment;
        float _e62 = g.sun.w;
        float _e73 = g.climate.x;
        environment = metal::mix(_e54, metal::mkfloat3(0.69f, 0.74f, 0.79f) * (0.44f + (0.56f * _e62)), 0.64f * metal::smoothstep(0.43f, 0.68f, _e53 + (0.035f * _e73)));
    }
    float blend_1 = metal::smoothstep(-0.04f, 0.06f, ray_9.y);
    float _e88 = g.optics.x;
    float _e94 = g.optics.x;
    float _e100 = g.origin.w;
    if ((_e88 >= 0.0f) && ((_e94 < 0.5f) || (_e100 > 0.5f))) {
        bool loop_init_7 = true;
        while(true) {
            if (!loop_init_7) {
                int _e135 = i_11;
                i_11 = _e135 + 1;
            }
            loop_init_7 = false;
            int _e109 = i_11;
            if (_e109 < 3) {
            } else {
                break;
            }
            {
                int _e116 = i_11;
                float d_10 = metal::mkfloat3(420.0f, 2250.0f, 6380.0f)[_e116];
                float _e118 = ridge;
                float _e127 = bed_f(p_41.xz + (metal::normalize(ray_9.xz + metal::mkfloat2(0.00001f)) * d_10), height_tex);
                ridge = metal::max(_e118, (metal::max(_e127, 0.0f) - p_41.y) / d_10);
            }
            LOOP_IS_BOUNDED
        }
        float slope_3 = ray_9.y / metal::max(metal::length(ray_9.xz), 0.001f);
        metal::float3 _e147 = environment;
        float _e148 = ridge;
        float _e151 = ridge;
        environment = metal::mix(metal::mkfloat3(0.073f, 0.112f, 0.12f), _e147, metal::smoothstep(_e148 - 0.017f, _e151 + 0.017f, slope_3));
    } else {
        if (ray_9.y < 0.0f) {
            metal::float3 _e163 = environment;
            environment = metal::mix(metal::mkfloat3(0.042f, 0.097f, 0.105f), _e163, blend_1);
        }
    }
    metal::float3 _e165 = environment;
    metal::float3 _e166 = city_reflection_f(p_41, n_11, ray_9, fp_5, _e165, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    float _e169 = sat_f(metal::abs(metal::dot(eyeRay, n_11)));
    float fresnel = 0.055f + (0.945f * metal::pow(1.0f - _e169, 5.0f));
    metal::float4 _e180 = g.sun;
    float _e183 = sat_f(metal::dot(ray_9, _e180.xyz));
    float gloss_1 = _e18 ? 0.0f : metal::pow(_e183, 1650.0f / (1.0f + (metal::min(fp_5, 3.0f) * 2.0f)));
    float _e198 = g.sun.w;
    metal::float3 back = (tint_3 * (0.28f + (0.23f * _e198))) + metal::mkfloat3(0.009f, 0.016f, 0.021f);
    float clear_3 = 1.0f - metal::smoothstep(0.049f, 0.084f, tint_3.x);
    float _e226 = g.optics.x;
    float faceWeight = (_e226 > 0.5f) ? (0.25f + (0.39f * clear_3)) : (0.15f + (0.18f * clear_3));
    float _e235 = twilight_f(g);
    metal::float3 _e250 = sunColor_f(g);
    metal::float4 _e257 = g.sun;
    metal::float3 glass_2 = metal::mix(back * (0.5f + (0.71f * exposure_2)), _e166 * (1.0f - (_e235 * (0.43f - (0.52f * metal::smoothstep(0.0f, 0.46f, exposure_2))))), metal::mix(faceWeight, 0.965f, fresnel)) + (((((_e250 * gloss_1) * light) * metal::smoothstep(0.0f, 0.07f, metal::dot(n_11, _e257.xyz))) * (0.69f + (1.6f * fresnel))) * blend_1);
    if (framed) {
        float _e276 = g.sun.w;
        float _e279 = sq_f(1.0f - _e276);
        float occupied = metal::smoothstep(0.103f, 0.131f, tint_3.x) * _e279;
        return glass_2 + ((metal::mkfloat3(0.63f, 0.34f, 0.14f) * occupied) * (1.0f - fresnel));
    }
    metal::float2 cells = metal::mkfloat2((metal::abs(n_11.x) > metal::abs(n_11.z)) ? p_41.z : p_41.x, p_41.y) / metal::mkfloat2(2.55f, 3.35f);
    metal::float2 joint = metal::abs(metal::fract(cells) - metal::mkfloat2(0.5f));
    float _e313 = curb_line_f(joint.x, 0.009f, fp_5 / 2.55f);
    float _e318 = curb_line_f(joint.y, 0.009f, fp_5 / 3.35f);
    float mullion = metal::max(_e313, _e318);
    return metal::mix(glass_2, metal::mkfloat3(0.024f, 0.036f, 0.051f), (0.67f * mullion) * (1.0f - metal::smoothstep(0.15f, 0.56f, fp_5)));
}

metal::float3 x2_glass_f(
    metal::float3 p_41,
    metal::float3 n_11,
    metal::float3 tint_3,
    float light,
    float fp_5,
    bool framed,
    metal::float3 x2_sky,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 environment = {};
    float ridge = -2.0f;
    int i_11 = 0;
    metal::float4 _e8 = g.origin;
    metal::float4 _e13 = g.eye;
    metal::float3 eyeRay = metal::normalize((p_41 - _e8.xyz) - _e13.xyz);
    metal::float3 ray_9 = metal::reflect(eyeRay, n_11);
    bool _e18 = no_direct_sun_f(g);
    metal::float4 _e21 = g.sun;
    float _e24 = sat_f(metal::dot(n_11, _e21.xyz));
    float exposure_2 = _e18 ? 0.0f : (light * _e24);
    metal::float3 _e28 = x2_sky;
    environment = _e28;
    float _e33 = g.optics.x;
    bool _e40 = afterglow_f(g);
    if (((_e33 > 0.5f) && (ray_9.y > 0.025f)) && !(_e40)) {
        metal::float3 _e52 = wind_coord_f(p_41 + (ray_9 * metal::max(1.0f, (2450.0f - p_41.y) / ray_9.y)), g);
        float _e53 = mass_f(_e52, noise_tex, repeat_samp);
        metal::float3 _e54 = environment;
        float _e62 = g.sun.w;
        float _e73 = g.climate.x;
        environment = metal::mix(_e54, metal::mkfloat3(0.69f, 0.74f, 0.79f) * (0.44f + (0.56f * _e62)), 0.64f * metal::smoothstep(0.43f, 0.68f, _e53 + (0.035f * _e73)));
    }
    float blend_1 = metal::smoothstep(-0.04f, 0.06f, ray_9.y);
    float _e88 = g.optics.x;
    float _e94 = g.optics.x;
    float _e100 = g.origin.w;
    if ((_e88 >= 0.0f) && ((_e94 < 0.5f) || (_e100 > 0.5f))) {
        bool loop_init_7 = true;
        while(true) {
            if (!loop_init_7) {
                int _e135 = i_11;
                i_11 = _e135 + 1;
            }
            loop_init_7 = false;
            int _e109 = i_11;
            if (_e109 < 3) {
            } else {
                break;
            }
            {
                int _e116 = i_11;
                float d_10 = metal::mkfloat3(420.0f, 2250.0f, 6380.0f)[_e116];
                float _e118 = ridge;
                float _e127 = bed_f(p_41.xz + (metal::normalize(ray_9.xz + metal::mkfloat2(0.00001f)) * d_10), height_tex);
                ridge = metal::max(_e118, (metal::max(_e127, 0.0f) - p_41.y) / d_10);
            }
            LOOP_IS_BOUNDED
        }
        float slope_3 = ray_9.y / metal::max(metal::length(ray_9.xz), 0.001f);
        metal::float3 _e147 = environment;
        float _e148 = ridge;
        float _e151 = ridge;
        environment = metal::mix(metal::mkfloat3(0.073f, 0.112f, 0.12f), _e147, metal::smoothstep(_e148 - 0.017f, _e151 + 0.017f, slope_3));
    } else {
        if (ray_9.y < 0.0f) {
            metal::float3 _e163 = environment;
            environment = metal::mix(metal::mkfloat3(0.042f, 0.097f, 0.105f), _e163, blend_1);
        }
    }
    metal::float3 _e165 = environment;
    metal::float3 _e166 = city_reflection_f(p_41, n_11, ray_9, fp_5, _e165, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    float _e169 = sat_f(metal::abs(metal::dot(eyeRay, n_11)));
    float fresnel = 0.055f + (0.945f * metal::pow(1.0f - _e169, 5.0f));
    metal::float4 _e180 = g.sun;
    float _e183 = sat_f(metal::dot(ray_9, _e180.xyz));
    float gloss_1 = _e18 ? 0.0f : metal::pow(_e183, 1650.0f / (1.0f + (metal::min(fp_5, 3.0f) * 2.0f)));
    float _e198 = g.sun.w;
    metal::float3 back = (tint_3 * (0.28f + (0.23f * _e198))) + metal::mkfloat3(0.009f, 0.016f, 0.021f);
    float clear_3 = 1.0f - metal::smoothstep(0.049f, 0.084f, tint_3.x);
    float _e226 = g.optics.x;
    float faceWeight = (_e226 > 0.5f) ? (0.25f + (0.39f * clear_3)) : (0.15f + (0.18f * clear_3));
    float _e235 = twilight_f(g);
    metal::float3 _e250 = sunColor_f(g);
    metal::float4 _e257 = g.sun;
    metal::float3 glass_2 = metal::mix(back * (0.5f + (0.71f * exposure_2)), _e166 * (1.0f - (_e235 * (0.43f - (0.52f * metal::smoothstep(0.0f, 0.46f, exposure_2))))), metal::mix(faceWeight, 0.965f, fresnel)) + (((((_e250 * gloss_1) * light) * metal::smoothstep(0.0f, 0.07f, metal::dot(n_11, _e257.xyz))) * (0.69f + (1.6f * fresnel))) * blend_1);
    if (framed) {
        float _e276 = g.sun.w;
        float _e279 = sq_f(1.0f - _e276);
        float occupied = metal::smoothstep(0.103f, 0.131f, tint_3.x) * _e279;
        return glass_2 + ((metal::mkfloat3(0.63f, 0.34f, 0.14f) * occupied) * (1.0f - fresnel));
    }
    metal::float2 cells = metal::mkfloat2((metal::abs(n_11.x) > metal::abs(n_11.z)) ? p_41.z : p_41.x, p_41.y) / metal::mkfloat2(2.55f, 3.35f);
    metal::float2 joint = metal::abs(metal::fract(cells) - metal::mkfloat2(0.5f));
    float _e313 = curb_line_f(joint.x, 0.009f, fp_5 / 2.55f);
    float _e318 = curb_line_f(joint.y, 0.009f, fp_5 / 3.35f);
    float mullion = metal::max(_e313, _e318);
    return metal::mix(glass_2, metal::mkfloat3(0.024f, 0.036f, 0.051f), (0.67f * mullion) * (1.0f - metal::smoothstep(0.15f, 0.56f, fp_5)));
}

metal::float3 district_paving_f(
    metal::float4 a_8,
    metal::float3 p_42,
    float fp_6,
    metal::float3 n_12,
    float light_1,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 c_19 = {};
    metal::float2 uv_3 = {};
    metal::float2 w = metal::mkfloat2(0.355f, 0.313f);
    metal::float3 glass = {};
    float k_6 = metal::rint(a_8.w);
    c_19 = a_8.xyz;
    if (k_6 == 50.0f) {
        metal::float3 _e12 = park_turf_f(p_42.xz, noise_tex, repeat_samp);
        return _e12;
    }
    if ((k_6 == 66.0f) || (k_6 == 65.0f)) {
        metal::float2 _e20 = rotate_f(p_42.xz, 0.13f);
        metal::float2 uv_17 = _e20 * 0.24f;
        metal::float2 gap_1 = metal::abs(metal::fract(uv_17) - metal::mkfloat2(0.5f));
        float _e34 = curb_line_f(metal::min(gap_1.x, gap_1.y), 0.009f, fp_6 * 0.24f);
        metal::float3 _e35 = c_19;
        float _e37 = noise_f(metal::floor(uv_17), noise_tex, repeat_samp);
        float _e45 = noise_f(p_42.xz * 1.35f, noise_tex, repeat_samp);
        return _e35 * (((0.93f + (0.09f * _e37)) + (0.05f * _e45)) - ((0.23f * _e34) * (1.0f - metal::smoothstep(0.15f, 1.6f, fp_6))));
    }
    if (k_6 == 67.0f) {
        metal::float2 _e63 = rotate_f(p_42.xz, 0.06f);
        uv_3 = _e63 * metal::mkfloat2(1.14f, 2.6f);
        float _e71 = uv_3.y;
        float _e77 = uv_3.x;
        uv_3.x = _e77 + (0.5f * metal::fmod(metal::floor(_e71), 2.0f));
        metal::float2 _e79 = uv_3;
        metal::float2 gap_2 = metal::abs(metal::fract(_e79 + metal::mkfloat2(0.5f)) - metal::mkfloat2(0.5f));
        metal::float3 _e88 = c_19;
        metal::float2 _e89 = uv_3;
        float _e91 = noise_f(metal::floor(_e89), noise_tex, repeat_samp);
        float _e100 = curb_line_f(metal::min(gap_2.x, gap_2.y), 0.042f, fp_6);
        return _e88 * ((0.83f + (0.27f * _e91)) - ((0.28f * _e100) * (1.0f - metal::smoothstep(0.1f, 0.65f, fp_6))));
    }
    if (k_6 == 48.0f) {
        float _e116 = noise_f(p_42.xz * 13.0f, noise_tex, repeat_samp);
        float grain_2 = metal::mix(_e116, 0.5f, metal::smoothstep(0.026f, 0.15f, fp_6));
        metal::float3 _e122 = c_19;
        float _e126 = noise_f(p_42.xz * 0.36f, noise_tex, repeat_samp);
        return _e122 * ((0.79f + (0.24f * _e126)) + (0.19f * grain_2));
    }
    if (k_6 == 46.0f) {
        metal::float2 _e139 = rotate_f(p_42.xz, 0.25f);
        metal::float2 uv_18 = _e139 * metal::mkfloat2(0.74f, 1.57f);
        metal::float2 joint_1 = metal::abs(metal::fract(uv_18) - metal::mkfloat2(0.5f));
        float _e152 = noise_f(p_42.xz * 1.46f, noise_tex, repeat_samp);
        float _e157 = curb_line_f(metal::min(joint_1.x, joint_1.y), 0.036f, fp_6);
        float _e161 = noise_f(metal::floor(uv_18) * 0.28f, noise_tex, repeat_samp);
        metal::float3 _e162 = c_19;
        return _e162 * (((0.84f + (0.28f * _e161)) + (0.19f * (_e152 - 0.5f))) - ((0.28f * _e157) * (1.0f - metal::smoothstep(0.25f, 1.0f, fp_6))));
    }
    if ((k_6 >= 24.0f) && (k_6 <= 28.0f)) {
        metal::float3 _e187 = c_19;
        metal::float3 _e188 = district_road_f(k_6, _e187, p_42, fp_6, noise_tex, repeat_samp);
        return _e188;
    }
    if (k_6 == 31.0f) {
        float _e197 = g.eye.w;
        float _e203 = g.eye.w;
        float _e209 = noise_f((p_42.xz * 0.092f) + metal::mkfloat2(_e197 * 0.094f, -(_e203) * 0.15f), noise_tex, repeat_samp);
        metal::float2 _e212 = rotate_f(p_42.xz, 0.63f);
        float _e218 = g.eye.w;
        float _e224 = noise_f((_e212 * 0.413f) - metal::mkfloat2(_e218 * 0.28f, 0.0f), noise_tex, repeat_samp);
        metal::float3 ripple = metal::normalize(metal::mkfloat3((_e209 - 0.5f) * 0.285f, 1.0f, (_e224 - 0.5f) * 0.153f));
        metal::float4 _e238 = g.origin;
        metal::float4 _e243 = g.eye;
        metal::float3 ray_10 = metal::normalize((p_42 - _e238.xyz) - _e243.xyz);
        metal::float4 _e250 = g.origin;
        metal::float4 _e255 = g.eye;
        metal::float3 _e259 = water_radiance_f(p_42, metal::reflect(ray_10, ripple), metal::length((p_42 - _e250.xyz) - _e255.xyz), g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        float _e262 = sat_f(metal::dot(-(ray_10), ripple));
        float fresnel_1 = 0.041f + (0.122f * metal::pow(1.0f - _e262, 3.0f));
        float wall_2 = metal::smoothstep(0.76f, 1.0f, metal::abs(a_8.y));
        bool _e285 = period_has_f(PERIOD_LIT_WATER, g);
        metal::float3 river = _e285 ? metal::mkfloat3(0.031f, 0.017f, 0.039f) : metal::mkfloat3(0.014f, 0.077f, 0.071f);
        bool _e302 = period_has_f(PERIOD_LIT_WATER, g);
        float _e307 = water_light_f(light_1);
        bool _e309 = period_has_f(PERIOD_LIT_WATER, g);
        bool _e312 = no_direct_sun_f(g);
        return (((river * ((0.72f + (0.43f * _e209)) + (0.19f * _e224))) * metal::mix(0.23f, 1.0f, light_1)) + ((_e259 * (fresnel_1 + (_e302 ? 0.107f : 0.0f))) * (_e312 ? 1.0f : (_e309 ? _e307 : 1.0f)))) * (1.0f - (0.46f * wall_2));
    }
    float near_2 = 1.0f - metal::smoothstep(0.35f, 1.8f, fp_6);
    if (((k_6 >= 1.0f) && (k_6 <= 5.0f)) && (metal::abs(n_12.y) < 0.58f)) {
        metal::float2 tangent = metal::normalize(metal::mkfloat2(n_12.z, -(n_12.x)) + metal::mkfloat2(0.00001f));
        float u_7 = metal::dot(p_42.xz, tangent);
        metal::float2 pitch_2 = (k_6 == 3.0f) ? metal::mkfloat2(4.25f, 3.19f) : metal::mkfloat2(2.45f, 3.63f);
        float _e366 = curb_line_f(metal::fract((p_42.y / 14.3f) + 0.028f) - 0.5f, 0.058f, fp_6 / 14.3f);
        float _e379 = curb_line_f(metal::fract(u_7 / (pitch_2.x * 2.0f)) - 0.5f, 0.071f, fp_6 / (pitch_2.x * 2.0f));
        metal::float2 cells_1 = metal::mkfloat2(u_7, p_42.y) / pitch_2;
        metal::float2 panes = metal::abs(metal::fract(cells_1) - metal::mkfloat2(0.5f));
        if (k_6 == 2.0f) {
            w = metal::mkfloat2(0.332f, 0.31f);
        }
        if (k_6 == 3.0f) {
            w = metal::mkfloat2(0.211f, 0.246f);
        }
        if (k_6 == 4.0f) {
            w = metal::mkfloat2(0.286f, 0.32f);
        }
        if (k_6 == 5.0f) {
            w = metal::mkfloat2(0.401f, 0.362f);
        }
        metal::float3 masonry = (k_6 == 3.0f) ? metal::mkfloat3(0.36f, 0.179f, 0.111f) : metal::mkfloat3(0.35f, 0.338f, 0.3f);
        metal::float3 _e423 = c_19;
        c_19 = metal::mix(_e423, masonry, (k_6 == 5.0f) ? 0.31f : 0.59f);
        metal::float2 aa_1 = metal::clamp(metal::mkfloat2(0.55f * fp_6) / pitch_2, metal::mkfloat2(0.005f), metal::mkfloat2(0.45f));
        metal::float2 _e439 = w;
        metal::float2 _e441 = w;
        metal::float2 band_2 = metal::mkfloat2(1.0f) - metal::smoothstep(_e439 - aa_1, _e441 + aa_1, panes);
        float fade_1 = metal::smoothstep(0.75f, 3.8f, fp_6);
        float _e454 = w.x;
        float _e456 = w.y;
        float mask_1 = metal::mix(band_2.x * band_2.y, (_e454 * _e456) * 4.0f, fade_1);
        metal::float4 _e463 = g.origin;
        metal::float4 _e468 = g.eye;
        metal::float3 dir_2 = metal::reflect(metal::normalize((p_42 - _e463.xyz) - _e468.xyz), n_12);
        metal::float4 _e475 = g.sun;
        float _e478 = sat_f(metal::dot(n_12, _e475.xyz));
        bool _e481 = no_direct_sun_f(g);
        float exposure_3 = _e481 ? 0.0f : (_e478 * light_1);
        metal::float3 _e483 = window_sky_f(p_42, dir_2, exposure_3, g, noise_tex, repeat_samp, twilight_map);
        float _e485 = noise_f(metal::floor(cells_1), noise_tex, repeat_samp);
        float room = metal::mix(_e485, 0.5f, fade_1);
        float _e496 = noise_f(metal::floor(cells_1 * metal::mkfloat2(0.25f, 0.5f)) + metal::mkfloat2(k_6, 12.0f), noise_tex, repeat_samp);
        float _e502 = noise_f(metal::mkfloat2(metal::floor(cells_1.y), k_6 * 7.14f), noise_tex, repeat_samp);
        float lamps = metal::smoothstep(0.589f, 0.78f, ((0.68f * room) + (0.23f * _e496)) + (0.21f * _e502));
        float _e517 = g.sun.w;
        float lit_5 = (1.0f - _e517) * metal::mix(lamps, 0.166f, fade_1);
        metal::float3 shade_3 = metal::mix(metal::mkfloat3(1.0f, 0.436f, 0.153f), metal::mkfloat3(0.7f, 0.844f, 1.0f), metal::smoothstep(0.39f, 0.87f, _e496 + (0.11f * _e502)));
        float horizonFade = metal::smoothstep(17.0f, 102.0f, p_42.y);
        metal::float4 _e544 = g.origin;
        metal::float4 _e549 = g.eye;
        metal::float3 view = metal::normalize((p_42 - _e544.xyz) - _e549.xyz);
        float _e555 = sat_f(metal::abs(metal::dot(n_12, view)));
        float grazing = metal::pow(1.0f - _e555, 3.0f);
        metal::float3 coating = metal::mix(metal::mkfloat3(0.025f, 0.082f, 0.113f), metal::mkfloat3(0.052f, 0.068f, 0.072f), 0.26f + (0.46f * _e502));
        metal::float3 _e573 = c_19;
        glass = (((coating + (_e573 * 0.083f)) * (0.48f + (0.77f * exposure_3))) + (_e483 * (((0.101f + (0.113f * room)) + (0.24f * grazing)) + (0.058f * horizonFade)))) + ((shade_3 * lit_5) * 1.41f);
        if ((a_8.w - k_6) > 0.3125f) {
            metal::float3 _e603 = c_19;
            glass = (((coating + (_e603 * 0.083f)) * (0.52f + (0.53f * exposure_3))) + (_e483 * 0.072f)) + ((shade_3 * lit_5) * 1.41f);
        } else {
            float _e622 = g.optics.x;
            if (((_e622 > 0.5f) && (mask_1 > 0.025f)) && (k_6 != 3.0f)) {
                metal::float3 _e632 = x2_glass_f(p_42, n_12, coating, light_1, fp_6, false, _e483, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
                metal::float3 _e633 = glass;
                glass = metal::mix(_e633, _e632, ((k_6 == 1.0f) || (k_6 == 5.0f)) ? 0.69f : 0.42f) + ((shade_3 * lit_5) * 0.54f);
            }
        }
        float _e649 = w.y;
        float _e654 = curb_line_f(panes.y - _e649, 0.025f, fp_6 / pitch_2.y);
        float _e659 = curb_line_f(panes.x, 0.012f, fp_6 / pitch_2.x);
        metal::float3 frame = (k_6 == 4.0f) ? metal::mkfloat3(0.424f, 0.399f, 0.342f) : metal::mkfloat3(0.203f, 0.217f, 0.231f);
        metal::float4 _e673 = g.origin;
        metal::float4 _e678 = g.eye;
        float d_11 = metal::length((p_42 - _e673.xyz) - _e678.xyz);
        metal::float3 _e682 = c_19;
        metal::float3 _e686 = land_radiance_f(_e682, p_42, n_12, d_11, light_1, 3.5f, metal::mkfloat3(0.0f), g, height_tex);
        metal::float3 _e690 = land_radiance_f(frame, p_42, n_12, d_11, light_1, 3.5f, metal::mkfloat3(0.0f), g, height_tex);
        metal::float3 _e691 = glass;
        metal::float3 surface_1 = metal::mix(_e686, _e691, mask_1 * (1.0f - (0.26f * _e659))) * (1.0f - (0.22f * _e654));
        metal::float3 frontage = metal::mix(surface_1, _e690, _e379 * ((k_6 == 3.0f) ? 0.19f : 0.44f)) * (1.0f - (0.27f * _e366));
        float _e727 = noise_f(metal::floor(cells_1) + metal::mkfloat2(0.91f), noise_tex, repeat_samp);
        float lobby = (((1.0f - metal::smoothstep(25.0f, 38.0f, p_42.y)) * mask_1) * near_2) * _e727;
        float _e746 = g.sun.w;
        return (frontage * (0.88f + (0.12f * metal::smoothstep(23.0f, 85.0f, p_42.y)))) + ((metal::mkfloat3(0.355f, 0.195f, 0.068f) * lobby) * (1.0f - _e746));
    } else {
        if (((((k_6 == 6.0f) || (k_6 == 12.0f)) || (k_6 == 11.0f)) || (k_6 == 7.0f)) || (k_6 == 19.0f)) {
            float _e768 = noise_f(p_42.xz * 0.43f, noise_tex, repeat_samp);
            metal::float2 scale = (k_6 == 12.0f) ? metal::mkfloat2(2.82f, 3.21f) : metal::mkfloat2(0.72f, 1.35f);
            metal::float2 gap_3 = metal::abs(metal::fract(p_42.xz * scale) - metal::mkfloat2(0.5f));
            float _e795 = curb_line_f(metal::min(gap_3.x, gap_3.y), 0.038f, fp_6);
            metal::float3 _e798 = c_19;
            c_19 = _e798 * ((0.86f + (0.19f * _e768)) - ((0.25f * near_2) * _e795));
            if ((k_6 == 6.0f) && (n_12.y > 0.85f)) {
                metal::float2 panels = metal::abs(metal::fract((p_42.xz + metal::mkfloat2(p_42.y, 0.0f)) / metal::mkfloat2(3.77f, 7.55f)) - metal::mkfloat2(0.5f));
                float _e826 = curb_line_f(metal::min(panels.x, panels.y), 0.052f, fp_6 * 0.23f);
                float _e840 = noise_f(metal::floor((p_42.xz + metal::mkfloat2(p_42.y, 0.0f)) / metal::mkfloat2(3.77f, 7.55f)) + metal::mkfloat2(0.13f), noise_tex, repeat_samp);
                float _e846 = noise_f(p_42.xz * 0.23f, noise_tex, repeat_samp);
                float _e852 = noise_f(p_42.xz * 0.064f, noise_tex, repeat_samp);
                float stain = metal::smoothstep(0.54f, 0.86f, (_e846 * 0.54f) + (_e852 * 0.46f));
                float _e860 = noise_f(p_42.xz * 0.069f, noise_tex, repeat_samp);
                metal::float3 _e879 = c_19;
                c_19 = _e879 * (((((0.67f + (0.26f * _e860)) + (0.17f * _e768)) - (0.29f * _e826)) + (0.28f * (_e840 - 0.5f))) - (0.27f * stain));
                metal::float3 _e881 = c_19;
                metal::float3 _e882 = c_19;
                float _e895 = noise_f(metal::mkfloat2(metal::floor(p_42.y * 0.51f), 0.2f), noise_tex, repeat_samp);
                c_19 = metal::mix(_e881, _e882.zyx * metal::mkfloat3(1.26f, 1.09f, 0.81f), 0.53f * _e895);
            }
            if (k_6 == 19.0f) {
                metal::float2 uv_19 = metal::abs(metal::fract(p_42.xz / metal::mkfloat2(2.96f, 12.8f)) - metal::mkfloat2(0.5f));
                float _e917 = curb_line_f(uv_19.x, 0.028f, fp_6 / 3.0f);
                metal::float3 _e924 = c_19;
                c_19 = _e924 + ((metal::mkfloat3(0.63f) * _e917) * metal::smoothstep(0.15f, 0.21f, uv_19.y));
            }
            if (k_6 == 11.0f) {
                metal::float3 _e932 = c_19;
                c_19 = _e932 + metal::mkfloat3(0.021f, 0.052f, 0.085f);
            }
        } else {
            if (k_6 == 23.0f) {
                metal::float3 _e936 = c_19;
                float _e952 = curb_line_f(metal::fract((p_42.x + p_42.z) * 0.54f) - 0.5f, 0.063f, fp_6 * 0.54f);
                c_19 = metal::mix(_e936, metal::mkfloat3(0.039f, 0.091f, 0.137f), 0.61f * (1.0f - _e952));
            } else {
                if (((k_6 == 13.0f) || (k_6 == 20.0f)) || (k_6 == 21.0f)) {
                    metal::float3 _e966 = c_19;
                    float _e977 = g.sun.w;
                    c_19 = ((k_6 != 13.0f) ? metal::mkfloat3(1.0f, 0.22f, 0.07f) : _e966) * (1.0f + (2.7f * (1.0f - _e977)));
                } else {
                    if (((k_6 == 14.0f) || (k_6 == 18.0f)) || (k_6 == 22.0f)) {
                        if ((k_6 == 14.0f) && (n_12.y > 0.8f)) {
                            metal::float2 louver = metal::abs(metal::fract(p_42.xz * 0.237f) - metal::mkfloat2(0.5f));
                            float _e1010 = noise_f(p_42.xz * 0.128f, noise_tex, repeat_samp);
                            float _e1021 = curb_line_f(metal::length(louver) - 0.24f, 0.097f, fp_6 * 0.237f);
                            metal::float3 _e1025 = c_19;
                            c_19 = _e1025 * ((0.76f + (0.21f * _e1010)) - (0.43f * _e1021));
                        } else {
                            float _e1038 = curb_line_f(metal::fract(p_42.y * 2.7f) - 0.5f, 0.11f, fp_6 * 2.7f);
                            metal::float3 _e1042 = c_19;
                            c_19 = _e1042 * (1.0f - ((0.19f * near_2) * _e1038));
                        }
                    } else {
                        if (((k_6 == 30.0f) || (k_6 == 9.0f)) || (k_6 == 16.0f)) {
                            float _e1060 = noise_f((p_42.xz * 0.44f) + metal::mkfloat2(p_42.y * 0.24f), noise_tex, repeat_samp);
                            float _e1069 = noise_f((p_42.xz * 0.96f) - metal::mkfloat2(p_42.y * 0.31f), noise_tex, repeat_samp);
                            float _e1073 = noise_f(p_42.xz * 0.061f, noise_tex, repeat_samp);
                            metal::float3 _e1082 = c_19;
                            c_19 = _e1082 * ((0.53f + (0.63f * _e1060)) + ((0.28f * _e1069) * near_2));
                            if (k_6 == 30.0f) {
                                metal::float3 _e1095 = c_19;
                                c_19 = _e1095 * metal::mix(metal::mkfloat3(0.61f, 0.72f, 0.79f), metal::mkfloat3(1.25f, 1.0f, 0.72f), _e1073);
                                float _e1100 = sat_f(n_12.y + 0.18f);
                                metal::float3 _e1105 = c_19;
                                c_19 = _e1105 * (0.64f + (0.36f * _e1100));
                            }
                        } else {
                            if (k_6 == 29.0f) {
                                metal::float3 _e1109 = c_19;
                                c_19 = metal::mix(_e1109, metal::mkfloat3(0.015f, 0.046f, 0.069f), metal::smoothstep(0.06f, 0.49f, metal::abs(n_12.y)) * (1.0f - metal::smoothstep(0.74f, 0.99f, metal::abs(n_12.y))));
                            } else {
                                float _e1137 = curb_line_f(metal::fract(p_42.y * 0.193f) - 0.5f, 0.036f, fp_6 * 0.193f);
                                float _e1141 = noise_f(p_42.xz * 0.23f, noise_tex, repeat_samp);
                                metal::float3 _e1154 = c_19;
                                c_19 = _e1154 * ((0.85f + (0.16f * _e1141)) - ((0.21f * _e1137) * (1.0f - metal::abs(n_12.y))));
                            }
                        }
                    }
                }
            }
        }
    }
    metal::float3 _e1156 = c_19;
    return _e1156;
}

metal::float3 wall_finish_f(
    float k_2,
    metal::float3 colour,
    metal::float3 p_43,
    metal::float3 n_13,
    float fp_7,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 span_1 = metal::mkfloat2(1.44f, 0.68f);
    float horizontal = (metal::abs(n_13.x) > metal::abs(n_13.z)) ? p_43.z : p_43.x;
    metal::float2 q_18 = (metal::abs(n_13.y) > 0.71f) ? p_43.xz : metal::mkfloat2(horizontal, p_43.y);
    if ((k_2 == 43.0f) || (k_2 == 44.0f)) {
        metal::float2 wood = (k_2 == 44.0f) ? q_18.yx : q_18;
        float spacing_1 = (k_2 == 44.0f) ? 0.208f : 0.169f;
        float row = wood.x / spacing_1;
        float offset_3 = metal::abs(metal::fract(row) - 0.5f);
        float fade_2 = 1.0f - metal::smoothstep(0.17f, 0.87f, fp_7 / spacing_1);
        float gap_4 = metal::smoothstep(0.405f, 0.495f, offset_3);
        float bevel = 1.0f - metal::smoothstep(0.013f, 0.061f, metal::abs(offset_3 - 0.376f));
        float _e62 = noise_f(wood * metal::mkfloat2(45.0f, 1.73f), noise_tex, repeat_samp);
        float fibre = _e62 - 0.5f;
        float _e72 = noise_f(metal::mkfloat2(metal::floor(row) * 7.1f, wood.y * 0.2f), noise_tex, repeat_samp);
        float board = _e72 - 0.5f;
        float _e79 = noise_f(wood * metal::mkfloat2(0.94f, 0.27f), noise_tex, repeat_samp);
        float wear = _e79 - 0.5f;
        return colour * ((1.0f + (0.094f * wear)) + (fade_2 * ((((0.15f * board) - (0.36f * gap_4)) + (0.124f * bevel)) + (0.13f * fibre))));
    }
    if (k_2 == 45.0f) {
        float lateral_1 = (metal::abs(n_13.y) > 0.999f) ? ((metal::abs(n_13.x) > 0.001f) ? p_43.z : p_43.x) : horizontal;
        float rib = metal::abs(metal::fract(lateral_1 / 0.515f) - 0.5f);
        float fold = 1.0f - metal::smoothstep(0.01f, 0.054f, rib);
        float gleam = 1.0f - metal::smoothstep(0.01f, 0.044f, metal::abs(rib - 0.057f));
        float _e136 = noise_f(p_43.xz * 0.13f, noise_tex, repeat_samp);
        float _e143 = noise_f(metal::mkfloat2(metal::floor(p_43.y * 0.27f), 0.32f), noise_tex, repeat_samp);
        metal::float3 patina = metal::mix(colour, metal::mkfloat3(0.135f, 0.147f, 0.143f), 0.24f + (0.38f * _e143));
        float _e160 = noise_f(p_43.xz * 0.4f, noise_tex, repeat_samp);
        return patina * (((0.79f + (0.21f * _e136)) + (0.14f * _e160)) + (((0.28f * gleam) - (0.52f * fold)) * (1.0f - metal::smoothstep(0.04f, 0.275f, fp_7))));
    }
    if (k_2 == 42.0f) {
        float fins = metal::cos(q_18.y * 29.4f) * (1.0f - metal::smoothstep(0.04f, 0.21f, fp_7));
        return colour * (0.78f + (0.46f * fins));
    }
    if (k_2 == 39.0f) {
        span_1 = metal::mkfloat2(2.7f, 1.65f);
    }
    if (k_2 == 40.0f) {
        span_1 = metal::mkfloat2(0.356f, 0.132f);
    }
    if (k_2 == 41.0f) {
        span_1 = metal::mkfloat2(0.84f, 1.21f);
    }
    float _e215 = span_1.y;
    float y_5 = q_18.y / _e215;
    float stagger = ((k_2 == 38.0f) || (k_2 == 40.0f)) ? ((0.5f * metal::fract(metal::floor(y_5) * 0.5f)) * 2.0f) : 0.0f;
    float _e234 = span_1.x;
    metal::float2 cell_3 = metal::mkfloat2((q_18.x / _e234) + stagger, y_5);
    metal::float2 local_4 = metal::abs(metal::fract(cell_3) - metal::mkfloat2(0.5f));
    float _e247 = span_1.x;
    float _e253 = span_1.y;
    float seam_1 = metal::min((0.5f - local_4.x) * _e247, (0.5f - local_4.y) * _e253);
    float _e259 = span_1.y;
    float clarity = 1.0f - metal::smoothstep(0.23f, 0.98f, fp_7 / _e259);
    float _e269 = curb_line_f(seam_1, (k_2 == 40.0f) ? 0.008f : 0.019f, fp_7);
    float joint_2 = _e269 * clarity;
    float _e275 = noise_f(metal::floor(cell_3) + metal::mkfloat2(0.23f), noise_tex, repeat_samp);
    float lime = (k_2 == 40.0f) ? 0.44f : -0.39f;
    float _e287 = noise_f(metal::mkfloat2(horizontal * 1.31f, q_18.y * 0.078f), noise_tex, repeat_samp);
    float _e290 = noise_f(q_18 * 11.0f, noise_tex, repeat_samp);
    float variation_2 = (1.0f + (((0.31f * (_e275 - 0.5f)) + (0.084f * (_e290 - 0.5f))) * clarity)) + (0.12f * (_e287 - 0.5f));
    return colour * (variation_2 + (lime * joint_2));
}

metal::float4 kovik_pane_f(
    float k_3
) {
    metal::float2 pitch = metal::mkfloat2(2.39f, 3.36f);
    metal::float2 halfPane = metal::mkfloat2(0.285f, 0.295f);
    if (k_3 == 54.0f) {
        pitch = metal::mkfloat2(2.08f, 3.32f);
        halfPane = metal::mkfloat2(0.282f, 0.325f);
    }
    if (k_3 == 55.0f) {
        pitch = metal::mkfloat2(2.66f, 3.32f);
        halfPane = metal::mkfloat2(0.226f, 0.283f);
    }
    if (k_3 == 57.0f) {
        pitch.x = 3.64f;
        halfPane = metal::mkfloat2(0.385f, 0.31f);
    }
    if (k_3 == 58.0f) {
        pitch = metal::mkfloat2(3.24f, 4.48f);
        halfPane = metal::mkfloat2(0.377f, 0.35f);
    }
    if (k_3 == 59.0f) {
        pitch = metal::mkfloat2(1.62f, 4.06f);
        halfPane = metal::mkfloat2(0.455f, 0.363f);
    }
    metal::float2 _e48 = pitch;
    metal::float2 _e49 = halfPane;
    return metal::mkfloat4(_e48, _e49);
}

metal::float3 kovik_surface_f(
    float k_5,
    metal::float3 albedo_2,
    metal::float3 p_45,
    metal::float3 n_15,
    float d_3,
    float fp_9,
    float sun_3,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float2 tangent_1 = metal::normalize(metal::mkfloat2(n_15.z, -(n_15.x)) + metal::mkfloat2(0.00001f));
    float u_9 = metal::dot(p_45.xz, tangent_1);
    if (k_5 == 60.0f) {
        float rib_1 = metal::abs(metal::fract(u_9 * 2.9f) - 0.5f);
        float seam_2 = metal::abs(metal::fract(p_45.y * 4.6f) - 0.5f);
        float detail_1 = 1.0f - metal::smoothstep(0.07f, 0.38f, fp_9);
        float _e45 = noise_f(metal::floor(metal::mkfloat2(u_9 * 2.9f, p_45.y * 4.6f)), noise_tex, repeat_samp);
        float tile_3 = metal::mix(1.0f, ((0.88f + (0.23f * _e45)) - (0.16f * (1.0f - metal::smoothstep(0.02f, 0.13f, seam_2)))) + (0.1f * metal::smoothstep(0.3f, 0.5f, rib_1)), detail_1);
        metal::float3 _e67 = land_radiance_f(albedo_2 * tile_3, p_45, n_15, d_3, sun_3, 3.5f, albedo_2, g, height_tex);
        return _e67;
    }
    if (k_5 == 59.0f) {
        metal::float2 uv_21 = metal::mkfloat2(u_9 / 1.62f, (p_45.y - 42.69f) / 4.06f);
        metal::float2 cell_4 = metal::abs(metal::fract(uv_21) - metal::mkfloat2(0.5f));
        float _e89 = curb_line_f(0.5f - cell_4.x, 0.029f, fp_9 * 0.58f);
        float apron_1 = metal::smoothstep(0.36f - metal::min(0.15f, fp_9 * 0.21f), 0.41f + metal::min(0.15f, fp_9 * 0.21f), cell_4.y);
        metal::float3 _e105 = facade_glass_f(p_45, n_15, albedo_2, sun_3, fp_9, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        float _e109 = noise_f(metal::floor(uv_21) * 0.47f, noise_tex, repeat_samp);
        metal::float3 glass_3 = _e105 * (0.93f + (0.15f * _e109));
        float band_3 = metal::mix(metal::max(_e89, apron_1), 0.25f, metal::smoothstep(0.32f, 2.1f, fp_9));
        return metal::mix(glass_3, (glass_3 * 0.46f) + (albedo_2 * 0.12f), band_3);
    }
    metal::float4 _e127 = kovik_pane_f(k_5);
    metal::float2 pitch_3 = _e127.xy;
    metal::float2 halfPane_1 = _e127.zw;
    metal::float2 uv_22 = metal::mkfloat2(u_9, p_45.y - 22.25f) / pitch_3;
    metal::float2 f_8 = metal::abs(metal::fract(uv_22) - metal::mkfloat2(0.5f));
    metal::float2 aa_3 = metal::clamp(metal::mkfloat2(0.47f * fp_9) / pitch_3, metal::mkfloat2(0.002f), metal::mkfloat2(0.39f));
    metal::float2 cover_2 = metal::mkfloat2(1.0f) - metal::smoothstep(halfPane_1 - aa_3, halfPane_1 + aa_3, f_8);
    metal::float2 surround = metal::mkfloat2(1.0f) - metal::smoothstep((halfPane_1 + metal::mkfloat2(0.038f)) - aa_3, (halfPane_1 + metal::mkfloat2(0.038f)) + aa_3, f_8);
    float avg = (4.0f * halfPane_1.x) * halfPane_1.y;
    float blur_1 = metal::smoothstep(0.49f, 2.44f, fp_9);
    float mask_3 = metal::mix(cover_2.x * cover_2.y, avg, blur_1);
    float casing = metal::mix(surround.x * surround.y, avg + 0.074f, blur_1);
    metal::float3 frames = (k_5 >= 57.0f) ? metal::mkfloat3(0.075f, 0.084f, 0.085f) : metal::mkfloat3(0.64f, 0.605f, 0.518f);
    metal::float2 bars = metal::mkfloat2(1.0f) - metal::smoothstep(metal::mkfloat2(0.009f) - aa_3, metal::mkfloat2(0.017f) + aa_3, f_8);
    float wood_1 = metal::max(bars.x, bars.y) * (1.0f - metal::smoothstep(0.07f, 0.48f, fp_9));
    float lintel = 1.0f - metal::smoothstep(0.01f, 0.043f + metal::min(0.2f, fp_9 * 0.25f), metal::abs(metal::fract(uv_22.y) - 0.168f));
    float _e234 = noise_f(metal::mkfloat2(u_9, p_45.y) * 0.28f, noise_tex, repeat_samp);
    metal::float3 finish_2 = (albedo_2 * (0.92f + (0.16f * _e234))) * (1.0f - ((0.24f * lintel) * (1.0f - blur_1)));
    metal::float3 _e250 = land_radiance_f(metal::mix(finish_2, frames, casing), p_45, n_15, d_3, sun_3, 3.5f, albedo_2, g, height_tex);
    float _e257 = noise_f(metal::floor(uv_22) + metal::floor(p_45.xz * 0.021f), noise_tex, repeat_samp);
    float cell_5 = metal::mix(_e257, 0.5f, blur_1);
    metal::float4 _e262 = g.sun;
    float _e265 = sat_f(metal::dot(n_15, _e262.xyz));
    bool _e268 = no_direct_sun_f(g);
    float facing = _e268 ? 0.0f : (_e265 * sun_3);
    metal::float3 aperture = (metal::mkfloat3(0.02f, 0.044f, 0.066f) * (0.56f + cell_5)) * (1.0f + (facing * 0.35f));
    metal::float3 sash = frames * (0.135f + (0.68f * facing));
    return metal::mix(_e250, metal::mix(aperture, sash, wood_1), mask_3);
}

float gear_contact_f(
    metal::float3 local_3,
    const Globals& g
) {
    float tire = 0.0f;
    uint i_14 = 0u;
    float _e4 = g.canopy_origin.z;
    float _e10 = g.flap.w;
    float _e17 = g.controls.w;
    float _e24 = g.power.w;
    if ((((((_e4 > 0.5f) || (_e10 > 0.5f)) || (_e17 < 0.9f)) || (_e24 >= 9.0f)) || (local_3.y >= 0.0f)) || (metal::dot(local_3, local_3) > 196.0f)) {
        return 1.0f;
    }
    metal::float4 _e40 = g.body[0];
    metal::float4 _e45 = g.body[1];
    metal::float4 _e50 = g.body[2];
    metal::float3 body_1 = metal::transpose(metal::mkfloat3x3(_e40.xyz, _e45.xyz, _e50.xyz)) * local_3;
    metal::float2 d_13 = body_1.xz / metal::mkfloat2(2.65f, 7.5f);
    float _e61 = sat_f(metal::dot(d_13, d_13));
    float _e64 = sq_f(1.0f - _e61);
    float belly = (0.24f * _e64) * (1.0f - metal::smoothstep(1.8f, 5.8f, -(body_1.y)));
    bool loop_init_9 = true;
    while(true) {
        if (!loop_init_9) {
            uint _e150 = i_14;
            i_14 = _e150 + 1u;
        }
        loop_init_9 = false;
        uint _e79 = i_14;
        if (_e79 < 3u) {
        } else {
            break;
        }
        {
            uint _e82 = i_14;
            bool nose_2 = _e82 == 0u;
            uint _e87 = i_14;
            uint _e98 = i_14;
            float _e100 = g.gear[_e98];
            metal::float3 hub = metal::mkfloat3(nose_2 ? 0.0f : ((_e87 == 1u) ? -2.17f : 2.17f), (nose_2 ? -1.8f : -1.6f) + _e100, nose_2 ? -5.13f : 1.02f);
            metal::float4x4 _e108 = g.body;
            metal::float3 dz_3 = local_3 - (_e108 * metal::mkfloat4(hub, 0.0f)).xyz;
            float gap_6 = -(dz_3.y) - (nose_2 ? 0.3f : 0.4f);
            metal::float2 offset_5 = body_1.xz - hub.xz;
            float falloff_2 = (1.0f - metal::smoothstep(0.015f, 0.46f, gap_6)) * (1.0f - metal::smoothstep(-0.12f, 0.0f, dz_3.y));
            metal::float2 q_22 = offset_5 / metal::mkfloat2(0.56f, 0.76f);
            float _e139 = tire;
            float _e141 = sat_f(metal::dot(q_22, q_22));
            float _e144 = sq_f(1.0f - _e141);
            tire = metal::max(_e139, (0.68f * _e144) * falloff_2);
        }
        LOOP_IS_BOUNDED
    }
    float _e157 = g.controls.w;
    float _e161 = tire;
    return 1.0f - (metal::smoothstep(0.9f, 0.995f, _e157) * (belly + ((1.0f - belly) * _e161)));
}

inline F1Surface f1_forward_f(
    Surface s_22,
    metal::float3 p_72, metal::float3 n_27, float dist_16, float footprint_1,
    float light_5, float vis_3, metal::float3 c_23,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 finish = {};
    if ((s_22.paint.w >= 47.0f) && (s_22.paint.w <= 53.0f)) {
        if (s_22.paint.w == 51.0f) {
            float d_17 = metal::length(p_72.xz - metal::mkfloat2(2462.0f, -3302.0f));
            float _e2222 = g.eye.w;
            float _e2229 = noise_f(p_72.xz * 0.77f, noise_tex, repeat_samp);
            float ripple_2 = metal::sin(((d_17 * 3.1f) - (_e2222 * 3.8f)) + (_e2229 * 5.0f));
            metal::float3 _e2234 = c_23;
            return F1Surface { metal::mkfloat4((_e2234 * (0.86f + (0.18f * ripple_2))) + (metal::mkfloat3(0.11f) * metal::pow(metal::max(0.0f, ripple_2), 9.0f)), 0.0f), true };
        }
        if (s_22.paint.w == 52.0f) {
            float _e2260 = g.eye.w;
            float _e2267 = noise3__f((p_72 * 0.93f) - metal::mkfloat3(0.0f, 4.1f * _e2260, 0.0f), noise_tex, repeat_samp);
            metal::float3 _e2268 = c_23;
            return F1Surface { metal::mkfloat4(_e2268 * (0.55f + (1.1f * _e2267)), 0.0f), true };
        }
        if ((s_22.paint.w == 47.0f) || (s_22.paint.w == 53.0f)) {
            metal::float3 _e2286 = c_23;
            float _e2294 = g.sun.w;
            return F1Surface { metal::mkfloat4(_e2286 * metal::mix(4.2f, 0.79f, metal::smoothstep(0.24f, 0.79f, _e2294)), 0.0f), true };
        }
        if (s_22.paint.w == 49.0f) {
            metal::float4 _e2308 = g.eye;
            metal::float3 _e2312 = n_27;
            metal::float3 ray_12 = metal::reflect(metal::normalize(s_22.p - _e2308.xyz), _e2312);
            metal::float3 _e2314 = sky_from_f(p_72, ray_12, g, noise_tex, repeat_samp, twilight_map);
            metal::float3 soft = (_e2314 * 0.092f) + metal::mkfloat3(0.008f, 0.012f, 0.018f);
            metal::float3 _e2322 = c_23;
            float _e2324 = n_27.y;
            float _e2325 = sat_f(_e2324);
            return F1Surface { metal::mkfloat4(soft + (_e2322 * (0.34f + (0.12f * _e2325))), 0.0f), true };
        }
    }
    float material_1 = metal::rint(s_22.paint.w);
    if (material_1 >= 32.0f) {
        if (((s_22.paint.w == 33.0f) || (s_22.paint.w == 34.0f)) || (s_22.paint.w == 35.0f)) {
            bool metal_ = s_22.paint.w == 33.0f;
            metal::float4 _e2427 = g.eye;
            metal::float3 view_1 = metal::normalize(s_22.p - _e2427.xyz);
            metal::float3 _e2431 = n_27;
            metal::float3 ray_13 = metal::reflect(view_1, _e2431);
            metal::float3 _e2433 = n_27;
            float _e2436 = sat_f(metal::abs(metal::dot(view_1, _e2433)));
            metal::float4 _e2439 = g.sun;
            float _e2442 = sat_f(metal::dot(ray_13, _e2439.xyz));
            metal::float3 _e2445 = n_27;
            metal::float4 _e2448 = g.sun;
            float _e2451 = sat_f(metal::dot(_e2445, _e2448.xyz));
            float glint_1 = metal::pow(_e2442, 68.0f) * _e2451;
            float rim_6 = 0.046f + (0.34f * metal::pow(1.0f - _e2436, 4.0f));
            metal::float3 _e2461 = c_23;
            metal::float3 _e2462 = n_27;
            float _e2463 = vis_3;
            metal::float3 _e2466 = c_23;
            metal::float3 _e2467 = land_radiance_f(_e2461, p_72, _e2462, dist_16, light_5 * _e2463, s_22.part, _e2466, g, height_tex);
            finish = _e2467;
            if (metal_) {
                float _e2480 = sat_f(ray_13.y + 0.28f);
                float _e2486 = g.sun.w;
                metal::float3 _e2488 = finish;
                finish = _e2488 + ((metal::mix(metal::mkfloat3(0.076f, 0.066f, 0.054f), metal::mkfloat3(0.38f, 0.46f, 0.52f), _e2480) * rim_6) * _e2486);
                metal::float3 _e2490 = sunColor_f(g);
                float _e2493 = vis_3;
                metal::float3 _e2497 = finish;
                finish = _e2497 + ((((_e2490 * glint_1) * light_5) * _e2493) * 0.44f);
            } else {
                if (s_22.paint.w == 35.0f) {
                    float _e2511 = noise_f((p_72.xz * 2.4f) + metal::mkfloat2(p_72.y * 1.8f), noise_tex, repeat_samp);
                    metal::float3 _e2516 = finish;
                    finish = _e2516 * (0.71f + (0.48f * _e2511));
                } else {
                    metal::float3 _e2519 = finish;
                    finish = _e2519 * 0.78f;
                }
            }
            metal::float3 _e2521 = finish;
            return F1Surface { metal::mkfloat4(_e2521, 0.0f), true };
        }
        if (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f)) {
            metal::float3 _e2387 = c_23;
            metal::float3 _e2388 = n_27;
            metal::float3 _e2389 = wall_finish_f((material_1 == 64.0f) ? 39.0f : s_22.paint.w, _e2387, p_72, _e2388, footprint_1, noise_tex, repeat_samp);
            metal::float3 _e2390 = n_27;
            float _e2391 = vis_3;
            metal::float3 _e2394 = c_23;
            metal::float3 _e2395 = land_radiance_f(_e2389, p_72, _e2390, dist_16, light_5 * _e2391, s_22.part, _e2394, g, height_tex);
            return F1Surface { metal::mkfloat4(_e2395 * (1.0f - (0.18f * s_22.occlusion.y)), 0.0f), true };
        }
        if ((material_1 >= 54.0f) && (material_1 <= 60.0f)) {
            metal::float3 _e2343 = c_23;
            metal::float3 _e2344 = n_27;
            float _e2345 = vis_3;
            metal::float3 _e2347 = kovik_surface_f(material_1, _e2343, p_72, _e2344, dist_16, footprint_1, light_5 * _e2345, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
            return F1Surface { metal::mkfloat4(_e2347, 0.0f), true };
        }
        if (((material_1 == 32.0f) || (material_1 == 37.0f)) || (material_1 == 63.0f)) {
            metal::float3 _e2359 = n_27;
            metal::float3 _e2360 = c_23;
            float _e2361 = vis_3;
            metal::float3 _e2365 = facade_glass_f(p_72, _e2359, _e2360, light_5 * _e2361, footprint_1, material_1 == 37.0f, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
            return F1Surface { metal::mkfloat4(_e2365, 0.0f), true };
        }
    }
    metal::float3 _e2526 = n_27;
    float _e2527 = vis_3;
    metal::float3 _e2529 = district_paving_f(s_22.paint, p_72, footprint_1, _e2526, light_5 * _e2527, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    c_23 = _e2529;
    if ((((s_22.paint.w >= 24.0f) && (s_22.paint.w <= 28.0f)) || (s_22.paint.w == 46.0f)) || (s_22.paint.w == 48.0f)) {
        metal::float3 _e2549 = street_contact_f(p_72, dist_16, blocks, _buffer_sizes);
        metal::float3 _e2551 = c_23;
        c_23 = _e2551 * _e2549.x;
    }
    float _e2559 = n_27.y;
    if ((((material_1 >= 1.0f) && (material_1 <= 5.0f)) && (metal::abs(_e2559) < 0.58f)) || (s_22.paint.w == 31.0f)) {
        metal::float3 _e2569 = c_23;
        return F1Surface { metal::mkfloat4(_e2569, 0.0f), true };
    }
    return F1Surface { metal::mkfloat4(c_23, 0.0f), false };
}

__attribute__((always_inline)) inline metal::float4 f1_landscape_f(
    Surface s_22,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::depth2d<float, metal::access::sample> shadow_tex,
    metal::sampler shadow_sampler,
    metal::texture2d<float, metal::access::sample> sky_volume,
    metal::depth2d<float, metal::access::sample> district_depth,
    const metal::float4* vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    const metal::float4* blocks,
    metal::depth2d<float, metal::access::sample> leafDepth,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 n_27 = {};
    float vis_3 = 0.0f;
    float jet_1 = 1.0f;
    metal::float3 c_23 = {};
    float foam_1 = {};
    metal::float3 froth_color = metal::mkfloat3(0.62f, 0.75f, 0.76f);
    metal::float3 surface = {};
    float exposed = 1.0f;
    metal::float3 reflectedSky = metal::mkfloat3(0.0f);
    float contact_1 = 1.0f;
    metal::float4 _e5 = g.eye;
    metal::float4 _e9 = g.origin;
    metal::float3 p_72 = (s_22.part == 3.5f) ? (s_22.local + (_e5.xyz + _e9.xyz)) : s_22.local;
    metal::float3 _e22 = district_normal_f(s_22.n, s_22.local, s_22.part == 3.5f, g);
    n_27 = _e22;
    metal::float4 _e27 = g.eye;
    float dist_16 = metal::length(s_22.p - _e27.xyz);
    metal::float3 _e44 = n_27;
    if ((((s_22.part == 3.5f) && (s_22.paint.w >= 53.9f)) && (s_22.paint.w < 60.1f)) && (metal::dot(_e44, s_22.local) > 0.0f)) {
        metal::float3 _e50 = n_27;
        n_27 = -(_e50);
    }
    metal::float3 _e54 = metal::fwidth(s_22.local);
    float footprint_1 = metal::max(0.01f, metal::length(_e54));
    bool base_5 = s_22.part < 0.5f;
    bool _e60 = at_night_f(g);
    metal::float4 _e70 = g.pavement.inner[0];
    metal::float2 runway_q = p_72.xz - _e70.xy;
    bool airport_2 = (metal::abs(runway_q.x + 150.0f) < 710.0f) && (metal::abs(runway_q.y) < 2210.0f);
    bool _e90 = no_direct_sun_f(g);
    float _e99 = n_27.y;
    float _e108 = g.flap.w;
    float _e115 = g.controls.w;
    float _e122 = g.power.w;
    bool landing_1 = (((airport_2 && (base_5 || ((s_22.part == 1.0f) && (_e99 > 0.9f)))) && (_e108 < 0.5f)) && (_e115 > 0.9f)) && (_e122 < 12.0f);
    if (!(_e90)) {
        float _e128 = flight_sun_f(s_22.p, g, shadow_tex, shadow_sampler);
        if (landing_1) {
            jet_1 = _e128;
        }
        float _e131 = crown_sun_f(p_72, dist_16, g, shadow_sampler, leafDepth);
        vis_3 = (landing_1 ? 1.0f : _e128) * _e131;
        if ((((((base_5 || (s_22.part == 1.0f)) || (s_22.part == 7.0f)) || (s_22.part == 86.0f)) || (s_22.part == 89.0f)) || (s_22.part == 90.0f)) || (s_22.part == 3.0f)) {
            float _e157 = detail_sun_f(p_72, dist_16, g, nativeScene);
            float _e158 = vis_3;
            vis_3 = _e158 * _e157;
        }
        float _e163 = g.optics.x;
        if (_e163 < 0.5f) {
            float _e167 = district_shadow_f(s_22.p, g, shadow_sampler, district_depth);
            float _e168 = vis_3;
            vis_3 = _e168 * _e167;
        } else {
            float _e173 = g.origin.w;
            if (_e173 < 0.5f) {
                float _e176 = town_sun_f(p_72, dist_16, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
                float _e177 = vis_3;
                vis_3 = _e177 * _e176;
            }
        }
        if (((s_22.part == 7.0f) || (s_22.part == 86.0f)) || (s_22.part == 89.0f)) {
            float _e196 = vis_3;
            vis_3 = _e196 * (1.0f - (0.97f * s_22.occlusion.x));
        }
        bool _e199 = architectural_surface_f(s_22.part);
        float _e200 = vis_3;
        metal::float3 _e204 = n_27;
        metal::float4 _e207 = g.sun;
        if ((_e199 && (_e200 > 0.04f)) && (metal::dot(_e204, _e207.xyz) > 0.0f)) {
            float _e213 = building_eclipse_f(p_72, g, repeat_samp, height_tex, nativeRelief, ridge_mask, blocks, _buffer_sizes);
            float _e218 = vis_3;
            vis_3 = _e218 * (1.0f - (0.97f * _e213));
        }
    }
    c_23 = s_22.paint.xyz;
    float _e226 = fbm_f(p_72.xz * 0.00073f, noise_tex, repeat_samp);
    float _e231 = sun_visibility_f(p_72, g, noise_tex, repeat_samp);
    float light_5 = _e90 ? 1.0f : ((0.9f + (0.1f * _e226)) * _e231);
    const F1Surface valueF1 = f1_forward_f(s_22, p_72, n_27, dist_16, footprint_1, light_5, vis_3, c_23, g, noise_tex, repeat_samp, height_tex, twilight_map, sky_volume, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, _buffer_sizes);
    c_23 = valueF1.color.xyz;
    if (landing_1) {
        float _e3030 = gear_contact_f(s_22.p, g);
        contact_1 = _e3030;
    }
    metal::float3 lit_9 = c_23;
    if (!(valueF1.complete)) {
        metal::float3 _e3031 = c_23;
        metal::float3 _e3032 = n_27;
        float _e3033 = vis_3;
        float _e3038 = jet_1;
        float _e3039 = contact_1;
        metal::float3 _e3040 = ground_radiance_f(_e3031, p_72, _e3032, dist_16, light_5 * _e3033, s_22.part, s_22.paint.xyz, _e3038, _e3039, g, height_tex);
        lit_9 = _e3040 * (1.0f - (0.18f * (base_5 ? 0.0f : s_22.occlusion.y)));
    }
    metal::float3 _e3051 = fog_f(lit_9, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e3052 = tonemap_f(_e3051);
    return _e3052;
}
