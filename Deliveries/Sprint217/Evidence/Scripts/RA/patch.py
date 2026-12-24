"""render030 RA · Rust-GPU facade_glass 纯算术核心（Sprint217，B = proof/M03stable 五库）。

API:  apply(src: str) -> str   纯函数，输入输出均为整份 MSL 文本（hardware/daylight/clear_dusk/nocturnal/night）。
CLI:  python3 -B patch.py BASE.metal OUT.metal

产物来源：同目录 fglass crate（Rust-GPU 0.9.0，nightly-2023-05-27，spirv-unknown-vulkan1.1）
  → gen/fglass.spv → SPIRV-Cross --msl-version 30000 → gen/fglass_probe.macos.metal（ios 逐字相同）。
  脚本校验 spv 与 MSL sha256，取唯一 noinline 生成函数，仅做机械 ABI 适配：改名 skyarc_rgpu_facade_glass_tail、
  去 __attribute__((noinline))、类型与内建加 metal:: 前缀（Naga 文件无 using namespace metal）。译文不手改。

替换范围（其余逐字不动）：facade_glass 内自 `float _eN = sat(metal::abs(metal::dot(eyeRay, n)));` 至函数末尾。
  保留为胶水（原文原次序）：g.sun 两次读取、两处 sun.w 专用化读取（g.sun.w 或时段常量）、g.optics.x、twilight(g)、
  sunColor(g)；framed 分支内的第二处 sun.w 读取上提为无条件读（常量缓冲读取，无副作用）。
  之前的 eyeRay/ray/exposure、window_sky、云 mass、bed×3、city_reflection（硬件求交）全部原位不动。
  竖梃节距以原字面量 metal::float2(2.55, 3.35) 作参数传入，防 spirv-opt 把 /2.55 折成乘倒数。
  签名、调用点、绑定、求交、样本、导数（本函数无导数）、时段专用化、镜面入口不变。
"""
from pathlib import Path
import hashlib
import re
import sys

HERE = Path(__file__).resolve().parent
GEN = HERE / 'gen'
SPV_SHA256 = '1cd21905bbdd8d080f3f4dda0e8bef5a97bf58cd1c64b95edadac50f7725d159'
MSL_SHA256 = '2987da7c38546e8c37050b7ca962990ec82aab1a6c233e7f7b700ce55f719189'
TAIL = 'skyarc_rgpu_facade_glass_tail'
GEN_SIG = ('float3', 'float3, float3, float3, float3, float3, float, float, bool, float, float3, bool, '
           'float3, float, float, float, float3, float3, float, float, float2')

# 冻结尾段：标识符去 Naga 数字后缀；<S> 为时段专用化读取（g.sun.w 或 0.24f 等常量）。
FROZEN_TAIL = """\
    float _e = sat(metal::abs(metal::dot(eyeRay, n)));
    float fresnel = 0.055 + (0.945 * metal::pow(1.0 - _e, 5.0));
    metal::float4 _e = g.sun;
    float _e = sat(metal::dot(ray, _e.xyz));
    float gloss = _e ? 0.0 : metal::pow(_e, 1650.0 / (1.0 + (metal::min(fp, 3.0) * 2.0)));
    float _e = <S>;
    metal::float3 back = (tint * (0.28 + (0.23 * _e))) + metal::float3(0.009, 0.016, 0.021);
    float clear = 1.0 - metal::smoothstep(0.049, 0.084, tint.x);
    float _e = g.optics.x;
    float faceWeight = (_e > 0.5) ? (0.25 + (0.39 * clear)) : (0.15 + (0.18 * clear));
    float _e = twilight(g);
    metal::float3 _e = sunColor(g);
    metal::float4 _e = g.sun;
    metal::float3 glass = metal::mix(back * (0.5 + (0.71 * exposure)), _e * (1.0 - (_e * (0.43 - (0.52 * metal::smoothstep(0.0, 0.46, exposure))))), metal::mix(faceWeight, 0.965, fresnel)) + (((((_e * gloss) * light) * metal::smoothstep(0.0, 0.07, metal::dot(n, _e.xyz))) * (0.69 + (1.6 * fresnel))) * blend);
    if (framed) {
        float _e = <S>;
        float _e = sq(1.0 - _e);
        float occupied = metal::smoothstep(0.103, 0.131, tint.x) * _e;
        return glass + ((metal::float3(0.63, 0.34, 0.14) * occupied) * (1.0 - fresnel));
    }
    metal::float2 cells = metal::float2((metal::abs(n.x) > metal::abs(n.z)) ? p.z : p.x, p.y) / metal::float2(2.55, 3.35);
    metal::float2 joint = metal::abs(metal::fract(cells) - metal::float2(0.5));
    float _e = curb_line(joint.x, 0.009, fp / 2.55);
    float _e = curb_line(joint.y, 0.009, fp / 3.35);
    float mullion = metal::max(_e, _e);
    return metal::mix(glass, metal::float3(0.024, 0.036, 0.051), (0.67 * mullion) * (1.0 - metal::smoothstep(0.15, 0.56, fp)));
}"""

