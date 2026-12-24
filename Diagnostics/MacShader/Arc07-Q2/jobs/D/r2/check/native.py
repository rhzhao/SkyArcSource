"""Mac Metal compile, AIR comparison and offline M5 Pro translation for F, r2 and the null controls.
CPU only: opens no device. Code size and hashes are not times. Compile and Mach-O reading code is
A/r1/native.py, pinned by hash and only read. Usage: python3 -B check/native.py"""
import csv, hashlib, json, re, sys, types
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.dont_write_bytecode = True
H = Path(__file__).resolve().parent; R = H.parent; sys.path.insert(0, str(R)); import gen as G   # A/r1 also reads gen.F
T = R / 'tmp/native'; T.mkdir(parents=True, exist_ok=True)
A = R.parents[1] / 'A/r1/native.py'; b = A.read_bytes()
assert hashlib.sha256(b).hexdigest() == '1c90d99fe92027847f38e5dbbebe6a7268f110a043cf52fc678bf85a6fe52d84'
m = types.ModuleType('a_native'); m.__file__ = str(H / 'native.py'); exec(compile(b, 'a_native', 'exec'), m.__dict__); m.TMP = T
DIR = {'F': G.F, 'ray': R / 'ray', 'noise': R / 'noise', 'both': R, 'null_ray': R / 'null/ray', 'null_noise': R / 'null/noise', 'null_both': R / 'null/both', 'witness': R / 'witness'}
ARMS = {f'{l}-{k}': (d / f'{l}.metal', 'facade_fs') for l in G.BASE for k, d in DIR.items()}
KEEP = ('town_sun', 'flight_sun', 'building_eclipse', 'canopy_visibility', 'dfdx', 'dfdy', 'fwidth', '4mass', 'air.fast_rint.f32')
def functions(p):
    d = {}
    for x in re.finditer(r'(?ms)^define [^\n]*?@"?([\w.$]+)"?\(.*?^\}', re.sub(r'(, )?![\w.]+( ![\w.]+)?|#\d+', '', p.read_text())): d[x[1]] = x[0]
    return d
def main():
    with ThreadPoolExecutor(6) as p: rows = {r['arm']: r for r in p.map(m.arm, ARMS.items())}
    with open(H / 'native.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, next(iter(rows.values()))); w.writeheader(); w.writerows(rows.values())
    rep, bad = {}, []
    for l in G.BASE:
        fn = {k: functions(T / f'{l}-{k}.ll') for k in DIR}
        main_ = {k: next(v for n, v in fn[k].items() if 'f1_landscape' in n) for k in DIR}
        sites = {k: {c: len(re.findall(r'call [^\n]*?@"?[^"(\n]*' + re.escape(c), v)) for c in KEEP} for k, v in main_.items()}
        for k in DIR:
            if k == 'F': continue
            ch = sorted(n for n in fn['F'].keys() | fn[k].keys() if fn['F'].get(n) != fn[k].get(n))
            e = dict(changed=ch, sites=sites[k], native_bytes=rows[f'{l}-{k}']['native_fragment_bytes'], native_same_as_F=rows[f'{l}-{k}']['native_fragment'] == rows[f'{l}-F']['native_fragment'])
            why = []
            if not ch or not all('f1_landscape' in n or 'f1_forward' in n for n in ch): why.append('changed functions')
            if sites[k] != sites['F']: why.append('call sites')            # rint included: r1 had one extra
            if rows[f'{l}-{k}']['native_vertex'] != rows[f'{l}-F']['native_vertex']: why.append('facade_vs')
            if k.startswith('null_'):                                        # same shape: one float constant apart, not folded
                x, y = main_[k].split('\n'), main_[k[5:]].split('\n'); d = [(p, q) for p, q in zip(x, y) if p != q]
                e['lines_from_variant'] = len(d) if len(x) == len(y) else -1
                if len(x) != len(y) or len(d) != 1 or 'fcmp' not in d[0][0] or '-2.0' not in d[0][0]: why.append('null is not the same shape')
                if rows[f'{l}-{k}']['native_fragment'] == rows[f'{l}-{k[5:]}']['native_fragment']: why.append('null equals variant')
            e['fail'] = why; rep[f'{l}-{k}'] = e; bad += [f'{l}-{k}: {x}' for x in why]
        rep[l + '-F'] = dict(sites=sites['F'], native_bytes=rows[l + '-F']['native_fragment_bytes'])
    (H / 'native.json').write_text(json.dumps(rep, indent=1) + '\n')
    for k, e in rep.items(): print(k, json.dumps(e))
    print('PASS' if not bad else 'FAIL\n' + '\n'.join(bad)); sys.exit(bool(bad))
if __name__ == '__main__': main()
