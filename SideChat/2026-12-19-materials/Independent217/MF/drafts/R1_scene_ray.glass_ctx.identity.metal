// Independent217 MF 草案，未编译、未运行。仅示范“分段保留分派”模块的书写格式。
// 槽位 R1 scene_ray，上下文 glass（water == false），身份改写：不省任何求交、读取或算术。
// 对照原文：D/baseline/hardware.metal 1925–1942（216 Arc49 A）。
//
// 辅助函数归作者所有，形参用普通名字，不带 Naga 后缀。
// 宿主函数、加速结构、命中表一律按形参原样传递，不得自建射线或直接索引表。
// 原文在 water == false 时的化简依据：
//   1925  !(water) || abs(p.z) < 7750      恒真，城市查询必做
//   1935  !(water) || r.y > 0              恒真，只剩 r.y <= 0.78 与 hit.d > 6.0
//   1938  !(water) || 高度门 +0.26          恒真，只剩 t.y >= 0.0
//   1939  terrainReturn(..., water, ...)    传 false
// 比较方向照抄原文（c.d < limit、t.y >= 0.0、hit.d > 6.0），NaN 走向不变。
// hit.d 在第二个 if 的条件里读取，与原文先取 _e65 再判断等价（两者之间无写入）。

Bounce mfR_scene_ray_glass_mid(
    metal::float3 p,
    metal::float3 r,
    float fp,
    float dist,
    Bounce hit,
    float reach,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> height_tex,
    metal::texture2d<float, metal::access::sample> twilight_map,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    metal::raytracing::primitive_acceleration_structure nativeRelief,
    metal::texture2d<float, metal::access::sample> ridge_mask,
    constant _mslBufferSizes& _buffer_sizes
) {
    float limit = metal::min(reach, hit.d);
    CityHit c = city_ray(p, r, limit, g, nativeScene, surfaceColors, _buffer_sizes);
    if (c.d < limit) {
        metal::float3 lit = building_light(p, r, c, fp, dist, g, noise_tex, repeat_samp, twilight_map);
        hit = Bounce {c.d, {}, lit, 1.0 - metal::smoothstep(0.8 * reach, reach, c.d)};
    }
    if ((r.y <= 0.78) && (hit.d > 6.0)) {
        metal::float2 t = reliefHit(p, r, hit.d, 6.0, nativeRelief);
        if (t.y >= 0.0) {
            Bounce ground = terrainReturn(p, r, t.x, false, g, noise_tex, repeat_samp, height_tex, ridge_mask);
            hit = ground;
        }
    }
    return hit;
}

// 拼接工具据清单生成的 scene_ray 本体（示意，标识符以实际声明为准，此处为 A 库的后缀）：
//
//     <原文第 1–6 条顶层语句，逐字>
//     if (!(water_1)) {
//         hit_3 = mfR_scene_ray_glass_mid(p_20, r_3, fp_1, dist_3, hit_3, reach_5, g, noise_tex, repeat_samp,
//             height_tex, twilight_map, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
//     } else {
//         <原文第 7–9 条顶层语句，逐字>
//     }
//     <原文第 10–17 条顶层语句，逐字>
//
// 待验（不得据本稿声称等价或提速）：
//   - Metal 编译器是否接受并内联；若不内联，水面路径的寄存器与代码体积变化（MN §3.1）。
//   - 库内 reliefHit 源码调用点由 1 变 2，动态射线数不变；须由命中诊断按帧核对。
//   - 夜间基库 night.metal 的同名函数文本是否与 hardware 相同（A 上 diff 未见 scene_ray，待指纹确认）。
