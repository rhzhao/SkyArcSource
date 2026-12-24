// =============================================================================
// SkyArc Independent217 · MA · 手写 MSL 立面玻璃候选（草案，未编译、未运行）
// 2026-12-19 · 输入基线：D/proof/M03stable/{hardware,daylight,clear_dusk,nocturnal,night}.metal
// （216 B 译文；对应 217new B 须重核锚点，见 report.md §5）
//
// 本文件是插入片段，不是独立库。插入位置：各库 `metal::float3 facade_glass(` 定义之后
// （此时 sat/sq/bed/mass/wind_coord/curb_line/no_direct_sun/afterglow/sunset/horizon/
// sunColor/twilight/sky_from/window_sky/scene_ray/city_reflection/LOOP_IS_BOUNDED 均已定义）。
//
// 设计约束
//  * FP32；每个表达式树、字面量、操作数顺序沿用生成代码，只改求值位置和共享方式。
//  * 不改 sky_from / window_sky / city_reflection / scene_ray / bed 原定义；其他 13 个
//    sky_from 调用方、水面、海面、镜面通道全部不受影响。
//  * 硬件 RT：只经原 scene_ray（及 MA_VIEW=0 时的原 city_reflection）进入，
//    tracer.intersect/opaque.intersect/intersection_query 文本计数不变。
//  * 窗格边缘导数：fp（上游 landscape 的 fwidth、district_normal 的 dfdx/dfdy）
//    原样由参数传入，本文件内不新增、不移动任何 dfdx/dfdy/fwidth 或隐式 LOD 采样。
//  * 键独立：每个键只切换自己的块；键=0 时块内是与生成代码同树的原语句（含 while +
//    LOOP_IS_BOUNDED）。全部键=0 即 MA0 对照，用来单独度量“手写重排本身”的影响。
//  * 不依赖 Naga 局部名（p_41 / p_77 / _e20 …）：只引用函数名、类型名和 Globals 字段。
//  * clear_dusk：本片段在 clear_dusk 库中必须以 daylight 片段做同样的
//    .replace("g.sun.w","0.24f").replace("g.climate.x","0.0f").replace("g.atmosphere.x","0.0f")
//    后插入（pipeline.rs:276 恒等式）。为此，凡需特化的读取一律写成 g.sun.w / g.climate.x 字面令牌。
// =============================================================================

// ---- 键（接线脚本按变体改写这四行；默认 = 全开） -----------------------------
#ifndef MA_SKY
#define MA_SKY 1      // 玻璃天空：日盘 23/162/920 次幂与 sunColor 只算一次；无直射时 0 次幂
#endif
#ifndef MA_VIEW
#define MA_VIEW 1     // 共用 (p-origin-eye)、dot(n,sun)、g.optics.x；内联 city_reflection
#endif
#ifndef MA_RIDGE
#define MA_RIDGE 1    // 山脊遮挡三步展开，normalize(ray.xz) 与高度图边长各算一次
#endif
#ifndef MA_LIVE
#define MA_LIVE 1     // 跨 RT 调用只保留 ≤12 个标量：反射前把全部尾项折成成品
#endif

// ---- 库差异：night.metal 的 at_night 为零参。接线脚本按库选一行 -------------
#ifndef MA_AT_NIGHT
#define MA_AT_NIGHT at_night(g)   // night.metal 写成：#define MA_AT_NIGHT at_night()
#endif

