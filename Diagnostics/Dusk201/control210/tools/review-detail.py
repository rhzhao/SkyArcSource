#!/usr/bin/env python3
"""Alternate releases on one host. Use identical capture.rs, --measure and quality settings."""
import argparse
import csv
import json
import math
import subprocess
from pathlib import Path

def run(before, after, output):
    for cycle in range(1, 4):
        for width in (1920, 1536):
            variants = [('before', before), ('after', after)]
            if (cycle + (width == 1536)) % 2 == 0:
                variants.reverse()
            for label, binary in variants:
                target = output / f'{width}-{cycle}-{label}'
                print(target, flush=True)
                cmd = [binary.resolve(), '--shots', target, str(width), '--review', '--measure']
                if width == 1536:
                    cmd.append('--phone')
                with target.with_suffix('.log').open('w') as log:
                    subprocess.run(cmd, check=True, stdout=log, stderr=log)

def summarize(output):
    measured = []
    scenes = []
    for width in (1920, 1536):
        reference = None
        for cycle in range(1, 4):
            for label in ('before', 'after'):
                filename = output / f'{width}-{cycle}-{label}' / 'review.csv'
                with filename.open() as source:
                    values = list(csv.DictReader(source))
                ticks = [(v['scene'], int(v['tick'])) for v in values]
                if reference is None:
                    reference = ticks
                    scenes = list(dict.fromkeys(s for s, _ in ticks))
                if ticks != reference or len(set(ticks)) != 480 or len(scenes) != 5:
                    raise ValueError(f'scenario mismatch in {filename}')
                for v in values:
                    measured.append(dict(width=width, cycle=cycle, version=label, **v))
    with (output / 'frames.csv').open('w') as file:
        writer = csv.DictWriter(file, fieldnames=list(measured[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(measured)
    report = {}
    for width in (1920,1536):
        metrics = {}
        for scene in ['combined', *scenes]:
            row = {}
            for label in ('before','after'):
                times = sorted(int(v['completed_us']) for v in measured if v['version'] == label
                               and v['width'] == width and scene in ('combined',v['scene']))
                if len(times) != (1440 if scene == 'combined' else 288):
                    raise ValueError('unexpected frame count')
                row[label] = [times[math.ceil(p*len(times))-1] for p in (0.50, 0.95)]
            metrics[scene] = row
            print(width, scene, row['before'], row['after'])
        report[width] = metrics
    (output / 'timings.json').write_text(json.dumps(report, indent=2)+'\n')

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--compare', type=Path, nargs=2, metavar=('BASELINE', 'CANDIDATE'))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if args.compare:
        run(*args.compare, args.output)
    summarize(args.output)
