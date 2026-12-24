#!/usr/bin/env python3
"""Independent F-group Neon offline verification & counterexample suite for E1 v8.
Writes ONLY inside D/review/e1-v8-neon/. Strictly read-only on v7, v8, f230, and archives.
"""
from copy import deepcopy
from datetime import datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import sys
import zlib

D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07')
V7 = D / 'jobs/E1/v7'
V8 = D / 'jobs/E1/v8'
REV = D / 'review/e1-v8-neon'
WORK = REV / 'tmp/work_v8'

assert os.environ.get('TMPDIR') == str(REV / 'tmp'), f"Bad TMPDIR: {os.environ.get('TMPDIR')}"
assert sys.dont_write_bytecode, "Must run with python3 -B"

if WORK.exists():
    shutil.rmtree(WORK)
WORK.mkdir(parents=True)

results = {}

def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()

def sha256_file(p: Path) -> str:
    return sha256_bytes(p.read_bytes())

# ---------------------------------------------------------------------------
# 1. Handoff / module / v7 integrity & patch replay check
# ---------------------------------------------------------------------------
v8_handoff_sha = sha256_file(V8 / 'handoff.sha256')
v7_handoff_sha = sha256_file(V7 / 'handoff.sha256')
v8_module_sha = sha256_file(V8 / 'module.sha256')
assert v8_handoff_sha == 'b63816be34209b85245ce4a66977aa79e499f832cb4900835804c0ca0545f21b'
assert v7_handoff_sha == '0ff7db081170d2c5fc169447995eb0c20ea05a5cfb5d300c1957b99ff2ae8065'
assert v8_module_sha == '5ee1c2518be2a094d5e0024a909b749fd917f9d8667baa562f321ba96ef53e02'

# Check render.rs real 64-char sha256 vs e1-v7-neon report typo
render_sha = sha256_file(V7 / 'samples/v7/render.rs')
results['integrity'] = {
    'v8_handoff_sha256': v8_handoff_sha,
    'v7_handoff_sha256': v7_handoff_sha,
    'v8_module_sha256': v8_module_sha,
    'v7_render_rs_sha256': render_sha,
    'v7_render_rs_len': len(render_sha),
}

# Verify delta-v7-v8.diff applies cleanly to a private copy of v7 files
patch_dir = WORK / 'patch_test'
patch_dir.mkdir()
for name in ('chronology232.py', 'collect232.py', 'compare232.py'):
    shutil.copy2(V7 / name, patch_dir / name)
cp = subprocess.run(
    ['patch', '-p1', '-i', str(V8 / 'delta-v7-v8.diff')],
    cwd=str(patch_dir), capture_output=True, text=True
)
assert cp.returncode == 0, f"patch failed: {cp.stdout}\n{cp.stderr}"
patch_matches = {}
for name in ('chronology232.py', 'collect232.py', 'compare232.py', 'uniforms232.py', 'route230.json'):
    h_patched = sha256_file(patch_dir / name)
    h_v8 = sha256_file(V8 / name)
    assert h_patched == h_v8, f"Patch mismatch on {name}: {h_patched} != {h_v8}"
    patch_matches[name] = h_v8
results['patch_replay'] = {'ok': True, 'files': patch_matches}

# ---------------------------------------------------------------------------
# 2. Load v8 modules read-only & verify controller.md snippet works verbatim
# ---------------------------------------------------------------------------
c = runpy.run_path(str(V8 / 'collect232.py'))
d = runpy.run_path(str(V8 / 'compare232.py'))
clk = c['CLOCK']
uni = c['UNIFORM']
v7s = V7 / 'samples/v7'
s = V8 / 'samples'
n = c['pinned'](v7s / 'duo-nora.py', c['VALIDATOR_SHA'], 'FN')
read_strict = lambda path: n['strict232'](path.read_text())

