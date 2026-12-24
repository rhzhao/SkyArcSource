// render013 组甲：手写 MSL 窗格遮罩。
// 来源：graphics/shaders/district.wgsl 184-187（aa/band/fade/mask），
// 对照 Diagnostics/0.10.13/render013/A.metal 约 2621-2628 行 naga 输出。
// 同精度（全 float）、同算法、同运算顺序；不含 include，由主线程接入到 A 变体的 using namespace 之前或之后均可。
inline float pane_mask(metal::float2 panes, metal::float2 w, metal::float2 pitch, float fp) {
    metal::float2 aa = metal::clamp(metal::float2(0.55 * fp) / pitch, metal::float2(0.005), metal::float2(0.45));
    metal::float2 band = metal::float2(1.0) - metal::smoothstep(w - aa, w + aa, panes);
    float fade = metal::smoothstep(0.75, 3.8, fp);
    return metal::mix(band.x * band.y, (w.x * w.y) * 4.0, fade);
}
