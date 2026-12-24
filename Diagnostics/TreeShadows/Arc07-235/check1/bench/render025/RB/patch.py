"""render025 · RB · Rust-GPU Q 模块（packet 与 swell 整函数）机械回译补丁。

API：apply(src: str) -> str   输入整份 A1 MSL（Naga 由 Dev 生成），返回整份替换后文本。
适用：Materials211 baseline/{hardware,clear_dusk,daylight,night,nocturnal}.metal（含硬件求交），
      apple.metal 仅局部变量后缀不同，也可通过（非本组验收对象）。

只替换 packet、swell 两个函数定义（原位置、原签名逐字保留）。surface_swell、
另一 packet 调用点（波纹段 _e263）及其余所有文本逐字不动，不新增辅助函数。

产物来源：同目录 q-wave crate（packet、swell 均 #[inline(never)]），build-q.sh 构建
（Rust-GPU 0.9.0 / nightly-2023-05-27 → spirv-unknown-vulkan1.1 → SPIRV-Cross
vulkan-sdk-1.4.370.0 --msl --msl-version 30000 --msl-decoration-binding）。
gen/q_probe.metal 与 gen/q_wave.spv 校验 sha256 后，正则取出
`float3 _N(float2, float, float4, float4, float4, float4)`（packet）与
`float3 _M(float2, float)`（swell），只做签名/ABI 机械适配：
  · 函数头换成基线原签名（名称、参数名、类型逐字），函数体内参数名同步改名；
  · swell 体内对 _N 的调用改名为 packet；
  · 去掉 `static __attribute__((noinline))`（仅为提取而设）；
  · Naga 文件无 `using namespace metal`，float2/3/4（声明与构造）及 sin、cos、sqrt、dot、fma 加 `metal::`。
算法、常量、运算顺序、fma 一律照 SPIRV-Cross 原样，不手改。全程 FP32。

精度说明：SPIR-V 中已含 30 处 GLSL.std.450 Fma（Rust-GPU 工具链自身收缩，非 SPIRV-Cross
引入，无 NoContraction 修饰），回译后为显式 metal::fma。基线 Naga 文本为分开的乘加，
Metal 默认快速数学下是否收缩由编译器决定。二者差异为舍入级，见 README 自测数据。

CLI:
  python3 -B patch.py BASE.metal OUT.metal     写整份代码，打印前后 sha256
"""
from pathlib import Path
import hashlib
import re
import sys

HERE = Path(__file__).resolve().parent
GEN_MSL = HERE / 'gen' / 'q_probe.metal'
GEN_SPV = HERE / 'gen' / 'q_wave.spv'
MSL_SHA256 = 'ec064d7081b314f0e59ef7aa6f7aa84757659bfa9ccc59744b6c8bcfa98ca580'
SPV_SHA256 = 'd628bf0f525bcd2152a30267925abf76389a42b289a3137d2b5d494f10fd5395'
MARK = '// render025 RB Rust-GPU'

# 冻结基线两函数（局部名去掉 Naga 数字后缀后逐字比对）
FROZEN_PACKET = """\
metal::float3 packet(
    metal::float2 p,
    float t,
    metal::float4 amplitude,
    metal::float4 kx,
    metal::float4 kz,
    metal::float4 phase
) {
    metal::float4 theta = (((kx * p.x) + (kz * p.y)) - (metal::sqrt(9.81 * metal::sqrt((kx * kx) + (kz * kz))) * t)) + phase;
    metal::float4 s = metal::sin(theta);
    metal::float4 d = (amplitude * metal::cos(theta)) * (metal::float4(1.0) + (0.44 * s));
    return metal::float3(metal::dot(amplitude, s + (0.22 * ((s * s) - metal::float4(0.5)))), metal::dot(d, kx), metal::dot(d, kz));
}"""
FROZEN_SWELL = """\
metal::float3 swell(
    metal::float2 xz,
    float t
) {
    float u = metal::dot(xz, metal::float2(0.009, -0.018)) + (0.114 * t);
    float v = metal::dot(xz, metal::float2(0.029, 0.013)) - (0.193 * t);
    metal::float2 p = xz + metal::float2((7.2 * metal::sin(u)) + (2.3 * metal::cos(v)), (4.8 * metal::sin(v)) - (5.3 * metal::cos(u)));
    metal::float3 _e = packet(p, t, metal::float4(0.382, 0.222, 0.153, 0.091), metal::float4(0.07, 0.098, 0.137, 0.178), metal::float4(0.032, 0.027, -0.024, 0.115), metal::float4(0.0, 1.36, 3.41, 5.235));
    metal::float3 _e = packet(p, t, metal::float4(0.041, 0.037, 0.026, 0.018), metal::float4(-0.066, 0.24, 0.169, 0.045), metal::float4(0.132, 0.042, -0.133, 0.203), metal::float4(4.68, 1.1, 2.65, 3.92));
    metal::float3 h = _e + _e;
    float a = ((7.2 * h.y) * metal::cos(u)) + ((5.3 * h.z) * metal::sin(u));
    float b = ((4.8 * h.z) * metal::cos(v)) - ((2.3 * h.y) * metal::sin(v));
    return metal::float3(h.x, (h.y + (0.009 * a)) + (0.029 * b), (h.z - (0.018 * a)) + (0.013 * b)) * 2.2432432;
}"""

PACKET_RE = re.compile(r'^metal::float3 packet\(\n.*?\n\}', re.S | re.M)
SWELL_RE = re.compile(r'^metal::float3 swell\(\n.*?\n\}', re.S | re.M)
GEN_PACKET_RE = re.compile(
    r'static __attribute__\(\(noinline\)\)\nfloat3 (_\d+)\(float2 (_\d+), float (_\d+), float4 (_\d+), '
    r'float4 (_\d+), float4 (_\d+), float4 (_\d+)\)\n\{\n(.*?)\n\}\n', re.S)
