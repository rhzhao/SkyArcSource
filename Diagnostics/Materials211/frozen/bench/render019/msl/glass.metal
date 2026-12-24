// render019 · 手写 MSL 乙 · 玻璃反射（冻结 188，基准 Diagnostics/0.10.15/solar/A.metal）
// 由 reflection.py 的 glass() 按函数整段替换。签名、绑定、scene_ray 调用点及求交次数与基准一致。
// 只改求值次序与作用域：在唯一的 scene_ray 之前算完与命中无关的项，让跨求交存活的值由
// eyeRay/ray/n/p/tint/fp 等向量收敛为少量标量和两组 float3。运算树逐项保持基准写法。

metal::float3 city_reflection(
    metal::float3 p_28,
    metal::float3 n_7,
    metal::float3 ray_5,
    float fp_2,
    metal::float3 background,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    device type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    constant _mslBufferSizes& _buffer_sizes
) {
    // 关 RT 或无光追状态先退出，不读相机、不算距离。
    if ((g.optics.x < 0.5) || (g.origin.w > 0.5)) {
        return background;
    }
    const float dist = metal::length((p_28 - g.origin.xyz) - g.eye.xyz);
    if (dist >= 3200.0) {
        return background;
    }
    // 渐隐与偏移在求交前确定，求交后只剩 background、fade 存活。
    const float fade = 1.0 - metal::smoothstep(2350.0, 3200.0, dist);
    const metal::float3 o = p_28 + (((metal::dot(n_7, ray_5) > 0.0) ? n_7 : -(n_7)) * 0.11);
    const Bounce hit = scene_ray(o, ray_5, fp_2, dist, false, g, noise_tex, repeat_samp, height_tex, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    return metal::mix(background, hit.rgb, hit.weight * fade);
}

metal::float3 facade_glass(
    metal::float3 p_38,
    metal::float3 n_10,
    metal::float3 tint_3,
    float light,
    float fp_5,
    bool framed,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    device type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    constant _mslBufferSizes& _buffer_sizes
) {
    const metal::float3 eyeRay = metal::normalize((p_38 - g.origin.xyz) - g.eye.xyz);
    const metal::float3 ray_8 = metal::reflect(eyeRay, n_10);
    // 同一个 dot 供曝光与高光门限共用，基准两处写法取值相同。
    const float sunFacing = metal::dot(n_10, g.sun.xyz);
    const float exposure_2 = light * sat(sunFacing);

    // 环境底色：天空、云量、山脊遮挡或水平线以下补色。
    metal::float3 environment = window_sky(ray_8, exposure_2, g);
    if ((g.optics.x > 0.5) && (ray_8.y > 0.025)) {
        const float cloud = mass(wind_coord(p_38 + (ray_8 * metal::max(1.0, (2450.0 - p_38.y) / ray_8.y)), g), noise_tex, repeat_samp);
        environment = metal::mix(environment, metal::float3(0.69, 0.74, 0.79) * (0.44 + (0.56 * g.sun.w)), 0.64 * metal::smoothstep(0.43, 0.68, cloud + (0.035 * g.climate.x)));
    }
    const float blend_1 = metal::smoothstep(-0.04, 0.06, ray_8.y);
    if ((g.optics.x >= 0.0) && ((g.optics.x < 0.5) || (g.origin.w > 0.5))) {
        // 无光追的山脊遮挡：三档固定距离按基准顺序取最大值。
        const metal::float2 heading = metal::normalize(ray_8.xz + metal::float2(0.00001));
        float ridge = -2.0;
        ridge = metal::max(ridge, (metal::max(bed(p_38.xz + (heading * 420.0), height_tex), 0.0) - p_38.y) / 420.0);
        ridge = metal::max(ridge, (metal::max(bed(p_38.xz + (heading * 2250.0), height_tex), 0.0) - p_38.y) / 2250.0);
        ridge = metal::max(ridge, (metal::max(bed(p_38.xz + (heading * 6380.0), height_tex), 0.0) - p_38.y) / 6380.0);
        const float slope_3 = ray_8.y / metal::max(metal::length(ray_8.xz), 0.001);
        environment = metal::mix(metal::float3(0.073, 0.112, 0.12), environment, metal::smoothstep(ridge - 0.017, ridge + 0.017, slope_3));
    } else if (ray_8.y < 0.0) {
        environment = metal::mix(metal::float3(0.042, 0.097, 0.105), environment, blend_1);
    }

    // 与命中无关的项全部在求交前定型，此后 eyeRay、ray_8、n_10、tint_3、light 不再跨求交存活。
    const float fresnel = 0.055 + (0.945 * metal::pow(1.0 - sat(metal::abs(metal::dot(eyeRay, n_10))), 5.0));
    const float gloss_1 = metal::pow(sat(metal::dot(ray_8, g.sun.xyz)), 1650.0 / (1.0 + (metal::min(fp_5, 3.0) * 2.0)));
    const metal::float3 shine = ((((sunColor(g) * gloss_1) * light) * metal::smoothstep(0.0, 0.07, sunFacing)) * (0.69 + (1.6 * fresnel))) * blend_1;
    const metal::float3 back = (tint_3 * (0.28 + (0.23 * g.sun.w))) + metal::float3(0.009, 0.016, 0.021);
    const float clear_3 = 1.0 - metal::smoothstep(0.049, 0.084, tint_3.x);
    const float faceWeight = (g.optics.x > 0.5) ? (0.25 + (0.39 * clear_3)) : (0.15 + (0.18 * clear_3));
    const metal::float3 base = back * (0.5 + (0.71 * exposure_2));
    const float dim = 1.0 - (twilight(g) * (0.43 - (0.52 * metal::smoothstep(0.0, 0.46, exposure_2))));
    const float weight = metal::mix(faceWeight, 0.965, fresnel);
    metal::float3 warm = metal::float3(0.0);
    float frame = 0.0;
    if (framed) {
        const float occupied = metal::smoothstep(0.103, 0.131, tint_3.x) * sq(1.0 - g.sun.w);
        warm = (metal::float3(0.63, 0.34, 0.14) * occupied) * (1.0 - fresnel);
    } else {
        const metal::float2 cells = metal::float2((metal::abs(n_10.x) > metal::abs(n_10.z)) ? p_38.z : p_38.x, p_38.y) / metal::float2(2.55, 3.35);
        const metal::float2 joint = metal::abs(metal::fract(cells) - metal::float2(0.5));
        const float mullion = metal::max(curb_line(joint.x, 0.009, fp_5 / 2.55), curb_line(joint.y, 0.009, fp_5 / 3.35));
        frame = (0.67 * mullion) * (1.0 - metal::smoothstep(0.15, 0.56, fp_5));
    }

    // 唯一的场景求交：city_reflection 内部仍是基准的同一个 scene_ray 调用点。
    const metal::float3 reflected = city_reflection(p_38, n_10, ray_8, fp_5, environment, g, noise_tex, repeat_samp, height_tex, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    const metal::float3 glass_2 = metal::mix(base, reflected * dim, weight) + shine;
    if (framed) {
        return glass_2 + warm;
    }
    return metal::mix(glass_2, metal::float3(0.024, 0.036, 0.051), frame);
}
