"""render030 · RB (Sprint217) · Rust-GPU Q 模块（packet 与 swell 整函数）机械回译补丁。

API：apply(src: str) -> str            默认变体 r217（Rust-GPU 无 Fma，候选）
     apply_variant(src, name) -> str   name ∈ {'r217', 'opt', 'r211'}（对照/归因用）
纯函数，不读写 MSL 文件（只读本目录冻结生成物并校验 sha256）。
适用：Sprint217 D/proof/M03stable/{hardware,daylight,clear_dusk,nocturnal,night}.metal。

只替换 packet、swell 两个函数定义（原位置、原签名逐字保留）。surface_swell、landscape 波纹段的
packet 直接调用及其余全部文本逐字不动，不新增辅助函数。

变体（全部为 Rust-GPU 0.9.0 / nightly-2023-05-27 → SPIR-V → SPIRV-Cross vulkan-sdk-1.4.370.0
  --msl --msl-version 30000 --msl-decoration-binding 的机械译文，不手改）：
  r217  gen/      q-wave（本目录，算术直接写 SPIR-V 向量指令），RUSTGPU_CODEGEN_ARGS=--no-spirv-opt。
                  SPIR-V 无 GLSL.std.450 Fma，译文表达式树与 Naga 基线逐项相同（仅交换律乘法的书写
                  顺序与常数的精确十进制写法不同，FP32 值相同）。
  opt   gen_opt/  同一 crate，默认 spirv-opt 性能通道：12 处 Fma（k²、s²−0.5、swell 内乘加），
                  theta 相位链不收缩。用于把 211 的误差拆成“相位链收缩”与“其余收缩”。
  r211  ref211/   211 原样产物（bench/render025/RB/gen 复制，sha256 同 211 报告），30 处 Fma，
                  theta = fma(-ω, t, fma(kx, px, kz*pz)) + phase。原样对照。
机械适配只有：函数头换成基线原签名（名称、参数名逐字），函数体内参数名同步改名；swell 体内对生成
packet 的调用改名为 packet；去掉 noinline；float2/3/4、sin、cos、sqrt、dot、fma 补 metal::。

CLI:  python3 -B patch.py BASE.metal OUT.metal [variant]
"""
from pathlib import Path
import hashlib
import re
import sys

HERE = Path(__file__).resolve().parent
VARIANTS = {
    'r217': (HERE / 'gen' / 'q_probe.metal', 'a1252bb29eee02a74b80debe6e498701174e2338825236b33fc5f2816e466ad8',
             HERE / 'gen' / 'q_wave.spv', '94eb4da6d64592ad55e19f2d03c6c07a8e38fc431f8c927a592b1a2ae22bc1d4', 0),
    'opt': (HERE / 'gen_opt' / 'q_probe.metal', 'fc839d7a982c7b211564cbe223dadfb14a3df04285aea7496433e8cb487ca5b0',
            HERE / 'gen_opt' / 'q_wave.spv', 'ce3dce2a8264a5c592f9b1c1ac10c1aeb36efa6db4d801c7ad18b9a9132ce491', 12),
    'r211': (HERE / 'ref211' / 'q_probe.metal', 'ec064d7081b314f0e59ef7aa6f7aa84757659bfa9ccc59744b6c8bcfa98ca580',
             HERE / 'ref211' / 'q_wave.spv', 'd628bf0f525bcd2152a30267925abf76389a42b289a3137d2b5d494f10fd5395', 30),
}
MARK = '// render030 RB Rust-GPU'
OLD_MARKS = ('// render025 RB Rust-GPU', MARK)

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
    r'static __attribute__\(\(noinline\)\)\nfloat3 (\w+)\(float2 (_\d+), float (_\d+), float4 (_\d+), '
    r'float4 (_\d+), float4 (_\d+), float4 (_\d+)\)\n\{\n(.*?)\n\}\n', re.S)
GEN_SWELL_RE = re.compile(
    r'static __attribute__\(\(noinline\)\)\nfloat3 (\w+)\(float2 (_\d+), float (_\d+)\)\n\{\n(.*?)\n\}\n', re.S)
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
    body = re.sub(r'\b(_\d+|q_wave_\w+)\b', lambda m: mapping.get(m.group(1), m.group(1)), body)
    body = re.sub(r'(?<![\w:])(float[234])\b', r'metal::\1', body)
    return re.sub(r'(?<![\w:])(' + '|'.join(BUILTINS) + r')\(', r'metal::\1(', body)


