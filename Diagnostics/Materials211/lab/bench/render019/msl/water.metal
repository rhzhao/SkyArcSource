    // render019 · 手写 MSL 乙 · 海面光追反射（sea_fs 内段，冻结 188，基准 Diagnostics/0.10.15/solar/A.metal）
    // 由 reflection.py 的 water() 原位替换。保留 scene_ray 调用点、参数、3900 m 预算与 2350–3900 m 渐隐；
    // 不改 water_radiance 与 scene_ray（isolation172 的 M 移除共享调用点后玻璃代码生成出现微差）。
    // 求交前一次算定法线、镜面权重与色调选择，v_39、slopeRT、delta_5、chop 不再跨求交存活。
    if ((g.optics.x > 0.5) && (dist_16 < 3900.0)) {
        const metal::float2 slopeRT = metal::mix((delta_5 * 0.44) + (chop * 0.16), chop, metal::smoothstep(62.0, 240.0, dist_16));
        const metal::float3 normalRT = metal::normalize(metal::float3(slopeRT.x, 1.0, slopeRT.y));
        const metal::float3 rayRT = metal::reflect(-(v_39), normalRT);
        const bool litRT = period_has(PERIOD_LIT_WATER, g);
        const float specRT = litRT ? specular : (0.042 + (0.91 * metal::pow(1.0 - sat(metal::dot(v_39, normalRT)), 3.8)));
        const float fadeRT = 1.0 - metal::smoothstep(2350.0, 3900.0, dist_16);
        const Bounce hitRT = scene_ray((g.origin.xyz + s_9.p) + metal::float3(0.0, 0.035, 0.0), rayRT, dist_16 * 0.001, dist_16, true, g, noise_tex, repeat_samp, height_tex, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        coverage = hitRT.weight * fadeRT;
        const metal::float3 bounceRT = metal::mix(body, (hitRT.rgb * exposure_5) * (litRT ? mirrorTint : metal::float3(0.77, 0.88, 0.94)), specRT);
        c_2 = metal::mix(c_2, metal::mix(bounceRT, whitecap, foam), coverage);
    }
