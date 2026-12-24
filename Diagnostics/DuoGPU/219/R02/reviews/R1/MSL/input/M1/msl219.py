#!/usr/bin/env python3
"""msl219 · Duo 219 R02 · M1 手写 MSL 共用接口、提取回拼与合规检查。

纯标准库，导入无副作用，不依赖文件名或跨调用状态。只做文本静态分析，
不编译、不跑 GPU。接口说明见同目录 api.md。
"""
import bisect
import hashlib
import json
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
_TRIVIA = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'', re.S)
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


def _split_top(text, sep=','):
    out, depth, last = [], 0, 0
    for i, c in enumerate(text):
        if c in '(<[{':
            depth += 1
        elif c in ')>]}':
            depth -= 1
        elif c == sep and depth == 0:
            out.append(text[last:i])
            last = i + 1
    out.append(text[last:])
    return [s for s in out if s.strip()]


_ATTR = re.compile(r'\[\[.*?\]\]', re.S)
_NOTFN = re.compile(r'\s*(struct|union|enum|namespace|typedef|using|template)\b')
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
                    if hs.endswith(')') and not _NOTFN.match(head) and '=' not in head[:_match_back(m, start + len(hs) - 1) - start]:
                        self._emit(Fn, start, p + 1, open_)
                        start = p + 1
            elif depth == 0:
                head = m[start:p + 1]
                sm = re.match(r'\s*struct\s+(\w+)\s*\{', head)
                if sm:
                    self._emit(Struct, start, p + 1, sm.group(1))
                else:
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
        self.structs = {it.name: it for it in self.items if it.kind == 'struct'}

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


def split_clone(ed, fn, caller, suffix='_duo219', expect=None):
    """纯接口对照：fn 原文克隆一份，caller 改调克隆。算法和数值路径不变。"""
    ed.clone(fn, fn + suffix)
    return ed.redirect(caller, fn, fn + suffix, expect)


def make_transform(tag, split, on, selfcheck=True, allow_ray_kernel=()):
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
            bad = [f for f in check(src, out, mode, lib, allow_ray_kernel) if f['level'] == 'FAIL']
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
    r'\b(dfdx|dfdy|fwidth)\s*\('
    r'|(\w+)\s*\.\s*(sample_compare|sample|read|gather_compare|gather)\s*\('
    r'|(\w+)\s*\.\s*(intersect|reset|next)\s*\('
    r'|\b(discard_fragment)\s*\(')
_EXITS = re.compile(r'\b(return|discard_fragment)\b')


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
        e = _EXITS.search(t)
        self._exit = (t.find(';', e.start()) + 1 or len(t)) if e else len(t) + 1
        self.ops, self.calls = [], []
        for m in _OPS.finditer(t):
            if m.group(1):
                key = ('deriv', m.group(1))
            elif m.group(3):
                close = _match_fwd(t, m.end() - 1)
                args = t[m.end():close]
                lod = 'level' if re.search(r'\blevel\s*\(', args) else 'gradient' if re.search(r'\bgradient\w*\s*\(', args) else 'implicit'
                if m.group(3) in ('read', 'gather', 'gather_compare'):
                    lod = 'explicit'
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

    def flags(self, p):
        i = bisect.bisect_right(self._pos, p) - 1
        fl = BLK if i >= 0 and self._dep[i] > 0 else 0
        t = self.t
        s = max(t.rfind(';', 0, p), t.rfind('{', 0, p), t.rfind('}', 0, p)) + 1
        seg = t[s:p]
        if re.match(r'\s*(if|else|for|while)\b', seg):
            fl |= BLK
        if re.search(r'\?|&&|\|\|', seg):
            fl |= EXPR
        if p >= self._exit:
            fl |= EXIT
        return fl

    def has_ray(self):
        return any(o[0] == 'ray' for o in self.ops)


class Analysis:
    def __init__(self, src):
        self.unit = u = Unit(src)
        names = sorted(u.fns, key=len, reverse=True)
        rx = re.compile(r'(?<![\w.:])(%s)\s*\(' % '|'.join(map(re.escape, names))) if names else None
        self.bodies = {n: Body(f, rx) for n, f in u.fns.items()}
        self._memo = {}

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
_C03 = (  # 镜像 C03 api.md §3 的 build.rs 静态规则，按原文字节计数
    ('opaque.intersect(', 1), ('intersection_query<triangle_data>', 1),
    ('accept_any_intersection(true)', 2), ('commit_triangle_intersection(', 0),
    ('flight_hit(', 0), ('relief_hit(', 0))
