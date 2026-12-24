// CBD217 · G1 · WSR（窗墙天空单次求值）函数级草案
// 2026-12-19。未编译、未运行。仅供主线对照接线，不是可直接载入的库。
//
// 输入：D/stock/proof/M03stable/hardware.metal（217 Arc07，B 实验基线）。
// 其余四库 daylight、clear_dusk、nocturnal、night 的同名锚点文本相同，行号如下。
//
//   锚点                                   hardware daylight clear_dusk nocturnal night
//   facade_glass 定义                        2744     2740     2740       2741      2741
//   _e28 = window_sky(p_41, ray_9, …)        2775     2771     2771       2772      2772
//   environment = _e28;                      2776     2772     2772       2773      2773
//   district_paving: dir_2 = reflect(…)      2988     2984     2984       2985      2985
//   district_paving: exposure_3 = …          2992     2988     2988       2989      2989
//   district_paving: _e483 = window_sky(…)   2993     2989     2989       2990      2990
//   district_paving: _e632 = facade_glass(…) 3017     3013     3013       3014      3014
//
// 类型名 type_15、_mslBufferSizes 是 Naga 生成的编号，接线时从原签名逐字复制，不要手写。
// daylight 与 clear_dusk 的 no_direct_sun 函数体是 return false，调用点文本不变，照抄即可。

// ---------------------------------------------------------------------------
// 改动 1：原 facade_glass 改名，签名在 `bool framed,` 之后加一个参数。
// 函数体只改两行，其余从 2764 行到 2852 行逐字保留。
// ---------------------------------------------------------------------------
/*WSR217*/
metal::float3 facade_glass_env217(
    metal::float3 p_41,
    metal::float3 n_11,
    metal::float3 tint_3,
    float light,
    float fp_5,
    bool framed,
    metal::float3 sky217,                      // 新增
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
    metal::float3 environment = {};
    float ridge = -2.0;
    int i_11 = 0;
    metal::float4 _e8 = g.origin;
    metal::float4 _e13 = g.eye;
    metal::float3 eyeRay = metal::normalize((p_41 - _e8.xyz) - _e13.xyz);
    metal::float3 ray_9 = metal::reflect(eyeRay, n_11);
    bool _e18 = no_direct_sun(g);
    metal::float4 _e21 = g.sun;
    float _e24 = sat(metal::dot(n_11, _e21.xyz));
    float exposure_2 = _e18 ? 0.0 : (light * _e24);
    // 原文两行：
    //     metal::float3 _e28 = window_sky(p_41, ray_9, exposure_2, g, noise_tex, repeat_samp, twilight_map);
    //     environment = _e28;
    environment = sky217;
    // …… 原 2777–2851 行逐字不变：云、blend、山脊循环或压暗、city_reflection、
    //     fresnel、gloss、back、faceWeight、twilight、glass_2、framed 暖光、程序竖梃 ……
}

// ---------------------------------------------------------------------------
// 改动 2：按原签名补一个包装，放在 facade_glass_env217 之后、district_paving 之前。
// kovik_surface 3294、landscape 5683 与 5823 三处调用点文本不动，仍调这个名字。
// 包装体的前 9 行逐字复制原函数 2767–2775 行。
// ---------------------------------------------------------------------------
metal::float3 facade_glass(
    metal::float3 p_41,
    metal::float3 n_11,
    metal::float3 tint_3,
    float light,
    float fp_5,
    bool framed,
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
    metal::float4 _e8 = g.origin;
    metal::float4 _e13 = g.eye;
    metal::float3 eyeRay = metal::normalize((p_41 - _e8.xyz) - _e13.xyz);
    metal::float3 ray_9 = metal::reflect(eyeRay, n_11);
    bool _e18 = no_direct_sun(g);
    metal::float4 _e21 = g.sun;
    float _e24 = sat(metal::dot(n_11, _e21.xyz));
    float exposure_2 = _e18 ? 0.0 : (light * _e24);
    metal::float3 _e28 = window_sky(p_41, ray_9, exposure_2, g, noise_tex, repeat_samp, twilight_map);
    return facade_glass_env217(p_41, n_11, tint_3, light, fp_5, framed, _e28, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
}

// 到此为止是 split 键：全部调用点仍经包装，天空仍在窗墙路径上算两次。

// ---------------------------------------------------------------------------
// 改动 3（reuse 键，唯一的行为改动）：district_paving 3017 行。
// _e483 是同函数 2993 行已算出的 window_sky(p_42, dir_2, exposure_3, …)。
//   dir_2      = reflect(normalize((p_42 - g.origin.xyz) - g.eye.xyz), n_12)      与 ray_9 同式
//   exposure_3 = no_direct_sun ? 0.0 : (sat(dot(n_12, sun)) * light_1)            与 exposure_2 只差乘法交换
// ---------------------------------------------------------------------------
// 原文：
//   metal::float3 _e632 = facade_glass(p_42, n_12, coating, light_1, fp_6, false, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
// 改为：
//   metal::float3 _e632 = facade_glass_env217(p_42, n_12, coating, light_1, fp_6, false, _e483, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);

// ---------------------------------------------------------------------------
// 不要做的事（对应 counterexamples.md）：
//   - 不要把 _e483 传给 kovik_surface、landscape 的其他调用点，它们没有预先算好的同参天空。
//   - 不要在 landscape 5784–5785 的普通墙窗路径套用，那里本来只算一次。
//   - 不要把低眩光分支（标签小数 .375）或 3 号窗墙并进来，它们不调用 facade_glass。
//   - 不要顺手把 2988 行的 normalize 与 3005 行的 view 合并，那是另一个变量。
//   - 不要与 MixBelow、MA、H08、S02 mullion、M2 叠加，它们改同一段文本。
