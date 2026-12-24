"""Offline recheck of runs made by native05. Reads only.

python3 -B check.py <run folder> [more run folders of the same batch]

First the unchanged E1/r2 check, by column name. Then
- slot_switches, slot_drawn_switches: every change of library, recomputed from multi.csv.
- page_switches, drawn_switches: still F against not F, as in all earlier runs.
- no routed page carries a material key above 67.
- MAC_MATH: which compile used which fields. One batch must be all safe or all normal.
"""
from pathlib import Path
import csv, importlib.util, json, sys

HERE = Path(__file__).resolve().parent
M = HERE.parents[2]
spec = importlib.util.spec_from_file_location('e1r2_check', M / 'jobs/E1/r2/check.py')
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)
F = ('d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378', '01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc')


def flips(v):
    return sum(a != b for a, b in zip(v, v[1:]))


def slots(d):
    read = lambda n: list(csv.DictReader((d / n).open()))
    pages = {}
    for r in read('multi.csv'): pages.setdefault((r['serial'], r['rep']), []).append(r)
    adjacent = same = 0
    for f in read('routes.csv'):
        rows = pages[f['serial'], f['rep']]
        bound = [int(r['slot']) for r in rows if r['bound'] == '1']
        # Several draws of one page never change the library, so one entry per drawn page is enough.
        drawn = [int(r['slot']) for r in rows if int(r['draws'])]
        want = [flips(bound), flips(drawn), flips([s > 0 for s in bound]), flips([s > 0 for s in drawn])]
        got = [int(f[k]) for k in ('slot_switches', 'slot_drawn_switches', 'page_switches', 'drawn_switches')]
        assert got == want, f'{f["serial"]}/{f["rep"]}: recorded {got}, recomputed {want}'
        for r in rows: assert r['slot'] == '0' or int(r['mask'], 16) >> 68 == 0, f'page {r["page"]}: key above 67 was routed'
        adjacent += want[0] - want[2]
        same += len(bound) - 1 - want[0]
    return adjacent, same


def math(env, log):
    """Set of (name, wanted mode, library, mathMode, mathFloatingPointFunctions)"""
    seen = {tuple(l.rstrip('\n').split(',')[1:]) for l in log.splitlines() if l.startswith('MAC_MATH,')}
    if 'MAC_MATH' not in env:
        assert not seen, 'MAC_MATH lines without the option'
        return 'normal'
    assert env['MAC_MATH'] == 'safe' and env['SKYARC_READ'] == '1'
    base = F[int(env['SKYARC_PERIOD'])]
    want = {('F', 'safe', base)}
    if 'MAC_MULTI' in env:
        first = {}
        for r in old.load(Path(env['MAC_MULTI']).read_text()): first.setdefault(r[3], r[0])
        want |= {(n, 'safe', h) for h, n in first.items()}
    elif 'MAC_DIGEST' in env: want.add(('single', 'safe', env['MAC_DIGEST']))
    default = [x for x in seen if x[1] == 'default']
    assert len(default) == 1 and default[0][0::2][:2] == ('original', base), f'original library: {default}'
    assert {x[:3] for x in seen if x[1] != 'default'} == want, f'safe compiles {seen}, expected {want}'
    assert all(x[3:] == ('0', '1') for x in seen if x[1] == 'safe') and len(seen) == len(want) + 1, seen
    assert default[0][3:] != ('0', '1'), 'the original library is already compiled safe: the comparison means nothing'
    return f'safe (original library mathMode={default[0][3]} functions={default[0][4]})'


def run(folder, log=None):
    d = Path(folder)
    old.run(d)
    meta = json.loads((d / 'run_meta.json').read_text())
    adjacent, same = slots(d)
    mode = math(meta['env'], (Path(log) if log else M / 'logs' / (meta['name'] + '.log')).read_text(errors='replace'))
    text = (d / 'EXPERIMENT.txt').read_text()
    assert ('MAC_MATH=safe' in text) == (mode != 'normal'), 'EXPERIMENT.txt disagrees'
    if mode != 'normal':
        assert all(r['role'] in ('warm', 'read') for r in csv.DictReader((d / 'observed.csv').open()))
    print(f'  changes between two candidates {adjacent}, binds of the library already bound {same}, math {mode}')
    return meta['exe_sha'], mode


if __name__ == '__main__':
    if len(sys.argv) < 2: sys.exit(__doc__)
    kinds = {run(a) for a in sys.argv[1:]}
    assert len(kinds) == 1, f'not one batch: {kinds}'
