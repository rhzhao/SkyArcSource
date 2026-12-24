#!/usr/bin/env python3
"""msl219 · Duo 219 R02 · M1 手写 MSL 共用接口、提取回拼与合规检查。

纯标准库，导入无副作用，不依赖文件名或跨调用状态。只做文本静态分析，
不编译、不跑 GPU。接口说明见同目录 api.md。
"""
import bisect
import hashlib
import json
import time
import re
import sys
from collections import Counter
from pathlib import Path

LIBS = ("hardware", "daylight", "clear_dusk", "nocturnal", "night")
FROZEN = ("apple", "post")
# D/baseline/A1.sha256（清单哈希 03bae897…）。
A1_SHA = {
    "hardware": "20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9",
    "daylight": "390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d",
    "clear_dusk": "ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877",
    "nocturnal": "89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896",
    "night": "231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6",
    "apple": "37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd",
    "post": "799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9",
}
MARK = "// duo219 "


class Drift(Exception):
    """锚点漂移、错版、重复应用或解析失败。调用方应拒绝并回 A。"""


# ---------------------------------------------------------------- 词法与切分
_TRIVIA = re.compile(r'//(?:[^\n\\]|\\.)*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'', re.S)
_DIRECTIVE = re.compile(r'^[ \t]*#[^\n]*(?:\\\n[^\n]*)*', re.M)
_NONNL = re.compile(r'[^\n]')


def _blank(m):
    return _NONNL.sub(' ', m.group(0))


def strip_comments(src):
    """注释和字符串换成等长空格，保留换行。"""
    return _TRIVIA.sub(_blank, src)


def mask(src):
    """再把预处理行也抹掉。结果与原文等长，括号匹配只看真实代码。"""
    return _DIRECTIVE.sub(_blank, strip_comments(src))


def norm(text):
    return ' '.join(text.split())


def sha256(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def read(path):
    """按字节原样读入（不转换换行），供 transform 与哈希使用。"""
    with open(path, encoding='utf-8', newline='') as f:
        return f.read()


def _match_back(t, close):
    depth = 0
    for i in range(close, -1, -1):
        c = t[i]
        if c == ')':
            depth += 1
        elif c == '(':
            depth -= 1
            if depth == 0:
                return i
    raise Drift('括号不配对')


def _match_fwd(t, open_):
    depth = 0
    for i in range(open_, len(t)):
        c = t[i]
        if c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
            if depth == 0:
                return i
    raise Drift('括号不配对')


def _split_top(text, sep=',', angle=True):
    out, depth, last = [], 0, 0
    opens, closes = ('(<[{', ')>]}') if angle else ('([{', ')]}')
    for i, c in enumerate(text):
        if c in opens:
            depth += 1
        elif c in closes:
            depth -= 1
        elif c == sep and depth == 0:
            out.append(text[last:i])
            last = i + 1
    out.append(text[last:])
    return [s for s in out if s.strip()]


_ATTR = re.compile(r'\[\[.*?\]\]', re.S)
_NOTFN = re.compile(r'\s*(struct|union|enum|typedef|using)\b')
_BANNED = re.compile(r'\s*(template|namespace|extern|class|operator)\b')
_STAGE = re.compile(r'\b(vertex|fragment|kernel)\b')


class Item:
    """顶层条目。lead..end 连续覆盖原文，全部条目 text 相接即原文。"""
    kind = 'decl'

    def __init__(self, unit, lead, start, end):
        self.unit, self.lead, self.start, self.end = unit, lead, start, end

    @property
    def text(self):          # 不含前导空白和注释
        return self.unit.src[self.start:self.end]

    @property
    def full(self):          # 含前导空白、注释和预处理行
        return self.unit.src[self.lead:self.end]

    @property
    def code(self):
        return self.unit.m[self.start:self.end]


class Struct(Item):
    kind = 'struct'

    def __init__(self, unit, lead, start, end, name):
        super().__init__(unit, lead, start, end)
        self.name = name

    def members(self):
        c = self.code
        inner = c[c.index('{') + 1:c.rindex('}')]
        return [norm(x) for x in inner.split(';') if x.strip()]


class Fn(Item):
    kind = 'fn'

    def __init__(self, unit, lead, start, end, open_):
        super().__init__(unit, lead, start, end)
        m = unit.m
        self.open = open_                       # '{' 的位置
        self.pclose = len(m[:open_].rstrip()) - 1
        self.popen = _match_back(m, self.pclose)
        nm = re.search(r'([A-Za-z_]\w*)\s*$', m[start:self.popen])
        if not nm:
            raise Drift('函数名解析失败 @%d' % start)
        self.name = nm.group(1)
        self.name_at = start + nm.start(1)
        self.ret = norm(m[start:self.name_at])
        st = _STAGE.search(self.ret)
        self.stage = st.group(1) if st else None

    @property
    def body(self):
        return self.unit.src[self.open + 1:self.end - 1]

    @property
    def body_code(self):
        return self.unit.m[self.open + 1:self.end - 1]

    def params(self):
        return [norm(p) for p in _split_top(self.unit.m[self.popen + 1:self.pclose])]

    def signature(self):
        return '%s %s(%s)' % (self.ret, self.name, ', '.join(self.params()))


class Unit:
    def __init__(self, src):
        self.src = src
        self.m = m = mask(src)
        self.items = []
        depth, start, open_ = 0, 0, -1
        for t in re.finditer(r'[{};]', m):
            c, p = t.group(), t.start()
            if c == '{':
                if depth == 0:
                    open_ = p
                depth += 1
            elif c == '}':
                depth -= 1
                if depth < 0:
                    raise Drift('多余的 } @%d' % p)
                if depth == 0:
                    head = m[start:open_]
                    hs = head.rstrip()
                    if _BANNED.match(head):
                        raise Drift('不支持的顶层构造（template/namespace/extern/class），拒绝解析 @%d' % start)
                    if hs.endswith(')') and not _NOTFN.match(head) and '=' not in head[:_match_back(m, start + len(hs) - 1) - start]:
                        self._emit(Fn, start, p + 1, open_)
                        start = p + 1
            elif depth == 0:
                head = m[start:p + 1]
                sm = re.match(r'\s*struct\s+(\w+)\s*\{', head)
                if _BANNED.match(head):
                    raise Drift('不支持的顶层构造（template/namespace/extern/class），拒绝解析 @%d' % start)
                if sm:
                    self._emit(Struct, start, p + 1, sm.group(1))
                else:
                    b = head.find('{')
                    if b >= 0 and ('=' not in head[:b] or '(' in head[:b]):
                        raise Drift('顶层声明含未识别的花括号体，拒绝解析 @%d' % start)
                    self._emit(Item, start, p + 1)
                start = p + 1
        if depth != 0:
            raise Drift('花括号未闭合')
        if m[start:].strip():
            raise Drift('文件尾有未识别的代码')
        self.tail = src[start:]
        self.fns = {}
        for it in self.items:
            if it.kind == 'fn':
                if it.name in self.fns:
                    raise Drift('函数重名（不支持重载）：' + it.name)
                self.fns[it.name] = it
        self.structs = {}
        for it in self.items:
            if it.kind == 'struct':
                if it.name in self.structs:
                    raise Drift('结构体重名：' + it.name)
                self.structs[it.name] = it

    def decls(self):
        """全部非函数、非结构体的顶层声明（typedef、using、常量），归一化文本。"""
        return [norm(it.code) for it in self.items if it.kind == 'decl' and norm(it.code) != ';']

    def _emit(self, cls, lead, end, *extra):
        code = self.m[lead:end]
        start = lead + len(code) - len(code.lstrip())
        self.items.append(cls(self, lead, start, end, *extra))

    def join(self):
        return ''.join(it.full for it in self.items) + self.tail

    def fn(self, name):
        if name not in self.fns:
            raise Drift('找不到函数 ' + name)
        return self.fns[name]

    def entries(self):
        return {n: f for n, f in self.fns.items() if f.stage}

    def directives(self):
        return [norm(x) for x in _DIRECTIVE.findall(strip_comments(self.src))]


def parse(src):
    return Unit(src)


def roundtrip(src):
    """逐函数提取后原位回拼，必须逐字节等于原文。返回 (条目数, 函数数)。"""
    u = Unit(src)
    if u.join() != src:
        raise Drift('条目相接不等于原文')
    out, pos = [], 0
    for f in u.fns.values():
        out += [src[pos:f.start], f.text[:f.open - f.start + 1], f.body, '}']
        pos = f.end
    out.append(src[pos:])
    if ''.join(out) != src:
        raise Drift('提取回拼不等于原文')
    return len(u.items), len(u.fns)


# ---------------------------------------------------------------- 编辑器
class Editor:
    """提取、克隆、回拼。每个锚点必须恰好命中期望次数，否则 Drift。"""

    def __init__(self, src):
        self.src = src
        self._u = None

    @property
    def unit(self):
        if self._u is None:
            self._u = Unit(self.src)
        return self._u

    def _set(self, src):
        self.src, self._u = src, None

    def fn(self, name):
        return self.unit.fn(name)

    def extract(self, name):
        return self.fn(name).text

    def body(self, name):
        return self.fn(name).body

    def replace(self, name, text):
        f = self.fn(name)
        self._set(self.src[:f.start] + text + self.src[f.end:])

    def replace_body(self, name, body):
        f = self.fn(name)
        self._set(self.src[:f.open + 1] + body + self.src[f.end - 1:])

    def insert_before(self, name, text):
        f = self.fn(name)
        self._set(self.src[:f.start] + text + self.src[f.start:])

    def insert_after(self, name, text):
        f = self.fn(name)
        self._set(self.src[:f.end] + text + self.src[f.end:])

    def clone(self, name, new_name):
        """原文克隆为 new_name，紧跟原函数之后（在全部调用者之前、被调者之后）。"""
        if new_name in self.unit.fns:
            raise Drift('克隆名已存在：' + new_name)
        f = self.fn(name)
        k = f.name_at - f.start
        text = f.text[:k] + new_name + f.text[k + len(name):]
        self.insert_after(name, '\n\n' + text)

    def redirect(self, caller, old, new, expect=None):
        """把 caller 体内对 old 的调用改指 new，返回次数。expect 不符即拒绝。"""
        f = self.fn(caller)
        pat = re.compile(r'(?<![\w.:])%s(?=\s*\()' % re.escape(old))
        hits = [f.open + 1 + m.start() for m in pat.finditer(f.body_code)]
        if not hits or (expect is not None and len(hits) != expect):
            raise Drift('%s 内调用 %s 命中 %d 次，期望 %s' % (caller, old, len(hits), expect))
        s = self.src
        for p in reversed(hits):
            s = s[:p] + new + s[p + len(old):]
        self._set(s)
        return len(hits)

    def anchor(self, old, new, within=None, count=1):
        """精确文本替换。within 给函数名时只在该函数定义内找。"""
        lo, hi = 0, len(self.src)
        if within:
            f = self.fn(within)
            lo, hi = f.start, f.end
        seg = self.src[lo:hi]
        if seg.count(old) != count:
            raise Drift('锚点命中 %d 次，期望 %d：%r' % (seg.count(old), count, old[:60]))
        self._set(self.src[:lo] + seg.replace(old, new) + self.src[hi:])

    def mark(self, tag):
        """在 // language: 行后写一行标记，同时用作防重断言。"""
        if MARK in self.src:
            raise Drift('已带 duo219 标记，拒绝叠加')
        hits = re.findall(r'^// language: metal[^\n]*\n', self.src, re.M)
        if len(hits) != 1:
            raise Drift('language 行命中 %d 次' % len(hits))
        self._set(self.src.replace(hits[0], hits[0] + MARK + tag + '\n', 1))


def require_a1(src):
    """输入必须是五份 A1 原文之一，返回库名。错版、叠加、已改写都拒绝。"""
    h = sha256(src)
    for lib in LIBS:
        if A1_SHA[lib] == h:
            return lib
    raise Drift('输入不是冻结 A1 五库原文（sha256 %s…）' % h[:12])


PERIOD_FNS = ('no_direct_sun', 'at_night', 'period_has')
FROZEN_UNIFORMS = (('g.sun.w', '0.24f'), ('g.climate.x', '0.0f'), ('g.atmosphere.x', '0.0f'))
CHAIN = (('daylight', 'hardware'), ('nocturnal', 'hardware'), ('clear_dusk', 'daylight'), ('night', 'hardware'))
_WB = r'(?<![\w.:>])%s(?![\w.])'


def _set_bool_body(msl, name, body, expect=None):
    marker = '\nbool %s(\n' % name
    if msl.count(marker) != 1:
        raise Drift('%s 定义命中 %d 次' % (name, msl.count(marker)))
    i = msl.index(marker)
    start = msl.index(') {\n', i) + 4
    end = msl.index('\n}\n', start)
    old = msl[start:end]
    if '{' in old or '}' in old or 'return ' not in old or (expect is not None and old != expect):
        raise Drift('%s 的函数体不是可特化的原形' % name)
    return msl[:start] + body + msl[end:]


def specialize(src, lib):
    """见 _specialize。畸形定义引发的 ValueError 一律转成 Drift，不让它中断整组检查。"""
    try:
        return _specialize(src, lib)
    except ValueError as e:
        raise Drift('无法特化 %s：定义不是预期形状（%s）' % (lib, e))


def _specialize(src, lib):
    """镜像 src218/graphics/native_shaders.rs 的时段特化，供单母本补丁链使用。

    hardware 文本 → daylight 或 nocturnal；daylight 文本 → clear_dusk。
    night 由 WGSL 另行编译，不在链内。输入不是对应上游库时抛 Drift。
    """
    if lib == 'clear_dusk':
        for field, value in FROZEN_UNIFORMS:
            code = strip_comments(src)       # 只替换代码里的词边界匹配，注释不动
            hits = [h.start() for h in re.finditer(_WB % re.escape(field), code)]
            if len(hits) != code.count(field):
                raise Drift('%s 有 %d 处非词边界匹配，拒绝特化' % (field, code.count(field) - len(hits)))
            for h in reversed(hits):
                src = src[:h] + value + src[h + len(field):]
        return src
    if lib == 'night':
        # A1 实测：night 只比 hardware 少 at_night 的形参和函数体，其余全是 at_night(g) → at_night()
        marker = '\nbool at_night(\n'
        if src.count(marker) != 1:
            raise Drift('at_night 定义命中 %d 次' % src.count(marker))
        i = src.index(marker) + len(marker)
        j = src.index(') {\n', i)
        k = src.index('\n}\n', j)
        if src[i:j] != '    constant Globals& g\n' or '{' in src[j + 4:k] or '}' in src[j + 4:k]:
            raise Drift('at_night 不是可特化的原形')
        src = src[:i] + ') {\n    return true;' + src[k:]
        code = strip_comments(src)
        hits = [h.start() for h in re.finditer(r'(?<![\w.:>])at_night\(g\)', code)]
        if len(hits) != code.count('at_night(g)'):
            raise Drift('at_night(g) 有非词边界匹配，拒绝特化')
        for h in reversed(hits):
            src = src[:h] + 'at_night()' + src[h + len('at_night(g)'):]
        return src
    if lib not in ('daylight', 'nocturnal'):
        raise Drift('%s 不在单母本特化链内' % lib)
    night = lib == 'nocturnal'
    if not night:
        src = _set_bool_body(src, 'no_direct_sun', '    return false;', '    float _e3 = g.sun.w;\n    return _e3 <= 0.0;')
    for name in ('at_night', 'period_has'):
        src = _set_bool_body(src, name, '    return true;' if night and name == 'at_night' else '    return false;')
    return src


def _uniform_count(text, field):
    return len(re.findall(_WB % re.escape(field), strip_comments(text)))


def split_clone(ed, fn, caller, suffix='_duo219', expect=None):
    """纯接口对照：fn 原文克隆一份，caller 改调克隆。算法和数值路径不变。"""
    ed.clone(fn, fn + suffix)
    return ed.redirect(caller, fn, fn + suffix, expect)


def make_transform(tag, split, on, selfcheck=True, allow_ray_kernel=(), waive=(), clear_base=None):
    """生成符合 CONTRACT 的 transform(src, mode='on') -> str。

    split/on 是 callable(Editor, lib) -> None。off 返回原文对象本身；
    其余模式先验 A1 指纹，写标记，改写，再跑本工具合规检查，有 FAIL 即拒绝。
    """
    def transform(src: str, mode='on') -> str:
        if mode == 'off':
            return src
        if mode not in ('split', 'on'):
            raise Drift('未知模式 ' + repr(mode))
        lib = require_a1(src)
        ed = Editor(src)
        (split if mode == 'split' else on)(ed, lib)
        ed.mark('%s %s' % (tag, mode))
        out = ed.src
        if out.count(MARK) != 1:
            raise Drift('标记数量异常')
        if selfcheck:
            bad = [f for f in check(src, out, mode, lib, allow_ray_kernel, waive, (), clear_base) if f['level'] == 'FAIL']
            if bad:
                raise Drift('%s/%s/%s 合规检查未过：%s' % (tag, mode, lib, bad[0]['msg']))
        return out
    transform.tag = tag
    return transform


# ---------------------------------------------------------------- 函数体分析
BLK, EXPR, EXIT = 1, 2, 4
_FLAGS = {0: '直通', BLK: '条件块', EXPR: '短路/三目', EXIT: '早退后'}
_CF = ('if', 'for', 'while', 'switch')
_OPS = re.compile(
    r'\b(dfdx|dfdy|fwidth|quad_\w+|simd_\w+)\s*\('       # A1 不含任何 quad_/simd_ 调用，整族都按跨泳道原语处理
    r'|(\w+)\s*\.\s*(sample_compare|sample|read|gather_compare|gather|calculate_clamped_lod|calculate_unclamped_lod)\s*\('
    r'|(\w+)\s*\.\s*(intersect|reset|next)\s*\('
    r'|\b(discard_fragment)\s*\(')
def _balanced(t, i, a, b):
    depth = 0
    for k in range(i, len(t)):
        if t[k] == a:
            depth += 1
        elif t[k] == b:
            depth -= 1
            if depth == 0:
                return k
    return -1


_KW_BEFORE_LAMBDA = {'return', 'else', 'and', 'or', 'not', 'xor', 'bitand', 'bitor', 'compl', 'not_eq', 'and_eq', 'or_eq', 'case', 'do',
                     'throw', 'co_return', 'co_yield', 'co_await', 'new', 'delete', 'sizeof', 'typedef', 'goto'}


def _has_lambda(t):
    """平衡扫描：[捕获] 可选 (形参) 可选 mutable/constexpr/noexcept/const 可选 -> 类型，后面紧跟 {。"""
    for m0 in re.finditer(r'\[', t):
        i = m0.start()
        before = t[:i].rstrip()[-1:]
        word = re.search(r'([A-Za-z_]\w*)\s*$', t[:i])
        if t[i:i + 2] == '[[' or t[i - 1:i] == '[' or before in '])':
            continue
        if word and word.group(1) not in _KW_BEFORE_LAMBDA:      # 标识符后面的 [ 是下标；关键字后面的不是
            continue
        k = _balanced(t, i, '[', ']')
        if k < 0:
            continue
        rest = t[k + 1:]
        j = len(rest) - len(rest.lstrip())
        if rest[j:j + 1] == '(':
            e = _balanced(rest, j, '(', ')')
            if e < 0:
                continue
            j = e + 1
        while True:
            sp = re.match(r'\s*(mutable|constexpr|noexcept|const)\b', rest[j:])
            if not sp:
                break
            j += sp.end()
            tail = rest[j:]
            if tail.lstrip()[:1] == '(':
                e = _balanced(rest, j + len(tail) - len(tail.lstrip()), '(', ')')
                j = e + 1 if e >= 0 else j
        arrow = re.match(r'\s*->[^{;]*', rest[j:])
        if arrow:
            j += arrow.end()
        if rest[j:].lstrip()[:1] == '{':
            return True
    return False


_EXITS = re.compile(r'\b(return|discard_fragment)\b')
_LEVEL = re.compile(r'(metal\s*::\s*)?level\s*\(')
_GRAD = re.compile(r'(metal\s*::\s*)?gradient\w*\s*\(')


def _lod(args):
    """显式 LOD 只认采样器和坐标之后、作为独立实参出现的 level(…) 或 gradient*(…)。"""
    for a in _split_top(args, angle=False)[2:]:
        a = a.strip()
        if _LEVEL.match(a):
            return 'level'
        if _GRAD.match(a):
            return 'gradient'
    return 'implicit'


def flag_text(fl):
    return '+'.join(v for k, v in _FLAGS.items() if k and fl & k) or '直通'


class Body:
    """一个函数体里的导数、采样、求交、discard 位置及其控制流环境。"""

    def __init__(self, fn, names_re):
        self.fn = fn
        self.t = t = fn.body_code
        pos, dep, stack = [], [], []
        for m in re.finditer(r'[{}]', t):
            p = m.start()
            if m.group() == '{':
                stack.append(self._cond(p))
            elif stack:
                stack.pop()
            pos.append(p)
            dep.append(sum(stack))
        self._pos, self._dep = pos, dep
        # 早退点：任何 discard_fragment（之后仍继续执行），或位于条件内的 return。
        # 直通位置的 return 之后是不可达代码，不算。
        self._exit = len(t) + 1
        for e in _EXITS.finditer(t):
            if e.group(1) == 'discard_fragment':
                # 同一语句内求值顺序不定：从 discard 所在语句的起点起就算早退后
                self._exit = max(t.rfind(';', 0, e.start()), t.rfind('{', 0, e.start()), t.rfind('}', 0, e.start())) + 1
                break
            if self._local(e.start()):
                self._exit = t.find(';', e.start()) + 1 or len(t)
                break
        if _has_lambda(t):
            raise Drift('%s 内出现 lambda，拒绝解析' % fn.name)
        self.ops, self.calls = [], []
        for m in _OPS.finditer(t):
            if m.group(1):
                key = ('deriv', m.group(1))
            elif m.group(3):
                close = _match_fwd(t, m.end() - 1)
                lod = _lod(t[m.end():close])
                if m.group(3) in ('read', 'gather', 'gather_compare'):
                    lod = 'explicit'
                elif m.group(3).startswith('calculate_'):
                    lod = 'implicit'
                kind = '%s.%s~%s' % (m.group(2), m.group(3), lod)
                key = ('deriv' if lod == 'implicit' else 'tex', kind)
            elif m.group(5):
                key = ('ray', '%s.%s' % (m.group(4), m.group(5)))
            else:
                key = ('discard', 'discard_fragment')
            self.ops.append((key[0], key[1], self.flags(m.start()), m.start()))
        if names_re:
            for m in names_re.finditer(t):
                if m.group(1) != fn.name:
                    self.calls.append((m.group(1), self.flags(m.start()), m.start()))

    def _cond(self, p):
        w = self.t[:p].rstrip()
        if w.endswith(')'):
            o = _match_back(w, len(w) - 1)
            k = re.search(r'(\w+)\s*$', w[max(0, o - 40):o])
            return bool(k and k.group(1) in _CF)
        tail = w[-80:]
        return bool(re.search(r'\b(else|do)$', tail) or re.search(r'\b(case\b[^;{}]*|default\s*):$', tail))

    def _local(self, p):
        i = bisect.bisect_right(self._pos, p) - 1
        fl = BLK if i >= 0 and self._dep[i] > 0 else 0
        t = self.t
        s = max(t.rfind(';', 0, p), t.rfind('{', 0, p), t.rfind('}', 0, p)) + 1
        seg = t[s:p]
        if re.match(r'\s*(if|else|for|while|do)\b', seg):
            fl |= BLK
        if re.search(r'\?|&&|\|\||\b(?:and|or)\b', seg):        # 含 C++ 替代记号
            fl |= EXPR
        return fl

    def flags(self, p):
        fl = self._local(p)
        if p >= self._exit:
            fl |= EXIT
        return fl

    def discards(self):
        return any(o[0] == 'discard' for o in self.ops)

    def callee_exit(self, may_discard):
        """被调函数可能 discard 时，调用语句之后的位置一律算早退后。"""
        t = self.t      # 同一语句内求值顺序不定，控制头里也没有分号，所以从调用所在语句的起点算起
        cuts = [max(t.rfind(';', 0, pos), t.rfind('{', 0, pos), t.rfind('}', 0, pos)) + 1 for name, _, pos in self.calls if name in may_discard]
        if cuts and min(cuts) < self._exit:
            self._exit = min(cuts)
            self.ops = [(c, k, self.flags(pos), pos) for c, k, _, pos in self.ops]
            self.calls = [(n, self.flags(pos), pos) for n, _, pos in self.calls]

    def has_ray(self):
        return any(o[0] == 'ray' for o in self.ops)


class Analysis:
    def __init__(self, src):
        self.unit = u = Unit(src)
        names = sorted(u.fns, key=len, reverse=True)
        rx = re.compile(r'(?<![\w.:])(%s)\s*\(' % '|'.join(map(re.escape, names))) if names else None
        self.bodies = {n: Body(f, rx) for n, f in u.fns.items()}
        self._memo = {}
        md = {n for n, b in self.bodies.items() if b.discards()}
        grew = True
        while grew:                      # 自底向上：本函数或任一可达被调函数含 discard_fragment
            more = {n for n, b in self.bodies.items() if n not in md and any(c[0] in md for c in b.calls)}
            grew = bool(more)
            md |= more
        self.may_discard = md
        for b in self.bodies.values():
            b.callee_exit(md)

    def profile(self, name, _stack=()):
        """从 name 出发的静态路径计数：{(类别, 种类, 标志): 次数}。标志沿调用链取或。"""
        if name in self._memo:
            return self._memo[name]
        if name in _stack:
            raise Drift('调用图有环：' + name)
        b = self.bodies[name]
        out = Counter()
        for cat, kind, fl, _ in b.ops:
            out[(cat, kind, fl)] += 1
        for callee, cfl, _ in b.calls:
            for (cat, kind, fl), n in self.profile(callee, _stack + (name,)).items():
                out[(cat, kind, fl | cfl)] += n
        self._memo[name] = out
        return out

    def ray_kernels(self):
        return {n for n, b in self.bodies.items() if b.has_ray()}

    def bindings(self):
        """全部带 [[…]] 的声明，按出现顺序：(所属, 归一化声明)。"""
        out = []
        for it in self.unit.items:
            if it.kind == 'struct':
                out += [('struct ' + it.name, d) for d in it.members() if '[[' in d]
            elif it.kind == 'fn':
                out += [('fn ' + it.name, d) for d in it.params() if '[[' in d]
                if '[[' in it.ret:
                    out.append(('fn ' + it.name, it.ret))
            elif '[[' in it.code:
                out.append(('global', norm(it.code)))
        return out


# ---------------------------------------------------------------- 合规检查
_C03 = (  # 镜像 src218 pipeline.rs:279-291 与 C03 api.md §3，原文和去注释正文都须满足
    ('tracer.intersect(', 5), ('opaque.intersect(', 1), ('intersection_query<triangle_data>', 1),
    ('accept_any_intersection(true)', 2), ('commit_triangle_intersection(', 0),
    ('flight_hit(', 0), ('relief_hit(', 0))
_C03_HAS = ('forced_opacity::non_opaque', 'distance == closest && candidate < index',
            'primitive_acceleration_structure nativeScene',
            'primitive_acceleration_structure nativeRelief', 'primitive_acceleration_structure nativeVehicle')
_EQDIST = (  # 共面复查与等距规则。豁免求交核文本时仍强制，且不可豁免
    (r'r\.min_distance = metal::max\(\w+, hit\.distance - 0\.002f\);', '复查下界 hit.distance - 0.002f'),
    (r'r\.max_distance = metal::min\(r\.max_distance, hit\.distance \+ 0\.002f\);', '复查上界 hit.distance + 0.002f'),
    (r'if \(distance < closest \|\| \(distance == closest && candidate < index\)\)', '等距取低 ID 的比较'),
    (r'while \(query\.next\(\)\)', '候选遍历 while (query.next())'),
    (r'params\.force_opacity\(forced_opacity::non_opaque\);', '强制非不透明'),
)
_EQSEQ = (  # reflectedHit 复查骨架，去注释归一化后须按此顺序各出现一次
    r'auto hit = opaque\.intersect\(r, nativeScene\);',
    r'if \(hit\.type == intersection_type::none\) return metal::float2\(\w+, -1\.0f\);',
    r'r\.min_distance = metal::max\(\w+, hit\.distance - 0\.002f\);',
    r'r\.max_distance = metal::min\(r\.max_distance, hit\.distance \+ 0\.002f\);',
    r'params\.force_opacity\(forced_opacity::non_opaque\);',
    r'query\.reset\(r, nativeScene, params\);',
    r'float closest = hit\.distance;',
    r'uint index = hit\.primitive_id;',
    r'while \(query\.next\(\)\) \{',
    r'float distance = query\.get_candidate_triangle_distance\(\);',
    r'uint candidate = query\.get_candidate_primitive_id\(\);',
    r'if \(distance < closest \|\| \(distance == closest && candidate < index\)\) \{ closest = distance; index = candidate; \}',
    r'return metal::float2\(closest, float\(index\)\);',
)


_PROTECTED_TYPES = ('ray', 'intersection_params', 'intersection_query', 'intersector', 'primitive_acceleration_structure')


def restore_kernel(code):
    """把探针的旁路写入从豁免求交核里剥掉，返回 (复原文本, 探针对象名)。

    只认作用域明确的写法：探针对象必须是签名里新增的 thread T& 形参（T 不是光线或求交类型），
    被剥掉的必须是位于语句边界的整条语句，形如 obj.成员 (|=、=、+=) 纯右值;，可带一个只读比较的单句 if。
    右值只许无符号字面量、该对象自己的成员、<< | + 运算，以及 metal::min/max(字面量, obj.成员 + 字面量) 这一种调用。
    """
    names = []

    def param(mm):
        if any(k in mm.group(1) for k in _PROTECTED_TYPES):
            return mm.group(0)
        names.append(mm.group(2))
        return ''
    head, brace, body = code.partition(' ) { ')
    head = re.sub(r'thread ([\w:]+)& (\w+), ', param, head)
    head = re.sub(r', thread ([\w:]+)& (\w+)(?= *$)', param, head)
    for e in names:
        oper = r'(?:\d+u|%s\.\w+)' % e
        rhs = r'(?:metal::(?:min|max)\(\d+u, %s\.\w+ \+ \d+u\)|%s(?: (?:<<|\||\+) %s)*)' % (e, oper, oper)
        rd = r'(?:index|closest|hit\.primitive_id|hit\.distance|\d+u)'
        stmt = r'(?<=[;{}] )(?:if \(%s (?:==|!=) %s\) )?%s\.\w+ (?:\|=|\+=|=) %s; ' % (rd, rd, e, rhs)
        body = re.sub(stmt, '', '; ' + body)[2:]
    return head + brace + body, names


_EQ_NOWRITE = r'(?!(?:r|params|query|hit|closest|index|distance|candidate)\b)[A-Za-z_]\w*\.\w+'
_EQ_COND = r'(?:[^;{}=!<>?]|[=!<>]=|[<>])*'
_EQ_OK = (   # 复查区段里骨架之外允许出现的语句：占位、两条固定声明、对其他对象成员的旁路写入（可带无赋值的 if）
    r'§',
    r'intersection_params params',
    r'params\.assume_geometry_type\(geometry_type::triangle\)',
    r'intersection_query<triangle_data> query',
    r'(?:if \(' + _EQ_COND + r'\) )?' + _EQ_NOWRITE + r' (?:\|=|\+=|=) [^;{}=?]*',
)


def _statements(code):
    return {norm(x) for x in re.split(r'[;{}]', code) if x.strip()}


BLIND = (
    '未编译：不调用 metal 编译器，语法、类型、内联与优化结果均未验，由主线程编译实测。',
    '浮点：只比结构，不比算式。运算重排、常量折叠、fast-math 与精度限定变化查不出，须逐像素对照。',
    '导数：按语法位置判定条件块、短路、三目和早退。select/step 掩码、循环携带值、宏内代码造成的非一致控制流查不出；helper 像素在 discard 后的导数有效性无法证明。',
    '求交：只数静态调用路径。逐像素发射集合（如 mask > 0.025）、命中图元和距离需 M5 命中与像素定位。互斥分支的克隆会抬高静态路径数。',
    '绑定：只核 MSL 侧属性、结构体和全局声明文本。Rust 侧管线描述、缓冲实际长度、资源同代与快照一致性不在范围内。',
    '时段：只核三个谓词函数、三项冻结 uniform 的引用数和特化链等式。运行时实际选了哪个库要看 route 记录的 library 与 lib_sha。',
    '寄存器、溢出、占用率：无工具，缺测。',
    '宏与预处理：#define 只作文本比较，不展开。template、namespace、extern、class、重载、lambda 一律拒绝解析。无花括号的 for(;;) 单语句体、goto 不支持。',
)


def _only_adds(old, new, allowed, text=lambda x: x):
    """old 是 new 的保序子序列，且多出来的每一项都带已登记的绑定属性。"""
    if not allowed:
        return False
    i = 0
    for item in new:
        if i < len(old) and item == old[i]:
            i += 1
        elif not any('[[%s]]' % a in text(item) for a in allowed):
            return False
    return i == len(old)


def _delta(a, b):
    keys = sorted(set(a) | set(b))
    return [(k, a.get(k, 0), b.get(k, 0)) for k in keys if a.get(k, 0) != b.get(k, 0)]


def check(base, cand, mode='on', lib='?', allow_ray_kernel=(), waive=(), allow_bind=(), clear_base=None):
    """比较候选与同名 A 原文，返回发现列表。level 为 FAIL/WARN/INFO。

    waive 是显式豁免，元素为 '类别' 或 '类别:位置'，只对标了可豁免的 FAIL 生效，
    降为 WARN 并在文字里注明。绑定、入口签名、全局声明、时段谓词、同距规则不可豁免。
    allow_bind 登记允许新增的绑定属性（如 'buffer(8)'），只放行“原有声明原样保序、
    仅追加已登记属性”的情况，供 07/M2 的可选绑定在研发副本里使用。
    """
    out = []

    def add(level, cat, where, msg, waivable=False):
        if level == 'FAIL' and waivable and (cat in waive or '%s:%s' % (cat, where) in waive):
            level, msg = 'WARN', '【已豁免】' + msg
        out.append({'level': level, 'cat': cat, 'lib': lib, 'where': where, 'msg': msg})

    if mode == 'off':
        if cand != base:
            add('FAIL', '原文', lib, 'off 模式必须逐字节等于 A 原文')
        return out
    try:
        A, B = Analysis(base), Analysis(cand)
    except Drift as e:
        add('FAIL', '解析', lib, str(e))
        return out
    ua, ub = A.unit, B.unit
    # --- 签名
    ea, eb = ua.entries(), ub.entries()
    for n in sorted(set(ea) | set(eb)):
        if n not in eb:
            add('FAIL', '签名', n, '入口被删除')
        elif n not in ea:
            add('FAIL', '签名', n, '新增入口')
        elif ea[n].signature() != eb[n].signature():
            if ea[n].ret == eb[n].ret and _only_adds(ea[n].params(), eb[n].params(), allow_bind):
                add('WARN', '签名', n, '【已登记】入口只追加了已登记绑定的形参')
            else:
                add('FAIL', '签名', n, '入口签名变化')
    changed, added, removed = [], [], []
    for n in sorted(set(ua.fns) | set(ub.fns)):
        if n not in ub.fns:
            removed.append(n)
        elif n not in ua.fns:
            added.append(n)
        else:
            if n not in ea and ua.fns[n].signature() != ub.fns[n].signature():
                add('WARN', '签名', n, '非入口函数签名变化，核对全部调用点和时段库是否同步')
            if norm(ua.fns[n].code) != norm(ub.fns[n].code):
                changed.append(n)
    for n in removed:
        add('WARN', '签名', n, '函数被删除')
    if mode == 'split' and removed:
        add('FAIL', '签名', ','.join(removed), 'split 不应删除函数')
    add('INFO', '形状', lib, json.dumps({'changed': changed, 'added': added, 'removed': removed}, ensure_ascii=False))
    # --- 绑定、结构体、全局声明
    if A.bindings() != B.bindings():
        da = Counter(A.bindings())
        db = Counter(B.bindings())
        if _only_adds(A.bindings(), B.bindings(), allow_bind, lambda x: x[1]):
            add('WARN', '绑定', lib, '【已登记】原有绑定原样保序，新增 %d 条 %s' % (sum((db - da).values()), sorted({x[1] for x in db - da})[:4]))
        else:
            diff = list((da - db).items())[:3] + list((db - da).items())[:3]
            add('FAIL', '绑定', lib, '带 [[…]] 的声明有增删改或换序：%s' % (diff or '仅顺序变化'))
    for n, s in ua.structs.items():
        if n not in ub.structs:
            add('FAIL', '绑定', 'struct ' + n, '结构体被删除')
        elif norm(s.code) != norm(ub.structs[n].code):
            add('FAIL', '绑定', 'struct ' + n, '结构体布局文本变化')
    for n in sorted(set(ub.structs) - set(ua.structs)):
        add('INFO', '绑定', 'struct ' + n, '新增结构体（不含绑定属性才可接受）')
    dca, dcb = Counter(ua.decls()), Counter(ub.decls())
    for d in (dca - dcb):
        add('FAIL', '全局', d[:60], 'A 的顶层声明被改或删除（typedef 决定缓冲步长，常量决定时段语义）')
    for d in (dcb - dca):
        add('WARN', '全局', d[:60], '新增顶层声明，作者须说明用途')
    if ua.directives() != ub.directives():
        add('FAIL', '绑定', lib, '预处理行（include/define）变化')
    la = re.findall(r'^// language:[^\n]*', base, re.M)
    if la != re.findall(r'^// language:[^\n]*', cand, re.M):
        add('FAIL', '绑定', lib, 'language 行变化')
    marks = cand.count(MARK)
    if marks != 1:
        add('FAIL' if marks > 1 else 'INFO', '标记', lib, 'duo219 标记 %d 处（作者自带防重断言时可为 0，多于 1 处视为叠加）' % marks)
    # --- 时段谓词与冻结 uniform
    for n in PERIOD_FNS:
        if n not in ua.fns:
            continue
        if n not in ub.fns:
            add('FAIL', '时段', n, '时段谓词被删除')
        elif norm(ua.fns[n].code) != norm(ub.fns[n].code):
            add('FAIL', '时段', n, '时段谓词必须与本库 A 原文一致')
    for field, value in FROZEN_UNIFORMS:
        x, y = _uniform_count(base, field), _uniform_count(cand, field)
        if lib == 'clear_dusk' and y > 0:
            add('FAIL', '时段', field, 'clear_dusk 出现 %d 处动态读取，A 为 %d（应折为 %s）' % (y, x, value), True)
        elif lib != 'clear_dusk' and y < x:
            add('FAIL', '时段', field, '引用 %d → %d，疑似混入 clear_dusk 特化片段或删掉了读取' % (x, y), True)
    if lib != 'clear_dusk':
        x, y = len(re.findall(r'(?<![\w.])0\.24f', mask(base))), len(re.findall(r'(?<![\w.])0\.24f', mask(cand)))
        if y > x:
            add('WARN', '时段', '0.24f', '%s 的 0.24f 字面量 %d → %d，克隆会抬高，手写新增须说明不是折叠后的 g.sun.w' % (lib, x, y))
    if lib != 'clear_dusk' and clear_base is not None:
        # 计数可以被冗余读取补平，所以再按语句查：候选里新出现、本库 A 没有、却只在 clear_dusk A 原文里有的语句
        mine = _statements(mask(base))
        leak = (_statements(mask(cand)) - mine) & (_statements(mask(clear_base)) - mine)
        for st in sorted(leak)[:6]:
            add('FAIL', '时段', st[:60], '这条语句只存在于 clear_dusk 的 A 原文，疑似把晴黄昏特化片段混入 %s' % lib, True)
    elif lib != 'clear_dusk':
        add('INFO', '时段', lib, '未提供 clear_dusk A 原文，语句级泄漏检查未做')
    # --- 求交核
    ka, kb = A.ray_kernels(), B.ray_kernels()
    for n in sorted(ka | kb):
        if n in allow_ray_kernel:
            add('WARN', '求交', n, '求交核改动经显式豁免，须附命中对照；同距规则仍强制')
            if n in ua.fns and n in ub.fns:
                restored, probes = restore_kernel(norm(ub.fns[n].code))
                if restored != norm(ua.fns[n].code):
                    add('FAIL', '同距', n, '豁免核剥掉探针旁路写入后，与 A 原文不逐字相同（探针对象 %s）。只许在语句边界追加对新增 thread 形参成员的纯写入' % (probes or '无'))
                else:
                    add('INFO', '同距', n, '豁免核复原后与 A 原文逐字相同，探针对象 %s' % probes)
            else:
                add('FAIL', '同距', n, '被豁免的求交核在 A 或候选中不存在')
        elif n not in kb:
            add('FAIL', '求交', n, '求交核被删除或不再求交')
        elif n not in ka:
            add('FAIL', '求交', n, '新增直接求交的函数（共用命中代码归 M3）')
        elif norm(ua.fns[n].code) != norm(ub.fns[n].code):
            add('FAIL', '求交', n, '求交核函数文本变化（区间、偏置、±0.002 复查、等距 ID 排序须原样）')
    opq = [n for n, f in ub.fns.items() if 'opaque.intersect(' in f.code]
    if len(opq) != 1:
        add('FAIL', '同距', lib, '含 opaque.intersect( 的函数有 %d 个，应恰好 1 个' % len(opq))
    else:
        code = norm(ub.fns[opq[0]].code)
        for rx, what in _EQDIST:
            if len(re.findall(rx, code)) != 1:
                add('FAIL', '同距', opq[0], '缺少或重复：' + what)
        if re.search(r'candidate\s*>=?\s*index|index\s*<=?\s*candidate', code):
            add('FAIL', '同距', opq[0], '出现反向的 ID 比较')
        at, spans = 0, []
        for rx in _EQSEQ:                 # 有序骨架：赋值、reset、遍历、返回缺一不可
            hit = re.search(rx, code[at:])
            if not hit or len(re.findall(rx, code)) != 1:
                add('FAIL', '同距', opq[0], '复查骨架缺失、重复或乱序：' + rx.replace('\\', '')[:70])
                break
            spans.append(at + hit.start())
            at += hit.end()
        else:
            if len(re.findall(r'\breturn\b', code[spans[0]:spans[8]])) != 1:
                add('FAIL', '同距', opq[0], '首次求交与候选遍历之间出现额外 return，复查可被跳过')
            if len(re.findall(r'\breturn\b', code)) != 2:
                add('FAIL', '同距', opq[0], '函数内 return 不是恰好 2 处（未命中、最终结果）')
            for var in ('closest', 'index'):
                if len(re.findall(r'(?<![\w.])%s\s*[-+*/|&^]?=(?!=)' % var, code)) != 2:
                    add('FAIL', '同距', opq[0], '%s 的赋值不是恰好 2 处（初值、更新）' % var)
    bare = strip_comments(cand)
    for needle, want in _C03:
        raw, code = cand.count(needle), bare.count(needle)
        if raw != want:
            add('FAIL', '求交', lib, 'pipeline 规则：%s 原文出现 %d 次，应为 %d' % (needle, raw, want))
        if code != want:
            add('FAIL', '求交', lib, 'pipeline 规则：%s 去注释后 %d 次，应为 %d' % (needle, code, want))
    for needle in _C03_HAS:
        if needle not in bare:
            add('FAIL', '求交', lib, 'pipeline 规则：正文缺少 ' + needle)
    # --- 逐入口的导数、求交、采样、discard 静态路径
    names = {'deriv': '导数', 'ray': '求交', 'tex': '采样', 'discard': '丢弃'}
    for n in sorted(set(ea) & set(eb)):
        pa, pb = A.profile(n), B.profile(n)
        if pa == pb:
            continue
        for cat, kind in sorted({k[:2] for k in set(pa) | set(pb)}):
            da = {fl: c for (c0, k0, fl), c in pa.items() if (c0, k0) == (cat, kind)}
            db = {fl: c for (c0, k0, fl), c in pb.items() if (c0, k0) == (cat, kind)}
            if da == db:
                continue
            ta, tb = sum(da.values()), sum(db.values())
            ca, cb = ta - da.get(0, 0), tb - db.get(0, 0)      # 非直通：条件块、短路三目、早退后
            show = lambda d: '{%s}' % ', '.join('%s×%d' % (flag_text(fl), c) for fl, c in sorted(d.items()))
            msg = '%s 静态路径 %d → %d，非直通 %d → %d，分布 %s → %s' % (kind, ta, tb, ca, cb, show(da), show(db))
            if cat == 'deriv':
                # 独立判定，不受路径增减分支遮蔽；split 与 on 同一口径
                if cb > ca or db.get(0, 0) < da.get(0, 0):
                    add('FAIL', '导数', n, msg + '。导数不得新增到条件、短路或早退之后，也不得减少直通求值；'
                        '互斥克隆须在分派前求导按值下传，或由作者显式申请豁免', True)
                else:
                    add('WARN', '导数', n, msg)
            elif mode == 'split' and tb < ta:
                add('FAIL', names[cat], n, msg + '。split 不应减少路径', True)
            elif mode == 'split' and tb > ta:
                add('WARN', names[cat], n, msg + '。split 路径增多，通常是互斥分支被克隆，作者须写明互斥条件')
            else:
                add('WARN', names[cat], n, msg)
    return out


def check_texts(bases, cands, mode='on', allow_ray_kernel=(), waive=(), allow_missing=(), allow_bind=(), package=False, night_a1=False):
    """内存版整组检查，也是进包口径的唯一判定处。bases/cands 为 {库名: 文本}。

    package=True：不接受任何放行，不接受 off，五库齐全，所有 FAIL 不可豁免。
    night_a1=True：night 走原文回退，候选的 night 必须逐字节等于 A1 原文，不参与链和形状比较。
    """
    out, shapes = [], {}
    if package:
        loose = {k: v for k, v in (('allow_ray_kernel', allow_ray_kernel), ('waive', waive), ('allow_missing', allow_missing), ('allow_bind', allow_bind)) if v}
        if loose or mode == 'off':
            out.append({'level': 'FAIL', 'cat': '进包', 'lib': '*', 'where': '*', 'msg': '进包口径不接受放行选项 %s，也不接受 off 模式' % (loose or '')})
        allow_ray_kernel = waive = allow_missing = allow_bind = ()

    def add(level, cat, lib, msg, waivable=False):
        if level == 'FAIL' and waivable and (cat in waive or '%s:%s' % (cat, lib) in waive):
            level, msg = 'WARN', '【已豁免】' + msg
        out.append({'level': level, 'cat': cat, 'lib': lib, 'where': lib, 'msg': msg})

    if not any(l in cands for l in LIBS):
        add('FAIL', '原文', '*', '候选里没有任何库')
    for lib in LIBS:
        base, cand = bases.get(lib), cands.get(lib)
        if base is None or sha256(base) != A1_SHA[lib]:
            add('FAIL', '原文', lib, 'A1 原文缺失或指纹与 A1.sha256 不符')
            continue
        if cand is None:
            if lib in allow_missing:
                add('WARN', '原文', lib, '【已豁免】候选缺此库，该库运行时回 A，结论不覆盖它')
            else:
                add('FAIL', '原文', lib, '候选缺此库。确需单时段特化时用 --allow-missing 显式登记')
            continue
        if not cand.strip():
            add('FAIL', '原文', lib, '候选为空')
            continue
        res = check(base, cand, mode, lib, allow_ray_kernel, waive, allow_bind, bases.get('clear_dusk'))
        out += res
        for f in res:
            if f['cat'] == '形状':
                shapes[lib] = f['msg']
    if night_a1:
        if cands.get('night') != bases.get('night'):
            add('FAIL', '链', 'night', 'night 原文回退要求候选 night 逐字节等于 A1 原文')
        else:
            add('INFO', '链', 'night', 'night 保持 A1 原文（原文回退）。夜间城镇回退 PSO 用 A，结论不覆盖 night')
        shapes.pop('night', None)
    if len(set(shapes.values())) > 1:
        add('FAIL', '形状', '*', '各库改动的函数集合不一致：' + json.dumps(shapes, ensure_ascii=False), True)
    if mode != 'off':
        for lib, up in CHAIN:        # 单母本链：候选各库之间仍须满足 A 的特化等式
            if lib == 'night' and night_a1:
                continue
            if lib in cands and up in cands:
                try:
                    same = specialize(cands[up], lib) == cands[lib]
                    why = '特化(%s) 不等于 %s' % (up, lib)
                except Drift as e:
                    same, why = False, str(e)
                if same:
                    add('INFO', '链', lib, '等于 特化(%s)，逐字节' % up)
                else:
                    add('FAIL', '链', lib, why + '。五库不再是同一份母本的时段特化', True)
    for lib in FROZEN:
        if lib in cands and sha256(cands[lib]) != A1_SHA[lib]:
            add('FAIL', '原文', lib, 'apple/post 不得改动')
    return out


def load_frozen(path):
    """读冻结指纹。返回 ({库: sha}, 来源)。来源 kind 为 apply（apply219 --package 的产出报告）或 readback（其余）。"""
    raw = Path(path).read_bytes()
    text = raw.decode('utf-8')
    src = {'kind': 'readback', 'sha256': hashlib.sha256(raw).hexdigest(), 'tool': None}
    try:
        j = json.loads(text)
        if isinstance(j, dict):
            src['tool'] = j.get('tool')
            if str(j.get('tool', '')).startswith('apply219 ') and j.get('package') is True and j.get('written') is True:
                src['kind'] = 'apply'
            j = j.get('cand_sha256') or j.get('out_sha256') or j
        return {k: v for k, v in j.items() if k in LIBS and isinstance(v, str)}, src
    except ValueError:
        out = {}
        for line in text.splitlines():
            parts = line.split()
            if len(parts) == 2 and Path(parts[1]).stem in LIBS:
                out[Path(parts[1]).stem] = parts[0]
        return out, src


def check_frozen(cands, frozen):
    out = []
    for lib in LIBS:
        want, have = frozen.get(lib), sha256(cands[lib]) if lib in cands else None
        if want is None or have != want:
            out.append({'level': 'FAIL', 'cat': '冻结', 'lib': lib, 'where': lib,
                        'msg': '进包库指纹 %s 与冻结值 %s 不符' % ((have or '缺库')[:12], (want or '未登记')[:12])})
    return out


def check_set(a1_dir, cand_dir, mode='on', allow_ray_kernel=(), waive=(), allow_missing=(), allow_bind=(), frozen=None, shas=None, package=False, night_a1=False):
    """五库整组检查：逐库合规、时段链、改动形状、apple/post 未动、目录无杂项。"""
    a1_dir, cand_dir = Path(a1_dir), Path(cand_dir)
    bases, cands, pre = {}, {}, []
    if not cand_dir.is_dir():
        return [{'level': 'FAIL', 'cat': '原文', 'lib': '*', 'where': '*', 'msg': '候选目录不存在'}]
    for lib in LIBS + FROZEN:
        bp, cp = a1_dir / (lib + '.metal'), cand_dir / (lib + '.metal')
        if bp.is_file():
            bases[lib] = read(bp)
        if cp.is_file():
            try:
                cands[lib] = read(cp)
            except UnicodeDecodeError:
                cands[lib] = ''
                pre.append({'level': 'FAIL', 'cat': '原文', 'lib': lib, 'where': lib, 'msg': '候选不是 UTF-8'})
    for extra in sorted(x.name for x in cand_dir.glob('*.metal') if x.stem not in LIBS + FROZEN):
        pre.append({'level': 'FAIL', 'cat': '原文', 'lib': extra, 'where': extra, 'msg': '目录里有不认识的 .metal'})
    for lib in FROZEN:          # A1 基准目录里的 apple、post 也必须是冻结原文
        if lib not in bases or sha256(bases[lib]) != A1_SHA[lib]:
            pre.append({'level': 'FAIL', 'cat': '原文', 'lib': lib, 'where': lib, 'msg': 'A1 基准的 %s 缺失或不是冻结原文' % lib})
    if shas is not None:
        shas.update({l: sha256(t) for l, t in cands.items() if l in LIBS})
    if frozen is not None:
        pre += check_frozen(cands, frozen)
    return pre + check_texts(bases, cands, mode, allow_ray_kernel, waive, allow_missing, allow_bind, package, night_a1)


def render(findings, title=''):
    lines = [title] if title else []
    order = {'FAIL': 0, 'WARN': 1, 'INFO': 2}
    for f in sorted(findings, key=lambda f: (order[f['level']], f['lib'], f['cat'])):
        lines.append('%-4s %-10s %-4s %s · %s' % (f['level'], f['lib'], f['cat'], f['where'], f['msg']))
    c = Counter(f['level'] for f in findings)
    lines.append('合计 FAIL %d · WARN %d · INFO %d' % (c['FAIL'], c['WARN'], c['INFO']))
    lines.append('工具盲区（以下均未验）：')
    lines += ['  %d. %s' % (i + 1, b) for i, b in enumerate(BLIND)]
    return '\n'.join(lines)


def inventory(src, names=None):
    """列出函数签名与各入口的导数、求交、采样静态路径，供作者定位。"""
    a = Analysis(src)
    lines = []
    for n in (names or sorted(a.unit.entries())):
        f = a.unit.fn(n)
        lines.append('%s%s' % ('[%s] ' % f.stage if f.stage else '', f.signature()[:400]))
        for cat, kind, fl, pos in a.bodies[n].ops:
            lines.append('    本体 %s %s [%s] 行 %d' % (cat, kind, flag_text(fl), a.unit.src.count('\n', 0, f.open + 1 + pos) + 1))
        for (cat, kind, fl), c in sorted(a.profile(n).items()):
            lines.append('    路径 %s %s [%s] × %d' % (cat, kind, flag_text(fl), c))
    return '\n'.join(lines)


# ---------------------------------------------------------------- 自测与命令行
def selftest(a1_dir):
    a1_dir = Path(a1_dir)
    ok, log = True, []

    def expect(name, cond):
        nonlocal ok
        ok &= bool(cond)
        log.append('%s %s' % ('PASS' if cond else 'FAIL', name))

    fails = lambda fs, cat=None: [f for f in fs if f['level'] == 'FAIL' and (cat is None or f['cat'] == cat)]
    for lib in LIBS + FROZEN:
        src = read(a1_dir / (lib + '.metal'))
        expect('%s 指纹等于 A1.sha256' % lib, sha256(src) == A1_SHA[lib])
        try:
            n = roundtrip(src)
            expect('%s 提取回拼逐字节一致（条目 %d，函数 %d）' % ((lib,) + n), True)
        except Drift as e:
            expect('%s 提取回拼：%s' % (lib, e), False)
    for lib in LIBS:
        src = read(a1_dir / (lib + '.metal'))
        ed = Editor(src)
        ed.mark('M1 selftest')
        same = check(src, ed.src, 'split', lib)
        expect('%s 仅加标记，split 严格检查 0 FAIL 0 WARN' % lib, not [f for f in same if f['level'] != 'INFO'])
        expect('%s off 模式拒绝非原文' % lib, fails(check(src, ed.src, 'off', lib)))
        t = make_transform('M1demo', lambda e, l: split_clone(e, 'district_normal', 'landscape', expect=1), lambda e, l: None)
        expect('%s off 返回原对象' % lib, t(src, 'off') is src)
        try:
            sp = t(src, 'split')
            expect('%s 克隆 district_normal 的纯接口拆分通过自检' % lib, True)
            try:
                t(sp, 'split')
                expect('%s 叠加应用被拒' % lib, False)
            except Drift:
                expect('%s 叠加应用被拒' % lib, True)
        except Drift as e:
            expect('%s 克隆拆分：%s' % (lib, e), False)

        def mut(old, new, cat, name, mode='on', count=1):
            if old not in src:
                expect('%s 反例 %s：锚点不存在' % (lib, name), False)
                return
            e2 = Editor(src.replace(old, new, count))
            e2.mark('mut')
            expect('%s 反例 %s 被 %s 类拦下' % (lib, name, cat), fails(check(src, e2.src, mode, lib), cat))
        b0 = re.search(r'\[\[buffer\((\d+)\)\]\]', src).group(0)
        mut(b0, '[[buffer(29)]]', '绑定', '改缓冲槽位')
        mut('hit.distance - 0.002f', 'hit.distance - 0.004f', '求交', '改共面复查区间')
        mut('    intersector<triangle_data> tracer;\n    tracer.accept_any_intersection(true);',
            '    intersector<triangle_data> tracer;', '求交', '去掉 any-hit')
        mut('    auto hit = opaque.intersect(r, nativeScene);',
            '    // opaque.intersect(r, nativeScene);\n    auto hit = opaque.intersect(r, nativeScene);', '求交', '注释里多出求交字样')
        f = Unit(src).fn('district_normal')
        body = f.body
        d = re.search(r'[^\n]*\b(dfdx|dfdy|fwidth)\s*\([^\n]*\n', body)
        if d:
            wrapped = body[:d.start()] + '    if (g.sun.x > 0.0) {\n' + d.group(0) + '    }\n' + body[d.end():]
            e3 = Editor(src)
            e3.replace_body('district_normal', wrapped)
            e3.mark('mut')
            expect('%s 反例 导数包进 if 被 split 严格检查拦下' % lib, fails(check(src, e3.src, 'split', lib), '导数'))
        else:
            expect('%s district_normal 内未找到导数，反例无法构造' % lib, False)
    return ok, '\n'.join(log)


def main(argv):
    if len(argv) < 2:
        print('用法: msl219.py selftest A1目录 | roundtrip 文件… | inventory 文件 [函数…] | '
              'check A1目录 候选目录 [split|on|off] [--json 路径] [--allow-ray-kernel 名字] [--waive 类别[:位置]] [--allow-missing 库] [--allow-bind 属性] [--frozen 指纹文件] [--package] [--night-a1]… | specialize A1目录 | derive 某臂hardware.metal 空输出目录 --verify 逐库产物目录')
        return 2
    cmd, args = argv[1], argv[2:]
    if cmd == 'selftest':
        ok, log = selftest(args[0])
        print(log)
        print('自测' + ('全部符合预期' if ok else '有不符项'))
        return 0 if ok else 1
    if cmd == 'roundtrip':
        for p in args:
            print(p, sha256(read(p))[:16], '条目/函数', roundtrip(read(p)))
        return 0
    if cmd == 'inventory':
        print(inventory(read(args[0]), args[1:] or None))
        return 0
    if cmd == 'check':
        opts = {'--allow-ray-kernel': [], '--waive': [], '--allow-missing': [], '--allow-bind': [], '--json': [], '--frozen': []}
        rest, i, package, night_a1 = [], 0, False, False
        while i < len(args):
            if args[i] == '--package':
                package, i = True, i + 1
            elif args[i] == '--night-a1':
                night_a1, i = True, i + 1
            elif args[i] in opts:
                opts[args[i]].append(args[i + 1])
                i += 2
            else:
                rest.append(args[i])
                i += 1
        if len(rest) < 2 or (len(rest) > 2 and rest[2] not in ('split', 'on', 'off')):
            return 2
        mode = rest[2] if len(rest) > 2 else 'on'
        shas, pre = {}, []
        if package and not opts['--frozen']:
            pre.append({'level': 'FAIL', 'cat': '进包', 'lib': '*', 'where': '*', 'msg': '进包检查必须给 --frozen 冻结指纹'})
        # 报告路径预检：不得已存在、不得是链接、不得落在被检目录里、不得就是冻结文件或 A1 文件
        taken = {Path(x).resolve() for x in opts['--frozen']} | {(Path(rest[0]) / (l + '.metal')).resolve() for l in LIBS + FROZEN}
        for js in opts['--json']:
            q = Path(js)
            if q.exists() or q.is_symlink() or q.resolve() in taken or Path(rest[1]).resolve() in q.resolve().parents:
                print('报告路径 %s 不可用：已存在、是链接、与输入重名，或落在被检目录内。' % js)
                return 2
            taken.add(q.resolve())
        frozen, frozen_from = load_frozen(opts['--frozen'][0]) if opts['--frozen'] else (None, None)
        fs = pre + check_set(rest[0], rest[1], mode, tuple(opts['--allow-ray-kernel']), tuple(opts['--waive']),
                             tuple(opts['--allow-missing']), tuple(opts['--allow-bind']), frozen, shas, package, night_a1)
        print(render(fs, 'msl219 check · 模式 %s%s · %s' % (mode, ' · 进包' if package else '', rest[1])))
        print('\n'.join('%s  %s.metal' % (v, k) for k, v in shas.items()))
        for js in opts['--json']:
            Path(js).write_text(json.dumps({'tool': 'msl219 R5', 'schema': 5, 'tool_build': 'R8', 'at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'frozen_from': frozen_from, 'mode': mode, 'package': package, 'night_policy': 'a1' if night_a1 else 'chain', 'cand_dir': str(rest[1]),
                                            'cand_sha256': shas, 'frozen': frozen, 'waive': opts['--waive'],
                                            'allow_missing': opts['--allow-missing'], 'allow_bind': opts['--allow-bind'],
                                            'allow_ray_kernel': opts['--allow-ray-kernel'], 'findings': fs, 'blind': BLIND},
                                           ensure_ascii=False, indent=1), encoding='utf-8')
        return 1 if any(f['level'] == 'FAIL' for f in fs) else 0
    if cmd == 'specialize':          # msl219.py specialize A1目录：验证单母本特化链逐字节复现 A1
        ok = True
        for lib, up in CHAIN:
            same = specialize(read(Path(args[0]) / (up + '.metal')), lib) == read(Path(args[0]) / (lib + '.metal'))
            ok &= same
            print('%s == 特化(%s): %s' % (lib, up, same))
        return 0 if ok else 1
    if cmd == 'derive':
        # msl219.py derive <某臂 hardware.metal> <空输出目录> --verify <逐库补丁产物目录>
        # 只有派生结果与逐库产物逐字节相同才写出。没有对照目录就不派生。
        if len(args) != 4 or args[2] != '--verify':
            print('derive 必须带 --verify <逐库产物目录>：派生仅在逐字复原时准用。')
            return 2
        out, ref = Path(args[1]), Path(args[3])
        if out.exists() and (not out.is_dir() or any(out.iterdir())):
            print('输出目录已存在且非空，拒绝写入。')
            return 1
        hw = read(args[0])
        try:
            day = specialize(hw, 'daylight')
            libs = {'daylight': day, 'nocturnal': specialize(hw, 'nocturnal'), 'clear_dusk': specialize(day, 'clear_dusk'), 'night': specialize(hw, 'night')}
        except Drift as e:
            print('无法特化：%s' % e)
            return 1
        bad = [l for l, t in libs.items() if not (ref / (l + '.metal')).is_file() or read(ref / (l + '.metal')) != t]
        if bad:
            print('派生结果与逐库产物不逐字节相同：%s。不写出。' % bad)
            return 1
        out.mkdir(parents=True, exist_ok=True)
        for lib, text in libs.items():
            with open(out / (lib + '.metal'), 'w', encoding='utf-8', newline='') as f:
                f.write(text)
            print('%s  %s.metal  逐字复原' % (sha256(text), lib))
        return 0
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
