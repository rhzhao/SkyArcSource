#!/usr/bin/env python3
"""Additional offline tests for E1 v8:
1. Archived 229 FT-F signed replay (2,067 pixels).
2. Period 0 (Day, two60 123-frame F/FN/F triplet) end-to-end through v8 collect/extra/compare.
3. Verify e1-v7-neon report render.rs hash typo check.
Writes ONLY inside D/review/e1-v8-neon/.
"""
from copy import deepcopy
import csv
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import struct
import sys
import zlib

D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07')
O = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406')
V7 = D / 'jobs/E1/v7'
V8 = D / 'jobs/E1/v8'
REV = D / 'review/e1-v8-neon'
WORK = REV / 'tmp/work_day'

assert os.environ.get('TMPDIR') == str(REV / 'tmp')
assert sys.dont_write_bytecode

if WORK.exists():
    shutil.rmtree(WORK)
WORK.mkdir(parents=True)

c = runpy.run_path(str(V8 / 'collect232.py'))
d = runpy.run_path(str(V8 / 'compare232.py'))
clk = c['CLOCK']
uni = c['UNIFORM']
v7s = V7 / 'samples/v7'
n = c['pinned'](v7s / 'duo-nora.py', c['VALIDATOR_SHA'], 'FN')
read_strict = lambda p: n['strict232'](p.read_text())
sha_file = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()

out = {}

# 1. Verify v8 compare232.replay(O) (229 FT-F signed 2067-pixel control)
rep = d['replay'](O)
out['replay_229_ft_f'] = {
    'ok': True,
    'counts': [r['nonzero_pixels'] for r in rep],
    'maxima': [r['maximum'] for r in rep],
}

# 2. Verify e1-v7-neon report render.rs typo
v7_neon_text = (D / 'review/e1-v7-neon/report.md').read_text()
actual_render_sha = sha_file(v7s / 'render.rs')
out['v7_neon_render_typo'] = {
    'actual_sha256': actual_render_sha,
    'actual_len': len(actual_render_sha),
    'in_v7_neon_report': actual_render_sha in v7_neon_text,
    'v8_report_claim': 'v7-neon report had 63 chars for render.rs',
}

# 3. End-to-end Period 0 (Day, two60 123-frame F/FN/F triplet) test on v8!
# Construct a synthetic valid 123-frame triplet from v7's TEST-DAY, TEST-DAY-FN, TEST-DAY-F2
# by filling the 67 open Uniforms slots with linearly interpolated valid GP-like trajectory
# and patching spec/before/after/ended to match v8 controller_schema.
def write_json(path: Path, obj):
    path.write_text(json.dumps(obj, sort_keys=True, indent=2, allow_nan=False) + '\n')

def reseal_day(folder: Path):
    data = folder / 'data'
    app = read_strict(data / 'nora219.json')
    files = {}
    shas = {}
    for p in sorted(data.rglob('*')):
        if p.is_dir() or p.name == 'nora219.json':
            continue
        rel = p.relative_to(data).as_posix()
        raw = p.read_bytes()
        files[rel] = f'{zlib.crc32(raw):08x}'
        shas[rel] = hashlib.sha256(raw).hexdigest()
    app['files_crc32'] = files
    app['files_sha256'] = shas
    write_json(data / 'nora219.json', app)
    log = folder / 'launch.log'
    lines = [x for x in log.read_text().splitlines() if not x.startswith('Duo232 manifest')]
    stop = next(i for i, line in enumerate(lines) if line.startswith('Duo done '))
    lines.insert(stop, f"Duo232 manifest run={app['run']} sha256={sha_file(data / 'nora219.json')}")
    log.write_text('\n'.join(lines) + '\n')