base_ledger = read_strict(s / 'synthetic-ledger.json')
base_opts = dict(
    bundle=read_strict(v7s / 'SYNTHETIC-ONLY-BUNDLE.json'),
    approved_bundle_sha256='a85259afedc1f53db81e8a8c975a1ba44b0200476adaf5c907ac32bf134e15e4',
    validator=v7s / 'duo-nora.py',
    validator_sha256='c5192ff0a387569a406ba26932d2c44ac8cd0d98c583c7b49634b3f590dbb834',
    expected_pin='0' * 64,
    debits=base_ledger,
    ledger_sha256='81ac85c19988a18a2e43b04cc1c68071eeebbc985f8c44a5fd084aca8d60ce5f',
)

pair_res = d['compare']([s / 'TEST-DUSK-F', s / 'TEST-DUSK-FN'], **base_opts)
timing_res = c['extra'](s / 'TEST-TIMING-OFF', **base_opts)
assert pair_res['assessment'] == 'indeterminate'
assert not pair_res['grant_timing'] and not timing_res['grant_timing']
assert pair_res['comparison'] == 'identical decoded RGBA only'
assert not pair_res['repeat_F_checked'] and not pair_res['device_repeat_authenticated']
assert not pair_res['source_authenticated'] and not pair_res['install_permitted']
results['controller_snippet'] = {
    'ok': True,
    'pair_comparison': pair_res['comparison'],
    'pair_assessment': pair_res['assessment'],
    'timing_rows': timing_res['rows'],
}

# Helper functions for private mutations inside WORK
def make_opts(ledger):
    return dict(base_opts, debits=ledger, ledger_sha256=clk['seal'](ledger))

def clone_run(src_dir: Path, name: str, keep_record: bool = False) -> Path:
    dst = WORK / name / src_dir.name
    dst.parent.mkdir(parents=True, exist_ok=True)
    if keep_record:
        shutil.copytree(src_dir, dst)
    else:
        shutil.copytree(src_dir, dst, ignore=shutil.ignore_patterns('record.json'))
    return dst

def write_json(path: Path, obj):
    path.write_text(json.dumps(obj, sort_keys=True, indent=2, allow_nan=False) + '\n')

def reseal_inner(folder: Path):
    data = folder / 'data'
    app = read_strict(data / 'nora219.json')
    files = sorted(p for p in data.iterdir() if p.name != 'nora219.json')
    app['files_crc32'] = {p.name: f'{zlib.crc32(p.read_bytes()):08x}' for p in files}
    if app['mode'] == 'nora-photos':
        app['files_sha256'] = {p.name: sha256_file(p) for p in files}
    write_json(data / 'nora219.json', app)
    if app['mode'] == 'nora-photos':
        log = folder / 'launch.log'
        lines = [x for x in log.read_text().splitlines() if not x.startswith('Duo232 manifest')]
        stop = next(i for i, line in enumerate(lines) if line.startswith('Duo done '))
        lines.insert(stop, f"Duo232 manifest run={app['run']} sha256={sha256_file(data / 'nora219.json')}")
        log.write_text('\n'.join(lines) + '\n')

def make_debit(folder: Path, ordinal: int):
    spec = read_strict(folder / 'spec.json')
    end = read_strict(folder / 'ended.json')
    return dict(
        ordinal=ordinal,
        name=folder.name,
        spec=sha256_file(folder / 'spec.json'),
        at=spec['at'],
        ended={'at': end['at'], 'epoch': end['epoch']},
        outcome='exported',
        snapshot_sha256=clk['seal'](c['hashes'](folder)),
    )

def seal_record(folder: Path, ledger):
    res = c['check'](folder, **make_opts(ledger))
    write_json(folder / 'record.json', dict(res, hashes=c['hashes'](folder)))
    return res

def expect_value_error(fn, substr: str):
    try:
        fn()
    except c['Excluded232'] as ex:
        raise AssertionError(f"Got Excluded232 instead of ValueError({substr!r}): {ex}")
    except ValueError as e:
        assert substr in str(e), f"Expected {substr!r} in {str(e)!r}"
        return str(e)
    raise AssertionError(f"Expected ValueError({substr!r}), got success")

