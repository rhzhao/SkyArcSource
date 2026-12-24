"""Corrected native gate for D/r2. The r2 candidates are unchanged; only the scope of one count was wrong.

r2/check/native.py counted air.fast_rint in f1_landscape alone and assumed f1_forward was inlined there.
In the AIR it is a call. F's one rint inside f1_landscape is an unrelated water line; the material rint
is in f1_forward. r2 moved that one up to the caller, so f1_landscape reads 2 while the total stays 3.

Every other r2 criterion is kept as it was. The rint criterion is replaced by stricter ones:
  total     rint over everything facade_fs reaches equals F
  tag       rint(paint.w) exists once in f1_landscape + f1_forward, only its owner moved
  passed    exactly that value is the argument f1_forward receives
  forward   f1_forward equals F line by line once F's own rint is replaced by that argument
  census    every callee is called as often as in F, plus one dot product for the predicate (not witness)
r1 really has one rint too many and must be rejected, as must each edited copy in CONTROLS.

Usage: python3 -B native.py            judge the AIR r2 already produced. Reads text, compiles nothing
       python3 -B native.py --build    main thread only: compile all arms again into fix/tmp, then judge"""
import csv, hashlib, importlib.util, json, re, sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.dont_write_bytecode = True
H = Path(__file__).resolve().parent; D = H.parent; OLD = D / 'r2/check/native.py'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
assert sha(OLD) == '98bf20b9b2006da4e06a5ca241c5b34f4a513c44fba832800659eea0b1664522', 'r2 gate changed'
sp = importlib.util.spec_from_file_location('r2_native', OLD); N = importlib.util.module_from_spec(sp); sp.loader.exec_module(N)
CALL = re.compile(r'\bcall [^\n]*?@"?([\w.$]+)"?\('); RINT = 'air.fast_rint.f32'
TAG = re.compile(r'(?m)^\s*(%\d+) = [^\n]*@air\.fast_rint\.f32\(float (%\d+)\)[^\n]*\n')
SITES = [k for k in N.KEEP if k != RINT]; NULLS = ('null_ray', 'null_noise', 'null_both')

def name(k): return next((s for s in ('f1_landscape', 'f1_forward') if s in k), k)
def pick(fn, s): return next(v for k, v in fn.items() if s in k)
def census(fn):
    seen, todo, out = set(), ['facade_fs'], Counter()
    while todo:
        k = todo.pop()
        if k in seen or k not in fn: continue
        seen.add(k); c = CALL.findall(fn[k]); todo += c; out.update(map(name, c))
    return out
def tags(t):
    """(all rint calls, those whose operand is paint.w = element 3 of flattened argument 3)"""
    r = TAG.findall(t); return len(r), [a for a, b in r if re.search(r'(?m)^\s*' + b + r' = extractelement <4 x float> %3, i64 3\s*$', t)]
def canon(t, param):
    t = re.sub(r';[^\n]*', '', t[t.index('\n') + 1:]); t = re.sub(r'(?m)^(\d+):', r'%\1:', t); m = {}
    t = re.sub(re.escape(param) + r'(?!\d)', '%TAG', t)
    return [x.rstrip() for x in re.sub(r'%\d+', lambda x: m.setdefault(x[0], f'%{len(m)}r'), t).split('\n') if x.strip()]
def judge(F, X, arm):
    why = []; a, b = census(F), census(X)
    # r2 criteria, unchanged
    ch = [k for k in F.keys() | X.keys() if F.get(k) != X.get(k)]
    if not ch or not all('f1_landscape' in k or 'f1_forward' in k for k in ch): why.append('changed functions')
    fl, xl, ff, xf = pick(F, 'f1_landscape'), pick(X, 'f1_landscape'), pick(F, 'f1_forward'), pick(X, 'f1_forward')
    count = lambda t, c: len(re.findall(r'call [^\n]*?@"?[^"(\n]*' + re.escape(c), t))
    if any(count(fl, c) != count(xl, c) for c in SITES): why.append('call sites')
    # rint, over the right scope
    if a[RINT] != b[RINT]: why.append('rint total')
    (nfl, tfl), (nff, tff), (nxl, txl), (nxf, txf) = map(tags, (fl, ff, xl, xf))
    if (len(tfl), len(tff)) != (0, 1): why.append('F is not as described')
    if (len(txl), len(txf)) != (1, 0) or (nxl - 1, nxf) != (nfl, nff - 1): why.append('rint tag')
    if len(txl) == 1:
        arg = re.search(r'call %struct\.F1Surface @\w*f1_forward\w*\((.*)\)', xl)[1].split(', ')
        head = re.search(r'\((.*)\)', xf.split('\n')[0])[1]; par = re.findall(r'float noundef (%\d+)', head)[0]
        if [x.split()[-1] for x in arg if x.startswith('float noundef ')][0] != txl[0]: why.append('rint passed')
        line = TAG.search(ff)
        if canon(ff.replace(line[0], ''), line[1]) != canon(xf, par): why.append('forward body')
    if arm != 'witness':
        b.subtract(a); d = {k: v for k, v in b.items() if v}
        if d != {'air.dot.v3f32': 1}: why.append('census')
    return why
def same_shape(null, var):
    x, y = pick(null, 'f1_landscape').split('\n'), pick(var, 'f1_landscape').split('\n'); d = [p for p, q in zip(x, y) if p != q]
    return len(x) == len(y) and len(d) == 1 and 'fcmp' in d[0] and '-2.0' in d[0]