GEN_SWELL_RE = re.compile(
    r'static __attribute__\(\(noinline\)\)\nfloat3 (_\d+)\(float2 (_\d+), float (_\d+)\)\n\{\n(.*?)\n\}\n', re.S)
BUILTINS = ('float2', 'float3', 'float4', 'sin', 'cos', 'sqrt', 'dot', 'fma')


def _norm(s: str) -> str:
    s = re.sub(r'\b(_e)\d+\b', r'\1', s)
    return re.sub(r'\b([A-Za-z][A-Za-z0-9]*(?:_[A-Za-z][A-Za-z0-9]*)*)_\d+\b', r'\1', s)


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _one(rx, src, what):
    ms = list(rx.finditer(src))
    if len(ms) != 1:
        raise ValueError(f'{what} 定义应唯一，实得 {len(ms)}')
    return ms[0]


def _params(fn_text: str):
    head = fn_text.split(') {\n', 1)[0]
    return head + ') {\n', re.findall(r'^    [\w:]+ (\w+),?$', head, re.M)


def _rename(body: str, mapping: dict) -> str:
    body = re.sub(r'\b(_\d+)\b', lambda m: mapping.get(m.group(1), m.group(1)), body)
    body = re.sub(r'(?<![\w:])(float[234])\b', r'metal::\1', body)
    return re.sub(r'(?<![\w:])(' + '|'.join(BUILTINS) + r')\(', r'metal::\1(', body)


def _generated():
    if _sha(GEN_SPV.read_bytes()) != SPV_SHA256:
        raise ValueError('q_wave.spv sha256 不符')
    raw = GEN_MSL.read_bytes()
    if _sha(raw) != MSL_SHA256:
        raise ValueError('q_probe.metal sha256 不符')
    text = raw.decode()
    packs = list(GEN_PACKET_RE.finditer(text))
    swells = list(GEN_SWELL_RE.finditer(text))
    if len(packs) != 1 or len(swells) != 1:
        raise ValueError(f'生成物应各有一个 packet/swell 形函数，实得 {len(packs)}/{len(swells)}')
    return packs[0], swells[0]


def apply(src: str) -> str:
    if MARK in src:
        raise ValueError('已注入 render025 RB，拒绝重复打补丁')
    mp = _one(PACKET_RE, src, 'packet')
    ms = _one(SWELL_RE, src, 'swell')
    if _norm(mp.group(0)) != FROZEN_PACKET:
        raise ValueError('packet 与冻结形式不符')
    if _norm(ms.group(0)) != FROZEN_SWELL:
        raise ValueError('swell 与冻结形式不符')
    if not mp.end() < ms.start():
        raise ValueError('packet 应位于 swell 之前')
    p_head, p_names = _params(mp.group(0))
    s_head, s_names = _params(ms.group(0))
    assert len(p_names) == 6 and len(s_names) == 2, (p_names, s_names)

    gp, gs = _generated()
    gp_name, gp_args, gp_body = gp.group(1), gp.groups()[1:7], gp.group(8)
    gs_name, gs_args, gs_body = gs.group(1), gs.groups()[1:3], gs.group(4)
    if gp_name not in gs_body or gs_body.count(gp_name + '(') != 2:
        raise ValueError('生成 swell 应恰好调用两次生成 packet')
    new_packet = (f'{MARK} packet（SPIRV-Cross 产物 sha256 {MSL_SHA256[:16]}…，机械适配签名）\n'
                  + p_head + _rename(gp_body, dict(zip(gp_args, p_names))) + '\n}')
    new_swell = (f'{MARK} swell（同上产物，机械适配签名）\n'
                 + s_head + _rename(gs_body, {**dict(zip(gs_args, s_names)), gp_name: 'packet'}) + '\n}')
    out = src[:mp.start()] + new_packet + src[mp.end():ms.start()] + new_swell + src[ms.end():]

    # 自校验：两函数之外逐字不变，调用点次数不变，原签名保留
    rest = lambda s, a, b: s[:a.start()] + '\0' + s[a.end():b.start()] + '\0' + s[b.end():]
    mp2, ms2 = _one(PACKET_RE, out, 'packet'), _one(SWELL_RE, out, 'swell')
    if rest(src, mp, ms) != rest(out, mp2, ms2).replace(f'{MARK} swell（同上产物，机械适配签名）\n\0', '\0').replace(
            f'{MARK} packet（SPIRV-Cross 产物 sha256 {MSL_SHA256[:16]}…，机械适配签名）\n\0', '\0'):
        raise ValueError('两函数之外文本被改动')
    for name in ('packet(', 'swell(', 'surface_swell('):
        if out.count(name) != src.count(name):
            raise ValueError(f'{name} 出现次数变化')
    if not (mp2.group(0).startswith(p_head) and ms2.group(0).startswith(s_head)):
        raise ValueError('签名被改动')
    if re.search(r'(?<![\w:])(' + '|'.join(BUILTINS) + r')\b', mp2.group(0) + ms2.group(0)):
        raise ValueError('残留无 metal:: 前缀的内建调用')
    if 'noinline' in mp2.group(0) + ms2.group(0) or 'half' in mp2.group(0) + ms2.group(0):
        raise ValueError('残留 noinline 或低精度类型')
    return out


if __name__ == '__main__':
    base, dst = sys.argv[1:3]
    s = Path(base).read_text()
    r = apply(s)
    Path(dst).write_text(r)
    print('base', _sha(s.encode()))
    print('out ', _sha(r.encode()), 'rb-rust-gpu-q')