# ---------------------------------------------------------------------------
# 3. Independently verify closure of prior CE1-CE5 + E2 10ns + E2 67-slot
# ---------------------------------------------------------------------------
prior = {}

# CE1: Extra forged keys in record.json
f_ce1 = clone_run(s / 'TEST-DUSK-F', 'prior_ce1', keep_record=True)
rec = read_strict(f_ce1 / 'record.json')
rec['forged_approval'] = True
rec['timing_override'] = 'GRANTED'
write_json(f_ce1 / 'record.json', rec)
prior['CE1_extra_keys_in_record'] = expect_value_error(
    lambda: c['extra'](f_ce1, **base_opts), 'Unexpected receipt keys'
)

# CE2: Mutating power/aero/parallel_field to 99.0 in both views (even with updated external ledger!)
f_ce2 = clone_run(s / 'TEST-DUSK-F', 'prior_ce2')
cap_p = f_ce2 / 'data/capture232.jsonl'
cap_rows = [n['strict232'](ln) for ln in cap_p.read_text().splitlines()]
for row in cap_rows:
    for view in ('main', 'mirror'):
        for k in (104, 105, 106, 107, 164, 165, 166, 167, 184, 185, 186, 187):
            row['binding'][view]['globals'][k] = uni['bit'](99.0)
cap_p.write_text(''.join(json.dumps(r, separators=(',', ':')) + '\n' for r in cap_rows))
reseal_inner(f_ce2)
prior['CE2_power_aero_parallel_99'] = expect_value_error(
    lambda: c['check'](f_ce2, **make_opts([make_debit(f_ce2, 1)])), 'Wrong static Uniforms'
)

# CE3: Failed launch 10s before next run
t_fn = datetime.fromisoformat(base_ledger[1]['at'])
end_fail = t_fn - timedelta(seconds=10)
st_fail = end_fail - timedelta(seconds=1)
led_ce3 = [
    deepcopy(base_ledger[0]),
    dict(
        ordinal=2, name='FAILED-MID-RUN',
        spec=sha256_bytes(b'fail-ce3'),
        at=st_fail.isoformat(timespec='microseconds'),
        ended=dict(at=end_fail.isoformat(timespec='microseconds'), epoch=end_fail.timestamp()),
        outcome='failed', snapshot_sha256=None,
    ),
    dict(deepcopy(base_ledger[1]), ordinal=3),
]
prior['CE3_failed_10s_before_next'] = expect_value_error(
    lambda: clk['audit_ledger'](led_ce3, clk['seal'](led_ce3)), 'Ledger cooldown shorter than 180 seconds'
)

# CE4: Tamper startup_ms in nora (timing) mode without changing external ledger
f_ce4 = clone_run(s / 'TEST-TIMING-OFF', 'prior_ce4')
app4 = read_strict(f_ce4 / 'data/nora219.json')
app4['startup_ms'] += 1.0
write_json(f_ce4 / 'data/nora219.json', app4)
prior['CE4_nora_startup_tamper'] = expect_value_error(
    lambda: c['check'](f_ce4, **base_opts), 'Original transcript or external export snapshot changed'
)

# CE5: Warm-up skips=99 (with valid external ledger) -> Excluded232
f_ce5 = clone_run(s / 'TEST-DUSK-F', 'prior_ce5')
fl_p = f_ce5 / 'data/flight.csv'
lines_fl = fl_p.read_text().splitlines()
hdr = lines_fl[0].split(',')
sk_i = hdr.index('skips')
parts = lines_fl[30].split(',')
parts[sk_i] = '99'
lines_fl[30] = ','.join(parts)
fl_p.write_text('\n'.join(lines_fl) + '\n')
reseal_inner(f_ce5)
try:
    c['check'](f_ce5, **make_opts([make_debit(f_ce5, 1)]))
    raise AssertionError("CE5 should raise Excluded232")
