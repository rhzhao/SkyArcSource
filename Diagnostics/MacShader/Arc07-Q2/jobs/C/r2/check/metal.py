"""Offline Metal check: compile, link into a metallib, compare AIR. Opens no device, draws nothing, says nothing about speed.
metal.py            main arm, helper arm, their null controls (both periods)
metal.py --all      every arm
metal.py --native   also translate for M5 Pro, to see whether the back end kept the null control's branches"""
import hashlib, json, os, re, subprocess, sys, types
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.dont_write_bytecode = True
H = Path(__file__).resolve().parent; R = H.parent; sys.path.insert(0, str(R))
import gen
T = R / 'tmp/metal'; ENV = {**os.environ, 'TMPDIR': str(R / 'tmp')}
OPS = ('air.intersect', 'intersection_query', 'air.dfdx', 'air.dfdy', 'air.fwidth', 'air.sample_texture', 'air.sample_compare', 'air.read_texture')
NUM = re.compile(r'(?<=float )(?:-?\d+\.\d+e[+-]\d+|0x[0-9A-F]+)|(?<=, )(?:-?\d+\.\d+e[+-]\d+|0x[0-9A-F]{16})')


def build(item):
    name, src = item
    for a in (['-o', str(T / f'{name}.metallib')], ['-S', '-emit-llvm', '-o', str(T / f'{name}.ll')]):
        r = subprocess.run(['xcrun', '-sdk', 'macosx', 'metal', '-w', f'-fmodules-cache-path={T}/modules', str(src), *a], env=ENV, capture_output=True, text=True)
        if r.returncode: raise SystemExit(f'FAIL {name}: {r.stderr[:2000]}')
    fn = {}
    for m in re.finditer(r'^define [^@]*@([\w.$]+)\(.*?^\}', (T / f'{name}.ll').read_text(), re.M | re.S):
        k = re.match(r'_ZL?(\d+)', m[1]); k = m[1][k.end():k.end() + int(k[1])] if k else m[1]
        if k in fn: raise SystemExit(f'FAIL {name}: {k} twice')
        fn[k] = re.sub(r'(,? ?![\w.]+ ?![0-9]+)|#[0-9]+|(?m:^;.*$)', '', m[0])
    return name, fn


def main(args):
    T.mkdir(parents=True, exist_ok=True); arms = list(gen.ARMS) if '--all' in args else ['', 'help']; src = {}
    for lib in gen.PIN:
        src[f'{lib}-F'] = gen.F / f'{lib}.metal'
        for a in arms: src[f'{lib}-x-{a}'] = R / (f'split/{a}' if a else '') / f'{lib}.metal'; src[f'{lib}-n-{a}'] = R / 'control' / a / f'{lib}.metal'
    pins = json.loads((R / 'pins.json').read_text())
    for n, p in src.items():
        want = gen.PIN[p.stem] if n.endswith('-F') else pins[str(p.relative_to(R))]
        if hashlib.sha256(p.read_bytes()).hexdigest() != want: raise SystemExit(f'FAIL {p}: hash')
    with ThreadPoolExecutor(4) as pool: fn = dict(pool.map(build, src.items()))
    count = lambda f: {o: sum(b.count(o) for b in f.values()) for o in OPS}; branch = lambda f, ks: sum(f[k].count('br i1') for k in ks)
    fails, book = 0, {}
    for lib in gen.PIN:
        f = fn[f'{lib}-F']
        for a in arms:
            want = {gen.TOUCH[s] for s in gen.ARMS[a]}; new = {'q2c_back_sky'} if 'wall' in gen.ARMS[a] else set(); x, n = fn[f'{lib}-x-{a}'], fn[f'{lib}-n-{a}']; bad = []
            for tag, g in (('candidate', x), ('null', n)):
                if set(f) - set(g) or set(g) - set(f) - new: bad.append(f'{tag}: functions {sorted(set(f) ^ set(g))}')
                got = {k for k in f if k in g and f[k] != g[k]}
                if got != want: bad.append(f'{tag}: changed {sorted(got)}')
                if count(g) != count(f): bad.append(f'{tag}: static ops {count(g)}')
            ks = sorted(want | (new & set(x) & set(n)))
            if (new & set(x)) != (new & set(n)): bad.append('helper function inlined in one arm only')
            shape = all(NUM.sub('K', x[k]) == NUM.sub('K', n[k]) for k in ks); same = all(x[k] == n[k] for k in ks); br = (branch(f, sorted(want)), branch(x, ks), branch(n, ks))
            if same: bad.append('null control equals the candidate')
            if br[1] != br[2]: bad.append('the compiler folded a test in one arm')
            fails += bool(bad); book[f'{lib}/{a or "main"}'] = dict(verdict=bad or 'PASS', branches_F_candidate_null=br, same_shape=shape, ops=count(x))
            print('FAIL' if bad else 'PASS', f'{lib}/{a or "main"}', 'changed', sorted(want), 'branches F/candidate/null', br, 'same shape' if shape else 'NOTE shape differs beyond the limits', *bad)
    if '--native' in args: book['native'] = native(src)
    (H / 'metal.json').write_text(json.dumps(book, indent=1) + '\n'); print('METAL ALL PASS' if not fails else f'METAL {fails} FAILED'); return fails


def native(src):
    """metal-tt and Mach-O reading come from jobs/A/r1/native.py, pinned by hash and only read. Bytes are not a time."""
    p = R.parents[1] / 'A/r1/native.py'; b = p.read_bytes()
    if hashlib.sha256(b).hexdigest() != '1c90d99fe92027847f38e5dbbebe6a7268f110a043cf52fc678bf85a6fe52d84': raise SystemExit('FAIL A/r1/native.py changed')
    sys.modules['gen'] = types.SimpleNamespace(F=gen.F); m = types.ModuleType('a_native'); m.__file__ = str(H / 'native.py')
    exec(compile(b, 'a_native', 'exec'), m.__dict__); m.TMP = T; sys.modules['gen'] = gen
    with ThreadPoolExecutor(4) as pool: rows = list(pool.map(m.arm, [(k, (v, 'facade_fs')) for k, v in src.items()]))
    for r in rows: print('native', r['arm'], r['native_fragment_bytes'], r['native_fragment'])
    return {r['arm']: [r['native_fragment_bytes'], r['native_fragment']] for r in rows}


if __name__ == '__main__': sys.exit(bool(main(sys.argv[1:])))
