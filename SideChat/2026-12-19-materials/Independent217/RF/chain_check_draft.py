#!/usr/bin/env python3
"""Independent217 · RF · 产物链与收缩对等检查器（草案）

状态：草案。本文件从未执行，也未做语法检查（本任务禁止执行）。首次使用前由实施者
逐段阅读并在自己的写区自测，见 report.md 第 7 节的自测清单。

只读、标准库、不写文件、不导入候选的 patch.py、不起子进程、不联网。
结果打印到 stdout。退出码 0 = 无 FAIL，1 = 有 FAIL，2 = 用法错误。

  manifest ROOT [--sums FILE] [--cover GLOB,GLOB] [--upper FILE --upper-root DIR] [--build DIR]
      清单断链：清单有文件无、文件有清单无、哈希不符、重复或越界路径、
      上层清单记录的下层清单哈希是否仍然成立、gen 与构建目录按内容是否对应。
  spv FILE [--expect-fma N] [--expect-nocontraction N]
      SPIR-V 精度面：浮点位宽、GLSL.std.450 Fma、NoContraction、FPFastMathMode、
      ContractionOff、内嵌源码与绝对路径、字节哈希与语义哈希。
  tree --base BASE.metal --cand CAND.metal --fn BASENAME[=CANDNAME] [...] [--helper NAME ...]
      收缩对等：两份 MSL 中同一函数的表达式树是否同构（只许乘法交换），
      收缩机会点、多次使用的中间值、显式 fma 与命名空间是否对等。
  outside --base BASE.metal --cand CAND.metal --fn NAME [...]
      指定函数定义之外是否逐字相同。
  special --daylight FILE --clear-dusk FILE
      pipeline.rs 测试 native_programs_never_trace_in_software 的特化不变量。
  trace TRACE.json
      按 TraceContract.md 第 4 节核对封印链。
"""
import fnmatch
import hashlib
import json
import re
import struct
import sys
from collections import Counter
from fractions import Fraction
from pathlib import Path

sys.dont_write_bytecode = True
FAILS, WARNS = [], []


def ok(m):
    print('PASS', m)


def info(m):
    print('INFO', m)


def warn(m):
    WARNS.append(m)
    print('WARN', m)


def fail(m):
    FAILS.append(m)
    print('FAIL', m)


def need(cond, m):
    (ok if cond else fail)(m)
    return bool(cond)


def sha(b):
    return hashlib.sha256(b).hexdigest()


class Unsupported(Exception):
    """草案解析范围之外的写法。一律按 FAIL 上报，不静默通过。"""


# ───────────────────────── 1 清单断链 ─────────────────────────

def read_sums(path):
    rows = []
    for n, line in enumerate(path.read_text().splitlines(), 1):
        if not line.strip():
            continue
        m = re.fullmatch(r'([0-9a-f]{64}) [ *](.+)', line)
        if not m:
            fail(f'{path.name}:{n} 不是 sha256sum 行')
            continue
        rows.append((m.group(1), m.group(2)))
    return rows


def safe_rel(name):
    p = Path(name)
    return not p.is_absolute() and '..' not in p.parts


def check_manifest(root, sums, label, cover=None):
    """cover=None 表示清单必须覆盖 root 下全部文件；否则只要求覆盖匹配的文件，其余报 WARN。"""
    rows = read_sums(sums)
    norm = [str(Path(n)) for _, n in rows]
    need(len(set(norm)) == len(norm), f'{label}: 清单内无重复路径')
    listed = {}
    for digest, name in rows:
        if not need(safe_rel(name), f'{label}: {name} 是清单根内的相对路径'):
            continue
        p = root / name
        if p.is_symlink():
            warn(f'{label}: {name} 是符号链接，内容可随目标漂移')
        if not p.is_file():
            fail(f'{label}: 断链 {name}（清单有，文件无）')
            continue
        got = sha(p.read_bytes())
        if got == digest:
            ok(f'{label}: {name}')
        else:
            fail(f'{label}: {name} 哈希不符（清单 {digest[:12]}… 实际 {got[:12]}…）')
        listed[str(Path(name))] = digest
    for p in sorted(root.rglob('*')):
        if not p.is_file() or p.name == '.DS_Store' or p.resolve() == sums.resolve():
            continue
        rel = str(p.relative_to(root))
        if rel in listed:
            continue
        if cover is None or any(fnmatch.fnmatch(rel, g) for g in cover):
            fail(f'{label}: 漏登 {rel}（文件有，清单无）')
        else:
            warn(f'{label}: {rel} 不在清单覆盖范围内，来历未封印')
    return listed


