"""AIR checks, two groups that pass or fail on their own. Replaces r2/air.py. No GPU.
  python3 -B air.py resolve|forward             reads the AIR text the main thread already made in r2/tmp/air (digests locked). Compiles nothing.
  python3 -B air.py resolve|forward --compile   MAIN THREAD only: compiles that group again into fix2/tmp/air, five at a time.
  python3 -B air.py selftest                    planted faults in the recorded text must be found. Compiles nothing.

resolve  store (raster) and x2_resolve60*, one row per arm:   base = original D, a control   r1 = X1   r2 = X2
forward  facade_fs without deferral:                          F, XI0 = controls              XI = R1 simplification   XI2 = R2 simplification
Controls keep F's four implicit compares on purpose. The "no implicit compare" rule is for the candidates only."""
import ast, hashlib, importlib.util, json, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.dont_write_bytecode = True
if not __debug__: raise RuntimeError('assertions required')
H = Path(__file__).resolve().parent; R = H.parent/'r2'
def load(name, path):
    s = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
G = load('xr2_gen', R/'gen.py'); old = load('xr2_air', R/'air.py')        # the parser of r2 is unchanged, only its verdicts were wrong
PERIOD = {'daylight': '', 'clear_dusk': '_clear_dusk'}
def sources(group, p):
    s = PERIOD[p]; base = (R/'host' if s else G.A)/f'pilot231{s}.metal'
    if group == 'resolve': return dict(base=base, r1=(R/'host' if s else G.A)/f'xresolve_r1{s}.metal', r2=R/f'host/xresolve_r2{s}.metal')
    return dict(base=base, **{k: R/f'forward/{d}/{p}.metal' for k, d in (('XI', 'r1'), ('XI2', 'r2'), ('XI0', 'null'))})
def need(ok, *why):
    if not ok: raise AssertionError(' '.join(map(str, why)))

# ---- what an entry point can reach
def short(n):
    m = re.match(r'_Z(\d+)(.*)', n); return m[2][:int(m[1])] if m else n
def reach(o, root):
    seen, todo = {}, [root]
    while todo:
        n = todo.pop()
        if n in seen or n not in o: continue
        seen[n] = o[n]; todo += re.findall(r'call [^@\n]*@([\w.]+)\(', o[n])
    return seen
def derivatives(fns):
    """(function, operation, operand) of every derivative"""
    return sorted((short(n), m[1], m[2]) for n, t in fns.items() for m in re.finditer(r'call [^@\n]*@air\.(dfdx|dfdy|fwidth)[\w.]*\(<?[^%\n]*(%\w+)\)', t))
def rays(fns):
    c = {short(n): len(re.findall(r'call [^@\n]*@air\.(?:intersect|reset)\w*', t)) for n, t in fns.items()}
    return {k: v for k, v in sorted(c.items()) if v}
def exactly_three(d, root, why):
    """dfdx, dfdy and fwidth of one value, and that value is stage input 3, `local`"""
    need([x[1] for x in d] == ['dfdx', 'dfdy', 'fwidth'] and {(x[0], x[2]) for x in d} == {(root, '%3')}, why, d)

# ---- which calls a facade can never make. Entry facade_fs always passes part = 3.5.
def kleene(e):
    """Value of a condition when only s_22.part is known: True, False or None (depends on more)."""
    if isinstance(e, ast.BoolOp):
        v = [kleene(x) for x in e.values]; stop = isinstance(e.op, ast.Or)
        return stop if stop in v else None if None in v else not stop
    if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.Not):
        v = kleene(e.operand); return None if v is None else not v
    if isinstance(e, ast.Name) and e.id == 'base_5': return False
    if isinstance(e, ast.Compare) and len(e.ops) == 1 and ast.dump(e.left) == ast.dump(ast.parse('s_22.part', mode='eval').body) and isinstance(e.comparators[0], ast.Constant):
        b = e.comparators[0].value; return {ast.Lt: 3.5 < b, ast.GtE: 3.5 >= b, ast.Gt: 3.5 > b, ast.LtE: 3.5 <= b, ast.Eq: 3.5 == b}[type(e.ops[0])]
