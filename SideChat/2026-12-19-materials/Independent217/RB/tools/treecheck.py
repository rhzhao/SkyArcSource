"""Independent217 · RB · 运算树比对（草案，未运行）。

用途：证明 Rust-GPU 生成的 packet / swell 与基线 Naga MSL 是同一棵 FP32 运算树。
比旧 RB patch.py 的文本规范化（_norm）和 RF canon() 更严格：
  * 解析成表达式树，局部变量全部代入，参数按位置编号；
  * 常数按 FP32 位模式比较（'0.44' 与 '0.439999997615814208984375' 视为同一常数）；
  * 只对 IEEE 精确可交换的运算做规范化：二元 + 与 *、dot 的两个实参，以及
    “负号作用于字面量”。不展开结合律（(a+b)+c 与 a+(b+c) 视为不同树）；
  * 被调函数名参与比较（只把 metal:: 前缀和生成物的 crate/模块前缀剥掉），避免 RF canon()
    把 packet 与 swell 归一成同名（RN 反例 3）。
  * 出现 fma( / fast:: / powr / precise:: / half 即拒绝。

CLI:  python3 -I treecheck.py BASE.metal GEN.metal
退出码 0 = 两函数逐树相同；1 = 不同（打印首个分歧路径）；2 = 输入不合规。
"""
import re
import struct
import sys

FORBIDDEN = ('fma(', 'fast::', 'powr', 'precise::', 'half')
TOKEN = re.compile(r'\s*(?:(\d+\.\d*(?:[eE][-+]?\d+)?f?|\d+(?:[eE][-+]?\d+)?f?)|([A-Za-z_][\w]*(?:::[A-Za-z_]\w*)*)|(.))')

BASE_FN = r'^metal::float3 {name}\(\n(?P<params>.*?)\n\) \{{\n(?P<body>.*?)\n\}}'
GEN_FN = (r'static __attribute__\(\(noinline\)\)\nfloat3 (?P<fname>\w*?{name})\((?P<params>[^)]*)\)\n'
          r'\{{\n(?P<body>.*?)\n\}}\n')


def f32bits(text):
    return struct.unpack('<I', struct.pack('<f', float(text.rstrip('f'))))[0]


def tokens(src):
    out, pos = [], 0
    while pos < len(src):
        m = TOKEN.match(src, pos)
        if not m or m.end() == pos:
            if src[pos:].strip() == '':
                break
            raise ValueError(f'无法分词: {src[pos:pos + 30]!r}')
        num, ident, punct = m.groups()
        if num is not None:
            out.append(('num', num))
        elif ident is not None:
            out.append(('id', ident))
        elif punct is not None and not punct.isspace():
            out.append(('p', punct))
        pos = m.end()
    return out


class Parser:
    def __init__(self, toks):
        self.t, self.i = toks, 0

    def peek(self, k=0):
        return self.t[self.i + k] if self.i + k < len(self.t) else ('eof', '')

    def take(self, kind=None, val=None):
        tok = self.peek()
        if (kind and tok[0] != kind) or (val and tok[1] != val):
            raise ValueError(f'期望 {kind} {val}，实得 {tok}')
        self.i += 1
        return tok

    def expr(self):
        a = self.term()
        while self.peek() in (('p', '+'), ('p', '-')):
            op = self.take()[1]
            a = ('bin', op, a, self.term())
        return a

    def term(self):
        a = self.unary()
        while self.peek() in (('p', '*'), ('p', '/')):
            op = self.take()[1]
            a = ('bin', op, a, self.unary())
        return a

    def unary(self):
        if self.peek() == ('p', '-'):
            self.take()
            return ('neg', self.unary())
        return self.postfix()

    def postfix(self):
        a = self.primary()
        while self.peek() == ('p', '.'):
            self.take()
            a = ('swz', a, self.take('id')[1])
        return a

    def primary(self):
        tok = self.peek()
        if tok == ('p', '('):
            self.take()
            a = self.expr()
            self.take('p', ')')
            return a
        if tok[0] == 'num':
            self.take()
            return ('num', f32bits(tok[1]))
        if tok[0] == 'id':
            self.take()
            if self.peek() == ('p', '('):
                self.take()
                args = []
                if self.peek() != ('p', ')'):
                    args.append(self.expr())
                    while self.peek() == ('p', ','):
                        self.take()
                        args.append(self.expr())
                self.take('p', ')')
                return ('call', tok[1], tuple(args))
            return ('var', tok[1])
        raise ValueError(f'意外记号 {tok}')


def fname(name):
    name = name.split('::')[-1]
    for base in ('packet', 'swell'):
        if name == base or name.endswith('_' + base):
            return base
    return name


