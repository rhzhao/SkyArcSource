metal::float3 packet_x(
    metal::float2 p_1,
    float t_1,
    metal::float4 amplitude,
    metal::float4 kx,
    metal::float4 kz,
    metal::float4 phase
) {
    metal::float4 theta = (((kx * p_1.x) + (kz * p_1.y)) - (metal::sqrt(9.81f * metal::sqrt((kx * kx) + (kz * kz))) * t_1)) + phase;
    metal::float4 s_23 = metal::sin(theta);
    metal::float4 d_5 = (amplitude * metal::cos(theta)) * (metal::mkfloat4(1.0f) + (0.44f * s_23));
    return metal::mkfloat3(metal::dot(amplitude, s_23 + (0.22f * ((s_23 * s_23) - metal::mkfloat4(0.5f)))), metal::dot(d_5, kx), metal::dot(d_5, kz));
}

metal::float3 swell_x(
    metal::float2 xz,
    float t_2
) {
    float u_3 = metal::dot(xz, metal::mkfloat2(0.009f, -0.018f)) + (0.114f * t_2);
    float v_21 = metal::dot(xz, metal::mkfloat2(0.029f, 0.013f)) - (0.193f * t_2);
    metal::float2 p_67 = xz + metal::mkfloat2((7.2f * metal::sin(u_3)) + (2.3f * metal::cos(v_21)), (4.8f * metal::sin(v_21)) - (5.3f * metal::cos(u_3)));
    metal::float3 _e52 = packet_x(p_67, t_2, metal::mkfloat4(0.382f, 0.222f, 0.153f, 0.091f), metal::mkfloat4(0.07f, 0.098f, 0.137f, 0.178f), metal::mkfloat4(0.032f, 0.027f, -0.024f, 0.115f), metal::mkfloat4(0.0f, 1.36f, 3.41f, 5.235f));
    metal::float3 _e73 = packet_x(p_67, t_2, metal::mkfloat4(0.041f, 0.037f, 0.026f, 0.018f), metal::mkfloat4(-0.066f, 0.24f, 0.169f, 0.045f), metal::mkfloat4(0.132f, 0.042f, -0.133f, 0.203f), metal::mkfloat4(4.68f, 1.1f, 2.65f, 3.92f));
    metal::float3 h = _e52 + _e73;
    float a_9 = ((7.2f * h.y) * metal::cos(u_3)) + ((5.3f * h.z) * metal::sin(u_3));
    float b_2 = ((4.8f * h.z) * metal::cos(v_21)) - ((2.3f * h.y) * metal::sin(v_21));
    return metal::mkfloat3(h.x, (h.y + (0.009f * a_9)) + (0.029f * b_2), (h.z - (0.018f * a_9)) + (0.013f * b_2)) * 2.2432432f;
}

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

