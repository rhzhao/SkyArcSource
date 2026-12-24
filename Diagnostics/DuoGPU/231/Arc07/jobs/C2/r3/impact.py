"""Exact r2 to r3 changes in the sealed CSVs, plus old/new upload.py on every archived take. Read-only inputs."""
import csv, importlib.util, json
from collections import Counter
from pathlib import Path
H = Path(__file__).resolve().parent
def mod(n, p):
    s = importlib.util.spec_from_file_location(n, p); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
R = lambda d, f: list(csv.DictReader((d / f).open()))
a, b = R(H.parent / 'r2', 'windows.csv'), R(H, 'windows.csv')
assert len(a) == len(b) == 36
diff, cols = [], Counter()
for x, y in zip(a, b):
    assert (x['take'], x['window']) == (y['take'], y['window'])
    for k in x:
        num = k == 'encode_other_median_ms'
        if (float(x[k]) != float(y[k])) if num else x[k] != y[k]:
            cols[k] += 1; diff.append(dict(take=x['take'], window=x['window'], column=k, rows=y['encode_other_rows'], r2=x[k], r3=y[k], change=round(float(y[k]) - float(x[k]), 4) if num else ''))
even = sum(int(y['encode_other_rows']) % 2 == 0 for y in b)
same = {f: (H.parent / 'r2' / f).read_bytes() == (H / f).read_bytes() for f in ('pairs.csv', 'phase.csv', 'rule.json')}
c0, c1 = R(H.parent / 'r2', 'conditions.csv'), R(H, 'conditions.csv')
assert all(x[k] == y[k] for x, y in zip(c0, c1) for k in x)
with (H / 'impact.csv').open('w', newline='') as f:
    w = csv.DictWriter(f, diff[0].keys()); w.writeheader(); w.writerows(diff)
old, new = mod('o', H.parent / 'upload.py'), mod('n', H / 'upload.py')
A = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU')
P = sorted(A.glob('228/F406/runs/*/data')) + sorted(A.glob('228/F406/R*/rejected/*/data')) + sorted(A.glob('231/Arc07/runs/0[1-9]-*/data'))
flags, modes = [], Counter()
for p in P:
    x, y = old.analyse(p), new.analyse(p); modes[y['mode']] += 1; e = y.pop('end')
    if x['warnings'] != y['warnings']: flags.append(dict(take=p.parent.name, old=x['warnings'], new=y['warnings'], end=e, heat=y['heat']))
    x.pop('warnings'); y.pop('warnings'); assert x == y, p
out = dict(changed_cells=dict(cols), even_windows=even, unchanged_files=same, max_abs_change_ms=max(abs(d['change']) for d in diff if d['change'] != ''), carried_true=[(y['take'], y['window']) for y in b if y['pending_carried_in'] != 'False'], archived_takes=dict(modes), archive_new_warnings=flags)
(H / 'impact.json').write_text(json.dumps(out, indent=1, ensure_ascii=False) + '\n'); print(json.dumps(out, ensure_ascii=False)); 