def build(params, body):
    env = {p: ('param', i) for i, p in enumerate(params)}
    ret = None
    for stmt in [s.strip() for s in body.split(';') if s.strip()]:
        if any(f in stmt for f in FORBIDDEN):
            raise ValueError(f'出现禁用记号: {stmt[:60]}')
        toks = tokens(stmt)
        if toks[0] == ('id', 'return'):
            ret = Parser(toks[1:]).expr()
            continue
        # <type> <name> = <expr>
        if len(toks) < 4 or toks[2] != ('p', '='):
            raise ValueError(f'不支持的语句: {stmt[:60]}')
        env[toks[1][1]] = Parser(toks[3:]).expr()
    if ret is None:
        raise ValueError('缺少 return')

    def sub(n):
        k = n[0]
        if k == 'var':
            if n[1] not in env:
                raise ValueError(f'未定义变量 {n[1]}')
            return sub(env[n[1]]) if env[n[1]][0] != 'param' else env[n[1]]
        if k == 'bin':
            return ('bin', n[1], sub(n[2]), sub(n[3]))
        if k == 'neg':
            return ('neg', sub(n[1]))
        if k == 'swz':
            return ('swz', sub(n[1]), n[2])
        if k == 'call':
            return ('call', fname(n[1]), tuple(sub(a) for a in n[2]))
        return n
    return sub(ret)


def canon(n):
    k = n[0]
    if k == 'neg':
        a = canon(n[1])
        if a[0] == 'num':
            return ('num', a[1] ^ 0x80000000)
        return ('neg', a)
    if k == 'bin':
        a, b = canon(n[2]), canon(n[3])
        if n[1] in '+*' and repr(b) < repr(a):
            a, b = b, a
        return ('bin', n[1], a, b)
    if k == 'swz':
        return ('swz', canon(n[1]), n[2])
    if k == 'call':
        args = tuple(canon(a) for a in n[2])
        if n[1] == 'dot' and repr(args[1]) < repr(args[0]):
            args = (args[1], args[0])
        return ('call', n[1], args)
    return n


def first_diff(a, b, path='root'):
    if type(a) is not type(b):
        return path, a, b
    if isinstance(a, tuple):
        if len(a) != len(b):
            return path, a, b
        for i, (x, y) in enumerate(zip(a, b)):
            d = first_diff(x, y, f'{path}/{i}')
            if d:
                return d
        return None
    return None if a == b else (path, a, b)


def count_ops(n, acc=None):
    acc = {} if acc is None else acc
    if isinstance(n, tuple) and n and isinstance(n[0], str):
        key = n[0] if n[0] not in ('bin', 'call') else f'{n[0]}:{n[1]}'
        acc[key] = acc.get(key, 0) + 1
        for c in n[1:]:
            if isinstance(c, tuple):
                if c and isinstance(c[0], str):
                    count_ops(c, acc)
                else:
                    for x in c:
                        count_ops(x, acc)
    return acc


def base_fn(src, name):
    ms = list(re.finditer(BASE_FN.format(name=name), src, re.S | re.M))
    if len(ms) != 1:
        raise ValueError(f'基线 {name} 定义应唯一，实得 {len(ms)}')
    params = re.findall(r'^\s+[\w:]+ (\w+),?$', ms[0].group('params'), re.M)
    return build(params, ms[0].group('body'))


def gen_fn(src, name):
    ms = list(re.finditer(GEN_FN.format(name=name), src, re.S))
    if len(ms) != 1:
        raise ValueError(f'生成物 {name} 定义应唯一，实得 {len(ms)}')
    params = [p.split()[-1] for p in ms[0].group('params').split(',')]
    return build(params, ms[0].group('body'))


def compare(base_src, gen_src):
    """返回 (ok, 报告行列表)。"""
    rows, ok = [], True
    for name in ('packet', 'swell'):
        a, b = canon(base_fn(base_src, name)), canon(gen_fn(gen_src, name))
        d = first_diff(a, b)
        ca, cb = count_ops(a), count_ops(b)
        rows.append(f'{name}: {"SAME" if d is None else "DIFF"}  ops_base={sorted(ca.items())}')
        if ca != cb:
            rows.append(f'  ops_gen ={sorted(cb.items())}')
        if d:
            ok = False
            rows.append(f'  首个分歧 {d[0]}\n    base={d[1]!r:.300}\n    gen ={d[2]!r:.300}')
    return ok, rows


if __name__ == '__main__':
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(2)
    try:
        ok, rows = compare(open(sys.argv[1]).read(), open(sys.argv[2]).read())
    except ValueError as e:
        print('INPUT', e)
        sys.exit(2)
    print('\n'.join(rows))
    sys.exit(0 if ok else 1)