_C03_HAS = ('forced_opacity::non_opaque', 'primitive_acceleration_structure nativeScene',
            'primitive_acceleration_structure nativeRelief', 'primitive_acceleration_structure nativeVehicle')
BLIND = (
    '未编译：不调用 metal 编译器，语法、类型、内联与优化结果均未验，由主线程编译实测。',
    '浮点：只比结构，不比算式。运算重排、常量折叠、fast-math 与精度限定变化查不出，须逐像素对照。',
    '导数：按语法位置判定条件块、短路、三目和早退。select/step 掩码、循环携带值、宏内代码造成的非一致控制流查不出；helper 像素在 discard 后的导数有效性无法证明。',
    '求交：只数静态调用路径。逐像素发射集合（如 mask > 0.025）、命中图元和距离需 M5 命中与像素定位。互斥分支的克隆会抬高静态路径数。',
    '绑定：只核 MSL 侧属性和结构体文本。Rust 侧管线描述、缓冲实际长度、资源同代与快照一致性不在范围内。',
    '寄存器、溢出、占用率：无工具，缺测。',
    '宏与预处理：#define 只作文本比较，不展开。无花括号的 for(;;) 单语句体、goto、重载、lambda 不支持。',
    'C03 的 build.rs 规则按 api.md 文字镜像，未见其源码；原文计数与去注释计数不一致时本工具另报。',
)


def _delta(a, b):
    keys = sorted(set(a) | set(b))
    return [(k, a.get(k, 0), b.get(k, 0)) for k in keys if a.get(k, 0) != b.get(k, 0)]


def check(base, cand, mode='on', lib='?', allow_ray_kernel=()):
    """比较候选与同名 A 原文，返回发现列表。level 为 FAIL/WARN/INFO。"""
    out = []

    def add(level, cat, where, msg):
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
    # --- 绑定
    if A.bindings() != B.bindings():
        da = Counter(A.bindings())
        db = Counter(B.bindings())
        diff = list((da - db).items())[:3] + list((db - da).items())[:3]
        add('FAIL', '绑定', lib, '带 [[…]] 的声明有增删改或换序：%s' % (diff or '仅顺序变化'))
    for n, s in ua.structs.items():
        if n not in ub.structs:
            add('FAIL', '绑定', 'struct ' + n, '结构体被删除')
        elif norm(s.code) != norm(ub.structs[n].code):
            add('FAIL', '绑定', 'struct ' + n, '结构体布局文本变化')
    for n in sorted(set(ub.structs) - set(ua.structs)):
        add('INFO', '绑定', 'struct ' + n, '新增结构体（不含绑定属性才可接受）')
    if ua.directives() != ub.directives():
        add('FAIL', '绑定', lib, '预处理行（include/define）变化')
    la = re.findall(r'^// language:[^\n]*', base, re.M)
    if la != re.findall(r'^// language:[^\n]*', cand, re.M):
        add('FAIL', '绑定', lib, 'language 行变化')
    marks = cand.count(MARK)
    if marks != 1:
        add('FAIL' if marks > 1 else 'INFO', '标记', lib, 'duo219 标记 %d 处（作者自带防重断言时可为 0，多于 1 处视为叠加）' % marks)
    # --- 求交核
    ka, kb = A.ray_kernels(), B.ray_kernels()
    for n in sorted(ka | kb):
        if n in allow_ray_kernel:
            add('WARN', '求交', n, '求交核改动经显式豁免，须附命中对照')
        elif n not in kb:
            add('FAIL', '求交', n, '求交核被删除或不再求交')
        elif n not in ka:
            add('FAIL', '求交', n, '新增直接求交的函数（共用命中代码归 M3）')
        elif norm(ua.fns[n].code) != norm(ub.fns[n].code):
            add('FAIL', '求交', n, '求交核函数文本变化（区间、偏置、±0.002 复查、等距 ID 排序须原样）')
    for needle, want in _C03:
        raw, code = cand.count(needle), strip_comments(cand).count(needle)
        if raw != want:
            add('FAIL', '求交', lib, 'C03 规则：%s 出现 %d 次，应为 %d' % (needle, raw, want))
        if raw != code:
            add('WARN', '求交', lib, '%s 原文 %d 次、去注释 %d 次，C03 按原文计数会被注释影响' % (needle, raw, code))
    for needle in _C03_HAS:
        if needle not in strip_comments(cand):
            add('FAIL', '求交', lib, 'C03 规则：缺少 ' + needle)
    na, nb = base.count('tracer.intersect('), cand.count('tracer.intersect(')
    if na != nb:
        add('FAIL', '求交', lib, 'C03 规则：tracer.intersect( %d 次，A 为 %d' % (nb, na))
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
            ca = sum(c for fl, c in da.items() if fl & (BLK | EXPR))
            cb = sum(c for fl, c in db.items() if fl & (BLK | EXPR))
            show = lambda d: '{%s}' % ', '.join('%s×%d' % (flag_text(fl), c) for fl, c in sorted(d.items()))
            msg = '%s 静态路径 %d → %d，条件内 %d → %d，分布 %s → %s' % (kind, ta, tb, ca, cb, show(da), show(db))
            level = 'WARN'
            if mode == 'split' and tb < ta:
                level, msg = 'FAIL', msg + '。split 不应减少路径'
            elif mode == 'split' and tb > ta:
                msg += '。split 路径增多，通常是互斥分支被克隆，作者须写明互斥条件'
            elif cat == 'deriv' and cb > ca and (mode == 'split' or ca == 0):
                level, msg = 'FAIL', msg + '。导数进入新的条件控制流'
            add(level, names[cat], n, msg)
    return out


