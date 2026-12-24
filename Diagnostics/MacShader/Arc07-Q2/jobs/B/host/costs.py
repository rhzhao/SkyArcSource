"""Selection cost and page choices. Reads files only.
costs.py --table selector.csv [--need-mixed]   bench output against B/r2/route.csv
costs.py <batch> [...]                         complete W runs of a native04 batch"""
from pathlib import Path
import collections, csv, json, re, sys
M = Path(__file__).resolve().parents[3]
rows = lambda p: list(csv.DictReader(open(p)))
route = M / 'jobs/B/r2/route.csv'
want = {int(r['page']): r['r2'] for r in rows(route)} if route.exists() else None


def show(name, pick):
    page = [p for p, x in sorted(pick.items()) if x == '1']
    print(f'{name}: r2 on {len(page)} of {len(pick)} pages: {" ".join(map(str, page)) or "none"}')
    mixed = 0 < len(page) < len(pick)
    if not mixed: print('  Same as F or as W1. A mixed run adds nothing, skip Wc')
    return mixed


if sys.argv[1] == '--table':
    pick = {}
    for r in rows(sys.argv[2]): assert pick.setdefault(int(r['page']), r['r2']) == r['r2'], r
    assert sorted(pick) == list(range(1, 23))
    if want is None: print('B/r2/route.csv is missing: run B/r2/check.sh, then this again')
    else: assert pick == want, 'bench and B/r2/route.csv disagree'
    if not show('selector.csv', pick) and '--need-mixed' in sys.argv: sys.exit(3)
else:
    names = []
    for batch in sys.argv[1:]:
        for p in sorted((M / 'logs').glob(batch + '*-W*.json')):
            d = json.loads(p.read_text())
            if re.fullmatch(re.escape(batch) + r'(r\d+)?-\d+-W\w+', p.stem) and d.get('complete'):
                assert d['binary'] == 'native04', p.stem
                names.append(p.stem)
    assert names, 'no complete run'
    for n in names:
        seen, use = {}, collections.Counter()
        multi = rows(M / 'runs' / n / 'multi.csv')
        for r in multi:
            now = (r['clean'], int(r['clean_ns']))
            assert seen.setdefault(int(r['page']), now) == now, f'{n}: a page was selected twice'
            for k in ('bind_switch', 'draw_switch', 'draws'): use[k] += int(r[k])
        frames = len({(r['serial'], r['rep']) for r in multi})
        print(f'{n}: per frame', ', '.join(f'{k} {v / frames:.2f}' for k, v in use.items()))
        if {c for c, _ in seen.values()} == {'-'}: print('  no selection in this run'); continue
        ns = [t for _, t in seen.values()]
        print(f'  selection at upload: {len(ns)} pages, sum {sum(ns) / 1e6:.3f} ms, largest {max(ns) / 1e6:.3f} ms. Not in gpu_ms or cpu_ms')
        show('  ' + n, {p: c for p, (c, _) in seen.items()})