// -----------------------------------------------------------------------------
// ma_direct_sky：sky_from 在“有直射且非夜”时实际走到的两条分支，原样展开。
// 前置条件（调用方保证）：!no_direct_sun(g) && !MA_AT_NIGHT。
//   → afterglow(g) == sunset(g) && no_direct_sun(g) == false，故 sky_from 的余晖早退不可达，
//     只剩 sunset（紫天直射）与常规天空。两分支的加法树各自保留（2.165 ≠ 2.284 反例）。
// x、l23、l162、l920、solar 与 sky_from 内 _e20、pow(_e20,k)、sunColor(g) 同式同序。
// -----------------------------------------------------------------------------
inline metal::float3 ma_direct_sky(
    metal::float3 rd,
    constant Globals& g,
    float x,
    float l23,
    float l162,
    float l920,
    metal::float3 solar
) {
    float y = metal::max(rd.y, 0.0);
    float weather = sat(g.climate.x * 0.5);
    float above = metal::smoothstep(2300.0, 4200.0, g.origin.y + g.eye.y);
    if (sunset(g)) {
        float haze = weather * (1.0 - above);
        metal::float3 violet = metal::mix(metal::float3(0.063, 0.052, 0.18), metal::float3(0.042, 0.032, 0.121), metal::smoothstep(0.31, 0.94, y));
        metal::float3 belt = metal::mix(horizon(g), violet, 1.0 - metal::exp(-(y) * 5.7));
        float roseArg = sq((y - 0.115) * 7.4);
        metal::float3 rose = metal::float3(0.075, 0.019, 0.027) * metal::exp(-(roseArg));
        metal::float3 glow = (metal::float3(0.55, 0.187, 0.036) * metal::pow(x, 6.0)) * metal::exp(-(y) * 3.2);
        metal::float3 disc = solar * (((0.295 * l23) + (0.65 * l162)) + (1.22 * l920));
        return metal::mix(((belt + rose) + glow) + disc, metal::float3(0.155, 0.127, 0.196) + (0.24 * disc), haze * 0.88);
    }
    // clear_1 只在常规分支使用；读取放这里不改变值（g 为 constant）。
    metal::float3 clearSky = metal::mix(metal::float3(0.024, 0.096, 0.202), metal::float3(0.015, 0.094, 0.295), g.sun.w);
    metal::float3 zenith = metal::mix(clearSky, metal::float3(0.136, 0.206, 0.303), weather * (1.0 - above));
    metal::float3 c = metal::mix(horizon(g), zenith, 1.0 - metal::exp(-(y) * metal::mix(6.2, 3.6, weather)));
    return c + (solar * ((((0.166 * metal::pow(x, 4.0)) + (0.454 * l23)) + (0.81 * l162)) + (1.02 * l920)));
}

// -----------------------------------------------------------------------------
// ma_window_sky_core：等价于 window_sky(p, dir, exposure, ...)，solar 必须是 sunColor(g)。
//  A. no_direct_sun(g)：sunColor ≡ float3(0)，原式减去 (+0)*disc*(1-sat) = +0，
//     结果 = max(0, sky_from(...))，不再计算 3 次窗校正幂。覆盖夜间、余晖、hardware 负太阳角。
//  B. 有直射但库强制夜（仅 nocturnal / night 库 at_night 恒真，运行时本不应到达）：
//     直接调用原 window_sky，逐字原路径。
//  C. 有直射且非夜：3 次幂 + 1 次 sunColor 由窗校正与天空共用；sky_from 原本另算 3 次。
// -----------------------------------------------------------------------------
inline metal::float3 ma_window_sky_core(
    metal::float3 p,
    metal::float3 dir,
    float exposure,
    metal::float3 solar,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
#if MA_SKY
    if (no_direct_sun(g)) {
        return metal::max(metal::float3(0.0), sky_from(p, dir, g, noise_tex, repeat_samp, twilight_map));
    }
    if (MA_AT_NIGHT) {
        return window_sky(p, dir, exposure, g, noise_tex, repeat_samp, twilight_map);
    }
    float x = sat(metal::dot(dir, g.sun.xyz));
    float l23 = metal::pow(x, 23.0);
    float l162 = metal::pow(x, 162.0);
    float l920 = metal::pow(x, 920.0);
    float disc = ((0.454 * l23) + (0.81 * l162)) + (1.02 * l920);
    metal::float3 sky = ma_direct_sky(dir, g, x, l23, l162, l920, solar);
    return metal::max(metal::float3(0.0), sky - ((solar * disc) * (1.0 - sat(exposure))));
#else
    return window_sky(p, dir, exposure, g, noise_tex, repeat_samp, twilight_map);
#endif
}

