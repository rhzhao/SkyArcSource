"""Independent F-group Neon CPU verification & counterexample suite for E1 v9.

Read-only on D/jobs/E1/{v7,v8,v9} and historical archives. Writes only under
D/review/e1-v9-neon/. No device contact, GPU use, builds, or delegation.
"""
from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path
import csv
import hashlib
import io
import json
import os
import runpy
import shutil
import struct
import subprocess
import sys
import zlib
import numpy as np
from PIL import Image

D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07')
O = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406')
V7 = D / 'jobs/E1/v7'
V8 = D / 'jobs/E1/v8'
V9 = D / 'jobs/E1/v9'
OUT = D / 'review/e1-v9-neon'
WORK = OUT / 'tmp/work'

if WORK.exists():
    shutil.rmtree(WORK)
WORK.mkdir(parents=True, exist_ok=True)

# Load v9 modules read-only (no bytecode because caller uses python3 -B)
col9 = runpy.run_path(str(V9 / 'collect232.py'))
cmp9 = runpy.run_path(str(V9 / 'compare232.py'))
C9 = col9['CLOCK']
U9 = col9['UNIFORM']
S7 = V7 / 'samples/v7'
N7 = col9['pinned'](S7 / 'duo-nora.py', col9['VALIDATOR_SHA'], 'FN')
BUNDLE = N7['strict232']((S7 / 'SYNTHETIC-ONLY-BUNDLE.json').read_text())
LEDGER_V8 = N7['strict232']((V8 / 'samples/synthetic-ledger.json').read_text())

results = {}


def sha_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha_file(p: Path) -> str:
    return sha_bytes(p.read_bytes())


def read_json(p: Path):
    return N7['strict232'](p.read_text())


def write_json(p: Path, obj):
    p.write_text(json.dumps(obj, sort_keys=True, indent=2, allow_nan=False) + '\n')


def read_jsonl(p: Path):
    return [N7['strict232'](line) for line in p.read_text().splitlines()]


def write_jsonl(p: Path, items):
    p.write_text(''.join(json.dumps(x, separators=(',', ':'), allow_nan=False) + '\n' for x in items))


def read_csv(p: Path):
    with p.open() as f:
        return list(csv.DictReader(f, strict=True))


def write_csv(p: Path, rows):
    with p.open('w', newline='') as f:
        w = csv.DictWriter(f, rows[0], lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def opts(entries):
    return dict(
        bundle=BUNDLE,
        approved_bundle_sha256=col9['TEST_BUNDLE_SHA'],
        validator=S7 / 'duo-nora.py',
        validator_sha256=col9['VALIDATOR_SHA'],
        expected_pin='0' * 64,
        debits=entries,
        ledger_sha256=C9['seal'](entries),
    )


def copy_dusk(tag: str, name: str, with_record=False) -> Path:
    src = V9 / 'samples' / name
    dst = WORK / tag / name
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=None if with_record else shutil.ignore_patterns('record.json'))
    return dst


def reseal_inner(folder: Path, update_launch=True):
    data = folder / 'data'
    app_p = data / 'nora219.json'
    app = read_json(app_p)
    for k in list(app['files_crc32'].keys()):
        raw = (data / k).read_bytes()
        app['files_crc32'][k] = f'{zlib.crc32(raw):08x}'
        if 'files_sha256' in app:
            app['files_sha256'][k] = sha_bytes(raw)
    write_json(app_p, app)
    if update_launch and app['mode'] == 'nora-photos':
        log_p = folder / 'launch.log'
        lines = log_p.read_text().splitlines()
        marker = 'Duo232 manifest run=' + app['run'] + ' sha256=' + sha_file(app_p)
        log_p.write_text('\n'.join(marker if x.startswith('Duo232 manifest') else x for x in lines) + '\n')


def update_ledger_entry(entries, folder: Path, **extra):
    out = deepcopy(entries)
    item = next(x for x in out if x['name'] == folder.name)
    item['spec'] = sha_file(folder / 'spec.json')
    item['snapshot_sha256'] = C9['seal'](col9['hashes'](folder))
    item.update(extra)
    return out


def seal_receipt(folder: Path, res: dict):
    write_json(folder / 'record.json', dict(res, hashes=col9['hashes'](folder)))


def capture_exc(fn):
    try:
        val = fn()
        return {'status': 'ok', 'result_keys': sorted(val.keys()) if isinstance(val, dict) else type(val).__name__, 'val': val}
    except Exception as exc:
        out = {'status': 'error', 'type': type(exc).__name__, 'msg': str(exc)}
        if hasattr(exc, 'result'):
            out['excluded_result'] = {k: exc.result.get(k) for k in (
                'exclude', 'critical', 'heat', 'grant_timing', 'install_permitted',
                'assessment', 'original_snapshot_matched', 'diagnostic_only',
                'complete_capture_verified', 'contract')}
        if hasattr(exc, 'reported_starts'):
            out['reported_starts'] = exc.reported_starts
            out['remaining_verified'] = exc.remaining_verified
            out['grant_timing'] = exc.grant_timing
        return out


