#!/usr/bin/env python3
"""SUN07 probe decoder. Reads a probe / probe_inv pair captured on the same poses
before post-processing (BGRA8 sRGB target, PNG as RGB) and counts, per frame and
source, how often town_sun really ran and whether it left a residual.

    python3 -I -B decode.py PROBE_RUN_DIR PROBE_INV_RUN_DIR OUT.csv

Codes per channel k in 0..15 are written as sRGB byte 22.5 + 14 k; the inverse run
writes 255 minus that. R = source, G = stage bits, B = extra bits (see report.md).
Pixels are never forced into a class: uninstrumented, strict, disagree, undecodable
and semantic violations are listed separately. Exit 0 only means decoding finished.
"""
import csv, json, sys
from pathlib import Path
import numpy as np
from PIL import Image

SOURCES = {1: 'land_terrain', 2: 'land_architectural', 3: 'land_other', 4: 'tree', 5: 'air', 6: 'sea', 7: 'traffic', 8: 'skin'}
STAGES = {0: 'not_called', 1: 'early_out', 3: 'any_miss', 7: 'any_near', 15: 'any_far'}
WINDOWS = [('port', 6.18, 7.18), ('dome', 8.60, 9.60), ('lake', 14.3, 15.3), ('east', 16.3, 17.3), ('crest', 17.8, 18.8)]
KEYS = 'frame id t x y z cx cy cz speed lib quality period proof skip planar'.split()
JOB = Path('/Volumes/SkyArcStorage/Diagnostics/Metal217/jobs/SUN07')


def window(t):
    return next((w for w, a, b in WINDOWS if a <= t <= b), '')


def code(byte):
    k = np.rint((byte.astype(np.float32) - 22.5) / 14.0).astype(np.int16)
    ok = (k >= 0) & (k <= 15) & (np.abs(byte - (22.5 + 14.0 * k)) <= 2.5)
    return k, ok


def check_runs(a, b):
    rows = []
    for run, mode in ((a, 'probe'), (b, 'probe_inv')):
        if not (run / 'ok').is_file():
            raise SystemExit(f'{run}: no ok marker')
        meta = json.loads((run / 'run.json').read_text())
        built = json.loads((JOB / 'libs' / mode / 'diagnostic.json').read_text())['outputs']
        bad = [n for n, h in meta['libs'].items() if built.get(n) != h]
        if bad:
            raise SystemExit(f'{run}: libraries differ from built {mode}: {bad}')
        rows.append([tuple(r[k] for k in KEYS) for r in csv.DictReader((run / 'raw.csv').open())])
    if rows[0] != rows[1]:
        raise SystemExit('pose / route rows differ between probe and probe_inv')


def decode_pair(pa, pb):
    a = np.asarray(Image.open(pa).convert('RGB')).astype(np.int16)
    b = np.asarray(Image.open(pb).convert('RGB')).astype(np.int16)
    if a.shape != b.shape:
        raise SystemExit(f'shape mismatch {pa}')
    same = np.all(a == b, axis=2)
    ka, oka = code(a)
    kb, okb = code(255 - b)
    oka, okb = np.all(oka, axis=2), np.all(okb, axis=2)
    comp = np.all(np.abs(a + b - 255) <= 3, axis=2)
    both = oka & okb & ~same
    agree = both & np.all(ka == kb, axis=2) & comp
    src, stage, extra = np.moveaxis(ka, 2, 0)
    valid = (src >= 1) & (src <= 8) & np.isin(stage, list(STAGES))
    valid &= ~(((extra & 1) != 0) & ((stage & 4) == 0))       # shadow needs a hit
    valid &= ~(((extra & 8) != 0) & ((stage & 8) == 0))       # LIM audit needs the re-query
    valid &= ~(((extra & 6) != 0) & (src >= 4))               # residual only measured in landscape
    valid &= ~(((extra & 4) != 0) & ((extra & 2) == 0))       # visible implies float difference
    strict = agree & valid
    out = dict(pixels=int(a.shape[0] * a.shape[1]), uninstrumented=int(same.sum()),
               undecodable=int((~same & ~both).sum()), violation=int((agree & ~valid).sum()),
               disagree_src=int((both & (ka[..., 0] != kb[..., 0])).sum()),
               disagree_stage=int((both & (ka[..., 1] != kb[..., 1])).sum()),
               disagree_extra=int((both & (ka[..., 2] != kb[..., 2])).sum()),
               disagree_comp_only=int((both & np.all(ka == kb, axis=2) & ~comp).sum()))
    per = {}
    for s, name in SOURCES.items():
        m = strict & (src == s)
        st, ex = stage[m], extra[m]
        per[name] = dict(
            strict=int(m.sum()),
            **{k: int((st == v).sum()) for v, k in STAGES.items()},
            issued=int(((st & 2) != 0).sum()),
            requery=int(((st & 8) != 0).sum()),
            shadowed=int(((ex & 1) != 0).sum()),
            residual_float=int(((ex & 2) != 0).sum()),
            residual_visible=int(((ex & 4) != 0).sum()),
            issued_no_residual=int((((st & 2) != 0) & ((ex & 2) == 0)).sum()) if s <= 3 else '',
            shadowed_no_residual=int((((ex & 1) != 0) & ((ex & 2) == 0)).sum()) if s <= 3 else '',
            noise_residual_unshadowed=int((((ex & 2) != 0) & ((ex & 1) == 0)).sum()) if s <= 3 else '',
            lim_mismatch=int(((ex & 8) != 0).sum()))
    return out, per


def main(pa, pb, out):
    pa, pb, out = Path(pa), Path(pb), Path(out)
    check_runs(pa, pb)
    names = sorted(p.name for p in pa.glob('*.png'))
    if not names or names != sorted(p.name for p in pb.glob('*.png')):
        raise SystemExit('PNG sets differ or are empty')
    t_of = {}
    for r in csv.DictReader((pa / 'raw.csv').open()):
        t_of[int(r['frame'])] = float(r['t'])
    rows = []
    for n in names:
        frame = int(n[6:10]) if n.startswith('frame-') else None
        t = t_of.get(frame, '') if frame is not None else ''
        head, per = decode_pair(pa / n, pb / n)
        for src, vals in per.items():
            rows.append(dict(file=n, frame=frame if frame is not None else '', t=t,
                             window=window(t) if t != '' else '', source=src, **head, **vals))
    with out.open('x', newline='') as h:
        w = csv.DictWriter(h, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    print(f'{len(names)} images, {len(rows)} rows -> {out}')


if __name__ == '__main__':
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