// pane_sky 接线用：与 window_sky 同签名，可做纯函数名替换（不触碰实参名）。
inline metal::float3 ma_window_sky(
    metal::float3 p,
    metal::float3 dir,
    float exposure,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
#if MA_SKY
    return ma_window_sky_core(p, dir, exposure, sunColor(g), g, noise_tex, repeat_samp, twilight_map);
#else
    return window_sky(p, dir, exposure, g, noise_tex, repeat_samp, twilight_map);
#endif
}

// -----------------------------------------------------------------------------
// ma_bed：bed() 去掉每次的 get_width/get_height，edge 由调用方算一次。
// 只用 height_tex.read（无采样、无导数），可在发散控制流中调用。
// -----------------------------------------------------------------------------
#if MA_RIDGE
inline float ma_bed(
    metal::float2 xz,
    metal::texture2d<float, metal::access::sample> height_tex,
    float edge
) {
    metal::float2 uv = metal::clamp((xz * (edge / 49152.0)) + metal::float2(0.5 * edge), metal::float2(0.0), metal::float2(edge - 0.001));
    metal::int2 m = static_cast<metal::int2>(uv);
    metal::float2 d = metal::fract(uv);
    float a = height_tex.read(metal::uint2(m), 0).x;
    float b = height_tex.read(metal::uint2(m + metal::int2(1, 0)), 0).x;
    float c = height_tex.read(metal::uint2(m + metal::int2(0, 1)), 0).x;
    float e = height_tex.read(metal::uint2(m + metal::int2(1)), 0).x;
    return ((d.x + d.y) > 1.0) ? ((e + ((c - e) * (1.0 - d.x))) + ((b - e) * (1.0 - d.y))) : ((a + ((b - a) * d.x)) + ((c - a) * d.y));
}
#endif

