// render019 · 手写 MSL 甲 · 建筑直射太阳阴影（town_sun）
// 基准：0.10.15/solar/A.metal（冻结 188）。签名与绑定不变。
// 语义与基准 city_query(shadow=true, limit 1150, bias 0.58) 等价：
//   未命中 → 1；首个命中 ≤ 0.84*1150(966) → 全遮挡；否则取最近命中，
//   经 966–1150 渐隐与 2250–3250 距离渐隐。保留 Metal 硬件求交。
// 手写改动：单个无重心坐标的 intersector 复用两次求交，声明仅三角形、不透明；
// 二次最近命中把上限收到首个命中距离；optics 关闭时在读 blocks 前返回。
static inline float town_occluder(
    metal::float3 o,
    metal::float3 dir,
    metal::raytracing::primitive_acceleration_structure nativeScene
) {
    using namespace metal::raytracing;
    intersector<> tracer;
    tracer.assume_geometry_type(geometry_type::triangle);
    tracer.force_opacity(forced_opacity::opaque);
    tracer.accept_any_intersection(true);
    ray r(o, dir, 0.58f, 1150.0f);
    auto first = tracer.intersect(r, nativeScene);
    if (first.type == intersection_type::none) {
        return 1150.0f;
    }
    float d = first.distance;
    if (d <= (0.84 * 1150.0)) {
        return d;
    }
    // 最近命中必然 ≤ d：收短区间，边界未命中时回落到 d。
    tracer.accept_any_intersection(false);
    r.max_distance = metal::max(d, 0.581f);
    auto closest = tracer.intersect(r, nativeScene);
    return (closest.type == intersection_type::none) ? d : closest.distance;
}

float town_sun(
    metal::float3 p_22,
    float dist_4,
    constant Globals& g,
    metal::raytracing::primitive_acceleration_structure nativeScene,
    device type_15 const& surfaceColors,
    device type_15 const& blocks,
    constant _mslBufferSizes& _buffer_sizes
) {
    if (at_night(g)) {
        return 1.0;
    }
    if ((dist_4 > 3250.0) || metal::any(metal::abs(p_22.xz) >= metal::float2(24576.0))) {
        return 1.0;
    }
    if (g.optics.x < 0.5) {
        return 1.0;
    }
    metal::uint2 cell_1 = static_cast<metal::uint2>((p_22.xz + metal::float2(24576.0)) / metal::float2(64.0));
    metal::float2 bounds = blocks[cell_1.x + (768u * cell_1.y)].zw;
    uint limits = static_cast<uint>(bounds.x);
    uint packed_1 = sunset(g) ? (static_cast<uint>(bounds.y) >> 12u) : ((g.sun.w > 0.5) ? (limits & 4095u) : (limits >> 12u));
    if (p_22.y >= (static_cast<float>(packed_1) - 8.0)) {
        return 1.0;
    }
    float d = town_occluder(p_22 + metal::float3(0.0, 0.12, 0.0), g.sun.xyz, nativeScene);
    if (d >= 1150.0f) {
        return 1.0;
    }
    return 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, d))) * (1.0 - metal::smoothstep(2250.0, 3250.0, dist_4)));
}
