"""E2 independent replay of the 2,067-point signed-difference negative control.
Own PNG decoder (zlib + numpy), own envelope code. check_overlap.py is not imported.
Read-only on archives. Writes pixels.csv, replay.json next to this file."""
import csv, hashlib, json, struct, zlib, sys
from pathlib import Path
import numpy as np
E = Path(__file__).resolve().parent
R = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU')
B = R/'219/R02/images/b221'
W, H = 2853, 2007
def need(ok, why):
    if not ok: raise SystemExit('FAIL ' + why)
def decode(path, sha):
    raw = path.read_bytes()
    need(hashlib.sha256(raw).hexdigest() == sha, f'sha {path}')
    need(raw[:8] == b'\x89PNG\r\n\x1a\n', 'signature')
    pos, idat, head, kinds = 8, [], None, []
    while pos < len(raw):
        n, = struct.unpack('>I', raw[pos:pos+4]); k = raw[pos+4:pos+8]; d = raw[pos+8:pos+8+n]
        need(struct.unpack('>I', raw[pos+8+n:pos+12+n])[0] == zlib.crc32(k+d), 'chunk crc')
        kinds.append(k.decode())
        if k == b'IHDR': head = struct.unpack('>IIBBBBB', d)
        if k == b'IDAT': idat.append(d)
        pos += 12+n
    w, h, depth, colour, comp, filt, lace = head
    need((w, h, depth, comp, filt, lace) == (W, H, 8, 0, 0, 0) and colour in (2, 6), f'format {head}')
    c = 4 if colour == 6 else 3
    data = np.frombuffer(zlib.decompress(b''.join(idat)), np.uint8).reshape(h, 1+w*c)
    out = np.zeros((h, w, c), np.uint8); prev = np.zeros((w, c), np.uint8)
    for y in range(h):
        f = data[y, 0]; row = data[y, 1:].reshape(w, c)
        if f == 0: cur = row.copy()
        elif f == 1: cur = np.cumsum(row, axis=0, dtype=np.uint64).astype(np.uint8)
        elif f == 2: cur = row + prev
        else:
            cur = np.zeros((w, c), np.uint8); q = row.astype(int).tolist(); p = prev.astype(int).tolist()
            a = [0]*c; ul = [0]*c; res = []
            for x in range(w):
                o = []
                for i in range(c):
                    if f == 3: v = (q[x][i] + (a[i]+p[x][i])//2) & 255
                    else:
                        need(f == 4, 'filter')
                        A, U, C = a[i], p[x][i], ul[i]; g = A+U-C
                        pa, pb, pc = abs(g-A), abs(g-U), abs(g-C)
                        v = (q[x][i] + (A if pa <= pb and pa <= pc else U if pb <= pc else C)) & 255
                    o.append(v)
                ul = p[x]; a = o; res.append(o)
            cur[:] = res
        out[y] = cur; prev = cur
    if c == 3: out = np.dstack([out, np.full((h, w, 1), 255, np.uint8)])
    return out.astype(np.int16), dict(colour=colour, chunks=sorted(set(kinds)))
grid = [r for r in csv.DictReader((B/'splitG.csv').open()) if r['period'] == '0']
summary, points, info = [], [], {}
recs = {a: json.loads((R/f'228/F406/runs/r5-day-{a}/record.json').read_text())['hashes'] for a in ('F', 'FT')}
cache = {}
def get(path, sha):
    if sha not in cache:
        cache[sha], info[sha[:12]] = decode(path, sha)
    else:
        need(hashlib.sha256(path.read_bytes()).hexdigest() == sha, f'sha {path}')
    return cache[sha]
for n in range(1, 6):
    name = f'Nora-{n:02}.png'; cache.clear()
    rows = [r for r in grid if r['image'] == name]
    a = [r for r in rows if r['arm'] == 'A']; g = [r for r in rows if r['arm'] == 'GS']
    need(len(a) == 5 and len(g) == 1 and len({r['run'] for r in a}) == 5, 'five A, one GS')
    s = np.stack([get(Path(r['path']), r['sha256']) for r in a])
    lo, hi = s.min(0), s.max(0)
    gs = get(Path(g[0]['path']), g[0]['sha256'])
    over = np.where(gs > hi, gs-hi, np.where(gs < lo, gs-lo, 0))
    f, ft = [get(R/f'228/F406/runs/r5-day-{x}/data'/name, recs[x]['data/'+name]) for x in ('F', 'FT')]
    d = ft-f
    p, q = (over != 0).any(-1), (d != 0).any(-1)
    abs_same = bool((np.abs(over) == np.abs(d)).all())
    row = dict(shot=name, gs_excess=int(p.sum()), ft_minus_f=int(q.sum()), common=int((p & q).sum()),
        mismatch=int((over != d).any(-1).sum()), peak=int(np.abs(d).max()), alpha_changed=int((d[..., 3] != 0).sum()),
        pos_channels=int((d > 0).sum()), neg_channels=int((d < 0).sum()), a_unstable=int((lo != hi).any(-1).sum()),
        gs_vs_a1=int((gs != s[0]).any(-1).sum()), gs_vs_each_a=[int((gs != x).any(-1).sum()) for x in s],
        reversed_sign_mismatch=int((over != -d).any(-1).sum()), abs_equal=abs_same,
        a1_file_eq_f=a[0]['sha256'] == recs['F']['data/'+name], gs_file_eq_ft=g[0]['sha256'] == recs['FT']['data/'+name],
        f_eq_any_a=[r['sha256'] == recs['F']['data/'+name] for r in a],
        map_sha=hashlib.sha256(d.astype('<i2').tobytes()).hexdigest(), map_sha_gs=hashlib.sha256(over.astype('<i2').tobytes()).hexdigest())
    # morphology, 8-connected
    ys, xs = np.nonzero(q); todo = set(zip(xs.tolist(), ys.tolist())); sizes = []
    while todo:
        st = [todo.pop()]; k = 0
        while st:
            x, y = st.pop(); k += 1
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    t = (x+dx, y+dy)
                    if t in todo: todo.remove(t); st.append(t)
        sizes.append(k)
    m = np.abs(d[..., :3]).max(-1)
    row.update(components=len(sizes), largest_component=max(sizes, default=0), over2=int((m > 2).sum()), eq2=int((m == 2).sum()), eq1=int((m == 1).sum()),
        box=[int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())] if len(xs) else None)
    for x, y in zip(xs.tolist(), ys.tolist()): points.append([name, x, y, *d[y, x].tolist(), *f[y, x].tolist()])
    summary.append(row); print(json.dumps(row), flush=True)
total = sum(r['ft_minus_f'] for r in summary)
with (E/'pixels.csv').open('w', newline='') as o:
    w = csv.writer(o, lineterminator='\n'); w.writerow('shot x y dR dG dB dA fR fG fB fA'.split()); w.writerows(points)
(E/'replay.json').write_text(json.dumps(dict(total=total, expected=2067, passed=total == 2067 and all(r['mismatch'] == 0 for r in summary), shots=summary, png=info), indent=1))
print('TOTAL', total)
