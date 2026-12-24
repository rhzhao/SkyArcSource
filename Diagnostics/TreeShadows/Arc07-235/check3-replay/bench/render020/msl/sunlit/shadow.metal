// render020 · 手写 MSL 甲第二轮 · 建筑太阳遮挡（town_sun）
// 基准：Diagnostics/0.10.20/metal/ship/variants/D.metal（冻结正式候选）。由 patch.py 的 shadow() 整段替换 town_sun。
// 签名、绑定、加速结构、求交器类型、偏移 0.12 与 0.58、上限 1150、两段渐隐均与基准一致。
//
// 基准结果只取决于 [0.58, 1150] 内的最近命中 d：未命中为 1，d ≤ 0.84·1150 为全遮挡，其余按 966–1150 渐隐。
// 本候选不改该函数关系，只缩短硬件遍历：
// 1. 截短光线。基准已信任 blocks.z 的逐格太阳上界：接收点 q 满足 q.y ≥ 上界 − 8 时，
//    从 q+0.12 出发的 [0.58, 1150] 无遮挡。把同一判定用于光线上的 q = p + sun·t，
//    可知原光线在 [t+0.58, t+1150] 无命中，故上限收到 t+0.58（另留 1 m）。
//    采样点按上升高度 40/80/160/320 m 换算 t，四次读取互不依赖。网格外、太阳不高于地平线时不截短。
// 2. 分段求交。先对 [0.58, min(上限, 966)] 做任意命中，命中即全遮挡；
//    否则仅在上限超过 966 时对 [966, 上限] 求最近命中。两段同起点同方向，区间相接无缝。
// 不同于 019-S：沿用基准的 nativeAny / nativeHit（intersector<triangle_data>，不改不透明与几何类型声明），
// 第二段不再重扫 [0.58, d]。此函数不再经 city_query；city_query 本体不变。

static inline bool skyarc_sun_clear(
    metal::float3 q,
    bool day,
    device type_15 const& blocks
) {
    if (metal::any(metal::abs(q.xz) >= metal::float2(24576.0))) {
        return false;
    }
    metal::uint2 cell = static_cast<metal::uint2>((q.xz + metal::float2(24576.0)) / metal::float2(64.0));
    uint limits = static_cast<uint>(blocks[cell.x + (768u * cell.y)].z);
    uint packed = day ? (limits & 4095u) : (limits >> 12u);
    return q.y >= (static_cast<float>(packed) - 8.0);
}

float town_sun(
    metal::float3 p_23,
    float dist_4,
    constant Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    device type_15 const& blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    bool _e2 = no_direct_sun(g);
    if (_e2) {
        return 1.0;
    }
    if ((dist_4 > 3250.0) || metal::any(metal::abs(p_23.xz) >= metal::float2(24576.0))) {
        return 1.0;
    }
    // city_query 在 optics.x < 0.5 时返回 d = 1150，基准结果为 1。提前到读 blocks 之前。
    if (g.optics.x < 0.5) {
        return 1.0;
    }
    const bool day = g.sun.w > 0.5;
    // 接收点判定与基准逐字等价。
    if (skyarc_sun_clear(p_23, day, blocks)) {
        return 1.0;
    }
    const metal::float3 sun = g.sun.xyz;
    const metal::float3 o = p_23 + metal::float3(0.0, 0.12, 0.0);
    const float near_edge = 0.84 * 1150.0;
    float reach = 1150.0;
    if (sun.y > 0.0001) {
        const float rise = 1.0 / sun.y;
        const float t0 = 40.0 * rise;
        const float t1 = 80.0 * rise;
        const float t2 = 160.0 * rise;
        const float t3 = 320.0 * rise;
        const bool c0 = (t0 < 1148.0) && skyarc_sun_clear(p_23 + (sun * t0), day, blocks);
        const bool c1 = (t1 < 1148.0) && skyarc_sun_clear(p_23 + (sun * t1), day, blocks);
        const bool c2 = (t2 < 1148.0) && skyarc_sun_clear(p_23 + (sun * t2), day, blocks);
        const bool c3 = (t3 < 1148.0) && skyarc_sun_clear(p_23 + (sun * t3), day, blocks);
        // 取最近的无遮挡采样点。
        reach = c3 ? (t3 + 1.58) : reach;
        reach = c2 ? (t2 + 1.58) : reach;
        reach = c1 ? (t1 + 1.58) : reach;
        reach = c0 ? (t0 + 1.58) : reach;
    }
    const float fade = 1.0 - metal::smoothstep(2250.0, 3250.0, dist_4);
    // 近段任意命中：d ≤ 966 时渐隐项为 0，与基准的全遮挡同值。
    metal::float2 first = nativeAny(o, sun, metal::min(reach, near_edge), 0.58, nativeScene);
    if (first.y >= 0.0) {
        return 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, first.x))) * fade);
    }
    if (reach <= near_edge) {
        return 1.0;
    }
    // 远段最近命中：近段已无命中，此段最近命中即全程最近命中。
    metal::float2 tail = nativeHit(o, sun, reach, near_edge, nativeScene);
    if (tail.y < 0.0) {
        return 1.0;
    }
    return 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, tail.x))) * fade);
}
