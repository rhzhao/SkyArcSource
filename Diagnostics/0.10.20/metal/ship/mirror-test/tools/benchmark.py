#!/usr/bin/env python3
"""Repeated headless CPU measurements, detached from rendering and report generation."""
import argparse
import csv
import hashlib
import json
import platform
import resource
import statistics
import subprocess
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser()
p.add_argument('binary', type=Path)
p.add_argument('--runs', type=int, default=21)
args = p.parse_args()
if args.runs < 1:
    p.error('runs must be positive')
engine = args.binary.resolve()
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
expected = {c['name']: c['rust_sha256'] for c in json.loads(
            (root/'reports/summary.json').read_bytes())['cases']}
data = {name: [] for name in expected}
with tempfile.TemporaryDirectory(prefix='skyarc-bench-') as work:
    dest = Path(work)
    for i in range(args.runs + 1):
        subprocess.run([str(engine), str(root/'fixtures/inputs'), work],
                       check=True, stdout=subprocess.DEVNULL)
        with (dest/'timing.csv').open() as f:
            timing = list(csv.DictReader(f))
        if [r['name'] for r in timing] != list(expected):
            raise ValueError('benchmark case mismatch')
        for row in timing:
            name = row['name']
            if sha(dest/(name+'.bin')) != expected[name]:
                raise ValueError('non-repeatable output for '+name)
            if i:
                data[name].append(row)
rss = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
summary = dict(platform=platform.system(), machine=platform.machine(), runs=args.runs,
               warmup=1, sha256=sha(engine), max_rss_bytes=rss if platform.system() == 'Darwin' else rss*1024,
               cases=[])
for name, results in data.items():
    def median(k):
        return statistics.median(float(r[k]) for r in results)
    summary['cases'].append(dict(name=name, steps=int(results[0]['steps']),
        median_time_ms=median('total_ns')/1e6, median_mean_us=median('mean_ns')/1000,
        median_p95_us=median('p95_ns')/1000, max_us=max(int(r['max_ns']) for r in results)/1000))
print(json.dumps(summary, indent=2))
