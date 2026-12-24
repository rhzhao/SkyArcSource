"""render020 · 手写 MSL 乙 · 跨音速凝结云激波的无贡献噪声跳过。

API: apply(src: str) -> str
  src 为 Naga 由 Dev 生成的完整 MSL。返回整份代码，只做两处插入：
  1. 在 `float condensate(` 之前插入同目录 pulse.metal 的 skyarc_pulse_keep()；
  2. 在 condensate 的 `if ((!(wingHere) && !(wake)) && !(cone)) { return 0.0; }`
     之前插入一次调用，按返回位重写 wingHere / wake / cone 三个布尔量。
  condensate 其余语句、三次 noise3_、mist_volume 的格点步进、抖动、样本次序、
  积分、光照和收尾逐字不动。

为何画面不变（证明见 pulse.metal 头注释，CPU 反例搜索见 --test）：
  · 某支被清掉，仅当该支某个因子与 vapor 无关地恰为 0，原式只会加 +0；
  · 三支都被清掉，仅当三支上界之和 <= .0029。condensate 只有 mist_volume 一处
    调用，结果只进入 `if (d > 0.003) {…}`，故该样本原本就不被采用。
  脚本断言了这两个前提（唯一调用、0.003 门、结果不逃出 if 块）。

不依赖整文件哈希或 Naga 编号：condensate 先归一化（_eN 按首次出现重编号，
名字去掉 _N 后缀），与冻结 190（Diagnostics/0.10.19/metal/variants/A.metal）
提取的 FROZEN 逐字比对；实参名由归一化与实际文本逐词对齐反查。凝结公式任何
常数、次序或调用变化都会断言失败，须重新推导上界并复核。暮光改 mist_volume
光照或收尾、其他函数增删引起的重编号均不影响匹配。

CLI:
  python3 pulse.py BASE.metal OUT.metal   写出替换后整份代码并打印前后 sha256
  python3 pulse.py --test BASE.metal      解析、变异、上界反例搜索（纯 CPU）
"""
from pathlib import Path
import hashlib
import math
import random
import re
import sys

HERE = Path(__file__).resolve().parent
HELPER = 'skyarc_pulse_keep'
LOCAL = 'skyarc_keep'
GATE = 0.003          # mist_volume: if (d > 0.003)
QUIET = 0.0029        # pulse.metal: total > 0.0029

