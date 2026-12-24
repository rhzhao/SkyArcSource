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


def barrier(lines, mode, run, now, expires=None, exited=False):
    """Pure transition on complete log lines. Caller owns the clock and process."""
    import math
    import re
    if not math.isfinite(now) or (expires is not None and
            (not math.isfinite(expires) or not 0 < expires-now <= 5)):
        raise TimeoutError("V219 terminal marker missing or late")
    if not re.fullmatch("[A-Za-z0-9-]{1,48}",run) or mode not in ("nora-stages","nora-photos"):
        raise ValueError("invalid fixed V219 request")
    if any(s.startswith(("Duo save error","Duo photo error","Duo219 stale","Metal submission error",
                         "Metal render target allocation failed","V3 INVALID","V1 invalid",
                         "V1 staging rejected","V1 receipt unavailable","V1 plan rejected",
                         "Duo capture allocation failed")) for s in lines):
        raise RuntimeError("V219 error precedes collection")
    starts = [(i,s) for i,s in enumerate(lines) if s.startswith("Duo start")]
    done = [(i,s) for i,s in enumerate(lines) if s.startswith("Duo done")]
    close = [(i,s) for i,s in enumerate(lines) if s.startswith("V219 closed")]
    if (len(starts)>1 or len(done)>1 or len(close)>1 or
            starts and not re.fullmatch(fr"Duo start mode={mode} run={run} legs=[1-9][0-9]*", starts[0][1]) or
            done and (not starts or starts[0][0]>=done[0][0] or done[0][1]!="Duo done rows=690 interrupted=false") or
            close and (not done or done[0][0]>=close[0][0] or close[0][1]!="V219 closed valid=true") or
            expires is not None and not done):
        raise RuntimeError("V219 conflicting, missing or out-of-order receipt")
    if close:
        return True, expires
    if exited:
        raise RuntimeError("console exited before terminal receipt")
    return False, now+5 if done and expires is None else expires


def ledger_json(raw):
    import json
    def fields(items):
        obj=dict(items)
        if len(obj)!=len(items):
            raise ValueError('Duplicate ledger key')
        return obj
    return json.loads(raw,object_pairs_hook=fields)


def ledger_receipt(raw,opts,run,now,expires=None,exited=False):
    import re
    proof=getattr(opts,'v3_proof',False)
    if opts.arm not in ('VS','VO') or proof and (opts.arm!='VO' or opts.mode!='nora-stages'):
        raise ValueError('Invalid ledger mode')
    # Split only on LF. A trailing CR alone is never a completed record.
    parts=raw.split(b'\n')
    lines=[s.removesuffix(b'\r').decode(errors='replace') for s in parts[:-1]]
    if exited:
        raise RuntimeError('Console exited before collection')
    # A split last line starts the short deadline but never authorizes copy.
    partial_done=parts[-1].startswith(b'Duo done') and not any(s.startswith('Duo done') for s in lines)
    if partial_done and expires is not None and not 0 < expires-now <= 5:
        raise TimeoutError('Incomplete Duo done record')
    ready,deadline=barrier(lines,opts.mode,run,now,None if partial_done else expires,exited)
    expires=(now+5 if expires is None else expires) if partial_done else deadline
    closed=[(i,s) for i,s in enumerate(lines) if s.startswith('Duo219 closed')]
    if not closed:
        return None,expires if expires is not None or not ready else now+5
    if len(closed)!=1 or not ready or closed[0][0]<=lines.index('V219 closed valid=true'):
        raise RuntimeError('Duplicate or premature public close')
    line=closed[0][1]
    if not line.startswith('Duo219 closed ') or '\r' in line or parts[-1].startswith(
            (b'Duo start',b'Duo done',b'V219 closed',b'Duo219 closed',b'V3 INVALID')):
        raise RuntimeError('Broken or conflicting public close')
    state=ledger_json(line[len('Duo219 closed '):])
    expected=['V1','V3'] if proof else ['V1']
    if not (type(state['schema']) is int and state['schema']==1 and state['valid'] is True
            and state['requested']==state['actual']==opts.arm
            and re.fullmatch('[a-f0-9]{16}',state['seal'])
            and type(state['registered']) is int and state['registered']==len(state['parts'])
            and all(p['ok'] is True for p in state['parts'])
            and sorted(p['name'] for p in state['parts'])==expected):
        raise RuntimeError('Invalid registration, verdict or arm')
    return state['seal'],expires


def ledger_files(data,opts,run,seal):
    import zlib
    def check(ok):
        if not ok:
            raise ValueError('Missing, stale or incomplete final ledger')
    check(data.is_dir() and data.resolve(strict=True)==data.absolute())
    for p in data.rglob('*'):
        check(not p.is_symlink() and not p.name.endswith(('.part','.invalid')))
    def plain(name):
        p=data/name
        check(p.is_file() and not p.is_symlink() and p.stat().st_size>0)
        if name in ('nora219.json','v1.frames.csv','flight.csv','nora.csv','route218.csv','v3.seal'):
            check(p.stat().st_size<=4*1024*1024)
        return p.read_bytes()
    meta=ledger_json(plain('nora219.json'))
    lab=meta['lab']
    check(meta['run']==run and meta['mode']==opts.mode and meta['rows']==690 and
          meta['interrupted'] is False and not meta['recovery'] and
          lab['requested']==lab['actual']==opts.arm and lab['partial']=='' and lab['seal']==seal)
    for name in ('flight.csv','nora.csv','route218.csv'):
        body=plain(name)
        check(body.count(b'\n')==691 and body.endswith(b'\n') and
              meta['files_crc32'][name]==f'{zlib.crc32(body):08x}')
    v1=plain('v1.frames.csv').decode('ascii').split('\n')
    check(len(v1)==692 and not v1[-1] and v1[0]==
          'serial,arm,pages,compact,parents,draws,batches,candidates,tris,candidate_tris,uploads,parent_hash,a_hash,merged_hash,valid')
    for i,line in enumerate(v1[1:-1],1):
        cells=line.split(',')
        check(len(cells)==15 and cells[:2]==[str(i),opts.arm] and cells[-1]=='1')
    if getattr(opts,'v3_proof',False):
        check(plain('v3.seal')==f'VO,690,{run}\n'.encode())
        for k in ('controls','frames','pages','rows','groups'):
            p=data/('v3.'+k+'.csv')
            check(p.is_file() and not p.is_symlink() and p.stat().st_size>0)
    else:
        check(not any(data.glob('v3.*')))


def record(device, output, run, opts):
    args = ['xcrun', 'devicectl', 'device', 'process', 'launch', '--device', device,
            '--terminate-existing', '--console', '--timeout', '1200', BUNDLE, '--',
            '--quality', str(getattr(opts,'quality',getattr(opts,'q',1))), '--duo', opts.mode, '--run', run]
    ledger = opts.mode in ('nora-stages','nora-photos') and getattr(opts,'arm','') in ('VS','VO')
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
            expires = None
            last = ''
            while time.monotonic() < deadline:
                if ledger:
                    seal,expires=ledger_receipt(log.read_bytes(),opts,run,time.monotonic(),expires,
                                                proc.poll() is not None)
                    if seal is not None:
                        break
                    time.sleep(.1 if expires is not None else 1)
                    continue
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
            if ledger:
                again,_=ledger_receipt(log.read_bytes(),opts,run,time.monotonic())
                if again!=seal:
                    raise RuntimeError('Ledger changed during collection')
                ledger_files(output/'data',opts,run,seal)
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