# =========================================================================
# 1. Independent byte-for-byte replay of v9 regression232.py in our own dir
# =========================================================================
def test_regression_replay():
    # Copy regression232.py and the 4 modules + route230.json into WORK/reg_mirror/v9
    # with symlinks? No, regression232.py rejects symlinks! We can patch V7/V8 paths in our
    # local copy of regression232.py so it reads D/jobs/E1/{v7,v8} read-only and writes
    # ONLY to WORK/reg_mirror/samples.
    reg_dir = WORK / 'reg_mirror'
    reg_dir.mkdir(parents=True, exist_ok=True)
    for fn in ('chronology232.py', 'collect232.py', 'compare232.py', 'uniforms232.py', 'route230.json'):
        shutil.copy2(V9 / fn, reg_dir / fn)
    src = (V9 / 'regression232.py').read_text()
    src = src.replace("V8=HERE.parent/'v8'", f"V8=Path({str(V8)!r})")
    src = src.replace("V7=HERE.parent/'v7'", f"V7=Path({str(V7)!r})")
    (reg_dir / 'regression232.py').write_text(src)
    env = dict(os.environ, TMPDIR=str(OUT / 'tmp'), OPENBLAS_NUM_THREADS='1',
               VECLIB_MAXIMUM_THREADS='1', OMP_NUM_THREADS='1', PYTHONDONTWRITEBYTECODE='1')
    proc = subprocess.run([sys.executable, '-B', 'regression232.py', 'samples'],
                          cwd=reg_dir, capture_output=True, text=True, env=env)
    assert proc.returncode == 0, f'regression replay failed: {proc.stderr}'
    # Compare every file in reg_dir/samples vs V9/samples
    mine = {p.relative_to(reg_dir / 'samples').as_posix(): sha_file(p)
            for p in sorted((reg_dir / 'samples').rglob('*')) if p.is_file()}
    theirs = {p.relative_to(V9 / 'samples').as_posix(): sha_file(p)
              for p in sorted((V9 / 'samples').rglob('*')) if p.is_file()}
    diff_keys = [k for k in set(mine) | set(theirs) if mine.get(k) != theirs.get(k)]
    return {
        'returncode': proc.returncode,
        'stderr_empty': proc.stderr == '',
        'file_count': len(mine),
        'byte_identical_to_v9_samples': mine == theirs,
        'diff_keys': diff_keys,
        'stdout_matches_v9_receipt': proc.stdout == read_json(V9 / 'receipt.json')['first']['stdout'],
    }


results['1_regression_replay'] = test_regression_replay()

# =========================================================================
# 2. CE-V8-1 follow-up: Excluded232 vs seal/receipt/manifest/CapturedDrop
# =========================================================================
def test_ce_v8_1_followup():
    out = {}
    # 1A: tamper thermal=3 + forged record.json key, snapshot UNCHANGED
    f1a = copy_dusk('1a', 'TEST-DUSK-F', with_record=True)
    rows = read_csv(f1a / 'data/flight.csv')
    rows[99]['thermal'] = '3'
    write_csv(f1a / 'data/flight.csv', rows)
    reseal_inner(f1a, update_launch=True)
    rec = read_json(f1a / 'record.json')
    rec['forged_approval'] = True
    write_json(f1a / 'record.json', rec)
    out['1a_tampered_snapshot_check'] = capture_exc(lambda: col9['check'](f1a, **opts(LEDGER_V8)))
    out['1a_tampered_snapshot_extra'] = capture_exc(lambda: col9['extra'](f1a, **opts(LEDGER_V8)))

    # 1C: consistent snapshot + thermal=3 + existing record.json with forged key, called via check(receipt=False)!
    f1c = copy_dusk('1c', 'TEST-DUSK-F', with_record=False)
    rows = read_csv(f1c / 'data/flight.csv')
    rows[99]['thermal'] = '3'
    write_csv(f1c / 'data/flight.csv', rows)
    reseal_inner(f1c, update_launch=True)
    led1c = update_ledger_entry(LEDGER_V8, f1c)
    exc1c = capture_exc(lambda: col9['check'](f1c, **opts(led1c)))
    out['1c_clean_thermal_check'] = exc1c
    # Now save genuine excluded receipt, then tamper record.json with forged key and call check(receipt=False)
    try:
        col9['check'](f1c, **opts(led1c))
    except col9['Excluded232'] as e:
        seal_receipt(f1c, e.result)
    out['1c_clean_thermal_extra'] = capture_exc(lambda: col9['extra'](f1c, **opts(led1c)))
    rec = read_json(f1c / 'record.json')
    rec['forged_approval'] = True
    write_json(f1c / 'record.json', rec)
    out['1c_forged_receipt_via_check_receipt_false'] = capture_exc(lambda: col9['check'](f1c, **opts(led1c)))
    # Tamper critical=False on excluded receipt
    rec.pop('forged_approval')
    rec['critical'] = False
    write_json(f1c / 'record.json', rec)
    out['1c_tampered_critical_via_extra'] = capture_exc(lambda: col9['extra'](f1c, **opts(led1c)))
    # Test v8 receipt rejected on v9 folder
    f1v8 = copy_dusk('1v8', 'TEST-DUSK-F', with_record=False)
    shutil.copy2(V8 / 'samples/TEST-DUSK-F/record.json', f1v8 / 'record.json')
    out['1c_v8_receipt_on_v9'] = capture_exc(lambda: col9['extra'](f1v8, **opts(LEDGER_V8)))

    # 1D: CapturedDrop232 at frame 150 + thermal=3 at row 100 + corrupted Nora-05.png (consistent snapshot)
    f1d = copy_dusk('1d', 'TEST-DUSK-F', with_record=False)
    rows = read_csv(f1d / 'data/flight.csv')
    rows[99]['thermal'] = '3'
    rows[210]['skips'] = '1'
    write_csv(f1d / 'data/flight.csv', rows)
    # Corrupt Nora-05.png to non-PNG garbage!
    (f1d / 'data/Nora-05.png').write_bytes(b'CORRUPT_NOT_A_PNG_BYTES')
    reseal_inner(f1d, update_launch=True)
    led1d = update_ledger_entry(LEDGER_V8, f1d)
    out['1d_captured_drop_plus_heat3_plus_corrupt_png'] = capture_exc(lambda: col9['check'](f1d, **opts(led1d)))

    # 1E: Thermal=3 + bad Uniforms on frame 150 (consistent snapshot)
    f1e = copy_dusk('1e', 'TEST-DUSK-F', with_record=False)
    rows = read_csv(f1e / 'data/flight.csv')
    rows[99]['thermal'] = '3'
    write_csv(f1e / 'data/flight.csv', rows)
    cap = read_jsonl(f1e / 'data/capture232.jsonl')
    for vw in ('main', 'mirror'):
        cap[0]['binding'][vw]['globals'][106] = U9['bit'](99.0)
    write_jsonl(f1e / 'data/capture232.jsonl', cap)
    reseal_inner(f1e, update_launch=True)
    led1e = update_ledger_entry(LEDGER_V8, f1e)
    out['1e_thermal3_plus_bad_uniforms'] = capture_exc(lambda: col9['check'](f1e, **opts(led1e)))

    # 1F: Excluded run cannot enter compare232
    out['1f_excluded_into_compare'] = capture_exc(
        lambda: cmp9['compare']([f1c, V9 / 'samples/TEST-DUSK-FN'], **opts(led1c)))
    return out