float moon_strength_x(
    const Globals& g
) {
    float _e3 = g.climate.x;
    float _e6 = sat_x(_e3 * 0.76f);
    return 1.0f - (0.84f * _e6);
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

metal::float3 lamp_irradiance_x(
    metal::float3 p_27,
    metal::float3 n_6,
    bool wall,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    float pool = 0.0f;
    uint j = 0u;
    if ((!(wall) && (p_27.y > 100.0f)) || metal::any(metal::abs(p_27.xz) >= metal::mkfloat2(24576.0f))) {
        return metal::mkfloat3(0.0f);
    }
    metal::uint2 tile_1 = metal::cv<metal::uint2>((p_27.xz + metal::mkfloat2(24576.0f)) / metal::mkfloat2(64.0f));
    metal::float4 h_5 = blocks[tile_1.x + (768u * tile_1.y)];
    uint first = static_cast<uint>(h_5.x) + (3u * static_cast<uint>(h_5.y));
    uint count_3 = static_cast<uint>(metal::rint(metal::fract(h_5.y) * 256.0f));
    bool loop_init_5 = true;
    while(true) {
        if (!loop_init_5) {
            uint _e138 = j;
            j = _e138 + 1u;
        }
        loop_init_5 = false;
        uint _e50 = j;
        if (_e50 < count_3) {
        } else {
            break;
        }
        {
            uint _e53 = j;
            metal::float4 lamp_1 = blocks[first + _e53];
            metal::float3 delta_2 = lamp_1.xyz - p_27;
            if (wall) {
                float r2_ = metal::dot(delta_2.xz, delta_2.xz);
                if (r2_ >= 1156.0f) {
                    continue;
                }
                float _e71 = sat_x(metal::dot(n_6.xz, delta_2.xz) * metal::rsqrt(metal::max(0.01f, r2_)));
                float pole = lamp_1.y - lamp_1.w;
                float reach_7 = 4.0f * (pole + metal::min(12.0f, metal::sqrt(1156.0f - r2_)));
                float _e87 = sat_x((p_27.y - lamp_1.w) / reach_7);
                float fade = (1.0f - _e87) * (1.0f - metal::smoothstep(0.28f, 1.0f, _e87));
                float _e110 = pool;
                pool = _e110 + ((((_e71 * (1.0f - metal::smoothstep(225.0f, 1156.0f, r2_))) * fade) * 26.0f) / ((36.0f + r2_) + (pole * pole)));
                continue;
            }
            float d2_ = metal::dot(delta_2, delta_2);
            float _e118 = sat_x(metal::dot(n_6, delta_2) * metal::rsqrt(metal::max(0.01f, d2_)));
            float _e135 = pool;
            pool = _e135 + ((((_e118 * (1.0f - metal::smoothstep(225.0f, 1156.0f, d2_))) * metal::smoothstep(-12.0f, 1.0f, delta_2.y)) * 26.0f) / (36.0f + d2_));
        }
        LOOP_IS_BOUNDED
    }
    float _e140 = pool;
    return metal::min(_e140, 0.6f) * metal::mkfloat3(1.0f, 0.5f, 0.18f);
}

metal::float3 street_lux_x(
    metal::float3 p_28,
    metal::float3 n_7,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 _e3 = lamp_irradiance_x(p_28, n_7, false, blocks, _buffer_sizes);
    return _e3;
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

metal::float3 neighbourhood_x(
    metal::float3 c_18,
    metal::float3 p_38,
    float fp_3,
    metal::float3 n_10,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    if ((((p_38.x < 530.0f) || (p_38.x > 4100.0f)) || (p_38.z < -5440.0f)) || (p_38.z > 6770.0f)) {
        return c_18;
    }
    metal::float2 edge_4 = metal::abs((p_38.xz - metal::mkfloat2(2170.0f, -2410.0f)) / metal::mkfloat2(1560.0f, 2660.0f));
    float city = ((1.0f - metal::smoothstep(0.76f, 1.08f, metal::length(edge_4))) * metal::smoothstep(7.0f, 17.0f, p_38.y)) * (1.0f - metal::smoothstep(42.0f, 78.0f, p_38.y));
    float _e53 = noise_x(p_38.xz * 0.011f, noise_tex, repeat_samp);
    float _e56 = noise_x((p_38.xz * 0.053f) + metal::mkfloat2(_e53), noise_tex, repeat_samp);
    metal::float2 _e59 = rotate_x(p_38.xz, 0.73f);
    float _e64 = noise_x(_e59 * metal::mkfloat2(0.11f, 0.29f), noise_tex, repeat_samp);
    metal::float3 verge = metal::mix(metal::mkfloat3(0.032f, 0.071f, 0.026f), metal::mkfloat3(0.25f, 0.227f, 0.104f), metal::smoothstep(0.26f, 0.83f, (0.67f * _e56) + (0.33f * _e64)));
    metal::float2 park = (p_38.xz - metal::mkfloat2(2390.0f, -3220.0f)) / metal::mkfloat2(205.0f, 145.0f);
    float turfBlend = 1.0f - metal::smoothstep(0.99f, 1.19f, metal::length(park));
    metal::float3 ground = metal::mix(c_18, verge, city * 0.61f);
    if (turfBlend > 0.0f) {
        metal::float3 _e103 = park_turf_x(p_38.xz, noise_tex, repeat_samp);
        return metal::mix(ground, _e103, turfBlend);
    }
    return ground;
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
                metal::float3 _e632 = facade_glass_x(p_42, n_12, coating, light_1, fp_6, false, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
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

metal::float3 kovik_rooms_x(
    float k_4,
    metal::float3 p_44,
    metal::float3 n_14,
    float fp_8,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float4 _e4 = kovik_pane_x(k_4);
    float u_8 = metal::dot(p_44.xz, metal::normalize(metal::mkfloat2(n_14.z, -(n_14.x)) + metal::mkfloat2(0.00001f)));
    metal::float2 uv_20 = metal::mkfloat2(u_8, p_44.y - ((k_4 == 59.0f) ? 42.69f : 22.25f)) / _e4.xy;
    metal::float2 aa_2 = metal::clamp(metal::mkfloat2(0.47f * fp_8) / _e4.xy, metal::mkfloat2(0.008f), metal::mkfloat2(0.405f));
    metal::float2 f_7 = metal::abs(metal::fract(uv_20) - metal::mkfloat2(0.5f));
    metal::float2 cover_1 = metal::mkfloat2(1.0f) - metal::smoothstep(_e4.zw - aa_2, _e4.zw + aa_2, f_7);
    float mean = (4.0f * _e4.z) * _e4.w;
    float blur = metal::smoothstep(0.64f, 3.2f, fp_8);
    metal::float2 seed_2 = metal::floor(p_44.xz * 0.014f);
    float _e70 = noise_x(metal::floor(uv_20 * metal::mkfloat2((k_4 == 59.0f) ? 0.22f : 0.5f, 1.0f)) + seed_2, noise_tex, repeat_samp);
    float _e76 = noise_x(metal::floor(uv_20) + metal::mkfloat2(311.0f, 151.0f), noise_tex, repeat_samp);
    float level = metal::smoothstep(0.46f, 0.69f, (0.71f * _e70) + (0.29f * _e76));
    metal::float3 shade_4 = metal::mix(metal::mkfloat3(1.0f, 0.512f, 0.213f), metal::mkfloat3(0.52f, 0.72f, 1.0f), metal::smoothstep(0.48f, 0.86f, _e76) * ((k_4 >= 57.0f) ? 0.94f : 0.26f));
    float mask_2 = metal::mix(cover_1.x * cover_1.y, mean, blur);
    return (metal::mix(shade_4 * level, metal::mkfloat3(0.34f, 0.227f, 0.163f), blur) * mask_2) * metal::mix(1.04f, 0.21f, blur);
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

bool occupied_room_x(
    metal::float2 cell,
    metal::float2 group
) {
    uint seed_1 = {};
    metal::uint2 id_4 = metal::cv<metal::uint2>(metal::cv<metal::int2>(cell));
    metal::uint2 block_1 = metal::cv<metal::uint2>(metal::cv<metal::int2>(group));
    seed_1 = (((id_4.x * 2654435769u) ^ (id_4.y * 2246822507u)) ^ (block_1.x * 3266489909u)) ^ (block_1.y * 668265263u);
    uint _e22 = seed_1;
    uint _e23 = seed_1;
    seed_1 = (_e22 ^ (_e23 >> 16u)) * 2146121005u;
    uint _e29 = seed_1;
    uint _e30 = seed_1;
    seed_1 = (_e29 ^ (_e30 >> 15u)) * 2221713035u;
    uint _e36 = seed_1;
    uint _e37 = seed_1;
    return (_e36 ^ (_e37 >> 16u)) < 1717986918u;
}

metal::float3 room_light_x(
    metal::float3 p_49,
    metal::float3 n_18,
    float fp_10,
    bool glass_1,
    bool terminal,
    bool ordinary,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float u_10 = metal::dot(p_49.xz, metal::normalize(metal::mkfloat2(n_18.z, -(n_18.x)) + metal::mkfloat2(0.0001f)));
    metal::float2 uv_24 = metal::mkfloat2(u_10, p_49.y) / metal::mkfloat2(3.04f, 3.48f);
    metal::float2 group_2 = metal::floor(uv_24 * metal::mkfloat2(0.333f, 1.0f)) + metal::floor(p_49.xz * 0.012f);
    bool _e33 = occupied_room_x(metal::floor(uv_24), group_2);
    if (ordinary && !(_e33)) {
        return metal::mkfloat3(0.0f);
    }
    float _e41 = noise_x(group_2 + metal::mkfloat2(1.71f), noise_tex, repeat_samp);
    float _e47 = noise_x(metal::floor(uv_24) + metal::mkfloat2(81.0f, 41.0f), noise_tex, repeat_samp);
    float lit_6 = metal::smoothstep(0.51f, 0.76f, (0.61f * _e47) + (0.39f * _e41));
    metal::float3 shade_5 = metal::mix(metal::mkfloat3(1.0f, 0.438f, 0.129f), metal::mkfloat3(0.55f, 0.745f, 1.0f), metal::smoothstep(0.62f, 0.86f, _e41));
    metal::float2 frames_1 = metal::abs(metal::fract(uv_24) - metal::mkfloat2(0.5f));
    metal::float2 aperture_1 = terminal ? metal::mkfloat2(0.32f, 0.246f) : (glass_1 ? metal::mkfloat2(0.431f, 0.362f) : metal::mkfloat2(0.244f, 0.25f));
    float aa_4 = metal::clamp(0.16f * fp_10, 0.01f, 0.45f);
    metal::float2 edge_6 = metal::mkfloat2(1.0f) - metal::smoothstep(aperture_1 - metal::mkfloat2(aa_4), aperture_1 + metal::mkfloat2(aa_4), frames_1);
    float mask_4 = metal::mix(edge_6.x * edge_6.y, (4.0f * aperture_1.x) * aperture_1.y, metal::smoothstep(0.82f, 3.9f, fp_10));
    float power = terminal ? (0.116f + (0.4f * _e47)) : (lit_6 * metal::mix(1.88f, 0.63f, metal::smoothstep(0.71f, 3.4f, fp_10)));
    float _e125 = sat_x(fp_10 * 0.19f);
    return ((shade_5 * power) * mask_4) * (1.0f - (0.56f * _e125));
}

metal::float3 crags_x(
    metal::float3 p_51,
    float foot,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 t_9 = metal::mkfloat2((0.77f * p_51.x) - (0.64f * p_51.z), ((0.81f * p_51.y) + (0.17f * p_51.x)) + (0.072f * p_51.z));
    float _e29 = noise_x((p_51.xz * 0.011f) + metal::mkfloat2(p_51.y * 0.004f), noise_tex, repeat_samp);
    float warp = _e29 - 0.5f;
    metal::float2 q_21 = t_9 + metal::mkfloat2(warp * 14.0f, 5.0f * warp);
    float _e43 = noise3__x(p_51 * metal::mkfloat3(0.017f, 0.016f, 0.013f), noise_tex, repeat_samp);
    float _e48 = noise_x(q_21 * metal::mkfloat2(0.053f, 0.014f), noise_tex, repeat_samp);
    float joint_3 = (0.54f * _e48) + (0.46f * _e43);
    float gully = metal::abs(joint_3 - 0.44f);
    float _e68 = noise_x(metal::mkfloat2((q_21.x * 0.021f) + (joint_3 * 0.58f), (q_21.y * 0.087f) + warp), noise_tex, repeat_samp);
    float fold_2 = metal::abs(_e68 - 0.49f);
    float _e76 = noise3__x((p_51 * 0.098f) + metal::mkfloat3(warp), noise_tex, repeat_samp);
    float _e82 = noise3__x(p_51 * metal::mkfloat3(0.67f, 0.88f, 0.59f), noise_tex, repeat_samp);
    float cut_1 = metal::smoothstep(0.014f, 0.108f, gully);
    float stone_2 = ((0.72f + (0.34f * cut_1)) + (0.63f * (_e76 - 0.5f))) + (0.5f * (fold_2 - 0.21f));
    float _e110 = noise_x(metal::mkfloat2(0.096f * q_21.x, (0.37f * q_21.y) + (1.18f * _e76)), noise_tex, repeat_samp);
    float fine = 1.0f + ((1.0f - metal::smoothstep(0.7f, 6.0f, foot)) * ((0.59f * (_e110 - 0.5f)) + (0.34f * (_e82 - 0.5f))));
    float _e139 = noise3__x(p_51 * 0.0037f, noise_tex, repeat_samp);
    float bedrock = (((p_51.y + (0.26f * p_51.x)) - (0.11f * p_51.z)) + (75.0f * _e139)) + (13.0f * _e43);
    float _e155 = noise_x(metal::mkfloat2(0.049f * bedrock, (0.007f * q_21.x) + (_e43 * 0.25f)), noise_tex, repeat_samp);
    float _e164 = noise_x(metal::mkfloat2((q_21.x * 0.043f) + warp, 0.005f * p_51.y), noise_tex, repeat_samp);
    float splits = metal::abs(_e164 - 0.49f);
    metal::float3 patina_1 = metal::mix(metal::mkfloat3(0.087f, 0.105f, 0.126f), metal::mkfloat3(0.231f, 0.204f, 0.18f), metal::smoothstep(0.14f, 0.86f, ((0.37f * _e155) + (0.41f * joint_3)) + (0.22f * _e43)));
    float ledge = 1.0f - metal::smoothstep(0.03f, 0.12f, metal::abs(_e155 - 0.48f));
    return ((patina_1 * stone_2) * fine) * ((0.72f + (0.33f * metal::smoothstep(0.012f, 0.095f, splits))) + (0.1f * ledge));
}

metal::float4 snowpack_x(
    metal::float3 p_52,
    metal::float3 n_20,
    float variation,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e7 = noise3__x((p_52 * 0.036f) + metal::mkfloat3(variation), noise_tex, repeat_samp);
    float _e16 = noise_x((p_52.xz * 0.015f) + metal::mkfloat2(p_52.y * 0.026f), noise_tex, repeat_samp);
    float _e22 = noise3__x(p_52 * metal::mkfloat3(0.17f, 0.09f, 0.18f), noise_tex, repeat_samp);
    metal::float3 ice = metal::mix(metal::mkfloat3(0.407f, 0.524f, 0.642f), metal::mkfloat3(0.855f, 0.88f, 0.91f), metal::smoothstep(0.21f, 0.77f, (_e7 * 0.63f) + (_e16 * 0.37f)));
    float relief = 1.0f - ((0.34f * (1.0f - metal::smoothstep(0.1f, 0.62f, n_20.y))) * (0.46f + (0.54f * _e7)));
    float _e63 = snow_coverage_x(p_52.xz, p_52.y, noise_tex, repeat_samp);
    return metal::mkfloat4((ice * relief) * (0.94f + (0.14f * _e22)), _e63);
}

metal::float3 resort_sand_x(
    metal::float3 base,
    metal::float3 p_53,
    metal::float3 n_21,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    if (((((p_53.x < -805.0f) || (p_53.x > 429.0f)) || (p_53.z < -2410.0f)) || (p_53.z > -1210.0f)) || (p_53.y > 6.8f)) {
        return base;
    }
    float _e25 = noise_x(p_53.xz * 0.043f, noise_tex, repeat_samp);
    float _e29 = noise_x(p_53.xz * 0.121f, noise_tex, repeat_samp);
    float shelf = ((1.0f - metal::smoothstep(3.0f, 5.85f, (p_53.y + (1.33f * (_e25 - 0.5f))) + (0.64f * (_e29 - 0.5f)))) * metal::smoothstep(0.924f, 0.991f, n_21.y)) * metal::smoothstep(-0.42f, 0.36f, p_53.y);
    metal::float3 sand_1 = (metal::mkfloat3(0.74f, 0.56f, 0.33f) * ((0.77f + (0.23f * _e25)) + (0.18f * _e29))) * (0.52f + (0.48f * metal::smoothstep(0.26f, 1.95f, p_53.y)));
    return metal::mix(base, sand_1, shelf);
}

metal::float3 ridge_color_x(
    metal::float3 p_54,
    metal::float3 n_22,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 stone = {};
    float _e13 = noise_x((p_54.xz + metal::mkfloat2(p_54.y * 0.16f, p_54.y * 0.1f)) * 0.015f, noise_tex, repeat_samp);
    float _e17 = noise_x(p_54.xz * 0.0024f, noise_tex, repeat_samp);
    float rock_2 = metal::smoothstep(0.166f, 0.51f, (1.0f - n_22.y) + (0.163f * _e13));
    metal::float3 grass = metal::mix(metal::mkfloat3(0.082f, 0.123f, 0.051f), metal::mkfloat3(0.011f, 0.056f, 0.033f), metal::smoothstep(0.39f, 0.66f, (0.4f * _e13) + (0.6f * _e17)));
    metal::float4 _e46 = g.origin;
    metal::float4 _e51 = g.eye;
    float scale_1 = metal::length((p_54 - _e46.xyz) - _e51.xyz) * 0.0013f;
    float _e65 = noise_x((p_54.xz * 0.049f) + metal::mkfloat2(_e17, 0.08f * p_54.y), noise_tex, repeat_samp);
    float trees = metal::mix(0.87f + (0.29f * _e17), 0.49f + (0.92f * _e65), metal::smoothstep(0.09f, 0.38f, _e13) * (1.0f - metal::smoothstep(700.0f, 1120.0f, p_54.y)));
    metal::float3 _e86 = crags_x(p_54, scale_1, noise_tex, repeat_samp);
    metal::float3 ridge_3 = metal::mix(grass * trees, _e86 * ((0.65f + (0.48f * _e13)) + (0.31f * _e17)), rock_2);
    stone = ridge_3;
    if (p_54.y > SNOW_START) {
        metal::float4 _e100 = snowpack_x(p_54, n_22, _e13, noise_tex, repeat_samp);
        stone = metal::mix(ridge_3, _e100.xyz, _e100.w);
    }
    metal::float3 _e108 = stone;
    metal::float3 _e117 = resort_sand_x(metal::mix(metal::mkfloat3(0.5f, 0.376f, 0.198f), _e108, metal::smoothstep(0.55f, 5.8f, p_54.y + (2.0f * _e17))), p_54, n_22, noise_tex, repeat_samp);
    return _e117;
}

metal::float3 rock_face_x(
    metal::float3 p_55,
    metal::float3 n_23,
    float fp_11,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float alpine = metal::smoothstep(540.0f, 1600.0f, p_55.y) * metal::smoothstep(0.018f, 0.31f, 1.0f - n_23.y);
    if ((alpine < 0.01f) || (fp_11 > 15.0f)) {
        return n_23;
    }
    metal::float3 joint_4 = metal::mkfloat3(0.684f, 0.323f, -0.655f);
    metal::float3 fault = metal::mkfloat3(-0.269f, 0.522f, -0.796f);
    metal::float2 v_31 = metal::mkfloat2(metal::dot(joint_4, p_55), metal::dot(fault, p_55));
    float _e32 = noise3__x(p_55 * 0.009f, noise_tex, repeat_samp);
    float bend_2 = _e32 - 0.5f;
    float _e43 = noise_x((v_31 * metal::mkfloat2(0.048f, 0.019f)) + metal::mkfloat2(bend_2 * 1.8f), noise_tex, repeat_samp);
    metal::float2 _e45 = rotate_x(v_31, 0.81f);
    float _e54 = noise_x((_e45 * metal::mkfloat2(0.021f, 0.064f)) - metal::mkfloat2(bend_2 * 1.4f), noise_tex, repeat_samp);
    metal::float2 edge_7 = metal::mkfloat2(_e43, _e54) - metal::mkfloat2(0.5f);
    metal::float3 chisel = (joint_4 * edge_7.x) + (fault * edge_7.y);
    return metal::normalize(n_23 + ((chisel - (n_23 * metal::dot(n_23, chisel))) * ((0.33f * alpine) * (1.0f - metal::smoothstep(2.0f, 15.0f, fp_11)))));
}

metal::float3 night_rock_x(
    metal::float3 p_56,
    metal::float3 n_24,
    metal::float3 eye_4,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 _e3 = ridge_color_x(p_56, n_24, g, noise_tex, repeat_samp);
    float _e6 = snow_coverage_x(p_56.xz, p_56.y, noise_tex, repeat_samp);
    metal::float3 base_4 = (_e3 * metal::mkfloat3(0.011f, 0.021f, 0.043f)) * (0.7f + (0.3f * n_24.y));
    if (_e6 <= 0.0f) {
        return base_4;
    }
    float _e22 = sat_x(metal::dot(n_24, MOON));
    float _e23 = moon_strength_x(g);
    float amount_1 = (_e22 * _e23) * _e6;
    float _e28 = noise3__x(p_56 * 0.021f, noise_tex, repeat_samp);
    float _e33 = sat_x(metal::dot(metal::reflect(-(eye_4), n_24), MOON));
    float ice_1 = metal::pow(_e33, 49.0f) * metal::smoothstep(0.29f, 0.77f, _e28);
    metal::float3 ambient_1 = (_e3 * metal::mkfloat3(0.012f, 0.028f, 0.064f)) * (0.7f + (0.3f * n_24.y));
    metal::float3 lit_7 = base_4 + ((metal::mkfloat3(0.57f, 0.74f, 1.0f) * amount_1) * ((_e3 * (0.048f + (0.073f * _e28))) + metal::mkfloat3(0.23f * ice_1)));
    return metal::mix(lit_7, ambient_1, 0.5f * _e6);
}

metal::float3 moon_water_x(
    metal::float3 r_7,
    float nv,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    float _e2 = sat_x(nv);
    float fresnel_2 = metal::pow(1.0f - _e2, 3.0f);
    float _e9 = sat_x(metal::dot(r_7, MOON));
    float _e19 = moon_strength_x(g);
    float flash = ((0.033f * metal::pow(_e9, 88.0f)) + (0.52f * metal::pow(_e9, 1470.0f))) * _e19;
    metal::float3 _e25 = skyBase_x(r_7, g, noise_tex, repeat_samp, twilight_map);
    return (metal::mkfloat3(0.00036f, 0.0011f, 0.0023f) + (_e25 * (0.047f + (0.16f * fresnel_2)))) + (metal::mkfloat3(0.62f, 0.77f, 1.0f) * flash);
}

float slab_finish_x(
    metal::float2 p_57,
    float fp_12,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 slab = metal::abs(metal::fract(p_57 * 0.25f) - metal::mkfloat2(0.5f));
    float joint_5 = 1.0f - metal::smoothstep(0.003f, 0.014f + (fp_12 * 0.095f), metal::min(slab.x, slab.y));
    float _e22 = noise_x(p_57 * 1.32f, noise_tex, repeat_samp);
    return (0.728f + (0.15f * _e22)) - ((0.17f * joint_5) * (1.0f - metal::smoothstep(0.4f, 2.0f, fp_12)));
}

metal::float3 city_floor_x(
    metal::float3 base_1,
    metal::float3 p_58,
    float fp_13,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    if (((((p_58.x < 512.0f) || (p_58.x > 4550.0f)) || (p_58.z < -5600.0f)) || (p_58.z > -510.0f)) || (p_58.y < 1.0f)) {
        return base_1;
    }
    metal::float2 grid = (p_58.xz + metal::mkfloat2(2048.0f, 7168.0f)) / metal::mkfloat2(64.0f);
    metal::uint2 cell_6 = metal::cv<metal::uint2>(grid);
    metal::uint2 sub = metal::cv<metal::uint2>(metal::fract(grid) * 6.0f);
    uint bit_1 = sub.x + (6u * sub.y);
    float _e44 = g.canopy_origin.x;
    metal::float4 _e55 = blocks[((static_cast<uint>(_e44) - 16384u) + cell_6.x) + (128u * cell_6.y)];
    metal::float2 flags = _e55.zw;
    if ((static_cast<uint>((bit_1 >= 18u) ? flags.y : flags.x) & (1u << (bit_1 % 18u))) == 0u) {
        return base_1;
    }
    float _e75 = slab_finish_x(p_58.xz, fp_13, noise_tex, repeat_samp);
    return metal::mkfloat3(0.29f, 0.28f, 0.26f) * _e75;
}

float digit_x(
    metal::float2 q_6,
    uint n_25
) {
    if (metal::any(metal::abs(q_6) > metal::mkfloat2(0.47f, 0.74f))) {
        return 0.0f;
    }
    uint flags_1 = type_20 {63u, 6u, 91u, 79u, 102u, 109u, 125u, 7u, 127u, 111u}.inner[n_25 < 9u ? n_25 : 9u];
    metal::float2 u_11 = metal::abs(q_6);
    uint horizontal_1 = (u_11.y < 0.28f) ? 64u : ((q_6.y > 0.0f) ? 1u : 8u);
    uint vertical = (q_6.x > 0.0f) ? ((q_6.y > 0.0f) ? 2u : 4u) : ((q_6.y > 0.0f) ? 32u : 16u);
    float h_9 = metal::length(metal::mkfloat2(metal::max(0.0f, u_11.x - 0.21f), metal::min(u_11.y, metal::abs(u_11.y - 0.565f))));
    float v_32 = metal::length(metal::mkfloat2(metal::abs(u_11.x - 0.314f), metal::max(0.0f, metal::abs(u_11.y - 0.28f) - 0.166f)));
    return 1.0f - metal::smoothstep(0.056f, 0.101f, metal::min(((horizontal_1 & flags_1) != 0u) ? h_9 : 1.0f, ((vertical & flags_1) != 0u) ? v_32 : 1.0f));
}

metal::float3 runway_x(
    metal::float3 c_20,
    metal::float2 q_7,
    float grit_1,
    float dist_10,
    float fp_14,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 asphalt = {};
    metal::float3 color_5 = {};
    float ident = 0.0f;
    metal::float4 cs = g.parallel_field;
    metal::float4 field_2 = g.pavement.inner[0];
    metal::float4 taxi = g.pavement.inner[1];
    metal::float4 crossway = g.pavement.inner[2];
    metal::float2 p_69 = metal::mkfloat2(metal::min(metal::abs(q_7.x), metal::abs(q_7.x + cs.x)), metal::abs(q_7.y));
    if ((p_69.x > 550.0f) || (p_69.y > 2180.0f)) {
        return c_20;
    }
    bool inner_1 = metal::abs(q_7.x + (0.5f * cs.x)) < (0.5f * cs.x);
    float dz_2 = metal::min(metal::min(metal::min(metal::abs(p_69.y - crossway.x), metal::abs(p_69.y - crossway.y)), p_69.y), metal::min(metal::abs(p_69.y - cs.y), metal::abs(p_69.y - cs.z)));
    float dx_2 = metal::abs(p_69.x - taxi.x);
    bool link = ((inner_1 || (metal::abs(p_69.y - crossway.x) < cs.w)) || (metal::abs(p_69.y - crossway.y) < cs.w)) || ((q_7.x < -(cs.x)) && (metal::abs(p_69.y - cs.z) < cs.w));
    float side_6 = metal::min(dx_2, metal::max((p_69.x - field_2.z) + taxi.y, 0.0f));
    float fillet = metal::length(metal::max(metal::mkfloat2(0.0f), cs.ww - metal::mkfloat2(side_6, dz_2)));
    float diagonal = metal::abs((p_69.y - 920.0f) - (1.75f * (p_69.x - field_2.z))) * 0.49614f;
    bool endCap = metal::length(metal::max(metal::mkfloat2(0.0f), metal::mkfloat2(p_69.x - taxi.x, p_69.y - cs.y))) < taxi.y;
    bool taxiway = ((p_69.x <= (cs.x * 0.5f)) && (p_69.y <= (cs.y + taxi.y))) && ((((dx_2 < taxi.y) && endCap) || (((p_69.x <= taxi.x) || link) && (fillet > (cs.w - taxi.y)))) || ((p_69.x < taxi.x) && (diagonal < taxi.y)));
    if (!(taxiway) && ((p_69.x >= field_2.z) || (p_69.y >= field_2.w))) {
        if (((p_69.y < cs.y) && (p_69.x > field_2.z)) && (p_69.x < taxi.x)) {
            float _e204 = noise_x(q_7 * 0.028f, noise_tex, repeat_samp);
            return metal::mkfloat3(0.089f, 0.108f, 0.046f) * (((0.8f + (0.042f * metal::sin(q_7.x * 0.32f))) + (0.16f * _e204)) + (0.1f * grit_1));
        }
        float u_12 = q_7.x + 150.0f;
        float rim_2 = (u_12 > 0.0f) ? (573.0f - metal::clamp((p_69.y - 1335.0f) * 1.2f, 0.0f, 208.0f)) : (572.0f - metal::clamp((p_69.y - 1220.0f) * 0.82f, 0.0f, 185.0f));
        float bank_1 = metal::min(metal::min(rim_2 - metal::abs(u_12), 1792.0f - p_69.y), ((2050.0f - metal::abs(u_12)) - p_69.y) * 0.7071f);
        metal::float2 cell_7 = metal::mkfloat2(7.0f, 9.0f);
        metal::float2 uv_25 = q_7 / cell_7;
        metal::float2 seam_3 = metal::abs(metal::fract(uv_25 + metal::mkfloat2(0.5f)) - metal::mkfloat2(0.5f)) * cell_7;
        float _e269 = curb_line_x(metal::min(seam_3.x, seam_3.y), 0.044f, fp_14);
        float _e271 = noise_x(metal::floor(uv_25), noise_tex, repeat_samp);
        float _e281 = noise_x(q_7 * 0.037f, noise_tex, repeat_samp);
        float weather = ((0.775f + (0.14f * _e271)) + (0.19f * grit_1)) + (0.095f * _e281);
        metal::float3 slab_1 = metal::mkfloat3(0.341f, 0.328f, 0.302f) * (weather - (0.19f * _e269));
        metal::float3 asphalt_1 = metal::mkfloat3(0.104f, 0.117f, 0.127f) * weather;
        float _e307 = noise_x(metal::floor(q_7 * metal::mkfloat2(0.37f, 0.46f)), noise_tex, repeat_samp);
        metal::float3 edge_8 = metal::mkfloat3(0.159f, 0.154f, 0.142f) * ((0.56f + (0.58f * _e307)) + (0.21f * grit_1));
        if (bank_1 < 2.0f) {
            float _e319 = curb_line_x(bank_1, 0.86f, fp_14);
            return metal::mix(edge_8, slab_1, _e319);
        }
        float service = metal::abs(bank_1 - 18.0f);
        float parallelRoad = metal::abs(metal::abs(u_12) - 337.0f);
        float lane_1 = metal::min(service, (p_69.y < 1460.0f) ? parallelRoad : 1000.0f);
        float grid_1 = metal::abs(metal::fract(((q_7.y + 29.0f) / 145.0f) + 0.5f) - 0.5f) * 145.0f;
        float linkRoad = ((metal::abs(u_12) > 337.0f) && (p_69.y < 1450.0f)) ? grid_1 : 100.0f;
        float road = metal::min(lane_1, linkRoad);
        float _e360 = curb_line_x(road - 5.45f, 0.22f, fp_14);
        float _e362 = curb_line_x(road, 0.23f, fp_14);
        float dash = _e362 * ((metal::fract((q_7.x + q_7.y) / 10.0f) < 0.54f) ? 1.0f : 0.0f);
        metal::float3 servicePaint = metal::mix(asphalt_1, metal::mkfloat3(0.78f, 0.756f, 0.655f), metal::max(_e360, dash));
        float _e382 = curb_line_x(dz_2, 0.36f, fp_14);
        float gate = _e382 * ((link && (p_69.x < 193.0f)) ? 1.0f : 0.0f);
        metal::float3 pad_3 = metal::mix(slab_1, metal::mkfloat3(0.88f, 0.49f, 0.06f), gate);
        metal::float3 strip = metal::mix(pad_3, slab_1 * 0.64f, metal::smoothstep(310.0f, 319.0f, metal::abs(u_12)));
        float endZone = ((p_69.y > 1620.0f) && (p_69.x < 47.0f)) ? 1.0f : 0.0f;
        float _e427 = curb_line_x(metal::abs(metal::fract((p_69.y - (0.52f * p_69.x)) / 29.0f) - 0.5f) * 29.0f, 0.75f, fp_14);
        metal::float3 blast = metal::mix(asphalt_1, metal::mkfloat3(0.87f, 0.55f, 0.07f), _e427);
        return metal::mix(servicePaint, metal::mix(strip, blast, endZone), metal::smoothstep(6.0f, 6.9f, road));
    }
    float near_3 = 1.0f - metal::smoothstep(0.18f, 1.35f, fp_14);
    metal::float2 slabs = metal::mkfloat2(q_7.x / 5.4f, (q_7.y + 7.0f) / 9.0f);
    metal::float2 stitch = metal::abs(metal::fract(slabs + metal::mkfloat2(0.5f)) - metal::mkfloat2(0.5f)) * metal::mkfloat2(5.4f, 9.0f);
    float aa_5 = metal::max(0.012f, fp_14 * 0.48f);
    float gap_5 = 1.0f - metal::smoothstep(0.015f, 0.027f + aa_5, metal::min(stitch.x, stitch.y));
    float _e482 = noise_x(metal::floor(slabs) + metal::mkfloat2(42.0f, 136.0f), noise_tex, repeat_samp);
    float _e485 = noise_x(q_7 * 21.0f, noise_tex, repeat_samp);
    float grain_3 = metal::mix(0.5f, _e485, 1.0f - metal::smoothstep(0.024f, 0.092f, fp_14));
    float _e499 = noise_x(q_7 * 0.177f, noise_tex, repeat_samp);
    float aggregate = (0.926f + (0.085f * _e482)) + (0.036f * _e499);
    asphalt = (metal::mkfloat3(0.154f, 0.16f, 0.166f) * aggregate) * (1.0f - ((gap_5 * 0.317f) * near_3));
    metal::float3 _e522 = asphalt;
    asphalt = _e522 * ((0.76f + (0.29f * grit_1)) + (0.19f * grain_3));
    float _e529 = noise_x(q_7 * 0.455f, noise_tex, repeat_samp);
    float _e535 = noise_x(metal::mkfloat2((q_7.x * 0.54f) + _e529, q_7.y * 0.014f), noise_tex, repeat_samp);
    metal::float3 _e544 = asphalt;
    asphalt = _e544 * (1.0f - ((0.17f * near_3) * metal::smoothstep(0.696f, 0.82f, _e535)));
    color_5 = c_20;
    if ((p_69.x < field_2.z) && (p_69.y < field_2.w)) {
        metal::float3 _e554 = asphalt;
        color_5 = _e554;
        if ((p_69.x > 41.0f) || (p_69.y > 1580.0f)) {
            metal::float3 _e563 = color_5;
            color_5 = _e563 * 1.28f;
        }
        bool lane_2 = (metal::fract((q_7.y + 5.0f) / 47.0f) < 0.57f) && (p_69.y < 1474.0f);
        bool bars_1 = (((p_69.y > 1550.0f) && (p_69.y < 1599.0f)) && (p_69.x < 37.0f)) && (metal::fract(p_69.x * 0.19f) > 0.29f);
        bool mark = ((p_69.y > 1230.0f) && (p_69.y < 1283.0f)) && (metal::abs(p_69.x - 18.0f) < 4.0f);
        bool shortmark = (metal::abs(p_69.x - 22.0f) < 4.0f) && (metal::abs(p_69.y - 1410.0f) < 9.0f);
        float _e625 = sq_x(p_69.x - 3.7f);
        float wheels = metal::exp(-0.17f * _e625) * (1.0f - metal::smoothstep(0.0f, 600.0f, metal::abs(p_69.y - 970.0f)));
        float _e644 = noise_x(q_7 * 0.02f, noise_tex, repeat_samp);
        float track = metal::abs((p_69.x - 3.61f) + (_e644 * 0.59f));
        float rubber = 1.0f - metal::smoothstep(0.18f, 0.5f + aa_5, track);
        float line = 1.0f - metal::smoothstep(0.018f, 0.034f + aa_5, metal::abs(track - 0.43f));
        float _e671 = noise_x(metal::mkfloat2(p_69.x * 14.0f, q_7.y * 0.15f), noise_tex, repeat_samp);
        metal::float3 _e689 = color_5;
        color_5 = _e689 * ((1.0f - (0.3f * wheels)) - ((((0.095f + (0.22f * wheels)) * (rubber + (0.74f * line))) * (0.42f + _e671)) * near_3));
        float centerlight = metal::length(metal::mkfloat2(p_69.x - 0.98f, metal::abs(metal::fract(q_7.y / 15.0f) - 0.5f) * 15.0f));
        metal::float3 _e705 = color_5;
        color_5 = metal::mix(_e705, metal::mkfloat3(0.88f, 0.805f, 0.533f), near_3 * (1.0f - metal::smoothstep(0.062f, 0.13f + aa_5, centerlight)));
        float lead = metal::abs(metal::length(metal::mkfloat2(47.0f - p_69.x, 47.0f - dz_2)) - 47.0f);
        float fastLead = metal::abs((p_69.y - 920.0f) - (1.75f * (p_69.x - field_2.z))) * 0.49614f;
        if (p_69.x > 2.0f) {
            metal::float3 _e743 = color_5;
            float _e749 = curb_line_x(fastLead, 0.28f, fp_14);
            color_5 = metal::mix(_e743, metal::mkfloat3(0.91f, 0.56f, 0.063f), _e749);
        }
        if (((dz_2 < 47.0f) && (p_69.x > 1.0f)) && (p_69.y < cs.y)) {
            metal::float3 _e761 = color_5;
            float _e767 = curb_line_x(lead, 0.28f, fp_14);
            color_5 = metal::mix(_e761, metal::mkfloat3(0.91f, 0.56f, 0.063f), _e767);
        }
        bool threshold = (metal::abs(p_69.y - 1601.0f) < 1.55f) && (p_69.x < 38.0f);
        float rx = ((q_7.x > (-0.5f * cs.x)) ? q_7.x : (q_7.x + cs.x)) * metal::sign(q_7.y);
        bool left = (q_7.x > (-0.5f * cs.x)) != (q_7.y > 0.0f);
        float dy_1 = 1510.0f - p_69.y;
        if ((metal::abs(dy_1) < 32.0f) && (p_69.x < 22.0f)) {
            uint tens = (q_7.y > 0.0f) ? 3u : 1u;
            uint ones = (q_7.y > 0.0f) ? 6u : 8u;
            float _e832 = digit_x(metal::mkfloat2((rx + 8.0f) / 18.0f, dy_1 / 22.0f), tens);
            float _e840 = digit_x(metal::mkfloat2((rx - 8.0f) / 18.0f, dy_1 / 22.0f), ones);
            ident = metal::max(_e832, _e840);
            metal::float2 letter = metal::mkfloat2(rx, dy_1 - 23.0f);
            bool l_3 = ((metal::abs(letter.x + 4.0f) < 1.4f) && (metal::abs(letter.y) < 7.0f)) || ((metal::abs(letter.y + 6.0f) < 1.35f) && (metal::abs(letter.x) < 5.0f));
            bool r_10 = ((((metal::abs(letter.x + 4.0f) < 1.4f) && (metal::abs(letter.y) < 7.0f)) || ((metal::abs(letter.x) < 5.0f) && ((metal::abs(letter.y) < 1.1f) || (metal::abs(letter.y - 6.0f) < 1.1f)))) || (((metal::abs(letter.x - 4.0f) < 1.35f) && (letter.y > 0.0f)) && (letter.y < 6.0f))) || (((letter.y < 0.0f) && (letter.y > -7.0f)) && (metal::abs(letter.x + (0.7f * letter.y)) < 1.6f));
            if (left ? l_3 : r_10) {
                ident = 1.0f;
            }
        }
        float bars_aa = ((((fp_14 > 3.2f) && (p_69.y > 1550.0f)) && (p_69.y < 1599.0f)) && (p_69.x < 37.0f)) ? 0.67f : (bars_1 ? 1.0f : 0.0f);
        float _e953 = curb_line_x(p_69.x - 38.0f, 0.71f, fp_14);
        float _e957 = curb_line_x(p_69.x, 0.84f, fp_14);
        float edge_9 = metal::max(_e953, lane_2 ? _e957 : 0.0f);
        metal::float3 _e960 = color_5;
        float _e965 = ident;
        color_5 = metal::mix(_e960, metal::mkfloat3(0.94f, 0.912f, 0.842f), 0.94f * metal::max(metal::max(edge_9, _e965), metal::max(bars_aa, ((threshold || mark) || shortmark) ? 1.0f : 0.0f)));
    } else {
        color_5 = (metal::mkfloat3(0.345f, 0.323f, 0.289f) * aggregate) * (((0.79f + (0.26f * grit_1)) + (0.14f * grain_3)) - ((0.21f * gap_5) * near_3));
        float curve = ((((dx_2 <= cs.w) && (dz_2 <= cs.w)) && ((p_69.x < taxi.x) || link)) && (p_69.y < cs.y)) ? metal::abs(metal::length(cs.ww - metal::mkfloat2(dx_2, dz_2)) - cs.w) : 100.0f;
        float through = ((p_69.x <= taxi.x) || link) ? dz_2 : 100.0f;
        float fast = (p_69.x <= taxi.x) ? diagonal : 100.0f;
        float center_6 = metal::min(metal::min(through, fast), metal::min(curve, dx_2));
        bool stop_1 = ((metal::abs(p_69.x - 73.0f) < 2.2f) && (dz_2 < 14.0f)) && (metal::fract(p_69.x * 0.61f) > 0.51f);
        float _e1048 = curb_line_x(center_6, 0.35f, fp_14);
        metal::float3 _e1056 = color_5;
        color_5 = _e1056 * (0.8f + (0.2f * metal::smoothstep(0.4f, 5.0f, center_6)));
        metal::float3 _e1058 = color_5;
        float _e1066 = curb_line_x(dx_2 - 15.0f, 0.19f, fp_14);
        color_5 = metal::mix(_e1058, metal::mkfloat3(0.89f, 0.754f, 0.51f), (_e1066 * metal::smoothstep(29.0f, 36.0f, dz_2)) * metal::smoothstep(18.0f, 23.0f, fast));
        metal::float3 _e1076 = color_5;
        color_5 = metal::mix(_e1076, metal::mkfloat3(0.98f, 0.566f, 0.026f), metal::max(_e1048, stop_1 ? 1.0f : 0.0f));
    }
    metal::float3 _e1086 = color_5;
    return _e1086;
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

metal::float3 field_light_x(
    metal::float2 q_8,
    float fp_15,
    const Globals& g
) {
    metal::float3 c_21 = {};
    float z_2 = metal::abs(q_8.y);
    float _e10 = g.parallel_field.x;
    float x_4 = metal::min(metal::abs(q_8.x), metal::abs(q_8.x + _e10));
    float pitch_4 = metal::abs(metal::fract((q_8.y / 30.0f) + 0.5f) - 0.5f) * 30.0f;
    float r_11 = metal::clamp(fp_15 * 0.52f, 0.6f, 4.1f);
    float _e34 = g.pavement.inner[0].z;
    float _e42 = g.pavement.inner[1].x;
    float _e48 = g.pavement.inner[1].y;
    metal::float3 d_14 = metal::mkfloat3(x_4, (x_4 - _e34) + 2.0f, ((x_4 - _e42) + _e48) - 0.5f);
    metal::float3 dots = metal::exp2(-(((d_14 * d_14) + metal::mkfloat3(pitch_4 * pitch_4))) / metal::mkfloat3(r_11 * r_11)) * metal::min(1.24f, 0.84f / r_11);
    float _e70 = sq_x((z_2 - 1601.0f) / r_11);
    float end_3 = metal::exp2(-(_e70)) * ((x_4 < 46.0f) ? 0.64f : 0.0f);
    float runway_1 = (dots.x * 0.56f) + dots.y;
    c_21 = metal::mix(metal::mkfloat3(0.87f, 0.91f, 1.0f), metal::mkfloat3(1.0f, 0.44f, 0.085f), metal::smoothstep(1100.0f, 1510.0f, z_2)) * runway_1;
    metal::float3 _e110 = c_21;
    c_21 = _e110 + ((metal::mkfloat3(0.022f, 0.235f, 1.0f) * dots.z) + (metal::mkfloat3(0.047f, 1.0f, 0.55f) * end_3));
    float apron_2 = metal::smoothstep(162.0f, 238.0f, x_4) * (1.0f - metal::smoothstep(380.0f, 540.0f, x_4));
    metal::float3 _e121 = c_21;
    return (_e121 + (metal::mkfloat3(0.007f, 0.004f, 0.0018f) * apron_2)) * (1.0f - metal::smoothstep(1620.0f, 1650.0f, z_2));
}

metal::float2 gradient_x(
    metal::float2 u_1,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 v_33 = u_1 * 256.0f;
    float _e7 = noise_x(v_33 + metal::mkfloat2(0.43f, 0.0f), noise_tex, repeat_samp);
    float _e12 = noise_x(v_33 - metal::mkfloat2(0.43f, 0.0f), noise_tex, repeat_samp);
    float x_5 = _e7 - _e12;
    float _e18 = noise_x(v_33 + metal::mkfloat2(0.0f, 0.43f), noise_tex, repeat_samp);
    float _e23 = noise_x(v_33 - metal::mkfloat2(0.0f, 0.43f), noise_tex, repeat_samp);
    float y_7 = _e18 - _e23;
    return metal::mkfloat2(x_5, y_7);
}

metal::float3 night_scene_x(
    Surface s_20,
    metal::float3 p_59,
    metal::float3 n_26,
    float fp_16,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 c_22 = {};
    metal::float3 lit_1 = {};
    metal::float3 sky = {};
    float k_8 = metal::rint(s_20.paint.w);
    float _e8 = sat_x(n_26.y);
    metal::float4 _e13 = g.pavement.inner[0];
    metal::float2 q_23 = p_59.xz - _e13.xy;
    bool airport = (metal::abs(q_23.x + 150.0f) < 584.0f) && (metal::abs(q_23.y) < 1792.0f);
    metal::float3 ambient_2 = metal::mkfloat3(0.022f, 0.046f, 0.104f) * (0.54f + (0.46f * _e8));
    float _e37 = city_halo_x(p_59.xz);
    metal::float3 warm_2 = metal::mkfloat3(0.137f, 0.057f, 0.014f) * _e37;
    c_22 = s_20.paint.xyz;
    if (s_20.part < 0.5f) {
        if (p_59.y > SNOW_START) {
            metal::float4 _e54 = g.eye;
            metal::float3 _e59 = night_rock_x(p_59, n_26, metal::normalize(_e54.xyz - s_20.p), g, noise_tex, repeat_samp);
            return _e59;
        }
        metal::float3 _e60 = ridge_color_x(p_59, n_26, g, noise_tex, repeat_samp);
        if (airport && (p_59.y > 20.0f)) {
            metal::float3 _e67 = runway_x(_e60, q_23, 0.5f, 0.0f, fp_16, g, noise_tex, repeat_samp);
            float _e72 = gear_contact_x(s_20.p, g);
            metal::float3 _e74 = field_light_x(q_23, fp_16, g);
            return (((_e67 * ambient_2) * 0.6f) * _e72) + _e74;
        }
        metal::float3 _e76 = city_floor_x(_e60, p_59, fp_16, g, noise_tex, repeat_samp, blocks, _buffer_sizes);
        return _e76 * (ambient_2 + (warm_2 * 0.25f));
    }
    if ((s_20.part == 3.5f) && (k_8 == 51.0f)) {
        float _e97 = g.eye.w;
        float _e102 = noise_x((p_59.xz * 0.53f) + metal::mkfloat2(_e97 * 0.28f), noise_tex, repeat_samp);
        return metal::mkfloat3(0.004f, 0.103f, 0.139f) * (0.88f + (0.44f * _e102));
    }
    if ((s_20.part == 3.5f) && (k_8 == 52.0f)) {
        float _e125 = g.eye.w;
        float _e130 = noise_x((p_59.xz + metal::mkfloat2(p_59.y)) - metal::mkfloat2(_e125 * 3.0f), noise_tex, repeat_samp);
        return metal::mkfloat3(0.132f, 0.44f, 0.53f) * (0.75f + (0.58f * _e130));
    }
    if ((s_20.part == 4.0f) && (k_8 == 2.0f)) {
        float _e148 = g.pavement.inner[0].w;
        float end_4 = metal::abs(q_23.y) - _e148;
        float _e153 = g.eye.w;
        float chase = metal::fract((_e153 * 1.7f) + (end_4 / 420.0f));
        float flash_1 = (end_4 > 450.0f) ? (1.0f - metal::smoothstep(0.045f, 0.16f, metal::abs(chase - 0.5f))) : 0.0f;
        metal::float4 _e176 = g.eye;
        float incoming = metal::smoothstep(0.0f, 0.4f, metal::normalize(_e176.xyz - s_20.p).z * metal::sign(q_23.y));
        metal::float3 _e186 = c_22;
        return _e186 * (0.038f + (incoming * (0.96f + (3.5f * flash_1))));
    }
    if (((s_20.part == 4.0f) || ((s_20.part == 3.5f) && (k_8 == 47.0f))) || ((s_20.part >= 90.0f) && (k_8 == 4.0f))) {
        metal::float3 _e215 = c_22;
        return (airport ? 1.12f : 4.6f) * _e215;
    }
    if ((s_20.part == 7.0f) || ((s_20.part == 3.5f) && (k_8 == 31.0f))) {
        metal::float4 _e229 = g.eye;
        metal::float3 eye_9 = metal::normalize(_e229.xyz - s_20.p);
        metal::float2 _e235 = marine_drift_x(g);
        metal::float2 _e242 = gradient_x((p_59.xz + (_e235 * 0.06f)) / metal::mkfloat2(470.0f), noise_tex, repeat_samp);
        metal::float2 ripple_1 = _e242 * 0.048f;
        metal::float3 normal_4 = metal::normalize(((n_26.y >= 0.0f) ? n_26 : -(n_26)) + metal::mkfloat3(ripple_1.x, 0.0f, ripple_1.y));
        metal::float3 ray_11 = metal::reflect(-(eye_9), normal_4);
        float _e259 = sat_x(metal::dot(eye_9, normal_4));
        metal::float3 _e260 = moon_water_x(ray_11, _e259, g, noise_tex, repeat_samp, twilight_map);
        metal::float4 _e264 = g.eye;
        float range_1 = metal::length(s_20.p - _e264.xyz);
        float _e271 = g.optics.x;
        float _e277 = g.origin.w;
        if ((((_e271 < 0.5f) || (_e277 > 0.5f)) || (range_1 >= 2200.0f)) || (ray_11.y <= 0.0f)) {
            return _e260;
        }
        float strength = (0.14f + (0.68f * metal::pow(1.0f - _e259, 3.0f))) * (1.0f - metal::smoothstep(1200.0f, 2200.0f, range_1));
        CityHit _e308 = city_ray_x(p_59 + metal::mkfloat3(0.0f, 0.05f, 0.0f), ray_11, 850.0f, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e308.d >= 850.0f) {
            metal::float3 _e312 = street_lux_x(p_59, normal_4, blocks, _buffer_sizes);
            return _e260 + ((_e312 * strength) * 0.23f);
        }
        metal::float3 q_24 = p_59 + (ray_11 * _e308.d);
        metal::float3 _e328 = room_light_x(q_24, _e308.face, metal::max(fp_16, _e308.d * 0.002f), false, false, true, noise_tex, repeat_samp);
        metal::float3 _e330 = street_lux_x(q_24, _e308.face, blocks, _buffer_sizes);
        metal::float3 glow_1 = _e330 + (_e328 * (((_e308.color.w >= 0.0f) && (metal::abs(_e308.face.y) < 0.5f)) ? 0.68f : 0.0f));
        return metal::mix(_e260, (_e260 * 0.28f) + glow_1, strength * (1.0f - metal::smoothstep(550.0f, 850.0f, _e308.d)));
    }
    if (s_20.part == 3.5f) {
        if ((k_8 >= 24.0f) && (k_8 <= 28.0f)) {
            float _e370 = c_22.z;
            float _e378 = c_22.z;
            bool avenue_1 = ((k_8 == 24.0f) || ((k_8 == 27.0f) && (_e370 >= 4.5f))) || ((k_8 == 28.0f) && (_e378 > 14.5f));
            float _e386 = c_22.z;
            bool riverwalk = (k_8 == 27.0f) && (metal::abs(_e386 - 8.5f) < 0.01f);
            float pitch_5 = riverwalk ? 62.0f : (avenue_1 ? 31.0f : 93.0f);
            float dx_3 = metal::abs(metal::fract((s_20.paint.x / pitch_5) + (riverwalk ? 0.0f : 0.5f)) - 0.5f) * pitch_5;
            float dy_2 = riverwalk ? (s_20.paint.y + 3.39f) : (metal::abs(s_20.paint.y) - (s_20.paint.z * 0.43f));
            float pool_1 = metal::exp2(-0.023f * ((dx_3 * dx_3) + (dy_2 * dy_2)));
            metal::float3 _e429 = c_22;
            metal::float3 _e430 = district_road_x(k_8, _e429, p_59, fp_16, noise_tex, repeat_samp);
            metal::float3 _e434 = street_lux_x(p_59, n_26, blocks, _buffer_sizes);
            float _e448 = c_22.z;
            return (((_e430 * ambient_2) * 0.3f) + (_e434 * 0.63f)) + ((metal::mkfloat3(0.94f, 0.387f, 0.104f) * (0.003f + (0.046f * pool_1))) * (0.68f + (metal::min(_e448, 18.0f) * 0.021f)));
        }
        if (airport && ((k_8 == 48.0f) || (k_8 == 46.0f))) {
            float _e466 = noise_x(p_59.xz * 0.058f, noise_tex, repeat_samp);
            metal::float3 _e467 = c_22;
            return ((_e467 * ambient_2) * 0.54f) + ((metal::mkfloat3(0.019f, 0.009f, 0.003f) * _e466) * _e466);
        }
    }
    if (((s_20.part == 3.5f) && (k_8 >= 61.0f)) && (k_8 <= 65.0f)) {
        if (k_8 == 63.0f) {
            metal::float3 _e493 = c_22;
            return metal::mkfloat3(0.36f, 0.208f, 0.102f) + (0.08f * _e493);
        }
        if (k_8 == 64.0f) {
            float edge_10 = metal::abs(p_59.x - 1917.0f);
            float _e505 = sq_x(edge_10 - 24.0f);
            float aisle = metal::exp2(-0.004f * _e505) * (1.0f - metal::smoothstep(-2040.0f, -2010.0f, p_59.z));
            metal::float3 _e516 = c_22;
            return _e516 * ((metal::mkfloat3(0.021f, 0.037f, 0.071f) * (0.5f + (0.7f * _e8))) + (metal::mkfloat3(0.14f, 0.078f, 0.032f) * aisle));
        }
        if ((k_8 == 62.0f) || (k_8 == 65.0f)) {
            metal::float2 q0_ = p_59.xz - metal::mkfloat2(1625.0f, -3720.0f);
            float row_1 = metal::clamp(metal::rint(((q0_.y * 29.0f) - (4.4f * q0_.x)) / 1364.8f), 0.0f, 3.0f);
            float col_2 = metal::clamp(metal::rint((q0_.x + (7.0f * row_1)) / 29.0f), 0.0f, 1.0f);
            metal::float2 local_5 = q0_ - metal::mkfloat2((29.0f * col_2) - (7.0f * row_1), (46.0f * row_1) + (4.4f * col_2));
            metal::float2 d_15 = metal::abs(metal::mkfloat2(metal::dot(local_5, metal::mkfloat2(0.988f, 0.1544f)), metal::dot(local_5, metal::mkfloat2(-0.1544f, 0.988f))));
            float _e591 = sq_x(d_15.x - 6.0f);
            float _e597 = sq_x(d_15.y - 9.0f);
            float spill = metal::exp2((-0.008f * _e591) - (0.007f * _e597));
            float edge_11 = 1.0f - metal::smoothstep(16.0f, 28.0f, metal::max(d_15.x, d_15.y));
            metal::float3 lux = (metal::mkfloat3(0.36f, 0.391f, 0.416f) * (0.1f + (0.9f * spill))) * edge_11;
            metal::float3 _e620 = c_22;
            metal::float3 _e626 = lamp_irradiance_x(p_59, n_26, false, blocks, _buffer_sizes);
            metal::float3 _e627 = c_22;
            return (_e620 * (lux + (ambient_2 * 0.12f))) + (_e626 * _e627);
        }
        float theta_2 = metal::atan2(p_59.x - 1484.0f, p_59.z + 2975.0f);
        float _e646 = sq_x(metal::sin(theta_2 * 12.0f));
        float graze = ((0.12f + (0.16f * (1.0f - _e8))) + (0.19f * _e646)) * (1.0f - (0.83f * metal::smoothstep(52.0f, 83.0f, p_59.y)));
        metal::float3 _e659 = c_22;
        return (_e659 * graze) * metal::mkfloat3(1.0f, 0.812f, 0.6f);
    }
    bool glass_4 = (s_20.part == 3.5f) && ((((k_8 == 32.0f) || (k_8 == 37.0f)) || (k_8 == 49.0f)) || (k_8 == 59.0f));
    bool block_2 = (s_20.part == 3.5f) && (((k_8 >= 1.0f) && (k_8 <= 5.0f)) || ((k_8 >= 54.0f) && (k_8 <= 58.0f)));
    bool terminal_1 = (s_20.part == 8.0f) && airport;
    lit_1 = ambient_2 + ((warm_2 * (0.5f + (0.42f * (1.0f - _e8)))) * (1.0f - metal::smoothstep(45.0f, 209.0f, p_59.y)));
    if (airport) {
        bool east = q_23.x > 0.0f;
        float row_2 = east ? ((p_59.z > 6200.0f) ? 7040.0f : 4910.0f) : 5517.0f;
        float last = (east && (p_59.z > 6200.0f)) ? 5.0f : 4.0f;
        float dz_4 = p_59.z - (row_2 + (64.0f * metal::clamp(metal::rint((p_59.z - row_2) / 64.0f), 0.0f, last)));
        float dx_4 = p_59.x - (east ? 1357.0f : 602.0f);
        float pool_2 = metal::exp2(((-0.0016f * dx_4) * dx_4) - ((0.0031f * dz_4) * dz_4)) * (1.0f - metal::smoothstep(2.0f, 10.0f, p_59.y - 24.0f));
        sky = ambient_2 * 0.64f;
        if ((s_20.part == 1.0f) && (n_26.y > 0.9f)) {
            float _e779 = gear_contact_x(s_20.p, g);
            metal::float3 _e780 = sky;
            sky = _e780 * _e779;
        }
        metal::float3 _e782 = sky;
        lit_1 = (_e782 + metal::mkfloat3(0.017f, 0.012f, 0.007f)) + (metal::mkfloat3(0.127f, 0.076f, 0.033f) * pool_2);
    }
    if (!(airport) && ((s_20.part == 3.5f) || (s_20.part == 1.0f))) {
        bool wall_3 = (metal::abs(n_26.y) < 0.7f) && !(glass_4);
        bool masonry_1 = wall_3 && ((block_2 || (s_20.part == 1.0f)) || ((k_8 >= 38.0f) && (k_8 <= 41.0f)));
        metal::float3 _e824 = lamp_irradiance_x(p_59, n_26, masonry_1, blocks, _buffer_sizes);
        lit_1 = metal::mkfloat3(0.0004f, 0.00066f, 0.0011f) + (_e824 * (wall_3 ? 1.78f : 1.0f));
    }
    if ((metal::abs(n_26.y) < 0.67f) && (((glass_4 || block_2) || terminal_1) || (s_20.part == 1.0f))) {
        if (((s_20.part == 3.5f) && (k_8 >= 54.0f)) && (k_8 <= 59.0f)) {
            metal::float3 _e850 = kovik_rooms_x(k_8, p_59, n_26, fp_16, noise_tex, repeat_samp);
            metal::float3 _e851 = c_22;
            metal::float3 _e852 = lit_1;
            return _e850 + (_e851 * ((0.64f * _e852) + (0.14f * ambient_2)));
        }
        bool ordinary_2 = (s_20.part == 1.0f) || ((s_20.part == 3.5f) && ((k_8 == 49.0f) || ((s_20.paint.w - k_8) > 0.125f)));
        metal::float3 _e877 = room_light_x(p_59, n_26, fp_16, glass_4 || terminal_1, terminal_1, ordinary_2, noise_tex, repeat_samp);
        metal::float3 _e882 = c_22;
        metal::float3 _e883 = lit_1;
        return (_e877 * (airport ? 0.39f : 1.0f)) + ((_e882 * _e883) * 0.64f);
    }
    metal::float3 _e888 = c_22;
    metal::float3 _e889 = lit_1;
    return (_e888 * _e889) * (1.0f - (0.32f * s_20.occlusion.y));
}

metal::float4 hills_x(
    Surface s_21,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 rock = {};
    float direct_1 = 0.0f;
    float cloud = 1.0f;
    metal::float3 n_32 = metal::normalize(s_21.n);
    metal::float3 p_70 = s_21.local;
    metal::float4 _e8 = g.pavement.inner[0];
    metal::float2 q_25 = metal::mkfloat3(p_70).xz - _e8.xy;
    bool airport_1 = ((metal::abs(q_25.x + 150.0f) < 710.0f) && (metal::abs(q_25.y) < 2210.0f)) && (s_21.local[1] > 20.0f);
    metal::float3 _e28 = metal::fwidth(s_21.local);
    float footprint = metal::max(0.01f, metal::length(_e28));
    bool _e31 = at_night_x(g);
    if (_e31) {
        if (airport_1 || metal::all(metal::abs(metal::mkfloat3(p_70).xz - metal::mkfloat2(2496.0f, -3072.0f)) < metal::mkfloat2(2048.0f, 2560.0f))) {
            metal::float3 _e44 = night_scene_x(s_21, p_70, n_32, footprint, g, noise_tex, repeat_samp, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
            metal::float3 _e46 = fog_x(_e44, s_21.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e47 = tonemap_x(_e46);
            return _e47;
        }
        metal::float4 _e50 = g.eye;
        metal::float3 _e55 = night_rock_x(p_70, n_32, metal::normalize(_e50.xyz - s_21.p), g, noise_tex, repeat_samp);
        metal::float3 _e57 = fog_x(_e55, s_21.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e58 = tonemap_x(_e57);
        return _e58;
    }
    metal::float3 _e59 = ridge_color_x(p_70, n_32, g, noise_tex, repeat_samp);
    metal::float3 _e60 = city_floor_x(_e59, p_70, footprint, g, noise_tex, repeat_samp, blocks, _buffer_sizes);
    rock = _e60;
    if (airport_1) {
        metal::float3 _e62 = rock;
        metal::float4 _e67 = g.eye;
        metal::float3 _e71 = runway_x(_e62, q_25, 0.5f, metal::length(s_21.p - _e67.xyz), footprint, g, noise_tex, repeat_samp);
        rock = _e71;
    }
    bool _e72 = no_direct_sun_x(g);
    if (!(_e72)) {
        metal::float4 _e80 = g.sun;
        float _e83 = sat_x(metal::dot(n_32, _e80.xyz));
        direct_1 = _e83 * (1.0f - (0.97f * s_21.paint.w));
        metal::float4 _e96 = g.sun;
        float _e106 = g.sun.y;
        float _e113 = noise_x((metal::mkfloat3(p_70).xz + ((_e96.xz * (2600.0f - s_21.local[1])) / metal::mkfloat2(metal::max(0.02f, _e106)))) * 0.0005f, noise_tex, repeat_samp);
        cloud = 1.0f - (0.52f * metal::smoothstep(0.42f, 0.72f, _e113));
    }
    float _e119 = twilight_x(g);
    metal::float3 _e120 = rock;
    metal::float3 _e128 = sunColor_x(g);
    float _e129 = direct_1;
    float _e135 = cloud;
    metal::float3 _e138 = late_fill_x(g);
    float _e150 = direct_1;
    metal::float3 lit_8 = (_e120 * (1.0f - (s_21.paint.w * 0.2f))) * ((_e128 * ((_e129 * (1.19f + (0.64f * _e119))) * _e135)) + (((_e138 * metal::mkfloat3(0.184f, 0.225f, 0.266f)) * (0.67f + (0.33f * n_32.y))) * (1.0f - (_e119 * (_e72 ? 0.24f : (0.51f - (0.31f * _e150)))))));
    metal::float3 _e164 = fog_x(lit_8, s_21.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e165 = tonemap_x(_e164);
    return _e165;
}

float wash_phase_x(
    metal::float2 xz_4,
    float t_5,
    float lake,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e9 = noise_x(xz_4 * 0.038f, noise_tex, repeat_samp);
    float _e15 = noise_x(xz_4 * 0.115f, noise_tex, repeat_samp);
    return ((t_5 * metal::mix(0.294f, 0.412f, lake)) + (_e9 * 0.81f)) + (_e15 * 0.24f);
}

float shore_wash_x(
    metal::float2 xz_5,
    float depth_1,
    float dist_11,
    float lake_1,
    float grain,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float d_16 = metal::max(0.0f, depth_1) * metal::mix(1.0f, 1.85f, lake_1);
    float reach_9 = 1.0f - metal::smoothstep(1.5f, 7.6f, d_16);
    float fine_1 = 1.0f - metal::smoothstep(95.0f, 530.0f, dist_11);
    float _e24 = g.eye.w;
    float _e25 = wash_phase_x(xz_5, _e24, lake_1, noise_tex, repeat_samp);
    float crest = _e25 + (d_16 * 0.367f);
    float _e37 = g.eye.w;
    float _e40 = noise_x((xz_5 * 0.38f) + (metal::mkfloat2(0.21f, -0.32f) * _e37), noise_tex, repeat_samp);
    float lip_1 = metal::abs(metal::fract((crest + (0.21f * (_e40 - 0.5f))) + (0.08f * (grain - 0.5f))) - 0.5f);
    float head = 1.0f - metal::smoothstep(0.03f, 0.15f, lip_1);
    float back_1 = 1.0f - metal::smoothstep(0.09f, 0.36f, lip_1);
    float _e73 = g.eye.w;
    float _e76 = noise_x((xz_5 * 1.96f) + (metal::mkfloat2(0.56f, -0.64f) * _e73), noise_tex, repeat_samp);
    float streak = metal::smoothstep(0.33f, 0.68f, ((0.43f * _e40) + (0.32f * grain)) + (0.25f * _e76));
    float churn = ((1.0f - metal::smoothstep(0.2f, 1.75f, d_16)) * (0.09f + (0.4f * streak))) * (0.43f + (0.57f * _e40));
    float _e127 = sat_x(((churn + (reach_9 * metal::mix(0.25f * streak, (head * (0.18f + (0.88f * streak))) + ((back_1 * streak) * 0.48f), fine_1))) * (1.0f - metal::smoothstep(810.0f, 1960.0f, dist_11))) * metal::mix(1.0f, 0.92f, lake_1));
    return _e127;
}

metal::float3 surface_swell_x(
    metal::float2 xz_6,
    const Globals& g
) {
    float _e4 = g.eye.w;
    metal::float3 _e5 = swell_x(xz_6, _e4);
    bool _e9 = period_has_x(PERIOD_STRONG_WAVES, g);
    return _e5 * (_e9 ? 1.38f : 1.0f);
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
            metal::float3 _e2249 = fog_x((_e2234 * (0.86f + (0.18f * ripple_2))) + (metal::mkfloat3(0.11f) * metal::pow(metal::max(0.0f, ripple_2), 9.0f)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2250 = tonemap_x(_e2249);
            return F1Surface { _e2250, true };
        }
        if (s_22.paint.w == 52.0f) {
            float _e2260 = g.eye.w;
            float _e2267 = noise3__x((p_72 * 0.93f) - metal::mkfloat3(0.0f, 4.1f * _e2260, 0.0f), noise_tex, repeat_samp);
            metal::float3 _e2268 = c_23;
            metal::float3 _e2275 = fog_x(_e2268 * (0.55f + (1.1f * _e2267)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2276 = tonemap_x(_e2275);
            return F1Surface { _e2276, true };
        }
        if ((s_22.paint.w == 47.0f) || (s_22.paint.w == 53.0f)) {
            metal::float3 _e2286 = c_23;
            float _e2294 = g.sun.w;
            metal::float3 _e2299 = fog_x(_e2286 * metal::mix(4.2f, 0.79f, metal::smoothstep(0.24f, 0.79f, _e2294)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2300 = tonemap_x(_e2299);
            return F1Surface { _e2300, true };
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
            metal::float3 _e2333 = fog_x(soft + (_e2322 * (0.34f + (0.12f * _e2325))), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2334 = tonemap_x(_e2333);
            return F1Surface { _e2334, true };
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
            metal::float3 _e2523 = fog_x(_e2521, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2524 = tonemap_x(_e2523);
            return F1Surface { _e2524, true };
        }
        if (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f)) {
            metal::float3 _e2387 = c_23;
            metal::float3 _e2388 = n_27;
            metal::float3 _e2389 = wall_finish_x((material_1 == 64.0f) ? 39.0f : s_22.paint.w, _e2387, p_72, _e2388, footprint_1, noise_tex, repeat_samp);
            metal::float3 _e2390 = n_27;
            float _e2391 = vis_3;
            metal::float3 _e2394 = c_23;
            metal::float3 _e2395 = land_radiance_x(_e2389, p_72, _e2390, dist_16, light_5 * _e2391, s_22.part, _e2394, g, height_tex);
            metal::float3 _e2404 = fog_x(_e2395 * (1.0f - (0.18f * s_22.occlusion.y)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2405 = tonemap_x(_e2404);
            return F1Surface { _e2405, true };
        }
        if ((material_1 >= 54.0f) && (material_1 <= 60.0f)) {
            metal::float3 _e2343 = c_23;
            metal::float3 _e2344 = n_27;
            float _e2345 = vis_3;
            metal::float3 _e2347 = kovik_surface_x(material_1, _e2343, p_72, _e2344, dist_16, footprint_1, light_5 * _e2345, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
            metal::float3 _e2349 = fog_x(_e2347, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2350 = tonemap_x(_e2349);
            return F1Surface { _e2350, true };
        }
        if (((material_1 == 32.0f) || (material_1 == 37.0f)) || (material_1 == 63.0f)) {
            metal::float3 _e2359 = n_27;
            metal::float3 _e2360 = c_23;
            float _e2361 = vis_3;
            metal::float3 _e2365 = facade_glass_x(p_72, _e2359, _e2360, light_5 * _e2361, footprint_1, material_1 == 37.0f, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
            metal::float3 _e2367 = fog_x(_e2365, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2368 = tonemap_x(_e2367);
            return F1Surface { _e2368, true };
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
        metal::float3 _e2571 = fog_x(_e2569, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e2572 = tonemap_x(_e2571);
        return F1Surface { _e2572, true };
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
    if (_e60) {
        metal::float3 _e61 = n_27;
        metal::float3 _e62 = night_scene_x(s_22, p_72, _e61, footprint_1, g, noise_tex, repeat_samp, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
        metal::float3 _e64 = fog_x(_e62, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e65 = tonemap_x(_e64);
        return _e65;
    }
    metal::float4 _e70 = g.pavement.inner[0];
    metal::float2 runway_q = p_72.xz - _e70.xy;
    bool airport_2 = (metal::abs(runway_q.x + 150.0f) < 710.0f) && (metal::abs(runway_q.y) < 2210.0f);
    if ((base_5 && (dist_16 >= 5180.0f)) && !(airport_2)) {
        metal::float4 _e89 = hills_x(s_22, g, noise_tex, repeat_samp, twilight_map, sky_volume, nativeScene, surfaceColors, blocks, _buffer_sizes);
        return _e89;
    }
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
    if (s_22.part == 7.0f) {
        float _e242 = g.eye.w;
        metal::float3 _e263 = packet_x(p_72.xz, _e242, metal::mkfloat4(0.106f, 0.069f, 0.043f, 0.026f), metal::mkfloat4(0.198f, 0.276f, 0.236f, 0.406f), metal::mkfloat4(-0.144f, -0.118f, -0.279f, 0.082f), metal::mkfloat4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat_x(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y);
        metal::float2 current = (metal::mkfloat2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24f);
        metal::float2 advect = (current * (phase_3 - 0.5f)) * 4.16667f;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5f) - 0.5f)) * 4.16667f;
        float weight_1 = metal::abs((phase_3 * 2.0f) - 1.0f);
        float _e315 = noise_x((p_72.xz - advect) * 0.115f, noise_tex, repeat_samp);
        float _e320 = noise_x((p_72.xz - next) * 0.115f, noise_tex, repeat_samp);
        float stream = metal::mix(_e315, _e320, weight_1);
        float _e329 = g.eye.w;
        metal::float2 _e335 = gradient_x((p_72.xz + (metal::mkfloat2(-0.31f, 0.24f) * _e329)) / metal::mkfloat2(298.0f), noise_tex, repeat_samp);
        metal::float2 _e340 = rotate_x(p_72.xz, 1.6f);
        float _e347 = g.eye.w;
        metal::float2 _e353 = gradient_x((_e340 + (metal::mkfloat2(0.27f, -0.11f) * _e347)) / metal::mkfloat2(95.0f), noise_tex, repeat_samp);
        metal::float2 micro = (_e335 * 0.14f) + (_e353 * 0.052f);
        metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, _e266)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist_16));
        bool _e378 = period_has_x(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62f, 1.0f, _e266) : 1.0f;
        bool _e394 = period_has_x(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist_16)))) : 1.0f;
        metal::float3 slopes = ((metal::mkfloat3(-(_e263.y), 0.0f, -(_e263.z)) * metal::mix(0.42f, 0.85f, _e266)) * jitter) + metal::mkfloat3(ripples.x, 0.0f, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0f) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = bed_x(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat_x(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02f, 0.45f, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::mkfloat3(0.33f, 0.155f, 0.147f), metal::mkfloat3(0.64f, 0.39f, 0.44f), sediment));
        metal::float3 bottom_1 = metal::mix(metal::mkfloat3(0.172f, 0.157f, 0.118f), metal::mkfloat3(0.113f, 0.112f, 0.085f), sediment);
        metal::float3 scatter_1 = metal::mix(metal::mkfloat3(0.009f, 0.033f, 0.046f), metal::mkfloat3(0.015f, 0.039f, 0.038f), sediment);
        float _e496 = twilight_x(g);
        metal::float3 fill_2 = metal::mix(metal::mkfloat3(1.0f), metal::mkfloat3(0.61f, 0.48f, 0.63f), _e496);
        bool _e504 = period_has_x(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::mkfloat3(0.7f, 0.34f, 0.62f) : fill_2);
        float _e516 = noise_x((p_72.xz * 0.087f) + (0.08f * metal::mkfloat2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        float _e524 = noise_x((p_72.xz - advect) * metal::mkfloat2(0.31f, 0.135f), noise_tex, repeat_samp);
        float _e531 = noise_x((p_72.xz - next) * metal::mkfloat2(0.31f, 0.135f), noise_tex, repeat_samp);
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        float _e547 = noise_x((p_72.xz * 0.54f) + metal::mkfloat2(_e263.x), noise_tex, repeat_samp);
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547));
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4)))));
        float grazing_1 = 1.0f - _e447;
        float fresnel_3 = (0.046f + (0.83f * metal::pow(grazing_1, 4.0f))) * (1.0f - (0.58f * rapid));
        bool _e608 = period_has_x(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::mkfloat3(0.5f, 0.36f, 0.51f);
        }
        bool _e614 = period_has_x(PERIOD_COAST_SPRAY, g);
        if (((_e614 && (_e266 < 0.95f)) && (depth_4 < 4.2f)) && (dist_16 < 1960.0f)) {
            float _e624 = foam_1;
            float _e627 = shore_wash_x(p_72.xz, depth_4, dist_16, 1.0f, braid, g, noise_tex, repeat_samp);
            foam_1 = metal::max(_e624, _e627 * (1.0f - _e266));
        }
        float _e634 = vis_3;
        float _e636 = sat_x(light_5 * _e634);
        float _e638 = vis_3;
        float _e640 = water_light_x(light_5 * _e638);
        bool _e642 = period_has_x(PERIOD_LIT_WATER, g);
        float exposure_4 = _e90 ? 1.0f : (_e642 ? _e640 : metal::mix(0.65f, 1.0f, _e636));
        bool _e649 = period_has_x(PERIOD_LIT_WATER, g);
        float _e652 = vis_3;
        float _e654 = sat_x(light_5 * _e652);
        float shade_lake = metal::mix(_e649 ? 0.24f : 0.46f, 1.0f, _e654);
        metal::float3 _e656 = water_radiance_x(p_72, mirror_ray, dist_16, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        metal::float3 shore = _e656 * metal::mix(1.0f, exposure_4, 0.14f + (0.6f * rapid));
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::mkfloat2(-7936.0f, 4912.0f));
        float pier = metal::min(metal::max(foot_3.x - 18.0f, foot_3.y - 4.0f), metal::max(foot_3.x - 2.5f, metal::abs(p_72.z - 4948.0f) - 32.0f));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
        metal::float2 mooring = p_72.xz - metal::mkfloat2(-7936.0f + (4.8f * (pitch_6 - 2.5f)), 4905.2f);
        float hull = metal::length(mooring * metal::mkfloat2(1.04f, 0.41f));
        float hull_ao = 0.44f + (0.56f * metal::smoothstep(0.32f, 1.39f, hull + (0.42f * _e263.x)));
        float contact_2 = (0.64f + (0.36f * metal::smoothstep(-1.0f, 2.56f, pier + (0.53f * _e263.x)))) * hull_ao;
        metal::float3 lake_2 = metal::mix((floor * (0.95f + (0.1f * braid))) * shade_lake, shore, fresnel_3) * contact_2;
        metal::float4 _e747 = g.sun;
        float _e750 = sat_x(metal::dot(mirror_ray, _e747.xyz));
        float _e758 = vis_3;
        bool _e761 = period_has_x(PERIOD_LIT_WATER, g);
        float rim_3 = (metal::pow(_e750, 465.0f) * 0.93f) * (_e761 ? metal::smoothstep(0.04f, 0.45f, _e758) : 1.0f);
        metal::float3 _e764 = sunColor_x(g);
        float _e767 = vis_3;
        metal::float3 _e770 = froth_color;
        float _e772 = foam_1;
        surface = metal::mix(lake_2 + (((rim_3 * _e764) * light_5) * _e767), _e770 * shade_lake, _e772);
        if (s_22.paint.w > 0.5f) {
            float plunge = metal::smoothstep(0.52f, 2.5f, s_22.paint.y) * metal::smoothstep(0.14f, 0.7f, _e266);
            bool east_1 = p_72.x > 7300.0f;
            bool upper_2 = p_72.z < -5700.0f;
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::mkfloat2(3276.0f, -4989.0f) : (east_1 ? metal::mkfloat2(9048.0f, -4722.0f) : (upper_2 ? metal::mkfloat2(5071.0f, -7345.0f) : metal::mkfloat2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::mkfloat2(0.9f, 0.436f) : (east_1 ? metal::mkfloat2(0.841f, 0.541f) : (upper_2 ? metal::mkfloat2(0.982f, 0.189f) : metal::mkfloat2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3__x((p_72 * 0.04f) + metal::mkfloat3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat_x(s_22.paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise_x(metal::mkfloat2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise_x(metal::mkfloat2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise_x(metal::mkfloat2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::mkfloat3(0.037f, 0.144f, 0.165f), metal::mkfloat3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::mkfloat3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853);
            float _e975 = g.eye.w;
            float _e980 = noise_x((p_72.xz * 0.16f) + metal::mkfloat2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f)));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::mkfloat3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset_x(g);
        if (_e1007 && (s_22.paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::mkfloat3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface;
        metal::float3 _e1021 = fog_x(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap_x(_e1021);
        return _e1022;
    } else {
        if (s_22.part < 0.5f) {
            metal::float4 _e1030 = g.pavement.inner[0];
            if (metal::all(metal::abs(runway_q) < _e1030.zw)) {
                float _e1039 = noise_x(p_72.xz * 0.84f, noise_tex, repeat_samp);
                metal::float3 _e1040 = runway_x(metal::mkfloat3(0.0f), runway_q, _e1039, dist_16, footprint_1, g, noise_tex, repeat_samp);
                c_23 = _e1040;
                if (dist_16 < 380.0f) {
                    float _e1046 = noise_x(p_72.xz * 3.31f, noise_tex, repeat_samp);
                    metal::float3 _e1051 = c_23;
                    c_23 = _e1051 * (0.92f + (_e1046 * 0.16f));
                }
                float _e1059 = vis_3;
                vis_3 = _e1059 * (1.0f - (0.97f * s_22.paint.w));
                metal::float3 _e1061 = c_23;
                metal::float3 _e1062 = n_27;
                float _e1063 = vis_3;
                float _e1068 = jet_1;
                float _e1070 = gear_contact_x(s_22.p, g);
                metal::float3 _e1071 = ground_radiance_x(_e1061, p_72, _e1062, dist_16, light_5 * _e1063, s_22.part, s_22.paint.xyz, _e1068, _e1070, g, height_tex);
                metal::float3 _e1073 = fog_x(_e1071, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                metal::float4 _e1074 = tonemap_x(_e1073);
                return _e1074;
            }
            float _e1088 = fbm_x((p_72.xz + metal::mkfloat2(p_72.y * 0.21f, p_72.y * 0.14f)) * 0.026f, noise_tex, repeat_samp);
            float _e1092 = n_27.y;
            float rock_3 = metal::smoothstep(0.196f, 0.517f, (1.0f - _e1092) + (0.16f * _e1088));
            float _e1102 = fbm_x(p_72.xz * 0.0031f, noise_tex, repeat_samp);
            metal::float3 fields = metal::mix(metal::mkfloat3(0.067f, 0.133f, 0.047f), metal::mkfloat3(0.36f, 0.32f, 0.137f), _e1102 * _e1102);
            c_23 = metal::mix(fields, metal::mkfloat3(0.013f, 0.066f, 0.042f), metal::smoothstep(0.46f, 0.66f, (_e1088 * 0.41f) + (_e1102 * 0.59f)));
            metal::float3 _e1126 = c_23;
            c_23 = metal::mix(_e1126, metal::mkfloat3(0.148f, 0.136f, 0.115f) * (0.53f + (_e1088 * 0.97f)), rock_3);
            metal::float3 _e1146 = c_23;
            c_23 = metal::mix(metal::mkfloat3(0.61f, 0.467f, 0.261f) * (0.79f + (0.26f * _e1088)), _e1146, metal::smoothstep(0.55f, 5.8f, p_72.y + (2.0f * _e1102)));
            float _e1173 = fbm_x(metal::mkfloat2((p_72.x * 0.031f) + (p_72.z * 0.026f), (p_72.y * 0.064f) + (metal::sin(p_72.z * 0.004f) * 0.66f)), noise_tex, repeat_samp);
            float _e1186 = fbm_x(metal::mkfloat2((p_72.z + (p_72.x * 0.67f)) * 0.018f, (p_72.y * 0.009f) + _e1102), noise_tex, repeat_samp);
            float _e1204 = fbm_x(metal::mkfloat2((p_72.x - p_72.z) * 0.02f, ((p_72.y + (p_72.x * 0.037f)) + (p_72.z * 0.17f)) * 0.151f), noise_tex, repeat_samp);
            metal::float3 _e1212 = c_23;
            c_23 = _e1212 * ((0.4f + (_e1088 * 0.45f)) + (_e1173 * 0.27f));
            metal::float3 _e1223 = c_23;
            c_23 = _e1223 * metal::mix(1.0f, (0.49f + (_e1186 * 0.52f)) + (_e1204 * 0.44f), rock_3);
            float _e1228 = n_27.y;
            float grove = ((1.0f - metal::smoothstep(0.31f, 0.58f, 1.0f - _e1228)) * metal::smoothstep(15.0f, 100.0f, p_72.y)) * (1.0f - metal::smoothstep(760.0f, 1190.0f, p_72.y));
            metal::float3 _e1246 = c_23;
            float _e1254 = noise_x(p_72.xz * 0.25f, noise_tex, repeat_samp);
            c_23 = metal::mix(_e1246, metal::mkfloat3(0.013f, 0.067f, 0.034f) * (0.48f + (_e1254 * 0.91f)), grove * metal::smoothstep(0.32f, 0.65f, _e1102));
            float _e1283 = fbm_x(metal::mkfloat2((((p_72.x * 0.75f) - p_72.z) * 0.0065f) + (_e1102 * 0.82f), (p_72.y + (p_72.z * 0.26f)) * 0.019f), noise_tex, repeat_samp);
            float _e1289 = noise_x((p_72.xz * 0.134f) + metal::mkfloat2(_e1102), noise_tex, repeat_samp);
            float _e1293 = noise_x(p_72.xz * 0.284f, noise_tex, repeat_samp);
            float canopy = _e1289 + (0.39f * _e1293);
            float local_7 = metal::mix(1.0f, 0.32f + (0.99f * canopy), grove);
            metal::float3 _e1313 = c_23;
            c_23 = _e1313 * ((local_7 * (0.75f + (0.43f * _e1283))) * (0.88f + (0.22f * _e1186)));
            metal::float3 _e1315 = crags_x(p_72, footprint_1, noise_tex, repeat_samp);
            metal::float3 outcrop = _e1315 * ((0.61f + (0.57f * _e1283)) + (0.35f * _e1088));
            metal::float3 _e1324 = c_23;
            c_23 = metal::mix(_e1324, outcrop, (0.84f * rock_3) * (1.0f - metal::smoothstep(890.0f, 1270.0f, (p_72.y - (400.0f * rock_3)) + ((_e1088 - 0.5f) * 262.0f))));
            metal::float3 _e1351 = c_23;
            c_23 = _e1351 * (1.0f - ((0.19f * metal::smoothstep(0.42f, 0.76f, _e1173)) * rock_3));
            if (p_72.y > SNOW_START) {
                metal::float3 _e1356 = n_27;
                metal::float4 _e1357 = snowpack_x(p_72, _e1356, _e1088, noise_tex, repeat_samp);
                metal::float3 _e1358 = c_23;
                c_23 = metal::mix(_e1358, _e1357.xyz, _e1357.w);
                exposed = 1.0f - _e1357.w;
            }
            float _e1365 = exposed;
            if ((rock_3 * _e1365) > 0.001f) {
                metal::float3 _e1369 = n_27;
                metal::float3 _e1370 = n_27;
                metal::float3 _e1371 = rock_face_x(p_72, _e1370, footprint_1, noise_tex, repeat_samp);
                float _e1372 = exposed;
                n_27 = metal::normalize(metal::mix(_e1369, _e1371, rock_3 * _e1372));
            }
            float _e1382 = vis_3;
            vis_3 = _e1382 * (1.0f - (0.97f * s_22.paint.w));
            metal::float3 _e1390 = c_23;
            c_23 = _e1390 * (1.0f - (0.2f * s_22.paint.w));
            float _e1395 = noise_x(p_72.xz * 0.72f, noise_tex, repeat_samp);
            float _e1399 = noise_x(p_72.xz * 0.121f, noise_tex, repeat_samp);
            float wetline = (p_72.y + (0.54f * _e1395)) + (0.71f * _e1399);
            if ((p_72.y > 690.0f) && (p_72.y < 1292.0f)) {
                bool west = (((p_72.x + 6800.0f) * (p_72.x + 6800.0f)) + ((p_72.z - 4340.0f) * (p_72.z - 4340.0f))) < 8317440.0f;
                bool east_2 = (((p_72.x - 8920.0f) * (p_72.x - 8920.0f)) + ((p_72.z + 7930.0f) * (p_72.z + 7930.0f))) < 7182400.0f;
                if (west || east_2) {
                    float h_10 = p_72.y - (west ? 738.0f : 1264.0f);
                    float rim_4 = (metal::smoothstep(-1.0f, 0.3f, h_10) * (1.0f - metal::smoothstep(0.75f, 6.8f, h_10 + (_e1399 * 2.0f)))) * 0.88f;
                    metal::float3 gravel = metal::mix(metal::mkfloat3(0.14f, 0.127f, 0.095f), metal::mkfloat3(0.32f, 0.285f, 0.216f), _e1395);
                    metal::float3 _e1477 = c_23;
                    c_23 = metal::mix(_e1477, gravel * (0.55f + (0.45f * metal::smoothstep(0.2f, 2.1f, h_10))), rim_4);
                }
            }
            float tide = (1.0f - metal::smoothstep(1.0f, 2.48f, wetline)) * metal::smoothstep(-2.5f, 0.0f, p_72.y);
            metal::float3 _e1501 = c_23;
            c_23 = _e1501 * (1.0f - (tide * 0.47f));
            if ((p_72.y < 5.9f) && (dist_16 < 740.0f)) {
                float beach = 1.0f - metal::smoothstep(1.9f, 5.9f, p_72.y);
                metal::float2 _e1517 = rotate_x(p_72.xz, 0.61f);
                metal::float2 dunes = _e1517 * metal::mkfloat2(0.57f, 2.29f);
                float _e1528 = noise_x(dunes * 0.077f, noise_tex, repeat_samp);
                float dune = metal::sin((dunes.y + (4.07f * _e1399)) + (_e1528 * 6.42f));
                float _e1536 = noise_x(p_72.xz * 7.25f, noise_tex, repeat_samp);
                float close = 1.0f - metal::smoothstep(0.08f, 0.41f, footprint_1);
                float grain_4 = ((0.28f * (_e1536 - 0.5f)) - (0.33f * metal::smoothstep(0.83f, 0.97f, _e1536))) * close;
                float line_1 = 0.16f * metal::smoothstep(0.66f, 0.81f, _e1395);
                metal::float3 _e1576 = c_23;
                c_23 = _e1576 * (1.0f + ((beach * ((((0.064f * dune) + grain_4) + (0.14f * (_e1399 - 0.5f))) - line_1)) * (1.0f - metal::smoothstep(430.0f, 740.0f, dist_16))));
                metal::float3 _e1584 = c_23;
                c_23 = _e1584 + ((metal::mkfloat3(0.004f, 0.012f, 0.02f) * beach) * tide);
            }
            float _e1589 = n_27.y;
            float flats = (metal::smoothstep(0.68f, 0.95f, _e1589) * metal::smoothstep(2.0f, 8.0f, p_72.y)) * (1.0f - metal::smoothstep(670.0f, 1010.0f, p_72.y));
            metal::float2 _e1605 = rotate_x(p_72.xz, 0.417f);
            float _e1612 = noise_x((_e1605 * metal::mkfloat2(0.064f, 0.48f)) + metal::mkfloat2(_e1283), noise_tex, repeat_samp);
            float _e1619 = noise_x((_e1605 * 0.109f) + metal::mkfloat2(_e1399 * 0.24f), noise_tex, repeat_samp);
            float _e1624 = noise_x(_e1605 * metal::mkfloat2(0.61f, 1.31f), noise_tex, repeat_samp);
            float fieldWear = metal::smoothstep(0.43f, 0.8f, ((0.41f * _e1102) + (0.35f * _e1619)) + (0.24f * _e1399));
            metal::float3 turf = metal::mix(metal::mkfloat3(0.041f, 0.088f, 0.034f), metal::mkfloat3(0.252f, 0.2f, 0.091f), fieldWear);
            metal::float3 _e1645 = c_23;
            c_23 = metal::mix(_e1645, turf, (0.42f * flats) * (1.0f - (0.72f * grove)));
            metal::float3 _e1683 = c_23;
            c_23 = _e1683 * (1.0f + (flats * (((0.34f * (_e1619 - 0.5f)) + ((0.23f * (_e1612 - 0.5f)) * (1.0f - metal::smoothstep(0.6f, 2.2f, footprint_1)))) + ((0.24f * (_e1624 - 0.5f)) * (1.0f - metal::smoothstep(0.18f, 0.8f, footprint_1))))));
            metal::float3 _e1685 = street_contact_x(p_72, dist_16, blocks, _buffer_sizes);
            metal::float3 _e1686 = c_23;
            metal::float3 _e1687 = n_27;
            metal::float3 _e1688 = neighbourhood_x(_e1686, p_72, footprint_1, _e1687, noise_tex, repeat_samp);
            c_23 = _e1688;
            float _e1692 = n_27.y;
            float lotMask = metal::smoothstep(0.87f, 0.98f, _e1692) * metal::smoothstep(1.3f, 3.5f, p_72.y);
            metal::float3 _e1699 = c_23;
            c_23 = metal::mix(_e1699, metal::mkfloat3(0.029f, 0.086f, 0.024f) * (0.66f + (0.72f * _e1619)), (_e1685.z * lotMask) * 0.93f);
            if (_e1685.y > 0.0f) {
                metal::float2 slab_2 = p_72.xz / metal::mkfloat2(3.6f);
                metal::float2 joint_6 = metal::abs(metal::fract(slab_2) - metal::mkfloat2(0.5f)) * 3.6f;
                float cut_2 = (1.0f - metal::smoothstep(0.009f, 0.024f + (footprint_1 * 0.45f), metal::min(joint_6.x, joint_6.y))) * (1.0f - metal::smoothstep(0.05f, 0.47f, footprint_1));
                float _e1753 = noise_x(metal::floor(slab_2 + metal::mkfloat2(0.5f)), noise_tex, repeat_samp);
                metal::float3 cement = metal::mkfloat3(0.272f, 0.264f, 0.244f) * (((0.73f + (0.18f * _e1753)) + (0.32f * _e1624)) - (0.29f * cut_2));
                metal::float3 _e1765 = c_23;
                c_23 = metal::mix(_e1765, cement, _e1685.y * lotMask);
            }
            metal::float3 _e1769 = c_23;
            metal::float3 _e1770 = city_floor_x(_e1769, p_72, footprint_1, g, noise_tex, repeat_samp, blocks, _buffer_sizes);
            c_23 = _e1770 * _e1685.x;
            metal::float3 _e1773 = c_23;
            metal::float3 _e1774 = n_27;
            metal::float3 _e1775 = resort_sand_x(_e1773, p_72, _e1774, noise_tex, repeat_samp);
            c_23 = _e1775;
            metal::float3 _e1776 = c_23;
            metal::float4 _e1781 = g.pavement.inner[0];
            float _e1787 = noise_x(p_72.xz * 0.84f, noise_tex, repeat_samp);
            metal::float3 _e1788 = runway_x(_e1776, p_72.xz - _e1781.xy, _e1787, dist_16, footprint_1, g, noise_tex, repeat_samp);
            c_23 = _e1788;
            if (dist_16 < 380.0f) {
                float _e1794 = noise_x(p_72.xz * 3.31f, noise_tex, repeat_samp);
                metal::float3 _e1799 = c_23;
                c_23 = _e1799 * (0.92f + (_e1794 * 0.16f));
            }
            if ((dist_16 > 2170.0f) && !(airport_2)) {
                metal::float3 _e1805 = c_23;
                metal::float3 _e1806 = n_27;
                float _e1807 = vis_3;
                metal::float3 _e1812 = land_radiance_x(_e1805, p_72, _e1806, dist_16, light_5 * _e1807, s_22.part, s_22.paint.xyz, g, height_tex);
                metal::float3 _e1814 = fog_x(_e1812, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                metal::float4 _e1815 = tonemap_x(_e1814);
                metal::float4 _e1816 = hills_x(s_22, g, noise_tex, repeat_samp, twilight_map, sky_volume, nativeScene, surfaceColors, blocks, _buffer_sizes);
                return metal::mix(_e1815, _e1816, metal::smoothstep(3290.0f, 5180.0f, dist_16));
            }
        } else {
            if (s_22.part >= 90.0f) {
                metal::float4 _e1827 = g.eye;
                metal::float3 _e1831 = n_27;
                metal::float3 _e1833 = sky_from_x(p_72, metal::reflect(metal::normalize(s_22.p - _e1827.xyz), _e1831), g, noise_tex, repeat_samp, twilight_map);
                if (s_22.paint.w == 4.0f) {
                    metal::float3 _e1838 = c_23;
                    metal::float3 _e1842 = fog_x(_e1838 * 2.5f, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                    metal::float4 _e1843 = tonemap_x(_e1842);
                    return _e1843;
                }
                if (s_22.paint.w == 3.0f) {
                    metal::float3 _e1848 = c_23;
                    c_23 = (0.42f * _e1848) + (0.61f * _e1833);
                }
                if (s_22.paint.w == 2.0f) {
                    metal::float3 _e1858 = c_23;
                    c_23 = metal::mix(_e1858, _e1833, 0.29f);
                }
                metal::float4 _e1864 = g.eye;
                metal::float3 _e1868 = n_27;
                metal::float3 glint = metal::reflect(metal::normalize(s_22.p - _e1864.xyz), _e1868);
                metal::float4 _e1873 = g.eye;
                metal::float3 _e1877 = n_27;
                float facing_1 = 1.0f - metal::abs(metal::dot(metal::normalize(s_22.p - _e1873.xyz), _e1877));
                metal::float4 _e1884 = g.sun;
                float _e1887 = sat_x(metal::dot(glint, _e1884.xyz));
                float _e1892 = vis_3;
                float coat_1 = (metal::pow(_e1887, 93.0f) * 0.79f) * _e1892;
                metal::float3 _e1894 = c_23;
                metal::float3 _e1902 = sunColor_x(g);
                c_23 = metal::mix(_e1894, _e1833, 0.037f + (((0.137f * facing_1) * facing_1) * facing_1)) + (coat_1 * _e1902);
                float _e1908 = noise_x(p_72.xz * 3.7f, noise_tex, repeat_samp);
                metal::float3 _e1913 = c_23;
                c_23 = _e1913 * (0.965f + (0.062f * _e1908));
            } else {
                if (s_22.part == 88.0f) {
                    metal::float4 _e1921 = g.eye;
                    metal::float3 v_34 = metal::normalize(s_22.p - _e1921.xyz);
                    metal::float3 _e1925 = n_27;
                    metal::float3 _e1927 = sky_from_x(p_72, metal::reflect(v_34, _e1925), g, noise_tex, repeat_samp, twilight_map);
                    float _e1929 = c_23.z;
                    float _e1931 = c_23.x;
                    if (_e1929 > (_e1931 + 0.06f)) {
                        metal::float3 _e1935 = n_27;
                        float _e1940 = sat_x(1.0f - metal::abs(metal::dot(v_34, _e1935)));
                        float tint_5 = 0.24f + (0.53f * metal::pow(_e1940, 4.0f));
                        float band_4 = 1.0f - metal::smoothstep(0.06f, 0.23f, metal::abs(metal::fract((p_72.x + p_72.z) * 0.72f) - 0.5f));
                        metal::float3 _e1961 = c_23;
                        c_23 = metal::mix(_e1961, _e1927, tint_5) * (0.77f + (0.24f * band_4));
                    } else {
                        metal::float3 _e1970 = c_23;
                        c_23 = _e1970 + (0.071f * _e1927);
                    }
                } else {
                    if (s_22.part == 87.0f) {
                        metal::float4 _e1978 = g.eye;
                        metal::float3 _e1982 = n_27;
                        float _e1985 = sat_x(metal::abs(metal::dot(metal::normalize(s_22.p - _e1978.xyz), _e1982)));
                        float rim_5 = metal::pow(1.0f - _e1985, 3.0f);
                        metal::float3 _e1992 = horizon_x(g);
                        metal::float3 _e1994 = c_23;
                        c_23 = _e1994 + ((0.13f * rim_5) * _e1992);
                    } else {
                        if (s_22.part == 86.0f) {
                            float shelf_1 = s_22.paint.w;
                            float _e2007 = noise3__x((p_72 * 0.416f) + metal::mkfloat3(shelf_1 * 5.0f), noise_tex, repeat_samp);
                            float _e2015 = noise3__x((p_72 * metal::mkfloat3(0.95f, 3.0f, 1.4f)) + metal::mkfloat3(_e2007), noise_tex, repeat_samp);
                            float _e2018 = noise3__x(p_72 * 5.1f, noise_tex, repeat_samp);
                            float _e2022 = n_27.y;
                            float _e2023 = sat_x(_e2022);
                            float moss = metal::smoothstep(0.63f, 0.98f, _e2015 + (0.25f * _e2023)) * metal::smoothstep(0.67f, 1.7f, p_72.y);
                            metal::float3 _e2034 = surface_swell_x(p_72.xz, g);
                            float _e2043 = noise_x(p_72.xz * 0.71f, noise_tex, repeat_samp);
                            float waterline = ((_e2034.x * 0.36f) + 0.63f) + (0.32f * _e2043);
                            float damp = 1.0f - metal::smoothstep(waterline - 0.19f, waterline + 0.55f, p_72.y);
                            metal::float3 lichen = metal::mkfloat3(0.203f, 0.227f, 0.06f) * (0.56f + (0.51f * _e2018));
                            float mica = ((0.66f + (0.38f * _e2007)) + (0.35f * (_e2015 - 0.5f))) + (0.17f * _e2018);
                            metal::float3 _e2076 = c_23;
                            c_23 = metal::mix(_e2076 * mica, lichen, moss * 0.49f);
                            metal::float4 _e2084 = g.eye;
                            metal::float3 _e2088 = n_27;
                            metal::float4 _e2092 = g.sun;
                            float _e2095 = sat_x(metal::dot(metal::reflect(metal::normalize(s_22.p - _e2084.xyz), _e2088), _e2092.xyz));
                            float spec = metal::pow(_e2095, 57.0f);
                            metal::float3 _e2098 = c_23;
                            metal::float3 _e2099 = c_23;
                            metal::float3 _e2107 = sunColor_x(g);
                            float _e2111 = vis_3;
                            c_23 = metal::mix(_e2098, ((_e2099 * 0.54f) + metal::mkfloat3(0.01f, 0.026f, 0.026f)) + (((_e2107 * 0.37f) * spec) * _e2111), damp);
                        } else {
                            if (s_22.part == 85.0f) {
                                metal::float2 line_2 = metal::mkfloat2(metal::dot(p_72.xz, metal::mkfloat2(0.487f, 0.81f)), p_72.y);
                                float wood_2 = 1.0f - metal::smoothstep(0.005f, 0.028f + footprint_1, metal::abs(metal::fract(line_2.y * 6.0f) - 0.5f));
                                float _e2145 = noise_x(metal::mkfloat2(line_2.x * 1.45f, line_2.y * 22.0f), noise_tex, repeat_samp);
                                float _e2149 = noise_x(p_72.xz * 0.33f, noise_tex, repeat_samp);
                                metal::float3 _e2166 = c_23;
                                c_23 = _e2166 * (((0.76f + (0.26f * _e2149)) + (0.22f * _e2145)) - ((0.23f * wood_2) * (1.0f - metal::smoothstep(0.021f, 0.22f, footprint_1))));
                                float _e2169 = n_27.y;
                                if ((_e2169 > 0.87f) && (p_72.x < -7800.0f)) {
                                    metal::float2 boards = metal::mkfloat2(p_72.x, p_72.z) * metal::mkfloat2(0.415f, 4.7f);
                                    metal::float2 gaps = metal::abs(metal::fract(boards) - metal::mkfloat2(0.5f));
                                    float _e2192 = curb_line_x(gaps.y, 0.063f, footprint_1 * 4.7f);
                                    float _e2194 = noise_x(metal::floor(boards), noise_tex, repeat_samp);
                                    metal::float3 _e2202 = c_23;
                                    c_23 = _e2202 * ((0.819f + (0.3f * _e2194)) - (0.23f * _e2192));
                                }
                            } else {
                                if (s_22.part == 3.5f) {
                                    const F1Surface valueF1 = f1_forward_x(s_22, p_72, n_27, dist_16, footprint_1, light_5, vis_3, c_23, g, noise_tex, repeat_samp, height_tex, twilight_map, sky_volume, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, _buffer_sizes);
                                    if (valueF1.complete) { return valueF1.color; }
                                    c_23 = valueF1.color.xyz;
                                } else {
                                    float _e2577 = n_27.y;
                                    if ((s_22.part < 1.5f) && (_e2577 < 0.7f)) {
                                        float k_10 = s_22.paint.w;
                                        float _e2585 = n_27.z;
                                        float _e2587 = n_27.x;
                                        metal::float2 uv_26 = metal::mkfloat2(metal::dot(p_72.xz, metal::normalize(metal::mkfloat2(_e2585, -(_e2587)) + metal::mkfloat2(0.00001f))) * (0.254f + (0.09f * k_10)), p_72.y * 0.292f);
                                        metal::float2 brick_1 = metal::abs(metal::fract(uv_26) - metal::mkfloat2(0.5f));
                                        float radius_4 = metal::clamp(footprint_1 * 0.127f, 0.003f, 0.35f);
                                        metal::float2 mask_5 = metal::mkfloat2(1.0f) - metal::smoothstep(metal::mkfloat2(0.416f, 0.32f) - metal::mkfloat2(radius_4), metal::mkfloat2(0.416f, 0.32f) + metal::mkfloat2(radius_4), brick_1);
                                        float blur_2 = metal::smoothstep(0.92f, 4.3f, footprint_1);
                                        float glazing_1 = (k_10 > 0.69f) ? 0.39f : 0.73f;
                                        float window_1 = metal::mix(mask_5.x * mask_5.y, glazing_1, blur_2);
                                        metal::float4 _e2643 = g.eye;
                                        metal::float3 view_2 = metal::normalize(s_22.p - _e2643.xyz);
                                        metal::float3 _e2647 = n_27;
                                        metal::float3 paneRay = metal::reflect(view_2, _e2647);
                                        if (window_1 > 0.0f) {
                                            metal::float3 _e2654 = n_27;
                                            float _e2655 = vis_3;
                                            metal::float3 _e2657 = n_27;
                                            metal::float4 _e2660 = g.sun;
                                            float _e2663 = sat_x(metal::dot(_e2657, _e2660.xyz));
                                            metal::float3 _e2665 = window_sky_x(p_72, paneRay, (light_5 * _e2655) * _e2663, g, noise_tex, repeat_samp, twilight_map);
                                            metal::float3 _e2666 = city_reflection_x(p_72, _e2654, paneRay, footprint_1, _e2665, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
                                            reflectedSky = _e2666;
                                        }
                                        metal::float3 _e2671 = reflectedSky;
                                        float _e2679 = noise_x(metal::floor(uv_26), noise_tex, repeat_samp);
                                        metal::float3 paneColor = (metal::mkfloat3(0.022f, 0.052f, 0.079f) + (_e2671 * (0.086f + (0.11f * k_10)))) + metal::mkfloat3(0.082f * metal::mix(_e2679, 0.5f, blur_2));
                                        float stripe_1 = 1.0f - metal::smoothstep(0.19f, 0.22f, metal::abs(metal::fract((p_72.y * 0.028f) + k_10) - 0.5f));
                                        metal::float3 _e2699 = c_23;
                                        c_23 = (metal::mix(_e2699, paneColor, window_1) * (0.8f + (0.2f * metal::smoothstep(8.0f, 62.0f, p_72.y)))) * (1.0f - (0.153f * stripe_1));
                                        if (k_10 < 0.21f) {
                                            metal::float3 _e2721 = c_23;
                                            c_23 = _e2721 * metal::mkfloat3(1.38f, 0.88f, 0.71f);
                                        }
                                    } else {
                                        if (s_22.part == 1.0f) {
                                            float _e2727 = slab_finish_x(p_72.xz, footprint_1, noise_tex, repeat_samp);
                                            metal::float3 _e2728 = c_23;
                                            c_23 = _e2728 * _e2727;
                                            if (((p_72.z < 8300.0f) && (p_72.z > 4200.0f)) && (metal::abs(p_72.x - 1010.0f) < 506.0f)) {
                                                float _e2747 = noise_x(p_72.xz * 0.49f, noise_tex, repeat_samp);
                                                float _e2752 = noise_x(metal::floor(p_72.xz * 0.25f), noise_tex, repeat_samp);
                                                float stains = metal::smoothstep(0.57f, 0.84f, (_e2747 * 0.61f) + (_e2752 * 0.39f));
                                                float tire_1 = metal::length((p_72.xz - metal::mkfloat2(1316.0f, 6436.0f)) * metal::mkfloat2(0.92f, 1.0f));
                                                float _e2777 = curb_line_x(metal::abs(tire_1 - 26.0f) - 0.98f, 0.171f, footprint_1);
                                                float turn = _e2777 * (1.0f - metal::smoothstep(0.19f, 1.06f, footprint_1));
                                                float apron_ao = metal::smoothstep(6.0f, 27.0f, metal::length((p_72.xz - metal::mkfloat2(1314.5f, 6425.0f)) * metal::mkfloat2(0.77f, 1.45f)));
                                                metal::float3 _e2812 = c_23;
                                                c_23 = _e2812 * ((((0.938f + (0.118f * _e2752)) - (0.235f * stains)) - (0.175f * turn)) * (0.76f + (0.24f * apron_ao)));
                                            }
                                        } else {
                                            if (s_22.part == 8.0f) {
                                                metal::float2 plane = metal::mkfloat2(p_72.x + p_72.z, p_72.y);
                                                metal::float2 pane = metal::fract(plane * metal::mkfloat2(0.374f, 0.323f));
                                                float edge_12 = metal::min(metal::abs(pane.x - 0.5f), metal::abs(pane.y - 0.5f));
                                                float trim = (1.0f - metal::smoothstep(0.012f, 0.043f, edge_12)) * (1.0f - metal::smoothstep(0.43f, 1.7f, footprint_1));
                                                metal::float3 _e2847 = n_27;
                                                metal::float3 _e2848 = c_23;
                                                float _e2849 = vis_3;
                                                metal::float3 _e2852 = facade_glass_x(p_72, _e2847, _e2848, light_5 * _e2849, footprint_1, false, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
                                                metal::float4 _e2856 = g.eye;
                                                metal::float3 ray_14 = metal::normalize(s_22.p - _e2856.xyz);
                                                metal::float3 _e2860 = n_27;
                                                float _e2863 = sat_x(metal::abs(metal::dot(ray_14, _e2860)));
                                                float oblique = 1.0f - _e2863;
                                                metal::float2 parallax = plane - (metal::mkfloat2(ray_14.x + ray_14.z, ray_14.y) * 1.46f);
                                                metal::float2 room_1 = metal::floor(parallax * metal::mkfloat2(0.078f, 0.233f));
                                                float _e2884 = noise_x(room_1 + metal::mkfloat2(1.7f), noise_tex, repeat_samp);
                                                float blinds = metal::smoothstep(0.27f, 0.76f, _e2884);
                                                float shade_6 = metal::fract(parallax.y * 0.233f);
                                                metal::float3 inside = metal::mix(metal::mkfloat3(0.022f, 0.044f, 0.058f), metal::mkfloat3(0.198f, 0.161f, 0.12f), blinds) * (0.51f + (0.47f * shade_6));
                                                float _e2910 = g.sun.w;
                                                float lamps_1 = metal::smoothstep(0.82f, 0.965f, shade_6) * (0.16f + (0.84f * (1.0f - _e2910)));
                                                c_23 = metal::mix(inside + (metal::mkfloat3(0.63f, 0.415f, 0.179f) * lamps_1), _e2852, 0.64f + (0.36f * oblique));
                                                metal::float3 _e2929 = c_23;
                                                c_23 = metal::mix(_e2929, metal::mkfloat3(0.174f, 0.219f, 0.241f), trim);
                                                metal::float3 _e2935 = c_23;
                                                metal::float3 _e2937 = fog_x(_e2935, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                                metal::float4 _e2938 = tonemap_x(_e2937);
                                                return _e2938;
                                            } else {
                                                if (s_22.part == 9.0f) {
                                                    float corrugation = metal::cos((p_72.x + p_72.z) * 15.6f) * (1.0f - metal::smoothstep(0.125f, 0.46f, footprint_1));
                                                    float reveal = metal::abs(metal::fract(p_72.y * 0.338f) - 0.5f);
                                                    float _e2970 = noise_x(metal::mkfloat2((p_72.x + p_72.z) * 0.45f, p_72.y * 0.04f), noise_tex, repeat_samp);
                                                    float _e2977 = noise_x(p_72.xz * 0.39f, noise_tex, repeat_samp);
                                                    float runoff = metal::smoothstep(0.62f, 0.91f, _e2970) * (0.19f + (0.18f * _e2977));
                                                    metal::float3 _e3006 = c_23;
                                                    c_23 = _e3006 * (((1.0f - runoff) * (0.95f + (0.076f * corrugation))) * (1.0f - ((0.205f * (1.0f - metal::smoothstep(0.012f, 0.037f, reveal))) * (1.0f - metal::smoothstep(0.32f, 2.0f, footprint_1)))));
                                                } else {
                                                    if (s_22.part == 4.0f) {
                                                        float _e3014 = g.sun.w;
                                                        metal::float3 _e3025 = fog_x((1.71f + (0.99f * (1.0f - _e3014))) * s_22.paint.xyz, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                                        metal::float4 _e3026 = tonemap_x(_e3025);
                                                        return _e3026;
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    if (landing_1) {
        float _e3030 = gear_contact_x(s_22.p, g);
        contact_1 = _e3030;
    }
    metal::float3 _e3031 = c_23;
    metal::float3 _e3032 = n_27;
    float _e3033 = vis_3;
    float _e3038 = jet_1;
    float _e3039 = contact_1;
    metal::float3 _e3040 = ground_radiance_x(_e3031, p_72, _e3032, dist_16, light_5 * _e3033, s_22.part, s_22.paint.xyz, _e3038, _e3039, g, height_tex);
    metal::float3 lit_9 = _e3040 * (1.0f - (0.18f * (base_5 ? 0.0f : s_22.occlusion.y)));
    metal::float3 _e3051 = fog_x(lit_9, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e3052 = tonemap_x(_e3051);
    return _e3052;
}
#define ARM_LIGHT(s, n, fp) x2_landscape_x(s, n, fp, g, noise_tex, repeat_samp, height_tex, twilight_map, shadow_tex, shadow_sampler, sky_volume, district_depth, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, leafDepth, _buffer_sizes)
inline facade_fsOutput arm_resolve(X2Screen v, X2G60 q, X2_RESOURCES) {
    const Surface s = { v.pos, q.a.xyz, q.c.xyz, metal::mkfloat4(q.c.w, q.d, q.b.w), q.b.xyz, 3.5f, metal::mkfloat2(0.0f) };
    return facade_fsOutput { ARM_LIGHT(s, q.c.xyz, q.a.w) };
}
metal::float3 packet_f(
    metal::float2 p_1,
    float t_1,
    metal::float4 amplitude,
    metal::float4 kx,
    metal::float4 kz,
    metal::float4 phase
) {
    metal::float4 theta = (((kx * p_1.x) + (kz * p_1.y)) - (metal::sqrt(9.81f * metal::sqrt((kx * kx) + (kz * kz))) * t_1)) + phase;
    metal::float4 s_23 = metal::sin(theta);
    metal::float4 d_5 = (amplitude * metal::cos(theta)) * (metal::mkfloat4(1.0f) + (0.44f * s_23));
    return metal::mkfloat3(metal::dot(amplitude, s_23 + (0.22f * ((s_23 * s_23) - metal::mkfloat4(0.5f)))), metal::dot(d_5, kx), metal::dot(d_5, kz));
}

metal::float3 swell_f(
    metal::float2 xz,
    float t_2
) {
    float u_3 = metal::dot(xz, metal::mkfloat2(0.009f, -0.018f)) + (0.114f * t_2);
    float v_21 = metal::dot(xz, metal::mkfloat2(0.029f, 0.013f)) - (0.193f * t_2);
    metal::float2 p_67 = xz + metal::mkfloat2((7.2f * metal::sin(u_3)) + (2.3f * metal::cos(v_21)), (4.8f * metal::sin(v_21)) - (5.3f * metal::cos(u_3)));
    metal::float3 _e52 = packet_f(p_67, t_2, metal::mkfloat4(0.382f, 0.222f, 0.153f, 0.091f), metal::mkfloat4(0.07f, 0.098f, 0.137f, 0.178f), metal::mkfloat4(0.032f, 0.027f, -0.024f, 0.115f), metal::mkfloat4(0.0f, 1.36f, 3.41f, 5.235f));
    metal::float3 _e73 = packet_f(p_67, t_2, metal::mkfloat4(0.041f, 0.037f, 0.026f, 0.018f), metal::mkfloat4(-0.066f, 0.24f, 0.169f, 0.045f), metal::mkfloat4(0.132f, 0.042f, -0.133f, 0.203f), metal::mkfloat4(4.68f, 1.1f, 2.65f, 3.92f));
    metal::float3 h = _e52 + _e73;
    float a_9 = ((7.2f * h.y) * metal::cos(u_3)) + ((5.3f * h.z) * metal::sin(u_3));
    float b_2 = ((4.8f * h.z) * metal::cos(v_21)) - ((2.3f * h.y) * metal::sin(v_21));
    return metal::mkfloat3(h.x, (h.y + (0.009f * a_9)) + (0.029f * b_2), (h.z - (0.018f * a_9)) + (0.013f * b_2)) * 2.2432432f;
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

float moon_strength_f(
    const Globals& g
) {
    float _e3 = g.climate.x;
    float _e6 = sat_f(_e3 * 0.76f);
    return 1.0f - (0.84f * _e6);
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

metal::float3 lamp_irradiance_f(
    metal::float3 p_27,
    metal::float3 n_6,
    bool wall,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    float pool = 0.0f;
    uint j = 0u;
    if ((!(wall) && (p_27.y > 100.0f)) || metal::any(metal::abs(p_27.xz) >= metal::mkfloat2(24576.0f))) {
        return metal::mkfloat3(0.0f);
    }
    metal::uint2 tile_1 = metal::cv<metal::uint2>((p_27.xz + metal::mkfloat2(24576.0f)) / metal::mkfloat2(64.0f));
    metal::float4 h_5 = blocks[tile_1.x + (768u * tile_1.y)];
    uint first = static_cast<uint>(h_5.x) + (3u * static_cast<uint>(h_5.y));
    uint count_3 = static_cast<uint>(metal::rint(metal::fract(h_5.y) * 256.0f));
    bool loop_init_5 = true;
    while(true) {
        if (!loop_init_5) {
            uint _e138 = j;
            j = _e138 + 1u;
        }
        loop_init_5 = false;
        uint _e50 = j;
        if (_e50 < count_3) {
        } else {
            break;
        }
        {
            uint _e53 = j;
            metal::float4 lamp_1 = blocks[first + _e53];
            metal::float3 delta_2 = lamp_1.xyz - p_27;
            if (wall) {
                float r2_ = metal::dot(delta_2.xz, delta_2.xz);
                if (r2_ >= 1156.0f) {
                    continue;
                }
                float _e71 = sat_f(metal::dot(n_6.xz, delta_2.xz) * metal::rsqrt(metal::max(0.01f, r2_)));
                float pole = lamp_1.y - lamp_1.w;
                float reach_7 = 4.0f * (pole + metal::min(12.0f, metal::sqrt(1156.0f - r2_)));
                float _e87 = sat_f((p_27.y - lamp_1.w) / reach_7);
                float fade = (1.0f - _e87) * (1.0f - metal::smoothstep(0.28f, 1.0f, _e87));
                float _e110 = pool;
                pool = _e110 + ((((_e71 * (1.0f - metal::smoothstep(225.0f, 1156.0f, r2_))) * fade) * 26.0f) / ((36.0f + r2_) + (pole * pole)));
                continue;
            }
            float d2_ = metal::dot(delta_2, delta_2);
            float _e118 = sat_f(metal::dot(n_6, delta_2) * metal::rsqrt(metal::max(0.01f, d2_)));
            float _e135 = pool;
            pool = _e135 + ((((_e118 * (1.0f - metal::smoothstep(225.0f, 1156.0f, d2_))) * metal::smoothstep(-12.0f, 1.0f, delta_2.y)) * 26.0f) / (36.0f + d2_));
        }
        LOOP_IS_BOUNDED
    }
    float _e140 = pool;
    return metal::min(_e140, 0.6f) * metal::mkfloat3(1.0f, 0.5f, 0.18f);
}

metal::float3 street_lux_f(
    metal::float3 p_28,
    metal::float3 n_7,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 _e3 = lamp_irradiance_f(p_28, n_7, false, blocks, _buffer_sizes);
    return _e3;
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

metal::float3 neighbourhood_f(
    metal::float3 c_18,
    metal::float3 p_38,
    float fp_3,
    metal::float3 n_10,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    if ((((p_38.x < 530.0f) || (p_38.x > 4100.0f)) || (p_38.z < -5440.0f)) || (p_38.z > 6770.0f)) {
        return c_18;
    }
    metal::float2 edge_4 = metal::abs((p_38.xz - metal::mkfloat2(2170.0f, -2410.0f)) / metal::mkfloat2(1560.0f, 2660.0f));
    float city = ((1.0f - metal::smoothstep(0.76f, 1.08f, metal::length(edge_4))) * metal::smoothstep(7.0f, 17.0f, p_38.y)) * (1.0f - metal::smoothstep(42.0f, 78.0f, p_38.y));
    float _e53 = noise_f(p_38.xz * 0.011f, noise_tex, repeat_samp);
    float _e56 = noise_f((p_38.xz * 0.053f) + metal::mkfloat2(_e53), noise_tex, repeat_samp);
    metal::float2 _e59 = rotate_f(p_38.xz, 0.73f);
    float _e64 = noise_f(_e59 * metal::mkfloat2(0.11f, 0.29f), noise_tex, repeat_samp);
    metal::float3 verge = metal::mix(metal::mkfloat3(0.032f, 0.071f, 0.026f), metal::mkfloat3(0.25f, 0.227f, 0.104f), metal::smoothstep(0.26f, 0.83f, (0.67f * _e56) + (0.33f * _e64)));
    metal::float2 park = (p_38.xz - metal::mkfloat2(2390.0f, -3220.0f)) / metal::mkfloat2(205.0f, 145.0f);
    float turfBlend = 1.0f - metal::smoothstep(0.99f, 1.19f, metal::length(park));
    metal::float3 ground = metal::mix(c_18, verge, city * 0.61f);
    if (turfBlend > 0.0f) {
        metal::float3 _e103 = park_turf_f(p_38.xz, noise_tex, repeat_samp);
        return metal::mix(ground, _e103, turfBlend);
    }
    return ground;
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
                metal::float3 _e632 = facade_glass_f(p_42, n_12, coating, light_1, fp_6, false, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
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

metal::float3 kovik_rooms_f(
    float k_4,
    metal::float3 p_44,
    metal::float3 n_14,
    float fp_8,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float4 _e4 = kovik_pane_f(k_4);
    float u_8 = metal::dot(p_44.xz, metal::normalize(metal::mkfloat2(n_14.z, -(n_14.x)) + metal::mkfloat2(0.00001f)));
    metal::float2 uv_20 = metal::mkfloat2(u_8, p_44.y - ((k_4 == 59.0f) ? 42.69f : 22.25f)) / _e4.xy;
    metal::float2 aa_2 = metal::clamp(metal::mkfloat2(0.47f * fp_8) / _e4.xy, metal::mkfloat2(0.008f), metal::mkfloat2(0.405f));
    metal::float2 f_7 = metal::abs(metal::fract(uv_20) - metal::mkfloat2(0.5f));
    metal::float2 cover_1 = metal::mkfloat2(1.0f) - metal::smoothstep(_e4.zw - aa_2, _e4.zw + aa_2, f_7);
    float mean = (4.0f * _e4.z) * _e4.w;
    float blur = metal::smoothstep(0.64f, 3.2f, fp_8);
    metal::float2 seed_2 = metal::floor(p_44.xz * 0.014f);
    float _e70 = noise_f(metal::floor(uv_20 * metal::mkfloat2((k_4 == 59.0f) ? 0.22f : 0.5f, 1.0f)) + seed_2, noise_tex, repeat_samp);
    float _e76 = noise_f(metal::floor(uv_20) + metal::mkfloat2(311.0f, 151.0f), noise_tex, repeat_samp);
    float level = metal::smoothstep(0.46f, 0.69f, (0.71f * _e70) + (0.29f * _e76));
    metal::float3 shade_4 = metal::mix(metal::mkfloat3(1.0f, 0.512f, 0.213f), metal::mkfloat3(0.52f, 0.72f, 1.0f), metal::smoothstep(0.48f, 0.86f, _e76) * ((k_4 >= 57.0f) ? 0.94f : 0.26f));
    float mask_2 = metal::mix(cover_1.x * cover_1.y, mean, blur);
    return (metal::mix(shade_4 * level, metal::mkfloat3(0.34f, 0.227f, 0.163f), blur) * mask_2) * metal::mix(1.04f, 0.21f, blur);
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

bool occupied_room_f(
    metal::float2 cell,
    metal::float2 group
) {
    uint seed_1 = {};
    metal::uint2 id_4 = metal::cv<metal::uint2>(metal::cv<metal::int2>(cell));
    metal::uint2 block_1 = metal::cv<metal::uint2>(metal::cv<metal::int2>(group));
    seed_1 = (((id_4.x * 2654435769u) ^ (id_4.y * 2246822507u)) ^ (block_1.x * 3266489909u)) ^ (block_1.y * 668265263u);
    uint _e22 = seed_1;
    uint _e23 = seed_1;
    seed_1 = (_e22 ^ (_e23 >> 16u)) * 2146121005u;
    uint _e29 = seed_1;
    uint _e30 = seed_1;
    seed_1 = (_e29 ^ (_e30 >> 15u)) * 2221713035u;
    uint _e36 = seed_1;
    uint _e37 = seed_1;
    return (_e36 ^ (_e37 >> 16u)) < 1717986918u;
}

metal::float3 room_light_f(
    metal::float3 p_49,
    metal::float3 n_18,
    float fp_10,
    bool glass_1,
    bool terminal,
    bool ordinary,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float u_10 = metal::dot(p_49.xz, metal::normalize(metal::mkfloat2(n_18.z, -(n_18.x)) + metal::mkfloat2(0.0001f)));
    metal::float2 uv_24 = metal::mkfloat2(u_10, p_49.y) / metal::mkfloat2(3.04f, 3.48f);
    metal::float2 group_2 = metal::floor(uv_24 * metal::mkfloat2(0.333f, 1.0f)) + metal::floor(p_49.xz * 0.012f);
    bool _e33 = occupied_room_f(metal::floor(uv_24), group_2);
    if (ordinary && !(_e33)) {
        return metal::mkfloat3(0.0f);
    }
    float _e41 = noise_f(group_2 + metal::mkfloat2(1.71f), noise_tex, repeat_samp);
    float _e47 = noise_f(metal::floor(uv_24) + metal::mkfloat2(81.0f, 41.0f), noise_tex, repeat_samp);
    float lit_6 = metal::smoothstep(0.51f, 0.76f, (0.61f * _e47) + (0.39f * _e41));
    metal::float3 shade_5 = metal::mix(metal::mkfloat3(1.0f, 0.438f, 0.129f), metal::mkfloat3(0.55f, 0.745f, 1.0f), metal::smoothstep(0.62f, 0.86f, _e41));
    metal::float2 frames_1 = metal::abs(metal::fract(uv_24) - metal::mkfloat2(0.5f));
    metal::float2 aperture_1 = terminal ? metal::mkfloat2(0.32f, 0.246f) : (glass_1 ? metal::mkfloat2(0.431f, 0.362f) : metal::mkfloat2(0.244f, 0.25f));
    float aa_4 = metal::clamp(0.16f * fp_10, 0.01f, 0.45f);
    metal::float2 edge_6 = metal::mkfloat2(1.0f) - metal::smoothstep(aperture_1 - metal::mkfloat2(aa_4), aperture_1 + metal::mkfloat2(aa_4), frames_1);
    float mask_4 = metal::mix(edge_6.x * edge_6.y, (4.0f * aperture_1.x) * aperture_1.y, metal::smoothstep(0.82f, 3.9f, fp_10));
    float power = terminal ? (0.116f + (0.4f * _e47)) : (lit_6 * metal::mix(1.88f, 0.63f, metal::smoothstep(0.71f, 3.4f, fp_10)));
    float _e125 = sat_f(fp_10 * 0.19f);
    return ((shade_5 * power) * mask_4) * (1.0f - (0.56f * _e125));
}

metal::float3 crags_f(
    metal::float3 p_51,
    float foot,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 t_9 = metal::mkfloat2((0.77f * p_51.x) - (0.64f * p_51.z), ((0.81f * p_51.y) + (0.17f * p_51.x)) + (0.072f * p_51.z));
    float _e29 = noise_f((p_51.xz * 0.011f) + metal::mkfloat2(p_51.y * 0.004f), noise_tex, repeat_samp);
    float warp = _e29 - 0.5f;
    metal::float2 q_21 = t_9 + metal::mkfloat2(warp * 14.0f, 5.0f * warp);
    float _e43 = noise3__f(p_51 * metal::mkfloat3(0.017f, 0.016f, 0.013f), noise_tex, repeat_samp);
    float _e48 = noise_f(q_21 * metal::mkfloat2(0.053f, 0.014f), noise_tex, repeat_samp);
    float joint_3 = (0.54f * _e48) + (0.46f * _e43);
    float gully = metal::abs(joint_3 - 0.44f);
    float _e68 = noise_f(metal::mkfloat2((q_21.x * 0.021f) + (joint_3 * 0.58f), (q_21.y * 0.087f) + warp), noise_tex, repeat_samp);
    float fold_2 = metal::abs(_e68 - 0.49f);
    float _e76 = noise3__f((p_51 * 0.098f) + metal::mkfloat3(warp), noise_tex, repeat_samp);
    float _e82 = noise3__f(p_51 * metal::mkfloat3(0.67f, 0.88f, 0.59f), noise_tex, repeat_samp);
    float cut_1 = metal::smoothstep(0.014f, 0.108f, gully);
    float stone_2 = ((0.72f + (0.34f * cut_1)) + (0.63f * (_e76 - 0.5f))) + (0.5f * (fold_2 - 0.21f));
    float _e110 = noise_f(metal::mkfloat2(0.096f * q_21.x, (0.37f * q_21.y) + (1.18f * _e76)), noise_tex, repeat_samp);
    float fine = 1.0f + ((1.0f - metal::smoothstep(0.7f, 6.0f, foot)) * ((0.59f * (_e110 - 0.5f)) + (0.34f * (_e82 - 0.5f))));
    float _e139 = noise3__f(p_51 * 0.0037f, noise_tex, repeat_samp);
    float bedrock = (((p_51.y + (0.26f * p_51.x)) - (0.11f * p_51.z)) + (75.0f * _e139)) + (13.0f * _e43);
    float _e155 = noise_f(metal::mkfloat2(0.049f * bedrock, (0.007f * q_21.x) + (_e43 * 0.25f)), noise_tex, repeat_samp);
    float _e164 = noise_f(metal::mkfloat2((q_21.x * 0.043f) + warp, 0.005f * p_51.y), noise_tex, repeat_samp);
    float splits = metal::abs(_e164 - 0.49f);
    metal::float3 patina_1 = metal::mix(metal::mkfloat3(0.087f, 0.105f, 0.126f), metal::mkfloat3(0.231f, 0.204f, 0.18f), metal::smoothstep(0.14f, 0.86f, ((0.37f * _e155) + (0.41f * joint_3)) + (0.22f * _e43)));
    float ledge = 1.0f - metal::smoothstep(0.03f, 0.12f, metal::abs(_e155 - 0.48f));
    return ((patina_1 * stone_2) * fine) * ((0.72f + (0.33f * metal::smoothstep(0.012f, 0.095f, splits))) + (0.1f * ledge));
}

metal::float4 snowpack_f(
    metal::float3 p_52,
    metal::float3 n_20,
    float variation,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e7 = noise3__f((p_52 * 0.036f) + metal::mkfloat3(variation), noise_tex, repeat_samp);
    float _e16 = noise_f((p_52.xz * 0.015f) + metal::mkfloat2(p_52.y * 0.026f), noise_tex, repeat_samp);
    float _e22 = noise3__f(p_52 * metal::mkfloat3(0.17f, 0.09f, 0.18f), noise_tex, repeat_samp);
    metal::float3 ice = metal::mix(metal::mkfloat3(0.407f, 0.524f, 0.642f), metal::mkfloat3(0.855f, 0.88f, 0.91f), metal::smoothstep(0.21f, 0.77f, (_e7 * 0.63f) + (_e16 * 0.37f)));
    float relief = 1.0f - ((0.34f * (1.0f - metal::smoothstep(0.1f, 0.62f, n_20.y))) * (0.46f + (0.54f * _e7)));
    float _e63 = snow_coverage_f(p_52.xz, p_52.y, noise_tex, repeat_samp);
    return metal::mkfloat4((ice * relief) * (0.94f + (0.14f * _e22)), _e63);
}

metal::float3 resort_sand_f(
    metal::float3 base,
    metal::float3 p_53,
    metal::float3 n_21,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    if (((((p_53.x < -805.0f) || (p_53.x > 429.0f)) || (p_53.z < -2410.0f)) || (p_53.z > -1210.0f)) || (p_53.y > 6.8f)) {
        return base;
    }
    float _e25 = noise_f(p_53.xz * 0.043f, noise_tex, repeat_samp);
    float _e29 = noise_f(p_53.xz * 0.121f, noise_tex, repeat_samp);
    float shelf = ((1.0f - metal::smoothstep(3.0f, 5.85f, (p_53.y + (1.33f * (_e25 - 0.5f))) + (0.64f * (_e29 - 0.5f)))) * metal::smoothstep(0.924f, 0.991f, n_21.y)) * metal::smoothstep(-0.42f, 0.36f, p_53.y);
    metal::float3 sand_1 = (metal::mkfloat3(0.74f, 0.56f, 0.33f) * ((0.77f + (0.23f * _e25)) + (0.18f * _e29))) * (0.52f + (0.48f * metal::smoothstep(0.26f, 1.95f, p_53.y)));
    return metal::mix(base, sand_1, shelf);
}

metal::float3 ridge_color_f(
    metal::float3 p_54,
    metal::float3 n_22,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 stone = {};
    float _e13 = noise_f((p_54.xz + metal::mkfloat2(p_54.y * 0.16f, p_54.y * 0.1f)) * 0.015f, noise_tex, repeat_samp);
    float _e17 = noise_f(p_54.xz * 0.0024f, noise_tex, repeat_samp);
    float rock_2 = metal::smoothstep(0.166f, 0.51f, (1.0f - n_22.y) + (0.163f * _e13));
    metal::float3 grass = metal::mix(metal::mkfloat3(0.082f, 0.123f, 0.051f), metal::mkfloat3(0.011f, 0.056f, 0.033f), metal::smoothstep(0.39f, 0.66f, (0.4f * _e13) + (0.6f * _e17)));
    metal::float4 _e46 = g.origin;
    metal::float4 _e51 = g.eye;
    float scale_1 = metal::length((p_54 - _e46.xyz) - _e51.xyz) * 0.0013f;
    float _e65 = noise_f((p_54.xz * 0.049f) + metal::mkfloat2(_e17, 0.08f * p_54.y), noise_tex, repeat_samp);
    float trees = metal::mix(0.87f + (0.29f * _e17), 0.49f + (0.92f * _e65), metal::smoothstep(0.09f, 0.38f, _e13) * (1.0f - metal::smoothstep(700.0f, 1120.0f, p_54.y)));
    metal::float3 _e86 = crags_f(p_54, scale_1, noise_tex, repeat_samp);
    metal::float3 ridge_3 = metal::mix(grass * trees, _e86 * ((0.65f + (0.48f * _e13)) + (0.31f * _e17)), rock_2);
    stone = ridge_3;
    if (p_54.y > SNOW_START) {
        metal::float4 _e100 = snowpack_f(p_54, n_22, _e13, noise_tex, repeat_samp);
        stone = metal::mix(ridge_3, _e100.xyz, _e100.w);
    }
    metal::float3 _e108 = stone;
    metal::float3 _e117 = resort_sand_f(metal::mix(metal::mkfloat3(0.5f, 0.376f, 0.198f), _e108, metal::smoothstep(0.55f, 5.8f, p_54.y + (2.0f * _e17))), p_54, n_22, noise_tex, repeat_samp);
    return _e117;
}

metal::float3 rock_face_f(
    metal::float3 p_55,
    metal::float3 n_23,
    float fp_11,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float alpine = metal::smoothstep(540.0f, 1600.0f, p_55.y) * metal::smoothstep(0.018f, 0.31f, 1.0f - n_23.y);
    if ((alpine < 0.01f) || (fp_11 > 15.0f)) {
        return n_23;
    }
    metal::float3 joint_4 = metal::mkfloat3(0.684f, 0.323f, -0.655f);
    metal::float3 fault = metal::mkfloat3(-0.269f, 0.522f, -0.796f);
    metal::float2 v_31 = metal::mkfloat2(metal::dot(joint_4, p_55), metal::dot(fault, p_55));
    float _e32 = noise3__f(p_55 * 0.009f, noise_tex, repeat_samp);
    float bend_2 = _e32 - 0.5f;
    float _e43 = noise_f((v_31 * metal::mkfloat2(0.048f, 0.019f)) + metal::mkfloat2(bend_2 * 1.8f), noise_tex, repeat_samp);
    metal::float2 _e45 = rotate_f(v_31, 0.81f);
    float _e54 = noise_f((_e45 * metal::mkfloat2(0.021f, 0.064f)) - metal::mkfloat2(bend_2 * 1.4f), noise_tex, repeat_samp);
    metal::float2 edge_7 = metal::mkfloat2(_e43, _e54) - metal::mkfloat2(0.5f);
    metal::float3 chisel = (joint_4 * edge_7.x) + (fault * edge_7.y);
    return metal::normalize(n_23 + ((chisel - (n_23 * metal::dot(n_23, chisel))) * ((0.33f * alpine) * (1.0f - metal::smoothstep(2.0f, 15.0f, fp_11)))));
}

metal::float3 night_rock_f(
    metal::float3 p_56,
    metal::float3 n_24,
    metal::float3 eye_4,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 _e3 = ridge_color_f(p_56, n_24, g, noise_tex, repeat_samp);
    float _e6 = snow_coverage_f(p_56.xz, p_56.y, noise_tex, repeat_samp);
    metal::float3 base_4 = (_e3 * metal::mkfloat3(0.011f, 0.021f, 0.043f)) * (0.7f + (0.3f * n_24.y));
    if (_e6 <= 0.0f) {
        return base_4;
    }
    float _e22 = sat_f(metal::dot(n_24, MOON));
    float _e23 = moon_strength_f(g);
    float amount_1 = (_e22 * _e23) * _e6;
    float _e28 = noise3__f(p_56 * 0.021f, noise_tex, repeat_samp);
    float _e33 = sat_f(metal::dot(metal::reflect(-(eye_4), n_24), MOON));
    float ice_1 = metal::pow(_e33, 49.0f) * metal::smoothstep(0.29f, 0.77f, _e28);
    metal::float3 ambient_1 = (_e3 * metal::mkfloat3(0.012f, 0.028f, 0.064f)) * (0.7f + (0.3f * n_24.y));
    metal::float3 lit_7 = base_4 + ((metal::mkfloat3(0.57f, 0.74f, 1.0f) * amount_1) * ((_e3 * (0.048f + (0.073f * _e28))) + metal::mkfloat3(0.23f * ice_1)));
    return metal::mix(lit_7, ambient_1, 0.5f * _e6);
}

metal::float3 moon_water_f(
    metal::float3 r_7,
    float nv,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    float _e2 = sat_f(nv);
    float fresnel_2 = metal::pow(1.0f - _e2, 3.0f);
    float _e9 = sat_f(metal::dot(r_7, MOON));
    float _e19 = moon_strength_f(g);
    float flash = ((0.033f * metal::pow(_e9, 88.0f)) + (0.52f * metal::pow(_e9, 1470.0f))) * _e19;
    metal::float3 _e25 = skyBase_f(r_7, g, noise_tex, repeat_samp, twilight_map);
    return (metal::mkfloat3(0.00036f, 0.0011f, 0.0023f) + (_e25 * (0.047f + (0.16f * fresnel_2)))) + (metal::mkfloat3(0.62f, 0.77f, 1.0f) * flash);
}

float slab_finish_f(
    metal::float2 p_57,
    float fp_12,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 slab = metal::abs(metal::fract(p_57 * 0.25f) - metal::mkfloat2(0.5f));
    float joint_5 = 1.0f - metal::smoothstep(0.003f, 0.014f + (fp_12 * 0.095f), metal::min(slab.x, slab.y));
    float _e22 = noise_f(p_57 * 1.32f, noise_tex, repeat_samp);
    return (0.728f + (0.15f * _e22)) - ((0.17f * joint_5) * (1.0f - metal::smoothstep(0.4f, 2.0f, fp_12)));
}

metal::float3 city_floor_f(
    metal::float3 base_1,
    metal::float3 p_58,
    float fp_13,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    if (((((p_58.x < 512.0f) || (p_58.x > 4550.0f)) || (p_58.z < -5600.0f)) || (p_58.z > -510.0f)) || (p_58.y < 1.0f)) {
        return base_1;
    }
    metal::float2 grid = (p_58.xz + metal::mkfloat2(2048.0f, 7168.0f)) / metal::mkfloat2(64.0f);
    metal::uint2 cell_6 = metal::cv<metal::uint2>(grid);
    metal::uint2 sub = metal::cv<metal::uint2>(metal::fract(grid) * 6.0f);
    uint bit_1 = sub.x + (6u * sub.y);
    float _e44 = g.canopy_origin.x;
    metal::float4 _e55 = blocks[((static_cast<uint>(_e44) - 16384u) + cell_6.x) + (128u * cell_6.y)];
    metal::float2 flags = _e55.zw;
    if ((static_cast<uint>((bit_1 >= 18u) ? flags.y : flags.x) & (1u << (bit_1 % 18u))) == 0u) {
        return base_1;
    }
    float _e75 = slab_finish_f(p_58.xz, fp_13, noise_tex, repeat_samp);
    return metal::mkfloat3(0.29f, 0.28f, 0.26f) * _e75;
}

float digit_f(
    metal::float2 q_6,
    uint n_25
) {
    if (metal::any(metal::abs(q_6) > metal::mkfloat2(0.47f, 0.74f))) {
        return 0.0f;
    }
    uint flags_1 = type_20 {63u, 6u, 91u, 79u, 102u, 109u, 125u, 7u, 127u, 111u}.inner[n_25 < 9u ? n_25 : 9u];
    metal::float2 u_11 = metal::abs(q_6);
    uint horizontal_1 = (u_11.y < 0.28f) ? 64u : ((q_6.y > 0.0f) ? 1u : 8u);
    uint vertical = (q_6.x > 0.0f) ? ((q_6.y > 0.0f) ? 2u : 4u) : ((q_6.y > 0.0f) ? 32u : 16u);
    float h_9 = metal::length(metal::mkfloat2(metal::max(0.0f, u_11.x - 0.21f), metal::min(u_11.y, metal::abs(u_11.y - 0.565f))));
    float v_32 = metal::length(metal::mkfloat2(metal::abs(u_11.x - 0.314f), metal::max(0.0f, metal::abs(u_11.y - 0.28f) - 0.166f)));
    return 1.0f - metal::smoothstep(0.056f, 0.101f, metal::min(((horizontal_1 & flags_1) != 0u) ? h_9 : 1.0f, ((vertical & flags_1) != 0u) ? v_32 : 1.0f));
}

metal::float3 runway_f(
    metal::float3 c_20,
    metal::float2 q_7,
    float grit_1,
    float dist_10,
    float fp_14,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 asphalt = {};
    metal::float3 color_5 = {};
    float ident = 0.0f;
    metal::float4 cs = g.parallel_field;
    metal::float4 field_2 = g.pavement.inner[0];
    metal::float4 taxi = g.pavement.inner[1];
    metal::float4 crossway = g.pavement.inner[2];
    metal::float2 p_69 = metal::mkfloat2(metal::min(metal::abs(q_7.x), metal::abs(q_7.x + cs.x)), metal::abs(q_7.y));
    if ((p_69.x > 550.0f) || (p_69.y > 2180.0f)) {
        return c_20;
    }
    bool inner_1 = metal::abs(q_7.x + (0.5f * cs.x)) < (0.5f * cs.x);
    float dz_2 = metal::min(metal::min(metal::min(metal::abs(p_69.y - crossway.x), metal::abs(p_69.y - crossway.y)), p_69.y), metal::min(metal::abs(p_69.y - cs.y), metal::abs(p_69.y - cs.z)));
    float dx_2 = metal::abs(p_69.x - taxi.x);
    bool link = ((inner_1 || (metal::abs(p_69.y - crossway.x) < cs.w)) || (metal::abs(p_69.y - crossway.y) < cs.w)) || ((q_7.x < -(cs.x)) && (metal::abs(p_69.y - cs.z) < cs.w));
    float side_6 = metal::min(dx_2, metal::max((p_69.x - field_2.z) + taxi.y, 0.0f));
    float fillet = metal::length(metal::max(metal::mkfloat2(0.0f), cs.ww - metal::mkfloat2(side_6, dz_2)));
    float diagonal = metal::abs((p_69.y - 920.0f) - (1.75f * (p_69.x - field_2.z))) * 0.49614f;
    bool endCap = metal::length(metal::max(metal::mkfloat2(0.0f), metal::mkfloat2(p_69.x - taxi.x, p_69.y - cs.y))) < taxi.y;
    bool taxiway = ((p_69.x <= (cs.x * 0.5f)) && (p_69.y <= (cs.y + taxi.y))) && ((((dx_2 < taxi.y) && endCap) || (((p_69.x <= taxi.x) || link) && (fillet > (cs.w - taxi.y)))) || ((p_69.x < taxi.x) && (diagonal < taxi.y)));
    if (!(taxiway) && ((p_69.x >= field_2.z) || (p_69.y >= field_2.w))) {
        if (((p_69.y < cs.y) && (p_69.x > field_2.z)) && (p_69.x < taxi.x)) {
            float _e204 = noise_f(q_7 * 0.028f, noise_tex, repeat_samp);
            return metal::mkfloat3(0.089f, 0.108f, 0.046f) * (((0.8f + (0.042f * metal::sin(q_7.x * 0.32f))) + (0.16f * _e204)) + (0.1f * grit_1));
        }
        float u_12 = q_7.x + 150.0f;
        float rim_2 = (u_12 > 0.0f) ? (573.0f - metal::clamp((p_69.y - 1335.0f) * 1.2f, 0.0f, 208.0f)) : (572.0f - metal::clamp((p_69.y - 1220.0f) * 0.82f, 0.0f, 185.0f));
        float bank_1 = metal::min(metal::min(rim_2 - metal::abs(u_12), 1792.0f - p_69.y), ((2050.0f - metal::abs(u_12)) - p_69.y) * 0.7071f);
        metal::float2 cell_7 = metal::mkfloat2(7.0f, 9.0f);
        metal::float2 uv_25 = q_7 / cell_7;
        metal::float2 seam_3 = metal::abs(metal::fract(uv_25 + metal::mkfloat2(0.5f)) - metal::mkfloat2(0.5f)) * cell_7;
        float _e269 = curb_line_f(metal::min(seam_3.x, seam_3.y), 0.044f, fp_14);
        float _e271 = noise_f(metal::floor(uv_25), noise_tex, repeat_samp);
        float _e281 = noise_f(q_7 * 0.037f, noise_tex, repeat_samp);
        float weather = ((0.775f + (0.14f * _e271)) + (0.19f * grit_1)) + (0.095f * _e281);
        metal::float3 slab_1 = metal::mkfloat3(0.341f, 0.328f, 0.302f) * (weather - (0.19f * _e269));
        metal::float3 asphalt_1 = metal::mkfloat3(0.104f, 0.117f, 0.127f) * weather;
        float _e307 = noise_f(metal::floor(q_7 * metal::mkfloat2(0.37f, 0.46f)), noise_tex, repeat_samp);
        metal::float3 edge_8 = metal::mkfloat3(0.159f, 0.154f, 0.142f) * ((0.56f + (0.58f * _e307)) + (0.21f * grit_1));
        if (bank_1 < 2.0f) {
            float _e319 = curb_line_f(bank_1, 0.86f, fp_14);
            return metal::mix(edge_8, slab_1, _e319);
        }
        float service = metal::abs(bank_1 - 18.0f);
        float parallelRoad = metal::abs(metal::abs(u_12) - 337.0f);
        float lane_1 = metal::min(service, (p_69.y < 1460.0f) ? parallelRoad : 1000.0f);
        float grid_1 = metal::abs(metal::fract(((q_7.y + 29.0f) / 145.0f) + 0.5f) - 0.5f) * 145.0f;
        float linkRoad = ((metal::abs(u_12) > 337.0f) && (p_69.y < 1450.0f)) ? grid_1 : 100.0f;
        float road = metal::min(lane_1, linkRoad);
        float _e360 = curb_line_f(road - 5.45f, 0.22f, fp_14);
        float _e362 = curb_line_f(road, 0.23f, fp_14);
        float dash = _e362 * ((metal::fract((q_7.x + q_7.y) / 10.0f) < 0.54f) ? 1.0f : 0.0f);
        metal::float3 servicePaint = metal::mix(asphalt_1, metal::mkfloat3(0.78f, 0.756f, 0.655f), metal::max(_e360, dash));
        float _e382 = curb_line_f(dz_2, 0.36f, fp_14);
        float gate = _e382 * ((link && (p_69.x < 193.0f)) ? 1.0f : 0.0f);
        metal::float3 pad_3 = metal::mix(slab_1, metal::mkfloat3(0.88f, 0.49f, 0.06f), gate);
        metal::float3 strip = metal::mix(pad_3, slab_1 * 0.64f, metal::smoothstep(310.0f, 319.0f, metal::abs(u_12)));
        float endZone = ((p_69.y > 1620.0f) && (p_69.x < 47.0f)) ? 1.0f : 0.0f;
        float _e427 = curb_line_f(metal::abs(metal::fract((p_69.y - (0.52f * p_69.x)) / 29.0f) - 0.5f) * 29.0f, 0.75f, fp_14);
        metal::float3 blast = metal::mix(asphalt_1, metal::mkfloat3(0.87f, 0.55f, 0.07f), _e427);
        return metal::mix(servicePaint, metal::mix(strip, blast, endZone), metal::smoothstep(6.0f, 6.9f, road));
    }
    float near_3 = 1.0f - metal::smoothstep(0.18f, 1.35f, fp_14);
    metal::float2 slabs = metal::mkfloat2(q_7.x / 5.4f, (q_7.y + 7.0f) / 9.0f);
    metal::float2 stitch = metal::abs(metal::fract(slabs + metal::mkfloat2(0.5f)) - metal::mkfloat2(0.5f)) * metal::mkfloat2(5.4f, 9.0f);
    float aa_5 = metal::max(0.012f, fp_14 * 0.48f);
    float gap_5 = 1.0f - metal::smoothstep(0.015f, 0.027f + aa_5, metal::min(stitch.x, stitch.y));
    float _e482 = noise_f(metal::floor(slabs) + metal::mkfloat2(42.0f, 136.0f), noise_tex, repeat_samp);
    float _e485 = noise_f(q_7 * 21.0f, noise_tex, repeat_samp);
    float grain_3 = metal::mix(0.5f, _e485, 1.0f - metal::smoothstep(0.024f, 0.092f, fp_14));
    float _e499 = noise_f(q_7 * 0.177f, noise_tex, repeat_samp);
    float aggregate = (0.926f + (0.085f * _e482)) + (0.036f * _e499);
    asphalt = (metal::mkfloat3(0.154f, 0.16f, 0.166f) * aggregate) * (1.0f - ((gap_5 * 0.317f) * near_3));
    metal::float3 _e522 = asphalt;
    asphalt = _e522 * ((0.76f + (0.29f * grit_1)) + (0.19f * grain_3));
    float _e529 = noise_f(q_7 * 0.455f, noise_tex, repeat_samp);
    float _e535 = noise_f(metal::mkfloat2((q_7.x * 0.54f) + _e529, q_7.y * 0.014f), noise_tex, repeat_samp);
    metal::float3 _e544 = asphalt;
    asphalt = _e544 * (1.0f - ((0.17f * near_3) * metal::smoothstep(0.696f, 0.82f, _e535)));
    color_5 = c_20;
    if ((p_69.x < field_2.z) && (p_69.y < field_2.w)) {
        metal::float3 _e554 = asphalt;
        color_5 = _e554;
        if ((p_69.x > 41.0f) || (p_69.y > 1580.0f)) {
            metal::float3 _e563 = color_5;
            color_5 = _e563 * 1.28f;
        }
        bool lane_2 = (metal::fract((q_7.y + 5.0f) / 47.0f) < 0.57f) && (p_69.y < 1474.0f);
        bool bars_1 = (((p_69.y > 1550.0f) && (p_69.y < 1599.0f)) && (p_69.x < 37.0f)) && (metal::fract(p_69.x * 0.19f) > 0.29f);
        bool mark = ((p_69.y > 1230.0f) && (p_69.y < 1283.0f)) && (metal::abs(p_69.x - 18.0f) < 4.0f);
        bool shortmark = (metal::abs(p_69.x - 22.0f) < 4.0f) && (metal::abs(p_69.y - 1410.0f) < 9.0f);
        float _e625 = sq_f(p_69.x - 3.7f);
        float wheels = metal::exp(-0.17f * _e625) * (1.0f - metal::smoothstep(0.0f, 600.0f, metal::abs(p_69.y - 970.0f)));
        float _e644 = noise_f(q_7 * 0.02f, noise_tex, repeat_samp);
        float track = metal::abs((p_69.x - 3.61f) + (_e644 * 0.59f));
        float rubber = 1.0f - metal::smoothstep(0.18f, 0.5f + aa_5, track);
        float line = 1.0f - metal::smoothstep(0.018f, 0.034f + aa_5, metal::abs(track - 0.43f));
        float _e671 = noise_f(metal::mkfloat2(p_69.x * 14.0f, q_7.y * 0.15f), noise_tex, repeat_samp);
        metal::float3 _e689 = color_5;
        color_5 = _e689 * ((1.0f - (0.3f * wheels)) - ((((0.095f + (0.22f * wheels)) * (rubber + (0.74f * line))) * (0.42f + _e671)) * near_3));
        float centerlight = metal::length(metal::mkfloat2(p_69.x - 0.98f, metal::abs(metal::fract(q_7.y / 15.0f) - 0.5f) * 15.0f));
        metal::float3 _e705 = color_5;
        color_5 = metal::mix(_e705, metal::mkfloat3(0.88f, 0.805f, 0.533f), near_3 * (1.0f - metal::smoothstep(0.062f, 0.13f + aa_5, centerlight)));
        float lead = metal::abs(metal::length(metal::mkfloat2(47.0f - p_69.x, 47.0f - dz_2)) - 47.0f);
        float fastLead = metal::abs((p_69.y - 920.0f) - (1.75f * (p_69.x - field_2.z))) * 0.49614f;
        if (p_69.x > 2.0f) {
            metal::float3 _e743 = color_5;
            float _e749 = curb_line_f(fastLead, 0.28f, fp_14);
            color_5 = metal::mix(_e743, metal::mkfloat3(0.91f, 0.56f, 0.063f), _e749);
        }
        if (((dz_2 < 47.0f) && (p_69.x > 1.0f)) && (p_69.y < cs.y)) {
            metal::float3 _e761 = color_5;
            float _e767 = curb_line_f(lead, 0.28f, fp_14);
            color_5 = metal::mix(_e761, metal::mkfloat3(0.91f, 0.56f, 0.063f), _e767);
        }
        bool threshold = (metal::abs(p_69.y - 1601.0f) < 1.55f) && (p_69.x < 38.0f);
        float rx = ((q_7.x > (-0.5f * cs.x)) ? q_7.x : (q_7.x + cs.x)) * metal::sign(q_7.y);
        bool left = (q_7.x > (-0.5f * cs.x)) != (q_7.y > 0.0f);
        float dy_1 = 1510.0f - p_69.y;
        if ((metal::abs(dy_1) < 32.0f) && (p_69.x < 22.0f)) {
            uint tens = (q_7.y > 0.0f) ? 3u : 1u;
            uint ones = (q_7.y > 0.0f) ? 6u : 8u;
            float _e832 = digit_f(metal::mkfloat2((rx + 8.0f) / 18.0f, dy_1 / 22.0f), tens);
            float _e840 = digit_f(metal::mkfloat2((rx - 8.0f) / 18.0f, dy_1 / 22.0f), ones);
            ident = metal::max(_e832, _e840);
            metal::float2 letter = metal::mkfloat2(rx, dy_1 - 23.0f);
            bool l_3 = ((metal::abs(letter.x + 4.0f) < 1.4f) && (metal::abs(letter.y) < 7.0f)) || ((metal::abs(letter.y + 6.0f) < 1.35f) && (metal::abs(letter.x) < 5.0f));
            bool r_10 = ((((metal::abs(letter.x + 4.0f) < 1.4f) && (metal::abs(letter.y) < 7.0f)) || ((metal::abs(letter.x) < 5.0f) && ((metal::abs(letter.y) < 1.1f) || (metal::abs(letter.y - 6.0f) < 1.1f)))) || (((metal::abs(letter.x - 4.0f) < 1.35f) && (letter.y > 0.0f)) && (letter.y < 6.0f))) || (((letter.y < 0.0f) && (letter.y > -7.0f)) && (metal::abs(letter.x + (0.7f * letter.y)) < 1.6f));
            if (left ? l_3 : r_10) {
                ident = 1.0f;
            }
        }
        float bars_aa = ((((fp_14 > 3.2f) && (p_69.y > 1550.0f)) && (p_69.y < 1599.0f)) && (p_69.x < 37.0f)) ? 0.67f : (bars_1 ? 1.0f : 0.0f);
        float _e953 = curb_line_f(p_69.x - 38.0f, 0.71f, fp_14);
        float _e957 = curb_line_f(p_69.x, 0.84f, fp_14);
        float edge_9 = metal::max(_e953, lane_2 ? _e957 : 0.0f);
        metal::float3 _e960 = color_5;
        float _e965 = ident;
        color_5 = metal::mix(_e960, metal::mkfloat3(0.94f, 0.912f, 0.842f), 0.94f * metal::max(metal::max(edge_9, _e965), metal::max(bars_aa, ((threshold || mark) || shortmark) ? 1.0f : 0.0f)));
    } else {
        color_5 = (metal::mkfloat3(0.345f, 0.323f, 0.289f) * aggregate) * (((0.79f + (0.26f * grit_1)) + (0.14f * grain_3)) - ((0.21f * gap_5) * near_3));
        float curve = ((((dx_2 <= cs.w) && (dz_2 <= cs.w)) && ((p_69.x < taxi.x) || link)) && (p_69.y < cs.y)) ? metal::abs(metal::length(cs.ww - metal::mkfloat2(dx_2, dz_2)) - cs.w) : 100.0f;
        float through = ((p_69.x <= taxi.x) || link) ? dz_2 : 100.0f;
        float fast = (p_69.x <= taxi.x) ? diagonal : 100.0f;
        float center_6 = metal::min(metal::min(through, fast), metal::min(curve, dx_2));
        bool stop_1 = ((metal::abs(p_69.x - 73.0f) < 2.2f) && (dz_2 < 14.0f)) && (metal::fract(p_69.x * 0.61f) > 0.51f);
        float _e1048 = curb_line_f(center_6, 0.35f, fp_14);
        metal::float3 _e1056 = color_5;
        color_5 = _e1056 * (0.8f + (0.2f * metal::smoothstep(0.4f, 5.0f, center_6)));
        metal::float3 _e1058 = color_5;
        float _e1066 = curb_line_f(dx_2 - 15.0f, 0.19f, fp_14);
        color_5 = metal::mix(_e1058, metal::mkfloat3(0.89f, 0.754f, 0.51f), (_e1066 * metal::smoothstep(29.0f, 36.0f, dz_2)) * metal::smoothstep(18.0f, 23.0f, fast));
        metal::float3 _e1076 = color_5;
        color_5 = metal::mix(_e1076, metal::mkfloat3(0.98f, 0.566f, 0.026f), metal::max(_e1048, stop_1 ? 1.0f : 0.0f));
    }
    metal::float3 _e1086 = color_5;
    return _e1086;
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

metal::float3 field_light_f(
    metal::float2 q_8,
    float fp_15,
    const Globals& g
) {
    metal::float3 c_21 = {};
    float z_2 = metal::abs(q_8.y);
    float _e10 = g.parallel_field.x;
    float x_4 = metal::min(metal::abs(q_8.x), metal::abs(q_8.x + _e10));
    float pitch_4 = metal::abs(metal::fract((q_8.y / 30.0f) + 0.5f) - 0.5f) * 30.0f;
    float r_11 = metal::clamp(fp_15 * 0.52f, 0.6f, 4.1f);
    float _e34 = g.pavement.inner[0].z;
    float _e42 = g.pavement.inner[1].x;
    float _e48 = g.pavement.inner[1].y;
    metal::float3 d_14 = metal::mkfloat3(x_4, (x_4 - _e34) + 2.0f, ((x_4 - _e42) + _e48) - 0.5f);
    metal::float3 dots = metal::exp2(-(((d_14 * d_14) + metal::mkfloat3(pitch_4 * pitch_4))) / metal::mkfloat3(r_11 * r_11)) * metal::min(1.24f, 0.84f / r_11);
    float _e70 = sq_f((z_2 - 1601.0f) / r_11);
    float end_3 = metal::exp2(-(_e70)) * ((x_4 < 46.0f) ? 0.64f : 0.0f);
    float runway_1 = (dots.x * 0.56f) + dots.y;
    c_21 = metal::mix(metal::mkfloat3(0.87f, 0.91f, 1.0f), metal::mkfloat3(1.0f, 0.44f, 0.085f), metal::smoothstep(1100.0f, 1510.0f, z_2)) * runway_1;
    metal::float3 _e110 = c_21;
    c_21 = _e110 + ((metal::mkfloat3(0.022f, 0.235f, 1.0f) * dots.z) + (metal::mkfloat3(0.047f, 1.0f, 0.55f) * end_3));
    float apron_2 = metal::smoothstep(162.0f, 238.0f, x_4) * (1.0f - metal::smoothstep(380.0f, 540.0f, x_4));
    metal::float3 _e121 = c_21;
    return (_e121 + (metal::mkfloat3(0.007f, 0.004f, 0.0018f) * apron_2)) * (1.0f - metal::smoothstep(1620.0f, 1650.0f, z_2));
}

metal::float2 gradient_f(
    metal::float2 u_1,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float2 v_33 = u_1 * 256.0f;
    float _e7 = noise_f(v_33 + metal::mkfloat2(0.43f, 0.0f), noise_tex, repeat_samp);
    float _e12 = noise_f(v_33 - metal::mkfloat2(0.43f, 0.0f), noise_tex, repeat_samp);
    float x_5 = _e7 - _e12;
    float _e18 = noise_f(v_33 + metal::mkfloat2(0.0f, 0.43f), noise_tex, repeat_samp);
    float _e23 = noise_f(v_33 - metal::mkfloat2(0.0f, 0.43f), noise_tex, repeat_samp);
    float y_7 = _e18 - _e23;
    return metal::mkfloat2(x_5, y_7);
}

metal::float3 night_scene_f(
    Surface s_20,
    metal::float3 p_59,
    metal::float3 n_26,
    float fp_16,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 c_22 = {};
    metal::float3 lit_1 = {};
    metal::float3 sky = {};
    float k_8 = metal::rint(s_20.paint.w);
    float _e8 = sat_f(n_26.y);
    metal::float4 _e13 = g.pavement.inner[0];
    metal::float2 q_23 = p_59.xz - _e13.xy;
    bool airport = (metal::abs(q_23.x + 150.0f) < 584.0f) && (metal::abs(q_23.y) < 1792.0f);
    metal::float3 ambient_2 = metal::mkfloat3(0.022f, 0.046f, 0.104f) * (0.54f + (0.46f * _e8));
    float _e37 = city_halo_f(p_59.xz);
    metal::float3 warm_2 = metal::mkfloat3(0.137f, 0.057f, 0.014f) * _e37;
    c_22 = s_20.paint.xyz;
    if (s_20.part < 0.5f) {
        if (p_59.y > SNOW_START) {
            metal::float4 _e54 = g.eye;
            metal::float3 _e59 = night_rock_f(p_59, n_26, metal::normalize(_e54.xyz - s_20.p), g, noise_tex, repeat_samp);
            return _e59;
        }
        metal::float3 _e60 = ridge_color_f(p_59, n_26, g, noise_tex, repeat_samp);
        if (airport && (p_59.y > 20.0f)) {
            metal::float3 _e67 = runway_f(_e60, q_23, 0.5f, 0.0f, fp_16, g, noise_tex, repeat_samp);
            float _e72 = gear_contact_f(s_20.p, g);
            metal::float3 _e74 = field_light_f(q_23, fp_16, g);
            return (((_e67 * ambient_2) * 0.6f) * _e72) + _e74;
        }
        metal::float3 _e76 = city_floor_f(_e60, p_59, fp_16, g, noise_tex, repeat_samp, blocks, _buffer_sizes);
        return _e76 * (ambient_2 + (warm_2 * 0.25f));
    }
    if ((s_20.part == 3.5f) && (k_8 == 51.0f)) {
        float _e97 = g.eye.w;
        float _e102 = noise_f((p_59.xz * 0.53f) + metal::mkfloat2(_e97 * 0.28f), noise_tex, repeat_samp);
        return metal::mkfloat3(0.004f, 0.103f, 0.139f) * (0.88f + (0.44f * _e102));
    }
    if ((s_20.part == 3.5f) && (k_8 == 52.0f)) {
        float _e125 = g.eye.w;
        float _e130 = noise_f((p_59.xz + metal::mkfloat2(p_59.y)) - metal::mkfloat2(_e125 * 3.0f), noise_tex, repeat_samp);
        return metal::mkfloat3(0.132f, 0.44f, 0.53f) * (0.75f + (0.58f * _e130));
    }
    if ((s_20.part == 4.0f) && (k_8 == 2.0f)) {
        float _e148 = g.pavement.inner[0].w;
        float end_4 = metal::abs(q_23.y) - _e148;
        float _e153 = g.eye.w;
        float chase = metal::fract((_e153 * 1.7f) + (end_4 / 420.0f));
        float flash_1 = (end_4 > 450.0f) ? (1.0f - metal::smoothstep(0.045f, 0.16f, metal::abs(chase - 0.5f))) : 0.0f;
        metal::float4 _e176 = g.eye;
        float incoming = metal::smoothstep(0.0f, 0.4f, metal::normalize(_e176.xyz - s_20.p).z * metal::sign(q_23.y));
        metal::float3 _e186 = c_22;
        return _e186 * (0.038f + (incoming * (0.96f + (3.5f * flash_1))));
    }
    if (((s_20.part == 4.0f) || ((s_20.part == 3.5f) && (k_8 == 47.0f))) || ((s_20.part >= 90.0f) && (k_8 == 4.0f))) {
        metal::float3 _e215 = c_22;
        return (airport ? 1.12f : 4.6f) * _e215;
    }
    if ((s_20.part == 7.0f) || ((s_20.part == 3.5f) && (k_8 == 31.0f))) {
        metal::float4 _e229 = g.eye;
        metal::float3 eye_9 = metal::normalize(_e229.xyz - s_20.p);
        metal::float2 _e235 = marine_drift_f(g);
        metal::float2 _e242 = gradient_f((p_59.xz + (_e235 * 0.06f)) / metal::mkfloat2(470.0f), noise_tex, repeat_samp);
        metal::float2 ripple_1 = _e242 * 0.048f;
        metal::float3 normal_4 = metal::normalize(((n_26.y >= 0.0f) ? n_26 : -(n_26)) + metal::mkfloat3(ripple_1.x, 0.0f, ripple_1.y));
        metal::float3 ray_11 = metal::reflect(-(eye_9), normal_4);
        float _e259 = sat_f(metal::dot(eye_9, normal_4));
        metal::float3 _e260 = moon_water_f(ray_11, _e259, g, noise_tex, repeat_samp, twilight_map);
        metal::float4 _e264 = g.eye;
        float range_1 = metal::length(s_20.p - _e264.xyz);
        float _e271 = g.optics.x;
        float _e277 = g.origin.w;
        if ((((_e271 < 0.5f) || (_e277 > 0.5f)) || (range_1 >= 2200.0f)) || (ray_11.y <= 0.0f)) {
            return _e260;
        }
        float strength = (0.14f + (0.68f * metal::pow(1.0f - _e259, 3.0f))) * (1.0f - metal::smoothstep(1200.0f, 2200.0f, range_1));
        CityHit _e308 = city_ray_f(p_59 + metal::mkfloat3(0.0f, 0.05f, 0.0f), ray_11, 850.0f, g, nativeScene, surfaceColors, _buffer_sizes);
        if (_e308.d >= 850.0f) {
            metal::float3 _e312 = street_lux_f(p_59, normal_4, blocks, _buffer_sizes);
            return _e260 + ((_e312 * strength) * 0.23f);
        }
        metal::float3 q_24 = p_59 + (ray_11 * _e308.d);
        metal::float3 _e328 = room_light_f(q_24, _e308.face, metal::max(fp_16, _e308.d * 0.002f), false, false, true, noise_tex, repeat_samp);
        metal::float3 _e330 = street_lux_f(q_24, _e308.face, blocks, _buffer_sizes);
        metal::float3 glow_1 = _e330 + (_e328 * (((_e308.color.w >= 0.0f) && (metal::abs(_e308.face.y) < 0.5f)) ? 0.68f : 0.0f));
        return metal::mix(_e260, (_e260 * 0.28f) + glow_1, strength * (1.0f - metal::smoothstep(550.0f, 850.0f, _e308.d)));
    }
    if (s_20.part == 3.5f) {
        if ((k_8 >= 24.0f) && (k_8 <= 28.0f)) {
            float _e370 = c_22.z;
            float _e378 = c_22.z;
            bool avenue_1 = ((k_8 == 24.0f) || ((k_8 == 27.0f) && (_e370 >= 4.5f))) || ((k_8 == 28.0f) && (_e378 > 14.5f));
            float _e386 = c_22.z;
            bool riverwalk = (k_8 == 27.0f) && (metal::abs(_e386 - 8.5f) < 0.01f);
            float pitch_5 = riverwalk ? 62.0f : (avenue_1 ? 31.0f : 93.0f);
            float dx_3 = metal::abs(metal::fract((s_20.paint.x / pitch_5) + (riverwalk ? 0.0f : 0.5f)) - 0.5f) * pitch_5;
            float dy_2 = riverwalk ? (s_20.paint.y + 3.39f) : (metal::abs(s_20.paint.y) - (s_20.paint.z * 0.43f));
            float pool_1 = metal::exp2(-0.023f * ((dx_3 * dx_3) + (dy_2 * dy_2)));
            metal::float3 _e429 = c_22;
            metal::float3 _e430 = district_road_f(k_8, _e429, p_59, fp_16, noise_tex, repeat_samp);
            metal::float3 _e434 = street_lux_f(p_59, n_26, blocks, _buffer_sizes);
            float _e448 = c_22.z;
            return (((_e430 * ambient_2) * 0.3f) + (_e434 * 0.63f)) + ((metal::mkfloat3(0.94f, 0.387f, 0.104f) * (0.003f + (0.046f * pool_1))) * (0.68f + (metal::min(_e448, 18.0f) * 0.021f)));
        }
        if (airport && ((k_8 == 48.0f) || (k_8 == 46.0f))) {
            float _e466 = noise_f(p_59.xz * 0.058f, noise_tex, repeat_samp);
            metal::float3 _e467 = c_22;
            return ((_e467 * ambient_2) * 0.54f) + ((metal::mkfloat3(0.019f, 0.009f, 0.003f) * _e466) * _e466);
        }
    }
    if (((s_20.part == 3.5f) && (k_8 >= 61.0f)) && (k_8 <= 65.0f)) {
        if (k_8 == 63.0f) {
            metal::float3 _e493 = c_22;
            return metal::mkfloat3(0.36f, 0.208f, 0.102f) + (0.08f * _e493);
        }
        if (k_8 == 64.0f) {
            float edge_10 = metal::abs(p_59.x - 1917.0f);
            float _e505 = sq_f(edge_10 - 24.0f);
            float aisle = metal::exp2(-0.004f * _e505) * (1.0f - metal::smoothstep(-2040.0f, -2010.0f, p_59.z));
            metal::float3 _e516 = c_22;
            return _e516 * ((metal::mkfloat3(0.021f, 0.037f, 0.071f) * (0.5f + (0.7f * _e8))) + (metal::mkfloat3(0.14f, 0.078f, 0.032f) * aisle));
        }
        if ((k_8 == 62.0f) || (k_8 == 65.0f)) {
            metal::float2 q0_ = p_59.xz - metal::mkfloat2(1625.0f, -3720.0f);
            float row_1 = metal::clamp(metal::rint(((q0_.y * 29.0f) - (4.4f * q0_.x)) / 1364.8f), 0.0f, 3.0f);
            float col_2 = metal::clamp(metal::rint((q0_.x + (7.0f * row_1)) / 29.0f), 0.0f, 1.0f);
            metal::float2 local_5 = q0_ - metal::mkfloat2((29.0f * col_2) - (7.0f * row_1), (46.0f * row_1) + (4.4f * col_2));
            metal::float2 d_15 = metal::abs(metal::mkfloat2(metal::dot(local_5, metal::mkfloat2(0.988f, 0.1544f)), metal::dot(local_5, metal::mkfloat2(-0.1544f, 0.988f))));
            float _e591 = sq_f(d_15.x - 6.0f);
            float _e597 = sq_f(d_15.y - 9.0f);
            float spill = metal::exp2((-0.008f * _e591) - (0.007f * _e597));
            float edge_11 = 1.0f - metal::smoothstep(16.0f, 28.0f, metal::max(d_15.x, d_15.y));
            metal::float3 lux = (metal::mkfloat3(0.36f, 0.391f, 0.416f) * (0.1f + (0.9f * spill))) * edge_11;
            metal::float3 _e620 = c_22;
            metal::float3 _e626 = lamp_irradiance_f(p_59, n_26, false, blocks, _buffer_sizes);
            metal::float3 _e627 = c_22;
            return (_e620 * (lux + (ambient_2 * 0.12f))) + (_e626 * _e627);
        }
        float theta_2 = metal::atan2(p_59.x - 1484.0f, p_59.z + 2975.0f);
        float _e646 = sq_f(metal::sin(theta_2 * 12.0f));
        float graze = ((0.12f + (0.16f * (1.0f - _e8))) + (0.19f * _e646)) * (1.0f - (0.83f * metal::smoothstep(52.0f, 83.0f, p_59.y)));
        metal::float3 _e659 = c_22;
        return (_e659 * graze) * metal::mkfloat3(1.0f, 0.812f, 0.6f);
    }
    bool glass_4 = (s_20.part == 3.5f) && ((((k_8 == 32.0f) || (k_8 == 37.0f)) || (k_8 == 49.0f)) || (k_8 == 59.0f));
    bool block_2 = (s_20.part == 3.5f) && (((k_8 >= 1.0f) && (k_8 <= 5.0f)) || ((k_8 >= 54.0f) && (k_8 <= 58.0f)));
    bool terminal_1 = (s_20.part == 8.0f) && airport;
    lit_1 = ambient_2 + ((warm_2 * (0.5f + (0.42f * (1.0f - _e8)))) * (1.0f - metal::smoothstep(45.0f, 209.0f, p_59.y)));
    if (airport) {
        bool east = q_23.x > 0.0f;
        float row_2 = east ? ((p_59.z > 6200.0f) ? 7040.0f : 4910.0f) : 5517.0f;
        float last = (east && (p_59.z > 6200.0f)) ? 5.0f : 4.0f;
        float dz_4 = p_59.z - (row_2 + (64.0f * metal::clamp(metal::rint((p_59.z - row_2) / 64.0f), 0.0f, last)));
        float dx_4 = p_59.x - (east ? 1357.0f : 602.0f);
        float pool_2 = metal::exp2(((-0.0016f * dx_4) * dx_4) - ((0.0031f * dz_4) * dz_4)) * (1.0f - metal::smoothstep(2.0f, 10.0f, p_59.y - 24.0f));
        sky = ambient_2 * 0.64f;
        if ((s_20.part == 1.0f) && (n_26.y > 0.9f)) {
            float _e779 = gear_contact_f(s_20.p, g);
            metal::float3 _e780 = sky;
            sky = _e780 * _e779;
        }
        metal::float3 _e782 = sky;
        lit_1 = (_e782 + metal::mkfloat3(0.017f, 0.012f, 0.007f)) + (metal::mkfloat3(0.127f, 0.076f, 0.033f) * pool_2);
    }
    if (!(airport) && ((s_20.part == 3.5f) || (s_20.part == 1.0f))) {
        bool wall_3 = (metal::abs(n_26.y) < 0.7f) && !(glass_4);
        bool masonry_1 = wall_3 && ((block_2 || (s_20.part == 1.0f)) || ((k_8 >= 38.0f) && (k_8 <= 41.0f)));
        metal::float3 _e824 = lamp_irradiance_f(p_59, n_26, masonry_1, blocks, _buffer_sizes);
        lit_1 = metal::mkfloat3(0.0004f, 0.00066f, 0.0011f) + (_e824 * (wall_3 ? 1.78f : 1.0f));
    }
    if ((metal::abs(n_26.y) < 0.67f) && (((glass_4 || block_2) || terminal_1) || (s_20.part == 1.0f))) {
        if (((s_20.part == 3.5f) && (k_8 >= 54.0f)) && (k_8 <= 59.0f)) {
            metal::float3 _e850 = kovik_rooms_f(k_8, p_59, n_26, fp_16, noise_tex, repeat_samp);
            metal::float3 _e851 = c_22;
            metal::float3 _e852 = lit_1;
            return _e850 + (_e851 * ((0.64f * _e852) + (0.14f * ambient_2)));
        }
        bool ordinary_2 = (s_20.part == 1.0f) || ((s_20.part == 3.5f) && ((k_8 == 49.0f) || ((s_20.paint.w - k_8) > 0.125f)));
        metal::float3 _e877 = room_light_f(p_59, n_26, fp_16, glass_4 || terminal_1, terminal_1, ordinary_2, noise_tex, repeat_samp);
        metal::float3 _e882 = c_22;
        metal::float3 _e883 = lit_1;
        return (_e877 * (airport ? 0.39f : 1.0f)) + ((_e882 * _e883) * 0.64f);
    }
    metal::float3 _e888 = c_22;
    metal::float3 _e889 = lit_1;
    return (_e888 * _e889) * (1.0f - (0.32f * s_20.occlusion.y));
}

metal::float4 hills_f(
    Surface s_21,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::texture2d<float, metal::access::sample> sky_volume,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    const metal::float4* surfaceColors,
    const metal::float4* blocks,
    const _mslBufferSizes& _buffer_sizes
) {
    metal::float3 rock = {};
    float direct_1 = 0.0f;
    float cloud = 1.0f;
    metal::float3 n_32 = metal::normalize(s_21.n);
    metal::float3 p_70 = s_21.local;
    metal::float4 _e8 = g.pavement.inner[0];
    metal::float2 q_25 = metal::mkfloat3(p_70).xz - _e8.xy;
    bool airport_1 = ((metal::abs(q_25.x + 150.0f) < 710.0f) && (metal::abs(q_25.y) < 2210.0f)) && (s_21.local[1] > 20.0f);
    metal::float3 _e28 = metal::fwidth(s_21.local);
    float footprint = metal::max(0.01f, metal::length(_e28));
    bool _e31 = at_night_f(g);
    if (_e31) {
        if (airport_1 || metal::all(metal::abs(metal::mkfloat3(p_70).xz - metal::mkfloat2(2496.0f, -3072.0f)) < metal::mkfloat2(2048.0f, 2560.0f))) {
            metal::float3 _e44 = night_scene_f(s_21, p_70, n_32, footprint, g, noise_tex, repeat_samp, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
            metal::float3 _e46 = fog_f(_e44, s_21.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e47 = tonemap_f(_e46);
            return _e47;
        }
        metal::float4 _e50 = g.eye;
        metal::float3 _e55 = night_rock_f(p_70, n_32, metal::normalize(_e50.xyz - s_21.p), g, noise_tex, repeat_samp);
        metal::float3 _e57 = fog_f(_e55, s_21.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e58 = tonemap_f(_e57);
        return _e58;
    }
    metal::float3 _e59 = ridge_color_f(p_70, n_32, g, noise_tex, repeat_samp);
    metal::float3 _e60 = city_floor_f(_e59, p_70, footprint, g, noise_tex, repeat_samp, blocks, _buffer_sizes);
    rock = _e60;
    if (airport_1) {
        metal::float3 _e62 = rock;
        metal::float4 _e67 = g.eye;
        metal::float3 _e71 = runway_f(_e62, q_25, 0.5f, metal::length(s_21.p - _e67.xyz), footprint, g, noise_tex, repeat_samp);
        rock = _e71;
    }
    bool _e72 = no_direct_sun_f(g);
    if (!(_e72)) {
        metal::float4 _e80 = g.sun;
        float _e83 = sat_f(metal::dot(n_32, _e80.xyz));
        direct_1 = _e83 * (1.0f - (0.97f * s_21.paint.w));
        metal::float4 _e96 = g.sun;
        float _e106 = g.sun.y;
        float _e113 = noise_f((metal::mkfloat3(p_70).xz + ((_e96.xz * (2600.0f - s_21.local[1])) / metal::mkfloat2(metal::max(0.02f, _e106)))) * 0.0005f, noise_tex, repeat_samp);
        cloud = 1.0f - (0.52f * metal::smoothstep(0.42f, 0.72f, _e113));
    }
    float _e119 = twilight_f(g);
    metal::float3 _e120 = rock;
    metal::float3 _e128 = sunColor_f(g);
    float _e129 = direct_1;
    float _e135 = cloud;
    metal::float3 _e138 = late_fill_f(g);
    float _e150 = direct_1;
    metal::float3 lit_8 = (_e120 * (1.0f - (s_21.paint.w * 0.2f))) * ((_e128 * ((_e129 * (1.19f + (0.64f * _e119))) * _e135)) + (((_e138 * metal::mkfloat3(0.184f, 0.225f, 0.266f)) * (0.67f + (0.33f * n_32.y))) * (1.0f - (_e119 * (_e72 ? 0.24f : (0.51f - (0.31f * _e150)))))));
    metal::float3 _e164 = fog_f(lit_8, s_21.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e165 = tonemap_f(_e164);
    return _e165;
}

float wash_phase_f(
    metal::float2 xz_4,
    float t_5,
    float lake,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float _e9 = noise_f(xz_4 * 0.038f, noise_tex, repeat_samp);
    float _e15 = noise_f(xz_4 * 0.115f, noise_tex, repeat_samp);
    return ((t_5 * metal::mix(0.294f, 0.412f, lake)) + (_e9 * 0.81f)) + (_e15 * 0.24f);
}

float shore_wash_f(
    metal::float2 xz_5,
    float depth_1,
    float dist_11,
    float lake_1,
    float grain,
    const Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float d_16 = metal::max(0.0f, depth_1) * metal::mix(1.0f, 1.85f, lake_1);
    float reach_9 = 1.0f - metal::smoothstep(1.5f, 7.6f, d_16);
    float fine_1 = 1.0f - metal::smoothstep(95.0f, 530.0f, dist_11);
    float _e24 = g.eye.w;
    float _e25 = wash_phase_f(xz_5, _e24, lake_1, noise_tex, repeat_samp);
    float crest = _e25 + (d_16 * 0.367f);
    float _e37 = g.eye.w;
    float _e40 = noise_f((xz_5 * 0.38f) + (metal::mkfloat2(0.21f, -0.32f) * _e37), noise_tex, repeat_samp);
    float lip_1 = metal::abs(metal::fract((crest + (0.21f * (_e40 - 0.5f))) + (0.08f * (grain - 0.5f))) - 0.5f);
    float head = 1.0f - metal::smoothstep(0.03f, 0.15f, lip_1);
    float back_1 = 1.0f - metal::smoothstep(0.09f, 0.36f, lip_1);
    float _e73 = g.eye.w;
    float _e76 = noise_f((xz_5 * 1.96f) + (metal::mkfloat2(0.56f, -0.64f) * _e73), noise_tex, repeat_samp);
    float streak = metal::smoothstep(0.33f, 0.68f, ((0.43f * _e40) + (0.32f * grain)) + (0.25f * _e76));
    float churn = ((1.0f - metal::smoothstep(0.2f, 1.75f, d_16)) * (0.09f + (0.4f * streak))) * (0.43f + (0.57f * _e40));
    float _e127 = sat_f(((churn + (reach_9 * metal::mix(0.25f * streak, (head * (0.18f + (0.88f * streak))) + ((back_1 * streak) * 0.48f), fine_1))) * (1.0f - metal::smoothstep(810.0f, 1960.0f, dist_11))) * metal::mix(1.0f, 0.92f, lake_1));
    return _e127;
}

metal::float3 surface_swell_f(
    metal::float2 xz_6,
    const Globals& g
) {
    float _e4 = g.eye.w;
    metal::float3 _e5 = swell_f(xz_6, _e4);
    bool _e9 = period_has_f(PERIOD_STRONG_WAVES, g);
    return _e5 * (_e9 ? 1.38f : 1.0f);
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
            metal::float3 _e2249 = fog_f((_e2234 * (0.86f + (0.18f * ripple_2))) + (metal::mkfloat3(0.11f) * metal::pow(metal::max(0.0f, ripple_2), 9.0f)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2250 = tonemap_f(_e2249);
            return F1Surface { _e2250, true };
        }
        if (s_22.paint.w == 52.0f) {
            float _e2260 = g.eye.w;
            float _e2267 = noise3__f((p_72 * 0.93f) - metal::mkfloat3(0.0f, 4.1f * _e2260, 0.0f), noise_tex, repeat_samp);
            metal::float3 _e2268 = c_23;
            metal::float3 _e2275 = fog_f(_e2268 * (0.55f + (1.1f * _e2267)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2276 = tonemap_f(_e2275);
            return F1Surface { _e2276, true };
        }
        if ((s_22.paint.w == 47.0f) || (s_22.paint.w == 53.0f)) {
            metal::float3 _e2286 = c_23;
            float _e2294 = g.sun.w;
            metal::float3 _e2299 = fog_f(_e2286 * metal::mix(4.2f, 0.79f, metal::smoothstep(0.24f, 0.79f, _e2294)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2300 = tonemap_f(_e2299);
            return F1Surface { _e2300, true };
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
            metal::float3 _e2333 = fog_f(soft + (_e2322 * (0.34f + (0.12f * _e2325))), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2334 = tonemap_f(_e2333);
            return F1Surface { _e2334, true };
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
            metal::float3 _e2523 = fog_f(_e2521, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2524 = tonemap_f(_e2523);
            return F1Surface { _e2524, true };
        }
        if (((s_22.paint.w >= 38.0f) && (s_22.paint.w <= 45.0f)) || (material_1 == 64.0f)) {
            metal::float3 _e2387 = c_23;
            metal::float3 _e2388 = n_27;
            metal::float3 _e2389 = wall_finish_f((material_1 == 64.0f) ? 39.0f : s_22.paint.w, _e2387, p_72, _e2388, footprint_1, noise_tex, repeat_samp);
            metal::float3 _e2390 = n_27;
            float _e2391 = vis_3;
            metal::float3 _e2394 = c_23;
            metal::float3 _e2395 = land_radiance_f(_e2389, p_72, _e2390, dist_16, light_5 * _e2391, s_22.part, _e2394, g, height_tex);
            metal::float3 _e2404 = fog_f(_e2395 * (1.0f - (0.18f * s_22.occlusion.y)), s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2405 = tonemap_f(_e2404);
            return F1Surface { _e2405, true };
        }
        if ((material_1 >= 54.0f) && (material_1 <= 60.0f)) {
            metal::float3 _e2343 = c_23;
            metal::float3 _e2344 = n_27;
            float _e2345 = vis_3;
            metal::float3 _e2347 = kovik_surface_f(material_1, _e2343, p_72, _e2344, dist_16, footprint_1, light_5 * _e2345, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
            metal::float3 _e2349 = fog_f(_e2347, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2350 = tonemap_f(_e2349);
            return F1Surface { _e2350, true };
        }
        if (((material_1 == 32.0f) || (material_1 == 37.0f)) || (material_1 == 63.0f)) {
            metal::float3 _e2359 = n_27;
            metal::float3 _e2360 = c_23;
            float _e2361 = vis_3;
            metal::float3 _e2365 = facade_glass_f(p_72, _e2359, _e2360, light_5 * _e2361, footprint_1, material_1 == 37.0f, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
            metal::float3 _e2367 = fog_f(_e2365, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
            metal::float4 _e2368 = tonemap_f(_e2367);
            return F1Surface { _e2368, true };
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
        metal::float3 _e2571 = fog_f(_e2569, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e2572 = tonemap_f(_e2571);
        return F1Surface { _e2572, true };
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
    if (_e60) {
        metal::float3 _e61 = n_27;
        metal::float3 _e62 = night_scene_f(s_22, p_72, _e61, footprint_1, g, noise_tex, repeat_samp, twilight_map, nativeScene, surfaceColors, blocks, _buffer_sizes);
        metal::float3 _e64 = fog_f(_e62, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e65 = tonemap_f(_e64);
        return _e65;
    }
    metal::float4 _e70 = g.pavement.inner[0];
    metal::float2 runway_q = p_72.xz - _e70.xy;
    bool airport_2 = (metal::abs(runway_q.x + 150.0f) < 710.0f) && (metal::abs(runway_q.y) < 2210.0f);
    if ((base_5 && (dist_16 >= 5180.0f)) && !(airport_2)) {
        metal::float4 _e89 = hills_f(s_22, g, noise_tex, repeat_samp, twilight_map, sky_volume, nativeScene, surfaceColors, blocks, _buffer_sizes);
        return _e89;
    }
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
    if (s_22.part == 7.0f) {
        float _e242 = g.eye.w;
        metal::float3 _e263 = packet_f(p_72.xz, _e242, metal::mkfloat4(0.106f, 0.069f, 0.043f, 0.026f), metal::mkfloat4(0.198f, 0.276f, 0.236f, 0.406f), metal::mkfloat4(-0.144f, -0.118f, -0.279f, 0.082f), metal::mkfloat4(3.24f, 1.36f, 4.91f, 0.77f));
        float _e266 = sat_f(s_22.paint.x);
        float rapid = _e266 * metal::smoothstep(0.06f, 0.42f, s_22.paint.y);
        metal::float2 current = (metal::mkfloat2(metal::cos(s_22.paint.z), metal::sin(s_22.paint.z)) * (2.4f + (5.8f * rapid))) * _e266;
        float _e289 = g.eye.w;
        float phase_3 = metal::fract(_e289 * 0.24f);
        metal::float2 advect = (current * (phase_3 - 0.5f)) * 4.16667f;
        metal::float2 next = (current * (metal::fract(phase_3 + 0.5f) - 0.5f)) * 4.16667f;
        float weight_1 = metal::abs((phase_3 * 2.0f) - 1.0f);
        float _e315 = noise_f((p_72.xz - advect) * 0.115f, noise_tex, repeat_samp);
        float _e320 = noise_f((p_72.xz - next) * 0.115f, noise_tex, repeat_samp);
        float stream = metal::mix(_e315, _e320, weight_1);
        float _e329 = g.eye.w;
        metal::float2 _e335 = gradient_f((p_72.xz + (metal::mkfloat2(-0.31f, 0.24f) * _e329)) / metal::mkfloat2(298.0f), noise_tex, repeat_samp);
        metal::float2 _e340 = rotate_f(p_72.xz, 1.6f);
        float _e347 = g.eye.w;
        metal::float2 _e353 = gradient_f((_e340 + (metal::mkfloat2(0.27f, -0.11f) * _e347)) / metal::mkfloat2(95.0f), noise_tex, repeat_samp);
        metal::float2 micro = (_e335 * 0.14f) + (_e353 * 0.052f);
        metal::float2 ripples = ((micro * metal::mix(0.44f, 1.0f, _e266)) + ((current * (stream - 0.5f)) * 0.055f)) * (1.0f - metal::smoothstep(95.0f, 675.0f, dist_16));
        bool _e378 = period_has_f(PERIOD_STRONG_WAVES, g);
        float wind = _e378 ? metal::mix(1.62f, 1.0f, _e266) : 1.0f;
        bool _e394 = period_has_f(PERIOD_STRONG_WAVES, g);
        float jitter = _e394 ? ((0.52f + (0.64f * stream)) * (1.0f - (0.8f * metal::smoothstep(300.0f, 1800.0f, dist_16)))) : 1.0f;
        metal::float3 slopes = ((metal::mkfloat3(-(_e263.y), 0.0f, -(_e263.z)) * metal::mix(0.42f, 0.85f, _e266)) * jitter) + metal::mkfloat3(ripples.x, 0.0f, ripples.y);
        metal::float4 _e415 = g.eye;
        metal::float3 incoming_1 = metal::normalize(s_22.p - _e415.xyz);
        metal::float3 water_n = metal::normalize(((s_22.n.y >= 0.0f) ? s_22.n : -(s_22.n)) + ((slopes * wind) * (1.0f - (0.64f * metal::smoothstep(0.7f, 5.0f, footprint_1)))));
        metal::float3 mirror_ray = metal::reflect(incoming_1, water_n);
        float _e442 = bed_f(p_72.xz, height_tex);
        float depth_4 = metal::max(0.0f, p_72.y - _e442);
        float _e447 = sat_f(metal::dot(-(incoming_1), water_n));
        float optical = depth_4 * (1.0f + metal::rsqrt(0.44f + ((0.56f * _e447) * _e447)));
        float sediment = metal::smoothstep(0.02f, 0.45f, _e266);
        metal::float3 transmission = metal::exp(-(optical) * metal::mix(metal::mkfloat3(0.33f, 0.155f, 0.147f), metal::mkfloat3(0.64f, 0.39f, 0.44f), sediment));
        metal::float3 bottom_1 = metal::mix(metal::mkfloat3(0.172f, 0.157f, 0.118f), metal::mkfloat3(0.113f, 0.112f, 0.085f), sediment);
        metal::float3 scatter_1 = metal::mix(metal::mkfloat3(0.009f, 0.033f, 0.046f), metal::mkfloat3(0.015f, 0.039f, 0.038f), sediment);
        float _e496 = twilight_f(g);
        metal::float3 fill_2 = metal::mix(metal::mkfloat3(1.0f), metal::mkfloat3(0.61f, 0.48f, 0.63f), _e496);
        bool _e504 = period_has_f(PERIOD_LIT_WATER, g);
        metal::float3 floor = metal::mix(scatter_1, bottom_1, transmission) * (_e504 ? metal::mkfloat3(0.7f, 0.34f, 0.62f) : fill_2);
        float _e516 = noise_f((p_72.xz * 0.087f) + (0.08f * metal::mkfloat2(_e263.y, _e263.z)), noise_tex, repeat_samp);
        float braid = metal::mix(_e516, stream, _e266);
        float _e524 = noise_f((p_72.xz - advect) * metal::mkfloat2(0.31f, 0.135f), noise_tex, repeat_samp);
        float _e531 = noise_f((p_72.xz - next) * metal::mkfloat2(0.31f, 0.135f), noise_tex, repeat_samp);
        float riffles = (rapid * metal::mix(_e524, _e531, weight_1)) * metal::smoothstep(0.38f, 0.74f, braid);
        float _e547 = noise_f((p_72.xz * 0.54f) + metal::mkfloat2(_e263.x), noise_tex, repeat_samp);
        float whitewater = metal::smoothstep(0.55f, 0.81f, stream) * (0.48f + (0.52f * _e547));
        float _e568 = g.eye.w;
        foam_1 = metal::max(((1.0f - metal::smoothstep(0.16f, 0.91f, depth_4)) * metal::smoothstep(0.46f, 0.81f, braid)) * (0.34f + (0.23f * metal::sin((_e263.x * 4.0f) + _e568))), (riffles * whitewater) * (0.2f + (0.56f * (1.0f - metal::smoothstep(1.0f, 7.0f, depth_4)))));
        float grazing_1 = 1.0f - _e447;
        float fresnel_3 = (0.046f + (0.83f * metal::pow(grazing_1, 4.0f))) * (1.0f - (0.58f * rapid));
        bool _e608 = period_has_f(PERIOD_LIT_WATER, g);
        if (_e608) {
            froth_color = metal::mkfloat3(0.5f, 0.36f, 0.51f);
        }
        bool _e614 = period_has_f(PERIOD_COAST_SPRAY, g);
        if (((_e614 && (_e266 < 0.95f)) && (depth_4 < 4.2f)) && (dist_16 < 1960.0f)) {
            float _e624 = foam_1;
            float _e627 = shore_wash_f(p_72.xz, depth_4, dist_16, 1.0f, braid, g, noise_tex, repeat_samp);
            foam_1 = metal::max(_e624, _e627 * (1.0f - _e266));
        }
        float _e634 = vis_3;
        float _e636 = sat_f(light_5 * _e634);
        float _e638 = vis_3;
        float _e640 = water_light_f(light_5 * _e638);
        bool _e642 = period_has_f(PERIOD_LIT_WATER, g);
        float exposure_4 = _e90 ? 1.0f : (_e642 ? _e640 : metal::mix(0.65f, 1.0f, _e636));
        bool _e649 = period_has_f(PERIOD_LIT_WATER, g);
        float _e652 = vis_3;
        float _e654 = sat_f(light_5 * _e652);
        float shade_lake = metal::mix(_e649 ? 0.24f : 0.46f, 1.0f, _e654);
        metal::float3 _e656 = water_radiance_f(p_72, mirror_ray, dist_16, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        metal::float3 shore = _e656 * metal::mix(1.0f, exposure_4, 0.14f + (0.6f * rapid));
        metal::float2 foot_3 = metal::abs(p_72.xz - metal::mkfloat2(-7936.0f, 4912.0f));
        float pier = metal::min(metal::max(foot_3.x - 18.0f, foot_3.y - 4.0f), metal::max(foot_3.x - 2.5f, metal::abs(p_72.z - 4948.0f) - 32.0f));
        float pitch_6 = metal::clamp(metal::rint(((p_72.x + 7936.0f) / 4.8f) + 2.5f), 0.0f, 5.0f);
        metal::float2 mooring = p_72.xz - metal::mkfloat2(-7936.0f + (4.8f * (pitch_6 - 2.5f)), 4905.2f);
        float hull = metal::length(mooring * metal::mkfloat2(1.04f, 0.41f));
        float hull_ao = 0.44f + (0.56f * metal::smoothstep(0.32f, 1.39f, hull + (0.42f * _e263.x)));
        float contact_2 = (0.64f + (0.36f * metal::smoothstep(-1.0f, 2.56f, pier + (0.53f * _e263.x)))) * hull_ao;
        metal::float3 lake_2 = metal::mix((floor * (0.95f + (0.1f * braid))) * shade_lake, shore, fresnel_3) * contact_2;
        metal::float4 _e747 = g.sun;
        float _e750 = sat_f(metal::dot(mirror_ray, _e747.xyz));
        float _e758 = vis_3;
        bool _e761 = period_has_f(PERIOD_LIT_WATER, g);
        float rim_3 = (metal::pow(_e750, 465.0f) * 0.93f) * (_e761 ? metal::smoothstep(0.04f, 0.45f, _e758) : 1.0f);
        metal::float3 _e764 = sunColor_f(g);
        float _e767 = vis_3;
        metal::float3 _e770 = froth_color;
        float _e772 = foam_1;
        surface = metal::mix(lake_2 + (((rim_3 * _e764) * light_5) * _e767), _e770 * shade_lake, _e772);
        if (s_22.paint.w > 0.5f) {
            float plunge = metal::smoothstep(0.52f, 2.5f, s_22.paint.y) * metal::smoothstep(0.14f, 0.7f, _e266);
            bool east_1 = p_72.x > 7300.0f;
            bool upper_2 = p_72.z < -5700.0f;
            metal::float2 pivot_3 = (p_72.x < 3500.0f) ? metal::mkfloat2(3276.0f, -4989.0f) : (east_1 ? metal::mkfloat2(9048.0f, -4722.0f) : (upper_2 ? metal::mkfloat2(5071.0f, -7345.0f) : metal::mkfloat2(5637.0f, -4207.0f)));
            metal::float2 lateral_2 = (p_72.x < 3500.0f) ? metal::mkfloat2(0.9f, 0.436f) : (east_1 ? metal::mkfloat2(0.841f, 0.541f) : (upper_2 ? metal::mkfloat2(0.982f, 0.189f) : metal::mkfloat2(0.985f, 0.173f)));
            float _e838 = g.eye.w;
            float _e845 = noise3__f((p_72 * 0.04f) + metal::mkfloat3(0.0f, _e838 * 0.45f, 0.0f), noise_tex, repeat_samp);
            float crossflow = metal::dot(p_72.xz - pivot_3, lateral_2) + (1.6f * _e845);
            float _e853 = sat_f(s_22.paint.w - 1.0f);
            float _e862 = g.eye.w;
            float _e867 = noise_f(metal::mkfloat2(crossflow * 0.081f, (p_72.y * 0.009f) + (_e862 * 0.23f)), noise_tex, repeat_samp);
            float _e875 = g.eye.w;
            float _e882 = noise_f(metal::mkfloat2((crossflow * 0.32f) + _e867, (p_72.y + (31.0f * _e875)) * 0.042f), noise_tex, repeat_samp);
            float _e892 = g.eye.w;
            float _e899 = noise_f(metal::mkfloat2((crossflow * 0.77f) + (0.33f * _e867), (p_72.y + (47.0f * _e892)) * 0.078f), noise_tex, repeat_samp);
            float strands = metal::smoothstep(0.22f, 0.79f, ((0.42f * _e867) + (0.38f * _e882)) + (0.2f * _e899));
            metal::float3 aerated = metal::mix(metal::mkfloat3(0.037f, 0.144f, 0.165f), metal::mkfloat3(0.53f, 0.67f, 0.725f), 0.07f + (0.89f * strands));
            float wash = metal::smoothstep(0.034f, 0.29f, s_22.paint.y) * _e266;
            float breaking = metal::smoothstep(0.44f, 0.82f, (stream + (0.18f * (braid - 0.5f))) + (0.22f * (_e899 - 0.5f)));
            metal::float3 _e943 = surface;
            surface = metal::mix(_e943, metal::mkfloat3(0.52f, 0.68f, 0.73f) * shade_lake, (wash * breaking) * 0.57f);
            float froth = metal::smoothstep(0.17f, 0.81f, (_e853 * 1.28f) + (0.49f * (stream - 0.45f))) * metal::smoothstep(0.01f, 0.16f, _e853);
            float _e975 = g.eye.w;
            float _e980 = noise_f((p_72.xz * 0.16f) + metal::mkfloat2(_e975 * 0.83f), noise_tex, repeat_samp);
            float spray = metal::smoothstep(0.22f, 0.76f, _e980 + (0.44f * (stream - 0.5f)));
            metal::float3 _e987 = surface;
            surface = metal::mix(_e987, metal::mkfloat3(0.57f, 0.73f, 0.77f) * shade_lake, froth * (0.51f + (0.49f * spray)));
            metal::float3 _e999 = surface;
            float _e1002 = vis_3;
            surface = metal::mix(_e999, aerated * metal::mix(0.38f, 1.0f, light_5 * _e1002), plunge);
        }
        bool _e1007 = sunset_f(g);
        if (_e1007 && (s_22.paint.w > 0.5f)) {
            metal::float3 _e1017 = surface;
            surface = _e1017 * metal::mkfloat3(1.03f, 0.67f, 0.84f);
        }
        metal::float3 _e1019 = surface;
        metal::float3 _e1021 = fog_f(_e1019, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
        metal::float4 _e1022 = tonemap_f(_e1021);
        return _e1022;
    } else {
        if (s_22.part < 0.5f) {
            metal::float4 _e1030 = g.pavement.inner[0];
            if (metal::all(metal::abs(runway_q) < _e1030.zw)) {
                float _e1039 = noise_f(p_72.xz * 0.84f, noise_tex, repeat_samp);
                metal::float3 _e1040 = runway_f(metal::mkfloat3(0.0f), runway_q, _e1039, dist_16, footprint_1, g, noise_tex, repeat_samp);
                c_23 = _e1040;
                if (dist_16 < 380.0f) {
                    float _e1046 = noise_f(p_72.xz * 3.31f, noise_tex, repeat_samp);
                    metal::float3 _e1051 = c_23;
                    c_23 = _e1051 * (0.92f + (_e1046 * 0.16f));
                }
                float _e1059 = vis_3;
                vis_3 = _e1059 * (1.0f - (0.97f * s_22.paint.w));
                metal::float3 _e1061 = c_23;
                metal::float3 _e1062 = n_27;
                float _e1063 = vis_3;
                float _e1068 = jet_1;
                float _e1070 = gear_contact_f(s_22.p, g);
                metal::float3 _e1071 = ground_radiance_f(_e1061, p_72, _e1062, dist_16, light_5 * _e1063, s_22.part, s_22.paint.xyz, _e1068, _e1070, g, height_tex);
                metal::float3 _e1073 = fog_f(_e1071, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                metal::float4 _e1074 = tonemap_f(_e1073);
                return _e1074;
            }
            float _e1088 = fbm_f((p_72.xz + metal::mkfloat2(p_72.y * 0.21f, p_72.y * 0.14f)) * 0.026f, noise_tex, repeat_samp);
            float _e1092 = n_27.y;
            float rock_3 = metal::smoothstep(0.196f, 0.517f, (1.0f - _e1092) + (0.16f * _e1088));
            float _e1102 = fbm_f(p_72.xz * 0.0031f, noise_tex, repeat_samp);
            metal::float3 fields = metal::mix(metal::mkfloat3(0.067f, 0.133f, 0.047f), metal::mkfloat3(0.36f, 0.32f, 0.137f), _e1102 * _e1102);
            c_23 = metal::mix(fields, metal::mkfloat3(0.013f, 0.066f, 0.042f), metal::smoothstep(0.46f, 0.66f, (_e1088 * 0.41f) + (_e1102 * 0.59f)));
            metal::float3 _e1126 = c_23;
            c_23 = metal::mix(_e1126, metal::mkfloat3(0.148f, 0.136f, 0.115f) * (0.53f + (_e1088 * 0.97f)), rock_3);
            metal::float3 _e1146 = c_23;
            c_23 = metal::mix(metal::mkfloat3(0.61f, 0.467f, 0.261f) * (0.79f + (0.26f * _e1088)), _e1146, metal::smoothstep(0.55f, 5.8f, p_72.y + (2.0f * _e1102)));
            float _e1173 = fbm_f(metal::mkfloat2((p_72.x * 0.031f) + (p_72.z * 0.026f), (p_72.y * 0.064f) + (metal::sin(p_72.z * 0.004f) * 0.66f)), noise_tex, repeat_samp);
            float _e1186 = fbm_f(metal::mkfloat2((p_72.z + (p_72.x * 0.67f)) * 0.018f, (p_72.y * 0.009f) + _e1102), noise_tex, repeat_samp);
            float _e1204 = fbm_f(metal::mkfloat2((p_72.x - p_72.z) * 0.02f, ((p_72.y + (p_72.x * 0.037f)) + (p_72.z * 0.17f)) * 0.151f), noise_tex, repeat_samp);
            metal::float3 _e1212 = c_23;
            c_23 = _e1212 * ((0.4f + (_e1088 * 0.45f)) + (_e1173 * 0.27f));
            metal::float3 _e1223 = c_23;
            c_23 = _e1223 * metal::mix(1.0f, (0.49f + (_e1186 * 0.52f)) + (_e1204 * 0.44f), rock_3);
            float _e1228 = n_27.y;
            float grove = ((1.0f - metal::smoothstep(0.31f, 0.58f, 1.0f - _e1228)) * metal::smoothstep(15.0f, 100.0f, p_72.y)) * (1.0f - metal::smoothstep(760.0f, 1190.0f, p_72.y));
            metal::float3 _e1246 = c_23;
            float _e1254 = noise_f(p_72.xz * 0.25f, noise_tex, repeat_samp);
            c_23 = metal::mix(_e1246, metal::mkfloat3(0.013f, 0.067f, 0.034f) * (0.48f + (_e1254 * 0.91f)), grove * metal::smoothstep(0.32f, 0.65f, _e1102));
            float _e1283 = fbm_f(metal::mkfloat2((((p_72.x * 0.75f) - p_72.z) * 0.0065f) + (_e1102 * 0.82f), (p_72.y + (p_72.z * 0.26f)) * 0.019f), noise_tex, repeat_samp);
            float _e1289 = noise_f((p_72.xz * 0.134f) + metal::mkfloat2(_e1102), noise_tex, repeat_samp);
            float _e1293 = noise_f(p_72.xz * 0.284f, noise_tex, repeat_samp);
            float canopy = _e1289 + (0.39f * _e1293);
            float local_7 = metal::mix(1.0f, 0.32f + (0.99f * canopy), grove);
            metal::float3 _e1313 = c_23;
            c_23 = _e1313 * ((local_7 * (0.75f + (0.43f * _e1283))) * (0.88f + (0.22f * _e1186)));
            metal::float3 _e1315 = crags_f(p_72, footprint_1, noise_tex, repeat_samp);
            metal::float3 outcrop = _e1315 * ((0.61f + (0.57f * _e1283)) + (0.35f * _e1088));
            metal::float3 _e1324 = c_23;
            c_23 = metal::mix(_e1324, outcrop, (0.84f * rock_3) * (1.0f - metal::smoothstep(890.0f, 1270.0f, (p_72.y - (400.0f * rock_3)) + ((_e1088 - 0.5f) * 262.0f))));
            metal::float3 _e1351 = c_23;
            c_23 = _e1351 * (1.0f - ((0.19f * metal::smoothstep(0.42f, 0.76f, _e1173)) * rock_3));
            if (p_72.y > SNOW_START) {
                metal::float3 _e1356 = n_27;
                metal::float4 _e1357 = snowpack_f(p_72, _e1356, _e1088, noise_tex, repeat_samp);
                metal::float3 _e1358 = c_23;
                c_23 = metal::mix(_e1358, _e1357.xyz, _e1357.w);
                exposed = 1.0f - _e1357.w;
            }
            float _e1365 = exposed;
            if ((rock_3 * _e1365) > 0.001f) {
                metal::float3 _e1369 = n_27;
                metal::float3 _e1370 = n_27;
                metal::float3 _e1371 = rock_face_f(p_72, _e1370, footprint_1, noise_tex, repeat_samp);
                float _e1372 = exposed;
                n_27 = metal::normalize(metal::mix(_e1369, _e1371, rock_3 * _e1372));
            }
            float _e1382 = vis_3;
            vis_3 = _e1382 * (1.0f - (0.97f * s_22.paint.w));
            metal::float3 _e1390 = c_23;
            c_23 = _e1390 * (1.0f - (0.2f * s_22.paint.w));
            float _e1395 = noise_f(p_72.xz * 0.72f, noise_tex, repeat_samp);
            float _e1399 = noise_f(p_72.xz * 0.121f, noise_tex, repeat_samp);
            float wetline = (p_72.y + (0.54f * _e1395)) + (0.71f * _e1399);
            if ((p_72.y > 690.0f) && (p_72.y < 1292.0f)) {
                bool west = (((p_72.x + 6800.0f) * (p_72.x + 6800.0f)) + ((p_72.z - 4340.0f) * (p_72.z - 4340.0f))) < 8317440.0f;
                bool east_2 = (((p_72.x - 8920.0f) * (p_72.x - 8920.0f)) + ((p_72.z + 7930.0f) * (p_72.z + 7930.0f))) < 7182400.0f;
                if (west || east_2) {
                    float h_10 = p_72.y - (west ? 738.0f : 1264.0f);
                    float rim_4 = (metal::smoothstep(-1.0f, 0.3f, h_10) * (1.0f - metal::smoothstep(0.75f, 6.8f, h_10 + (_e1399 * 2.0f)))) * 0.88f;
                    metal::float3 gravel = metal::mix(metal::mkfloat3(0.14f, 0.127f, 0.095f), metal::mkfloat3(0.32f, 0.285f, 0.216f), _e1395);
                    metal::float3 _e1477 = c_23;
                    c_23 = metal::mix(_e1477, gravel * (0.55f + (0.45f * metal::smoothstep(0.2f, 2.1f, h_10))), rim_4);
                }
            }
            float tide = (1.0f - metal::smoothstep(1.0f, 2.48f, wetline)) * metal::smoothstep(-2.5f, 0.0f, p_72.y);
            metal::float3 _e1501 = c_23;
            c_23 = _e1501 * (1.0f - (tide * 0.47f));
            if ((p_72.y < 5.9f) && (dist_16 < 740.0f)) {
                float beach = 1.0f - metal::smoothstep(1.9f, 5.9f, p_72.y);
                metal::float2 _e1517 = rotate_f(p_72.xz, 0.61f);
                metal::float2 dunes = _e1517 * metal::mkfloat2(0.57f, 2.29f);
                float _e1528 = noise_f(dunes * 0.077f, noise_tex, repeat_samp);
                float dune = metal::sin((dunes.y + (4.07f * _e1399)) + (_e1528 * 6.42f));
                float _e1536 = noise_f(p_72.xz * 7.25f, noise_tex, repeat_samp);
                float close = 1.0f - metal::smoothstep(0.08f, 0.41f, footprint_1);
                float grain_4 = ((0.28f * (_e1536 - 0.5f)) - (0.33f * metal::smoothstep(0.83f, 0.97f, _e1536))) * close;
                float line_1 = 0.16f * metal::smoothstep(0.66f, 0.81f, _e1395);
                metal::float3 _e1576 = c_23;
                c_23 = _e1576 * (1.0f + ((beach * ((((0.064f * dune) + grain_4) + (0.14f * (_e1399 - 0.5f))) - line_1)) * (1.0f - metal::smoothstep(430.0f, 740.0f, dist_16))));
                metal::float3 _e1584 = c_23;
                c_23 = _e1584 + ((metal::mkfloat3(0.004f, 0.012f, 0.02f) * beach) * tide);
            }
            float _e1589 = n_27.y;
            float flats = (metal::smoothstep(0.68f, 0.95f, _e1589) * metal::smoothstep(2.0f, 8.0f, p_72.y)) * (1.0f - metal::smoothstep(670.0f, 1010.0f, p_72.y));
            metal::float2 _e1605 = rotate_f(p_72.xz, 0.417f);
            float _e1612 = noise_f((_e1605 * metal::mkfloat2(0.064f, 0.48f)) + metal::mkfloat2(_e1283), noise_tex, repeat_samp);
            float _e1619 = noise_f((_e1605 * 0.109f) + metal::mkfloat2(_e1399 * 0.24f), noise_tex, repeat_samp);
            float _e1624 = noise_f(_e1605 * metal::mkfloat2(0.61f, 1.31f), noise_tex, repeat_samp);
            float fieldWear = metal::smoothstep(0.43f, 0.8f, ((0.41f * _e1102) + (0.35f * _e1619)) + (0.24f * _e1399));
            metal::float3 turf = metal::mix(metal::mkfloat3(0.041f, 0.088f, 0.034f), metal::mkfloat3(0.252f, 0.2f, 0.091f), fieldWear);
            metal::float3 _e1645 = c_23;
            c_23 = metal::mix(_e1645, turf, (0.42f * flats) * (1.0f - (0.72f * grove)));
            metal::float3 _e1683 = c_23;
            c_23 = _e1683 * (1.0f + (flats * (((0.34f * (_e1619 - 0.5f)) + ((0.23f * (_e1612 - 0.5f)) * (1.0f - metal::smoothstep(0.6f, 2.2f, footprint_1)))) + ((0.24f * (_e1624 - 0.5f)) * (1.0f - metal::smoothstep(0.18f, 0.8f, footprint_1))))));
            metal::float3 _e1685 = street_contact_f(p_72, dist_16, blocks, _buffer_sizes);
            metal::float3 _e1686 = c_23;
            metal::float3 _e1687 = n_27;
            metal::float3 _e1688 = neighbourhood_f(_e1686, p_72, footprint_1, _e1687, noise_tex, repeat_samp);
            c_23 = _e1688;
            float _e1692 = n_27.y;
            float lotMask = metal::smoothstep(0.87f, 0.98f, _e1692) * metal::smoothstep(1.3f, 3.5f, p_72.y);
            metal::float3 _e1699 = c_23;
            c_23 = metal::mix(_e1699, metal::mkfloat3(0.029f, 0.086f, 0.024f) * (0.66f + (0.72f * _e1619)), (_e1685.z * lotMask) * 0.93f);
            if (_e1685.y > 0.0f) {
                metal::float2 slab_2 = p_72.xz / metal::mkfloat2(3.6f);
                metal::float2 joint_6 = metal::abs(metal::fract(slab_2) - metal::mkfloat2(0.5f)) * 3.6f;
                float cut_2 = (1.0f - metal::smoothstep(0.009f, 0.024f + (footprint_1 * 0.45f), metal::min(joint_6.x, joint_6.y))) * (1.0f - metal::smoothstep(0.05f, 0.47f, footprint_1));
                float _e1753 = noise_f(metal::floor(slab_2 + metal::mkfloat2(0.5f)), noise_tex, repeat_samp);
                metal::float3 cement = metal::mkfloat3(0.272f, 0.264f, 0.244f) * (((0.73f + (0.18f * _e1753)) + (0.32f * _e1624)) - (0.29f * cut_2));
                metal::float3 _e1765 = c_23;
                c_23 = metal::mix(_e1765, cement, _e1685.y * lotMask);
            }
            metal::float3 _e1769 = c_23;
            metal::float3 _e1770 = city_floor_f(_e1769, p_72, footprint_1, g, noise_tex, repeat_samp, blocks, _buffer_sizes);
            c_23 = _e1770 * _e1685.x;
            metal::float3 _e1773 = c_23;
            metal::float3 _e1774 = n_27;
            metal::float3 _e1775 = resort_sand_f(_e1773, p_72, _e1774, noise_tex, repeat_samp);
            c_23 = _e1775;
            metal::float3 _e1776 = c_23;
            metal::float4 _e1781 = g.pavement.inner[0];
            float _e1787 = noise_f(p_72.xz * 0.84f, noise_tex, repeat_samp);
            metal::float3 _e1788 = runway_f(_e1776, p_72.xz - _e1781.xy, _e1787, dist_16, footprint_1, g, noise_tex, repeat_samp);
            c_23 = _e1788;
            if (dist_16 < 380.0f) {
                float _e1794 = noise_f(p_72.xz * 3.31f, noise_tex, repeat_samp);
                metal::float3 _e1799 = c_23;
                c_23 = _e1799 * (0.92f + (_e1794 * 0.16f));
            }
            if ((dist_16 > 2170.0f) && !(airport_2)) {
                metal::float3 _e1805 = c_23;
                metal::float3 _e1806 = n_27;
                float _e1807 = vis_3;
                metal::float3 _e1812 = land_radiance_f(_e1805, p_72, _e1806, dist_16, light_5 * _e1807, s_22.part, s_22.paint.xyz, g, height_tex);
                metal::float3 _e1814 = fog_f(_e1812, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                metal::float4 _e1815 = tonemap_f(_e1814);
                metal::float4 _e1816 = hills_f(s_22, g, noise_tex, repeat_samp, twilight_map, sky_volume, nativeScene, surfaceColors, blocks, _buffer_sizes);
                return metal::mix(_e1815, _e1816, metal::smoothstep(3290.0f, 5180.0f, dist_16));
            }
        } else {
            if (s_22.part >= 90.0f) {
                metal::float4 _e1827 = g.eye;
                metal::float3 _e1831 = n_27;
                metal::float3 _e1833 = sky_from_f(p_72, metal::reflect(metal::normalize(s_22.p - _e1827.xyz), _e1831), g, noise_tex, repeat_samp, twilight_map);
                if (s_22.paint.w == 4.0f) {
                    metal::float3 _e1838 = c_23;
                    metal::float3 _e1842 = fog_f(_e1838 * 2.5f, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                    metal::float4 _e1843 = tonemap_f(_e1842);
                    return _e1843;
                }
                if (s_22.paint.w == 3.0f) {
                    metal::float3 _e1848 = c_23;
                    c_23 = (0.42f * _e1848) + (0.61f * _e1833);
                }
                if (s_22.paint.w == 2.0f) {
                    metal::float3 _e1858 = c_23;
                    c_23 = metal::mix(_e1858, _e1833, 0.29f);
                }
                metal::float4 _e1864 = g.eye;
                metal::float3 _e1868 = n_27;
                metal::float3 glint = metal::reflect(metal::normalize(s_22.p - _e1864.xyz), _e1868);
                metal::float4 _e1873 = g.eye;
                metal::float3 _e1877 = n_27;
                float facing_1 = 1.0f - metal::abs(metal::dot(metal::normalize(s_22.p - _e1873.xyz), _e1877));
                metal::float4 _e1884 = g.sun;
                float _e1887 = sat_f(metal::dot(glint, _e1884.xyz));
                float _e1892 = vis_3;
                float coat_1 = (metal::pow(_e1887, 93.0f) * 0.79f) * _e1892;
                metal::float3 _e1894 = c_23;
                metal::float3 _e1902 = sunColor_f(g);
                c_23 = metal::mix(_e1894, _e1833, 0.037f + (((0.137f * facing_1) * facing_1) * facing_1)) + (coat_1 * _e1902);
                float _e1908 = noise_f(p_72.xz * 3.7f, noise_tex, repeat_samp);
                metal::float3 _e1913 = c_23;
                c_23 = _e1913 * (0.965f + (0.062f * _e1908));
            } else {
                if (s_22.part == 88.0f) {
                    metal::float4 _e1921 = g.eye;
                    metal::float3 v_34 = metal::normalize(s_22.p - _e1921.xyz);
                    metal::float3 _e1925 = n_27;
                    metal::float3 _e1927 = sky_from_f(p_72, metal::reflect(v_34, _e1925), g, noise_tex, repeat_samp, twilight_map);
                    float _e1929 = c_23.z;
                    float _e1931 = c_23.x;
                    if (_e1929 > (_e1931 + 0.06f)) {
                        metal::float3 _e1935 = n_27;
                        float _e1940 = sat_f(1.0f - metal::abs(metal::dot(v_34, _e1935)));
                        float tint_5 = 0.24f + (0.53f * metal::pow(_e1940, 4.0f));
                        float band_4 = 1.0f - metal::smoothstep(0.06f, 0.23f, metal::abs(metal::fract((p_72.x + p_72.z) * 0.72f) - 0.5f));
                        metal::float3 _e1961 = c_23;
                        c_23 = metal::mix(_e1961, _e1927, tint_5) * (0.77f + (0.24f * band_4));
                    } else {
                        metal::float3 _e1970 = c_23;
                        c_23 = _e1970 + (0.071f * _e1927);
                    }
                } else {
                    if (s_22.part == 87.0f) {
                        metal::float4 _e1978 = g.eye;
                        metal::float3 _e1982 = n_27;
                        float _e1985 = sat_f(metal::abs(metal::dot(metal::normalize(s_22.p - _e1978.xyz), _e1982)));
                        float rim_5 = metal::pow(1.0f - _e1985, 3.0f);
                        metal::float3 _e1992 = horizon_f(g);
                        metal::float3 _e1994 = c_23;
                        c_23 = _e1994 + ((0.13f * rim_5) * _e1992);
                    } else {
                        if (s_22.part == 86.0f) {
                            float shelf_1 = s_22.paint.w;
                            float _e2007 = noise3__f((p_72 * 0.416f) + metal::mkfloat3(shelf_1 * 5.0f), noise_tex, repeat_samp);
                            float _e2015 = noise3__f((p_72 * metal::mkfloat3(0.95f, 3.0f, 1.4f)) + metal::mkfloat3(_e2007), noise_tex, repeat_samp);
                            float _e2018 = noise3__f(p_72 * 5.1f, noise_tex, repeat_samp);
                            float _e2022 = n_27.y;
                            float _e2023 = sat_f(_e2022);
                            float moss = metal::smoothstep(0.63f, 0.98f, _e2015 + (0.25f * _e2023)) * metal::smoothstep(0.67f, 1.7f, p_72.y);
                            metal::float3 _e2034 = surface_swell_f(p_72.xz, g);
                            float _e2043 = noise_f(p_72.xz * 0.71f, noise_tex, repeat_samp);
                            float waterline = ((_e2034.x * 0.36f) + 0.63f) + (0.32f * _e2043);
                            float damp = 1.0f - metal::smoothstep(waterline - 0.19f, waterline + 0.55f, p_72.y);
                            metal::float3 lichen = metal::mkfloat3(0.203f, 0.227f, 0.06f) * (0.56f + (0.51f * _e2018));
                            float mica = ((0.66f + (0.38f * _e2007)) + (0.35f * (_e2015 - 0.5f))) + (0.17f * _e2018);
                            metal::float3 _e2076 = c_23;
                            c_23 = metal::mix(_e2076 * mica, lichen, moss * 0.49f);
                            metal::float4 _e2084 = g.eye;
                            metal::float3 _e2088 = n_27;
                            metal::float4 _e2092 = g.sun;
                            float _e2095 = sat_f(metal::dot(metal::reflect(metal::normalize(s_22.p - _e2084.xyz), _e2088), _e2092.xyz));
                            float spec = metal::pow(_e2095, 57.0f);
                            metal::float3 _e2098 = c_23;
                            metal::float3 _e2099 = c_23;
                            metal::float3 _e2107 = sunColor_f(g);
                            float _e2111 = vis_3;
                            c_23 = metal::mix(_e2098, ((_e2099 * 0.54f) + metal::mkfloat3(0.01f, 0.026f, 0.026f)) + (((_e2107 * 0.37f) * spec) * _e2111), damp);
                        } else {
                            if (s_22.part == 85.0f) {
                                metal::float2 line_2 = metal::mkfloat2(metal::dot(p_72.xz, metal::mkfloat2(0.487f, 0.81f)), p_72.y);
                                float wood_2 = 1.0f - metal::smoothstep(0.005f, 0.028f + footprint_1, metal::abs(metal::fract(line_2.y * 6.0f) - 0.5f));
                                float _e2145 = noise_f(metal::mkfloat2(line_2.x * 1.45f, line_2.y * 22.0f), noise_tex, repeat_samp);
                                float _e2149 = noise_f(p_72.xz * 0.33f, noise_tex, repeat_samp);
                                metal::float3 _e2166 = c_23;
                                c_23 = _e2166 * (((0.76f + (0.26f * _e2149)) + (0.22f * _e2145)) - ((0.23f * wood_2) * (1.0f - metal::smoothstep(0.021f, 0.22f, footprint_1))));
                                float _e2169 = n_27.y;
                                if ((_e2169 > 0.87f) && (p_72.x < -7800.0f)) {
                                    metal::float2 boards = metal::mkfloat2(p_72.x, p_72.z) * metal::mkfloat2(0.415f, 4.7f);
                                    metal::float2 gaps = metal::abs(metal::fract(boards) - metal::mkfloat2(0.5f));
                                    float _e2192 = curb_line_f(gaps.y, 0.063f, footprint_1 * 4.7f);
                                    float _e2194 = noise_f(metal::floor(boards), noise_tex, repeat_samp);
                                    metal::float3 _e2202 = c_23;
                                    c_23 = _e2202 * ((0.819f + (0.3f * _e2194)) - (0.23f * _e2192));
                                }
                            } else {
                                if (s_22.part == 3.5f) {
                                    const F1Surface valueF1 = f1_forward_f(s_22, p_72, n_27, dist_16, footprint_1, light_5, vis_3, c_23, g, noise_tex, repeat_samp, height_tex, twilight_map, sky_volume, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, blocks, _buffer_sizes);
                                    if (valueF1.complete) { return valueF1.color; }
                                    c_23 = valueF1.color.xyz;
                                } else {
                                    float _e2577 = n_27.y;
                                    if ((s_22.part < 1.5f) && (_e2577 < 0.7f)) {
                                        float k_10 = s_22.paint.w;
                                        float _e2585 = n_27.z;
                                        float _e2587 = n_27.x;
                                        metal::float2 uv_26 = metal::mkfloat2(metal::dot(p_72.xz, metal::normalize(metal::mkfloat2(_e2585, -(_e2587)) + metal::mkfloat2(0.00001f))) * (0.254f + (0.09f * k_10)), p_72.y * 0.292f);
                                        metal::float2 brick_1 = metal::abs(metal::fract(uv_26) - metal::mkfloat2(0.5f));
                                        float radius_4 = metal::clamp(footprint_1 * 0.127f, 0.003f, 0.35f);
                                        metal::float2 mask_5 = metal::mkfloat2(1.0f) - metal::smoothstep(metal::mkfloat2(0.416f, 0.32f) - metal::mkfloat2(radius_4), metal::mkfloat2(0.416f, 0.32f) + metal::mkfloat2(radius_4), brick_1);
                                        float blur_2 = metal::smoothstep(0.92f, 4.3f, footprint_1);
                                        float glazing_1 = (k_10 > 0.69f) ? 0.39f : 0.73f;
                                        float window_1 = metal::mix(mask_5.x * mask_5.y, glazing_1, blur_2);
                                        metal::float4 _e2643 = g.eye;
                                        metal::float3 view_2 = metal::normalize(s_22.p - _e2643.xyz);
                                        metal::float3 _e2647 = n_27;
                                        metal::float3 paneRay = metal::reflect(view_2, _e2647);
                                        if (window_1 > 0.0f) {
                                            metal::float3 _e2654 = n_27;
                                            float _e2655 = vis_3;
                                            metal::float3 _e2657 = n_27;
                                            metal::float4 _e2660 = g.sun;
                                            float _e2663 = sat_f(metal::dot(_e2657, _e2660.xyz));
                                            metal::float3 _e2665 = window_sky_f(p_72, paneRay, (light_5 * _e2655) * _e2663, g, noise_tex, repeat_samp, twilight_map);
                                            metal::float3 _e2666 = city_reflection_f(p_72, _e2654, paneRay, footprint_1, _e2665, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
                                            reflectedSky = _e2666;
                                        }
                                        metal::float3 _e2671 = reflectedSky;
                                        float _e2679 = noise_f(metal::floor(uv_26), noise_tex, repeat_samp);
                                        metal::float3 paneColor = (metal::mkfloat3(0.022f, 0.052f, 0.079f) + (_e2671 * (0.086f + (0.11f * k_10)))) + metal::mkfloat3(0.082f * metal::mix(_e2679, 0.5f, blur_2));
                                        float stripe_1 = 1.0f - metal::smoothstep(0.19f, 0.22f, metal::abs(metal::fract((p_72.y * 0.028f) + k_10) - 0.5f));
                                        metal::float3 _e2699 = c_23;
                                        c_23 = (metal::mix(_e2699, paneColor, window_1) * (0.8f + (0.2f * metal::smoothstep(8.0f, 62.0f, p_72.y)))) * (1.0f - (0.153f * stripe_1));
                                        if (k_10 < 0.21f) {
                                            metal::float3 _e2721 = c_23;
                                            c_23 = _e2721 * metal::mkfloat3(1.38f, 0.88f, 0.71f);
                                        }
                                    } else {
                                        if (s_22.part == 1.0f) {
                                            float _e2727 = slab_finish_f(p_72.xz, footprint_1, noise_tex, repeat_samp);
                                            metal::float3 _e2728 = c_23;
                                            c_23 = _e2728 * _e2727;
                                            if (((p_72.z < 8300.0f) && (p_72.z > 4200.0f)) && (metal::abs(p_72.x - 1010.0f) < 506.0f)) {
                                                float _e2747 = noise_f(p_72.xz * 0.49f, noise_tex, repeat_samp);
                                                float _e2752 = noise_f(metal::floor(p_72.xz * 0.25f), noise_tex, repeat_samp);
                                                float stains = metal::smoothstep(0.57f, 0.84f, (_e2747 * 0.61f) + (_e2752 * 0.39f));
                                                float tire_1 = metal::length((p_72.xz - metal::mkfloat2(1316.0f, 6436.0f)) * metal::mkfloat2(0.92f, 1.0f));
                                                float _e2777 = curb_line_f(metal::abs(tire_1 - 26.0f) - 0.98f, 0.171f, footprint_1);
                                                float turn = _e2777 * (1.0f - metal::smoothstep(0.19f, 1.06f, footprint_1));
                                                float apron_ao = metal::smoothstep(6.0f, 27.0f, metal::length((p_72.xz - metal::mkfloat2(1314.5f, 6425.0f)) * metal::mkfloat2(0.77f, 1.45f)));
                                                metal::float3 _e2812 = c_23;
                                                c_23 = _e2812 * ((((0.938f + (0.118f * _e2752)) - (0.235f * stains)) - (0.175f * turn)) * (0.76f + (0.24f * apron_ao)));
                                            }
                                        } else {
                                            if (s_22.part == 8.0f) {
                                                metal::float2 plane = metal::mkfloat2(p_72.x + p_72.z, p_72.y);
                                                metal::float2 pane = metal::fract(plane * metal::mkfloat2(0.374f, 0.323f));
                                                float edge_12 = metal::min(metal::abs(pane.x - 0.5f), metal::abs(pane.y - 0.5f));
                                                float trim = (1.0f - metal::smoothstep(0.012f, 0.043f, edge_12)) * (1.0f - metal::smoothstep(0.43f, 1.7f, footprint_1));
                                                metal::float3 _e2847 = n_27;
                                                metal::float3 _e2848 = c_23;
                                                float _e2849 = vis_3;
                                                metal::float3 _e2852 = facade_glass_f(p_72, _e2847, _e2848, light_5 * _e2849, footprint_1, false, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
                                                metal::float4 _e2856 = g.eye;
                                                metal::float3 ray_14 = metal::normalize(s_22.p - _e2856.xyz);
                                                metal::float3 _e2860 = n_27;
                                                float _e2863 = sat_f(metal::abs(metal::dot(ray_14, _e2860)));
                                                float oblique = 1.0f - _e2863;
                                                metal::float2 parallax = plane - (metal::mkfloat2(ray_14.x + ray_14.z, ray_14.y) * 1.46f);
                                                metal::float2 room_1 = metal::floor(parallax * metal::mkfloat2(0.078f, 0.233f));
                                                float _e2884 = noise_f(room_1 + metal::mkfloat2(1.7f), noise_tex, repeat_samp);
                                                float blinds = metal::smoothstep(0.27f, 0.76f, _e2884);
                                                float shade_6 = metal::fract(parallax.y * 0.233f);
                                                metal::float3 inside = metal::mix(metal::mkfloat3(0.022f, 0.044f, 0.058f), metal::mkfloat3(0.198f, 0.161f, 0.12f), blinds) * (0.51f + (0.47f * shade_6));
                                                float _e2910 = g.sun.w;
                                                float lamps_1 = metal::smoothstep(0.82f, 0.965f, shade_6) * (0.16f + (0.84f * (1.0f - _e2910)));
                                                c_23 = metal::mix(inside + (metal::mkfloat3(0.63f, 0.415f, 0.179f) * lamps_1), _e2852, 0.64f + (0.36f * oblique));
                                                metal::float3 _e2929 = c_23;
                                                c_23 = metal::mix(_e2929, metal::mkfloat3(0.174f, 0.219f, 0.241f), trim);
                                                metal::float3 _e2935 = c_23;
                                                metal::float3 _e2937 = fog_f(_e2935, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                                metal::float4 _e2938 = tonemap_f(_e2937);
                                                return _e2938;
                                            } else {
                                                if (s_22.part == 9.0f) {
                                                    float corrugation = metal::cos((p_72.x + p_72.z) * 15.6f) * (1.0f - metal::smoothstep(0.125f, 0.46f, footprint_1));
                                                    float reveal = metal::abs(metal::fract(p_72.y * 0.338f) - 0.5f);
                                                    float _e2970 = noise_f(metal::mkfloat2((p_72.x + p_72.z) * 0.45f, p_72.y * 0.04f), noise_tex, repeat_samp);
                                                    float _e2977 = noise_f(p_72.xz * 0.39f, noise_tex, repeat_samp);
                                                    float runoff = metal::smoothstep(0.62f, 0.91f, _e2970) * (0.19f + (0.18f * _e2977));
                                                    metal::float3 _e3006 = c_23;
                                                    c_23 = _e3006 * (((1.0f - runoff) * (0.95f + (0.076f * corrugation))) * (1.0f - ((0.205f * (1.0f - metal::smoothstep(0.012f, 0.037f, reveal))) * (1.0f - metal::smoothstep(0.32f, 2.0f, footprint_1)))));
                                                } else {
                                                    if (s_22.part == 4.0f) {
                                                        float _e3014 = g.sun.w;
                                                        metal::float3 _e3025 = fog_f((1.71f + (0.99f * (1.0f - _e3014))) * s_22.paint.xyz, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
                                                        metal::float4 _e3026 = tonemap_f(_e3025);
                                                        return _e3026;
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    if (landing_1) {
        float _e3030 = gear_contact_f(s_22.p, g);
        contact_1 = _e3030;
    }
    metal::float3 _e3031 = c_23;
    metal::float3 _e3032 = n_27;
    float _e3033 = vis_3;
    float _e3038 = jet_1;
    float _e3039 = contact_1;
    metal::float3 _e3040 = ground_radiance_f(_e3031, p_72, _e3032, dist_16, light_5 * _e3033, s_22.part, s_22.paint.xyz, _e3038, _e3039, g, height_tex);
    metal::float3 lit_9 = _e3040 * (1.0f - (0.18f * (base_5 ? 0.0f : s_22.occlusion.y)));
    metal::float3 _e3051 = fog_f(lit_9, s_22.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e3052 = tonemap_f(_e3051);
    return _e3052;
}
