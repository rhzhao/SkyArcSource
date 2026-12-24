"""render025 RA · Rust-GPU P 模块：kovik_pane 全函数 + kovik_rooms 尾段（level 至返回）。

API:  apply(src: str) -> str   输入输出均为整份 A1 MSL 文本（Materials211 baseline 四时段 + hardware；
                               apple.metal 亦可，标识符后缀不同但结构相同）。
CLI:  python3 -B patch.py BASE.metal OUT.metal      打印前后 sha256

产物来源：同目录 kovik-p crate（Rust-GPU 0.9.0，nightly-2023-05-27，spirv-unknown-vulkan1.1）
  → gen/kovik_p.spv → SPIRV-Cross vulkan-sdk-1.4.370.0 --msl-version 30000 → gen/kovik_probe.macos.metal
  （ios 产物逐字相同）。脚本校验 spv 与 MSL 的 sha256，用正则取出两个 noinline 函数：
    float4 _N(float)                                  → skyarc_rgpu_kovik_pane
    float3 _N(float, float, float, float2, float, float) → skyarc_rgpu_kovik_rooms_tail
  只做机械 ABI 适配，不改算法、常量与次序：改名；去 __attribute__((noinline))（仅为提取而设）；
  Naga 文件无全局 using namespace metal，类型与内建加 metal:: 前缀。

替换范围（其余逐字不动）：
  · kovik_pane：签名不变，函数体改为 return skyarc_rgpu_kovik_pane(k);
  · kovik_rooms：从 `float level` 到 return 共 4 行改为
        return skyarc_rgpu_kovik_rooms_tail(k, <suite noise>, <bulb noise>, cover, mean, blur);
    两次 noise 调用、纹理与采样、uv/aa/cover/mean/blur（窗格导数相关）均保持原式原位。
  · 两个辅助函数插在 kovik_pane 定义之前。调用点、签名、绑定、求交、时段专用化不变。
精度：仅 FP32。Rust-GPU 把 0.71*suite + 0.29*bulb 收缩为 GLSL Fma（回译为 fma(0.71, suite, 0.29*bulb)），
  原 Naga 式为分开乘加，Metal 默认 fast-math 下亦可能收缩；位级差异见 README 与 selftest。
"""
from pathlib import Path
import hashlib
import re
import sys

HERE = Path(__file__).resolve().parent
GEN = HERE / 'gen'
SPV_SHA256 = '4d9d951f194fc08801dfc1402420b3632cd0526eb0b8cdf0420a07425475b4db'
MSL_SHA256 = 'f860b15ce423e94131a5a9dab51c341dc1cead20bf1bce3b31b0f5e6b92469b4'
PANE = 'skyarc_rgpu_kovik_pane'
TAIL = 'skyarc_rgpu_kovik_rooms_tail'

# 冻结形式：标识符去掉 Naga 数字后缀后逐字比对。
FROZEN_PANE = """\
metal::float4 kovik_pane(
    float k
) {
    metal::float2 pitch = metal::float2(2.39, 3.36);
    metal::float2 halfPane = metal::float2(0.285, 0.295);
    if (k == 54.0) {
        pitch = metal::float2(2.08, 3.32);
        halfPane = metal::float2(0.282, 0.325);
    }
    if (k == 55.0) {
        pitch = metal::float2(2.66, 3.32);
        halfPane = metal::float2(0.226, 0.283);
    }
    if (k == 57.0) {
        pitch.x = 3.64;
        halfPane = metal::float2(0.385, 0.31);
    }
    if (k == 58.0) {
        pitch = metal::float2(3.24, 4.48);
        halfPane = metal::float2(0.377, 0.35);
    }
    if (k == 59.0) {
        pitch = metal::float2(1.62, 4.06);
        halfPane = metal::float2(0.455, 0.363);
    }
    metal::float2 _e = pitch;
    metal::float2 _e = halfPane;
    return metal::float4(_e, _e);
}"""

