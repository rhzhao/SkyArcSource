// ============================================================================
// CBD217 / G3 · 反射命中邻楼后的内层天空：背光日盘早退（手写 MSL，FP32）
// 2026-12-19 静态草案。未接线、未编译、未运行、未计时、未出图。
//
// 基准文本：/Volumes/SkyArcStorage/Diagnostics/Sprint217/stock/proof/M03stable
//   (217 Arc07 + M03，SHA256SUMS 摘要 f5e8354e…)
//   hardware.metal   sky_from 666–724（日盘行 720），building_light 1781（内层天空 1814）
//   daylight.metal   sky_from 662–720（日盘行 716），building_light 1777（内层天空 1810）
//   clear_dusk.metal 同 daylight 行号；sky_from 仅 _e35/_e40 两行为折叠字面量
//   nocturnal.metal / night.metal：不改（逐字保留）。
//
// 唯一变量（键 G3_DISC）：在 building_light 的内层天空里，当
//   _e20 = sat(dot(rd, sun)) == 0（反射方向背向太阳）时，跳过日盘四项幂和。
// 原式此时为 c + sunColor * (0.166*pow(0,4) + 0.454*pow(0,23)
//   + 0.81*pow(0,162) + 1.02*pow(0,920))。各幂 = +0（假设 A2，见 report §3），
//   和为 ±0，sunColor 有限且非负，乘积为 ±0，c 有限且为正，c + ±0 == c（逐位）。
// 其他分支（夜间、余晖、紫天）原样调用；窗格、权重、雾、消光、求交全不动。
//
// G3_DISC 0 = “G3-0” 空对照：只复制并改名、不加守卫，用于单独度量复制/改名对
//   编译结果和计时的影响。G3_BASE 为第二轮备选，默认 0，不属于第一轮单变量。
// 片段不引用 Naga 局部名以外的新符号；注释中不出现 clear_dusk 折叠令牌，
//   以保持 pipeline.rs 的 clear == daylight.replace(...) 恒等式（见 Part C）。
// ============================================================================

// ---------------------------------------------------------------------------
// Part A · 插入位置：紧接 sky_from 的右花括号之后、skyBase 定义之前
//   （hardware 724/725，daylight 与 clear_dusk 720/721）。插入前断言库内
//   "g3_reflected_sky" 出现 0 次，防止重复叠加。
// 以下为 daylight / hardware 形式。hardware 与 daylight 的 sky_from 逐字相同，
// 谓词 at_night(g)/afterglow(g)/sunset(g) 在 hardware 为运行期，在 daylight
// 为常量 false。clear_dusk 用本段做 Part C 的同一替换后插入。
// ---------------------------------------------------------------------------
#ifndef G3_DISC
#define G3_DISC 1
#endif
#ifndef G3_BASE
#define G3_BASE 0
#endif

