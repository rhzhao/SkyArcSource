// render020 · 手写 MSL 甲第二轮 · 玻璃光追反射（city_reflection）
// 基准：Diagnostics/0.10.20/metal/ship/variants/D.metal（冻结正式候选）。由 patch.py 的 glass() 整段替换 city_reflection，
// 并在其前插入 skyarc_glass_trace。两处调用者（facade_glass 和 landscape 的窗格）及 facade_glass 本体不变。
// 水面 water_radiance、sea_fs 继续调用原 scene_ray，scene_ray 本体不变。
//
// skyarc_glass_trace 与 scene_ray(o, r, fp, dist, water=false, …) 结果相同：
// 机体 → 城市（nativeScene 最近命中，材质 w < 0.5 视为未命中，须 < limit）→ 地形（nativeRelief，r.y ≤ 0.78，
// 上限为当前最近距离且 > 6）→ 消光。保留同样的硬件求交器、偏移 0.11 / 6、触及距离 500–1100 和渐隐。
// 本候选只改顺序与着色时机：
// 1. 向下的反射光线先在 [6, limit] 找地面，再把城市最近命中的上限收到地面距离。
//    地面之后的城市命中在基准中必被地形覆盖，因此不再遍历。若近段无地面且城市无有效命中，
//    再接 [limit, 当前最近距离] 的远段，与基准的 [6, 当前最近距离] 合起来是同一区间。
//    向上的光线保持基准顺序。
// 2. 胜者确定后才着色：building_light（含 sky_from）和 terrainReturn 每条光线最多求一次，
//    不再出现先算建筑色、再被地形覆盖的情况。surface_hit 也只在城市胜出时解码。
// 同距并列（地面距离恰等于城市距离）沿用基准规则：地形胜出。
// 与 019-G 不同：不改 facade_glass，不调整跨求交的变量存活，只削减遍历区间和被覆盖的着色。

Bounce skyarc_glass_trace(
    metal::float3 o,
    metal::float3 r,
    float fp,
    float dist,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    device type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    constant _mslBufferSizes& _buffer_sizes
) {
    Bounce hit = Bounce {12600.0, {}, metal::float3(0.0), 0.0};
    if (g.optics.x < 0.5) {
        return hit;
    }
    if (g.canopy_origin.z < 0.5) {
        hit = flying(o, r, hit, g, vehicleColors, nativeVehicle, _buffer_sizes);
    }
    const float reach = metal::mix(500.0, 1100.0, 1.0 - metal::smoothstep(650.0, 2450.0, dist));
    const float limit = metal::min(reach, hit.d);
    const bool relief_dir = r.y <= 0.78;

    // 向下光线：近段地面探测。hit.d > 6 ⇔ limit > 6（reach ≥ 500）。
    const bool probed = relief_dir && (r.y < 0.0) && (hit.d > 6.0);
    float ground = -1.0;
    if (probed) {
        metal::float2 near_ground = reliefHit(o, r, limit, 6.0, nativeRelief);
        if (near_ground.y >= 0.0) {
            ground = near_ground.x;
        }
    }

    // 城市最近命中，上限取 limit 或更近的地面。有效性判定与 city_query / scene_ray 同向书写。
    const float bound = (ground >= 0.0) ? metal::min(limit, ground) : limit;
    metal::float2 found = nativeHit(o, r, bound, 0.11, nativeScene);
    bool city = false;
    metal::float4 paint = metal::float4(0.0);
    if (found.y >= 0.0) {
        paint = material(found.y, surfaceColors, _buffer_sizes);
        city = !(paint.w < 0.5) && (found.x < limit);
    }
    const float nearest = city ? found.x : hit.d;

    // 地形是否覆盖：基准在 nearest > 6 且 r.y ≤ 0.78 时求 [6, nearest] 内最近地形。
    float terrain = -1.0;
    if (relief_dir && (nearest > 6.0)) {
        if (probed) {
            if ((ground >= 0.0) && (ground <= nearest)) {
                // 近段最近地面即 [6, nearest] 内最近地形（ground ≤ limit ≤ hit.d，城市命中时 bound ≤ ground）。
                terrain = ground;
            } else if (!city && (ground < 0.0) && (nearest > limit)) {
                // [6, limit] 已无地形，续查 [limit, nearest]。
                metal::float2 far_ground = reliefHit(o, r, nearest, limit, nativeRelief);
                if (far_ground.y >= 0.0 && far_ground.x <= nearest) {
                    terrain = far_ground.x;
                }
            }
        } else {
            metal::float2 relief = reliefHit(o, r, nearest, 6.0, nativeRelief);
            if (relief.y >= 0.0) {
                terrain = relief.x;
            }
        }
    }

    // 只给胜者着色。
    if (terrain >= 0.0) {
        hit = terrainReturn(o, r, terrain, false, g, noise_tex, repeat_samp, height_tex, ridge_mask);
    } else if (city) {
        CityHit facade = surface_hit(found.x, r, paint);
        metal::float3 lit = building_light(o, r, facade, fp, dist, g, noise_tex, repeat_samp, twilight_map);
        hit = Bounce {found.x, {}, lit, 1.0 - metal::smoothstep(0.8 * reach, reach, found.x)};
    }
    float _e95 = g.atmosphere.x;
    float _e102 = g.atmosphere.x;
    float extinction_1 = (_e102 > 0.0) ? (3.912 / metal::max(1.0, _e95)) : 0.000035;
    float _e108 = hit.d;
    float _e112 = hit.weight;
    hit.weight = _e112 * metal::exp(-(_e108) * extinction_1);
    return hit;
}

metal::float3 city_reflection(
    metal::float3 p_29,
    metal::float3 n_7,
    metal::float3 ray_6,
    float fp_2,
    metal::float3 background,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    device type_15 const& vehicleColors,
    metal::raytracing::primitive_acceleration_structure nativeVehicle,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    constant _mslBufferSizes& _buffer_sizes
) {
    metal::float4 _e7 = g.origin;
    metal::float4 _e12 = g.eye;
    float dist_14 = metal::length((p_29 - _e7.xyz) - _e12.xyz);
    float _e19 = g.optics.x;
    float _e25 = g.origin.w;
    if (((_e19 < 0.5) || (_e25 > 0.5)) || (dist_14 >= 3200.0)) {
        return background;
    }
    metal::float3 o_3 = p_29 + (((metal::dot(n_7, ray_6) > 0.0) ? n_7 : -(n_7)) * 0.11);
    Bounce _e41 = skyarc_glass_trace(o_3, ray_6, fp_2, dist_14, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
    return metal::mix(background, _e41.rgb, _e41.weight * (1.0 - metal::smoothstep(2350.0, 3200.0, dist_14)));
}