def cmd_manifest(args):
    root = Path(args[0]).resolve()
    opt = lambda k: args[args.index(k) + 1] if k in args else None
    sums = Path(opt('--sums')) if opt('--sums') else root / 'SHA256SUMS'
    cover = opt('--cover').split(',') if opt('--cover') else None
    if not need(sums.is_file(), f'清单存在 {sums}'):
        return
    listed = check_manifest(root, sums, root.name, cover)
    # 清单的清单：上层若登记了某份下层清单，其哈希必须仍然成立，且下层自身也要过。
    upper = opt('--upper')
    if upper:
        uroot = Path(opt('--upper-root')).resolve()
        ulisted = check_manifest(uroot, Path(upper), 'upper', None)
        for rel in sorted(ulisted):
            if Path(rel).name.endswith('SHA256SUMS'):
                sub = uroot / rel
                if sub.is_file():
                    check_manifest(sub.parent, sub, f'upper→{rel}', cover)
    # gen 与构建目录按内容对应：哈希集合相等，且每个平台都有落点。
    build = opt('--build')
    if build:
        broot = Path(build).resolve()
        bh = {}
        for p in sorted(broot.rglob('*')):
            if p.is_file() and p.suffix in ('.spv', '.metal'):
                bh.setdefault(sha(p.read_bytes()), []).append(str(p.relative_to(broot)))
        gh = {}
        for rel, digest in listed.items():
            if Path(rel).suffix in ('.spv', '.metal'):
                gh.setdefault(digest, []).append(rel)
        for digest, rels in sorted(gh.items()):
            need(digest in bh, f'{rels} 的内容出自构建目录（{bh.get(digest, "无对应")}）')
        for digest, rels in sorted(bh.items()):
            need(digest in gh, f'构建产物 {rels} 在归档目录有同内容文件')
        nb = sum(len(v) for v in bh.values())
        ng = sum(len(v) for v in gh.values())
        need(nb == ng, f'构建目录与归档目录的 spv/metal 文件数相同（{nb} 对 {ng}），平台没有被合并或丢失')
        blay = sorted(x for v in bh.values() for x in v)
        glay = sorted(x for v in gh.values() for x in v)
        if blay != glay:
            warn(f'归档布局 {glay} 与构建布局 {blay} 不同。改名规则必须写进构建脚本或 trace 的 placement，不能手工搬')


# ───────────────────────── 2 SPIR-V 精度面 ─────────────────────────

DEBUG_OPS = {2, 3, 4, 5, 6, 7, 8, 317, 330}   # SourceContinued Source SourceExtension Name MemberName String Line NoLine ModuleProcessed
OP_MUL = {133, 142}                            # FMul VectorTimesScalar
OP_ADDSUB = {129, 131}                         # FAdd FSub
GLSL_FMA = 50


def lit_string(words):
    b = b''.join(struct.pack('<I', w) for w in words)
    return b.split(b'\0', 1)[0].decode('utf-8', 'replace')


