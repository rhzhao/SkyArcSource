"""How often does unmodified F differ from itself on this Mac? Runs whose routes.csv/platform.txt say F only."""
import csv, json, re, hashlib
from collections import defaultdict, Counter
from pathlib import Path
import numpy as np
V = Path(__file__).resolve().parent; M = V.parents[2]/'maclab'; G = defaultdict(list); used = Counter(); W, H = 1536, 1081
for d in sorted(M.iterdir()):
    if not d.is_dir() or not re.fullmatch(r'(ff8-[ab]|ff123-[abc]|fmobile01|r2[abcp]-f\d?|r3[a-d]-f|gl3[a-f]-f)', d.name): continue
    r = d/'routes.csv'
    if r.exists() and {x['mode'] for x in csv.DictReader(open(r))} != {'F'}: continue
    for p in d.glob('*.bgra'):
        m = re.fullmatch(r'(\d+)-(\d+)\.bgra', p.name)
        if m and p.stat().st_size == W*H*4: G[int(m[1])].append((d.name, int(m[2]), hashlib.sha256(p.read_bytes()).hexdigest(), p)); used[d.name] += 1
odd = []; L = lambda p: np.frombuffer(p.read_bytes(), 'u1').reshape(H, W, 4).astype('i2')
for s, v in G.items():
    c = Counter(x[2] for x in v); top = c.most_common(1)[0][0]; ref = next(x[3] for x in v if x[2] == top)
    for n, k, h, p in v:
        if h != top: d = L(p)-L(ref); ys, xs = np.nonzero((d != 0).any(2)); odd.append(dict(run=n, serial=s, rep=k, points=[[int(x), int(y), *(int(d[y, x, c]) for c in (2, 1, 0, 3))] for y, x in zip(ys[:20], xs[:20])], count=len(xs), peers=len(v)))
five = [x for s in (211, 325, 490, 565, 610) for x in G[s]]
out = dict(F_images=sum(used.values()), serials=len(G), runs=dict(used), five_serial_images=len(five), differing=odd); (V/'same_f.json').write_text(json.dumps(out, indent=1)); print(json.dumps(out)[:3500])
