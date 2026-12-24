#!/usr/bin/env python3
"""Arc07 Build 217 flight blocks. Run by the timing owner only, without lock.py.

  python3 -B fly.py AA:ABBA:27,20,21,28:r1 B:BAAB:27,20,21,28:r1
  python3 -B fly.py BXvsXMixS01:ABBA:28,14:r1 --probe
  python3 -B fly.py --plan ABBA:28 BAAB:28

SPEC = [PAIR:]ORDER:IDS[:TAG]. Bare ORDER retains the old A vs Checked pair.
ORDER fixes four separate processes. The executable receives one arm per process.
"""
import argparse
import csv
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import time

ROOT = Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217')
STOCK = ROOT / 'stock'
HERE = ROOT / 'jobs/FX03'
K = Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030')
EXE = STOCK / 'replay'
CWD = STOCK / 'lab/graphics'
COMMAND = [str(EXE), 'apple::review::flight_211', '--exact', '--ignored',
           '--nocapture', '--test-threads=1']
ORDERS = ('ABBA', 'BAAB')
SECONDS = (9, 8, 6, 5, 8, 5, 7, 5, 5, 5, 5, 5, 5, 12)
HEADER = ('id,ms,weather,vis,lib,quality,rep,slot,arm,frame,serial,heat,'
          'gpu_ms,encode_ms,allocated,pending,sea,skip').split(',')


def require(cond, message):
    if not cond:
        raise ValueError(message)


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for part in iter(lambda: f.read(1 << 20), b''):
            h.update(part)
    return h.hexdigest()


def save(path, obj):
    with path.open('x') as f:
        json.dump(obj, f, indent=2, ensure_ascii=False, allow_nan=False)
        f.write('\n')


def variant(name):
    # Match render030/run.py. Plain M03stable is terrain only.
    if name in ('AA', 'A', 'SEA'):
        return 'AA', int(name == 'SEA')
    if name in ('B', 'Checked', 'BB'):
        return 'M03stable', 1
    require(name == 'M03stable' or re.fullmatch(r'Mix[A-Za-z0-9_]+', name),
            f'unknown variant {name!r}')
    return name, int(name.startswith('Mix'))


def ticks(ident):
    leg = (ident - 1) % 14
    return range(0 if 1 <= leg <= 4 else -60, 30 * SECONDS[leg])


def parse(spec, probe=False):
    fields = spec.split(':')
    if fields[0] in ORDERS:
        fields.insert(0, 'B')
    require(len(fields) in (3, 4), 'expected [PAIR:]ORDER:IDS[:TAG]')
    pair, order, numbers = fields[:3]
    tag = fields[3] if len(fields) == 4 else 'r1'
    require(order in ORDERS and re.fullmatch(r'[A-Za-z0-9_]+', tag), spec)
    ids = [int(n) for n in numbers.split(',')]
    require(len(set(ids)) == len(ids) and all(1 <= i <= 56 for i in ids), spec)
    left, right = pair.split('XvsX') if 'XvsX' in pair else ('AA', pair)
    base, a = variant(left)
    src, b = variant(right)
    name = '-'.join([pair, order, '_'.join(f'{i:02}' for i in ids), tag,
                     'probe' if probe else 'time'])
    require(len(name) <= 255, 'block name exceeds filesystem limit')
    return dict(spec=spec, block=name, pair=pair, order=order, ids=ids,
                base=base, src=src, sea=f'{a}{b}', probe=probe,
                frames_per_slot=sum(len(ticks(i)) for i in ids))


def switches(plan, slot):
    arm = plan['order'][slot]
    dst = HERE / 'runs' / plan['block'] / f'{slot}{arm}'
    env = dict(TMPDIR=str(dst), SKYARC_MOBILE_BUDGET='1',
               M211_SRC=str(STOCK / 'proof' / plan['src']), M211_DST=str(dst),
               M211_QUALITY='2', M211_IDS=','.join(map(str, plan['ids'])),
               M211_MODE='stream', M211_FLIGHT=arm, M211_SEA=plan['sea'])
    if plan['base'] != 'AA':
        env['M211_BASE'] = str(STOCK / 'proof' / plan['base'])
    if plan['probe']:
        env['SKYARC_STREAM211'] = str(dst / 'stream.csv')
    return env


def fingerprints(plan):
    # Refuse stale clone, wrong aircraft, inconsistent generated references.
    route = Path('graphics/src/apple/route.rs')
    source = STOCK / 'frozen' / route
    require(source.read_bytes() == (STOCK / 'lab' / route).read_bytes(), 'route changed')
    legs = tuple(int(x) for x in re.findall(r'leg\("[^"]+", (\d+)\.,', source.read_text()))
    require(legs == SECONDS, 'route durations changed')
    replay = STOCK / 'lab/bench/render025/replay.rs'
    require(replay.read_bytes() == (K / 'replay.rs').read_bytes(), 'replay drift')
    scene = CWD / 'src/apple/scene.rs'
    geometry = CWD / 'src/apple/geometry.rs'
    require('expected Arc07' in scene.read_text() and 'SEA-sea_proof' in scene.read_text()
            and 'SKYARC_STREAM211' in geometry.read_text(), 'wrong lab')
    def shaders(key):
        directory = STOCK / 'proof' / key
        files = {p.name: digest(p) for p in sorted(directory.glob('*.metal'))}
        require('hardware.metal' in files, f'missing hardware.metal in {directory}')
        check = STOCK / 'A1.sha256' if key == 'AA' else directory / 'SHA256SUMS'
        if check.exists() or key == 'AA':
            hashes = {n: h for h, n in map(str.split, check.read_text().splitlines())}
            require(files == hashes, f'library mismatch in {directory}')
        return files
    return dict(binary=digest(EXE), route=digest(source), protocol=digest(replay),
                scene=digest(scene), geometry=digest(geometry), runner=digest(Path(__file__)),
                frozen=shaders('AA'), control=shaders(plan['base']), sources=shaders(plan['src']))


