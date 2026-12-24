"""Cross-check saved outputs against raw.csv using a separate, ms-based implementation."""
import argparse
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from statistics import fmean, quantiles, median


def load(path):
    with path.open(newline='') as f:
        return list(csv.DictReader(f))


def check(ok, why):
    if not ok:
        raise ValueError(why)


def near(actual, expected, tag):
    check(math.isclose(float(actual), expected, abs_tol=1e-8, rel_tol=0), tag)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--out', required=True)
    tag = cli.parse_args().out
    check(re.fullmatch(r'[\w-]+', tag), 'label')
    root = Path(__file__).resolve().parent
    out = root / 'results' / tag
    info = json.loads((out/'index.json').read_text())
    for base, hashes in ((root, info['scripts']), (out, info['outputs'])):
        for name, digest in hashes.items():
            check(Path(name).name == name and sha256((base/name).read_bytes()).hexdigest() == digest, name)
    recs = [r for r in info['runs'] if r['state'] == 'included']
    check(recs, 'no real blocks')
    rows = load(out/'blocks.csv')
    windows = {}
    for rec in recs:
        path, key = Path(rec['path']), rec['key']
        check(sha256((path/'ok').read_bytes()).hexdigest() == rec['ok_sha256'], 'changed ok')
        order = path.name.split('-')[1]
        cols = []
        for s, arm in enumerate(order):
            name = f'{s}{arm}/raw.csv'
            check(sha256((path/name).read_bytes()).hexdigest() == rec['sha256'][name], name)
            cols.append(load(path/name))
        poses = []
        for four in zip(*cols):
            heats = {r['heat'] for r in four}
            eligible = (len(heats)==1 and heats <= set('0123') and all(r['pending']=='false' for r in four))
            poses.append((int(four[0]['id']), int(four[0]['ms']), eligible, [float(r['gpu_ms']) for r in four]))
        checked = 0
        for r in rows:
            if r['block'] != key:
                continue
            first = int(r['first']) if r['first'] else None
            def phase(ms):
                if r['phase'] == 'slow30':
                    return first is not None and first <= round(.03*ms) < first+30
                return dict(with_preroll=True, measured=ms>=0, first200=0<=ms<200,
                            next300=200<=ms<500, steady=ms>=500, band40=7800<=ms<=9100)[r['phase']]
            chosen = [ts for leg,ms,p0,ts in poses if leg in info['scopes'][r['scope']]
                      and (r['layer']=='raw' or p0) and phase(ms)]
            check(len(chosen) == int(r['n']), (key,r['scope'],r['phase'],'n'))
            if not chosen:
                continue
            for arm in 'AB':
                xs = [t for ts in chosen for a,t in zip(order,ts) if a == arm]
                near(r[arm+'_ms'], fmean(xs), 'mean')
                near(r[arm+'_p99_ms'], quantiles(xs,n=100,method='inclusive')[98], 'P99')
                if r['phase']=='slow30':
                    if len(chosen) == 30:
                        near(r[arm+'_sum30_ms'], math.fsum(xs)/2, 'sum30')
                    else:
                        check(not r[arm+'_sum30_ms'], 'noncontiguous sum30')
                checked += 1
        if key.startswith('AA'):
            band = [fmean(ts) for leg,ms,p0,ts in poses if leg == 28 and 7800 <= ms <= 9100]
            check(len(band)==40, 'band length')
            windows[key] = [math.fsum(band[j:j+30]) for j in range(11)]
            evidence = [r for r in load(out/'aa_windows.csv') if r['block']==key]
            check(len(evidence) == 11, 'window count')
            for line, expected in zip(evidence, windows[key]):
                near(line['mean_sum30_ms'], expected, 'AA window')
        print(key, len(poses)*4, 'raw frames,', checked, 'arm means and P99s verified')
    for row in load(out/'selection.csv'):
        refs = row['train'].split('|') if row['train'] else []
        check(row['block'] not in refs and len(set(refs)) == len(refs), 'leakage')
        if refs:
            costs = [median(windows[k][j] for k in refs) for j in range(11)]
            near(costs[int(row['first'])-234], max(costs), 'selected window')
        else:
            check(not row['first'], 'missing independent AA')
    print('OK', tag, 'input and output hashes, independent timing and window arithmetic')


if __name__ == '__main__':
    main()