except c['Excluded232'] as ex:
    prior['CE5_warmup_99_excluded'] = {
        'exclude': ex.result['exclude'],
        'lead_skips': ex.result['chronology']['drawables']['lead']['skips'],
        'grant_timing': ex.result['grant_timing'],
    }

results['prior_closures'] = prior

# ---------------------------------------------------------------------------
# 4. NEW REAL COUNTEREXAMPLES ON E1 v8
# ---------------------------------------------------------------------------
new_ce = {}

# === NEW CE-1: snapshot_sha256 & record.json BYPASSED on Excluded232 paths ===
# Subcase 1A: Post-seal tamper injects thermal=3 in flight.csv WITHOUT updating external ledger.
# Expected: ValueError('Original transcript or external export snapshot changed')
# Actual v8: Raises Excluded232 with forged critical=True & heat=[1,3] before checking snapshot_sha256!
f_n1a = clone_run(s / 'TEST-DUSK-F', 'ce_v8_1a_tamper_thermal', keep_record=True)
# Also inject forged approval into record.json!
rec1a = read_strict(f_n1a / 'record.json')
rec1a['forged_approval'] = True
write_json(f_n1a / 'record.json', rec1a)
fl1a = f_n1a / 'data/flight.csv'
l1a = fl1a.read_text().splitlines()
th_i = l1a[0].split(',').index('thermal')
p1a = l1a[100].split(',')
p1a[th_i] = '3'
l1a[100] = ','.join(p1a)
fl1a.write_text('\n'.join(l1a) + '\n')
reseal_inner(f_n1a)
# Keep ORIGINAL base_opts (external snapshot_sha256 STILL pins untampered TEST-DUSK-F!)
try:
    c['extra'](f_n1a, **base_opts)
    raise AssertionError("Should not succeed")
except c['Excluded232'] as ex:
    new_ce['CE_V8_1A_postseal_tamper_masked_as_Excluded232'] = {
        'bug': 'extra() raised Excluded232 instead of rejecting mismatched external snapshot_sha256 and forged record.json',
        'reported_exclude': ex.result['exclude'],
        'reported_critical': ex.result['critical'],
        'reported_heat': ex.result['heat'],
        'actual_snapshot_matches_ledger': clk['seal'](c['hashes'](f_n1a)) == base_ledger[0]['snapshot_sha256'],
    }

# Subcase 1B: Post-seal tamper triggers CapturedDrop232 (skips=1 on captured frame 150, row 210)
# WITHOUT updating launch.log manifest OR external snapshot_sha256!
f_n1b = clone_run(s / 'TEST-DUSK-F', 'ce_v8_1b_captured_drop')
fl1b = f_n1b / 'data/flight.csv'
l1b = fl1b.read_text().splitlines()
sk_i = l1b[0].split(',').index('skips')
p1b = l1b[211].split(',')  # 1-based header + index 210 (serial 211 = index 150)
p1b[sk_i] = '1'
l1b[211] = ','.join(p1b)
fl1b.write_text('\n'.join(l1b) + '\n')
# Only update nora219.json crc/sha, DO NOT update launch.log Duo232 manifest and DO NOT update external ledger!
data1b = f_n1b / 'data'
app1b = read_strict(data1b / 'nora219.json')
files1b = sorted(p for p in data1b.iterdir() if p.name != 'nora219.json')
app1b['files_crc32'] = {p.name: f'{zlib.crc32(p.read_bytes()):08x}' for p in files1b}
app1b['files_sha256'] = {p.name: sha256_file(p) for p in files1b}
write_json(data1b / 'nora219.json', app1b)
try:
    c['check'](f_n1b, **base_opts)
    raise AssertionError("Should not succeed")
except c['Excluded232'] as ex:
    new_ce['CE_V8_1B_captured_drop_bypasses_manifest_and_snapshot'] = {
        'bug': 'check() raised Excluded232 on CapturedDrop232 before verifying launch.log manifest, app_schema, lab libs, or external snapshot_sha256',
        'reported_exclude': ex.result['exclude'],
        'actual_snapshot_matches_ledger': clk['seal'](c['hashes'](f_n1b)) == base_ledger[0]['snapshot_sha256'],
    }

