// render020 · 手写 MSL 甲 · 树叶日照尾段（grove.wgsl tree_fs 有日照分支）
// 原型：graphics/shaders/grove.wgsl 与 Diagnostics/0.10.19/metal/variants/A.metal（冻结 190）。
// 由 trees.py 插在 struct tree_fsInput 之前，tree_fs 的日照尾段改为单次调用本函数。
// tree_fs 前段（图集采样、discard、椭球重建、无日照分支）逐字保留，不在本文件。
//
// 语义与原尾段逐式相同：同样的辅助函数调用、同样的常数与同样的乘法结合顺序；
// mask 仍按 ((1-.96w)·云)·机影 → ·城镇硬件求交或街区阴影图 → ·近处树冠 的次序累乘。
// 唯一改动是求值次序：凡不依赖 mask 的逐像素量（入射、主光、边缘光、斑驳噪声、
// 树冠自遮挡、暖色）全部在硬件求交之前算完并压成标量，天空色只留一个系数，
// sunColor/late_fill/twilight 只读 uniform，求交后重取。
// 跨越 town_sun 内 intersect 的逐像素活跃值由原来约 26 个浮点
// （pigment/lateral/toward/local 各 3、sky 3、key/k/height/incidence…）降为
// pos/d（求交参数）+ premask、canopy、incidence、warm×3、light、rim、skyk、lift + p×3。
// 未改 town_sun / city_query / 求交次数，保留 Metal 硬件求交、discard、完整阴影与雾。
metal::float4 tree_daylight(
    metal::float3 pigment,
    metal::float3 point,
    metal::float3 lateral,
    metal::float3 n,
    metal::float3 pos,
    metal::float3 toward,
    float d,
    float k,
    float shade,
    metal::float3 owner,
    metal::float3 p,
    /*@RESOURCES@*/
) {
    // ---- 求交前：本像素一切与 mask 无关的量 ----
    const float incidence = metal::dot(n, g.sun.xyz);
    const float key = (sq(sat((incidence + 0.28) / 1.28)) * 0.52) + (0.69 * sat(incidence));
    const float height = sat(0.54 + (0.46 * point.y));
    const float skyk = 0.76 + (0.24 * sat(n.y));
    const float cloud = sun_visibility(pos, g, noise_tex, repeat_samp);
    const float craft = flight_sun(pos - g.origin.xyz, g, shadow_tex, shadow_sampler);
    const float premask = ((1.0 - (0.96 * shade)) * cloud) * craft;
    // 近处树冠自遮挡只依赖位置，先取，求交后只留 1 个标量而非 owner×3。
    const bool close = d < 620.0;
    const float canopy = close ? canopy_visibility(pos, d, owner, g, shadow_sampler, leafDepth) : 1.0;
    const float back = sat(metal::dot(-(metal::normalize(toward)), g.sun.xyz));
    const float larch = metal::smoothstep(0.69, 0.92, k) * metal::smoothstep(0.41, 0.76, height);
    const float dapple = 0.76 + (0.46 * noise((pos.xz * 0.69) + metal::float2(0.24 * pos.y), noise_tex, repeat_samp));
    const metal::float3 warm = metal::mix(pigment, pigment * metal::float3(1.42, 1.06, 0.77), larch);
    const float rim = (((0.24 + (0.76 * sat(metal::dot(lateral, lateral)))) * back) * back) * height;
    const float dusk = twilight(g);
    const float light = ((key * ((1.0 + (0.46 * (1.0 - g.sun.w))) + (0.42 * dusk))) * dapple) + ((sat(-(incidence)) * 0.095) * (1.0 - (0.82 * dusk)));
    const float lift = 0.73 + (0.41 * height);

    // ---- 建筑直射阴影：硬件求交（RT 开）或街区阴影图（RT 关），次序同原式 ----
    float mask = premask;
    if (g.optics.x > 0.5) {
        mask = mask * town_sun(pos, d, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
    } else {
        mask = mask * district_shadow(pos - g.origin.xyz, g, shadow_sampler, district_depth);
    }
    if (close) {
        mask = mask * canopy;
    }

    // ---- 求交后：只剩依赖 mask 的组合与雾 ----
    const metal::float3 sky = (metal::float3(0.174, 0.225, 0.272) * skyk) + metal::float3(0.051);
    const metal::float3 fill = (late_fill(g) * sky) * (1.0 - (dusk * (0.55 - (0.34 * sat(incidence * mask)))));
    const metal::float3 lit = (warm * (((sunColor(g) * mask) * (metal::float3(light) + (metal::float3(0.49, 0.32, 0.105) * rim))) + fill)) * lift;
    return tonemap(fog(lit, p, g, noise_tex, repeat_samp, twilight_map, sky_volume));
}
