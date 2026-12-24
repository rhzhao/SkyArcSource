#!/usr/bin/env python3
"""Reads finished runs only. No GPU, no writes.

check.py <run dir> <log>                              one MAC_SEQUENCE run of an X host
check.py <run dir> <log> <other run dir> <other log>  both, then a strict pair from the same start (F against X, or F against F)
General sequence rules come from E2's check_sequence.py. The X evidence is checked here.
"""
from pathlib import Path
import csv, hashlib, importlib.util, sys

M = Path('/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2')
E2 = M/'jobs/E2/r1/check_sequence.py'
E2_SHA = 'bf8763778780ddd3f0cfd006bc27ff294e1bdc964db8105a45a2df7b57c3c17f'
X2 = '67d7530bbdff079d0ca16c2e3417426330bcc2d8aba77bb71e3a6c8ea53078c7'
KNOWN = {'none': 'none', 'base': X2, 'r1': '106c504f751823bc27ca6366d18b08b2ad99078260671509cdd4f47fa6991467'}
ARMS = {'F': ('none',), 'B': ('none',), 'C': ('none',), 'N': ('base',), 'D': None}
FULL, PLANAR = 1536*1081*4, 768*541*4


def general():
    assert hashlib.sha256(E2.read_bytes()).hexdigest() == E2_SHA, 'E2 checker changed'
    spec = importlib.util.spec_from_file_location('e2_sequence', E2)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def rows(p):
    with open(p, newline='') as f: return list(csv.DictReader(f))


def x_run(folder, log):
    """Raises AssertionError with the reason."""
    d = Path(folder)
    sw, ob, route = rows(d/'switch.csv'), rows(d/'observed.csv'), rows(d/'routes.csv')
    assert ob and len(sw) == len(ob) == len(route), 'row count'
    kinds = {(r['variant'], r['resolve_arm'], r['src'], r['resolve_sha']) for r in sw}
    assert len(kinds) == 1, 'mixed arms'
    (kind, arm, src, digest), = kinds
    assert kind in ARMS and (arm in ARMS[kind] if ARMS[kind] else arm != 'none'), 'impossible arm'
    # These digests are daylight libraries. A dusk host must state its own, checked against its log below.
    day = ob[0]['library'] == '2'
    assert (not day or digest == KNOWN.get(arm, digest)) and (arm == 'none' or len(digest) == 64), 'resolve digest'
    for i, (s, o) in enumerate(zip(sw, ob)):
        assert all(s[k] == o[k] for k in ('serial', 'rep', 'role')), 'row order'
        assert (s['aux'], s['resolve'], s['mask']) == tuple(str(kind in t).lower() for t in ('CDN', 'DN', 'CD')), 'flags'
        assert int(s['applied']) == (0 if kind == 'F' else i + 1), 'applied'
        assert src == o['sha'] if kind == 'F' else (src == X2 if day else len(src) == 64), 'store digest'
        assert (int(o['read_blits']) > 0) == (o['role'] == 'read') and o['planar'] == 'true', 'blits'
        assert int(o['heat']) >= 0 and int(o['heat_before']) >= 0, 'heat'
    assert all(int(r['pages']) == 22 and int(r['active_draws']) == int(r['switches']) == 0 for r in route), 'F route'
    text = Path(log).read_text(errors='replace')
    pre = [l[l.index('MAC_SEQ_X,'):].split(',')[1:] for l in text.splitlines() if 'MAC_SEQ_X,' in l]
    proof = ['none']*3 if kind == 'F' else [arm, src, digest]
    assert pre == [[ob[0]['serial'], str(i), kind, str(0 if kind == 'F' else i + 1), *proof] for i in range(4)], 'preheat proof'
    linked = [l[l.index('xresolve kind='):].split() for l in text.splitlines() if 'xresolve kind=' in l]
    if kind == 'F': assert not linked, 'F built an X library'
    else: assert linked and all(l[1:3] == [f'kind={kind}', f'resolve={arm}'] and l[4] == f'store={src}'
                                and (arm == 'none' or l[3] == f'sha={digest}') for l in linked), 'compiled library'
    # Pictures: one final frame per read row, both taps or neither. Timing leaves none.
    names = {f"{int(o['serial']):02d}-0000.bgra" for o in ob if o['role'] == 'read'}
    blits = {int(o['read_blits']) for o in ob}
    assert blits in ({0}, {1}, {3}), 'mixed read counts'
    for sub, size, on in (('.', FULL, blits != {0}), ('main', FULL, blits == {3}), ('planar', PLANAR, blits == {3})):
        have = {p.name: p.stat().st_size for p in (d/sub).glob('*.bgra')}
        assert have == ({n: size for n in names} if on else {}), f'pictures in {sub}'
    print(f'{d.name}: X {kind}/{arm} {len(ob)} frames, 4 proved preheats, {dict([(0, "timing only"), (1, "final"), (3, "final+main+planar")])[blits.pop()]} ok')


def main(a):
    if len(a) not in (2, 4): raise SystemExit(__doc__)
    bad = general().main(a)
    for i in range(0, len(a), 2):
        try: x_run(*a[i:i + 2])
        except AssertionError as e:
            print(f'{Path(a[i]).name}: X FAIL {e}')
            bad = 1
    return bad


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
