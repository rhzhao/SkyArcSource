"""HILL08 Nora wrapper. nora.py drops every SKYARC_* variable, so the switch
must be re-injected into the replay process. Same specs and serial rules as
nora.py; run through serial.py from K like every other pass.

  python3 -B serial.py python3 -B HILL08/nora_hill.py on  A:1:1:photo:hill1
  python3 -B serial.py python3 -B HILL08/nora_hill.py off A:1:1:photo:base1

EXE must name a binary built from the patched tree (D/jobs/HILL08/root).
'off' passes SKYARC_HILL08=0 to that binary (original mobile_relief).
Optional HILL08_TOL / HILL08_BLOCK / HILL08_SLOPE / HILL08_CREST /
HILL08_SHORE map to SKYARC_HILL08_*. HILL08_BLOCK=64 is the A/A identity.
Each pass gets hill08.json; the log must contain 'HILL08 relief proxy ON'
for 'on' passes and no HILL08 line for 'off'.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import nora  # noqa: E402

mode = sys.argv[1] if len(sys.argv) > 1 else ''
if mode not in ('on', 'off') or len(sys.argv) < 3:
    sys.exit(__doc__)
extra = {'SKYARC_HILL08': '1' if mode == 'on' else '0'}
if mode == 'on':
    for k in ('TOL', 'BLOCK', 'SLOPE', 'CREST', 'SHORE'):
        if os.environ.get('HILL08_' + k) is not None:
            extra['SKYARC_HILL08_' + k] = os.environ['HILL08_' + k]
real = subprocess.run


def run(args, **kw):
    env = kw.get('env')
    if env and env.get('NORA_OUT'):
        env = dict(env)
        env.update(extra)
        kw['env'] = env
        Path(env['NORA_OUT'], 'hill08.json').write_text(json.dumps(extra, indent=2))
    result = real(args, **kw)
    if env and env.get('NORA_OUT'):
        log = Path(env['NORA_OUT'], 'log').read_text(errors='replace')
        on = 'HILL08 relief proxy ON' in log
        if on != (mode == 'on') or 'HILL08 relief proxy OFF' in log:
            raise SystemExit(f'HILL08 switch did not reach the replay as {mode!r}: see {env["NORA_OUT"]}/log')
    return result


nora.subprocess.run = run
for spec in sys.argv[2:]:
    nora.trial(spec)