def prep_day_run(src_name: str):
    src = v7s / src_name
    dst = WORK / src_name
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns('record.json'))
    # Add 'source' to spec.json if missing (v8 controller_schema requires it for synthetic)
    sp = read_strict(dst / 'spec.json')
    if 'source' not in sp:
        sp['source'] = str(src)
    write_json(dst / 'spec.json', sp)
    # Read flight+nora rows
    with (dst / 'data/flight.csv').open() as f1, (dst / 'data/nora.csv').open() as f2:
        rows = [dict(a, **b) for a, b in zip(csv.DictReader(f1), csv.DictReader(f2))]
    # Patch capture232.jsonl 67 open slots cleanly
    cap_p = dst / 'data/capture232.jsonl'
    entries = [n['strict232'](ln) for ln in cap_p.read_text().splitlines()]
    for e in entries:
        idx = e['index']
        y, vy, speed = uni['vertical_and_speed'](n['KNOTS'], idx)
        row = rows[idx + 60]
        agl = float(row['agl'])
        # Smoothly varying valid dynamic values across idx in [150..549]
        frac = (idx - 150) / 400.0
        spool = 0.7435 + 0.002 * frac
        n1 = 82.4 - 1.4 * frac  # drops at ~0.105/s (<0.16/s)
        n2 = 62.0 + 38.0 * (spool ** 0.58)
        egt = 415.0 + 475.0 * (spool ** 0.85)
        fuel = uni['f32'](4480.0 - 45.0 * frac)
        t2 = uni['f32'](fuel * 0.48)
        t3 = uni['f32'](fuel - t2)
        vals = dict(uni['STATIC'])
        vals.update({
            104: speed, 136: speed,
            132: y, 167: vy,
            107: agl, 133: agl,
            92: 0.005 - 0.008 * frac,
            96: -0.42 * (0.005 - 0.008 * frac),
            97: -0.42 * (0.005 - 0.008 * frac),
            105: spool,
            135: -0.001 + 0.003 * frac,
            140: n1, 141: n2, 142: fuel / 8200.0, 143: 1.00 + 0.02 * frac,
            153: egt, 155: fuel, 158: t2, 159: t3,
            165: 0.005 - 0.003 * frac,
        })
        for view in ('main', 'mirror'):
            g = e['binding'][view]['globals']
            for k, v in vals.items():
                g[k] = uni['bit'](v)
    cap_p.write_text(''.join(json.dumps(x, separators=(',', ':')) + '\n' for x in entries))
    reseal_day(dst)
    return dst

day_dirs = [prep_day_run(nm) for nm in ('TEST-DAY', 'TEST-DAY-FN', 'TEST-DAY-F2')]
ledger = []
for j, folder in enumerate(day_dirs, 1):
    sp = read_strict(folder / 'spec.json')
    en = read_strict(folder / 'ended.json')
    ledger.append(dict(
        ordinal=j, name=folder.name, spec=sha_file(folder / 'spec.json'),
        at=sp['at'], ended={'at': en['at'], 'epoch': en['epoch']},
        outcome='exported', snapshot_sha256=clk['seal'](c['hashes'](folder)),
    ))

opts = dict(
    bundle=read_strict(v7s / 'SYNTHETIC-ONLY-BUNDLE.json'),
    approved_bundle_sha256='a85259afedc1f53db81e8a8c975a1ba44b0200476adaf5c907ac32bf134e15e4',
    validator=v7s / 'duo-nora.py',
    validator_sha256='c5192ff0a387569a406ba26932d2c44ac8cd0d98c583c7b49634b3f590dbb834',
    expected_pin='0' * 64,
    debits=ledger,
    ledger_sha256=clk['seal'](ledger),
)

for j, folder in enumerate(day_dirs, 1):
    sub_opts = dict(opts, debits=ledger[:j], ledger_sha256=clk['seal'](ledger[:j]))
    res = c['check'](folder, **sub_opts)
    write_json(folder / 'record.json', dict(res, hashes=c['hashes'](folder)))

cmp_day = d['compare'](day_dirs, **opts)
out['period0_two60_triplet'] = {
    'ok': True,
    'period': cmp_day['period'],
    'comparison': cmp_day['comparison'],
    'assessment': cmp_day['assessment'],
    'F_pair_compared': cmp_day['F_pair_compared'],
    'repeat_F_checked': cmp_day['repeat_F_checked'],
    'pairs_checked': [(p['left'], p['right'], len(p['frames']), p['decoded_equal']) for p in cmp_day['pairs']],
    'uniforms_frames_first_run': read_strict(day_dirs[0] / 'record.json')['uniforms_v8']['frames'],
    'pairwise_clock_count': len(cmp_day['separation']['pairwise']),
}

(REV / 'verify_day_results.json').write_text(json.dumps(out, indent=2, sort_keys=True) + '\n')
print(json.dumps(out, indent=2, sort_keys=True))