results['2_ce_v8_1_followup'] = test_ce_v8_1_followup()

# =========================================================================
# 3. CE-V8-2 follow-up: Window isolation & outer/inter-run boundaries
# =========================================================================
def test_ce_v8_2_followup():
    out = {}
    # 2C (CE-V9-B1): Unbounded outer edges: index=0 before.json in 1970, index=last after.json in 2099!
    f0 = copy_dusk('2c', 'TEST-DUSK-F', with_record=False)
    f1 = copy_dusk('2c', 'TEST-DUSK-FN', with_record=False)
    bef = read_json(f0 / 'before.json')
    bef['at'] = '1970-01-01T00:00:01.000Z'
    write_json(f0 / 'before.json', bef)
    aft = read_json(f1 / 'after.json')
    aft['at'] = '2099-12-31T23:59:59.000Z'
    write_json(f1 / 'after.json', aft)
    led2c = deepcopy(LEDGER_V8[:2])  # 2-entry ledger so f0 is index=0 and f1 is index=last
    led2c = update_ledger_entry(led2c, f0)
    led2c = update_ledger_entry(led2c, f1)
    r0 = col9['check'](f0, **opts(led2c))
    seal_receipt(f0, r0)
    r1 = col9['check'](f1, **opts(led2c))
    seal_receipt(f1, r1)
    p2c = cmp9['compare']([f0, f1], **opts(led2c))
    out['2c_outer_unbounded_1970_2099'] = {
        'accepted_check_extra_compare': True,
        'comparison': p2c['comparison'],
        'f0_before_to_launch_s': (r0['chronology']['controller']['launch_us'] - r0['chronology']['controller']['before_us']) / 1e6,
        'f1_ended_to_after_s': (r1['chronology']['controller']['after_us'] - r1['chronology']['controller']['ended_us']) / 1e6,
    }

    # 2D (CE-V9-B2): Inter-run after/before overlap across a non-compared prior run!
    # Ledger order: [1: TEST-TIMING-OFF (ended=T0, after=T0+30s), 2: TEST-DUSK-F (at=T0+205s, before=T0+1s), 3: TEST-DUSK-FN]
    t0 = copy_dusk('2d', 'TEST-TIMING-OFF', with_record=False)
    d0 = copy_dusk('2d', 'TEST-DUSK-F', with_record=False)
    d1 = copy_dusk('2d', 'TEST-DUSK-FN', with_record=False)
    # Shift t0 to be 205s BEFORE d0!
    d0_at = datetime.fromisoformat(LEDGER_V8[0]['at'])
    t0_end = d0_at - timedelta(seconds=205)
    t0_start = t0_end - timedelta(seconds=25)
    t0_bef = read_json(t0 / 'before.json'); t0_bef['at'] = (t0_start - timedelta(seconds=1)).isoformat(timespec='milliseconds'); write_json(t0 / 'before.json', t0_bef)
    t0_spec = read_json(t0 / 'spec.json'); t0_spec['at'] = t0_start.isoformat(timespec='milliseconds'); write_json(t0 / 'spec.json', t0_spec)
    t0_ended = read_json(t0 / 'ended.json'); t0_ended['at'] = t0_end.isoformat(timespec='milliseconds'); t0_ended['epoch'] = t0_end.timestamp(); write_json(t0 / 'ended.json', t0_ended)
    # Set t0 after.json to T0 + 30s!
    t0_aft = read_json(t0 / 'after.json'); t0_aft['at'] = (t0_end + timedelta(seconds=30)).isoformat(timespec='milliseconds'); write_json(t0 / 'after.json', t0_aft)
    # Set d0 before.json to T0 + 1s (29s BEFORE t0.after.json, and 204s BEFORE d0 launch!)
    d0_bef = read_json(d0 / 'before.json'); d0_bef['at'] = (t0_end + timedelta(seconds=1)).isoformat(timespec='milliseconds'); write_json(d0 / 'before.json', d0_bef)
    led2d = [
        dict(ordinal=1, name='TEST-TIMING-OFF', spec=sha_file(t0 / 'spec.json'),
             at=t0_start.isoformat(timespec='milliseconds'),
             ended=dict(at=t0_ended['at'], epoch=t0_ended['epoch']),
             outcome='exported', snapshot_sha256=C9['seal'](col9['hashes'](t0))),
        dict(LEDGER_V8[0], ordinal=2, spec=sha_file(d0 / 'spec.json'),
             snapshot_sha256=C9['seal'](col9['hashes'](d0))),
        dict(LEDGER_V8[1], ordinal=3, spec=sha_file(d1 / 'spec.json'),
             snapshot_sha256=C9['seal'](col9['hashes'](d1))),
    ]
    rt0 = col9['check'](t0, **opts(led2d)); seal_receipt(t0, rt0)
    rd0 = col9['check'](d0, **opts(led2d)); seal_receipt(d0, rd0)
    rd1 = col9['check'](d1, **opts(led2d)); seal_receipt(d1, rd1)
    p2d = cmp9['compare']([d0, d1], **opts(led2d))
    out['2d_inter_run_after_before_overlap'] = {
        'accepted_all_checks_and_compare': True,
        'run1_after_us': rt0['chronology']['controller']['after_us'],
        'run2_before_us': rd0['chronology']['controller']['before_us'],
        'overlap_seconds': (rt0['chronology']['controller']['after_us'] - rd0['chronology']['controller']['before_us']) / 1e6,
        'run2_before_to_launch_s': (rd0['chronology']['controller']['launch_us'] - rd0['chronology']['controller']['before_us']) / 1e6,
        'comparison': p2d['comparison'],
    }
    return out