SIG_PARAMS = ['metal::float3 p', 'metal::float3 n', 'metal::float3 tint', 'float light', 'float fp', 'bool framed']
FN_RE = re.compile(r'^metal::float3 facade_glass\(\n.*?\n\}', re.S | re.M)
ID = r'[A-Za-z_]\w*'
SPEC = r'(?:g\.sun\.w|\d+\.\d+f)'


def _norm(s: str) -> str:
    s = re.sub(r'\b(_e)\d+\b', r'\1', s)
    return re.sub(r'\b([A-Za-z][A-Za-z0-9]*(?:_[A-Za-z][A-Za-z0-9]*)*)_\d+\b', r'\1', s)


def _rgpu_helper() -> str:
    spv = (GEN / 'fglass.spv').read_bytes()
    if hashlib.sha256(spv).hexdigest() != SPV_SHA256:
        raise ValueError('fglass.spv sha256 不符')
    raw = (GEN / 'fglass_probe.macos.metal').read_bytes()
    if hashlib.sha256(raw).hexdigest() != MSL_SHA256:
        raise ValueError('fglass_probe.macos.metal sha256 不符')
    text = raw.decode()
    fns = re.findall(r'^static __attribute__\(\(noinline\)\)\n(float3) (_\d+)\(([^)]*)\)\n(\{\n.*?\n\})\n',
                     text, re.S | re.M)
    if len(fns) != 1:
        raise ValueError(f'生成函数应唯一，实得 {len(fns)}')
    ret, _name, params, body = fns[0]
    if (ret, ', '.join(p.rsplit(' ', 1)[0] for p in params.split(', '))) != GEN_SIG:
        raise ValueError(f'生成函数签名不符：{params}')
    if re.search(r'\b_\d+\(', body):
        raise ValueError('生成函数内含其他函数调用')
    pre = re.compile(r'(?<![\w:])(float[234]|bool2|fma|powr|abs|fract|mix|smoothstep|select|fast)\b')
    params, body = pre.sub(r'metal::\1', params), pre.sub(r'metal::\1', body)
    return ('// render030 RA Rust-GPU facade_glass_tail（SPIRV-Cross 产物 sha256 ' + MSL_SHA256[:16]
            + '…；机械适配：改名、去 noinline、加 metal::）\n'
            + f'static metal::{ret} {TAIL}({params})\n{body}\n\n')