FROZEN_ROOMS = """\
metal::float3 kovik_rooms(
    float k,
    metal::float3 p,
    metal::float3 n,
    float fp,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float4 _e = kovik_pane(k);
    float u = metal::dot(p.xz, metal::normalize(metal::float2(n.z, -(n.x)) + metal::float2(0.00001)));
    metal::float2 uv = metal::float2(u, p.y - ((k == 59.0) ? 42.69 : 22.25)) / _e.xy;
    metal::float2 aa = metal::clamp(metal::float2(0.47 * fp) / _e.xy, metal::float2(0.008), metal::float2(0.405));
    metal::float2 f = metal::abs(metal::fract(uv) - metal::float2(0.5));
    metal::float2 cover = metal::float2(1.0) - metal::smoothstep(_e.zw - aa, _e.zw + aa, f);
    float mean = (4.0 * _e.z) * _e.w;
    float blur = metal::smoothstep(0.64, 3.2, fp);
    metal::float2 seed = metal::floor(p.xz * 0.014);
    float _e = noise(metal::floor(uv * metal::float2((k == 59.0) ? 0.22 : 0.5, 1.0)) + seed, noise_tex, repeat_samp);
    float _e = noise(metal::floor(uv) + metal::float2(311.0, 151.0), noise_tex, repeat_samp);
    float level = metal::smoothstep(0.46, 0.69, (0.71 * _e) + (0.29 * _e));
    metal::float3 shade = metal::mix(metal::float3(1.0, 0.512, 0.213), metal::float3(0.52, 0.72, 1.0), metal::smoothstep(0.48, 0.86, _e) * ((k >= 57.0) ? 0.94 : 0.26));
    float mask = metal::mix(cover.x * cover.y, mean, blur);
    return (metal::mix(shade * level, metal::float3(0.34, 0.227, 0.163), blur) * mask) * metal::mix(1.04, 0.21, blur);
}"""

PANE_RE = re.compile(r'^metal::float4 kovik_pane\(\n.*?\n\}', re.S | re.M)
ROOMS_RE = re.compile(r'^metal::float3 kovik_rooms\(\n.*?\n\}', re.S | re.M)
ID = r'[A-Za-z_]\w*'


def _norm(s: str) -> str:
    s = re.sub(r'\b(_e)\d+\b', r'\1', s)
    return re.sub(r'\b([A-Za-z][A-Za-z0-9]*(?:_[A-Za-z][A-Za-z0-9]*)*)_\d+\b', r'\1', s)


def _one(rx, src, what):
    ms = list(rx.finditer(src))
    if len(ms) != 1:
        raise ValueError(f'{what} 定义应唯一，实得 {len(ms)}')
    return ms[0]


def _rgpu_helpers() -> str:
    spv = (GEN / 'kovik_p.spv').read_bytes()
    if hashlib.sha256(spv).hexdigest() != SPV_SHA256:
        raise ValueError('kovik_p.spv sha256 不符')
    raw = (GEN / 'kovik_probe.macos.metal').read_bytes()
    if hashlib.sha256(raw).hexdigest() != MSL_SHA256:
        raise ValueError('kovik_probe.macos.metal sha256 不符')
    text = raw.decode()
    fns = re.findall(r'^static __attribute__\(\(noinline\)\)\n(float[34]) (_\d+)\(([^)]*)\)\n(\{\n.*?\n\})\n',
                     text, re.S | re.M)
    sig = {('float4', 'float'): PANE,
           ('float3', 'float, float, float, float2, float, float'): TAIL}
    out = {}
    for ret, _name, params, body in fns:
        key = (ret, ', '.join(p.rsplit(' ', 1)[0] for p in params.split(', ')))
        if key not in sig or sig[key] in out:
            raise ValueError(f'意外的生成函数 {ret} {_name}({params})')
        out[sig[key]] = (ret, params, body)
    if set(out) != {PANE, TAIL}:
        raise ValueError(f'生成函数不全：{sorted(out)}')
    if re.search(r'\b_\d+\(', ''.join(b for _, _, b in out.values())):
        raise ValueError('生成函数内含其他函数调用，需重新核对')
    pre = re.compile(r'(?<![\w:])(float[234]|bool2|select|mix|smoothstep|fma)\b')
    parts = ['// render025 RA Rust-GPU P（SPIRV-Cross 产物 sha256 ' + MSL_SHA256[:16]
             + '…；机械适配：改名、去 noinline、加 metal::）']
    for name in (PANE, TAIL):
        ret, params, body = out[name]
        params, body = pre.sub(r'metal::\1', params), pre.sub(r'metal::\1', body)
        parts.append(f'static metal::{ret} {name}({params})\n{body}')
    return '\n'.join(parts) + '\n\n'