results['3_ce_v8_2_followup'] = test_ce_v8_2_followup()

# =========================================================================
# 4. Transaction order, misgrouping / bracket-skipping, replay & clock screen
# =========================================================================
def test_order_misgroup_replay():
    out = {}
    base_f = V9 / 'samples/TEST-DUSK-F'
    base_fn = V9 / 'samples/TEST-DUSK-FN'
    base_t = V9 / 'samples/TEST-TIMING-OFF'

    # Basic misordering / misgrouping rejections
    out['reversed_dusk_fn_f'] = capture_exc(lambda: cmp9['compare']([base_fn, base_f], **opts(LEDGER_V8)))
    out['duplicate_f_f'] = capture_exc(lambda: cmp9['compare']([base_f, base_f], **opts(LEDGER_V8)))
    out['wrong_count_3_for_dusk'] = capture_exc(lambda: cmp9['compare']([base_f, base_fn, base_f], **opts(LEDGER_V8)))
    out['timing_in_compare'] = capture_exc(lambda: cmp9['compare']([base_f, base_t], **opts(LEDGER_V8)))

    # Bracket-skipping / cherry-picking across an intervening EXPORTED run (CE-V9-B3):
    # Ledger: [1: TEST-DUSK-F (exported), 2: TEST-DUSK-FN-BAD (exported), 3: TEST-DUSK-FN (exported)]
    f1 = copy_dusk('skip', 'TEST-DUSK-F', with_record=False)
    fn_good = copy_dusk('skip', 'TEST-DUSK-FN', with_record=False)
    t_end = datetime.fromisoformat(LEDGER_V8[0]['ended']['at'])
    mid_at = t_end + timedelta(seconds=185)
    mid_end = mid_at + timedelta(seconds=21)
    mid_exported = dict(
        ordinal=2, name='TEST-DUSK-FN-BAD', spec='b' * 64,
        at=mid_at.isoformat(timespec='milliseconds'),
        ended=dict(at=mid_end.isoformat(timespec='milliseconds'), epoch=mid_end.timestamp()),
        outcome='exported', snapshot_sha256='c' * 64,
    )
    # Shift fn_good timestamps forward by 210s so cooldown >= 180s after mid_end
    led_skip = [LEDGER_V8[0], mid_exported, deepcopy(LEDGER_V8[1])]
    shift_s = 210
    for fn in ('before.json', 'spec.json', 'ended.json', 'after.json'):
        doc = read_json(fn_good / fn)
        dt = datetime.fromisoformat(doc['at']) + timedelta(seconds=shift_s)
        doc['at'] = dt.isoformat(timespec='milliseconds')
        if 'epoch' in doc:
            doc['epoch'] = dt.timestamp()
        write_json(fn_good / fn, doc)
    # Also shift device timestamps in fn_good by +210s to keep common_offset consistent
    T = C9['TICKS']
    for fname, cols in [('flight.csv', ('gpu_start_s', 'gpu_end_s', 'present_s')), ('nora.csv', ('submit_s',))]:
        rows = read_csv(fn_good / 'data' / fname)
        for r in rows:
            for col in cols:
                tk = C9['ticks'](r[col])
                if tk > 0:
                    w, p = divmod(tk + shift_s * T, T)
                    r[col] = f'{w}.{p:08d}'
        write_csv(fn_good / 'data' / fname, rows)
    reseal_inner(fn_good)
    fn_spec = read_json(fn_good / 'spec.json')
    fn_end = read_json(fn_good / 'ended.json')
    led_skip[2].update(
        ordinal=3,
        at=(datetime.fromisoformat(LEDGER_V8[1]['at']) + timedelta(seconds=shift_s)).isoformat(timespec='milliseconds'),
        ended=dict(at=fn_end['at'], epoch=fn_end['epoch']),
        spec=sha_file(fn_good / 'spec.json'),
        snapshot_sha256=C9['seal'](col9['hashes'](fn_good)),
    )
    led_skip[0] = update_ledger_entry(led_skip, f1)[0]
    r_f1 = col9['check'](f1, **opts(led_skip)); seal_receipt(f1, r_f1)
    r_fn = col9['check'](fn_good, **opts(led_skip)); seal_receipt(fn_good, r_fn)
    p_skip = cmp9['compare']([f1, fn_good], **opts(led_skip))
    out['bracket_skip_intervening_exported'] = {
        'accepted': True,
        'comparison': p_skip['comparison'],
        'compared_ordinals': [c['controller']['debit']['ordinal'] for c in p_skip['chronology']],
        'ledger_spent': p_skip['ledger']['spent'],
        'intervening_outcome': p_skip['ledger']['windows'][1]['outcome'],
    }

    # Device reboot / backward monotonic clock rejected
    fn_reb = copy_dusk('reboot', 'TEST-DUSK-FN', with_record=False)
    for fname, cols in [('flight.csv', ('gpu_start_s', 'gpu_end_s', 'present_s')), ('nora.csv', ('submit_s',))]:
        rows = read_csv(fn_reb / 'data' / fname)
        for r in rows:
            for col in cols:
                tk = C9['ticks'](r[col])
                if tk > 0:
                    w, p = divmod(tk - 1000 * T, T)
                    r[col] = f'{w}.{p:08d}'
        write_csv(fn_reb / 'data' / fname, rows)
    reseal_inner(fn_reb)
    led_reb = update_ledger_entry(LEDGER_V8, fn_reb)
    r_reb = col9['check'](fn_reb, **opts(led_reb)); seal_receipt(fn_reb, r_reb)
    out['device_clock_backward_reboot'] = capture_exc(lambda: cmp9['compare']([base_f, fn_reb], **opts(led_reb)))

    # Tight clock screen bypass (CE-V9-B4):
    # (a) 100.01 us alternating + 10 ns (1 tick) constant on gpu_end_s -> 0/689 within_100us AND 0/690 gpu_duration_equal
    # (b) 35 sparse odd rows +100.01 us + 70 rows +10 ns on gpu_end_s -> 619/689 within_100us AND 620/690 gpu_duration_equal
    for tag, sparse in [('tight_100_01us_plus_10ns_all', False), ('sparse_35_plus_70_10ns', True)]:
        dst = copy_dusk(tag, 'TEST-DUSK-FN', with_record=False)
        wall_f = C9['bounds'](*(read_json(base_f / f'{k}.json') for k in ('before', 'spec', 'ended', 'after')))
        wall_fn = C9['bounds'](*(read_json(dst / f'{k}.json') for k in ('before', 'spec', 'ended', 'after')))
        shift_ticks = (wall_fn['launch_us'] - wall_f['launch_us']) * 100
        for fname, cols in [('flight.csv', ('gpu_start_s', 'gpu_end_s', 'present_s')), ('nora.csv', ('submit_s',))]:
            src_rows = read_csv(base_f / 'data' / fname)
            dst_rows = read_csv(dst / 'data' / fname)
            for j, (sr, dr) in enumerate(zip(src_rows, dst_rows)):
                for col in cols:
                    tk = C9['ticks'](sr[col])
                    if tk > 0:
                        if col == 'present_s':
                            # keep present_s >= gpu_end_s + monotone
                            extra = (10001 if (j % 2 and (not sparse or j < 70)) else 0) + (1 if (not sparse or j < 70) else 0)
                        else:
                            extra = 10001 if (j % 2 and (not sparse or j < 70)) else 0
                            if col == 'gpu_end_s' and (not sparse or j < 70):
                                extra += 1  # +10 ns!
                        w, p = divmod(tk + shift_ticks + extra, T)
                        dr[col] = f'{w}.{p:08d}'
                    else:
                        dr[col] = sr[col]
                if fname == 'nora.csv':
                    dr['displayed'] = sr['displayed']
                    dr['present_seen'] = sr['present_seen']
            write_csv(dst / 'data' / fname, dst_rows)
        reseal_inner(dst)
        led_b = update_ledger_entry(LEDGER_V8, dst)
        r_b = col9['check'](dst, **opts(led_b)); seal_receipt(dst, r_b)
        p_b = cmp9['compare']([base_f, dst], **opts(led_b))
        out[tag] = {
            'accepted': True,
            'comparison': p_b['comparison'],
            'pairwise': p_b['separation']['pairwise'][0],
        }
    return out