def _fma_count(spv: bytes) -> int:
    import struct
    n = len(spv) // 4
    w = struct.unpack('<%dI' % n, spv[:4 * n])
    i, c = 5, 0
    while i < n:
        op, wc = w[i] & 0xffff, w[i] >> 16
        if op == 12 and w[i + 4] == 50:   # OpExtInst GLSL.std.450 Fma
            c += 1
        i += max(wc, 1)
    return c


def _generated(variant: str):
    msl, msl_sha, spv, spv_sha, fmas = VARIANTS[variant]
    spv_b = spv.read_bytes()
    if _sha(spv_b) != spv_sha:
        raise ValueError(f'{variant} q_wave.spv sha256 不符')
    if _fma_count(spv_b) != fmas:
        raise ValueError(f'{variant} SPIR-V Fma 数不符')
    raw = msl.read_bytes()
    if _sha(raw) != msl_sha:
        raise ValueError(f'{variant} q_probe.metal sha256 不符')
    text = raw.decode()
    packs, swells = list(GEN_PACKET_RE.finditer(text)), list(GEN_SWELL_RE.finditer(text))
    if len(packs) != 1 or len(swells) != 1:
        raise ValueError(f'生成物应各有一个 packet/swell 形函数，实得 {len(packs)}/{len(swells)}')
    return packs[0], swells[0], msl_sha


def apply_variant(src: str, variant: str) -> str:
    if variant not in VARIANTS:
        raise ValueError(f'未知变体 {variant}')
    if any(m in src for m in OLD_MARKS):
        raise ValueError('已注入 RB 补丁，拒绝重复打补丁')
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
    if len(p_names) != 6 or len(s_names) != 2:
        raise ValueError(f'签名参数数不符 {p_names} {s_names}')

    gp, gs, msl_sha = _generated(variant)
    gp_name, gp_args, gp_body = gp.group(1), gp.groups()[1:7], gp.group(8)
    gs_name, gs_args, gs_body = gs.group(1), gs.groups()[1:3], gs.group(4)
    if gs_body.count(gp_name + '(') != 2:
        raise ValueError('生成 swell 应恰好调用两次生成 packet')
    tag_p = f'{MARK} {variant} packet（SPIRV-Cross 产物 sha256 {msl_sha[:16]}…，机械适配签名）\n'
    tag_s = f'{MARK} {variant} swell（同上产物，机械适配签名）\n'
    new_packet = tag_p + p_head + _rename(gp_body, dict(zip(gp_args, p_names))) + '\n}'
    new_swell = tag_s + s_head + _rename(gs_body, {**dict(zip(gs_args, s_names)), gp_name: 'packet'}) + '\n}'
    out = src[:mp.start()] + new_packet + src[mp.end():ms.start()] + new_swell + src[ms.end():]

    # 自校验：两函数之外逐字不变，调用点次数不变，原签名保留
    mp2, ms2 = _one(PACKET_RE, out, 'packet'), _one(SWELL_RE, out, 'swell')
    rest = lambda s, a, b: s[:a.start()] + '\0' + s[a.end():b.start()] + '\0' + s[b.end():]
    if rest(src, mp, ms) != rest(out, mp2, ms2).replace(tag_p + '\0', '\0').replace(tag_s + '\0', '\0'):
        raise ValueError('两函数之外文本被改动')
    for name in ('packet(', 'swell(', 'surface_swell(', 'swell_fade(', 'swell_depth('):
        if out.count(name) != src.count(name):
            raise ValueError(f'{name} 出现次数变化')
    if not (mp2.group(0).startswith(p_head) and ms2.group(0).startswith(s_head)):
        raise ValueError('签名被改动')
    both = mp2.group(0) + ms2.group(0)
    if re.search(r'(?<![\w:])(' + '|'.join(BUILTINS) + r')\b', both):
        raise ValueError('残留无 metal:: 前缀的内建调用')
    if 'noinline' in both or 'half' in both or 'q_wave_' in both:
        raise ValueError('残留 noinline、低精度类型或生成名')
    if (both.count('metal::fma(') == 0) != (VARIANTS[variant][4] == 0):
        raise ValueError('fma 存在与否与 SPIR-V 不一致')
    return out


def apply(src: str) -> str:
    return apply_variant(src, 'r217')


if __name__ == '__main__':
    base, dst = sys.argv[1:3]
    var = sys.argv[3] if len(sys.argv) > 3 else 'r217'
    s = Path(base).read_text()
    r = apply_variant(s, var)
    Path(dst).write_text(r)
    print('base', _sha(s.encode()))
    print('out ', _sha(r.encode()), 'rb', var)