metal::float3 g3_reflected_sky(
    metal::float3 world,
    metal::float3 rd_6,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    metal::float3 c_13 = {};
    bool _e2 = at_night(g);
    if (_e2) {
        float y_2 = metal::max(0.0, rd_6.y);
        float air = metal::exp(-5.2 * y_2);
        metal::float3 _e13 = horizon(g);
        return metal::mix(metal::float3(0.002, 0.0055, 0.019), _e13, air);
    }
    metal::float4 _e17 = g.sun;
    float _e20 = sat(metal::dot(rd_6, _e17.xyz));
    float y_3 = metal::max(rd_6.y, 0.0);
    float _e35 = g.sun.w;
    metal::float3 clear_1 = metal::mix(metal::float3(0.024, 0.096, 0.202), metal::float3(0.015, 0.094, 0.295), _e35);
    float _e40 = g.climate.x;
    float _e43 = sat(_e40 * 0.5);
    float _e49 = g.origin.y;
    float _e53 = g.eye.y;
    float above = metal::smoothstep(2300.0, 4200.0, _e49 + _e53);
    bool _e56 = afterglow(g);
    if (_e56) {
        if ((world.y > 0.0) && (rd_6.y < 0.0)) {
            metal::float3 _e64 = twilight_distance(rd_6, world, g, noise_tex, repeat_samp, twilight_map);
            return _e64;
        }
        metal::float3 _e65 = twilight_sky(rd_6, g);
        metal::float3 _e67 = twilight_clouds(_e65, world, rd_6, 1000000000.0, g, noise_tex, repeat_samp, twilight_map);
        return _e67;
    }
    bool _e68 = sunset(g);
    if (_e68) {
        // 紫天直射分支：当前四个固定时段都不进入，按原文保留，不加守卫。
        float haze_2 = _e43 * (1.0 - above);
        metal::float3 violet = metal::mix(metal::float3(0.063, 0.052, 0.18), metal::float3(0.042, 0.032, 0.121), metal::smoothstep(0.31, 0.94, y_3));
        metal::float3 _e84 = horizon(g);
        metal::float3 belt = metal::mix(_e84, violet, 1.0 - metal::exp(-(y_3) * 5.7));
        float _e100 = sq((y_3 - 0.115) * 7.4);
        metal::float3 rose = metal::float3(0.075, 0.019, 0.027) * metal::exp(-(_e100));
        metal::float3 glow = (metal::float3(0.55, 0.187, 0.036) * metal::pow(_e20, 6.0)) * metal::exp(-(y_3) * 3.2);
        metal::float3 _e116 = sunColor(g);
        metal::float3 disc = _e116 * (((0.295 * metal::pow(_e20, 23.0)) + (0.65 * metal::pow(_e20, 162.0))) + (1.22 * metal::pow(_e20, 920.0)));
        return metal::mix(((belt + rose) + glow) + disc, metal::float3(0.155, 0.127, 0.196) + (0.24 * disc), haze_2 * 0.88);
    }
    metal::float3 zenith_1 = metal::mix(clear_1, metal::float3(0.136, 0.206, 0.303), _e43 * (1.0 - above));
    metal::float3 _e153 = horizon(g);
#if G3_BASE
    // 第二轮备选（假设 A3：快速数学下 exp(-0) == 1）。y_3 == 0 时
    // 1 - exp(-0*k) == +0，mix(h, z, +0) == h（逐位），省一次 exp 与 mix。
    if (y_3 != 0.0) {
        c_13 = metal::mix(_e153, zenith_1, 1.0 - metal::exp(-(y_3) * metal::mix(6.2, 3.6, _e43)));
    } else {
        c_13 = _e153;
    }
#else
    c_13 = metal::mix(_e153, zenith_1, 1.0 - metal::exp(-(y_3) * metal::mix(6.2, 3.6, _e43)));
#endif
    metal::float3 _e164 = sunColor(g);
    metal::float3 _e185 = c_13;
#if G3_DISC
    // 唯一变量。_e20 是 clamp 到 [0,1] 的结果；NaN 不会等于 0，仍走原式。
    if (_e20 != 0.0) {
        c_13 = _e185 + (_e164 * ((((0.166 * metal::pow(_e20, 4.0)) + (0.454 * metal::pow(_e20, 23.0))) + (0.81 * metal::pow(_e20, 162.0))) + (1.02 * metal::pow(_e20, 920.0))));
    }
#else
    c_13 = _e185 + (_e164 * ((((0.166 * metal::pow(_e20, 4.0)) + (0.454 * metal::pow(_e20, 23.0))) + (0.81 * metal::pow(_e20, 162.0))) + (1.02 * metal::pow(_e20, 920.0))));
#endif
    metal::float3 _e187 = c_13;
    return _e187;
}

// ---------------------------------------------------------------------------
// Part B · 唯一调用点替换（building_light 内，每库恰好 1 处，先断言计数 == 1）
//   hardware 1814，daylight/clear_dusk 1810：
//
//   旧：        metal::float3 _e124 = sky_from(q_14, metal::reflect(ray_5, hit_2.face), g, noise_tex, repeat_samp, twilight_map);
//   新：        metal::float3 _e124 = g3_reflected_sky(q_14, metal::reflect(ray_5, hit_2.face), g, noise_tex, repeat_samp, twilight_map);
//
// 实参、反射方向表达式、调用位置和其后的 glazing/mix/雾全部原样。
// 其余 8 处 sky_from 调用（skyBase、water_radiance、window_sky、landscape ×3、
// sea_fs 等）不改，sky_from 定义本身不改。
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// Part C · 按库处理
//   hardware   ：Part A 原样 + Part B。
//   daylight   ：Part A 原样 + Part B。
//   clear_dusk ：Part A 文本先做与 pipeline.rs 测试相同的三次替换
//                （太阳强度分量 → 0.24f，climate.x → 0.0f，atmosphere.x → 0.0f），
//                再插入；Part B 同上。插入后 clear_dusk == daylight.replace(...) 仍成立，
//                因为两库插入的是同一段文本的替换前/替换后形式。
//   nocturnal  ：不改。内层天空走 at_night 常量真分支，无日盘。
//   night      ：不改。at_night() 为零参签名，Part A 不适用；同样无日盘。
//   apple / post：无硬件 RT，不改。
// 静态门禁（建议由主线执行，本稿未执行）：
//   - 五库 tracer.intersect 5、opaque.intersect 1、intersection_query 1、
//     accept_any_intersection(true) 2 不变；
//   - daylight 与 hardware：太阳强度分量读取 +1、climate.x 读取 +1（均为
//     副本内 _e35/_e40 两行），atmosphere.x、.sample(、.read( 计数不变；
//     clear_dusk 中这两行已是字面量，上述令牌计数不变；
//   - "sky_from(" 调用从 9 处变为 8 处，"g3_reflected_sky(" 定义 1、调用 1；
//   - nocturnal、night、apple、post 字节不变；
//   - G3_DISC=0 时 g3_reflected_sky 的函数体与 sky_from 逐字相同（G3-0）。
// 实际插入的文本只有 Part A 中从 "#ifndef G3_DISC" 到 g3_reflected_sky 右花括号
// 的部分；本文件其余注释不进库。
// ---------------------------------------------------------------------------