results['4_order_misgroup_replay'] = test_order_misgroup_replay()

# =========================================================================
# 5. Historical real iPhone Duo runs vs v9 telemetry() & similarities()
# =========================================================================
def test_historical_real_duo():
    runs_dir = O / 'runs'
    photo_streams = []
    timing_checks = []
    for run_path in sorted(runs_dir.iterdir()):
        data_dir = run_path / 'data'
        if not (data_dir / 'flight.csv').is_file() or not (data_dir / 'nora.csv').is_file():
            continue
        f_rows = read_csv(data_dir / 'flight.csv')
        n_rows = read_csv(data_dir / 'nora.csv')
        if len(f_rows) != len(n_rows) or not f_rows:
            continue
        merged = [dict(f, **n) for f, n in zip(f_rows, n_rows)]
        # Build synthetic wide wall clock covering the stream
        submit0 = C9['ticks'](merged[0]['submit_s'])
        end_max = max(max(C9['ticks'](r['gpu_end_s']), C9['ticks'](r['present_s'])) for r in merged)
        dur_us = (end_max - submit0) // 100 + 5_000_000
        wall = dict(before_us=1_000_000, launch_us=2_000_000, marker_us=2_000_000 + dur_us,
                    ended_us=2_000_000 + dur_us, after_us=3_000_000 + dur_us)
        res = capture_exc(lambda: C9['telemetry'](merged, set(), wall))
        if res['status'] == 'ok':
            if len(merged) == 690:
                photo_streams.append((run_path.name, res['val']))
            else:
                timing_checks.append((run_path.name, len(merged), 'ok'))
        else:
            timing_checks.append((run_path.name, len(merged), f"{res['type']}: {res['msg']}"))
    # Pairwise similarities on all real 690-row photo runs
    max_within_100us = 0
    max_pair = None
    max_dur_eq = 0
    rejected_real_pairs = []
    for i in range(len(photo_streams)):
        for j in range(i + 1, len(photo_streams)):
            name_i, ci = photo_streams[i]
            name_j, cj = photo_streams[j]
            sim = capture_exc(lambda: C9['similarities']([ci, cj]))
            if sim['status'] == 'ok':
                m = sim['val'][0]
                top = max(v[0] for v in m['within_100us'].values())
                if top > max_within_100us:
                    max_within_100us = top
                    max_pair = (name_i, name_j, m['within_100us'], m['gpu_duration_equal'])
                if m['gpu_duration_equal'][0] > max_dur_eq:
                    max_dur_eq = m['gpu_duration_equal'][0]
            else:
                rejected_real_pairs.append((name_i, name_j, sim['msg']))
    return {
        'real_690_runs_passing_v9_telemetry': len(photo_streams),
        'other_runs_summary': timing_checks,
        'real_690_pairs_tested': len(photo_streams) * (len(photo_streams) - 1) // 2,
        'rejected_real_pairs': rejected_real_pairs,
        'max_real_within_100us': max_within_100us,
        'max_real_pair_detail': max_pair,
        'max_real_gpu_duration_equal': max_dur_eq,
    }


results['5_historical_real_duo'] = test_historical_real_duo()

# =========================================================================
# 6. Full period=0 (123 frames / 125 PNGs) end-to-end positive & negative controls
# =========================================================================
def fill_day_uniforms(entry, row):
    i = entry['index']
    frac = (i - 150) / 400.0
    y, vy, speed = U9['vertical_and_speed'](N7['KNOTS'], i)
    pitch = 0.005 - 0.008 * frac
    spool = 0.7435 + 0.002 * frac
    fuel = U9['f32'](4480.0 - 45.0 * frac)
    tank = U9['f32'](fuel * 0.48)
    values = dict(U9['STATIC'])
    values.update({
        104: speed, 136: speed, 132: y, 167: vy, 107: float(row['agl']), 133: float(row['agl']),
        92: pitch, 96: -0.42 * pitch, 97: -0.42 * pitch, 105: spool, 135: -0.001 + 0.003 * frac,
        140: 82.4 - 1.4 * frac, 141: 62.0 + 38.0 * spool ** 0.58, 142: fuel / 8200.0,
        143: 1.0 + 0.02 * frac, 153: 415.0 + 475.0 * spool ** 0.85, 155: fuel, 158: tank,
        159: fuel - tank, 165: 0.005 - 0.003 * frac,
    })
    for view in ('main', 'mirror'):
        for slot, value in values.items():
            entry['binding'][view]['globals'][slot] = U9['bit'](value)


