// render020 · 手写 MSL 乙 · 跨音速凝结云（翼面凝结、激波锥、尾流）无贡献噪声跳过。
// 由 pulse.py 插入到 condensate() 之前；condensate 在其区域门控之后、原有
// `if (!wing && !wake && !cone) return 0.0;` 之前调用一次，按返回位重写三个布尔量。
//
// 依据：vapor 只由三次 noise3_ 合成，噪声纹理为 RG8Unorm，每次取值在 [0,1]，
// 故 |vapor| <= (.61 + .32 + .18) / 2 = .555。本函数只用与 vapor 无关的量
// （位置、帧常量、theta、lobe、phase）给翼、锥、尾流各自的贡献求上界：
//   · 某支的某个因子被证明恰为 0 → 清该支布尔量，该支原本就只加 +0，结果逐位不变；
//   · 三支上界之和 <= .0029 → 返回 0，condensate 返回 0.0。真实密度 <= .0029，
//     mist_volume 的 `d > .003` 门本来就不会采用该样本，故画面不变。
// 不改步进格点、抖动、样本次序、积分、光照和收尾；不读纹理。
// SKYARC_V = .555 + 余量，SKYARC_M 为 fast-math 舍入留的自变量余量。

uint skyarc_pulse_keep(
    metal::float3 p,
    constant Globals& g,
    float reach,
    float chord,
    float base,
    float yy,
    float r,
    float plume,
    float advance,
    bool wing_here,
    bool wake,
    bool cone
) {
    const float SKYARC_V = 0.5552;
    const float SKYARC_M = 0.002;
    metal::float4 pulse = g.pulse;
    float z = p.z;
    float x = metal::abs(p.x);
    float t = g.eye.w;
    float total = 0.0;
    if (wake || cone) {
        float theta = metal::atan2(yy, p.x + 0.00001);
        float lobe = (0.41 * metal::cos(((theta * 3.0) + pulse.w) + (t * 3.0))) + (0.23 * metal::sin((theta * 7.0) - (t * 3.2)));
        if (cone) {
            float hole = metal::smoothstep(0.68, 1.68, r);
            float cap = 1.0 - metal::smoothstep(7.4, 11.6, z);
            float rim = 1.0 - metal::smoothstep(5.6, 8.36, (r + lobe) - ((2.5 * SKYARC_V) + SKYARC_M));
            float sweep = metal::abs(metal::cos(theta));
            float front = ((-2.94 + advance) + (r * (1.32 - (0.38 * sq(sweep))))) + (lobe * (0.48 + pulse.z));
            float spread = (SKYARC_V * metal::abs(1.58 + (2.48 * pulse.z))) + SKYARC_M;
            float enter = metal::smoothstep(-0.21, 0.38, (z - front) + spread);
            float leave = 1.0 - metal::smoothstep(0.54, 2.96 + SKYARC_V, (z - front) - spread);
            float cut = metal::smoothstep(-0.26, 0.085, ((SKYARC_V + 0.132) + SKYARC_M) - (pulse.z * (0.4 + (0.19 * metal::sin((6.0 * theta) + z)))));
            if (((((((hole <= 0.0) || (cap <= 0.0)) || (rim <= 0.0)) || (enter <= 0.0)) || (leave <= 0.0)) || (cut <= 0.0))) {
                cone = false;
            } else {
                total = total + ((((((pulse.x * hole) * cap) * rim) * (enter * leave)) * cut) * ((0.48 + (0.93 * SKYARC_V)) + SKYARC_M));
            }
        }
        if (wake) {
            float ring = ((r - 5.14) - (0.38 * plume)) - (0.83 * pulse.z);
            float shell = metal::max(0.0, metal::abs(ring - lobe) - ((1.6 * SKYARC_V) + SKYARC_M));
            float head = metal::smoothstep(-2.0, 1.0, plume);
            float tail = 1.0 - metal::smoothstep(1.0, 6.0, plume);
            float body = 1.0 - metal::smoothstep(0.14, 1.93, shell);
            if ((((head <= 0.0) || (tail <= 0.0)) || (body <= 0.0))) {
                wake = false;
            } else {
                total = total + ((((pulse.y * head) * tail) * body) * (0.35 + SKYARC_M));
            }
        }
    }
    if (wing_here) {
        float a = sat(g.aero.x);
        float side = (p.x > 0.0) ? 1.0 : -1.0;
        float phase = ((side * 1.73) + (z * 1.29)) - (t * 5.7);
        float wave = metal::sin(phase);
        float skew = side * metal::clamp((g.aero.z * 1.4) + (g.controls.y * 0.17), -0.26, 0.26);
        float q_lo = (chord + (0.035 * wave)) - ((0.17 * SKYARC_V) + SKYARC_M);
        float q_hi = (chord + (0.035 * wave)) + ((0.17 * SKYARC_V) + SKYARC_M);
        float inboard = metal::smoothstep(1.04, 1.97, x);
        float outboard = 1.0 - metal::smoothstep(5.33, 7.73, x - ((0.84 * SKYARC_V) + SKYARC_M));
        float open = metal::smoothstep(-0.067, 0.125, q_hi);
        float shut = 1.0 - metal::smoothstep(0.22 + (0.19 * a), 0.5 + (0.57 * a), q_lo);
        float rise_lo = metal::smoothstep(-0.03, 0.35, q_lo);
        float rise_hi = metal::smoothstep(-0.03, 0.35, q_hi);
        float swing = (SKYARC_V * (0.21 + (0.69 * rise_hi))) + SKYARC_M;
        float c_lo = (((0.146 + (0.09 * a)) + ((rise_lo * a) * 0.29)) + metal::min((0.092 * wave) * rise_lo, (0.092 * wave) * rise_hi)) - swing;
        float c_hi = (((0.146 + (0.09 * a)) + ((rise_hi * a) * 1.13)) + metal::max((0.092 * wave) * rise_lo, (0.092 * wave) * rise_hi)) + swing;
        float gap = metal::max(0.0, metal::max(c_lo - base, base - c_hi));
        float sheet = 1.0 - metal::smoothstep(0.057, (0.14 + (0.9 * a)) + SKYARC_M, gap);
        float crest_y = metal::max(0.0, metal::max((0.19 * rise_lo) - (base - 0.22), (base - 0.22) - (0.19 * rise_hi)) - SKYARC_M);
        float crest_q = metal::max(0.0, metal::max(q_lo - 0.1, 0.1 - q_hi));
        float crest_a = 1.0 - metal::smoothstep(0.045, 0.36, crest_y);
        float crest_b = 1.0 - metal::smoothstep(0.07, 0.31, crest_q);
        float glow = metal::smoothstep(-0.15, 0.17, (((SKYARC_V + 0.19) + SKYARC_M) - (0.42 * q_lo)) + (0.17 - (0.095 * reach)));
        float bracket = (((0.12 + (1.51 * glow)) + SKYARC_V) + 0.15) + SKYARC_M;
        bool flat = (((open <= 0.0) || (shut <= 0.0)) || (sheet <= 0.0));
        bool bare = ((crest_a <= 0.0) || (crest_b <= 0.0));
        if ((((inboard <= 0.0) || (outboard <= 0.0)) || (flat && bare))) {
            wing_here = false;
        } else {
            total = total + ((((a * inboard) * outboard) * (1.0 + skew)) * ((((open * shut) * sheet) * bracket) + (0.53 * (crest_a * crest_b))));
        }
    }
    uint keep = 0u;
    if (total > 0.0029) {
        if (wing_here) {
            keep = keep + 1u;
        }
        if (wake) {
            keep = keep + 2u;
        }
        if (cone) {
            keep = keep + 4u;
        }
    }
    return keep;
}