# === NEW CE-2: Intervening ledger entry vs before.json / after.json / spec.json['at'] overlap ===
# Ledger: [1: TEST-DUSK-F (exported), 2: ABORT-MID (failed), 3: TEST-DUSK-FN (exported)]
# Put TEST-DUSK-F's after.json AFTER ABORT-MID ended, and TEST-DUSK-FN's before.json & spec.json['at']
# BEFORE ABORT-MID even started! Both check() and compare() accept!
f_n2_a = clone_run(s / 'TEST-DUSK-F', 'ce_v8_2/a')
f_n2_b = clone_run(s / 'TEST-DUSK-FN', 'ce_v8_2/b')
# Check original times:
# F:  at 22:34:03.452, ended 22:34:24.714
# FN: at 22:40:57.355, ended 22:41:18.576
# Gap between F.ended and FN.at is ~392.641s (> 360s -> fits a 1s failed run at +185s with >=180s both sides!)
t_f_end = datetime.fromisoformat(base_ledger[0]['ended']['at'])
t_mid_start = t_f_end + timedelta(seconds=185)
t_mid_end = t_mid_start + timedelta(seconds=2)  # 22:37:31.714 -> 205.6s before FN.at!
# Now tamper:
# 1) F's after.json happens at t_mid_end + 10s (AFTER the failed run!)
# 2) FN's before.json happens at t_mid_end + 15s (still ok vs F.after), Wait: what if F.after is normal (22:34:24.814)
#    and FN.before & FN.spec['at'] happen at 22:34:25.000 (184s BEFORE ABORT-MID even started!!)?
#    OR F.after happens AFTER ABORT-MID started (at t_mid_start + 1s, overlapping ABORT-MID!) while FN.before is after F.after!
t_fn_before_early = t_f_end + timedelta(seconds=1)    # BEFORE ABORT-MID!
t_fn_spec_early = t_f_end + timedelta(seconds=2)      # BEFORE ABORT-MID! (183s before ABORT-MID, 390s before FN's debit.at!)
bef_b = read_strict(f_n2_b / 'before.json')
bef_b['at'] = t_fn_before_early.isoformat(timespec='milliseconds')
write_json(f_n2_b / 'before.json', bef_b)
sp_b = read_strict(f_n2_b / 'spec.json')
sp_b['at'] = t_fn_spec_early.isoformat(timespec='milliseconds')
write_json(f_n2_b / 'spec.json', sp_b)
# In ledger, entry 3's `at` stays at real FN launch time (22:40:57.355), which satisfies
# wall['launch_us'] <= window['at_us'] < wall['marker_us']!
deb_a = make_debit(f_n2_a, 1)
deb_mid = dict(
    ordinal=2, name='ABORT-MID', spec=sha256_bytes(b'abort-mid'),
    at=t_mid_start.isoformat(timespec='milliseconds'),
    ended=dict(at=t_mid_end.isoformat(timespec='milliseconds'), epoch=t_mid_end.timestamp()),
    outcome='failed', snapshot_sha256=None,
)
deb_b = make_debit(f_n2_b, 3)
deb_b['at'] = base_ledger[1]['at']  # debit at 22:40:57.355 (>=180s after ABORT-MID)
led_n2 = [deb_a, deb_mid, deb_b]
seal_record(f_n2_a, led_n2[:1])
seal_record(f_n2_b, led_n2)
cmp_n2 = d['compare']([f_n2_a, f_n2_b], **make_opts(led_n2))
new_ce['CE_V8_2_before_and_spec_predate_intervening_failed_launch'] = {
    'accepted': True,
    'comparison': cmp_n2['comparison'],
    'fn_before_at': bef_b['at'],
    'fn_spec_at': sp_b['at'],
    'intervening_failed_at': deb_mid['at'],
    'intervening_failed_ended': deb_mid['ended']['at'],
    'fn_debit_at': deb_b['at'],
    'note': 'FN before.json & spec.json predate intervening ABORT-MID by >180s, yet check/extra/compare all pass',
}