def apply(src: str) -> str:
    if PANE in src or TAIL in src:
        raise ValueError('RA 辅助函数已存在，拒绝重复注入')
    mp = _one(PANE_RE, src, 'kovik_pane')
    mr = _one(ROOMS_RE, src, 'kovik_rooms')
    if _norm(mp.group(0)) != FROZEN_PANE:
        raise ValueError('kovik_pane 与冻结形式不符')
    if _norm(mr.group(0)) != FROZEN_ROOMS:
        raise ValueError('kovik_rooms 与冻结形式不符')
    if mr.start() < mp.end():
        raise ValueError('kovik_rooms 应位于 kovik_pane 之后')

    pane = mp.group(0)
    (k_pane,) = re.findall(rf'^    float ({ID})\n\) \{{', pane, re.M)
    new_pane = pane.split(') {\n', 1)[0] + f') {{\n    return {PANE}({k_pane});\n}}'

    rooms = mr.group(0)
    k = re.match(rf'metal::float3 kovik_rooms\(\n    float ({ID}),', rooms).group(1)
    g = lambda rx: re.search(rx, rooms, re.M).groups()
    (cover,) = g(rf'^    metal::float2 ({ID}) = metal::float2\(1\.0\) - metal::smoothstep\(')
    (mean,) = g(rf'^    float ({ID}) = \(4\.0 \* ')
    (blur,) = g(rf'^    float ({ID}) = metal::smoothstep\(0\.64, 3\.2, ')
    (suite,) = g(rf'^    float ({ID}) = noise\(metal::floor\({ID} \* metal::float2\(')
    (bulb,) = g(rf'^    float ({ID}) = noise\(metal::floor\({ID}\) \+ metal::float2\(311\.0, 151\.0\)')
    lv = re.search(rf'^    float ({ID}) = metal::smoothstep\(0\.46, 0\.69, \(0\.71 \* ({ID})\) \+ \(0\.29 \* ({ID})\)\);\n', rooms, re.M)
    if lv is None or (lv.group(2), lv.group(3)) != (suite, bulb):
        raise ValueError('level 行的 noise 接线与预期不符')
    sh = re.search(rf'metal::smoothstep\(0\.48, 0\.86, ({ID})\) \* \(\({ID} >= 57\.0\)', rooms)
    mk = re.search(rf'^    float {ID} = metal::mix\(({ID})\.x \* ({ID})\.y, ({ID}), ({ID})\);$', rooms, re.M)
    if sh.group(1) != bulb or mk.groups() != (cover, cover, mean, blur):
        raise ValueError('shade/mask 接线与预期不符')
    tail_start = lv.start()
    new_rooms = (rooms[:tail_start]
                 + f'    return {TAIL}({k}, {suite}, {bulb}, {cover}, {mean}, {blur});\n}}')
    if rooms[tail_start:].count('\n') != 4:
        raise ValueError('尾段应为 4 行（level/shade/mask/return）')

    out = (src[:mp.start()] + _rgpu_helpers() + new_pane + src[mp.end():mr.start()]
           + new_rooms + src[mr.end():])
    for tok in ('kovik_pane', 'kovik_rooms', 'noise', 'kovik_surface'):
        cnt = lambda t: len(re.findall(rf'\b{tok}\(', t))
        if cnt(out) != cnt(src):
            raise ValueError(f'{tok} 出现次数改变')
    return out


if __name__ == '__main__':
    base, dst = sys.argv[1:3]
    s = Path(base).read_text()
    r = apply(s)
    Path(dst).write_text(r)
    print('base', hashlib.sha256(s.encode()).hexdigest(), base)
    print('out ', hashlib.sha256(r.encode()).hexdigest(), dst)