def spv_scan(b):
    r = dict(widths=set(), fma=0, ext=Counter(), nocontraction=0, fastmath=0, contraction_off=0,
             paths=[], source_bytes=0, sites=0, sites_both=0, semantic=None, version=None, generator=None)
    if len(b) < 20 or len(b) % 4:
        fail('SPIR-V 长度不是 4 的倍数或不足 20 字节')
        return r
    w = struct.unpack('<%dI' % (len(b) // 4), b)
    if not need(w[0] == 0x07230203, 'SPIR-V magic（小端）'):
        return r
    r['version'], r['generator'] = f'{w[1] >> 16 & 255}.{w[1] >> 8 & 255}', w[2]
    glsl, muls, sem, i = set(), set(), list(w[:5]), 5
    while i < len(w):
        wc, op = w[i] >> 16, w[i] & 0xffff
        if wc == 0 or i + wc > len(w):
            fail(f'SPIR-V 在字 {i} 处截断或字数为 0')
            break
        ins = w[i:i + wc]
        if op == 11 and wc >= 3:                      # OpExtInstImport
            if lit_string(ins[2:]) == 'GLSL.std.450':
                glsl.add(ins[1])
        elif op == 12 and wc >= 5:                    # OpExtInst type result set inst
            if ins[3] in glsl:
                r['ext'][ins[4]] += 1
                r['fma'] += ins[4] == GLSL_FMA
        elif op == 22 and wc >= 3:                    # OpTypeFloat
            r['widths'].add(ins[2])
        elif op == 71 and wc >= 3:                    # OpDecorate
            r['nocontraction'] += ins[2] == 42
            r['fastmath'] += ins[2] == 40
        elif op == 72 and wc >= 4:                    # OpMemberDecorate
            r['nocontraction'] += ins[3] == 42
            r['fastmath'] += ins[3] == 40
        elif op == 16 and wc >= 3:                    # OpExecutionMode
            r['contraction_off'] += ins[2] == 31
        elif op == 7 and wc >= 3:                     # OpString
            s = lit_string(ins[2:])
            if s.startswith('/'):
                r['paths'].append(s)
        elif op in (2, 3):                            # OpSourceContinued OpSource
            r['source_bytes'] += 4 * wc
        if op in OP_MUL and wc >= 5:
            muls.add(ins[2])
        if op in OP_ADDSUB and wc >= 5:
            hit = (ins[3] in muls) + (ins[4] in muls)
            r['sites'] += hit > 0
            r['sites_both'] += hit == 2
        if op not in DEBUG_OPS:
            sem.extend(ins)
        i += wc
    r['semantic'] = sha(struct.pack('<%dI' % len(sem), *sem))
    return r


def cmd_spv(args):
    p = Path(args[0])
    b = p.read_bytes()
    r = spv_scan(b)
    opt = lambda k: int(args[args.index(k) + 1]) if k in args else None
    info(f'{p.name}: version {r["version"]} generator 0x{(r["generator"] or 0):08x}')
    info(f'{p.name}: 字节哈希 {sha(b)}')
    info(f'{p.name}: 语义哈希 {r["semantic"]}（去掉 Source、String、Line、Name 后）')
    need(r['widths'] <= {32} and r['widths'], f'{p.name}: OpTypeFloat 位宽 {sorted(r["widths"])} 只有 32')
    info(f'{p.name}: GLSL.std.450 指令计数 {dict(sorted(r["ext"].items()))}')
    want = opt('--expect-fma')
    if want is None:
        (warn if r['fma'] else ok)(f'{p.name}: 显式 Fma {r["fma"]} 处')
    else:
        need(r['fma'] == want, f'{p.name}: 显式 Fma {r["fma"]} 处，期望 {want}')
    wantn = opt('--expect-nocontraction')
    need(r['nocontraction'] == (wantn or 0),
         f'{p.name}: NoContraction {r["nocontraction"]} 处，契约值 {wantn or 0}（与基线对等，不单方面加）')
    need(r['fastmath'] == 0 and r['contraction_off'] == 0,
         f'{p.name}: 无 FPFastMathMode 修饰、无 ContractionOff 执行模式（实得 {r["fastmath"]}/{r["contraction_off"]}）')
    info(f'{p.name}: SPIR-V 内直接可见的乘后加减 {r["sites"]} 处，其中两侧都是乘积 {r["sites_both"]} 处。'
         f'未优化模块里操作数常经 OpLoad 转手，这个数只作参考，对等以 tree 子命令为准')
    if r['source_bytes'] or r['paths']:
        warn(f'{p.name}: 内嵌源码 {r["source_bytes"]} 字节、绝对路径 {len(r["paths"])} 条（如 {r["paths"][:1]}）。'
             f'字节哈希随注释、行号和构建目录变化，跨目录比较须用语义哈希')


# ───────────────────────── 3 MSL 表达式树 ─────────────────────────

TOK = re.compile(
    r'\s*(?:'
    r'(\d+\.\d*(?:[eE][+-]?\d+)?[fF]?|\.\d+(?:[eE][+-]?\d+)?[fF]?|\d+[eE][+-]?\d+[fF]?|\d+[uU]?)'
    r'|([A-Za-z_]\w*(?:::[A-Za-z_]\w*)*)'
    r'|(==|!=|<=|>=|&&|\|\||[-+*/%<>!?:.,()\[\]])'
    r')')
BIN = {'||': 1, '&&': 2, '==': 3, '!=': 3, '<': 4, '>': 4, '<=': 4, '>=': 4, '+': 5, '-': 5, '*': 6, '/': 6, '%': 6}


def f32_bits(text):
    """十进制文本 → 最近的 FP32 位型。用有理数精确比较，避免先转 f64 再转 f32 的二次舍入。"""
    q = Fraction(text)
    neg, q = q < 0, abs(q)
    c = struct.unpack('<I', struct.pack('<f', float(q)))[0]
    if c >= 0x7f800000:
        raise Unsupported(f'字面量 {text} 超出 FP32 有限范围')
    val = lambda bits: Fraction(struct.unpack('<f', struct.pack('<I', bits))[0])
    cands = [x for x in (c - 1, c, c + 1) if 0 <= x < 0x7f800000]
    best = min(cands, key=lambda x: (abs(val(x) - q), x & 1))
    return best | (0x80000000 if neg else 0)


def literal(text):
    if re.fullmatch(r'\d+[uU]?', text):
        return ('int', int(text.rstrip('uU')))
    return ('f32', f32_bits(text.rstrip('fF')))


def tokenize(s):
    out, pos = [], 0
    while True:
        m = TOK.match(s, pos)
        if not m:
            if s[pos:].strip():
                raise Unsupported(f'无法切分：{s[pos:pos + 40]!r}')
            return out
        if m.group(1) is not None:
            out.append(('n', m.group(1)))
        elif m.group(2) is not None:
            out.append(('i', m.group(2)))
        else:
            out.append(('p', m.group(3)))
        pos = m.end()


class Parser:
    def __init__(self, toks):
        self.t, self.i = toks, 0

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else ('end', '')

    def take(self, want=None):
        tok = self.peek()
        if tok[0] == 'end' or (want is not None and tok != ('p', want)):
            raise Unsupported(f'期望 {want!r}，实得 {tok!r}')
        self.i += 1
        return tok

    def expr(self):
        c = self.binary(1)
        if self.peek() == ('p', '?'):
            self.take()
            a = self.expr()
            self.take(':')
            return ('?', c, a, self.expr())
        return c

    def binary(self, level):
        left = self.unary()
        while True:
            k, v = self.peek()
            if k != 'p' or v not in BIN or BIN[v] < level:
                return left
            self.take()
            left = (v, left, self.binary(BIN[v] + 1))

    def unary(self):
        k, v = self.peek()
        if k == 'p' and v in ('-', '+', '!'):
            self.take()
            x = self.unary()
            return x if v == '+' else ('u' + v, x)
        return self.postfix()

    def postfix(self):
        x = self.primary()
        while True:
            tok = self.peek()
            if tok == ('p', '.'):
                self.take()
                x = ('.', x, self.take()[1])
            elif tok == ('p', '['):
                self.take()
                idx = self.expr()
                self.take(']')
                x = ('[]', x, idx)
            else:
                return x

    def primary(self):
        k, v = self.take()
        if k == 'n':
            return ('lit', literal(v))
        if k == 'i':
            if self.peek() == ('p', '('):
                self.take()
                args = []
                if self.peek() != ('p', ')'):
                    while True:
                        args.append(self.expr())
                        if self.peek() == ('p', ','):
                            self.take()
                            continue
                        break
                self.take(')')
                return ('call', v, tuple(args))
            return ('id', v)
        if (k, v) == ('p', '('):
            x = self.expr()
            self.take(')')
            return x
        raise Unsupported(f'意外记号 {v!r}')


def parse_expr(text):
    p = Parser(tokenize(text))
    x = p.expr()
    if p.peek()[0] != 'end':
        raise Unsupported(f'表达式后有多余记号 {p.peek()!r}')
    return x


def match_close(text, start, open_, close):
    depth = 0
    for j in range(start, len(text)):
        if text[j] == open_:
            depth += 1
        elif text[j] == close:
            depth -= 1
            if depth == 0:
                return j
    raise Unsupported('括号不配对')


def find_fn(text, name):
    """返回 (定义起点, 定义终点, 形参 [(类型, 名)], 函数体)。定义必须唯一，且位于行首。"""
    ms = list(re.finditer(r'(?m)^[\w:]+[ \t]+' + re.escape(name) + r'\(', text))
    if len(ms) != 1:
        raise Unsupported(f'{name} 的定义应唯一，实得 {len(ms)}')
    m = ms[0]
    po = m.end() - 1
    pc = match_close(text, po, '(', ')')
    bo = text.index('{', pc)
    if text[pc + 1:bo].strip():
        raise Unsupported(f'{name} 的形参表与函数体之间有其他内容')
    bc = match_close(text, bo, '{', '}')
    params = []
    for part in text[po + 1:pc].split(','):
        part = part.strip()
        if not part:
            continue
        pm = re.fullmatch(r'(.+?)[ \t&*]+(\w+)', part, re.S)
        if not pm:
            raise Unsupported(f'{name} 的形参 {part!r} 无法识别')
        params.append((pm.group(1).replace('metal::', '').replace('const ', '').strip(), pm.group(2)))
    start = m.start()
    # 机械译文的 static __attribute__((noinline)) 在上一行，归入定义范围。
    head = text[:start].rstrip('\n')
    last = head[head.rfind('\n') + 1:]
    if 'noinline' in last or last.strip() == 'static':
        start = head.rfind('\n') + 1
    return start, bc + 1, params, text[bo + 1:bc]


def count_ids(tree, names, acc):
    for n in walk(tree):
        if n[0] == 'id' and n[1] in names:
            acc[n[1]] += 1


def subst(tree, env):
    if not isinstance(tree, tuple):
        return tree
    if tree[0] == 'id':
        return env.get(tree[1], tree)
    if tree[0] == 'lit':
        return tree
    if tree[0] == 'call':
        return ('call', tree[1], tuple(subst(a, env) for a in tree[2]))
    if tree[0] == '.':
        return ('.', subst(tree[1], env), tree[2])
    return (tree[0],) + tuple(subst(x, env) for x in tree[1:])


def build(text, name, callmap, helpers):
    """把直线型函数（若干声明加一条 return）折成一棵只含形参序号的表达式树。

    callmap：候选函数名 → 基线函数名。helpers：名 → build 结果，调用处就地展开，
    用来把“辅助函数加胶水”合成后与基线原函数比较。"""
    _, _, params, body = find_fn(text, name)
    body = re.sub(r'//[^\n]*', '', body)
    env = {p: ('param', i) for i, (_, p) in enumerate(params)}
    raw, temps, ret = [], [], None
    for stmt in body.split(';'):
        s = stmt.strip()
        if not s:
            continue
        if ret is not None:
            raise Unsupported(f'{name}: return 之后还有语句')
        if re.match(r'(if|for|while|switch|do)\b', s) or '{' in s or '}' in s:
            raise Unsupported(f'{name}: 含控制流，超出草案范围：{s[:40]!r}')
        m = re.fullmatch(r'return\s+(.+)', s, re.S)
        if m:
            ret = parse_expr(m.group(1))
            raw.append((None, ret))
            continue
        m = re.fullmatch(r'(?:const\s+)?[\w:]+\s+(\w+)\s*=\s*(.+)', s, re.S)
        if not m:
            raise Unsupported(f'{name}: 既不是声明也不是 return：{s[:40]!r}')
        if m.group(1) in env or m.group(1) in temps:
            raise Unsupported(f'{name}: {m.group(1)} 重复声明')
        temps.append(m.group(1))
        raw.append((m.group(1), parse_expr(m.group(2))))
    if ret is None:
        raise Unsupported(f'{name}: 没有 return')
    uses = Counter()
    for _, tree in raw:
        count_ids(tree, set(temps), uses)

    def expand(tree):
        if not isinstance(tree, tuple) or tree[0] in ('lit', 'id', 'param'):
            return tree
        if tree[0] == 'call':
            fn = tree[1].replace('metal::', '')
            fn = callmap.get(fn, fn)
            args = tuple(expand(a) for a in tree[2])
            if fn in helpers:
                h = helpers[fn]
                if len(args) != len(h['ptypes']):
                    raise Unsupported(f'{name}: 调用 {fn} 的实参个数与形参不符')
                return subst_params(h['ret'], args)
            return ('call', fn, args)
        if tree[0] == '.':
            return ('.', expand(tree[1]), tree[2])
        return (tree[0],) + tuple(expand(x) for x in tree[1:])

    shared = Counter()
    for tname, tree in raw:
        full = expand(subst(tree, env))
        if tname is None:
            ret = full
        else:
            env[tname] = full
            if uses[tname] >= 2:
                shared[repr(canon(full))] += uses[tname]
            elif uses[tname] == 0:
                warn(f'{name}: 中间值 {tname} 未被使用')
    return dict(ptypes=[t for t, _ in params], ret=ret, shared=shared)


def subst_params(tree, args):
    if not isinstance(tree, tuple):
        return tree
    if tree[0] == 'param':
        return args[tree[1]]
    if tree[0] in ('lit', 'id'):
        return tree
    if tree[0] == 'call':
        return ('call', tree[1], tuple(subst_params(a, args) for a in tree[2]))
    if tree[0] == '.':
        return ('.', subst_params(tree[1], args), tree[2])
    return (tree[0],) + tuple(subst_params(x, args) for x in tree[1:])


def canon(tree, commute_add=False):
    """规范形。乘法两个操作数可交换（IEEE 下结果相同，融合后也相同）。
    加法默认不可交换：a*b + c*d 被收缩时融合哪一个乘积可能取决于书写次序。
    结合次序、减法、除法一律保持原样。"""
    if not isinstance(tree, tuple) or tree[0] in ('lit', 'id', 'param'):
        return tree
    if tree[0] == 'call':
        return ('call', tree[1].replace('metal::', ''), tuple(canon(a, commute_add) for a in tree[2]))
    if tree[0] == '.':
        return ('.', canon(tree[1], commute_add), tree[2])
    if tree[0] == 'u-':
        x = canon(tree[1], commute_add)
        if x[0] == 'lit' and x[1][0] == 'f32':
            return ('lit', ('f32', x[1][1] ^ 0x80000000))
        return ('u-', x)
    kids = [canon(x, commute_add) for x in tree[1:]]
    if tree[0] == '*' or (tree[0] == '+' and commute_add):
        kids.sort(key=repr)
    return (tree[0],) + tuple(kids)


def walk(tree):
    if not isinstance(tree, tuple):
        return
    yield tree
    if tree[0] in ('lit', 'id', 'param'):
        return
    if tree[0] == 'call':
        for a in tree[2]:
            yield from walk(a)
        return
    if tree[0] == '.':
        yield from walk(tree[1])
        return
    for x in tree[1:]:
        yield from walk(x)


def sites(tree):
    """收缩机会点：加减节点至少一侧是乘积。记录形状与该节点的规范形摘要。"""
    out = []
    for n in walk(tree):
        if n[0] in ('+', '-'):
            shape = ('L' if n[1][0] == '*' else '') + ('R' if n[2][0] == '*' else '')
            if shape:
                out.append((n[0], shape, sha(repr(n).encode())[:10]))
    return out


def calls(tree):
    return Counter(n[1] for n in walk(tree) if n[0] == 'call')


def first_diff(a, b, path='ret'):
    if a == b:
        return None
    if not (isinstance(a, tuple) and isinstance(b, tuple)) or a[0] != b[0] or len(a) != len(b) \
            or a[0] in ('lit', 'id', 'param'):
        return f'{path}: 基线 {repr(a)[:120]} ≠ 候选 {repr(b)[:120]}'
    if a[0] == 'call':
        if a[1] != b[1] or len(a[2]) != len(b[2]):
            return f'{path}: 调用 {a[1]}/{len(a[2])} ≠ {b[1]}/{len(b[2])}'
        for i, (x, y) in enumerate(zip(a[2], b[2])):
            d = first_diff(x, y, f'{path}.{a[1]}[{i}]')
            if d:
                return d
        return None
    for i, (x, y) in enumerate(zip(a[1:], b[1:])):
        d = first_diff(x, y, f'{path}.{a[0]}[{i}]') if isinstance(x, tuple) else (None if x == y else f'{path}: {x} ≠ {y}')
        if d:
            return d
    return None


LINT = [
    (r'(?<![\w:])(?:metal::)?fma\(', 'FAIL', '显式 fma：单次舍入，与基线逐位不同'),
    (r'\bfast::', 'FAIL', 'fast:: 内建：NaN 与非规范数语义不同于 metal::'),
    (r'\bprecise::', 'FAIL', 'precise:: 内建：与基线命名空间不同'),
    (r'\bpowr\(', 'FAIL', 'powr 替代 pow：实现与误差界不同'),
    (r'\bhalf\d?\b', 'FAIL', '低精度类型'),
    (r'#pragma\s+(clang|STDC)\s+fp|FP_CONTRACT', 'FAIL', '浮点编译指示：改变收缩条件'),
    (r'optnone|spvF(?:Mul|Add|Sub)\b', 'FAIL', '禁收缩包装：与基线条件不同'),
    (r'noinline', 'WARN', 'noinline：调用边界不同于基线'),
]


def lint(label, text):
    t = re.sub(r'//[^\n]*', '', text)
    for pat, level, what in LINT:
        n = len(re.findall(pat, t))
        if n:
            (fail if level == 'FAIL' else warn)(f'{label}: {what} ×{n}')


def cmd_tree(args):
    multi = lambda k: [args[i + 1] for i, a in enumerate(args) if a == k]
    base = Path(multi('--base')[0]).read_text()
    cand = Path(multi('--cand')[0]).read_text()
    pairs = [(f.split('=')[0], f.split('=')[-1]) for f in multi('--fn')]
    callmap = {c: b for b, c in pairs}
    helpers = {}
    for h in multi('--helper'):
        try:
            helpers[h] = build(cand, h, callmap, helpers)
            s, e, _, _ = find_fn(cand, h)
            lint(f'辅助函数 {h}', cand[s:e])
        except Unsupported as x:
            fail(f'辅助函数 {h} 无法解析，不能证明对等：{x}')
    for bname, cname in pairs:
        try:
            b = build(base, bname, {}, {})
            c = build(cand, cname, callmap, helpers)
        except Unsupported as x:
            fail(f'{bname}: 无法解析，不能证明对等：{x}')
            continue
        s, e, _, _ = find_fn(cand, cname)
        lint(cname, cand[s:e])
        need(b['ptypes'] == c['ptypes'], f'{bname}: 形参类型序列一致 {b["ptypes"]}')
        tb, tc = canon(b['ret']), canon(c['ret'])
        if tb == tc:
            ok(f'{bname}: 表达式树同构（只用到乘法交换）')
        elif canon(b['ret'], True) == canon(c['ret'], True):
            fail(f'{bname}: 只有允许加法交换才同构。交换处涉及乘积时收缩结果可能不同，须改源码或给 AIR 证据。'
                 f'{first_diff(tb, tc)}')
        else:
            fail(f'{bname}: 表达式树不同。{first_diff(tb, tc)}')
        sb, sc = sites(tb), sites(tc)
        need(sb == sc, f'{bname}: 收缩机会点对等（基线 {len(sb)} 处，候选 {len(sc)} 处，'
                       f'两侧都是乘积 {sum(x[1] == "LR" for x in sb)}/{sum(x[1] == "LR" for x in sc)}）')
        need(b['shared'] == c['shared'],
             f'{bname}: 多次使用的中间值对等（基线 {sorted(b["shared"].values())}，候选 {sorted(c["shared"].values())}）')
        cb, cc = calls(tb), calls(tc)
        need(cb == cc, f'{bname}: 内建与函数调用计数对等 {dict(sorted(cb.items()))}' +
             ('' if cb == cc else f' ≠ {dict(sorted(cc.items()))}'))
        lits = lambda t: Counter(n[1] for n in walk(t) if n[0] == 'lit')
        need(lits(tb) == lits(tc), f'{bname}: 常量按 FP32 位型逐个相同（{sum(lits(tb).values())} 个）')


def cmd_outside(args):
    multi = lambda k: [args[i + 1] for i, a in enumerate(args) if a == k]
    base = Path(multi('--base')[0]).read_text()
    cand = Path(multi('--cand')[0]).read_text()

    def strip(text, names):
        spans = []
        for n in names:
            s, e, _, _ = find_fn(text, n)
            # 定义前紧邻的注释行（补丁标记）归入定义范围。
            while True:
                head = text[:s].rstrip('\n')
                ls = head.rfind('\n') + 1
                if s > 0 and head[ls:].lstrip().startswith('//') and text[ls:s].count('\n') == 1:
                    s = ls
                else:
                    break
            spans.append((s, e))
        out, pos = [], 0
        for s, e in sorted(spans):
            if s < pos:
                raise Unsupported('函数范围重叠')
            out.append(text[pos:s])
            pos = e
        out.append(text[pos:])
        return '\0'.join(out)

    try:
        names = multi('--fn')
        need(strip(base, names) == strip(cand, names), f'{names} 定义之外逐字相同')
        for n in names:
            need(base.count(n + '(') == cand.count(n + '('), f'{n}( 出现次数不变（{base.count(n + "(")}）')
        for key in ('tracer.intersect(', 'g.sun.w', 'g.climate.x', 'g.atmosphere.x', '.sample(', 'dfdx(', 'dfdy(', 'fwidth('):
            need(base.count(key) == cand.count(key), f'{key} 计数不变（{base.count(key)}）')
    except Unsupported as x:
        fail(f'无法界定函数范围：{x}')


def cmd_special(args):
    opt = lambda k: Path(args[args.index(k) + 1]).read_text()
    day, clear = opt('--daylight'), opt('--clear-dusk')
    want = day.replace('g.sun.w', '0.24f').replace('g.climate.x', '0.0f').replace('g.atmosphere.x', '0.0f')
    need(clear == want, 'clear_dusk == daylight 经三处常量替换（pipeline.rs 测试不变量）')


# ───────────────────────── 4 封印链 ─────────────────────────

REQUIRED = ['B0', 'B1', 'B2', 'C0', 'C1', 'C2', 'C3', 'C4']
STATUS = {'sealed', 'pending', 'failed'}


def seal_of(stage, seals):
    body = dict(id=stage['id'], inputs=sorted(seals[i] for i in stage.get('inputs', [])),
                artifacts=sorted([a['role'], a['sha256']] for a in stage.get('artifacts', [])),
                tool=stage.get('tool', {}), params=stage.get('params', {}))
    return sha(json.dumps(body, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode())


def cmd_trace(args):
    t = json.loads(Path(args[0]).read_text())
    roots = {k: Path(v) for k, v in t.get('roots', {}).items()}
    stages = {s['id']: s for s in t.get('stages', [])}
    need(len(stages) == len(t.get('stages', [])), '阶段编号唯一')
    for r in REQUIRED:
        need(r in stages, f'必备阶段 {r} 已登记')
    seals, done, order = {}, set(), []
    while len(done) < len(stages):
        ready = [s for s in stages.values() if s['id'] not in done and all(i in done for i in s.get('inputs', []))]
        if not ready:
            fail(f'阶段依赖成环或引用了未登记阶段：{sorted(set(stages) - done)}')
            return
        for s in ready:
            for i in s.get('inputs', []):
                if stages[i].get('status') != 'sealed' and s.get('status') == 'sealed':
                    fail(f'{s["id"]} 已封印，但上游 {i} 状态为 {stages[i].get("status")}')
            seals[s['id']] = seal_of(s, seals)
            done.add(s['id'])
            order.append(s['id'])
    for sid in order:
        s = stages[sid]
        st = s.get('status')
        need(st in STATUS, f'{sid}: 状态 {st!r} 合法')
        roles = [a['role'] for a in s.get('artifacts', [])]
        need(len(set(roles)) == len(roles), f'{sid}: 产物角色唯一')
        for a in s.get('artifacts', []):
            root, _, rel = a['path'].partition(':')
            if not need(root in roots and safe_rel(rel), f'{sid}/{a["role"]}: 路径 {a["path"]} 以登记的根为前缀'):
                continue
            p = roots[root] / rel
            if not p.is_file():
                fail(f'{sid}/{a["role"]}: 断链 {a["path"]}')
                continue
            b = p.read_bytes()
            need(sha(b) == a['sha256'], f'{sid}/{a["role"]}: 哈希一致')
            if 'semanticSha256' in a:
                need(spv_scan(b)['semantic'] == a['semanticSha256'], f'{sid}/{a["role"]}: 语义哈希一致')
        if st == 'sealed':
            need(s.get('seal') == seals[sid], f'{sid}: 封印与上游封印、产物、工具、参数重算一致')
        else:
            need(bool(s.get('owner')) and bool(s.get('reason')), f'{sid}: 未封印阶段写明负责人与原因（{st}）')
            need(s.get('seal') is None, f'{sid}: 未封印阶段不带封印值')
    last = [sid for sid in order if not any(sid in x.get('inputs', []) for x in stages.values())]
    sealed_tip = [sid for sid in ('C4',) if stages.get(sid, {}).get('status') == 'sealed']
    if sealed_tip:
        need(t.get('traceId') == seals['C4'], 'traceId 等于 C4 的封印')
    info(f'末端阶段 {last}，拓扑序 {order}')
    for sid in order:
        if stages[sid].get('status') != 'sealed':
            warn(f'{sid}: {stages[sid].get("status")}，负责人 {stages[sid].get("owner")}。不得报告为已通过')


def main(argv):
    cmds = dict(manifest=cmd_manifest, spv=cmd_spv, tree=cmd_tree, outside=cmd_outside,
                special=cmd_special, trace=cmd_trace)
    if len(argv) < 3 or argv[1] not in cmds:
        print(__doc__)
        return 2
    cmds[argv[1]](argv[2:])
    print(f'SUMMARY FAIL {len(FAILS)} WARN {len(WARNS)}')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
