// CBD217 · R3 · building_light 调用 ABI 与 Metal 胶水草稿（未编译、未接入、未运行）。
//
// 目标库：D/stock/proof/MixFGLlazy/{hardware,daylight,clear_dusk,nocturnal,night}.metal（首选，W1）
//        或 D/stock/proof/M03stable 同五库（回退，W0）。apple.metal、post.metal 不改。
// 217 Arc07 基线 D/stock/baseline 中 building_light / scene_ray 与 M03stable 仅标识符不同（已静读 diff）。
// D = /Volumes/SkyArcStorage/Diagnostics/Sprint217。
//
// 本文件四段：
//   §A bl_core 的期望生成形态（示意，必须以 Rust-GPU→SPIR-V→SPIRV-Cross 实际产物替换，再按 RA r2 R1/R3 改名）
//   §B bl_core_naga：把 Naga 原文按同一 ABI 拆出的 MSL 核心（拆分对照 S0；也是 G3 手写 MSL 可直接插入的同 ABI 槽位）
//   §C building_light_r3：与 building_light 同签名的胶水，保留求交后的资源读取与 Globals 读取
//   §D 接线点与诊断键（W1 正式臂、T1 影子比较、T1b 分支覆盖）

// ───────────────────────── §A 期望生成形态（示意，非生成物） ─────────────────────────
// 补丁规则（沿用 Independent217/RA/patch_r2_delta.py 的思路，另需按本函数改写）：
//   * 签名改为 static inline __attribute__((always_inline))；
//   * fast::clamp / fast::max → metal::clamp / metal::max；其余内建补 metal:: 前缀；
//   * 拒收：fma(、precise::、改名后残留 fast::、powr，倒数常量 0.29411764…（1/3.4）、0.27397260…（1/3.65）、
//     0.08333333…（1/12）；
//   * 允许且须逐项列出的文本差异：交换律乘法次序（C）、标量 mix 系数写成 float3(k)（S）、
//     q.xz 写成 float2(q.x, q.z)（W）、常量十进制精确写法（K）。
//
// static inline __attribute__((always_inline)) metal::float3 bl_core(
//     metal::float3 q, float d, metal::float3 face, metal::float4 color, float fp, float dist,
//     metal::float3 sun_dir, bool sunset, metal::float3 sun_col, metal::float3 horizon,
//     float climate_x, metal::float3 sky);

// ───────────────────────── §B bl_core_naga：拆分对照 S0 ─────────────────────────
// 逐行取自 217 Arc07 基线 hardware.metal:1764–1813，只做三处机械替换：
//   q_14 → 形参 q；g.sun/sunset(g)/sunColor(g)/horizon(g)/g.climate.x → 形参；sky_from(...) → 形参 sky。
// 若 S0 与原 building_light 不位级一致，说明拆分本身（而非 Rust）改变了结果，R3 停止。
static inline __attribute__((always_inline)) metal::float3 bl_core_naga(
    metal::float3 q,
    float d,
    metal::float3 face,
    metal::float4 color,
    float fp,
    float dist,
    metal::float3 sun_dir,
    bool sunset_now,
    metal::float3 sun_col,
    metal::float3 horizon_now,
    float climate_x,
    metal::float3 sky
) {
    metal::float3 result = {};
    float _e14 = sat(metal::dot(face, sun_dir));
    float sun_4 = sunset_now ? 0.0 : _e14;
    metal::float3 wall_1 = color.xyz * (metal::float3(0.135, 0.167, 0.215) + ((0.95 * sun_4) * sun_col));
    if (color.w < 0.0) {
        return wall_1;
    }
    result = wall_1;
    if (metal::abs(face.y) < 0.5) {
        metal::float2 uv_10 = metal::float2(metal::dot(q.xz, metal::float2(face.z, -(face.x))), q.y) / metal::float2(3.4, 3.65);
        metal::float2 window = metal::abs(metal::fract(uv_10) - metal::float2(0.5));
        metal::float2 band_1 = metal::float2(1.0) - metal::smoothstep(metal::float2(0.245, 0.232), metal::float2(0.351, 0.37), window);
        if ((color.w >= 1.0) && (color.w <= 5.0)) {
            metal::float3 finish_1 = (color.w == 3.0) ? metal::float3(0.293, 0.124, 0.073) : metal::float3(0.35, 0.323, 0.275);
            result = metal::mix(wall_1, finish_1 * (metal::float3(0.15, 0.167, 0.215) + ((0.95 * sun_4) * sun_col)), 0.64);
        }
        float filtered = metal::mix(band_1.x * band_1.y, 0.35, metal::smoothstep(0.48, 2.7, fp * (1.0 + (d / metal::max(12.0, dist)))));
        metal::float3 glazing = metal::float3(0.022, 0.048, 0.072) + (sky * 0.19);
        metal::float3 _e128 = result;
        result = metal::mix(_e128, glazing, filtered * ((color.w > 0.0) ? 0.91 : 0.51));
    } else {
        result = metal::mix(wall_1, metal::float3(0.21, 0.236, 0.247) * (0.29 + (0.69 * sun_4)), 0.51);
    }
    float haze_3 = metal::exp(-(d) * (0.00075 + (0.0006 * climate_x)));
    metal::float3 _e162 = result;
    return metal::mix(horizon_now, _e162, haze_3);
}

