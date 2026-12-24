"""Static cross-check of cpu.py, driver.cpp and host.h. Reads text only: no compiler, no run.
cross.py      also compares with r2's checker (nothing weaker) and proves that broken texts, r2's driver among them, are refused"""
import re, sys
from pathlib import Path
sys.dont_write_bytecode = True


def check(cpu, driver, host, quiet=False):
    """Raises ValueError on the first mismatch."""
    g, count = cpu.gen, 0
    def same(what, a, b):
        nonlocal count
        if a != b:
            if isinstance(a, set): a, b = f'only left {sorted(a - b)}', f'only right {sorted(b - a)}'
            raise ValueError(f'{what}: {a} / {b}')
        count += 1
        if not quiet: print('PASS', what)
    def true(what, x): same(what, bool(x), True)
    S = cpu.SETS; loop = driver[driver.index('int main('):]
    same('driver.cpp takes exactly the sets of cpu.py', set(re.findall(r'set[=!]="(\w+)"', loop)), set(S))
    last = re.search(r'else if\(((?:set!="\w+"(?:&&)?)+)\)\{fprintf\(stderr,"unknown set\\n"\);return 2;\}', loop)
    true('any other set is still refused', last)
    own = set(re.findall(r'if\(set=="(\w+)"\)', loop)); same('each set has its own branch or is a named plain one', own | set(re.findall(r'"(\w+)"', last[1])), set(S))
    same('plain sets', set(re.findall(r'"(\w+)"', last[1])), {'glass', 'rest'})
    for want in ('atoi(v[1])', 'atoi(v[2])', 'set=v[3]', 'atoi(v[4])', 'int k=5;k<c'): true(f'argument {want}', want in loop)
    # What the driver prints against what cpu.py reads.
    keys = set(re.findall(r'\\"(\w+)\\":', loop)); need = {'cases', 'diff', 'trace', 'byte', 'worst', 'nonfinite', 'lost', 'edge', 'leaf', 'pow', 'sample', 'read', 'albedo', 'sky_from'}
    same('JSON keys', keys, need)
    order = [m[1] for m in re.finditer(r'W\[r\]\[\d\]\+=t\.(\w+);', loop)]; same('work counters in print order', order, ['powers', 'sample', 'read', 'albedo', 'skyfrom'])
    same('six leaves', (len(cpu.LEAF), sorted(cpu.REFLECT + cpu.SHADOW)), (6, list(range(6))))
    # Inputs: every field set in the driver exists and reaches the shader.
    fields = set(re.findall(r'(\w+)(?=[,;])', re.search(r'struct In\{(.*?)\};', host, re.S)[1]))
    used = set(re.findall(r'\bq\.(\w+)', driver)); same('input fields exist', used - fields, set()); same('input fields reach the shader', used - set(re.findall(r'\bq\.(\w+)', cpu.MAIN)), set())
    same('input modes', set(re.findall(r'q\.mode=(\d)', driver)), set(re.findall(r'q\.mode==(\d)', cpu.MAIN)))
    # Coverage: arms, mutants, savings.
    same('arms', set(cpu.SEEN), set(g.ARMS)); same('main arm sees every set', set(cpu.SEEN['']), set(S))
    for a, l in cpu.SEEN.items(): true(f'{a or "main"}: sets known and not repeated', set(l) <= set(S) and len(set(l)) == len(l))
    for k, (st, lim, ed, s, want) in cpu.MUT.items():
        true(f'mutant {k}: known limit or edit, known verdict', want in ('diff', 'trace', 'large', 'nan') and set(lim) <= set(g.LIMIT) and bool(lim) != bool(ed))
        true(f'mutant {k}: the arm without the fault is judged on {s} too', any(set(st) <= set(g.ARMS[a]) and s in cpu.SEEN[a] for a in g.ARMS))
    same('17 mutants', len(cpu.MUT), 17); same('every limit but HELP has a mutant', {x for m in cpu.MUT.values() for x in m[1]}, set(g.LIMIT) - {'HELP'}); true('HELP has one', 'help_inverted' in cpu.MUT)
    same('every arm but main and help must save work', set(cpu.SAVES), set(g.ARMS) - {'', 'help'})
    for a, (s, w) in cpu.SAVES.items(): true(f'{a}: saving is read from judged runs', s in cpu.SEEN[a] and s in cpu.SEEN[''] and w in need)
    # Limits: the driver samples the exact value of each one, and all period bits of F.
    num = {float(x) for x in re.findall(r'(?<![\w.])-?(?:\d+\.\d*|\.\d+|\d+)(?=f\b)', driver)}
    for k, (v, _) in g.LIMIT.items():
        if k not in ('HELP', 'PAVE', 'GLOSS', 'GLAZE'): true(f'limit {k} {v} is sampled', float(v) in num)
    for lib in g.PIN:
        bits = [int(x) for x in re.findall(r'constant uint PERIOD_\w+ = (\d+)u;', g.frozen(lib))]; same(f'{lib}: period bits', sum(bits), 31)
    same('tags', sorted({t for v in S.values() for t in v}), sorted({*cpu.GLASS, *cpu.REST})); same('glass and rest do not overlap', set(cpu.GLASS) & set(cpu.REST), set())
    print(f'CROSS PASS {count} items'); return count


