"""Independent217 · RA r2 · 对 render030/RA/patch.py 的增量草稿（未运行、未测试）。

用法设想：复制 K/RA/patch.py 为新臂（例如 K/RA2/patch.py），把 _rgpu_helper() 的机械适配段换成本文件的
post_process()，把 GEN_SIG 换成 GEN_SIG_R2，把胶水调用去掉末尾 pitch 实参，并用 check_spv() 取代单纯的哈希核对。
其余逻辑（尾段冻结比对、计数守恒、重复注入拒绝）沿用 b2。

本文件只定义纯函数，没有文件写入。每条改名都写明了成立条件；条件不满足时拒绝，不做“尽量适配”。
"""
from __future__ import annotations

import re
import struct

# r2 生成函数签名（19 参，去掉 b2 的 float2 pitch）。
GEN_SIG_R2 = ('float3', 'float3, float3, float3, float3, float3, float, float, bool, float, float3, bool, '
              'float3, float, float, float, float3, float3, float, float')

# ---------------------------------------------------------------- SPIR-V 级门禁
_OP_EXT_INST_IMPORT = 11
_OP_EXT_INST = 12
_OP_DECORATE = 71
_GLSL_FMA = 50
_GLSL_NCLAMP_SET = {79, 80, 81}  # NMin 79, NMax 80, NClamp 81：r2 不应出现（会译成 precise::）
_DEC_NO_CONTRACTION = 42
_DEC_FP_FAST_MATH = 40


def check_spv(spv: bytes) -> dict:
    """逐字解析 SPIR-V，返回计数；任一门禁不满足即抛错。

    门禁：GLSL.std.450 Fma == 0；NMin/NMax/NClamp == 0；NoContraction == 0；FPFastMathMode == 0；
    只有 32 位浮点（OpTypeFloat 宽度集合 == {32}）。
    """
    if len(spv) % 4 or spv[:4] not in (b'\x03\x02\x23\x07', b'\x07\x23\x02\x03'):
        raise ValueError('不是 SPIR-V 模块')
    fmt = '<' if spv[:4] == b'\x03\x02\x23\x07' else '>'
    words = struct.unpack(f'{fmt}{len(spv) // 4}I', spv)
    i, glsl_ids, fma, nmm, noc, ffm, widths = 5, set(), 0, 0, 0, 0, set()
    while i < len(words):
        wc, op = words[i] >> 16, words[i] & 0xFFFF
        if wc == 0:
            raise ValueError('SPIR-V 指令字数为 0')
        ins = words[i:i + wc]
        if op == _OP_EXT_INST_IMPORT:
            name = struct.pack(f'{fmt}{wc - 2}I', *ins[2:]).split(b'\0', 1)[0]
            if name == b'GLSL.std.450':
                glsl_ids.add(ins[1])
        elif op == _OP_EXT_INST and ins[3] in glsl_ids:
            fma += ins[4] == _GLSL_FMA
            nmm += ins[4] in _GLSL_NCLAMP_SET
        elif op == _OP_DECORATE:
            noc += ins[2] == _DEC_NO_CONTRACTION
            ffm += ins[2] == _DEC_FP_FAST_MATH
        elif op == 22:  # OpTypeFloat
            widths.add(ins[2])
        i += wc
    res = dict(fma=fma, nminmax=nmm, no_contraction=noc, fp_fast_math=ffm, float_widths=sorted(widths))
    if fma or nmm or noc or ffm or widths != {32}:
        raise ValueError(f'SPIR-V 门禁失败：{res}')
    return res


# ---------------------------------------------------------------- MSL 机械适配
_SAT_INLINE = re.compile(r'^fast::clamp\((.*), 0\.0, 1\.0\)$')
_ID = r'_\d+'


def _strip_outer(expr: str) -> str:
    expr = expr.strip()
    while expr.startswith('(') and expr.endswith(')'):
        depth = 0
        for k, ch in enumerate(expr):
            depth += (ch == '(') - (ch == ')')
            if depth == 0 and k != len(expr) - 1:
                return expr
        expr = expr[1:-1].strip()
    return expr


def _first_arg(text: str, start: int) -> str:
    """text[start] 是 '(' 之后第一个字符，返回第一个顶层实参。"""
    depth, k = 0, start
    while k < len(text):
        ch = text[k]
        if ch == '(':
            depth += 1
        elif ch == ')':
            if depth == 0:
                break
            depth -= 1
        elif ch == ',' and depth == 0:
            break
        k += 1
    return text[start:k]


def _resolve(body: str, expr: str) -> str:
    """若 expr 是单个临时变量，返回它在函数体内唯一赋值的右侧；否则原样返回。"""
    expr = _strip_outer(expr)
    if re.fullmatch(_ID, expr):
        defs = re.findall(rf'^\s*float {expr} = (.*);$', body, re.M)
        if len(defs) != 1:
            raise ValueError(f'{expr} 定义不唯一')
        return _strip_outer(defs[0])
    return expr