def apply(src: str) -> str:
    if TAIL in src:
        raise ValueError('RA 辅助函数已存在，拒绝重复注入')
    ms = list(FN_RE.finditer(src))
    if len(ms) != 1:
        raise ValueError(f'facade_glass 定义应唯一，实得 {len(ms)}')
    m = ms[0]
    fn = m.group(0)
    params = re.findall(r'^    (.+?),?$', fn.split(') {\n', 1)[0], re.M)
    if [_norm(x) for x in params[:6]] != SIG_PARAMS:
        raise ValueError('facade_glass 前 6 个参数不符')
    p, n, tint, light, fp, framed = (x.rsplit(' ', 1)[1] for x in params[:6])

    starts = [t.start() for t in re.finditer(r'^    float _e\d+ = sat\(metal::abs\(metal::dot\(eyeRay, ' + n + r'\)\)\);$', fn, re.M)]
    if len(starts) != 1:
        raise ValueError('尾段起点应唯一')
    head, tail = fn[:starts[0]], fn[starts[0]:]
    if re.sub(rf'= {SPEC};', '= <S>;', _norm(tail)) != FROZEN_TAIL:
        raise ValueError('facade_glass 尾段与冻结形式不符')

    g1 = lambda rx, s: re.search(rx, s, re.M).groups()
    (ray,) = g1(rf'^    metal::float3 ({ID}) = metal::reflect\(eyeRay, {n}\);$', head)
    (nds,) = g1(rf'^    bool ({ID}) = no_direct_sun\(g\);$', head)
    (exposure,) = g1(rf'^    float ({ID}) = {nds} \? 0\.0 : \({light} \* {ID}\);$', head)
    (blend,) = g1(rf'^    float ({ID}) = metal::smoothstep\(-0\.04, 0\.06, {ray}\.y\);$', head)
    refl, env = g1(rf'^    metal::float3 ({ID}) = city_reflection\({p}, {n}, {ray}, {fp}, ({ID}), g,', head)
    tl = tail.split('\n')
    # 冻结尾段的行号已由 FROZEN_TAIL 固定，按行号取胶水行与变量名。
    pick = lambda i, rx: re.fullmatch(rx, tl[i]).groups()
    (gloss_nds,) = pick(4, rf'    float gloss_?\d* = ({ID}) \? 0\.0 : .*')
    sun_a, = pick(2, rf'    metal::float4 ({ID}) = g\.sun;')
    sw_back, = pick(5, rf'    float ({ID}) = {SPEC};')
    optx, = pick(8, rf'    float ({ID}) = g\.optics\.x;')
    tw, = pick(10, rf'    float ({ID}) = twilight\(g\);')
    scol, = pick(11, rf'    metal::float3 ({ID}) = sunColor\(g\);')
    sun_b, = pick(12, rf'    metal::float4 ({ID}) = g\.sun;')
    sw_frame, = pick(15, rf'        float ({ID}) = {SPEC};')
    gl = re.fullmatch(rf'    metal::float3 glass_?\d* = metal::mix\({ID} \* \(0\.5 \+ \(0\.71 \* ({ID})\)\), ({ID}) \* .*\* ({ID}\)?)\);', tl[13])
    if gloss_nds != nds or gl is None or gl.group(1) != exposure or gl.group(2) != refl or not gl.group(3).startswith(blend):
        raise ValueError('尾段接线（nds/exposure/反射/blend）与预期不符')
    if not re.search(rf'^    {ID} = {env};$', head, re.M) and env not in head:
        raise ValueError('city_reflection 背景接线异常')

    pm = re.fullmatch(r'    metal::float2 cells = .* / (metal::float2\(2\.55, 3\.35\));', _norm(tl[20]))
    if pm is None:
        raise ValueError('竖梃节距字面量不符')
    pitch = pm.group(1)  # 原字面量原样传入（冻结尾段已保证 fp / 2.55、fp / 3.35 与之同值）
    glue = [tl[2], tl[5], tl[8], tl[10], tl[11], tl[12], '    ' + tl[15].strip(),
            f'    return {TAIL}(eyeRay, {n}, {ray}, {p}, {tint}, {light}, {fp}, {framed}, {exposure}, {refl}, {nds}, '
            f'{sun_a}.xyz, {sw_back}, {optx}, {tw}, {scol}, {sun_b}.xyz, {sw_frame}, {blend}, {pitch});', '}']
    new_fn = head + '\n'.join(glue)
    out = src[:m.start()] + _rgpu_helper() + new_fn + src[m.end():]

    def cnt(tok, t):
        return len(re.findall(tok, t))
    # 调用与读取计数：只允许尾段内纯算术辅助（sat/sq/curb_line）调用减少，其余不变。
    for tok in (r'\bfacade_glass\(', r'\bcity_reflection\(', r'\bwindow_sky\(', r'\btwilight\(g\)', r'\bsunColor\(g\)',
                r'\bno_direct_sun\(g\)', r'\bmass\(', r'\bbed\(', r'g\.sun\.w', r'g\.climate\.x', r'g\.atmosphere\.x',
                r'g\.optics\.x', r'g\.sun\b'):
        if cnt(tok, out) != cnt(tok, src):
            raise ValueError(f'{tok} 次数改变')
    for tok, d in ((r'\bsat\(', 2), (r'\bsq\(', 1), (r'\bcurb_line\(', 2)):
        if cnt(tok, src) - cnt(tok, out) != d:
            raise ValueError(f'{tok} 预期减少 {d}')
    return out


if __name__ == '__main__':
    base, dst = sys.argv[1:3]
    s = Path(base).read_text()
    r = apply(s)
    Path(dst).write_text(r)
    print('base', hashlib.sha256(s.encode()).hexdigest(), base)
    print('out ', hashlib.sha256(r.encode()).hexdigest(), dst)