def read_frames(path, plan, slot):
    """Validate the full pose grid, without trusting raw.frame (always zero)."""
    arm = plan['order'][slot]
    sea = plan['sea'][int(arm == 'B')]
    expected = dict(arm=arm, sea=sea, weather='0', vis='0', lib='hardware',
                    quality='2', rep='0', slot='0', frame='0')
    out = {}
    with path.open(newline='') as f:
        reader = csv.DictReader(f)
        require(reader.fieldnames == HEADER, f'bad header {path}')
        serial = 0
        for ident in plan['ids']:
            leg = out[ident] = {}
            for i in ticks(ident):
                serial += 1
                row = next(reader, None)
                msg = f'{path} serial={serial} expected id={ident} i={i}'
                require(row is not None and None not in row, msg)
                expected.update(serial=str(serial), id=f'{ident:02}', ms=str(round(i*1000/30)))
                require(all(row[k] == v for k, v in expected.items()), msg)
                require(row['skip'] in ('0', sea) and row['pending'] in ('true', 'false'), msg)
                gpu, cpu = float(row['gpu_ms']), float(row['encode_ms'])
                require(0 < gpu < math.inf and 0 <= cpu < math.inf and int(row['allocated']) >= 0, msg)
                leg[i] = dict(row, i=i, gpu_ms=gpu, encode_ms=cpu, heat=int(row['heat']))
        require(next(reader, None) is None, f'extra rows in {path}')
    return out


def read_probe(path, frames):
    with path.open(newline='') as f:
        rows = csv.DictReader(f)
        for leg in frames.values():
            for r in leg.values():
                row = next(rows, None)
                require(row and int(row['seq']) + 1 == int(r['serial']) and row['settle'] == '0'
                        and row['pending'] == str(int(r['pending'] == 'true')), f'probe mismatch {path}')
                for key in ('uploads', 'upload_us', 'upload_charged_bytes', 'wait_us', 'advance_us',
                            'stale', 'rejected', 'upload_failed', 'charged_bytes'):
                    require(0 <= float(row[key]) < math.inf, f'bad {key} in {path}')
                    r[key] = row[key]
        require(next(rows, None) is None, f'extra probe rows in {path}')


def launch(plan):
    inputs = fingerprints(plan)
    job = HERE / 'runs' / plan['block']
    job.mkdir(parents=True, exist_ok=False)
    overrides = [switches(plan, i) for i in range(4)]
    save(job / 'inputs.json', dict(**plan, **inputs, slots=overrides, command=COMMAND,
                                   cwd=str(CWD), started=time.time(), aircraft='Arc07',
                                   build=217, size=[2853, 2007]))
    clean = {k: v for k, v in os.environ.items()
             if not k.startswith(('SKYARC_', 'M211_', 'M217_', 'NORA_'))}
    paths = ['inputs.json']
    for slot, env in enumerate(overrides):
        dst = Path(env['M211_DST'])
        dst.mkdir()
        print('start', job.name, dst.name, flush=True)
        with (dst / 'log').open('x') as log:
            subprocess.run(COMMAND, env={**clean, **env}, cwd=CWD, stdout=log,
                           stderr=subprocess.STDOUT, check=True)
        text = (dst / 'log').read_text()
        require('1 passed' in text and '211 loaded hardware' in text
                and '2853x2007' in text and ('211 reference override hardware' in text)
                == ('M211_BASE' in env), f'check {dst}/log')
        frames = read_frames(dst / 'raw.csv', plan, slot)
        paths.extend(f'{dst.name}/{name}' for name in ('raw.csv', 'log', 'diff.csv'))
        if plan['probe']:
            read_probe(dst / 'stream.csv', frames)
            paths.append(f'{dst.name}/stream.csv')
        print('done', job.name, dst.name, plan['frames_per_slot'], flush=True)
    require(fingerprints(plan) == inputs, f'input changed during {job}')
    save(job / 'ok', dict(ended=time.time(), sha256={p: digest(job / p) for p in paths}))
    print('complete', job, flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument('spec', nargs='+')
    cli.add_argument('--plan', action='store_true', help='show inputs only, no lock or run')
    cli.add_argument('--probe', action='store_true', help='separate STREAM diagnostics, excluded from timing')
    args = cli.parse_args()
    plans = [parse(spec, args.probe) for spec in args.spec]
    require(len({p['block'] for p in plans}) == len(plans), 'duplicate block, change tag')
    for plan in plans:
        if args.plan:
            print(json.dumps(dict(**plan, slots=[switches(plan, i) for i in range(4)]), indent=2))
            continue
        with (ROOT / 'serial.lock').open('r+') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            launch(plan)


if __name__ == '__main__':
    main()
