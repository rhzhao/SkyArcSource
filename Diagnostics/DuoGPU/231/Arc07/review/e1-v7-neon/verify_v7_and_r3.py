#!/usr/bin/env python3
"""Offline CPU independent verification for:
1) Astra E1 v7 (D/jobs/E1/v7, D/tools/proof232v7.py, D/work/f232v7 4 files)
2) Opus E2/r3 and C2/r3 diffs and outputs
Writes ONLY inside D/review/e1-v7-neon/. Read-only on all inputs.
"""
import csv
import difflib
import hashlib
import importlib.util
import json
import os
import runpy
import shutil
import statistics as st
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07')
O = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406')
B = O / 'work/f230'
V = D / 'work/f232v7'
E1 = D / 'jobs/E1/v7'
E2_OLD = D / 'jobs/E2/phone'
E2_NEW = D / 'jobs/E2/r3'
C2_BASE = D / 'jobs/C2'
C2_OLD = C2_BASE / 'r2'
C2_NEW = C2_BASE / 'r3'
OUT = D / 'review/e1-v7-neon'
TMP = OUT / 'tmp'
TMP.mkdir(parents=True, exist_ok=True)


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    return sha256_bytes(p.read_bytes())


def load_mod(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def verify_e1_v7():
    res = {}
    # 1. Verify handoff.sha256 and assembly.json vs work/f232v7
    h_sha = sha256_file(E1 / 'handoff.sha256')
    res['handoff_sha256'] = h_sha
    assert h_sha == '0ff7db081170d2c5fc169447995eb0c20ea05a5cfb5d300c1957b99ff2ae8065'

    assembly = json.loads((E1 / 'samples/v7/assembly.json').read_text())
    f232v7_check = {}
    for rel, pair in assembly.items():
        src_sha = sha256_file(B / rel)
        v7_sha = sha256_file(V / rel)
        samp_sha = sha256_file(E1 / 'samples/v7' / Path(rel).name)
        assert src_sha == pair['input']
        assert v7_sha == pair['output'] == samp_sha
        f232v7_check[rel] = dict(input_ok=True, output_ok=True, sha256=v7_sha)
    res['f232v7_4files'] = f232v7_check

    # 2. Verify release232.py (read-only)
    cp = subprocess.run(
        [sys.executable, '-B', str(E1 / 'release232.py')],
        cwd=str(E1),
        capture_output=True,
        text=True,
        env={**os.environ, 'TMPDIR': str(TMP)},
    )
    res['release232_rc'] = cp.returncode
    res['release232_stdout'] = cp.stdout.strip()
    assert cp.returncode == 0, cp.stderr

    # 3. Counterexample tests against v7 collect232 / compare232 / duo-nora.py
    collect = runpy.run_path(str(E1 / 'collect232.py'))
    compare = runpy.run_path(str(E1 / 'compare232.py'))
    val_path = V / 'platform/Apple/duo-nora.py'
    val_sha = sha256_file(val_path)
    bundle = json.loads((E1 / 'samples/v7/SYNTHETIC-ONLY-BUNDLE.json').read_text())
    pin = '0' * 64
    opts = dict(
        bundle=bundle,
        validator=val_path,
        validator_sha256=val_sha,
        expected_pin=pin,
        candidate='FN',
    )

    def reseal_run(folder: Path, *, update_manifest_log=True, update_record=True):
        """Recompute files_crc32, files_sha256, nora219.json, Duo232 manifest, record.json."""
        data = folder / 'data'
        app = json.loads((data / 'nora219.json').read_text())
        for name in list(app['files_crc32'].keys()):
            b = (data / name).read_bytes()
            app['files_crc32'][name] = f'{zlib.crc32(b):08x}'
            if 'files_sha256' in app:
                app['files_sha256'][name] = sha256_bytes(b)
        app_bytes = (json.dumps(app, indent=2) + '\n').encode()
        (data / 'nora219.json').write_bytes(app_bytes)
        if update_manifest_log and 'files_sha256' in app:
            lines = (folder / 'launch.log').read_text().splitlines()
            new_line = f"Duo232 manifest run={app['run']} sha256={sha256_bytes(app_bytes)}"
            lines = [new_line if l.startswith('Duo232 manifest ') else l for l in lines]
            (folder / 'launch.log').write_text('\n'.join(lines) + '\n')
        if update_record and (folder / 'record.json').exists():
            (folder / 'record.json').unlink()
            rec = collect['check'](folder, **opts)
            rec['hashes'] = collect['hashes'](folder)
            (folder / 'record.json').write_text(json.dumps(rec, indent=2) + '\n')

    ce_results = {}
    with tempfile.TemporaryDirectory(dir=TMP) as td:
        td = Path(td)

        # Baseline positive check on TEST-DUSK + TEST-DUSK-FN and TEST-DAY triplet
        dusk_f = td / 'TEST-DUSK'
        dusk_fn = td / 'TEST-DUSK-FN'
        shutil.copytree(E1 / 'samples/v7/TEST-DUSK', dusk_f)
        shutil.copytree(E1 / 'samples/v7/TEST-DUSK-FN', dusk_fn)
        r_base = compare['compare']([dusk_f, dusk_fn], **opts)
        ce_results['baseline_dusk_pair'] = dict(
            comparison=r_base['comparison'],
            identity_verified=r_base['identity_verified'],
            grant_timing=r_base['grant_timing'],
            assessment=r_base['assessment'],
        )

        # Re-test key v6 Neon FA-1..FA-8 against v7 (must all reject now!)
        def expect_reject(name, fn):
            try:
                fn()
                ce_results[name] = dict(rejected=False, error=None)
            except Exception as exc:
                ce_results[name] = dict(rejected=True, exc_type=type(exc).__name__, error=str(exc))

        # FA-1: empty draws_mirror
        def t_fa1():
            d = td / 'fa1'
            shutil.copytree(E1 / 'samples/v7/TEST-DUSK', d)
            p = d / 'data/capture232.jsonl'
            rows = [json.loads(l) for l in p.read_text().splitlines()]
            for r in rows:
                r['binding']['draws_mirror'] = []
            p.write_text('\n'.join(json.dumps(r) for r in rows) + '\n')
            reseal_run(d, update_record=False)
            (d / 'record.json').unlink(missing_ok=True)
            collect['check'](d, **opts)
        expect_reject('v6_FA1_empty_mirror_draws', t_fa1)

        # FA-2: drop page 0 from draws_main
        def t_fa2():
            d = td / 'fa2'
            shutil.copytree(E1 / 'samples/v7/TEST-DUSK', d)
            p = d / 'data/capture232.jsonl'
            rows = [json.loads(l) for l in p.read_text().splitlines()]
            for r in rows:
                r['binding']['draws_main'] = [x for x in r['binding']['draws_main'] if x[0] != 0]
            p.write_text('\n'.join(json.dumps(r) for r in rows) + '\n')
            reseal_run(d, update_record=False)
            (d / 'record.json').unlink(missing_ok=True)
            collect['check'](d, **opts)
        expect_reject('v6_FA2_drop_main_page0', t_fa2)

        # FA-3: zero body matrix + underground sun
        def t_fa3():
            d = td / 'fa3'
            shutil.copytree(E1 / 'samples/v7/TEST-DUSK', d)
            p = d / 'data/capture232.jsonl'
            rows = [json.loads(l) for l in p.read_text().splitlines()]
            for r in rows:
                for view in ('main', 'mirror'):
                    r['binding'][view]['globals'][32:48] = [0] * 16
            p.write_text('\n'.join(json.dumps(r) for r in rows) + '\n')
            reseal_run(d, update_record=False)
            (d / 'record.json').unlink(missing_ok=True)
            collect['check'](d, **opts)
        expect_reject('v6_FA3_zero_body_matrix', t_fa3)

        # FA-4: empty vehicles & fine
        def t_fa4():
            d = td / 'fa4'
            shutil.copytree(E1 / 'samples/v7/TEST-DUSK', d)
            p = d / 'data/capture232.jsonl'
            rows = [json.loads(l) for l in p.read_text().splitlines()]
            for r in rows:
                r['binding']['vehicles'] = []
            p.write_text('\n'.join(json.dumps(r) for r in rows) + '\n')
            reseal_run(d, update_record=False)
            (d / 'record.json').unlink(missing_ok=True)
            collect['check'](d, **opts)
        expect_reject('v6_FA4_empty_vehicles', t_fa4)

        # FA-5: present_s=0 & displayed=0 on captured frames
        def t_fa5():
            d = td / 'fa5'
            shutil.copytree(E1 / 'samples/v7/TEST-DUSK', d)
            for fname, col, val in (('flight.csv', 'present_s', '0.00000000'), ('nora.csv', 'displayed', '0')):
                fp = d / 'data' / fname
                with fp.open() as f:
                    rdr = csv.DictReader(f)
                    fields = rdr.fieldnames
                    rlist = list(rdr)
                for row in rlist:
                    if int(row.get('serial', 0) or 0) in (211, 325, 490, 565, 610) or fname == 'flight.csv':
                        if fname == 'flight.csv':
                            pass
                # modify serial 211 (index 210)
                rlist[210][col] = val
                with fp.open('w', newline='') as f:
                    w = csv.DictWriter(f, fields, lineterminator='\n')
                    w.writeheader()
                    w.writerows(rlist)
            reseal_run(d, update_record=False)
            (d / 'record.json').unlink(missing_ok=True)
            collect['check'](d, **opts)
        expect_reject('v6_FA5_undisplayed_captured', t_fa5)

        # FA-6: reversed ended timestamps
        def t_fa6():
            d1 = td / 'fa6_1'
            d2 = td / 'fa6_2'
            shutil.copytree(E1 / 'samples/v7/TEST-DUSK', d1)
            shutil.copytree(E1 / 'samples/v7/TEST-DUSK-FN', d2)
            compare['compare']([d2, d1], **opts)
        expect_reject('v6_FA6_reversed_order', t_fa6)

        # FA-8: hardware loaded=False
        def t_fa8():
            d = td / 'fa8'
            shutil.copytree(E1 / 'samples/v7/TEST-DUSK', d)
            app = json.loads((d / 'data/nora219.json').read_text())
            app['lab']['libs']['hardware'] = dict(id=1, loaded=False, origin='-', sha256='', note='', error='')
            (d / 'data/nora219.json').write_text(json.dumps(app, indent=2) + '\n')
            reseal_run(d, update_record=False)
            (d / 'record.json').unlink(missing_ok=True)
            collect['check'](d, **opts)
        expect_reject('v6_FA8_hardware_unloaded', t_fa8)

        # === NEW v7 RESIDUAL COUNTEREXAMPLES ===

        # NEW V7-CE1: Extra/forged keys injected into record.json accepted by extra() and compare()
        d_ce1_f = td / 'ce1_f'
        d_ce1_fn = td / 'ce1_fn'
        shutil.copytree(E1 / 'samples/v7/TEST-DUSK', d_ce1_f)
        shutil.copytree(E1 / 'samples/v7/TEST-DUSK-FN', d_ce1_fn)
        rec_f = json.loads((d_ce1_f / 'record.json').read_text())
        rec_f['forged_approval'] = True
        rec_f['timing_override'] = 'GRANTED'
        (d_ce1_f / 'record.json').write_text(json.dumps(rec_f, indent=2) + '\n')
        try:
            extra_out = collect['extra'](d_ce1_f, **opts)
            cmp_out = compare['compare']([d_ce1_f, d_ce1_fn], **opts)
            ce_results['V7_CE1_extra_forged_keys_in_record_json'] = dict(
                accepted=True,
                comparison=cmp_out['comparison'],
            )
        except Exception as exc:
            ce_results['V7_CE1_extra_forged_keys_in_record_json'] = dict(accepted=False, error=str(exc))

        # NEW V7-CE2: Corrupt unchecked Uniforms words (parallel_field[184:188], power[104:108], aero[164:168])
        # identically in main & mirror -> check() accepts single run!
        d_ce2 = td / 'ce2_uniforms'
        shutil.copytree(E1 / 'samples/v7/TEST-DUSK', d_ce2)
        p = d_ce2 / 'data/capture232.jsonl'
        rows = [json.loads(l) for l in p.read_text().splitlines()]
        for r in rows:
            for view in ('main', 'mirror'):
                # 0x42c60000 = 99.0f
                for idx in list(range(104, 108)) + list(range(164, 168)) + list(range(184, 188)):
                    r['binding'][view]['globals'][idx] = 0x42C60000
        p.write_text('\n'.join(json.dumps(r) for r in rows) + '\n')
        (d_ce2 / 'record.json').unlink(missing_ok=True)
        reseal_run(d_ce2, update_manifest_log=True, update_record=False)
        try:
            out2 = collect['check'](d_ce2, **opts)
            ce_results['V7_CE2_corrupted_unchecked_uniforms_single_run'] = dict(
                accepted=True,
                rows=out2['rows'],
                assessment=out2['assessment'],
            )
        except Exception as exc:
            ce_results['V7_CE2_corrupted_unchecked_uniforms_single_run'] = dict(accepted=False, error=str(exc))

        # NEW V7-CE3: Intervening failed launch in debits 10s before run2 (no ended timestamp in ledger entry)
        d_ce3_1 = td / 'ce3_1'
        d_ce3_2 = td / 'ce3_2'
        shutil.copytree(E1 / 'samples/v7/TEST-DUSK', d_ce3_1)
        shutil.copytree(E1 / 'samples/v7/TEST-DUSK-FN', d_ce3_2)
        s1 = json.loads((d_ce3_1 / 'spec.json').read_text())
        s2 = json.loads((d_ce3_2 / 'spec.json').read_text())
        e1 = json.loads((d_ce3_1 / 'ended.json').read_text())
        from datetime import datetime, timedelta
        t1 = datetime.fromisoformat(s1['at'])
        te1 = datetime.fromisoformat(e1['at'])
        t2 = datetime.fromisoformat(s2['at'])
        # Place a failed/aborted intervening launch 181s after run1 end, and only 10s before run2 launch
        t_mid = t2 - timedelta(seconds=10)
        assert (t_mid - te1).total_seconds() >= 180
        debits = [
            dict(name=d_ce3_1.name, spec=sha256_file(d_ce3_1 / 'spec.json'), at=t1.isoformat()),
            dict(name='FAILED-MID-RUN', spec='f' * 64, at=t_mid.isoformat()),
            dict(name=d_ce3_2.name, spec=sha256_file(d_ce3_2 / 'spec.json'), at=t2.isoformat()),
        ]
        # Reseal record.json with debits included
        for dd in (d_ce3_1, d_ce3_2):
            (dd / 'record.json').unlink()
            rec = collect['check'](dd, debits=debits, **opts)
            rec['hashes'] = collect['hashes'](dd)
            (dd / 'record.json').write_text(json.dumps(rec, indent=2) + '\n')
        try:
            out3 = compare['compare']([d_ce3_1, d_ce3_2], debits=debits, **opts)
            ce_results['V7_CE3_intervening_failed_debit_10s_before_run2'] = dict(
                accepted=True,
                ordinals=[c['controller']['debit']['ordinal'] for c in out3['chronology']],
                cooldown_us=out3['separation']['gaps'][0]['cooldown_us'],
            )
        except Exception as exc:
            ce_results['V7_CE3_intervening_failed_debit_10s_before_run2'] = dict(accepted=False, error=str(exc))

        # NEW V7-CE4: Timing run (nora) has no Duo232 manifest line in launch.log
        # Check TEST-TIMING passes and verify launch.log has no Duo232 manifest binding nora219.json
        d_ce4 = td / 'ce4_timing'
        shutil.copytree(E1 / 'samples/v7/TEST-TIMING-OFF', d_ce4)
        app4 = json.loads((d_ce4 / 'data/nora219.json').read_text())
        app4['startup_ms'] = 999999.0  # tamper metadata field not checked by launch.log
        (d_ce4 / 'data/nora219.json').write_text(json.dumps(app4, indent=2) + '\n')
        (d_ce4 / 'record.json').unlink()
        try:
            out4 = collect['check'](d_ce4, **opts)
            ce_results['V7_CE4_timing_nora219_not_bound_to_launch_log'] = dict(
                accepted=True,
                mode=out4['mode'],
                has_duo232_manifest=any(l.startswith('Duo232') for l in (d_ce4 / 'launch.log').read_text().splitlines()),
            )
        except Exception as exc:
            ce_results['V7_CE4_timing_nora219_not_bound_to_launch_log'] = dict(accepted=False, error=str(exc))

        # NEW V7-CE5: In timing mode (nora), lead frame skips=99 is accepted (formal skips=0)
        d_ce5 = td / 'ce5_lead_skips'
        shutil.copytree(E1 / 'samples/v7/TEST-DUSK', d_ce5)
        fp = d_ce5 / 'data/flight.csv'
        with fp.open() as f:
            rdr = csv.DictReader(f)
            fields = rdr.fieldnames
            rlist = list(rdr)
        rlist[0]['skips'] = '99'  # serial 1, t=-2.00000 (lead frame)
        with fp.open('w', newline='') as f:
            w = csv.DictWriter(f, fields, lineterminator='\n')
            w.writeheader()
            w.writerows(rlist)
        (d_ce5 / 'record.json').unlink()
        reseal_run(d_ce5, update_manifest_log=True, update_record=False)
        try:
            out5 = collect['check'](d_ce5, **opts)
            ce_results['V7_CE5_lead_skips_99_accepted_disclosed'] = dict(
                accepted=True,
                skipped_drawables=out5['skipped_drawables'],
                lead_skips=out5['chronology']['drawables']['lead']['skips'],
                formal_skips=out5['chronology']['drawables']['formal']['skips'],
            )
        except Exception as exc:
            ce_results['V7_CE5_lead_skips_99_accepted_disclosed'] = dict(accepted=False, error=str(exc))

    res['counterexamples'] = ce_results
    return res


def verify_opus_r3():
    res = {}

    # === 1. E2/r3 ===
    # Check phone.diff accurately reproduces E2/r3/phone.py from E2/phone/phone.py
    e2_old_lines = (E2_OLD / 'phone.py').read_text().splitlines(keepends=True)
    e2_new_lines = (E2_NEW / 'phone.py').read_text().splitlines(keepends=True)
    gen_diff = list(difflib.unified_diff(e2_old_lines, e2_new_lines, fromfile='../phone/phone.py', tofile='phone.py'))
    # Strip header timestamps to compare hunks
    def strip_ts(lines):
        out = []
        for l in lines:
            if l.startswith('--- ') or l.startswith('+++ '):
                out.append(l.split('\t')[0].rstrip() + '\n')
            else:
                out.append(l)
        return ''.join(out)
    e2_diff_match = strip_ts(gen_diff) == strip_ts((E2_NEW / 'phone.diff').read_text().splitlines(keepends=True))

    # Independent verification of E2/r3 gpu.csv busy_total_ms & entry_overlap_ms & second-frame overlap check
    def ns(s, scale=9):
        neg = s.startswith('-')
        a, _, b = s.lstrip('-').partition('.')
        v = int(a) * 10**scale + int(b.ljust(scale, '0'))
        return -v if neg else v

    WIN = dict(town=(737000, 960000), sub0=(737000, 860000), dome=(860000, 960000),
               east=(1630000, 1730000), low=(1850000, 1950000), away=(1960000, 2060000))
    NAMES = '01-f 02-f 03-facade-color 04-half-blocks 05-wall-constant 06-facade-no-rt 07-no-planar 08-color-half 09-f'.split()

    def union_ns(spans):
        tot = 0
        hi = None
        lo = None
        for a, b in sorted(spans):
            if hi is None or a > hi:
                if hi is not None:
                    tot += hi - lo
                lo, hi = a, b
            else:
                hi = max(hi, b)
        return tot + (hi - lo if hi is not None else 0)

    e2_gpu = {(r['run'], r['window']): r for r in csv.DictReader((E2_NEW / 'gpu.csv').open())}
    e2_max_err = 0.0
    second_frame_pre_overlap = []
    for name in NAMES:
        rows = []
        with (D / 'runs' / name / 'data/flight.csv').open() as f:
            for r in csv.DictReader(f):
                rows.append((ns(r['t'], 5), ns(r['gpu_start_s']), ns(r['gpu_end_s'])))
        for wname, (lo, hi) in WIN.items():
            pre = [(a, b) for t, a, b in rows if t < lo]
            inw = [(a, b) for t, a, b in rows if lo <= t < hi]
            net_tot = union_ns(pre + inw) - union_ns(pre)
            rec = e2_gpu[(name, wname)]
            err_tot = abs(net_tot / 1e6 - float(rec['busy_total_ms']))
            err_avg = abs((net_tot / len(inw)) / 1e6 - float(rec['busy']))
            e2_max_err = max(e2_max_err, err_tot, err_avg)
            # Check if 2nd or later frame in window overlaps pre-window max end
            pre_max = max((b for _, b in pre), default=0)
            for idx_w, (a, b) in enumerate(inw):
                if idx_w >= 1 and a < pre_max:
                    second_frame_pre_overlap.append(dict(run=name, window=wname, idx=idx_w, overlap_ms=(min(pre_max, b) - a) / 1e6))

    # Check unchanged files vs E2/phone
    e2_unchanged = {
        fn: (E2_OLD / fn).read_bytes() == (E2_NEW / fn).read_bytes()
        for fn in ('runs.csv', 'display.csv', 'bins.csv')
    }
    e2_phone_json = json.loads((E2_NEW / 'phone.json').read_text())

    # Check E2/r3/noise_busy.csv independently on F406 runs
    noise_j = json.loads((E2_NEW.parent / 'noise.json').read_text())
    f406_busy = {}
    for tk in noise_j['takes']:
        rows = []
        with (O / 'runs' / tk['run'] / 'data/flight.csv').open() as f:
            for r in csv.DictReader(f):
                rows.append((ns(r['t'], 5), ns(r['gpu_start_s']), ns(r['gpu_end_s'])))
        pre = [(a, b) for t, a, b in rows if t < 737000]
        inw = [(a, b) for t, a, b in rows if 737000 <= t < 960000]
        f406_busy[tk['run']] = (union_ns(pre + inw) - union_ns(pre)) / len(inw) / 1e6
    noise_rows = list(csv.DictReader((E2_NEW / 'noise_busy.csv').open()))
    noise_mismatch = sum(
        abs(round(f406_busy[r['a']] - f406_busy[r['b']], 3) - float(r['new'])) > 1e-9
        for r in noise_rows
    )

    res['E2_r3'] = dict(
        phone_diff_exact=e2_diff_match,
        ignored_folders=e2_phone_json['ignored_folders'],
        unchanged_csvs=e2_unchanged,
        net_busy_max_err_ms=e2_max_err,
        second_frame_pre_overlap_cases=second_frame_pre_overlap,
        noise_busy_rows=len(noise_rows),
        noise_busy_mismatch=noise_mismatch,
    )

    # === 2. C2/r3 ===
    c2_audit_diff_match = strip_ts(
        list(difflib.unified_diff(
            (C2_OLD / 'audit.py').read_text().splitlines(keepends=True),
            (C2_NEW / 'audit.py').read_text().splitlines(keepends=True),
            fromfile=str(C2_OLD / 'audit.py'), tofile='audit.py'
        ))
    ) == strip_ts((C2_NEW / 'audit.diff').read_text().splitlines(keepends=True))
    c2_upload_diff_match = strip_ts(
        list(difflib.unified_diff(
            (C2_BASE / 'upload.py').read_text().splitlines(keepends=True),
            (C2_NEW / 'upload.py').read_text().splitlines(keepends=True),
            fromfile=str(C2_BASE / 'upload.py'), tofile='upload.py'
        ))
    ) == strip_ts((C2_NEW / 'upload.diff').read_text().splitlines(keepends=True))

    # Independently recompute all 36 windows in C2/r3/windows.csv
    c2_win = list(csv.DictReader((C2_NEW / 'windows.csv').open()))
    c2_cond = list(csv.DictReader((C2_NEW / 'conditions.csv').open()))
    c2_win_mismatches = []
    C2_WINS = dict(town=(737 * 10**6, 960 * 10**6), sub=(737 * 10**6, 860 * 10**6),
                   dome=(860 * 10**6, 960 * 10**6), east=(1630 * 10**6, 1730 * 10**6))
    u_mod = load_mod('c2_r3_upload', C2_NEW / 'upload.py')
    for name in NAMES:
        f_rows = list(csv.DictReader((D / 'runs' / name / 'data/flight.csv').open()))
        n_rows = list(csv.DictReader((D / 'runs' / name / 'data/nora.csv').open()))
        parsed = [dict(t=u_mod.tick(a['t']), up=int(b['uploads']), s=int(a['streaming']), enc=float(a['encode_ms']))
                  for a, b in zip(f_rows, n_rows)]
        for wname, (lo, hi) in C2_WINS.items():
            q = [r for r in parsed if lo <= r['t'] < hi]
            idx0 = parsed.index(q[0])
            enc = [r['enc'] for r in q if not r['up']]
            want_med = round(st.median(enc), 4)
            want_cnt = len(enc)
            starts = []
            for j in range(idx0, idx0 + len(q)):
                if parsed[j]['s'] and not parsed[j - 1]['s']:
                    starts.append(f"{parsed[j]['t'] / u_mod.HZ:.3f}")
            want_carried = bool(parsed[idx0]['s'] and parsed[idx0 - 1]['s'])
            rec = next(r for r in c2_win if r['take'] == name and r['window'] == wname)
            if (float(rec['encode_other_median_ms']) != want_med or
                int(rec['encode_other_rows']) != want_cnt or
                rec['pending_starts'] != ' '.join(starts) or
                rec['pending_carried_in'] != str(want_carried)):
                c2_win_mismatches.append((name, wname))

    # Test upload.py edge cases: bool end_thermal=True, negative end_thermal=-1, end_thermal=2, etc.
    sys.path.insert(0, str(C2_NEW))
    c2_lib = load_mod('c2_selftest_lib', C2_NEW / 'selftest_lib.py')
    c2_edge = {}
    with tempfile.TemporaryDirectory(dir=TMP) as td:
        td = Path(td)
        base = c2_lib.make(td, 'base')
        (base.parent / 'before.json').write_text('{"connection":"wired"}')
        for label, meta_override in [
            ('bool_end_thermal_True', dict(end_thermal=True)),
            ('neg_end_thermal_m1', dict(end_thermal=-1)),
            ('end_thermal_2', dict(end_thermal=2)),
            ('end_thermal_0', dict(end_thermal=0)),
            ('end_battery_1', dict(end_battery_state=1)),
            ('end_low_power_1', dict(end_low_power=1)),
            ('end_thermal_missing', dict(end_thermal=None)),
        ]:
            d = c2_lib.make(td, label, meta=meta_override)
            (d.parent / 'before.json').write_text('{"connection":"wired"}')
            a = u_mod.analyse(d)
            p = u_mod.pair(u_mod.analyse(base), a)['windows']['sub']
            c2_edge[label] = dict(warnings=a['warnings'], comparable=p['comparable'], blocks=p['blocks'])

    # Test audit.pending() empty-window edge case
    import ast
    r3_src = (C2_NEW / 'audit.py').read_text()
    fn_node = next(n for n in ast.parse(r3_src).body if isinstance(n, ast.FunctionDef) and n.name == 'pending')
    ns_p = {}
    exec(compile(ast.Module([fn_node], []), 'audit.pending', 'exec'), ns_p)
    pending_fn = ns_p['pending']
    # Empty window [15, 18) between row t=10 (s=1) and row t=20 (s=1):
    empty_win_out = pending_fn([dict(t=10, s=1), dict(t=20, s=1)], 15, 18)

    # Check unchanged files vs C2/r2
    c2_unchanged = {
        fn: (C2_OLD / fn).read_bytes() == (C2_NEW / fn).read_bytes()
        for fn in ('pairs.csv', 'phase.csv', 'rule.json')
    }

    res['C2_r3'] = dict(
        audit_diff_exact=c2_audit_diff_match,
        upload_diff_exact=c2_upload_diff_match,
        unchanged_files=c2_unchanged,
        windows_checked=len(c2_win),
        windows_mismatches=c2_win_mismatches,
        conditions_rows=len(c2_cond),
        upload_edge_cases=c2_edge,
        pending_empty_window_edge=dict(input='rows=[(10,1),(20,1)], window=[15,18)', output=list(empty_win_out)),
    )
    return res


def main():
    out = dict(
        E1_v7=verify_e1_v7(),
        Opus_r3=verify_opus_r3(),
    )
    (OUT / 'verify_results.json').write_text(json.dumps(out, indent=2) + '\n')
    print(json.dumps(out, indent=2))


if __name__ == '__main__':
    main()