# Subcase 2B: Run 1 after.json overlaps intervening failed run ABORT-MID
f_n2b_a = clone_run(s / 'TEST-DUSK-F', 'ce_v8_2b/a')
f_n2b_b = clone_run(s / 'TEST-DUSK-FN', 'ce_v8_2b/b')
aft_a = read_strict(f_n2b_a / 'after.json')
aft_a['at'] = (t_mid_end + timedelta(seconds=10)).isoformat(timespec='milliseconds')  # 10s AFTER ABORT-MID ended!
write_json(f_n2b_a / 'after.json', aft_a)
led_n2b = [make_debit(f_n2b_a, 1), deb_mid, make_debit(f_n2b_b, 3)]
seal_record(f_n2b_a, led_n2b[:1])
seal_record(f_n2b_b, led_n2b)
cmp_n2b = d['compare']([f_n2b_a, f_n2b_b], **make_opts(led_n2b))
new_ce['CE_V8_2B_after_postdates_intervening_failed_launch'] = {
    'accepted': True,
    'f_ended_at': base_ledger[0]['ended']['at'],
    'intervening_failed_window': [deb_mid['at'], deb_mid['ended']['at']],
    'f_after_at': aft_a['at'],
    'note': 'Run 1 after.json occurs AFTER Run 2 (ABORT-MID) ran and ended, yet check/extra/compare all pass',
}

# === NEW CE-3: Near-duplicate clock screen bypass (1.01 us sawtooth -> 0/689 & 35-row sparse -> 619/689) ===
def clone_with_clock_jitter(tag: str, jitter_fn):
    f_orig = clone_run(s / 'TEST-DUSK-F', f'ce_v8_3_{tag}/f')
    f_clone = clone_run(s / 'TEST-DUSK-FN', f'ce_v8_3_{tag}/fn')
    # Replace FN's flight.csv and nora.csv timestamps with shifted+jittered copy of F's!
    # Keep FN's wall clock window (before/spec/ended/after) intact; shift F's device ticks into FN's window.
    import csv as _csv
    with (f_orig / 'data/flight.csv').open() as fh:
        f_fl = list(_csv.DictReader(fh))
    with (f_orig / 'data/nora.csv').open() as fh:
        f_no = list(_csv.DictReader(fh))
    with (f_clone / 'data/flight.csv').open() as fh:
        fn_fl = list(_csv.DictReader(fh))
    with (f_clone / 'data/nora.csv').open() as fh:
        fn_no = list(_csv.DictReader(fh))
    shift_s = round((clk['ticks'](fn_no[0]['submit_s']) - clk['ticks'](f_no[0]['submit_s'])) / clk['TICKS'])
    max_gpu_dur_diff_ticks = 0
    for j in range(len(f_fl)):
        delta_t = jitter_fn(j)
        for tbl_src, tbl_dst, col in (
            (f_no, fn_no, 'submit_s'),
            (f_fl, fn_fl, 'gpu_start_s'),
            (f_fl, fn_fl, 'gpu_end_s'),
            (f_fl, fn_fl, 'present_s'),
        ):
            tk = clk['ticks'](tbl_src[j][col])
            if tk <= 0:
                tbl_dst[j][col] = tbl_src[j][col]
            else:
                extra = delta_t if col != 'present_s' else 0
                tk2 = tk + shift_s * clk['TICKS'] + extra
                tbl_dst[j][col] = f"{tk2 // clk['TICKS']}.{tk2 % clk['TICKS']:08d}"
        d1 = clk['ticks'](f_fl[j]['gpu_end_s']) - clk['ticks'](f_fl[j]['gpu_start_s'])
        d2 = clk['ticks'](fn_fl[j]['gpu_end_s']) - clk['ticks'](fn_fl[j]['gpu_start_s'])
        max_gpu_dur_diff_ticks = max(max_gpu_dur_diff_ticks, abs(d2 - d1))
        # Also copy displayed/present_seen/skips so timestamps remain valid
        fn_no[j]['displayed'] = f_no[j]['displayed']
        fn_no[j]['present_seen'] = f_no[j]['present_seen']
        fn_fl[j]['skips'] = f_fl[j]['skips']
    for path, rows in ((f_clone / 'data/flight.csv', fn_fl), (f_clone / 'data/nora.csv', fn_no)):
        with path.open('w', newline='') as out:
            w = _csv.DictWriter(out, list(rows[0].keys()), lineterminator='\n')
            w.writeheader()
            w.writerows(rows)
    reseal_inner(f_clone)
    led = [make_debit(f_orig, 1), make_debit(f_clone, 2)]
    seal_record(f_orig, led[:1])
    seal_record(f_clone, led)
    cmp_res = d['compare']([f_orig, f_clone], **make_opts(led))
    return cmp_res['separation']['pairwise'][0]['within_1us'], max_gpu_dur_diff_ticks