def not_weaker(cpu):
    """r2's own checker against this one: same shader text, same inputs, every old run kept, and no result passes here that failed there."""
    import importlib.util, itertools
    spec = importlib.util.spec_from_file_location('r2cpu', cpu.R / 'check/cpu.py'); old = importlib.util.module_from_spec(spec); spec.loader.exec_module(old)
    def true(what, x):
        if not x: raise SystemExit(f'FAIL {what}')
        print('PASS', what)
    for k in ('MUT', 'SAVES', 'FLAGS', 'LEAF', 'REFLECT', 'SHADOW', 'ROOTS', 'MAIN', 'GUARD', 'HELPER'): true(f'r2 {k} unchanged', getattr(old, k) == getattr(cpu, k))
    true('r2 sets kept with the same tags', all(cpu.SETS[k] == v for k, v in old.SETS.items())); true('r2 runs kept', all(set(v) <= set(cpu.SEEN[a]) for a, v in old.SEEN.items()))
    runs = cpu.plan(); judged = [r for r in runs if not r[2]]; true(f'{len(judged)} judged and {len(runs) - len(judged)} information runs, none twice', len(set(runs)) == len(runs) and len(judged) == 206 and len(runs) == 222)
    a, b = old.texts(), cpu.texts(); new = {k: cpu.unit(s, 'F' if k[1] == 'F' else 'X', 'ref' if k[1] == 'F' else 'alt') for k, s in b.items()}
    true(f'{len(b)} shader texts equal to r2', a == b); true('ported C++ equal to r2', all(old.unit(s, 'F' if k[1] == 'F' else 'X', 'ref' if k[1] == 'F' else 'alt') == new[k] for k, s in a.items()))
    built = {k: cpu.R / 'tmp/cpu' / f'{k[0]}_{k[1]}.cpp' for k in new}; there = [k for k, p in built.items() if p.is_file()]
    print('NOTE', sum(built[k].read_text() == new[k] for k in there), 'of', len(there), 'units found in r2/tmp/cpu have exactly this text')
    seen = stricter = 0; side = lambda leaf, w: dict(leaf=leaf, pow=w, sample=w, read=w, albedo=w, sky_from=w)
    for diff, trace, worst, nf, lost, lx, wx, edge in itertools.product((0, 3), (0, 2), (0., 1e-7, 1e-2), ((0, 0), (0, 1), (2, 1), (2, 2), (9, 9)), (0, 1), ([5] * 6, [0, 5, 5, 0, 0, 5], [5, 4, 5, 5, 5, 5]), (6, 7, 8), ([1, 1, 1], [1, 0, 1])):
        if nf[1] > nf[0] and not lost: continue                # cannot happen: more bad results than F means at least one was lost
        r = dict(cases=9, diff=diff, trace=trace, worst=worst, nonfinite=list(nf), lost=lost, edge=edge, F=side([5] * 6, 7), X=side(lx, wx))
        for k in ['x-' + a for a in old.SEEN] + ['n-' + a for a in old.SEEN] + ['m-' + m for m in old.MUT]:
            for st, helper in (('glass', 0), ('glass', 1)) if k.endswith('help') else (('glass', 0),):
                o, c = old.judge(k, st, r, helper), cpu.judge(k, st, r, helper); seen += 1; stricter += bool(c) and not o
                if o and not c: raise SystemExit(f'FAIL weaker for {k}: {o}')
    true(f'{seen} made-up results: nothing r2 rejects is accepted, {stricter} more are rejected', True)
    true('a broken run is rejected for every kind', all(cpu.judge(k, 'glass', {'error': 'exit 2'}, 0) for k in ('x-', 'n-', 'm-nan', 'm-ray_bias')))


if __name__ == '__main__':
    import cpu
    d, h = (cpu.H / 'driver.cpp').read_text(), (cpu.H / 'host.h').read_text(); check(cpu, d, h)
    if h != (cpu.R / 'check/host.h').read_text(): raise SystemExit('FAIL host.h differs from r2')
    not_weaker(cpu); old = (cpu.R / 'check/driver.cpp').read_text(); bad = 0
    for name, text in {'r2 driver': old, 'only rest missing': d.replace('&&set!="rest"', ''), 'refusal removed': d.replace('return 2;', ''), 'renamed set': d.replace('set=="fp"', 'set=="pf"'),
                       'lost counter not printed': d.replace('\\"lost\\"', '\\"last\\"'), 'sea limit not sampled': d.replace('.19f,', ''), 'swapped counters': d.replace('W[r][1]+=t.sample;W[r][2]+=t.read;', 'W[r][1]+=t.read;W[r][2]+=t.sample;')}.items():
        if text == d: raise SystemExit(f'FAIL {name}: text unchanged')
        try: check(cpu, text, h, True)
        except ValueError as e: print('PASS refuses', name, '-', str(e)[:110])
        else: bad += 1; print('FAIL accepts', name)
    print('CROSS CONTROLS PASS' if not bad else f'CROSS CONTROLS {bad} FAILED'); sys.exit(bool(bad))