ENTRY = dict(f1_landscape=('facade_fs', r'\n    (\w+)\.part = 3\.5;\n    Surface (\w+) = \1;\n    metal::float4 \w+ = f1_landscape\(\2, '),
             x2_landscape=('x2_resolve60', r'\n    const Surface s = \{ .*, 3\.5, metal::float2\(0\.0\) \};\n    return facade_fsOutput \{ X2_LIGHT\(s, '))
def dead(F, name, top='f1_landscape'):
    """Every call of `name` below the landscape function sits behind a condition that part = 3.5 makes false."""
    land = F[slice(*G.body(F, top))]; stage, form = ENTRY[top]
    if land.count('bool base_5 = s_22.part < 0.5;') != 1 or not re.search(form, G.piece(F, f'fragment facade_fsOutput {stage}(', '\n}\n')): return False
    fns = {m[1]: F[slice(*G.body(F, m[1]))] for m in G.FN.finditer(F)}; seen, todo = set(), [top]
    while todo:
        n = todo.pop()
        if n in seen: continue
        seen.add(n); todo += [w for w in re.findall(r'\b(\w+)\(', fns[n]) if w in fns]
        if n != top and n != name and re.search(rf'\b{name}\(', fns[n]): return False
    calls = [land.rfind('\n', 0, m.start()) + 1 for m in re.finditer(rf'\b{name}\(', land)]
    word = lambda c: ast.parse(re.sub(r'!(?!=)', ' not ', c.replace('&&', ' and ').replace('||', ' or ')).strip(), mode='eval').body
    return bool(calls) and all(any(kleene(word(c)) is (not taken) for c, taken in G.path(land, at)) for at in calls)

# ---- the two groups
def resolve(p, L, F):
    st = reach(L['base'], 'x2_store60'); exactly_three(derivatives(st), 'x2_store60', 'store derivatives')
    f = {k: reach(L[k], e) for k, e in (('base', 'x2_resolve60'), ('r1', 'x2_resolve60_r1'), ('r2', 'x2_resolve60_r2'))}
    q = dict(store=old.audit(L['base'], 'x2_store60'), **{k: old.audit(L[k], e) for k, e in (('base', 'x2_resolve60'), ('r1', 'x2_resolve60_r1'), ('r2', 'x2_resolve60_r2'))})
    need('x2_screen' in L['r2'], 'vertex entry')
    d = derivatives(f['base']); need([x[:2] for x in d] == [('hills', 'fwidth')] and dead(F, 'hills', 'x2_landscape'), 'base resolve derivatives', d)
    need(q['base']['implicit_level'] == 4, 'base is not the original D')
    for k in ('r1', 'r2'):
        need(not derivatives(f[k]) and q[k]['derivatives'] == 0, k, 'derivative in resolve')
        need(q[k]['implicit_level'] == 0, k, 'implicit compare'); need(q[k]['implicit_texture_lod'] == 0, k, 'implicit texture level')
        need(q[k]['discards'] == 0, k, 'discard'); need(q[k]['depth_compares'] == 4 and q[k]['texture_samples'] > 0, k, 'reads')
    return q, f, ('base', 'r1', 'r2')