def build_day_triplet(tag: str):
    day_dir = WORK / tag
    folders = []
    entries = []
    for ord_num, name in enumerate(('TEST-DAY', 'TEST-DAY-FN', 'TEST-DAY-F2'), 1):
        dst = day_dir / name
        shutil.copytree(S7 / name, dst, ignore=shutil.ignore_patterns('record.json'))
        # Fill 67 Uniforms slots in capture232.jsonl
        f_rows = read_csv(dst / 'data/flight.csv')
        n_rows = read_csv(dst / 'data/nora.csv')
        merged = [dict(f, **n) for f, n in zip(f_rows, n_rows)]
        cap = read_jsonl(dst / 'data/capture232.jsonl')
        for item in cap:
            fill_day_uniforms(item, merged[item['index'] + 60])
        write_jsonl(dst / 'data/capture232.jsonl', cap)
        reseal_inner(dst, update_launch=True)
        spec = read_json(dst / 'spec.json')
        ended = read_json(dst / 'ended.json')
        entries.append(dict(
            ordinal=ord_num, name=name, spec=sha_file(dst / 'spec.json'),
            at=spec['at'], ended=dict(at=ended['at'], epoch=ended['epoch']),
            outcome='exported', snapshot_sha256=C9['seal'](col9['hashes'](dst)),
        ))
        folders.append(dst)
    return folders, entries


def patch_png_pixels(folder: Path, rel_name: str, modifier_fn):
    """Modify PNG RGBA pixels and update rgba_crc32 + overlap PNG if needed."""
    p = folder / 'data' / rel_name
    with Image.open(p) as im:
        arr = np.array(im, dtype=np.uint8)
    modifier_fn(arr)
    buf = io.BytesIO()
    Image.fromarray(arr, mode='RGBA').save(buf, format='PNG', compress_level=1)
    blob = buf.getvalue()
    p.write_bytes(blob)
    raw = arr.tobytes()
    new_crc = f'{zlib.crc32(raw):08x}'
    cap = read_jsonl(folder / 'data/capture232.jsonl')
    for item in cap:
        if rel_name in item['files']:
            item['rgba_crc32'] = new_crc
            for other in item['files']:
                if other != rel_name:
                    (folder / 'data' / other).write_bytes(blob)
    write_jsonl(folder / 'data/capture232.jsonl', cap)
    reseal_inner(folder, update_launch=True)


