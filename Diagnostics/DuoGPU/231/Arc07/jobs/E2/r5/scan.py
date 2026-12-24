"""One serial pass over every exported file: size, SHA-256, logged-digest check. Writes files.csv."""
import csv, hashlib, sys, time
from pathlib import Path
V = Path(__file__).resolve().parent; M = V.parents[2]/'maclab'; RUNS = ('obs1-F', 'obs2-W', 'obs3-C')
S = [211,296,314,317,318,322,325,333,490,523,524,530,534,545,550,558,565,575,610]; INP = 'globals rev tiles traffic fine cloud shadow leaves mainZ planarZ'.split(); AUX = list('abcde')
rows = []; bad = []; t0 = time.time(); n = 0
for r in RUNS:
    log = {(q['serial'], q['rep'], q['tag']): q for q in csv.DictReader(open(M/r/'inputs.csv'))}
    tags = INP+(AUX if r != 'obs1-F' else []); want = {(str(s), str(k), t) for s in S for k in range(4) for t in tags}
    if set(log) != want: bad.append((r, 'inputs.csv keys', len(log), len(want)))
    names = set()
    for s in S:
        for k in range(4):
            todo = [('post', M/r/f'{s}-{k:04}.bgra'), ('main', M/r/f'main/{s}-{k:04}.bgra'), ('planar', M/r/f'planar/{s}-{k:04}.bgra')]+[(t, M/r/f'data/{s}-{k:04}-{t}.bin') for t in tags]
            for t, p in todo:
                names.add(p); b = p.read_bytes(); h = hashlib.sha256(b).hexdigest(); n += len(b); rows.append((r, s, k, t, len(b), h))
                q = log.get((str(s), str(k), t))
                if q and (q['sha'] != h or int(q['rowbytes'])*int(q['rows']) != len(b)): bad.append((r, s, k, t, 'digest or size'))
    have = {p for p in (M/r).rglob('*') if p.is_file() and p.suffix in ('.bgra', '.bin')}
    if have != names: bad.append((r, 'file set', len(have), len(names)))
with open(V/'files.csv', 'w') as f: w = csv.writer(f, lineterminator='\n'); w.writerow('run serial rep tag bytes sha'.split()); w.writerows(rows)
print(len(rows), 'files', n, 'bytes', round(time.time()-t0, 1), 's bad', bad)
