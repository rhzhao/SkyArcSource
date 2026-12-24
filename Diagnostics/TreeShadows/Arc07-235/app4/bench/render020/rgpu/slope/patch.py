"""render020 · Rust-GPU 甲 · slope_albedo 地形间接光反照率算术段。

API（输入输出均为整份 MSL str，Mac/iOS 通用）：
  rust(src) -> str   换成 Rust-GPU → SPIRV-Cross 产物的机械适配
  hand(src) -> str   换成手写等价 MSL
src 为 Naga 由 Dev 生成的完整 MSL（核对基线 Diagnostics/0.10.20/metal/variants/A.metal L1148）。

只换 slope_albedo 内的纯算术（两次 smoothstep、三次 mix、四个常量色）。
snow_coverage 调用及其实参、噪声、纹理/采样绑定、两个调用点（terrain_irradiance
L1238、L1771）、硬件光追逐字不动。改后函数体：
    float _eN = snow_coverage(<原实参>);
    return <helper>(<height>, _eN);
原式先算 inland/high 再调 snow_coverage；二者无副作用、互不依赖，顺序调整不改结果。

产物来源：同目录 slope-albedo crate（slope_mix，#[inline(never)] 以便单独成函数），
  bench/render013/rust-gpu/scripts/build-shader.sh 构建，SPIRV-Cross 输出存为
  slope_probe.spirv-cross.metal（macos 与 ios 产物逐字相同）。脚本校验其 sha256，
  用正则取出 `float3 _N(float, float)` 函数，只做以下机械适配，不改算法与常量：
    · 函数名 _N → skyarc_rgpu_slope_mix；参数名不变；
    · 去掉 `__attribute__((noinline))`（仅为提取而设，生产不应阻止内联）；
    · Naga 文件无 `using namespace metal`，float3/mix/smoothstep 加 `metal::` 前缀。

CLI:
  python3 patch.py rust|hand BASE.metal OUT.metal   写整份代码，打印前后 sha256
"""
from pathlib import Path
import hashlib
import re
import sys

HERE = Path(__file__).resolve().parent
RGPU_MSL = HERE / 'slope_probe.spirv-cross.metal'
RGPU_SHA256 = '2f3f67962ef32ba1d29a7b67d7e629c2a400613f0c6dbc8a704587bf61ca4c23'
SPV_SHA256 = 'a9e4a6a3cc013e43fd011c88508c50bc510a90cb36e495769981d3560a580b0e'

# 冻结的 slope_albedo，标识符去掉 Naga 的 _N 后缀后逐字比对。
FROZEN = """\
metal::float3 slope_albedo(
    metal::float2 xz,
    float height,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    metal::float3 inland = metal::mix(metal::float3(0.49, 0.355, 0.196), metal::float3(0.086, 0.158, 0.077), metal::smoothstep(1.0, 19.0, height));
    metal::float3 high = metal::mix(inland, metal::float3(0.185, 0.168, 0.156), metal::smoothstep(720.0, 1090.0, height));
    float _e = snow_coverage(xz, height, noise_tex, repeat_samp);
    return metal::mix(high, metal::float3(0.76, 0.803, 0.84), _e);
}"""

HAND = """\
// render020 手写 MSL · slope_albedo 算术段（与 Naga 原式同常量、同次序）
static inline metal::float3 skyarc_hand_slope_mix(float h, float snow) {
    metal::float3 inland = metal::mix(metal::float3(0.49, 0.355, 0.196), metal::float3(0.086, 0.158, 0.077), metal::smoothstep(1.0, 19.0, h));
    metal::float3 high = metal::mix(inland, metal::float3(0.185, 0.168, 0.156), metal::smoothstep(720.0, 1090.0, h));
    return metal::mix(high, metal::float3(0.76, 0.803, 0.84), snow);
}
"""

FN_RE = re.compile(r'metal::float3 slope_albedo\(\n.*?\n\}', re.S)


def _norm(s: str) -> str:
    s = re.sub(r'\b(_e)\d+\b', r'\1', s)
    return re.sub(r'\b([A-Za-z][A-Za-z0-9]*(?:_[A-Za-z][A-Za-z0-9]*)*)_\d+\b', r'\1', s)


def _locate(src: str):
    ms = list(FN_RE.finditer(src))
    assert len(ms) == 1, f'slope_albedo 定义应唯一，实得 {len(ms)}'
    m = ms[0]
    body = m.group(0)
    assert _norm(body) == FROZEN, 'slope_albedo 与冻结形式不符，须重新核对算术段'
    params = re.findall(r'^    (?:metal::float2|float) (\w+),$', body, re.M)
    xz, height = params
    call = re.search(r'^    float (_e\d+) = (snow_coverage\([^;]*\));$', body, re.M)
    assert call and call.group(2) == f'snow_coverage({xz}, {height}, noise_tex, repeat_samp)'
    return m, height, call


def _apply(src: str, helper_src: str, helper_name: str) -> str:
    assert helper_name not in src, f'{helper_name} 已存在，疑似重复打补丁'
    m, height, call = _locate(src)
    head = m.group(0).split(') {\n', 1)[0] + ') {\n'
    new_fn = (head
              + f'    float {call.group(1)} = {call.group(2)};\n'
              + f'    return {helper_name}({height}, {call.group(1)});\n}}')
    out = src[:m.start()] + helper_src + '\n' + new_fn + src[m.end():]
    assert out.count('snow_coverage(') == src.count('snow_coverage(')
    assert out.count('slope_albedo(') == src.count('slope_albedo(')
    return out


def _rgpu_helper() -> str:
    if hashlib.sha256(RGPU_MSL.with_name('slope_albedo.spv').read_bytes()).hexdigest() != SPV_SHA256:
        raise ValueError('slope_albedo.spv digest mismatch')
    raw = RGPU_MSL.read_bytes()
    got = hashlib.sha256(raw).hexdigest()
    assert got == RGPU_SHA256, f'Rust-GPU 产物哈希不符：{got}'
    text = raw.decode()
    fns = re.findall(r'static __attribute__\(\(noinline\)\)\nfloat3 (_\d+)\(float (_\d+), float (_\d+)\)\n\{\n(    return [^\n]*;)\n\}', text)
    assert len(fns) == 1, f'应有一个 float3 _N(float,float) 函数，实得 {len(fns)}'
    name, a, b, ret = fns[0]
    ret = re.sub(r'(?<![\w:])(float3|mix|smoothstep)\(', r'metal::\1(', ret)
    return ('// render020 Rust-GPU slope_mix（SPIRV-Cross 产物 sha256 ' + RGPU_SHA256[:16]
            + '…，机械适配：改名、去 noinline、加 metal::）\n'
            + f'static metal::float3 skyarc_rgpu_slope_mix(float {a}, float {b})\n{{\n{ret}\n}}\n')


def rust(src: str) -> str:
    return _apply(src, _rgpu_helper(), 'skyarc_rgpu_slope_mix')


def hand(src: str) -> str:
    return _apply(src, HAND, 'skyarc_hand_slope_mix')


if __name__ == '__main__':
    mode, base, out = sys.argv[1:4]
    s = Path(base).read_text()
    r = {'rust': rust, 'hand': hand}[mode](s)
    Path(out).write_text(r)
    print('base', hashlib.sha256(s.encode()).hexdigest())
    print('out ', hashlib.sha256(r.encode()).hexdigest(), mode)