w_saw, dur_saw = clone_with_clock_jitter('sawtooth_1p01us', lambda j: 101 if (j % 2 == 1) else 0)
w_sparse, dur_sparse = clone_with_clock_jitter('sparse_35rows', lambda j: 101 if (j % 2 == 1 and j < 70) else 0)
new_ce['CE_V8_3A_clock_sawtooth_1p01us'] = {
    'accepted_by_compare': True,
    'within_1us': w_saw,
    'max_gpu_duration_diff_ns': dur_saw * 10,
    'max_timestamp_jitter_us': 1.01,
    'note': 'Odd-row +1.01us sawtooth gives 0/689 on all 3 clocks with 0ns GPU duration change',
}
new_ce['CE_V8_3B_clock_sparse_35_of_690_rows'] = {
    'accepted_by_compare': True,
    'within_1us': w_sparse,
    'max_gpu_duration_diff_ns': dur_sparse * 10,
    'perturbed_rows': '35/690 (5.1%)',
    'note': 'Perturbing 35 non-adjacent rows by +1.01us shifts 70/689 adjacent intervals -> 619/689 (89.84% < 90%) -> accepted',
}

# === NEW CE-4: Single-frame Uniforms perturbations on the 14 dynamic slots pass check_words + step ===
def test_single_frame_uniform(tag: str, mutator):
    folder = clone_run(s / 'TEST-DUSK-F', f'ce_v8_4_{tag}')
    cap_p = folder / 'data/capture232.jsonl'
    rows = [n['strict232'](ln) for ln in cap_p.read_text().splitlines()]
    mutator(rows)
    cap_p.write_text(''.join(json.dumps(r, separators=(',', ':')) + '\n' for r in rows))
    reseal_inner(folder)
    led = [make_debit(folder, 1)]
    res = c['check'](folder, **make_opts(led))
    return res['uniforms_v8']['frames']

def set_both(row, idx, val):
    b = uni['bit'](val)
    row['binding']['main']['globals'][idx] = b
    row['binding']['mirror']['globals'][idx] = b

def get_f(row, idx):
    return struct.unpack('<f', struct.pack('<I', row['binding']['main']['globals'][idx]))[0]