def _base_is_unit_interval(body: str, arg: str) -> bool:
    """powr→pow 改名的成立条件：底数在 [0,1]。

    接受两种形状（SPIRV-Cross 对 sat 的内联结果）：
      fast::clamp(X, 0.0, 1.0)            —— gloss 的底数 _e183
      1.0 - fast::clamp(X, 0.0, 1.0)      —— fresnel 的底数 1 - _e169
    二者经 clamp 后都落在 [0,1]（NaN 输入除外，见 report §4 陷阱 T6）。
    """
    e = _resolve(body, arg)
    if e.startswith('1.0 - '):
        e = _resolve(body, e[len('1.0 - '):])
    return bool(_SAT_INLINE.match(e))


def post_process(params: str, body: str) -> tuple[str, str]:
    """把 SPIRV-Cross 生成函数机械改写为与 Naga 基线同名内建的形式。返回 (params, body)。

    规则（只改名，不改树）：
      R1 fast::clamp|min|max → metal::clamp|min|max
         成立条件：Naga 基线写的是 metal::clamp/min/max，管线以 CompileOptions::new()（默认 fast-math）编译，
         此时 metal:: 解析为 fast:: 版本，改名前后同一实现；若将来改为 precise 编译，改名后跟随基线一起变成
         precise，仍然一致。反之若不改名，precise 编译下两者会分叉。
      R2 powr → metal::pow
         成立条件：底数经 sat 落在 [0,1]、指数 > 0（5.0；1650/(1+2·min(fp,3))，fp ≥ 0）。GLSL.std.450 Pow 在
         x<0 或 x=0∧y≤0 时未定义，SPIRV-Cross 为此选 powr；在本函数定义域内 pow 与 powr 数学相同，改回基线同名
         调用后由 Metal 编译器以同一规则降级（例如常整数指数 5.0 是否展开为乘法链）。条件不满足即拒绝。
      R3 其余内建（abs/fract/mix/smoothstep/dot/float2/float3/bool2/select）补 metal:: 前缀，同 b2。
    拒收：任何 fma(、precise::、残留 powr；倒数常量 0.392156…/0.196078…/0.298507…/0.149253…（spirv-opt 折叠痕迹）。
    """
    if re.search(r'\bfma\(', body):
        raise ValueError('生成函数含 fma：未用 --no-spirv-opt 构建，或仍有标量化乘加')
    if 'precise::' in body:
        raise ValueError('生成函数含 precise::（疑似改用了 NClamp/NMin/NMax），与 fast-math 基线不符')
    for folded in ('0.392156', '0.196078', '0.298507', '0.149253'):
        if folded in body:
            raise ValueError(f'发现节距倒数常量 {folded}…：除法被折叠，改用 b2 的 pitch 参数写法')

    pw = [m.end() for m in re.finditer(r'\bpowr\(', body)]
    if len(pw) != 2:
        raise ValueError(f'powr 应恰为 2 处（fresnel、gloss），实得 {len(pw)}')
    for st in pw:
        if not _base_is_unit_interval(body, _first_arg(body, st)):
            raise ValueError('powr 底数未经 sat 约束，powr→pow 改名不成立')
    body = re.sub(r'\bpowr\(', 'metal::pow(', body)
    body = re.sub(r'\bfast::(clamp|min|max)\(', r'metal::\1(', body)
    if 'fast::' in body or 'powr' in body:
        raise ValueError('改名后仍有 fast:: 或 powr')

    pre = re.compile(r'(?<![\w:])(float[234]|bool2|abs|fract|mix|smoothstep|select|dot)\b')
    return pre.sub(r'metal::\1', params), pre.sub(r'metal::\1', body)


def helper_header() -> str:
    """b2 去掉 noinline 后得到普通 static 函数；r2 改为强制内联，使 Metal 在各调用点看到与基线相同的内联 DAG。"""
    return 'static inline __attribute__((always_inline)) metal::float3'


# ---------------------------------------------------------------- 对 b2 patch.py 的两处缺陷修正
def city_reflection_env_ok(head: str, env: str) -> bool:
    """替代 K/RA/patch.py:136 的恒假条件（`env not in head`，env 本就取自 head）。

    真正要核对的是：city_reflection 的背景实参是在调用前一行从 environment 读出的临时值。
    """
    return re.search(rf'^    metal::float3 {re.escape(env)} = environment;$', head, re.M) is not None


def head_slice_or_fail(fn: str, n: str) -> int:
    """替代 K/RA/selftest.py:155–156 的切片：找不到尾段起点时直接失败，不再得到 [:0] 后恒 True。"""
    m = list(re.finditer(rf'^    float _e\d+ = sat\(metal::abs\(metal::dot\(eyeRay, {re.escape(n)}\)\)\);$', fn, re.M))
    if len(m) != 1:
        raise ValueError(f'尾段起点应唯一，实得 {len(m)}')
    return m[0].start()