// ───────────────────────── §C building_light_r3：同签名胶水 ─────────────────────────
// 求交、平局、材质读取、解码都已在 city_ray 内完成，这里只做：
//   1) q 与 sky_from 的实参，与原文同式；sky_from 用显式 level(0) 采样（已静读 twilight_* 与 noise），
//      从原位置提前到核心之前不涉及导数；
//   2) 只有原文会调用 sky_from 的分支才调用：!(color.w < 0) && abs(face.y) < 0.5（与原文 NaN 语义一致）；
//   3) Globals 读取用各库自己的 sunset/sunColor/horizon（已按库特化）。g.climate.x 字面保留，
//      clear_dusk 由 pipeline.rs:267 的 replace 链得到 0.0f（与原文 clear_dusk 的 building_light 同值）。
// BL_CORE 在正式臂为 bl_core（Rust 生成），在 S0 臂为 bl_core_naga，G3 手写 MSL 可用同一槽位。
#ifndef BL_CORE
#define BL_CORE bl_core
#endif
metal::float3 building_light_r3(
    metal::float3 o_1,
    metal::float3 ray_5,
    CityHit hit_2,
    float fp,
    float dist_2,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp,
    metal::texture2d<float, metal::access::sample> twilight_map
) {
    metal::float3 q_14 = o_1 + (ray_5 * hit_2.d);
    metal::float3 r3_sky = metal::float3(0.0);
    if (!(hit_2.color.w < 0.0) && (metal::abs(hit_2.face.y) < 0.5)) {
        r3_sky = sky_from(q_14, metal::reflect(ray_5, hit_2.face), g, noise_tex, repeat_samp, twilight_map);
    }
    metal::float4 _e11 = g.sun;
    bool _e16 = sunset(g);
    metal::float3 _e26 = sunColor(g);
    metal::float3 _e161 = horizon(g);
    float _e154 = g.climate.x;
    return BL_CORE(q_14, hit_2.d, hit_2.face, hit_2.color, fp, dist_2, _e11.xyz, _e16, _e26, _e161, _e154, r3_sky);
}

// ───────────────────────── §D 接线点与诊断键 ─────────────────────────
// W1（首选，基于 MixFGLlazy，建筑已胜出后才调用；只改玻璃臂，水面臂仍调用原 building_light，作负对照）
//   MixFGLlazy/hardware.metal:1988 原文：
//     metal::float3 _e47 = building_light(p_20, r_3, fgl_city, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
//   替换为：
//     metal::float3 _e47 = building_light_r3(p_20, r_3, fgl_city, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
//   锚点在五库中各唯一（已静读计数：每库 1 处 "building_light(p_20, r_3, fgl_city"）。
//
// W0（回退，主线不采用 FGL lazy 时，基于 M03stable）
//   M03stable/hardware.metal:1951 原文 building_light(p_20, r_3, _e43, ...) 改为
//     (water_1 ? building_light(p_20, r_3, _e43, ...) : building_light_r3(p_20, r_3, _e43, ...))
//   注意 W0 在地形判定之前调用，含被地形覆盖的死值；与 W1 的调用集合不同，不能混比。
//
// T1 影子比较键（仅诊断库，替换 W1 那一行与其后一行；输出是哨兵色，不得用于画质或计时）
//   K 取 4096；未置位通道取 -K，确保色调映射后为 0、置位为 1，不受高光与背景混入影响。
//   R 恒置位，用于确认哨兵可见；G 为“建筑胜出且调用”；B 为 Rust 与原文逐位不同。
//   黄色 (1,1,0) = 已调用且位级一致；白色 (1,1,1) = 已调用且不同；其他颜色 = 未调用或哨兵被稀释。
//
//   if (fgl_pending) {
//       metal::float3 _e47 = building_light(p_20, r_3, fgl_city, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
//       metal::float3 r3v  = building_light_r3(p_20, r_3, fgl_city, fp_1, dist_3, g, noise_tex, repeat_samp, twilight_map);
//       bool r3diff = metal::any(as_type<metal::uint3>(r3v) != as_type<metal::uint3>(_e47));
//       hit_3.rgb = metal::float3(4096.0, 4096.0, r3diff ? 4096.0 : -4096.0);
//       hit_3.weight = 1.0;
//   }
//
//   编译器若因两树相同而合并两次调用，B 恒为 -K：这本身就是“同树”的证据，T2 仍须在纯 Rust 库上复核。
//   S0 键：同一段代码，但在包含本文件前 #define BL_CORE bl_core_naga。
//
// T1b 分支覆盖键（诊断，确认立面/屋顶/无雾早退三支在真实画面中都被触发）
//   if (fgl_pending) {
//       bool early  = fgl_city.color.w < 0.0;
//       bool facade = !early && (metal::abs(fgl_city.face.y) < 0.5);
//       hit_3.rgb = metal::float3(early ? 4096.0 : -4096.0, facade ? 4096.0 : -4096.0, (!early && !facade) ? 4096.0 : -4096.0);
//       hit_3.weight = 1.0;
//   }
//   红 = 墙色早退（w<0，不加雾），绿 = 立面窗格/玻璃，蓝 = 屋顶或底面（|face.y|≥0.5）。
//
// 不变量（接线后须静态复核，与 FGL 自测同口径）：
//   tracer.intersect 5、opaque.intersect 1、intersection_query 1、accept_any_intersection(true) 2 不变；
//   clear == daylight.replace("g.sun.w","0.24f").replace("g.climate.x","0.0f").replace("g.atmosphere.x","0.0f") 仍成立；
//   .sample( / .read( 计数不变；水面臂 building_light 调用保持原文；逆补丁恢复原字节。