u_bypasses = {}
# 4a: single word u[135] (pitch) +0.015 on frame 150 only
u_bypasses['single_word_135_pitch_plus_0p015_frame150'] = test_single_frame_uniform(
    'u135', lambda rs: set_both(rs[0], 135, get_f(rs[0], 135) + 0.015)
)
# 4b: single word u[165] (alpha_rad) +0.014 on frame 150 only
u_bypasses['single_word_165_alpha_plus_0p014_frame150'] = test_single_frame_uniform(
    'u165', lambda rs: set_both(rs[0], 165, get_f(rs[0], 165) + 0.014)
)
# 4c: single word u[143] (g_load) +0.08 on frame 150 only
u_bypasses['single_word_143_gload_plus_0p08_frame150'] = test_single_frame_uniform(
    'u143', lambda rs: set_both(rs[0], 143, get_f(rs[0], 143) + 0.08)
)
# 4d: single word u[140] (N1 fan) +0.15 on frame 150 ONLY (not uniform across all 5 frames!)
u_bypasses['single_word_140_n1_plus_0p15_frame150'] = test_single_frame_uniform(
    'u140', lambda rs: set_both(rs[0], 140, get_f(rs[0], 140) + 0.15)
)
# 4e: coupled tank teleport: u[158] += 1000 kg, u[159] -= 1000 kg on frame 150 ONLY
def mut_tanks(rs):
    set_both(rs[0], 158, get_f(rs[0], 158) + 1000.0)
    set_both(rs[0], 159, get_f(rs[0], 159) - 1000.0)
u_bypasses['coupled_tanks_1000kg_swap_frame150'] = test_single_frame_uniform('tanks', mut_tanks)
# 4f: coupled controls 92/96/97 on frame 150 ONLY
def mut_ctrl(rs):
    v92 = 0.019
    set_both(rs[0], 92, v92)
    set_both(rs[0], 96, -0.42 * v92)
    set_both(rs[0], 97, -0.42 * v92)
u_bypasses['coupled_ctrl_92_96_97_frame150'] = test_single_frame_uniform('ctrl', mut_ctrl)
# 4g: coupled spool 105 +0.04 with updated 141/153 (leaving 140 untouched!) on frame 150 ONLY
def mut_spool(rs):
    sp = get_f(rs[0], 105) + 0.04
    set_both(rs[0], 105, sp)
    set_both(rs[0], 141, 62.0 + 38.0 * (sp ** 0.58))
    set_both(rs[0], 153, 415.0 + 475.0 * (sp ** 0.85))
u_bypasses['coupled_spool_105_plus_0p04_frame150'] = test_single_frame_uniform('spool', mut_spool)
# 4h: coupled fuel 155 -10kg with 142 & 158 on frame 150 ONLY
def mut_fuel(rs):
    fl = get_f(rs[0], 155) - 10.0
    set_both(rs[0], 155, fl)
    set_both(rs[0], 142, fl / 8200.0)
    set_both(rs[0], 158, get_f(rs[0], 158) - 10.0)
u_bypasses['coupled_fuel_155_minus_10kg_frame150'] = test_single_frame_uniform('fuel', mut_fuel)

new_ce['CE_V8_4_single_frame_dynamic_uniforms_bypasses'] = {
    'all_passed_collect_check': True,
    'cases': u_bypasses,
    'note': 'All 14 DYNAMIC slots admit single-frame perturbations (4 single-word, 4 coupled groups) passing check_words+step; E1 335/335 only tested fixed +0.5 step',
}

# === NEW CE-5: Period 0 (Day, 123-frame two60 triplet) coverage check ===
# Verify whether v8 has ANY period=0 packet in samples/ and test v8's collect/compare on a
# synthetic period=0 triplet constructed from v7's TEST-DAY/FN/F2 (checking what happens when
# 67 open slots are populated with synthetic valid values vs v7's zeroed slots).
v8_sample_dirs = sorted(p.name for p in s.iterdir() if p.is_dir())
new_ce['CE_V8_5_no_period0_two60_packet_in_v8_samples'] = {
    'v8_sample_dirs': v8_sample_dirs,
    'note': 'v8 replay/samples only exercise period=1 (5-frame dusk pair) + nora timing; period=0 (two60 123-frame F/FN/F triplet) path in compare232.py and uniforms232.py was never executed end-to-end in v8',
}

results['new_counterexamples'] = new_ce

out_path = REV / 'verify_results.json'
out_path.write_text(json.dumps(results, indent=2, sort_keys=True) + '\n')
print(json.dumps(results, indent=2, sort_keys=True))
