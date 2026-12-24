#!/usr/bin/env python3
"""Locate the worst one-second window for each leg in the presentation log."""
import csv
import sys
from collections import defaultdict
from pathlib import Path

def windows(filename):
    groups = defaultdict(list)
    with filename.open(encoding='utf-8') as source:
        for row in csv.DictReader(source):
            if float(row['t']) >= 0 and float(row['present_s']) > 0:
                groups[row['id']].append(row)
    result = []
    for n, rows in groups.items():
        times = [float(row['present_s']) for row in rows]
        assert all(a < b for a,b in zip(times, times[1:]))
        j = 0
        best = len(times) + 1
        for i, t in enumerate(times):
            if t + 1 > times[-1]:
                break
            while j < len(times) and times[j] <= t + 1:
                j += 1
            if j - i - 1 >= best:
                continue
            best = j - i - 1
            entry = dict(id=n, period=rows[i]['period'], scene=rows[i]['scene'], worst_1s=best)
            for k in ('t','x','y','z','speed','mach','bank','thermal','streaming'):
                entry[k + '_start'] = rows[i][k]
                entry[k + '_last'] = rows[j-1][k]
        if best > len(times):
            raise ValueError(f'{n} did not last one full second')
        result.append(entry)
    with filename.with_name('results.csv').open(encoding='utf-8') as expected:
        check = {r['id']:int(r['worst_1s']) for r in csv.DictReader(expected) if r['id'].isdigit()}
    assert {r['id']:r['worst_1s'] for r in result} == check
    with filename.with_name('worst.csv').open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f,fieldnames=list(result[0]))
        w.writeheader()
        w.writerows(result)
    print(filename.parent,len(result),'worst windows verified')

if __name__ == '__main__':
    for directory in sys.argv[1:]:
        windows(Path(directory) / 'flight.csv')
