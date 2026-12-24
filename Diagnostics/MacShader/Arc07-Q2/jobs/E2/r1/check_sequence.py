#!/usr/bin/env python3
"""check_sequence.py <run dir> <stderr log> [<other run dir> <other log>]
Validates one MAC_SEQUENCE run, and pairs two runs by serial. Offline GPU time is not FPS."""
from pathlib import Path
import csv, sys
POSE = ('t', 'eye_x', 'eye_y', 'eye_z', 'px', 'py', 'pz')
def load(folder, log):
    p = Path(folder); rd = lambda n: list(csv.DictReader(open(p/n)))
    o, route, draw = rd('observed.csv'), rd('routes.csv'), rd('draws.csv'); ids = [int(x['serial']) for x in o]; bad = []
    def need(ok, msg):
        if not ok: bad.append(msg)
    need(len(ids) > 1 and ids == list(range(ids[0], ids[0]+len(ids))), 'serials not consecutive')
    need({x['rep'] for x in o} == {'0'} and len({x['role'] for x in o}) == 1 and o[0]['role'] in ('time', 'read'), 'rep/role')
    need(len({x['library'] for x in o}) == 1, 'library changed')
    need([(x['serial'], x['role']) for x in route] == [(x['serial'], x['role']) for x in o], 'routes do not match frames')
    # A frame may legitimately show no facade: such frames are counted below, not failed.
    drawn = list(dict.fromkeys(int(x['serial']) for x in draw)); need(drawn == [i for i in ids if i in set(drawn)], 'draws out of order')
    alt = {}
    for x in draw: alt[x['serial']] = alt.get(x['serial'], 0) + int(x['alternate'])
    need(all(int(x['active_draws']) == alt.get(x['serial'], 0) for x in route), 'active draws do not match draws')
    for x in o: need(abs(float(x['t']) - ((int(x['serial'])-1)/30-2)) < 1e-5, f"clock {x['serial']}")
    for a, b in zip(o, o[1:]):
        need(4 < sum((float(b[k])-float(a[k]))**2 for k in POSE[4:])**.5 < 10, f"step {a['serial']}-{b['serial']}")
        need(float(b['gpu_start']) >= float(a['gpu_end']), f"GPU order {b['serial']}")
    text = Path(log).read_text(errors='replace'); rows = [x[x.index(tag):].split(',') for x in text.splitlines() for tag in ('MAC_SEQ_WARM,', 'MAC_SEQ,') if tag in x]
    warm = [x for x in rows if x[0] == 'MAC_SEQ_WARM']; seq = [x for x in rows if x[0] == 'MAC_SEQ']
    need([(int(x[1]), int(x[2])) for x in warm] == [(ids[0], i) for i in range(4)], 'preheat')
    need([(int(x[1]), int(x[2])) for x in seq] == [(i, 2+4*(i-1)) for i in ids], 'pose evidence')
    d = {}
    for x in draw: d.setdefault(int(x['serial']), []).append((x['page'], x['first_index'], x['end_index'], x['index_bytes']))
    print(f"{p.name}: {ids[0]}..{ids[-1]} {o[0]['role']} library={o[0]['library']} heat={sorted({x['heat'] for x in o})} uploads={sum(int(x['uploads']) for x in o)} no_facade_frames={len(ids)-len(drawn)}", 'FAIL '+'; '.join(bad[:6]) if bad else 'ok')
    return bad, dict(zip(ids, o)), {int(x[1]): x[3:] for x in seq}, d
def main(a):
    if len(a) not in (2, 4): raise SystemExit(__doc__)
    A = load(*a[:2]); fail = bool(A[0])
    if len(a) == 4:
        B = load(*a[2:]); fail |= bool(B[0]); both = sorted(A[1].keys() & B[1].keys())
        diff = lambda f: [i for i in both if f(A, i) != f(B, i)]
        report = {'pose': diff(lambda r, i: [r[1][i][k] for k in POSE]), 'library': diff(lambda r, i: r[1][i]['library']),
                  'draw ranges': diff(lambda r, i: r[3].get(i)), 'residency': diff(lambda r, i: r[2].get(i))}
        same = min(A[1]) == min(B[1]); fail |= not both or not same or any(report.values())
        print(f'pairs={len(both)} same_start={same}')
        for k, v in report.items(): print(f"{k} {'differs at '+str(len(v))+' serials, first '+str(v[0]) if v else 'equal'}")
        if fail: print('NOT a strict pair')
    return int(fail)
if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
