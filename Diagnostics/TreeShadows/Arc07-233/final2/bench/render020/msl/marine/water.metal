    // render020 · 手写 MSL 乙第二轮 · marine/water：sea_fs 光追反射段及尾段（由 patch.py water() 原位替换）。
    // 冻结候选 Diagnostics/0.10.20/metal/ship/variants/D.metal，原段 sha256 见 patch.py WATER_SHA。
    // 只改实现：scene_ray 调用点、实参、次数不变；fog / tonemap / twilight_distance / marine_scatter
    // 调用次数与先后不变；period_has / at_night 仍按原样调用（D 的两常量不动）。
    //  1. 与命中无关的量全部在求交前算定：法线、反射线、镜面权重、色调、渐隐，以及尾段的
    //     遮挡项 glareRT、能见度 wrvRT、平面倒影项 mirrorRT。跨 scene_ray 不再存活的有
    //     v_39、slopeRT、ray_15、dist_16、_e252、fres、blocked、shine、reflection、mirrorTint。
    //  2. water_reflection_visibility(s_9.p) 内的 length(s_9.p - eye) 与 dist_16 = length(eye - s_9.p)
    //     逐位相同（取反不改平方），按原式内联并复用 dist_16，省去一次重算。
    //  3. 余晖远景分支按原式就地重算 v_39 与 off_1，不再跨求交携带。
    //  4. coverage == 0 时 mix(c_2, X, 0) 逐位等于 c_2（X 有限），跳过反弹混合；纯算术，无采样或求交。
    const bool litRT = period_has(PERIOD_LIT_WATER, g);
    float wrvRT = 0.0;
    {
        float elevation = metal::max(0.0, g.origin.y + g.eye.y);
        float near_sea = 1.0 / (1.0 + (elevation * 0.002));
        float ext = 0.000024 + (near_sea * ((0.00027 * sat(g.climate.x)) + (0.00059 * sat(g.climate.x - 1.0))));
        float cap = (g.atmosphere.x > 0.0) ? (3.912 / metal::max(g.atmosphere.x, 1.0)) : 0.0;
        wrvRT = metal::exp(-(dist_16) * metal::max(ext, cap));
    }
    const float glareRT = sat(((((g.optics.x > 0.5) ? metal::mix(0.062, 0.19, metal::smoothstep(0.18, 0.84, 1.0 - _e252)) : 0.163) + (0.72 * fres)) * (1.0 - foam)) * (1.0 - ((0.75 * metal::smoothstep(0.967, 0.999, shine)) * (1.0 - blocked))));
    const metal::float3 mirrorRT = (reflection * mirrorTint) * metal::sqrt(exposure_5);
    if ((g.optics.x > 0.5) && (dist_16 < 3900.0)) {
        const metal::float2 slopeRT = metal::mix((delta_5 * 0.44) + (chop * 0.16), chop, metal::smoothstep(62.0, 240.0, dist_16));
        const metal::float3 normalRT = metal::normalize(metal::float3(slopeRT.x, 1.0, slopeRT.y));
        const metal::float3 rayRT = metal::reflect(-(v_39), normalRT);
        const float specRT = litRT ? specular : (0.042 + (0.91 * metal::pow(1.0 - sat(metal::dot(v_39, normalRT)), 3.8)));
        const metal::float3 tintRT = litRT ? mirrorTint : metal::float3(0.77, 0.88, 0.94);
        const float fadeRT = 1.0 - metal::smoothstep(2350.0, 3900.0, dist_16);
        const Bounce hitRT = scene_ray((g.origin.xyz + s_9.p) + metal::float3(0.0, 0.035, 0.0), rayRT, dist_16 * 0.001, dist_16, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        coverage = hitRT.weight * fadeRT;
        if (coverage != 0.0) {
            const metal::float3 bounce_1 = metal::mix(body, (hitRT.rgb * exposure_5) * tintRT, specRT);
            c_2 = metal::mix(c_2, metal::mix(bounce_1, whitecap, foam), coverage);
        }
    }
    const metal::float3 foggedRT = fog(c_2, s_9.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    value = tonemap(foggedRT).xyz;
    if (afterglow(g)) {
        const metal::float3 ray_15b = g.eye.xyz - s_9.p;
        const float off_1 = metal::length(ray_15b.xz);
        if (off_1 > 23500.0) {
            const metal::float3 rd_13 = -(metal::normalize(g.eye.xyz - s_9.p));
            if ((g.atmosphere.x <= 0.0) && (g.climate.x == 0.0)) {
                const metal::float3 eye_11 = g.origin.xyz + g.eye.xyz;
                const float veil_1 = (1.0 - metal::smoothstep(0.0, 0.046, metal::abs(rd_13.y))) * metal::exp(-(metal::max(0.0, eye_11.y)) * 0.00144);
                const metal::float3 dusk_1 = twilight_distance(rd_13, eye_11, g, noise_tex, repeat_samp, twilight_map);
                const metal::float3 marine_1 = marine_scatter(rd_13, g);
                const metal::float3 far_3 = metal::mix(dusk_1, marine_1, 0.24 * veil_1);
                const metal::float4 farTone = tonemap(far_3);
                value = metal::mix(value, farTone.xyz, metal::smoothstep(23500.0, 34500.0, off_1));
            }
        }
    }
    const float factor = (((1.0 - coverage) * wrvRT) * g.atmosphere.w) * glareRT;
    return sea_fsOutput { metal::float4(metal::mix(value, mirrorRT, factor), 1.0) };
}