// -----------------------------------------------------------------------------
// ma_facade_glass：与 facade_glass 同签名同语义。接线 = 4 处调用点纯函数名替换。
// -----------------------------------------------------------------------------
metal::float3 ma_facade_glass(
    metal::float3 p,
    metal::float3 n,
    metal::float3 tint,
    float light,
    float fp,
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
    // ---------------- 视线、反射方向、受光 ----------------
#if MA_VIEW
    metal::float3 fromEye = (p - g.origin.xyz) - g.eye.xyz;       // 与 city_reflection 的 dist 同树
    metal::float3 eyeRay = metal::normalize(fromEye);
    float optics = g.optics.x;                                   // 原函数读 4 次，city_reflection 再读 1 次
    float ndl = metal::dot(n, g.sun.xyz);                        // 原 _e24 与 glass_2 内 dot(n,_e257) 同式
#else
    metal::float3 eyeRay = metal::normalize((p - g.origin.xyz) - g.eye.xyz);
#endif
    metal::float3 ray = metal::reflect(eyeRay, n);
    bool dark = no_direct_sun(g);
#if MA_VIEW
    float exposure = dark ? 0.0 : (light * sat(ndl));
#else
    float exposure = dark ? 0.0 : (light * sat(metal::dot(n, g.sun.xyz)));
#endif
    metal::float3 solar = sunColor(g);                           // 原 facade 1 次 + window_sky 1 次 + sky_from 1 次

    // ---------------- 天空环境 ----------------
#if MA_SKY
    metal::float3 environment = ma_window_sky_core(p, ray, exposure, solar, g, noise_tex, repeat_samp, twilight_map);
#else
    metal::float3 environment = window_sky(p, ray, exposure, g, noise_tex, repeat_samp, twilight_map);
#endif

    // 云层遮挡（afterglow 为纯函数，短路求值与原无条件求值等价）
#if MA_VIEW
    if (((optics > 0.5) && (ray.y > 0.025)) && !(afterglow(g))) {
#else
    if (((g.optics.x > 0.5) && (ray.y > 0.025)) && !(afterglow(g))) {
#endif
        float cloud = mass(wind_coord(p + (ray * metal::max(1.0, (2450.0 - p.y) / ray.y)), g), noise_tex, repeat_samp);
        environment = metal::mix(environment, metal::float3(0.69, 0.74, 0.79) * (0.44 + (0.56 * g.sun.w)), 0.64 * metal::smoothstep(0.43, 0.68, cloud + (0.035 * g.climate.x)));
    }

    float blend = metal::smoothstep(-0.04, 0.06, ray.y);

    // ---------------- 山脊遮挡 ----------------
#if MA_VIEW
    float opticsR = optics;
#else
    float opticsR = g.optics.x;
#endif
    if ((opticsR >= 0.0) && ((opticsR < 0.5) || (g.origin.w > 0.5))) {
        float ridge = -2.0;
#if MA_RIDGE
        metal::float2 heading = metal::normalize(ray.xz + metal::float2(0.00001));
        float edge = static_cast<float>(metal::uint2(height_tex.get_width(0), height_tex.get_height(0)).x - 1u);
        ridge = metal::max(ridge, (metal::max(ma_bed(p.xz + (heading * 420.0), height_tex, edge), 0.0) - p.y) / 420.0);
        ridge = metal::max(ridge, (metal::max(ma_bed(p.xz + (heading * 2250.0), height_tex, edge), 0.0) - p.y) / 2250.0);
        ridge = metal::max(ridge, (metal::max(ma_bed(p.xz + (heading * 6380.0), height_tex, edge), 0.0) - p.y) / 6380.0);
#else
        int i = 0;
        bool loop_init = true;
        while(true) {
            if (!loop_init) {
                i = i + 1;
            }
            loop_init = false;
            if (i < 3) {
            } else {
                break;
            }
            {
                float d = metal::float3(420.0, 2250.0, 6380.0)[i];
                float h = bed(p.xz + (metal::normalize(ray.xz + metal::float2(0.00001)) * d), height_tex);
                ridge = metal::max(ridge, (metal::max(h, 0.0) - p.y) / d);
            }
            LOOP_IS_BOUNDED
        }
#endif
        float slope = ray.y / metal::max(metal::length(ray.xz), 0.001);
        environment = metal::mix(metal::float3(0.073, 0.112, 0.12), environment, metal::smoothstep(ridge - 0.017, ridge + 0.017, slope));
    } else {
        if (ray.y < 0.0) {
            environment = metal::mix(metal::float3(0.042, 0.097, 0.105), environment, blend);
        }
    }

    // ---------------- 反射前：把所有不依赖反射结果的项折成成品 ----------------
    float fresnel = 0.055 + (0.945 * metal::pow(1.0 - sat(metal::abs(metal::dot(eyeRay, n))), 5.0));
    float gloss = dark ? 0.0 : metal::pow(sat(metal::dot(ray, g.sun.xyz)), 1650.0 / (1.0 + (metal::min(fp, 3.0) * 2.0)));
#if MA_VIEW
    float horizonFade = ndl;
#else
    float horizonFade = metal::dot(n, g.sun.xyz);
#endif
#if MA_LIVE
    // 跨 RT 存活：environment(3) back(3) spec(3) keep(1) weight(1) + 尾项(framed:3 / 否则:1)。
    metal::float3 back = ((tint * (0.28 + (0.23 * g.sun.w))) + metal::float3(0.009, 0.016, 0.021)) * (0.5 + (0.71 * exposure));
    float clearGlass = 1.0 - metal::smoothstep(0.049, 0.084, tint.x);
  #if MA_VIEW
    float faceWeight = (optics > 0.5) ? (0.25 + (0.39 * clearGlass)) : (0.15 + (0.18 * clearGlass));
  #else
    float faceWeight = (g.optics.x > 0.5) ? (0.25 + (0.39 * clearGlass)) : (0.15 + (0.18 * clearGlass));
  #endif
    float weight = metal::mix(faceWeight, 0.965, fresnel);
    float keep = 1.0 - (twilight(g) * (0.43 - (0.52 * metal::smoothstep(0.0, 0.46, exposure))));
    metal::float3 spec = ((((solar * gloss) * light) * metal::smoothstep(0.0, 0.07, horizonFade)) * (0.69 + (1.6 * fresnel))) * blend;
    metal::float3 lamp = metal::float3(0.0);
    float frameMix = 0.0;
    if (framed) {
        float occupied = metal::smoothstep(0.103, 0.131, tint.x) * sq(1.0 - g.sun.w);
        lamp = (metal::float3(0.63, 0.34, 0.14) * occupied) * (1.0 - fresnel);
    } else {
        // 窗格竖梃：fp 为上游 fwidth/dfdx 结果，此处仅消费，不求导。
        metal::float2 cells = metal::float2((metal::abs(n.x) > metal::abs(n.z)) ? p.z : p.x, p.y) / metal::float2(2.55, 3.35);
        metal::float2 joint = metal::abs(metal::fract(cells) - metal::float2(0.5));
        float mullion = metal::max(curb_line(joint.x, 0.009, fp / 2.55), curb_line(joint.y, 0.009, fp / 3.35));
        frameMix = (0.67 * mullion) * (1.0 - metal::smoothstep(0.15, 0.56, fp));
    }
#endif

    // ---------------- 城市反射（硬件 RT，唯一入口 scene_ray） ----------------
#if MA_VIEW
    metal::float3 reflected = environment;
    float dist = metal::length(fromEye);
    if (!(((optics < 0.5) || (g.origin.w > 0.5)) || (dist >= 3200.0))) {
        metal::float3 o = p + (((metal::dot(n, ray) > 0.0) ? n : -(n)) * 0.11);
        Bounce hit = scene_ray(o, ray, fp, dist, false, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
        reflected = metal::mix(environment, hit.rgb, hit.weight * (1.0 - metal::smoothstep(2350.0, 3200.0, dist)));
    }
#else
    metal::float3 reflected = city_reflection(p, n, ray, fp, environment, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes);
#endif

    // ---------------- 合成 ----------------
#if MA_LIVE
    metal::float3 glass = metal::mix(back, reflected * keep, weight) + spec;
    if (framed) {
        return glass + lamp;
    }
    return metal::mix(glass, metal::float3(0.024, 0.036, 0.051), frameMix);
#else
    metal::float3 back = (tint * (0.28 + (0.23 * g.sun.w))) + metal::float3(0.009, 0.016, 0.021);
    float clearGlass = 1.0 - metal::smoothstep(0.049, 0.084, tint.x);
  #if MA_VIEW
    float faceWeight = (optics > 0.5) ? (0.25 + (0.39 * clearGlass)) : (0.15 + (0.18 * clearGlass));
  #else
    float faceWeight = (g.optics.x > 0.5) ? (0.25 + (0.39 * clearGlass)) : (0.15 + (0.18 * clearGlass));
  #endif
    metal::float3 glass = metal::mix(back * (0.5 + (0.71 * exposure)), reflected * (1.0 - (twilight(g) * (0.43 - (0.52 * metal::smoothstep(0.0, 0.46, exposure))))), metal::mix(faceWeight, 0.965, fresnel)) + (((((solar * gloss) * light) * metal::smoothstep(0.0, 0.07, horizonFade)) * (0.69 + (1.6 * fresnel))) * blend);
    if (framed) {
        float occupied = metal::smoothstep(0.103, 0.131, tint.x) * sq(1.0 - g.sun.w);
        return glass + ((metal::float3(0.63, 0.34, 0.14) * occupied) * (1.0 - fresnel));
    }
    metal::float2 cells = metal::float2((metal::abs(n.x) > metal::abs(n.z)) ? p.z : p.x, p.y) / metal::float2(2.55, 3.35);
    metal::float2 joint = metal::abs(metal::fract(cells) - metal::float2(0.5));
    float mullion = metal::max(curb_line(joint.x, 0.009, fp / 2.55), curb_line(joint.y, 0.009, fp / 3.35));
    return metal::mix(glass, metal::float3(0.024, 0.036, 0.051), (0.67 * mullion) * (1.0 - metal::smoothstep(0.15, 0.56, fp)));
#endif
}
