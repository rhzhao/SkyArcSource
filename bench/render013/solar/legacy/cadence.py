"""Verify time-weighted cadence on the same subset across the long and short flights."""
from statistics import mean
from compare import IDS, intervals, load, rows, stats, write
from detail import e, out, p, unique, x

CORE = {f"{n:02}" for n in range(1, 57) if (n - 1) % 14 in (5, 6)}


def summarize(folder, version, run, output):
    raw = load(folder, 'timing') if run == 'long' else rows(folder / 'flight.csv')
    results = {r['id']: r for r in rows(folder / 'results.csv') if r['id'] in IDS}
    ids = set(results)
    assert ids == {'long': set(IDS), 'short': CORE, 'night': set(IDS[42:])}[run]
    for row in raw:
        assert row['id'] in ids
        assert row['status'] == '4' and row['quality'] == row['fx'] == row['rt'] == '1'
        assert row['interrupted'] == row['low_power'] == row['mist_test'] == row['full_mirror'] == '0'
        assert tuple(row[k] for k in ('w','h','out_w','out_h')) == ('1536','1081','2853','2007')
    iv = intervals(raw)
    city = {a['id'] for a, *_ in iv if a['city'] == '1'}
    assert city.issuperset(ids & CORE)
    groups = {'all': ids, 'city': city, 'core': CORE, 'city_sun': city - set(IDS[42:]),
              'city_night': city & set(IDS[42:]), 'core_sun': CORE - set(IDS[42:]),
              'core_night': CORE & set(IDS[42:]), 'sea_vista': set(IDS[10::14])}
    for name, members in groups.items():
        target = members & ids
        if not target:
            continue
        sub = [item for item in iv if item[0]['id'] in target]
        data = stats(sub)
        assert {a['id'] for a, *_ in sub} == target
        data.update(mean_gap_ms=mean(i[3] for i in sub),
                    mean_gpu_end_gap_ms=1000*mean(float(b['gpu_end_s']) - float(a['gpu_end_s']) for a,b,*_ in sub),
                    worst_1s=min(int(results[i]['worst_1s']) for i in target))
        heat = sorted({r['thermal'] for r in raw if r['id'] in target and float(r['t']) >= 0})
        output.append(dict(version=version, run=run, group=name, count=len(target), heat='/'.join(heat),
                           **{k:round(v,4) for k,v in data.items()}, ids=' '.join(sorted(target))))


if __name__ == '__main__':
    output = []
    for version, name, primary, short in [('159.1', 183, x/'phone', x/'hot'), ('185', 185, p, p)]:
        summarize(unique(primary, f'timing-{name}-*'), version, 'long', output)
        summarize(unique(short, f'city-{name}-*'), version, 'short', output)
    summarize(unique(p/'night-check', 'timing-185-*'), '185', 'night', output)
    write(out / 'cadence.csv', output)
