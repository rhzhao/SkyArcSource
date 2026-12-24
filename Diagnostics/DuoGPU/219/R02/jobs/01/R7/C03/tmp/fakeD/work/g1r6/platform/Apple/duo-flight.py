#!/usr/bin/env python3
"""Run one explicitly authorised, installed SkyArc flight test on the paired Duo.

Launch, export this run alone and check its completeness. Never install an app
or read unrelated device files. Analysis of saved data needs no device.
"""
import argparse
import collections
import csv
import datetime
import json
from pathlib import Path
import re
import runpy
import secrets
import statistics
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
BUNDLE = "org.skyarc.flightlab"


def expected(mode, period=None, shot=None):
    ids = range(1, 57)
    if mode == 'shock':
        ids = range(14, 57, 14)
    if mode == 'city':
        ids = [n for n in ids if (n - 1) % 14 in (5, 6)]
    return [f'{n:02d}' for n in ids
            if (period is None or (n - 1) // 14 == period)
            and (shot is None or shot == n)]


def stages(path, ids):
    groups = collections.defaultdict(dict)
    with (path / 'stages.csv').open() as f:
        for row in csv.DictReader(f):
            key = (row['id'], row['stage'])
            repeat = int(row['repeat'])
            if repeat in groups[key]:
                raise ValueError(f'Duplicate counter {key} #{repeat}')
            groups[key][repeat] = [float(row[k]) for k in ('v_ms', 'f_ms', 'v_start_ms', 'f_start_ms')]
    for n in ids:
        for stage in ['Survey and flight', 'Composite']:
            if set(groups[n, stage]) != set(range(1, 9)):
                raise ValueError(f'Incomplete counters for {n} {stage}')
    with (path / 'summary.csv').open('w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['id', 'stage', 'vertex_ms', 'fragment_ms', 'start_v_ms', 'start_f_ms', 'samples'])
        for (n, label), data in groups.items():
            writer.writerow([n, label, *(round(statistics.median(x), 4)
                             for x in zip(*data.values())), len(data)])


def validate(path, mode, ids, mist=None, full_mirror=False, weather=0, *, first=None):
    with (path / 'flight.csv').open() as f:
        rows = list(csv.DictReader(f))
    if list(dict.fromkeys(r['id'] for r in rows)) != ids:
        raise ValueError('Route incomplete or out of order')
    for r in rows:
        if int(r.get('weather', 0)) != weather:
            raise ValueError('Wrong weather for capture')
        if int(r.get('mist_test', 0)) != (None, 'direct', 'clear').index(mist) or int(r.get('full_mirror', 0)) != int(full_mirror):
            raise ValueError('Diagnostic overrides do not match the requested run')
        if r['status'] != '4' or r['interrupted'] != '0':
            raise ValueError('Interrupted run or failed Metal command')
        if any(r[k] != '1' for k in ('quality', 'rt', 'fx')) or r['low_power'] != '0':
            raise ValueError('Balanced / RT / MetalFX / power settings changed')
        if int(r['period']) != (int(r['id']) - 1) // 14:
            raise ValueError('Wrong period for capture')
    sizes = {tuple(r[k] for k in ('w', 'h', 'out_w', 'out_h')) for r in rows}
    if len(sizes) != 1:
        raise ValueError('Window or input resolution changed during this run')
    if mode == 'photos':
        if len(rows) != len(ids) or sorted(p.stem for p in path.glob('*.png')) != ids:
            raise ValueError('Missing or duplicate capture')
        # Build 198+ writes both the first submitted scene and its replay.
        # The first callback may have no presentation timestamp. This is an
        # image check only, never an additional presentation timing sample.
        if first is not None:
            fields = 'id period t x y z speed mach bank yaw pitch quality rt fx w h out_w out_h weather'
            if any(rows[0].get(k) != first[k] for k in fields.split()):
                raise ValueError('First capture and replay use different views or settings')
        elif 'weather' in rows[0]:
            validate(path / 'warmup', mode, ids[:1], mist, full_mirror, weather, first=rows[0])
        for row in rows:
            if 'weather' in row and row['streaming'] != '0':
                raise ValueError('Terrain was still streaming during capture')
            with (path / (row['id'] + '.png')).open('rb') as f:
                head = f.read(24)
                if (head[:8] != b'\x89PNG\r\n\x1a\n'
                        or int.from_bytes(head[16:20], 'big') != int(row['out_w'])
                        or int.from_bytes(head[20:24], 'big') != int(row['out_h'])):
                    raise ValueError('Invalid PNG dimensions')
    elif mode == 'stages':
        if len(rows) != len(ids)*9:
            raise ValueError('Expected nine samples per location')
        stages(path, ids)
    else:
        timed = [r for r in rows if float(r['t']) >= 0]
        if list(dict.fromkeys(r['id'] for r in timed)) != ids:
            raise ValueError('A leg had no measured frames after warmup')
        times = [float(r['present_s']) for r in timed]
        if times[0] <= 0 or any(b <= a for a, b in zip(times, times[1:])):
            raise ValueError('Missing or out-of-order presentation callbacks')
        reduce_run = runpy.run_path(str(ROOT / 'duo-results.py'))['reduce_run']
        results = reduce_run(path / 'flight.csv')
        if any(r['missing'] or r['bad_gpu'] for r in results):
            raise ValueError('Missing timestamps. Check the raw trace.')
    return len(rows)


def record(device, output, run, opts):
    args = ['xcrun', 'devicectl', 'device', 'process', 'launch', '--device', device,
            '--terminate-existing', '--console', '--timeout', '1200', BUNDLE, '--',
            '--quality', str(getattr(opts,'quality',getattr(opts,'q',1))), '--duo', opts.mode, '--run', run]
    if opts.mode in ('nora-stages','nora-photos') and getattr(opts,'arm','') in ('VS','VO'):
        raise RuntimeError('Install I2 ledger_patch before fixed VS/VO capture')
    if hasattr(opts,'arm'):
        args += ['--experiment219', opts.arm]
    if getattr(opts,'motion219',None):
        if opts.mode!='nora-photos' or opts.arm=='GP':
            raise ValueError('Motion requires non-GP Nora photos')
        args += ['--motion219',opts.motion219]
    if opts.photo_weather:
        args += ['--photo-weather', str(opts.photo_weather)]
    if opts.full_mirror:
        args.append('--full-mirror')
    if opts.mist_test:
        args += ['--mist-test', opts.mist_test]
    for name in ('period', 'shot'):
        if getattr(opts, name) is not None:
            args += ['--only-' + name, str(getattr(opts, name))]
    log = output / 'launch.log'
    with log.open('xb') as f:
        proc = subprocess.Popen(args, stdout=f, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 700
            last = ''
            while time.monotonic() < deadline:
                lines = log.read_text(errors='replace').splitlines()
                for line in lines[-1:]:
                    if line != last:
                        print(line, flush=True)
                        last = line
                if any(re.fullmatch(r'Duo done rows=\d+ interrupted=false', s) for s in lines):
                    break
                if opts.mode.startswith("nora") and any(
                        re.fullmatch(r"Duo done rows=[0-9]+ interrupted=true", s) for s in lines):
                    break
                stop = ('Duo done', 'Duo save error') if opts.mode.startswith("nora") else (
                    'Duo done', 'Duo save error', 'Duo photo error')
                if any(s.startswith(stop) for s in lines):
                    raise RuntimeError(f'Invalid capture. See {log}')
                if proc.poll() is not None:
                    raise RuntimeError(f'Console exited before completion. See {log}')
                time.sleep(1)
            else:
                raise TimeoutError(f'No completion marker. See {log}')
            # Keep the console attached until the completed run is on disk.
            subprocess.run(['xcrun', 'devicectl', 'device', 'copy', 'from', '--device', device,
                            '--domain-type', 'appDataContainer', '--domain-identifier', BUNDLE,
                            '--source', f'Documents/SkyTrials/{run}', '--destination',
                            str(output / 'data'), '--timeout', '220'], check=True)
        finally:
            if proc.poll() is None:
                proc.terminate()   # Detach the Mac logging process only.
                proc.wait(timeout=15)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--full-mirror', action='store_true')
    ap.add_argument('--mist-test', choices=['direct', 'clear'])
    ap.add_argument('mode', choices=['timing', 'city', 'photos', 'stages', 'shock'])
    ap.add_argument('--photo-weather', type=int, choices=range(3), default=0)
    ap.add_argument('--period', type=int, choices=range(4))
    ap.add_argument('--shot', type=int, choices=range(1, 57), metavar='1..56')
    how = ap.add_mutually_exclusive_group(required=True)
    how.add_argument('--output', type=Path, help='Start a new physical device run here')
    how.add_argument('--offline', type=Path, help='Validate a previously exported directory')
    opts = ap.parse_args()
    if opts.photo_weather and opts.mode != 'photos':
        ap.error('Weather override requires photos')
    ids = expected(opts.mode, opts.period, opts.shot)
    if not ids:
        ap.error('No shots match this selection')
    if opts.offline:
        print('Validated rows', validate(opts.offline, opts.mode, ids, opts.mist_test, opts.full_mirror, opts.photo_weather))
        return
    installer = runpy.run_path(str(ROOT / 'install-duo.py'))
    device, _ = installer['duo']()
    build = int(installer['device_build'](device) or 0)
    if build < (198 if opts.photo_weather else 171 if opts.mist_test or opts.full_mirror else 170 if opts.mode == 'shock' else 167 if opts.mode == 'stages' else 166):
        ap.error('The installed app lacks this test mode')
    run = f'{opts.mode}-{build}-' + datetime.datetime.now().strftime('%Y%m%d-%H%M%S-') + secrets.token_hex(3)
    output = opts.output.resolve() / run
    output.mkdir(parents=True, exist_ok=False)
    (output / 'run.json').write_text(json.dumps(dict(build=build, mode=opts.mode, ids=ids, run=run, mist_test=opts.mist_test, full_mirror=opts.full_mirror, weather=opts.photo_weather)))
    print('Saving', output, flush=True)
    record(device, output, run, opts)
    print('Validated rows', validate(output / 'data', opts.mode, ids, opts.mist_test, opts.full_mirror, opts.photo_weather))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as e:
        sys.exit(str(e))
