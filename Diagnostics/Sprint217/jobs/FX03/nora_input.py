"""Read-only adapter for render030/nora.py's independent 217 Arc07 q2 time runs."""
import csv
import hashlib
import json
import math
from pathlib import Path

from fly import ORDERS, STOCK, digest, require


def track(reader, period, sea):
    poses = hashlib.sha256()
    frames = {}
    geometry = 'id frame t x y z cx cy cz speed agl bank throttle gear'.split()
    for i in range(-60, 630):
        r = next(reader, None)
        require(r and r['serial'] == str(i+61) and int(r['frame']) == i and
                abs(float(r['t']) - i/30) < 1e-5 and r['gear'] == '0', f'Nora tick {i}')
        marker = 1 + sum(2*i >= cut for cut in (414, 693, 933))
        require(int(r['id']) == marker and r['period'] == period and r['quality'] == '2'
                and r['lib'] == 'hardware' and r['proof'] == sea and r['skip'] in ('0', sea)
                and r['pending'] in ('0','1') and int(r['allocated']) >= 0, f'Nora flags {i}')
        require(all(math.isfinite(float(r[k])) for k in geometry), f'bad Nora pose {i}')
        poses.update((','.join(r[k] for k in geometry)+'\n').encode())
        gpu, cpu = float(r['gpu_ms']), float(r['encode_ms'])
        require(0 < gpu < math.inf and 0 <= cpu < math.inf, f'Nora times {i}')
        frames[i] = dict(r, i=i, gpu_ms=gpu, encode_ms=cpu, heat=int(r['heat']),
                         pending='true' if r['pending'] == '1' else 'false')
    require(next(reader, None) is None, 'extra Nora frame')
    return frames, poses.hexdigest()


def read_nora(order, *paths):
    require(order in ORDERS and len(paths) == 4, 'Nora needs ORDER followed by four runs')
    slots, evidence, arms, common = [], {}, {}, set()
    end = 0
    for arm, name in zip(order, paths):
        p = Path(name).resolve()
        require(p.parent == STOCK / 'nora' and p.name not in evidence, f'wrong Nora path {p}')
        info = json.loads((p / 'run.json').read_text())
        variant, period, q, mode, tag = info['spec'].split(':')
        require(period in ('0','1') and q == '2' and mode == 'time'
                and info['aircraft'] == 'Arc07' and info['spec'].replace(':','-') == p.name,
                f'Nora requires clean stock Arc07 q2 time runs {p}')
        require(info['started'] >= end, f'not chronological {p}')
        end = float((p / 'ok').read_text())
        require(end > info['started'], f'bad timestamps {p}')
        evidence[p.name] = {f:digest(p/f) for f in ('run.json','raw.csv','log','ok')}
        sea = str(int(variant not in ('A','M03stable')))
        data = variant, info['libs']['hardware.metal'], sea
        require(arms.setdefault(arm, data) == data, f'inconsistent arm {arm}')
        with (p / 'raw.csv').open(newline='') as f:
            frames, poses = track(csv.DictReader(f), period, sea)
        common.add((period, info['exe'], info['route'], poses))
        key = 'Nora-period-'+period
        slots.append({key:frames})
    require(len(common) == 1, 'Nora pose/period/binary/route drift')
    left, right = arms['A'], arms['B']
    meta = dict(block='|'.join(evidence), pair=left[0]+'XvsX'+right[0], ids=[key],
                order=order, probe=False, binary=info['exe'], route=info['route'],
                protocol='nora217-time-q2', scene='Nora', geometry=poses, runner='nora.py',
                frozen={'hardware.metal':info['exe']}, control={'hardware.metal':left[1]},
                sources={'hardware.metal':right[1]}, sea=left[2]+right[2])
    return meta, slots, evidence
