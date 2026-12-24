#!/usr/bin/env python3
"""SUN07 Nora runner for the main thread only (serial GPU queue). Mirrors
K/nora.py but loads the SUN07 library directory for a mode instead of D/proof.

    MODE:PERIOD:QUALITY:NORA_MODE:TAG   e.g. lim:1:2:time:a1   probe:1:1:strip:p1

probe / probe_inv need a host whose capture reads the pre-FXAA BGRA8 target and
covers the port and dome frames; set EXE to that binary and SUN07_PREPOST=1.
"""
import csv, json, os, re, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import patch

D = Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
JOB = patch.JOB


def trial(spec):
    mode, period, q, nmode, tag = spec.split(':')
    assert mode in patch.MODES and period in ('0', '1') and q in ('1', '2')
    assert nmode in ('photo', 'stages', 'time', 'dark', 'strip', 'stream') and re.fullmatch(r'\w+', tag)
    exe = D / 'bin' / os.environ.get('EXE', 'replay')
    if mode.startswith('probe'):
        assert nmode in ('photo', 'strip') and os.environ.get('SUN07_PREPOST') == '1' and exe.name != 'replay', \
            'probe needs a pre-post capture host (EXE) and SUN07_PREPOST=1'
    src = patch.build(mode)
    path = JOB / 'nora' / '-'.join([mode, period, q, nmode, tag])
    path.mkdir(parents=True)
    tmp = JOB / 'tmp'
    tmp.mkdir(exist_ok=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith(('SKYARC_', 'NORA_'))}
    env.update(SKYARC_MOBILE_BUDGET='1', TMPDIR=str(tmp), NORA_SRC=str(src), NORA_OUT=str(path),
               NORA_PERIOD=period, NORA_MODE=nmode, NORA_QUALITY=q, NORA_SEA='1')
    if mode.startswith('probe'):
        env['NORA_MASK'] = '1'
    if nmode in ('stream', 'stages'):
        env['SKYARC_STREAM211'] = str(path / 'stream.csv')
    if nmode == 'stages':
        env['SKYARC_STAGE_TIMES'] = '1'
    meta = dict(task='SUN07', aircraft='Arc07', spec=spec, started=time.time(), exe=patch.sha(exe.read_bytes()),
                route=patch.sha((D / 'lab/graphics/src/apple/route/nora.rs').read_bytes()),
                libs={p.name: patch.sha(p.read_bytes()) for p in src.glob('*.metal')})
    (path / 'run.json').write_text(json.dumps(meta, indent=2))
    with (path / 'log').open('w') as f:
        subprocess.run([exe, 'apple::review::nora217', '--ignored', '--nocapture', '--exact', '--test-threads=1'],
                       cwd=D / 'lab/graphics', env=env, stdout=f, stderr=subprocess.STDOUT, check=True)
    rows = list(csv.DictReader((path / 'raw.csv').open()))
    assert [int(r['frame']) for r in rows] == list(range(-60, 630))
    assert all(r['period'] == period and r['quality'] == q and r['gear'] == '0' for r in rows)
    (path / 'ok').write_text(str(time.time()))
    print('ok', spec, flush=True)


if __name__ == '__main__':
    for spec in sys.argv[1:]:
        trial(spec)
