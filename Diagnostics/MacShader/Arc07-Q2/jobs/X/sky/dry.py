"""Verdict logic of cpu.py with invented program output. No compiler and no candidate is run.  python3 -B dry.py"""
import json, os, subprocess, sys, types
from pathlib import Path
import numpy as np
H = Path(__file__).resolve().parent
src = (H/'cpu.py').read_text().replace("(H/f'cpu-{group}-{p}.json')", "(H/f'tmp/dry-{group}-{p}.json')").replace("H/f'tmp/cpu/{group}-{p}'", "H/f'tmp/dry-{group}-{p}'")
def go(group, p, twist, want):
    real = subprocess.run; scenes = {}
    def fake(cmd, **k):
        if cmd[0] == 'clang++': return types.SimpleNamespace(returncode=int(twist == 'nobuild' and cmd[-1].endswith('r2')), stderr='x')
        n, fault = Path(cmd[0]).name, int(cmd[-1]); view, turn, x1, ox = cmd[4], cmd[7], 'x1-day' in cmd[1], cmd[3]
        panes = (not x1 or turn != '-1') and ox == '1'; live = 100 if panes and (view == '2' or x1) else 0; isky = fault in (12, 23, 24)
        a = np.ones((2, 8, 4), '<f4')
        if n == 'other' and p == 0: a[1, 0] = 2
        if n == 'fault' and fault and (not isky or live) and twist != f'blind{fault}': a[1, 1] = 3
        if twist == 'x1blind' and x1 and isky: a[1, 1] = 1
        if twist == 'unexplained' and isky and panes: a[1, 1] = 3
        if twist == 'pixel' and n == 'r2': a[1, 2] = 5
        if twist == 'dusk' and n == 'other': a[1, 0] = 2
        Path(cmd[2]).write_bytes(a.tobytes() + b'\1'*8)
        F = dict(sites=[1]*4, implicit=4, tex=9, ray=3, sky=5, glass=0, live=0, wrong=0); A = dict(F, implicit=4 if n == 'base' else 0, sky=5 if n in ('base', 'r1') else 4)
        if n == 'fault':
            A.update(glass=200*panes, live=live, wrong=200*(panes and isky))
            if twist == 'stale' and not fault and panes: A['wrong'] = 1
            if twist == 'deaf': A['wrong'] = 0
            if twist == 'nolive': A['live'] = 0
        for t in ('ray', 'tex'):
            if twist == t and n == 'r2': A[t] = 2
        return types.SimpleNamespace(returncode=0, stderr='', stdout=json.dumps(dict(tags=list(range(69)), F=F, arm=A)))
    sys.argv = ['cpu.py', group, str(p)]; subprocess.run = fake; so = sys.stdout; sys.stdout = open(os.devnull, 'w')
    try: exec(compile(src, 'cpu.py', 'exec'), dict(__file__=str(H/'cpu.py'), __name__='x')); r = 'ok'
    except SystemExit as e: r = str(e)
    finally: subprocess.run = real; sys.stdout = so
    q = H/f'tmp/dry-{group}-{p}.json'; bad = json.loads(q.read_text())['failures'] if q.exists() and twist != 'nobuild' else [r]
    assert (r == 'ok') == (want == 'ok') and (r == 'ok' or any(want in b for b in bad)), (group, p, twist, r, bad[:3]); print(group, p, twist, '->', 'ok' if r == 'ok' else bad[0][:110])
for g in ('resolve', 'forward'):
    for p in (0, 1): go(g, p, 'good', 'ok')
for t, w in dict(nobuild='did not compile', pixel='differs from F', ray='ray count', tex='texture reads', blind1='not seen: level_district', blind12='not seen: sky', blind24='not seen: sky_1pct',
                 x1blind='planted sky fault not seen', unexplained='explanation is wrong', stale='not the sky facade_glass', deaf='comparison is blind', nolive='too few live rays').items(): go('resolve', 0, t, w)
go('resolve', 1, 'dusk', 'other period')
