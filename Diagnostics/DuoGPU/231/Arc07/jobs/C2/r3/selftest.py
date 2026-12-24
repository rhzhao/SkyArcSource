"""Offline tests. Mutated copies live only in jobs/C2/tmp. Source takes are read-only."""
import csv, io, json, tempfile, zlib
from pathlib import Path
import upload as u
HERE = Path(__file__).resolve().parent
O = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406')
SRC = O / 'runs/six2-1-F/data'
done = []

def make(root, name, edit=None, crc=True, meta=None):
    d = root / name / 'data'; d.mkdir(parents=True)
    m = json.loads((SRC / 'nora219.json').read_text())
    t = {f: list(csv.DictReader(io.StringIO((SRC / f).read_text()))) for f in u.FILES}
    if edit: edit(t)
    for f, rows in t.items():
        s = io.StringIO(newline=''); w = csv.DictWriter(s, rows[0].keys(), lineterminator='\n'); w.writeheader(); w.writerows(rows)
        b = s.getvalue().encode(); (d / f).write_bytes(b)
        if crc: m['files_crc32'][f] = f'{zlib.crc32(b):08x}'
    m['rows'] = len(t['nora.csv']); m['run'] = name; m.update(meta or {})
    (d / 'nora219.json').write_text(json.dumps(m)); return d

def at(t, sec): return next(i for i, r in enumerate(t['flight.csv']) if float(r['t']) >= sec)
def put(t, i, n, b):
    t['nora.csv'][i].update(uploads=str(n), charged_bytes=str(b)); t['route218.csv'][i].update(uploads=str(n), charged=str(b))
def bad(name, d, word):
    r = u.run([d])['takes'][0]; assert not r['ok'] and word in r['error'], (name, r); done.append(name)
def ok(name, cond): assert cond, name; done.append(name)

assert u.union([(0, 10), (5, 12), (6, 8), (20, 21)]) == 13; done.append('union with triple overlap')
with tempfile.TemporaryDirectory(dir=HERE / 'tmp') as td:
    td = Path(td); base = u.analyse(SRC)
    same = u.analyse(make(td, 'same')); ok('rewritten copy unchanged', same['windows'] == base['windows'])

    def edge(t):
        for x in ('flight.csv', 'nora.csv'): t[x][at(t, 7.37)]['t'] = '7.37000'
        put(t, at(t, 7.37), 1, 5)
        i = at(t, 8.60)
        for x in ('flight.csv', 'nora.csv'): t[x][i]['t'] = '8.60000'
        put(t, i, 1, 7)
    r = u.analyse(make(td, 'edge', edge)); w = r['windows']
    ok('7.37 included, 8.60 only in dome', w['sub']['bytes'] == 5 and w['dome']['bytes'] == 2665020 + 7 and w['town']['bytes'] == 2665020 + 12)
    ok('nested windows billed once in partition', sum(p['bytes'] for p in r['partition'].values()) == r['total']['bytes'] == base['total']['bytes'] + 12)

    def skip_in(t): t['flight.csv'][at(t, 8.0)]['skips'] = '1'
    def skip_after(t): t['flight.csv'][at(t, 8.6)]['skips'] = '1'
    for n, f in (('skip inside', skip_in), ('skip before next row', skip_after)):
        x = u.analyse(make(td, n.replace(' ', ''), f)); ok(n + ' voids zero proof', x['windows']['sub']['uploads'] == 0 and x['windows']['sub']['zero'] is None)
        p = u.pair(base, x)['windows']['sub']; ok(n + ' blocks pair', not p['comparable'] and p['both_zero'] is None)

    def cut(t):
        for f in t: del t[f][at({'flight.csv': t['flight.csv']}, 8.0) if f == 'flight.csv' else n:]
    n = at({'flight.csv': list(csv.DictReader(io.StringIO((SRC / 'flight.csv').read_text())))}, 8.0)
    x = u.analyse(make(td, 'cut', cut)); ok('truncated route gives null, not zero', x['windows']['sub']['uploads'] is None and x['windows']['east']['zero'] is None and 'incomplete route' in x['warnings'])

    def heat(t):
        for r in t['flight.csv'][at(t, 15.0):]: r['thermal'] = '2'
    x = u.analyse(make(td, 'heat', heat)); ok('thermal change blocks pair', len(x['heat']) == 2 and 'thermal' in u.pair(base, x)['windows']['town']['blocks'])
    def gpu(t): t['flight.csv'][at(t, 8.0)]['status'] = '5'
    x = u.analyse(make(td, 'gpu', gpu)); ok('failed GPU command drops timing, keeps uploads', x['windows']['sub']['gpu_ms'] is None and x['windows']['sub']['zero'] is True)
    def more(t): put(t, at(t, 8.0), 1, 99)
    x = u.analyse(make(td, 'more', more)); ok('one side uploaded', u.pair(base, x)['windows']['sub']['both_zero'] is False)

    bad('CRC', make(td, 'crc', more, crc=False), 'CRC')
    def one(t): t['route218.csv'][at(t, 8.0)]['uploads'] = '1'
    bad('tables disagree', make(td, 'one', one), 'tables differ')
    def half(t): put(t, at(t, 8.0), 1, 0)
    bad('count without bytes', make(td, 'half', half), 'without bytes')
    def back(t): t['nora.csv'][50]['serial'] = '7'
    bad('serial', make(td, 'back', back), 'serial')
    d = make(td, 'gone'); (d / 'route218.csv').unlink(); bad('missing table', d, 'missing')
    r = u.run([SRC, SRC]); ok('same take twice refused', [t['ok'] for t in r['takes']] == [True, False] and not r['pairs'])
    out = td / 'x.json'; ok('exit codes', u.main([str(SRC), '--json', str(out)]) == 0 and u.main([str(SRC), str(d)]) == 1)
    try: u.main([str(SRC), '--json', str(out)])
    except FileExistsError: done.append('never overwrites output')
    else: raise AssertionError('overwrite')
(HERE / 'selftest.json').write_text(json.dumps(dict(passed=len(done), tests=done), indent=1) + '\n')
print('PASS', len(done))
