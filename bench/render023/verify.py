"""Audit raw frame pairs without removing first draws, outliers or repeat differences."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image


def rows(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def diff(x, y):
    assert x.shape == y.shape
    if np.array_equal(x, y):
        return (0, 0, 0, -1, -1)
    v = np.abs(x.astype(np.int16) - y).max(2)
    i, j = np.unravel_index(v.argmax(), v.shape)
    return (int((v > 0).sum()), int((v > 8).sum()), int(v.max()), int(j), int(i))


def pixels(path):
    if path.suffix == '.bgra':
        return np.memmap(path, np.uint8, mode='r').reshape(1081, 1536, 4)[:, :, :3]
    with Image.open(path) as im:
        return np.array(im.convert('RGB'))


def mac(run):
    data = rows(run / 'poses.csv')
    assert data and len(data) % 2 == 0
    for n in range(0, len(data), 2):
        a, b = data[n:n + 2]
        keys = ('id', 'weather', 'visibility', 'pose', 'metres', 'fov', 'rt')
        key = tuple(a[k] for k in keys)
        assert key == tuple(b[k] for k in keys)
        for i, r in enumerate((a, b)):
            assert (int(r['frame']), int(r['repeat'])) == (n + i, i)
            assert r['path'] == f"{r['id']}-{n+i:04d}.bgra"
        yield key, n, run / a['path'], run / b['path']


def phone(run):
    meta = json.loads((run / 'run.json').read_text())
    assert meta['mode'] == 'photos' and len(meta['ids']) == 1 and meta['run'] == run.name
    d = run / 'data'
    a, = rows(d / 'warmup/flight.csv')
    b, = rows(d / 'flight.csv')
    for k in 'id period t x y z speed mach bank pitch yaw quality rt fx w h out_w out_h weather'.split():
        assert a[k] == b[k], (k, a[k], b[k])
    assert a['id'] == meta['ids'][0] and int(a['weather']) == meta['weather']
    for r in a, b:
        assert r['status'] == '4' and r['interrupted'] == '0' and r['streaming'] == '0'
        assert r['quality'] == r['rt'] == r['fx'] == '1'
    name = a['id'] + '.png'
    for path in [d / 'warmup' / name, d / name]:
        with Image.open(path) as im:
            assert im.size == (int(a['out_w']), int(a['out_h']))
    key = (a['id'], a['weather'], a['out_w'], a['out_h'], meta['build'], a['w'], a['h'])
    yield key, 0, d / 'warmup' / name, d / name


def audit(mode, runs, output):
    refs = {}
    report = []
    for run in runs:
        for key, frame, first, second in (phone if mode == 'phone' else mac)(run):
            # Reordering routes changes the frame ordinal. Use the pose itself
            # so the reverse pass and return visits also check the first pair.
            k = key
            other = refs.setdefault(k, (run, first, second))
            x, y = pixels(first), pixels(second)
            pre, post = (x, y) if other[0] == run else (pixels(other[1]), pixels(other[2]))
            report.append([run.name, *key, frame, other[0].name, *diff(x, y), *diff(x, pre), *diff(y, post)])
    assert report
    with output.open('w') as f:
        w = csv.writer(f)
        keys = 'id weather out_w out_h build w h' if mode == 'phone' else 'id weather visibility pose metres fov rt'
        w.writerow(['run', *keys.split(), 'frame', 'ref'] +
                   [x + '_' + y for x in ['redraw', 'first', 'second'] for y in ['changed', 'gt8', 'peak', 'x', 'y']])
        w.writerows(report)
    print(len(report), 'pairs', len(refs), 'reference poses')
    for row in report:
        if any(row[i] for i in (10, 15, 20)):
            print(*row)
    return sum(any(row[i] for i in (10, 15, 20)) for row in report)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode', choices=['mac', 'phone'])
    p.add_argument('output', type=Path)
    p.add_argument('runs', nargs='+', type=Path)
    p.add_argument('--report-only', action='store_true', help='Keep nonzero baselines without failing')
    args = p.parse_args()
    failures = audit(args.mode, args.runs, args.output)
    if failures and not args.report_only:
        raise SystemExit(f'{failures} comparisons differ. See {args.output}')