def test_day_period0_e2e():
    out = {}
    # D1: Positive control (identical F0, FN, F2)
    folders, entries = build_day_triplet('day_d1')
    recs = []
    for f in folders:
        r = col9['check'](f, **opts(entries))
        seal_receipt(f, r)
        assert r == col9['extra'](f, **opts(entries))
        recs.append(r)
    p1 = cmp9['compare'](folders, **opts(entries))
    out['D1_day_identical_triplet'] = {
        'comparison': p1['comparison'],
        'assessment': p1['assessment'],
        'F_pair_compared': p1['F_pair_compared'],
        'repeat_F_checked': p1['repeat_F_checked'],
        'grant_timing': p1['grant_timing'],
        'install_permitted': p1['install_permitted'],
        'pairs_count': len(p1['pairs']),
        'pair_order': [(p['left'], p['right'], p['decoded_equal'], len(p['frames'])) for p in p1['pairs']],
        'uniforms_frames': [r['uniforms_v9']['frames'] for r in recs],
        'pairwise_clock_count': len(p1['separation']['pairwise']),
    }

    # D2: Repeated F drift (F0 != F2 on Nora-03.png by 1 pixel R+1) -> early exit!
    f2_drift = WORK / 'day_d2_f2' / 'TEST-DAY-F2'
    shutil.copytree(folders[2], f2_drift, ignore=shutil.ignore_patterns('record.json'))
    patch_png_pixels(f2_drift, 'Nora-03.png', lambda a: a.__setitem__((100, 200, 0), np.uint8((int(a[100, 200, 0]) + 1) % 256)))
    entries_d2 = update_ledger_entry(entries, f2_drift)
    r_d2 = col9['check'](f2_drift, **opts(entries_d2)); seal_receipt(f2_drift, r_d2)
    p2 = cmp9['compare']([folders[0], folders[1], f2_drift], **opts(entries_d2))
    out['D2_repeated_F_drift_early_exit'] = {
        'comparison': p2['comparison'],
        'assessment': p2['assessment'],
        'grant_timing': p2['grant_timing'],
        'pairs_count': len(p2['pairs']),
        'pair0': (p2['pairs'][0]['left'], p2['pairs'][0]['right'], p2['pairs'][0]['decoded_equal']),
        'nora03_nonzero': next(fr['nonzero_pixels'] for fr in p2['pairs'][0]['frames'] if fr['index'] == 429),
    }

    # D3: Candidate FN diff with EXACT 229 FT-F signed delta on Nora-01.png + 1 alpha pixel diff on Motion/frame-0228.png!
    fn_diff = WORK / 'day_d3_fn' / 'TEST-DAY-FN'
    shutil.copytree(folders[1], fn_diff, ignore=shutil.ignore_patterns('record.json'))
    # Load exact 229 FT-F delta on Nora-01.png
    idx01, old01 = cmp9['historical_points']('Nora-01.png', O)
    def apply_229_nora01(arr):
        flat = arr.reshape(-1, 4).astype(np.int16)
        # Ensure we don't clip: add old01 directly (check if synthetic Nora-01 clips!)
        # Actually, let's replace FN's Nora-01 with 229 FT and F0/F2's with 229 F?
        # Even cleaner: just apply old01 where no wrap occurs, or check if clip occurs!
        # Wait: let's check if arr[idx01] + old01 stays in [0, 255].
        # If synthetic PNG is near 0 or 255, better to set F0/F2/FN Nora-01 from 229 F / FT?
        # Wait: we can set flat[idx01] = np.clip(flat[idx01] + old01, 0, 255) ONLY if no clip!
        pass
    # Check if synthetic Nora-01 allows exact old01 addition without clipping:
    with Image.open(folders[0] / 'data/Nora-01.png') as im:
        arr01 = np.array(im, dtype=np.uint8)
    flat01 = arr01.reshape(-1, 4).astype(np.int16)
    shifted01 = flat01[idx01] + old01
    no_clip = bool(np.all((shifted01 >= 0) & (shifted01 <= 255)))
    if no_clip:
        def mod01(a):
            f = a.reshape(-1, 4).astype(np.int16)
            f[idx01] = f[idx01] + old01
            a[:] = f.astype(np.uint8).reshape(a.shape)
        patch_png_pixels(fn_diff, 'Nora-01.png', mod01)
    else:
        # Fallback: copy 229 F into F0/F2 Nora-01 and 229 FT into FN Nora-01 in a separate copy
        # Actually let's do that cleanly so historical_nonzero_match=True is guaranteed!
        f0_h = WORK / 'day_d3_fn/TEST-DAY'
        f2_h = WORK / 'day_d3_fn/TEST-DAY-F2'
        shutil.copytree(folders[0], f0_h, ignore=shutil.ignore_patterns('record.json'))
        shutil.copytree(folders[2], f2_h, ignore=shutil.ignore_patterns('record.json'))
        with Image.open(O / 'runs/r5-day-F/data/Nora-01.png') as im:
            raw_f = np.array(im, dtype=np.uint8)
        with Image.open(O / 'runs/r5-day-FT/data/Nora-01.png') as im:
            raw_ft = np.array(im, dtype=np.uint8)
        patch_png_pixels(f0_h, 'Nora-01.png', lambda a: a.__setitem__(slice(None), raw_f))
        patch_png_pixels(f2_h, 'Nora-01.png', lambda a: a.__setitem__(slice(None), raw_f))
        patch_png_pixels(fn_diff, 'Nora-01.png', lambda a: a.__setitem__(slice(None), raw_ft))
        folders = [f0_h, fn_diff, f2_h]
    # Also inject 1-pixel alpha diff on Motion/frame-0228.png
    patch_png_pixels(fn_diff, 'Motion/frame-0228.png', lambda a: a.__setitem__((10, 20, 3), np.uint8(254 if a[10, 20, 3] == 255 else 255)))
    entries_d3 = deepcopy(entries)
    if no_clip:
        entries_d3 = update_ledger_entry(entries_d3, fn_diff)
        r_fn3 = col9['check'](fn_diff, **opts(entries_d3)); seal_receipt(fn_diff, r_fn3)
        p3 = cmp9['compare']([folders[0], fn_diff, folders[2]], **opts(entries_d3))
    else:
        for f in folders:
            entries_d3 = update_ledger_entry(entries_d3, f)
        for f in folders:
            r = col9['check'](f, **opts(entries_d3)); seal_receipt(f, r)
        p3 = cmp9['compare'](folders, **opts(entries_d3))
    p3_01 = next(fr for fr in p3['pairs'][1]['frames'] if fr['index'] == 150)
    p3_228 = next(fr for fr in p3['pairs'][1]['frames'] if fr['index'] == 228)
    out['D3_day_candidate_diff_and_229_overlap'] = {
        'comparison': p3['comparison'],
        'pair_decoded_equal': [(p['left'], p['right'], p['decoded_equal']) for p in p3['pairs']],
        'nora01_nonzero': p3_01['nonzero_pixels'],
        'nora01_max': p3_01['maximum'],
        'nora01_historical_nonzero_match': p3_01['historical_nonzero_match'],
        'nora01_overlap_pixels': p3_01['historical_overlap']['overlap_pixels'],
        'nora01_exact_signed_pixels': p3_01['historical_overlap']['exact_signed_pixels'],
        'nora01_same_sign_ratio': p3_01['historical_overlap']['same_sign_ratio'],
        'motion228_nonzero': p3_228['nonzero_pixels'],
        'motion228_alpha_pixels': p3_228['alpha_pixels'],
    }

    # D4: Motion directory tamper & overlap PNG mismatch
    f_extra = WORK / 'day_d4_extra/TEST-DAY'
    shutil.copytree(WORK / 'day_d1/TEST-DAY', f_extra, ignore=shutil.ignore_patterns('record.json'))
    (f_extra / 'data/Motion/extra.png').write_bytes(b'x')
    out['D4a_extra_motion_file'] = capture_exc(lambda: col9['check'](f_extra, **opts(entries)))

    f_ov = WORK / 'day_d4_overlap/TEST-DAY'
    shutil.copytree(WORK / 'day_d1/TEST-DAY', f_ov, ignore=shutil.ignore_patterns('record.json'))
    # Make Motion/frame-0264.png differ from Nora-02.png while keeping valid PNG + updated hashes
    with Image.open(f_ov / 'data/Motion/frame-0264.png') as im:
        arr264 = np.array(im, dtype=np.uint8)
    arr264[0, 0, 0] = np.uint8((int(arr264[0, 0, 0]) + 1) % 256)
    buf = io.BytesIO()
    Image.fromarray(arr264, mode='RGBA').save(buf, format='PNG', compress_level=1)
    (f_ov / 'data/Motion/frame-0264.png').write_bytes(buf.getvalue())
    reseal_inner(f_ov)
    entries_ov = update_ledger_entry(entries, f_ov)
    out['D4b_overlap_png_mismatch'] = capture_exc(lambda: col9['check'](f_ov, **opts(entries_ov)))

    # D5: compare232.replay(O) 229 historical control
    rep = cmp9['replay'](O)
    out['D5_replay_229_FT_F'] = {
        'nonzero_pixels': [r['nonzero_pixels'] for r in rep],
        'maximum': [r['maximum'] for r in rep],
        'same_sign_ratios': [r['historical_overlap']['same_sign_ratio'] for r in rep],
    }
    return out