def controls(F, X, NULL):
    """Edited copies of the real AIR. Each must be rejected for the named reason."""
    def ed(where, old, new, base=X):
        k = next(k for k in base if where in k); assert old in base[k], old; return {**base, k: base[k].replace(old, new, 1)}
    l = pick(X, 'f1_landscape'); t = tags(l)[1][0]; m = next(m for m in TAG.finditer(l) if m[1] == t)
    dot = re.search(r'(?m)^[^\n]*@air\.dot\.v3f32\([^\n]*\n', l)[0]; more = lambda s: s + re.sub(r'%\d+ =', '%999999 =', s, count=1)
    one = lambda s: re.search(r'float noundef ' + s + r'(?!\d)', l)[0]
    helper = next(k for k in X if 'sample_texture_2d' in X[k] and 'f1_' not in k and k in F)
    out = {'extra rint': (ed('f1_landscape', m[0], more(m[0])), 'rint total'),
           'rint of another channel': (ed('f1_landscape', f'{m[2]} = extractelement <4 x float> %3, i64 3', f'{m[2]} = extractelement <4 x float> %3, i64 2'), 'rint tag'),
           'raw paint.w passed on': (ed('f1_landscape', one(t), 'float noundef ' + m[2]), 'rint passed'),
           'shadow ray call lost': (ed('f1_landscape', 'town_sun', 'town_gone'), 'call sites'),
           'other tag in f1_forward': (ed('f1_forward', '3.700000e+01', '3.800000e+01'), 'forward body'),
           'extra dot product': (ed('f1_landscape', dot, more(dot)), 'census'),
           'helper sample changed': (ed(helper, 'sample_texture_2d', 'sample_texture_2x'), 'changed functions')}
    res = {k: (w, judge(F, x, 'both')) for k, (x, w) in out.items()}
    res['null equals variant'] = ('null shape', [] if same_shape(X, X) else ['null shape'])
    k = next(k for k in NULL if 'f1_landscape' in k)
    res['null with a second change'] = ('null shape', [] if same_shape({**NULL, k: NULL[k].replace('3.200000e+01', '3.300000e+01', 1)}, X) else ['null shape'])
    r1 = [N.functions(D / 'r1/tmp' / (x + '.ll')) for x in ('F-daylight', 'daylight')]
    res['r1, a real extra rint'] = ('rint total', judge(*r1, 'both'))
    return {k: dict(expect=w, got=g, ok=w in g) for k, (w, g) in res.items()}
def main():
    build = sys.argv[1:] == ['--build']; assert build or not sys.argv[1:], __doc__
    T = H / 'tmp/native' if build else D / 'r2/tmp/native'; pins = json.loads((H / 'pins.json').read_text())
    if build:
        T.mkdir(parents=True, exist_ok=True); N.m.TMP = T
        with ThreadPoolExecutor(6) as p: rows = {r['arm']: r for r in p.map(N.m.arm, N.ARMS.items())}
        with open(H / 'native.csv', 'w', newline='') as f: w = csv.DictWriter(f, next(iter(rows.values()))); w.writeheader(); w.writerows(rows.values())
    else: rows = {r['arm']: r for r in csv.DictReader(open(D / 'r2/check/native.csv'))}
    assert rows.keys() == N.ARMS.keys(); bad, out = [], {}
    for k, (src, _) in N.ARMS.items():                         # the numbers belong to these exact sources
        if sha(src)[:12] != rows[k]['source']: bad.append(k + ': source')
        if sha(src) != pins['source'][k]: bad.append(k + ': pinned source')
        if not build and sha(T / (k + '.ll')) != pins['air'][k]: bad.append(k + ': pinned AIR')
    for lib in N.G.BASE:
        fn = {k: N.functions(T / f'{lib}-{k}.ll') for k in N.DIR}; row = lambda k: rows[f'{lib}-{k}']
        for k in N.DIR:
            if k == 'F': continue
            why = judge(fn['F'], fn[k], k)
            if row(k)['native_vertex'] != row('F')['native_vertex']: why.append('facade_vs')
            if k in NULLS:
                if not same_shape(fn[k], fn[k[5:]]): why.append('null shape')
                if row(k)['native_fragment'] == row(k[5:])['native_fragment']: why.append('null equals variant')
            r = {f: tags(pick(fn[k], f))[0] for f in ('f1_landscape', 'f1_forward')}; r['total'] = census(fn[k])[RINT]
            out[f'{lib}-{k}'] = dict(rint=r, fail=why); bad += [f'{lib}-{k}: {w}' for w in why]; print('BAD' if why else 'ok ', f'{lib}-{k}', r, why or '')
        for c, r in controls(fn['F'], fn['both'], fn['null_both']).items():
            out[f'{lib}/control/{c}'] = r; print('ok ' if r['ok'] else 'BAD', lib, 'control rejected:', c, r['got']); bad += [] if r['ok'] else [f'{lib} control {c}']
    (H / ('build.json' if build else 'rejudge.json')).write_text(json.dumps(dict(built=build, results=out, fail=bad), indent=1) + '\n')
    print('PASS' if not bad else 'FAIL\n' + '\n'.join(bad)); sys.exit(bool(bad))
if __name__ == '__main__': main()
