#!/usr/bin/env python3
"""semcheck · JM-R2-02 的离线试作：内联边界、记号守恒、跨求交活跃量代理。只出报告，不判 FAIL。

    python3 -B semcheck.py <A1 目录> <候选目录> [split|on] [--json 报告]

三项都是语法级近似，逐项写明能说明什么：
  内联边界  新增函数没有标 always_inline 时，编译器是否内联不可知，常量传播和乘加结合的边界可能变。
  记号守恒  被改函数在 A 里的运算符、数字字面量、metal:: 调用，在候选的“被改 + 新增”函数里是否都还在。
            有消失的记号，说明 A 的某段运算在候选里没有了。这是 split 等价的必要条件，不是证明。
  活跃量    每个求交调用点之前声明、之后还被引用的局部量宽度之和。按词法位置算，不看控制流，只能比大小趋势。
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import msl219 as m  # noqa: E402

_TOK = re.compile(r'metal::\w+|[A-Za-z_]\w*|\d+\.\d*(?:[eE][-+]?\d+)?[fu]?|\.\d+f?|\d+[uf]?|<=|>=|==|!=|&&|\|\||[-+*/%<>!?]')
_DECL = re.compile(r'(?:^|[;{}(,])\s*(?:const\s+|constant\s+)?((?:metal::)?[A-Za-z_]\w*)(?:<[^;{}()]*>)?\s*&?\s+([A-Za-z_]\w*)\s*(?=[=;\[,)])')
_NOT_TYPE = {'return', 'else', 'case', 'goto', 'using', 'typedef', 'namespace', 'new', 'delete', 'if', 'while', 'for', 'do', 'switch'}
_WIDTH = {'float': 1, 'uint': 1, 'int': 1, 'bool': 1, 'half': 1}


def width(tp, structs, seen=()):
    tp = tp.replace('metal::', '')
    if tp in _WIDTH:
        return _WIDTH[tp]
    mm = re.fullmatch(r'(?:float|half|uint|int|bool)(\d)(?:x(\d))?', tp)
    if mm:
        return int(mm.group(1)) * int(mm.group(2) or 1)
    if tp in structs and tp not in seen:
        total = 0
        for member in structs[tp].members():
            d = _DECL.match(';' + member + ';')
            total += width(d.group(1), structs, seen + (tp,)) if d else 0
        return total
    return 0


def tokens(fn):
    body = fn.body_code
    return Counter(x for x in _TOK.findall(body) if x.startswith('metal::') or not (x[0].isalpha() or x[0] == '_'))


def live_sites(an, name):
    """[(行号, 被调, 活跃标量数, [变量…])]，针对会走到求交核的调用点和直接求交点。"""
    b, u = an.bodies[name], an.unit
    f = u.fns[name]
    t = b.t
    decls = [(d.start(2), d.group(1), d.group(2)) for d in _DECL.finditer(';' + u.m[f.popen + 1:f.pclose] + ';')]
    decls = [(-1, tp, nm) for _, tp, nm in decls if tp not in _NOT_TYPE]
    decls += [(d.start(2), d.group(1), d.group(2)) for d in _DECL.finditer(t) if d.group(1) not in _NOT_TYPE]
    sites = [(pos, callee) for callee, _, pos in b.calls if any(k[0] == 'ray' for k in an.profile(callee))]
    sites += [(pos, kind) for cat, kind, _, pos in b.ops if cat == 'ray' and kind.endswith('.intersect')]
    out = []
    for pos, callee in sorted(sites):
        end = t.find(';', pos) + 1 or len(t)
        rest = t[end:]
        live = {}
        for dpos, tp, nm in decls:
            if dpos < pos and nm not in live and re.search(r'(?<![\w.])%s(?!\w)' % re.escape(nm), rest):
                live[nm] = width(tp, u.structs)
        out.append((u.src.count('\n', 0, f.open + 1 + pos) + 1, callee, sum(live.values()), sorted(live)))
    return out


def analyse(base, cand, mode, lib):
    A, B = m.Analysis(base), m.Analysis(cand)
    ua, ub = A.unit, B.unit
    changed = [n for n in ua.fns if n in ub.fns and m.norm(ua.fns[n].code) != m.norm(ub.fns[n].code)]
    added = [n for n in ub.fns if n not in ua.fns]
    rep = {'lib': lib, 'mode': mode, 'changed': changed, 'added': added, 'inline': [], 'tokens': {}, 'live': []}
    for n in added:
        head = ub.fns[n].ret
        forced = 'always_inline' in head
        sites = sum(c[0] == n for b in B.bodies.values() for c in b.calls)
        rep['inline'].append({'fn': n, 'always_inline': forced, 'inline_kw': bool(re.search(r'\binline\b', head)), 'noinline': 'noinline' in head,
                              'call_sites': sites, 'reaches_ray': any(k[0] == 'ray' for k in B.profile(n))})
    ta = sum((tokens(ua.fns[n]) for n in changed), Counter())
    tb = sum((tokens(ub.fns[n]) for n in changed + added), Counter())
    lost, extra = ta - tb, tb - ta
    clone = [n for n in ua.fns if extra and tokens(ua.fns[n]) == extra]
    rep['tokens'] = {'a_total': sum(ta.values()), 'cand_total': sum(tb.values()), 'lost': dict(lost.most_common(12)), 'lost_total': sum(lost.values()),
                     'extra_total': sum(extra.values()), 'extra_top': dict(extra.most_common(8)), 'extra_equals_clone_of': clone}
    for n in changed + added:
        sa = live_sites(A, n) if n in ua.fns else []
        sb = live_sites(B, n)
        if sa or sb:
            rep['live'].append({'fn': n, 'a_sites': len(sa), 'a_max': max((s[2] for s in sa), default=0), 'a_sum': sum(s[2] for s in sa),
                                'cand_sites': len(sb), 'cand_max': max((s[2] for s in sb), default=0), 'cand_sum': sum(s[2] for s in sb)})
    return rep


def render(rep):
    out = ['SEM %s · 模式 %s · 被改 %s · 新增 %s' % (rep['lib'], rep['mode'], rep['changed'], rep['added'])]
    for x in rep['inline']:
        if not x['always_inline']:
            out.append('SEM 内联边界 %s：未标 always_inline（inline=%s noinline=%s），调用点 %d 处，%s求交。是否内联由编译器决定，未验' % (
                x['fn'], x['inline_kw'], x['noinline'], x['call_sites'], '可达' if x['reaches_ray'] else '不达'))
    t = rep['tokens']
    if t['lost_total']:
        out.append('SEM 记号消失 %d 个（A 被改函数共 %d 个记号）：%s%s' % (t['lost_total'], t['a_total'], t['lost'],
                   '。split 下这说明不是纯搬移' if rep['mode'] == 'split' else ''))
    else:
        out.append('SEM 记号守恒：A 被改函数的 %d 个运算记号在候选里都还在' % t['a_total'])
    if t['extra_total']:
        out.append('SEM 记号新增 %d 个%s：%s' % (t['extra_total'], '，恰好等于 A 中 %s 的整份克隆' % t['extra_equals_clone_of'] if t['extra_equals_clone_of'] else '', t['extra_top']))
    for x in rep['live']:
        out.append('SEM 活跃量 %s：求交点 %d → %d，单点最大 %d → %d，合计 %d → %d（词法近似）' % (
            x['fn'], x['a_sites'], x['cand_sites'], x['a_max'], x['cand_max'], x['a_sum'], x['cand_sum']))
    return '\n'.join(out)


def main(argv):
    js, rest, i = None, [], 1
    while i < len(argv):
        if argv[i] == '--json':
            js, i = argv[i + 1], i + 2
        else:
            rest.append(argv[i])
            i += 1
    if len(rest) < 2:
        print(__doc__)
        return 2
    mode = rest[2] if len(rest) > 2 else 'on'
    reps = []
    for lib in m.LIBS:
        cp = Path(rest[1]) / (lib + '.metal')
        if cp.is_file():
            reps.append(analyse(m.read(Path(rest[0]) / (lib + '.metal')), m.read(cp), mode, lib))
            print(render(reps[-1]))
    print('以上是语法级近似，只作报告。不展开宏，不知道编译器实际内联与寄存器分配，不能替代逐像素对照。')
    if js:
        Path(js).write_text(json.dumps(reps, ensure_ascii=False, indent=1), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
