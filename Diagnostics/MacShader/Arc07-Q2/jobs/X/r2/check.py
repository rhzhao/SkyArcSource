"""python3 -B check.py <run dir>...   verify finished X runs, either period, from their own files. Reads only.
   python3 -B check.py --selftest      planted faults must all be found, each for its own reason."""
import csv, json, sys, tempfile
from pathlib import Path
if not __debug__: raise RuntimeError('assertions required')
H = Path(__file__).resolve().parent; PIN = json.loads((H/'pins.json').read_text())
I, O = PIN['input'], PIN['output']
F = [I['bench219/F/daylight.metal'], I['bench219/F/clear_dusk.metal']]
LIB = [dict(store=I['pilot231.metal'], r1=I['xresolve_r1.metal'], r2=O['host/xresolve_r2.metal']),
       dict(store=O['host/pilot231_clear_dusk.metal'], r1=O['host/xresolve_r1_clear_dusk.metal'], r2=O['host/xresolve_r2_clear_dusk.metal'])]
assert len({*F, *(v for d in LIB for v in d.values())}) == 8
def rows(p):
    with open(p, newline='') as f: r = csv.DictReader(f); return r.fieldnames, list(r)
def want(kind, arm, p):
    L = LIB[p]
    return {('F','none'): (F[p],'none'), ('B','none'): (L['store'],'none'), ('C','none'): (L['store'],'none'), ('D','base'): (L['store'],L['store']),
            ('D','r1'): (L['store'],L['r1']), ('D','r2'): (L['store'],L['r2']), ('N','base'): (L['store'],L['store'])}.get((kind, arm))
def check(root):
    head, sw = rows(root/'switch.csv'); cols, ob = rows(root/'observed.csv'); _, dr = rows(root/'draws.csv')
    assert head[-2:] == ['resolve_arm', 'resolve_sha'] and cols[-2:] == ['heat_before', 'read_blits'], 'columns'
    assert sw and len(sw) == len(ob), 'row count'
    kinds = {(r['variant'], r['resolve_arm']) for r in sw}; assert len(kinds) == 1, 'mixed arms'
    libs = {o['library'] for o in ob}; assert len(libs) == 1 and libs <= {'2', '3'}, 'period'
    (kind, arm), = kinds; p = int(libs.pop())-2; pair = want(kind, arm, p); assert pair, 'impossible arm'
    drawn = {(r['serial'], r['rep']) for r in dr}; warm = {}
    for i, (s, o) in enumerate(zip(sw, ob)):
        assert all(s[k] == o[k] for k in ('serial','rep','role')), 'row order'
        assert o['sha'] == F[p], 'program digest'
        assert (s['src'], s['resolve_sha']) == pair, 'digest'
        assert (s['aux'], s['resolve'], s['mask']) == tuple(str(kind in t).lower() for t in ('CDN','DN','CD')), 'flags'
        assert int(s['applied']) == (0 if kind == 'F' else i+1), 'applied'
        assert (s['serial'], s['rep']) in drawn, 'draw record'
        assert (int(o['read_blits']) > 0) == (o['role'] == 'read'), 'blits'
        assert int(o['heat']) >= 0 and int(o['heat_before']) >= 0, 'heat'
        if o['role'] == 'warm': warm[o['serial']] = warm.get(o['serial'], 0)+1
        if o['role'] == 'time':
            assert warm.get(o['serial'], 0) >= 2, 'warm frames'
            assert int(o['uploads']) == int(o['charged']) == 0, 'upload'
    return kind, arm, ('daylight', 'clear_dusk')[p], len(sw)