# 冻结 190 condensate 的归一化形式。
FROZEN = """\
float condensate(
    metal::float3 p,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float d = 0.0;
    metal::float4 pulse = g.pulse;
    float z = p.z;
    float x = metal::abs(p.x);
    float t = g.eye.w;
    float _e0 = sat((x - 1.15) / 6.54);
    float lip = -4.6 + (_e0 * 6.92);
    float chord = (z - lip) / (7.87 - (6.41 * _e0));
    if (((pulse.x + pulse.y) <= 0.005) && ((((x <= 0.72) || (x > 8.3)) || (chord < -0.13)) || (chord > 1.31))) {
        return 0.0;
    }
    float _e1 = g.aero.x;
    float _e2 = sat(_e1);
    float _e3 = g.engine.w;
    float top = (_e3 >= 0.0) ? 1.0 : -1.0;
    float base = (p.y - (0.39 - (0.59 * _e0))) * top;
    bool wingHere = ((((((_e2 > 0.006) && (x > 1.03)) && (x < 8.21)) && (chord > -0.35)) && (chord < (0.632 + (0.57 * _e2)))) && (base > (-0.59 - (0.81 * _e2)))) && (base < (0.89 + (2.12 * _e2)));
    float _e4 = g.aero.y;
    float yy = p.y + ((z - 1.0) * metal::clamp(_e4, -0.28, 0.28));
    float _e5 = g.aero.z;
    float slip = metal::clamp(_e5, -0.14, 0.14);
    float r = metal::length(metal::float2(p.x - (z * slip), yy * 1.18));
    float plume = (z - 4.5) - (3.0 * pulse.z);
    bool shock = (pulse.x + pulse.y) > 0.005;
    bool wake = (((shock && (pulse.y > 0.0)) && (plume > -2.01)) && (plume < 6.01)) && (metal::abs(((r - 5.14) - (0.38 * plume)) - (0.83 * pulse.z)) < 3.47);
    float advance = ((1.55 * pulse.z) - (0.68 * pulse.x)) + (0.38 * metal::sin((t * 9.0) + pulse.w));
    float pad = (0.64 * (0.48 + pulse.z)) + (0.555 * (1.58 + (2.48 * pulse.z)));
    float dz = (z + 2.94) - advance;
    bool cone = (((((shock && (pulse.x > 0.0)) && (z < 11.61)) && (r > 0.67)) && (r < 10.4)) && (dz > (((0.94 * r) - pad) - 0.22))) && (dz < (((1.32 * r) + pad) + 2.42));
    if ((!(wingHere) && !(wake)) && !(cone)) {
        return 0.0;
    }
    metal::float3 a = metal::float3(p.xy, z - (t * 10.0));
    float _e6 = noise3_((a * 0.53) + metal::float3(pulse.w), noise_tex, repeat_samp);
    float _e7 = noise3_((a * 1.39) + metal::float3(_e6), noise_tex, repeat_samp);
    float _e8 = noise3_((a * 3.81) + metal::float3(_e7), noise_tex, repeat_samp);
    float vapor = (((_e6 - 0.5) * 0.61) + ((_e7 - 0.5) * 0.32)) + ((_e8 - 0.5) * 0.18);
    if (wake || cone) {
        float theta = metal::atan2(yy, p.x + 0.00001);
        float lobe = (0.41 * metal::cos(((theta * 3.0) + pulse.w) + (t * 3.0))) + (0.23 * metal::sin((theta * 7.0) - (t * 3.2)));
        if (cone) {
            float sweep = metal::abs(metal::cos(theta));
            float _e9 = sq(sweep);
            float front = ((-2.94 + advance) + (r * (1.32 - (0.38 * _e9)))) + (lobe * (0.48 + pulse.z));
            float delta = (z - front) + (vapor * (1.58 + (2.48 * pulse.z)));
            float rim = 1.0 - metal::smoothstep(5.6, 8.36, (r + (vapor * 2.5)) + lobe);
            float hole = metal::smoothstep(0.68, 1.68, r);
            float inner = metal::smoothstep(-0.21, 0.38, delta) * (1.0 - metal::smoothstep(0.54, 2.96 + vapor, delta));
            float cut = metal::smoothstep(-0.26, 0.085, (vapor + 0.132) - (pulse.z * (0.4 + (0.19 * metal::sin((6.0 * theta) + z)))));
            float cap = 1.0 - metal::smoothstep(7.4, 11.6, z);
            float _e10 = d;
            d = _e10 + ((((((pulse.x * hole) * rim) * inner) * cut) * cap) * (0.48 + (vapor * 0.93)));
        }
        if (wake) {
            float shell = metal::abs(((((r - 5.14) - (0.38 * plume)) - (0.83 * pulse.z)) - (1.6 * vapor)) - lobe);
            float _e11 = d;
            d = _e11 + (((((pulse.y * metal::smoothstep(-2.0, 1.0, plume)) * (1.0 - metal::smoothstep(1.0, 6.0, plume))) * (1.0 - metal::smoothstep(0.14, 1.93, shell))) * metal::smoothstep(-0.035, 0.29, vapor)) * 0.35);
        }
    }
    if (wingHere) {
        float side = (p.x > 0.0) ? 1.0 : -1.0;
        float phase = ((side * 1.73) + (z * 1.29)) - (t * 5.7);
        float _e12 = g.aero.z;
        float _e13 = g.controls.y;
        float skew = side * metal::clamp((_e12 * 1.4) + (_e13 * 0.17), -0.26, 0.26);
        float q = (chord + (0.035 * metal::sin(phase))) + (vapor * 0.17);
        float span = metal::smoothstep(1.04, 1.97, x) * (1.0 - metal::smoothstep(5.33, 7.73, x + (vapor * 0.84)));
        float fan = metal::smoothstep(-0.067, 0.125, q) * (1.0 - metal::smoothstep(0.22 + (0.19 * _e2), 0.5 + (0.57 * _e2), q));
        float rise = metal::smoothstep(-0.03, 0.35, q);
        float dx = x - (((2.12 + (1.55 * rise)) + (0.38 * q)) + skew);
        float arch = metal::exp((-0.43 * dx) * dx);
        float thickness = 0.14 + ((0.33 + (0.57 * arch)) * _e2);
        float lift = (0.146 + (0.09 * _e2)) + ((rise * _e2) * (0.29 + (0.84 * arch)));
        float center = (lift + (vapor * (0.21 + (0.69 * rise)))) + ((0.092 * metal::sin(phase)) * rise);
        float falloff = 1.0 - metal::smoothstep(0.057, thickness, metal::abs(base - center));
        float fringe = metal::smoothstep(-0.15, 0.17, (((vapor + 0.19) - (0.42 * q)) + (0.17 * arch)) - (0.095 * _e0));
        float striae = 0.5 + (0.5 * metal::cos((((base - lift) * 6.0) + (_e0 * 8.0)) + (vapor * 5.0)));
        float ridge = (1.0 - metal::smoothstep(0.045, 0.36, metal::abs((base - 0.22) - (0.19 * rise)))) * (1.0 - metal::smoothstep(0.07, 0.31, metal::abs(q - 0.1)));
        float _e14 = d;
        d = _e14 + (((_e2 * span) * (1.0 + skew)) * (((fan * falloff) * (((0.12 + (1.51 * fringe)) + vapor) + (0.15 * striae))) + (0.53 * ridge)));
    }
    float _e15 = d;
    return metal::max(0.0, _e15);
}
"""
