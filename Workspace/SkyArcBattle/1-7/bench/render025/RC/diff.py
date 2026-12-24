#!/usr/bin/env python3
"""Locate differences in frozen Materials 211 captures. No acceptance decision."""
import argparse
import csv
import hashlib
import io
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops

IDS = tuple(f'{i:02}' for i in range(1, 57))
LIMITS = (0, 2, 8, 32)
WINDOW, TILE = 16, 32
POSE = 'period scene city t x y z speed mach bank yaw pitch quality rt fx w h out_w out_h weather'.split()


def inventory(root, ids):
    names = {p.name for p in root.iterdir() if p.suffix.lower() == '.png'}
    missing = {i + '.png' for i in ids} - names
    invalid = names - {i + '.png' for i in IDS}
    if missing or invalid:
        raise ValueError(f'{root}: missing {sorted(missing)}, invalid {sorted(invalid)}')
    path = root / 'flight.csv'
    if not path.exists():
        return {}
    with path.open(encoding='utf-8-sig', newline='') as f:
        rows = {}
        for row in csv.DictReader(f):
            i = row['id']
            if i in rows or i not in IDS:
                raise ValueError(f'{path}: duplicate or invalid id {i!r}')
            rows[i] = row
    for i in ids:
        row = rows.get(i, {})
        if any(not row.get(k) for k in POSE) or row['period'] != str((int(i)-1)//14):
            raise ValueError(f'{path}: missing or inconsistent pose for {i}')
        if (row['status'], row['interrupted'], row['streaming']) != ('4', '0', '0'):
            raise ValueError(f'{path}: incomplete capture {i}')
    return rows


def load(path):
    raw = path.read_bytes()
    if raw[24:25] != b'\x08' or not raw.endswith(b'\x00\x00\x00\x00IEND\xaeB\x60\x82'):
        raise ValueError(f'{path}: require a complete 8-bit PNG')
    with Image.open(io.BytesIO(raw), formats=['PNG']) as probe:
        if probe.mode not in ('RGB', 'RGBA') or probe.is_animated or 'transparency' in probe.info:
            raise ValueError(f'{path}: require static RGB or RGBA')
        probe.verify()
    im = Image.open(io.BytesIO(raw), formats=['PNG'])
    im.load()
    return im, hashlib.sha256(raw).hexdigest()


def densest(plane, limit):
    """Exact maximum occupancy over all translated windows, including tile seams."""
    mask = plane.point([int(i > limit) for i in range(256)])
    box = mask.getbbox()
    if box is None:
        return ['', '', '', '', 0]
    w, h = min(WINDOW, plane.width), min(WINDOW, plane.height)
    x0, y0 = max(0, box[0]-w+1), max(0, box[1]-h+1)
    rect = (x0, y0, min(plane.width, box[2]+w-1), min(plane.height, box[3]+h-1))
    data = np.asarray(mask.crop(rect))
    # Only interval differences are needed. Modular uint16 arithmetic is exact
    # because a window can contain at most 256 hits.
    for axis, n in ((1, w), (0, h)):
        acc = data.cumsum(axis=axis, dtype=np.uint16)
        data = np.moveaxis(acc, axis, 0)
        data[n:] -= data[:-n]
        data = np.moveaxis(data[n-1:], 0, axis)
    y, x = np.unravel_index(data.argmax(), data.shape)
    return [x0+x, y0+y, w, h, int(data[y, x])]


def counts(plane):
    hist = plane.histogram()
    return [sum(hist[t+1:]) for t in LIMITS]


def peak(plane, ox=0, oy=0):
    values = np.asarray(plane)
    y, x = np.unravel_index(values.argmax(), values.shape)
    return int(values[y, x]), ox+int(x), oy+int(y)


def inspect(i, a, b, tables):
    diff = ImageChops.difference(a, b)
    r, g, blue, *alpha = diff.split()
    rgb = ImageChops.lighter(ImageChops.lighter(r, g), blue)
    # RGB counts stay comparable with Build 210. Track alpha independently.
    planes = [('rgb', rgb)]
    if alpha:
        planes.append(('alpha', alpha[0]))
    hits = counts(rgb)
    alpha_count = counts(alpha[0])[0] if alpha else 0
    mae = sum((n % 256)*v for n, v in enumerate(diff.histogram()[:768])) / (3*a.width*a.height)
    maxima = {'rgb': 0, 'alpha': 0}
    for channel, plane in planes:
        if not plane.getbbox():
            continue
        maximum, x, y = peak(plane)
        maxima[channel] = maximum
        left, right = a.getpixel((x, y)), b.getpixel((x, y))
        delta = tuple(v-u for u, v in zip(left, right))
        raw = []
        for sample in (left, right, delta):
            raw.extend(sample)
            if len(sample) == 3:
                raw.append('')
        tables['peaks'].writerow([i, channel, x, y, maximum, *raw])
        for limit in LIMITS:
            if maximum > limit:
                tables['clusters'].writerow([i, channel, limit, *densest(plane, limit)])
        # Enumerate every affected tile. Retain partial tiles at image edges.
        for y0 in range(0, a.height, TILE):
            strip = plane.crop((0, y0, a.width, min(y0+TILE, a.height)))
            if not strip.getbbox():
                continue
            for x0 in range(0, a.width, TILE):
                tile = strip.crop((x0, 0, min(x0+TILE, a.width), strip.height))
                if tile.getbbox():
                    tables['regions'].writerow([i, channel, x0, y0, *tile.size,
                                                *counts(tile), *peak(tile, x0, y0)])
    return [*hits, maxima['rgb'], f'{mae:.10f}', alpha_count, maxima['alpha']]


HEADERS = {
    'peaks': 'id channel x y peak a_r a_g a_b a_a b_r b_g b_b b_a dr dg db da',
    'clusters': 'id channel gt x y w h count',
    'regions': 'id channel x y w h changed gt2 gt8 gt32 peak peak_x peak_y',
    'summary': ('id period scene weather w h mode changed gt2 gt8 gt32 peak mae alpha_changed '
                'alpha_peak a_path b_path a_sha256 b_sha256'),
}


def compare(a, b, out, ids=IDS):
    if not ids or len(set(ids)) != len(ids) or set(ids) - set(IDS):
        raise ValueError('expected a unique list of IDs from 01 to 56')
    ids = sorted(ids)
    if out.exists() and any(out.iterdir()):
        raise ValueError(f'{out}: use a new or empty output directory')
    poses_a, poses_b = inventory(a, ids), inventory(b, ids)
    if bool(poses_a) != bool(poses_b):
        raise ValueError('flight.csv present on only one side')
    # Keep CSVs in memory until all requested captures and metadata pass.
    buffers = {name: io.StringIO(newline='') for name in HEADERS}
    tables = {name: csv.writer(buf, lineterminator='\n') for name, buf in buffers.items()}
    for name, fields in HEADERS.items():
        tables[name].writerow(fields.split())
    for i in ids:
        meta = poses_a.get(i, {})
        if meta:
            different = [k for k in POSE if meta[k] != poses_b[i][k]]
            if different:
                raise ValueError(f'{i}: mismatched flight fields {different}')
        pa, pb = a / (i+'.png'), b / (i+'.png')
        left, ha = load(pa)
        right, hb = load(pb)
        if left.size != right.size or left.mode != right.mode:
            raise ValueError(f'{i}: size or mode mismatch {left.size}/{left.mode} vs {right.size}/{right.mode}')
        if meta and left.size not in [(int(meta[p+'w']), int(meta[p+'h'])) for p in ('', 'out_')]:
            raise ValueError(f'{i}: size inconsistent with flight.csv')
        for key in ('icc_profile', 'gamma', 'srgb', 'chromaticity'):
            if left.info.get(key) != right.info.get(key):
                raise ValueError(f'{i}: mismatched PNG {key}')
        stats = inspect(i, left, right, tables)
        tables['summary'].writerow([i, *(meta.get(k, '') for k in ('period', 'scene', 'weather')),
                                    *left.size, left.mode, *stats, pa.absolute(), pb.absolute(), ha, hb])
    out.mkdir(parents=True, exist_ok=True)
    for name, buf in buffers.items():  # summary is the final file
        with (out / (name+'.csv')).open('x', newline='', encoding='utf-8') as f:
            f.write(buf.getvalue())
    return len(ids)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('a', 'b', 'out'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--ids', help='explicit subset, e.g. 07,21,35,49 (default: all 01–56)')
    args = parser.parse_args()
    try:
        n = compare(args.a, args.b, args.out, IDS if args.ids is None else args.ids.split(','))
    except (ValueError, OSError, KeyError, csv.Error, SyntaxError) as e:
        parser.error(str(e))
    print(f'{n} pairs measured. See {args.out / "summary.csv"}')