def selftest():
    sh = 'serial,rep,role,variant,aux,resolve,mask,applied,src,resolve_arm,resolve_sha'.split(',')
    oh = 'serial,rep,role,library,sha,uploads,charged,heat,allocated,heat_before,read_blits'.split(',')
    def make(d, kind='D', arm='r2', p=0, warm=2, pair=None, edit=lambda s, o, x: None):
        d.mkdir(); roles = ['warm']*warm+['time']; src, res = pair or want(kind, arm, p)
        s = [dict(zip(sh, map(str, [325, i, r, kind, str(kind in 'CDN').lower(), str(kind in 'DN').lower(), str(kind in 'CD').lower(), 0 if kind == 'F' else i+1, src, arm, res]))) for i, r in enumerate(roles)]
        o = [dict(zip(oh, map(str, [325, i, r, p+2, F[p], 9*(i == 0), 9*(i == 0), 0, 1, 0, 0]))) for i, r in enumerate(roles)]
        x = [dict(serial='325', rep=str(i), page='1') for i in range(len(roles))]; edit(s, o, x)
        for n, h, a in (('switch', sh, s), ('observed', oh, o), ('draws', ['serial','rep','page'], x)):
            with open(d/(n+'.csv'), 'w', newline='') as f: w = csv.DictWriter(f, h); w.writeheader(); w.writerows(a)
        return d
    legal = [('F','none'), ('B','none'), ('C','none'), ('D','base'), ('D','r1'), ('D','r2'), ('N','base')]
    pair = lambda p, a, q, b: (LIB[p][a], LIB[q][b])
    (H/'tmp').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=H/'tmp') as t:
        t = Path(t)
        for p in (0, 1):
            for k, a in legal: assert check(make(t/f'{p}{k}{a}', k, a, p)) == (k, a, ('daylight', 'clear_dusk')[p], 3)
        S = lambda **v: lambda s, o, x: s[-1].update(v)
        B = lambda **v: lambda s, o, x: o[-1].update(v)
        faults = dict(
            r1_called_r2=('digest', dict(pair=pair(0,'store',0,'r1'))), r2_called_r1=('digest', dict(arm='r1', pair=pair(0,'store',0,'r2'))),
            base_called_r2=('digest', dict(pair=pair(0,'store',0,'store'))),
            day_resolve_at_dusk=('digest', dict(p=1, pair=pair(1,'store',0,'r2'))), day_store_at_dusk=('digest', dict(p=1, pair=pair(0,'store',1,'r2'))),
            day_r1_at_dusk=('digest', dict(arm='r1', p=1, pair=pair(1,'store',0,'r1'))), dusk_at_day=('digest', dict(pair=pair(1,'store',1,'r2'))),
            day_pair_at_dusk=('digest', dict(p=1, pair=pair(0,'store',0,'r2'))), day_B_at_dusk=('digest', dict(kind='B', arm='none', p=1, pair=(LIB[0]['store'],'none'))),
            day_F_at_dusk=('digest', dict(kind='F', arm='none', p=1, pair=(F[0],'none'))), program=('program digest', dict(p=1, edit=B(sha=F[0]))),
            two_periods=('period', dict(edit=B(library='3'))), no_period=('period', dict(edit=lambda s, o, x: [r.update(library='0') for r in o])),
            C_with_r2=('impossible arm', dict(kind='C', pair=pair(0,'store',0,'r2'))), N_with_r2=('impossible arm', dict(kind='N', pair=pair(0,'store',0,'r2'))),
            r3=('impossible arm', dict(arm='r3', pair=pair(0,'store',0,'r2'))), mixed=('mixed arms', dict(edit=S(resolve_arm='r1'))),
            flags=('flags', dict(edit=S(mask='false'))), skipped=('applied', dict(edit=S(applied='2'))), lost=('draw record', dict(edit=lambda s, o, x: x.pop())),
            warm=('warm frames', dict(warm=1)), upload=('upload', dict(edit=B(uploads='1'))), charged=('upload', dict(edit=B(charged='64'))), blit=('blits', dict(edit=B(read_blits='1'))))
        for n, (why, k) in faults.items():
            d = make(t/n, **k)
            try: check(d)
            except AssertionError as e:
                if str(e).split('\n')[0] == why: continue
                raise SystemExit(f'{n}: wrong reason {e}')
            raise SystemExit('missed fault: '+n)
    print('selftest ok', 2*len(legal), 'good', len(faults), 'faults')
if __name__ == '__main__':
    assert len(sys.argv) > 1, __doc__
    if sys.argv[1:] == ['--selftest']: selftest()
    else:
        for p in sys.argv[1:]: print(p, *check(Path(p)))