def forward(p, L, F):
    f = {('F' if k == 'base' else k): reach(o, 'facade_fs') for k, o in L.items()}
    q = {('F' if k == 'base' else k): old.audit(o, 'facade_fs') for k, o in L.items()}
    for k in ('F', 'XI0'):
        d = derivatives(f[k]); live = [x for x in d if x[0] == 'f1_landscape']
        need([x[1] for x in live] == ['dfdx', 'dfdy', 'fwidth'] and len({x[2] for x in live}) == 1, k, 'live derivatives', d)
        need([x[:2] for x in d if x not in live] == [('hills', 'fwidth')] and dead(F, 'hills'), k, 'extra derivative is not provably dead', d)
        need(q[k]['implicit_level'] == 4, k, 'control changed')
    need(q['F'] == q['XI0'], 'null control differs from F')
    for k in ('XI', 'XI2'):
        exactly_three(derivatives(f[k]), 'facade_fs', k + ' derivatives')      # the same three on the same input as the deferred store
        need(q[k]['implicit_level'] == 0, k, 'implicit compare'); need(q[k]['implicit_texture_lod'] == 0, k, 'implicit texture level')
        need(q[k]['discards'] == 0, k, 'discard'); need(q[k]['depth_compares'] == 4 and q[k]['texture_samples'] > 0, k, 'reads')
    return q, f, ('F', 'XI', 'XI2')
def check(group, p, L, F):
    q, f, (full, one, two) = (resolve if group == 'resolve' else forward)(p, L, F)
    a, b, c = (rays(f[k]) for k in (full, one, two))
    need(b == c, 'ray lost between R1 and R2', b, c)
    need(all(a.get(n) == v for n, v in b.items()), 'ray differs from F', a, b)
    for n in set(a) - set(b): need(dead(F, n, 'x2_landscape' if group == 'resolve' else 'f1_landscape'), 'ray source gone but not provably dead', n)
    need(q[one]['fog_calls'] == 10 and q[two]['fog_calls'] <= 1, 'one fog exit')
    grow = q[two]['air_lines'] - q[one]['air_lines']
    return dict(arms=q, rays=c, dead_in_a_facade=sorted({x[0] for x in derivatives(f[full])} - {'f1_landscape'} | set(a) - set(b)),
                size=dict(rule=f'{two} is smaller than {one}', met=grow < 0, lines=grow, x2_glass_copy=sum(t.count('\n')+1 for n, t in f[two].items() if short(n) == 'x2_glass')))

def recorded(group, p):
    lock, L = json.loads((H/'air-inputs.json').read_text()), {}
    for k, src in sources(group, p).items():
        b = (R/f'tmp/air/{p}-{k}.ll').read_bytes(); n = f'{p}-{k}.ll'
        need(hashlib.sha256(b).hexdigest() == lock[n]['air'], n, 'is not the recorded file')
        need(hashlib.sha256(src.read_bytes()).hexdigest() == lock[n]['source'], n, 'source changed since')
        t = b.decode(); need(f'source_filename = "{src}"' in t, n, 'was made from another file'); L[k] = old.functions(t)
    return L
def compiled(group):
    T = H/f'tmp/air/{group}'; T.mkdir(parents=True, exist_ok=True)
    def one(j):
        p, k, src = j; ll = T/f'{p}-{k}.ll'
        r = subprocess.run(['xcrun', '-sdk', 'macosx', 'metal', '-w', '-S', '-emit-llvm', '-o', str(ll), str(src)], capture_output=True, text=True)
        need(r.returncode == 0, p, k, r.stderr[-1500:]); return p, k, old.functions(ll.read_text())
    out = {p: {} for p in PERIOD}
    with ThreadPoolExecutor(5) as e:
        for p, k, o in e.map(one, [(p, k, s) for p in PERIOD for k, s in sources(group, p).items()]): out[p][k] = o
    return out
def text(p):
    """The library of base: F, then the original deferred entries. F's text is its exact start."""
    s = (R/'host/pilot231_clear_dusk.metal').read_text() if PERIOD[p] else G.frozen('pilot231.metal')
    need(s.startswith(G.frozen(f'bench219/F/{p}.metal')), 'pilot does not start with F'); return s
