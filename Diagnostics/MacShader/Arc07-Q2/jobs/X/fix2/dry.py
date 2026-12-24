# verdict logic of cpu.py with invented program output. No compiler and no candidate is run.
import sys, json, types, subprocess, os
from pathlib import Path
src = Path('cpu.py').read_text().replace("(H/f'cpu-{group}-{p}.json')", "(H/f'tmp/dry-{group}-{p}.json')")
def go(group, p, twist):
    real = subprocess.run
    def fake(cmd, **k):
        if cmd[0] == 'clang++': return types.SimpleNamespace(returncode=int(twist == 'nobuild' and cmd[-1].endswith('r2')), stderr='x')
        n = Path(cmd[0]).name; fault = int(cmd[-1]); import numpy as np
        a = np.ones((2, 8, 4), '<f4'); names = len(FA[group])
        if n == 'other' and p == 0: a[1, 0] = 2
        if n == 'fault' and fault and twist != f'blind{fault}': a[1, 1] = 3
        if twist == 'pixel' and n == 'r2': a[1, 2] = 5
        if twist == 'dusk' and n == 'other': a[1, 0] = 2
        Path(cmd[2]).write_bytes(a.tobytes() + b'\1'*8)
        F = dict(sites=[1,1,1,1], implicit=4, tex=9, ray=3, sky=5); A = dict(F, implicit=4 if n == 'base' else 0, sky=5 if n in ('base','r1') else 4)
        if twist == 'ray' and n == 'r2': A['ray'] = 2
        if twist == 'tex' and n == 'r2': A['tex'] = 8
        if twist == 'nosky' and n in ('r2',): A['sky'] = 5
        return types.SimpleNamespace(returncode=0, stderr='', stdout=json.dumps(dict(tags=list(range(68 if twist == 'tag' else 69)), F=F, arm=A)))
    FA = dict(resolve=[0]*22, forward=[0]*21); sys.argv = ['cpu.py', group, str(p)]; subprocess.run = fake
    so = sys.stdout; sys.stdout = open(os.devnull, 'w')
    try: exec(compile(src, 'cpu.py', 'exec'), dict(__file__=str(Path('cpu.py').resolve()), __name__='x')); r = 'ok'
    except SystemExit as e: r = str(e)
    finally: subprocess.run = real; sys.stdout = so
    print(group, p, twist, '->', r[:90]); return r == 'ok'
assert all(go(g, p, 'good') for g in ('resolve', 'forward') for p in (0, 1))
assert not any(go('resolve', 0, t) for t in ('nobuild', 'pixel', 'ray', 'tex', 'nosky', 'tag', 'blind1', 'blind22')) and not go('resolve', 1, 'dusk')
