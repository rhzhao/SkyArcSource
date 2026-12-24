"""O09 · independent CPU-only recheck of N09 / q2-loop2 raw mismatches.

Read-only inputs: D/jobs/DYN/out/{q2-loop2,q2-loop1,q2-rt2,q2-rt1}.
Output: a NEW directory D/jobs/O09/<name> (refuses to overwrite).
Method differs from N09/inspect_raw.py on purpose: int16 channel deltas
(not u32 views), its own 8-neighbour labelling, and cross-process
references for BOTH sides (A base, B redraw) against q2-rt2 originals.
Usage: TMPDIR=$D/jobs/O09/tmp python3 -I recheck.py <alnum name>
"""
import csv, hashlib, sys
from pathlib import Path
from collections import Counter
import numpy as np

D = Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
F = D / 'jobs/DYN/out'
L, R = F / 'q2-loop2', F / 'q2-rt2'
W, H, MW, MH = 2853, 2007, 1427, 1004
SHOTS = ['dome-dusk', 'dome-day', 'dome-dusk-relit', 'dome-flip', 'dome-dusk-unflip', 'lake-dusk',
         'lake-day', 'east-dusk', 'east-day', 'east-flip', 'east-dusk-unflip', 'dome-dusk-fresh']


def rows(p):
    with p.open() as f:
        return list(csv.DictReader(f))


def img(p, w=W, h=H):
    b = p.read_bytes()
    assert len(b) == w * h * 4, p
    return np.frombuffer(b, np.uint8).reshape(h, w, 4).astype(np.int16), hashlib.sha256(b).hexdigest()


def label8(ys, xs):
    pts = set(zip(ys.tolist(), xs.tolist()))
    sizes = []
    while pts:
        st = [pts.pop()]
        n = 0
        while st:
            y, x = st.pop()
            n += 1
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    q = (y + dy, x + dx)
                    if q in pts:
                        pts.remove(q)
                        st.append(q)
        sizes.append(n)
    return sorted(sizes, reverse=True)


def loop_slot(check):
    seg, i = check.rsplit('-', 1)
    i = int(i)
    k = {6: 1, 7: 6, 14: 3, 15: 4, 16: 5}.get(i % 24, 0)
    prev = {6: 1, 7: 6, 14: 3, 15: 4, 16: 5}.get((i - 1) % 24, 0) if i else None
    since_clear = (i % 24) - 12 if i % 24 >= 12 else (i % 24) + 12
    return seg, i, k, prev, since_clear