def check_texts(bases, cands, mode='on', allow_ray_kernel=()):
    """内存版整组检查。bases/cands 为 {库名: 文本}，缺的库不传。"""
    out, shapes = [], {}

    def add(level, cat, lib, msg):
        out.append({'level': level, 'cat': cat, 'lib': lib, 'where': lib, 'msg': msg})

    for lib in LIBS:
        base, cand = bases.get(lib), cands.get(lib)
        if base is None or sha256(base) != A1_SHA[lib]:
            add('FAIL', '原文', lib, 'A1 原文缺失或指纹与 A1.sha256 不符')
            continue
        if cand is None:
            add('WARN', '原文', lib, '候选缺此库，C03 将回 A（actual 带 *）')
            continue
        if not cand.strip():
            add('FAIL', '原文', lib, '候选为空')
            continue
        res = check(base, cand, mode, lib, allow_ray_kernel)
        out += res
        for f in res:
            if f['cat'] == '形状':
                shapes[lib] = f['msg']
    if len(set(shapes.values())) > 1:
        add('WARN', '形状', '*', '五库改动的函数集合不一致，逐库说明原因：' + json.dumps(shapes, ensure_ascii=False))
    for lib in FROZEN:
        if lib in cands and sha256(cands[lib]) != A1_SHA[lib]:
            add('FAIL', '原文', lib, 'apple/post 不得改动')
    return out


def check_set(a1_dir, cand_dir, mode='on', allow_ray_kernel=()):
    """五库整组检查，另查时段库改动形状是否一致、apple/post 是否未动。"""
    a1_dir, cand_dir = Path(a1_dir), Path(cand_dir)
    bases, cands, pre = {}, {}, []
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
    return pre + check_texts(bases, cands, mode, allow_ray_kernel)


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
              'check A1目录 候选目录 [split|on|off] [--json 路径] [--allow-ray-kernel 名字]…')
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
        allow, js, rest, i = [], None, [], 0
        while i < len(args):
            if args[i] == '--json':
                js, i = args[i + 1], i + 2
            elif args[i] == '--allow-ray-kernel':
                allow.append(args[i + 1])
                i += 2
            else:
                rest.append(args[i])
                i += 1
        mode = rest[2] if len(rest) > 2 else 'on'
        fs = check_set(rest[0], rest[1], mode, tuple(allow))
        print(render(fs, 'msl219 check · 模式 %s · %s' % (mode, rest[1])))
        if js:
            Path(js).write_text(json.dumps({'mode': mode, 'findings': fs, 'blind': BLIND}, ensure_ascii=False, indent=1), encoding='utf-8')
        return 1 if any(f['level'] == 'FAIL' for f in fs) else 0
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
