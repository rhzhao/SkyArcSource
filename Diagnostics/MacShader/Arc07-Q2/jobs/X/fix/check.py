"""python3 -B check.py <run dir>...   verify finished X runs from their own files. Reads only.
   python3 -B check.py --selftest      planted faults must all be found."""
import csv, sys, tempfile
from pathlib import Path
if not __debug__: raise RuntimeError('assertions required')
X2 = '67d7530bbdff079d0ca16c2e3417426330bcc2d8aba77bb71e3a6c8ea53078c7'
R1 = '106c504f751823bc27ca6366d18b08b2ad99078260671509cdd4f47fa6991467'
F = 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378'
def rows(p):
    with open(p, newline='') as f: r = csv.DictReader(f); return r.fieldnames, list(r)
def check(root):
    head, sw = rows(root/'switch.csv'); cols, ob = rows(root/'observed.csv'); _, dr = rows(root/'draws.csv')
    assert head[-2:] == ['resolve_arm', 'resolve_sha'] and cols[-2:] == ['heat_before', 'read_blits'], 'columns'
    assert sw and len(sw) == len(ob), 'row count'
    kinds = {(r['variant'], r['resolve_arm']) for r in sw}; assert len(kinds) == 1, 'mixed arms'
    (kind, arm), = kinds
    want = {('F','none'): (F,'none'), ('B','none'): (X2,'none'), ('C','none'): (X2,'none'),
            ('D','base'): (X2,X2), ('D','r1'): (X2,R1), ('N','base'): (X2,X2)}
    assert (kind, arm) in want, 'impossible arm'
    drawn = {(r['serial'], r['rep']) for r in dr}; warm = {}
    for i, (s, o) in enumerate(zip(sw, ob)):
        assert all(s[k] == o[k] for k in ('serial','rep','role')), 'row order'
        assert (s['src'], s['resolve_sha']) == want[kind, arm], 'digest'
        assert (s['aux'], s['resolve'], s['mask']) == tuple(str(kind in t).lower() for t in ('CDN','DN','CD')), 'flags'
        assert int(s['applied']) == (0 if kind == 'F' else i+1), 'applied'
        assert (s['serial'], s['rep']) in drawn, 'draw record'
        assert (int(o['read_blits']) > 0) == (o['role'] == 'read'), 'blits'
        assert int(o['heat']) >= 0 and int(o['heat_before']) >= 0, 'heat'
        if o['role'] == 'warm': warm[o['serial']] = warm.get(o['serial'], 0)+1
        if o['role'] == 'time':
            assert warm.get(o['serial'], 0) >= 2, 'warm frames'
            assert int(o['uploads']) == int(o['charged']) == 0, 'upload'
    return kind, arm, len(sw)
def selftest():
    sh = 'serial,rep,role,variant,aux,resolve,mask,applied,src,resolve_arm,resolve_sha'.split(',')
    oh = 'serial,rep,role,uploads,charged,heat,allocated,heat_before,read_blits'.split(',')
    def make(d, kind='D', arm='r1', sha=R1, warm=2, edit=lambda s, o, x: None):
        d.mkdir(); roles = ['warm']*warm+['time']
        s = [dict(zip(sh, map(str, [325, i, r, kind, str(kind in 'CDN').lower(), str(kind in 'DN').lower(), str(kind in 'CD').lower(), i+1, X2, arm, sha]))) for i, r in enumerate(roles)]
        o = [dict(zip(oh, map(str, [325, i, r, 9*(i == 0), 9*(i == 0), 0, 1, 0, 0]))) for i, r in enumerate(roles)]
        x = [dict(serial='325', rep=str(i), page='1') for i in range(len(roles))]; edit(s, o, x)
        for n, h, a in (('switch', sh, s), ('observed', oh, o), ('draws', ['serial','rep','page'], x)):
            with open(d/(n+'.csv'), 'w', newline='') as f: w = csv.DictWriter(f, h); w.writeheader(); w.writerows(a)
        return d
    with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent/'tmp') as t:
        t = Path(t); assert check(make(t/'r1')) == ('D','r1',3) and check(make(t/'base', arm='base', sha=X2)) == ('D','base',3)
        faults = dict(
            digest=dict(sha=X2), arm=dict(arm='base'), wrong_kind=dict(kind='C'), warm=dict(warm=1),
            upload=dict(edit=lambda s, o, x: o[-1].update(uploads='1')), charged=dict(edit=lambda s, o, x: o[-1].update(charged='64')),
            blit=dict(edit=lambda s, o, x: o[-1].update(read_blits='1')), lost=dict(edit=lambda s, o, x: x.pop()),
            mixed=dict(edit=lambda s, o, x: s[-1].update(resolve_arm='base')), skipped=dict(edit=lambda s, o, x: s[-1].update(applied='2')))
        for n, k in faults.items():
            d = make(t/n, **k)
            try: check(d)
            except AssertionError: continue
            raise SystemExit('missed fault: '+n)
    print('selftest ok', len(faults))
if __name__ == '__main__':
    assert len(sys.argv) > 1, __doc__
    if sys.argv[1:] == ['--selftest']: selftest()
    else:
        for p in sys.argv[1:]: print(p, *check(Path(p)))