def main(name):
    assert name.isalnum()
    out = D / 'jobs/O09' / name
    out.mkdir(exist_ok=False)
    pairs = rows(L / 'pairs.csv')
    fails = [p for p in pairs if p['expect'] == 'equal' and p['pass'] == 'false']
    res, pix = [], []
    for n, p in enumerate(fails):
        tag = f'mismatch-{n:03}'
        seg, i, k, prev, since = loop_slot(p['check'])
        assert SHOTS[k] == p['shot'], (p, k)
        a, ha = img(L / f'{tag}-A.bgra')
        b, hb = img(L / f'{tag}-B.bgra')
        am, _ = img(L / f'{tag}-A-mirror.bgra', MW, MH)
        bm, _ = img(L / f'{tag}-B-mirror.bgra', MW, MH)
        ref, hr = img(R / f'A-{k:02}-{SHOTS[k]}.bgra')
        refm, _ = img(R / f'A-{k:02}-{SHOTS[k]}-mirror.bgra', MW, MH)
        d = b - a
        m = (d != 0).any(axis=2)
        ys, xs = np.nonzero(m)
        bb = f'{xs.min()};{ys.min()};{xs.max()};{ys.max()}'
        assert bb == p['bbox'] and len(xs) == int(p['diff_px']), (bb, p)
        # Tower edit footprint at the same shot, from the independent rt2 process.
        tb, _ = img(R / f'B-{k:02}-{SHOTS[k]}.bgra')
        tower = (tb != ref).any(axis=2)
        tys, txs = np.nonzero(tower)
        cheb = int(min(np.maximum(np.abs(tys - y), np.abs(txs - x)).min() for y, x in zip(ys, xs))) if len(tys) else -1
        # Local contrast: max channel spread of A in the 3x3 around each changed pixel.
        spread = []
        for y, x in zip(ys, xs):
            win = a[max(y - 1, 0):y + 2, max(x - 1, 0):x + 2, :3]
            spread.append(int((win.max(axis=(0, 1)) - win.min(axis=(0, 1))).max()))
            pix.append(dict(id=n + 1, check=p['check'], x=x, y=y,
                            A_rgb=' '.join(map(str, a[y, x, 2::-1])), B_rgb=' '.join(map(str, b[y, x, 2::-1])),
                            dR=int(d[y, x, 2]), dG=int(d[y, x, 1]), dB=int(d[y, x, 0]), dA=int(d[y, x, 3]),
                            ref_eq_A=bool((ref[y, x] == a[y, x]).all())))
        res.append(dict(
            id=n + 1, check=p['check'], shot=p['shot'], loop_i=i, prev_shot=SHOTS[prev] if prev is not None else '-',
            draws_since_shadow_clear=since, px=len(xs), bbox=bb, comps8='+'.join(map(str, label8(ys, xs))),
            peak=int(np.abs(d).max()), sse_rgb=int((d[..., :3].astype(np.int64) ** 2).sum()),
            hist=' '.join(f'{v}x{c}' for v, c in sorted(Counter(np.abs(d[..., :3][m]).max(axis=1).tolist()).items())),
            chan_changed=''.join(c for c, j in (('R', 2), ('G', 1), ('B', 0)) if (d[..., j] != 0).any()),
            alpha_changed=int((d[..., 3] != 0).sum()), mirror_px=int((am != bm).any(axis=2).sum()),
            A_eq_rt2=bool((a == ref).all()), B_eq_rt2=bool((b == ref).all()),
            mirrorA_eq_rt2=bool((am == refm).all()), B_px_vs_rt2=int((b != ref).any(axis=2).sum()),
            tower_px=int(tower.sum()), tower_overlap=int((tower & m).sum()), cheb_to_tower=cheb,
            spread3_min=min(spread), spread3_max=max(spread), sha_A=ha[:16], sha_B=hb[:16], sha_rt2=hr[:16]))
    for nm, ls in (('mismatches', res), ('pixels', pix)):
        with (out / f'{nm}.csv').open('x') as f:
            w = csv.DictWriter(f, fieldnames=list(ls[0]))
            w.writeheader()
            w.writerows(ls)
    # Cross-run hash table for every baseline shot (does the first render reproduce across processes?).
    runs = ['q2-rt1', 'q2-rt2', 'q2-loop1', 'q2-loop2']
    fr = {r: {(x['scene'], x['shot']): x for x in rows(F / r / 'frames.csv')} for r in runs}
    with (out / 'crossrun.csv').open('x') as f:
        w = csv.writer(f)
        w.writerow(['scene', 'shot'] + [f'{r}_color' for r in runs] + ['loop_runs_rt2_agree'])
        for key in fr['q2-loop2']:
            c = [fr[r].get(key, {}).get('color', '-') for r in runs]
            w.writerow(list(key) + c + [len(set(c[1:])) == 1])
    # Equal-check noise floor per run: how many must-be-identical comparisons failed, and where.
    with (out / 'floor.csv').open('x') as f:
        w = csv.writer(f)
        w.writerow(['run', 'equal_checks', 'equal_fail', 'loop_checks', 'loop_fail', 'nonloop_fail_detail'])
        for r in runs + ['q1-loop1']:
            ps = rows(F / r / 'pairs.csv')
            eq = [x for x in ps if x['expect'] == 'equal']
            lp = [x for x in eq if x['check'].split('-')[0] in ('repeat', 'with', 'released')]
            nl = [f"{x['check']}/{x['shot']}={x['diff_px']}" for x in eq if x['pass'] == 'false' and x not in lp]
            w.writerow([r, len(eq), sum(x['pass'] == 'false' for x in eq), len(lp),
                        sum(x['pass'] == 'false' for x in lp), ' '.join(nl) or '-'])
    for x in res:
        print(x)
    print((out / 'floor.csv').read_text())


if __name__ == '__main__':
    assert len(sys.argv) == 2
    main(sys.argv[1])