results['6_day_period0_and_pixels'] = test_day_period0_e2e()

# =========================================================================
# 7. 14 Dynamic Uniforms words, fan warning & exit boundaries
# =========================================================================
def test_uniforms_and_exit_boundaries():
    out = {}
    # 7A: Synchronous -60 kg fuel across all 5 frames in BOTH F and FN vs ONLY FN
    f0 = copy_dusk('u7a', 'TEST-DUSK-F', with_record=False)
    f1 = copy_dusk('u7a', 'TEST-DUSK-FN', with_record=False)
    for folder in (f0, f1):
        cap = read_jsonl(folder / 'data/capture232.jsonl')
        for item in cap:
            for vw in ('main', 'mirror'):
                g = item['binding'][vw]['globals']
                u = N7['floats232'](g, 192)
                new_fuel = U9['f32'](u[155] - 60.0)
                new_t158 = U9['f32'](u[158] - 60.0)
                g[155] = U9['bit'](new_fuel)
                g[142] = U9['bit'](new_fuel / 8200.0)
                g[158] = U9['bit'](new_t158)
        write_jsonl(folder / 'data/capture232.jsonl', cap)
        reseal_inner(folder)
    led_both = update_ledger_entry(update_ledger_entry(LEDGER_V8, f0), f1)
    r0 = col9['check'](f0, **opts(led_both)); seal_receipt(f0, r0)
    r1 = col9['check'](f1, **opts(led_both)); seal_receipt(f1, r1)
    p_both = cmp9['compare']([f0, f1], **opts(led_both))
    out['7a_sync_minus60kg_both_runs'] = {'accepted': True, 'comparison': p_both['comparison']}
    # Single-run mismatch (base F vs perturbed FN) rejected by compare via binding_sha256
    led_one = update_ledger_entry(LEDGER_V8, f1)
    out['7a_minus60kg_one_run_compare'] = capture_exc(
        lambda: cmp9['compare']([V9 / 'samples/TEST-DUSK-F', f1], **opts(led_one)))

    # 7B: Fan warning on flat/increasing/fast-drop N1 vs absolute envelope reject
    # Test flat N1 across all 5 frames (old_fan == fan -> 4 alerts)
    f_flat = copy_dusk('u7b', 'TEST-DUSK-F', with_record=False)
    cap = read_jsonl(f_flat / 'data/capture232.jsonl')
    fan0 = N7['floats232'](cap[0]['binding']['main']['globals'], 192)[140]
    for item in cap:
        for vw in ('main', 'mirror'):
            item['binding'][vw]['globals'][140] = U9['bit'](fan0)
    write_jsonl(f_flat / 'data/capture232.jsonl', cap)
    reseal_inner(f_flat)
    led_flat = update_ledger_entry(LEDGER_V8, f_flat)
    r_flat = col9['check'](f_flat, **opts(led_flat))
    out['7b_flat_fan_warnings'] = {
        'accepted': True,
        'alert_count': len(r_flat['uniforms_v9']['fan_warnings']),
        'fan_trend_calibrated': r_flat['uniforms_v9']['fan_trend_calibrated'],
    }

    # 7C: Production package232 & capacity exit boundaries
    prod_bundle = deepcopy(BUNDLE)
    prod_bundle.pop('synthetic')
    for k, v in col9['FROZEN_A'].items():
        prod_bundle['libs'][k]['A'] = v
    # With TEST-ONLY placeholder in daylight FN -> must reject
    prod_bad_ph = deepcopy(prod_bundle)
    prod_bad_ph['libs']['daylight']['FN'] = sha_bytes(b'TEST-ONLY-daylight')
    out['7c_prod_rejects_test_placeholder'] = capture_exc(lambda: col9['package232'](prod_bad_ph, 'FN'))
    # With synthetic: False present in production manifest -> profile() must reject
    prod_syn_false = deepcopy(prod_bundle)
    prod_syn_false['libs']['daylight']['FN'] = 'a' * 64
    prod_syn_false['libs']['clear_dusk']['FN'] = 'b' * 64
    prod_syn_false['synthetic'] = False
    psha = col9['package232'](prod_syn_false, 'FN')
    out['7c_prod_rejects_synthetic_false_key'] = capture_exc(
        lambda: col9['profile'](prod_syn_false, psha, psha, '1' * 64))
    # Capacity boundary: exact required vs required - 1
    cap0 = col9['capacity'](OUT, 10 * 1024 ** 3, period=0)
    out['7c_capacity_period0_reserve'] = cap0['suggested_reserve_bytes']
    out['7c_capacity_exact_ok'] = capture_exc(lambda: col9['capacity'](OUT, cap0['suggested_reserve_bytes'], period=0))['status']
    out['7c_capacity_minus1_reject'] = capture_exc(lambda: col9['capacity'](OUT, cap0['suggested_reserve_bytes'] - 1, period=0))

    # 7D: Verify patchcheck.json hashes match actual v8 review reports
    pc = read_json(V9 / 'patchcheck.json')
    out['7d_patchcheck_review_hashes_match'] = {
        'neon_v8': sha_file(D / 'review/e1-v8-neon/report.md') == pc['review']['review/e1-v8-neon/report.md'],
        'e2_v8': sha_file(D / 'jobs/E2/e1-v8/report.md') == pc['review']['jobs/E2/e1-v8/report.md'],
    }
    return out


results['7_uniforms_and_exit_boundaries'] = test_uniforms_and_exit_boundaries()

# Clean up heavy temporary work directories (keep JSON results + script)
shutil.rmtree(WORK)

out_path = OUT / 'verify_v9_results.json'
write_json(out_path, results)
print(json.dumps({k: ('OK' if k in results else 'MISS') for k in results}, indent=2))
print('Wrote', out_path)
