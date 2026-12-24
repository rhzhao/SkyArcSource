"""Read our own AIR text (never native GPU code): are F's body and the X2 body the same, and where do derivatives sit?"""
import re, json, difflib, sys
R = {}
for n in ('daylight', 'clear_dusk'):
    t = open(f'tmp/{n}.ll').read(); d = {m[1]: m[0] for m in re.finditer(r'^define [^@]*@"?([^"(]+)"?\(.*?^}', t, re.M|re.S)}
    f = next(v for k, v in d.items() if 'f1_landscape' in k); x = next(v for k, v in d.items() if 'x2_landscape' in k)
    def norm(b):
        out = []
        for l in b.splitlines()[1:]:
            l = re.sub(r'%[\w.]+', '%', l); l = re.sub(r', !.*|#\d+|; preds.*', '', l).strip()
            l = re.sub(r'^[\w.]+:.*', 'LABEL:', l)
            if l: out.append(l)
        return out
    a, b = norm(f), norm(x); sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    ch = [(a[i:j], b[k:l]) for op, i, j, k, l in sm.get_opcodes() if op != 'equal']
    last = max(i for i, l in enumerate(a) if re.search(r'air\.(dfd|fwidth)', l))
    calls = [m[1] for l in a[:last] for m in [re.search(r'call .*@"?([\w.]+)', l)] if m]
    ents = {k: dict(lines=len(v.splitlines()), derivatives=len(re.findall(r'@air\.(?:dfd[xy]|fwidth)', v)), discard='discard' in v) for k, v in d.items() if re.fullmatch(r'x2_\w+|facade_fs', k)}
    R[n] = dict(F_lines=len(a), X2_lines=len(b), removed=sum(len(p) for p, _ in ch), added=sum(len(q) for _, q in ch), last_derivative_line=last,
                calls_before_last_derivative=calls, X2_derivatives=sum('air.dfd' in l or 'air.fwidth' in l for l in b), changes=ch[:40], entries=ents,
                fast_flags=sum(' fast ' in l for l in b))
json.dump(R, open('out/air.json', 'w'), indent=1)
for n, r in R.items(): print(n, {k: v for k, v in r.items() if k not in ('changes', 'entries')}); print('  ', *r['changes'][:14], sep='\n   ')