def selftest():
    p = 'daylight'; F = text(p); L = {g: recorded(g, p) for g in ('resolve', 'forward')}
    for g in L: check(g, p, L[g], F)
    def swap(o, fn, a, b):
        n = next(n for n in o if short(n) == fn); need(a in o[n], 'fault text', fn, a[:50]); return {**o, n: o[n].replace(a, b, 1)}
    add = '\n  %99999 = tail call fast <3 x float> @air.fwidth.v3f32(<3 x float> %3) #62\n'
    flag = lambda o: next(short(n) for n, t in reach(o, 'facade_fs' if 'facade_fs' in o else 'x2_resolve60_r2').items() if 'call' in t and '@air.sample_compare_depth_2d' in t)
    def implicit(o):
        fn = flag(o); n = next(n for n in o if short(n) == fn); l = next(l for l in o[n].splitlines() if 'call' in l and '@air.sample_compare_depth_2d' in l)
        return swap(o, fn, l, l.replace('zeroinitializer, i1 true', 'zeroinitializer, i1 false'))
    f, r = L['forward'], L['resolve']; hill = '    if ((base_5 && (dist_16 >= 5180.0)) && !(airport_2)) {'
    unguard = lambda top: G.edit(F, top, lambda t: G.once(t, hill, hill.replace('base_5', 'true')))
    cases = [('forward', {**f, 'XI': swap(f['XI'], 'facade_fs', '@air.fwidth', '@air.dfdx')}, F, 'XI derivatives'),
             ('forward', {**f, 'XI2': swap(f['XI2'], 'fog', '\n', add)}, F, 'XI2 derivatives'),
             ('forward', {**f, 'XI2': swap(f['XI2'], 'facade_fs', '@air.dfdy.v3f32(<3 x float> %3)', '@air.dfdy.v3f32(<3 x float> %0)')}, F, 'XI2 derivatives'),
             ('forward', {**f, 'base': swap(f['base'], 'fog', '\n', add)}, F, 'F extra derivative'),
             ('forward', {**f, 'XI': implicit(f['XI'])}, F, 'XI implicit compare'),
             ('forward', {**f, 'XI0': f['XI']}, F, 'XI0 live derivatives'),
             ('forward', {**f, 'XI2': swap(f['XI2'], 'building_eclipse', '@air.intersect', '@air.gone')}, F, 'ray lost'),
             ('forward', f, unguard('f1_landscape'), 'F extra derivative'),
             ('resolve', r, unguard('x2_landscape'), 'base resolve derivatives'),
             ('resolve', {**r, 'r2': swap(r['r2'], 'fog', '\n', add)}, F, 'r2 derivative in resolve'),
             ('resolve', {**r, 'r2': implicit(r['r2'])}, F, 'r2 implicit compare'),
             ('resolve', {**r, 'base': swap(r['base'], 'x2_store60', '@air.fwidth', '@air.gone')}, F, 'store derivatives'),
             ('resolve', {**r, 'r2': swap(r['r2'], 'building_eclipse', '@air.intersect', '@air.gone')}, F, 'ray lost')]
    for i, (g, l, t, why) in enumerate(cases):
        try: check(g, p, l, t)
        except AssertionError as e: need(str(e).startswith(why), 'wrong reason', i, why, '|', str(e)[:200]); continue
        raise SystemExit(f'missed fault {i}: {why}')
    print('air selftest ok', len(cases), 'faults')
if __name__ == '__main__':
    a = sys.argv[1:]; need(a in (['selftest'], ['resolve'], ['forward'], ['resolve', '--compile'], ['forward', '--compile']), __doc__)
    if a == ['selftest']: selftest(); raise SystemExit
    g = a[0]; fresh = len(a) == 2; L = compiled(g) if fresh else {p: recorded(g, p) for p in PERIOD}
    out = dict(group=g, input='compiled now' if fresh else 'recorded in r2/tmp/air', periods={p: check(g, p, L[p], text(p)) for p in PERIOD})
    (H/f'air-{g}{"-compiled" if fresh else ""}.json').write_text(json.dumps(out, indent=1) + '\n')
    for p, v in out['periods'].items():
        print(p, 'ok', 'dead in a facade:', v['dead_in_a_facade'], '| size claim', v['size'])
    print('air', g, 'ok')
