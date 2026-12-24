"""Run bench/render031/nora.py trials with the OCC05 switches.

nora.py drops every SKYARC_* variable from the child environment. This wrapper
re-adds SKYARC_OCC05 / SKYARC_OCC05_TERRAIN from its own environment and points
SKYARC_OCC05_OUT at the trial's NORA_OUT directory. Everything else is nora.py.

  SKYARC_OCC05=observe python3 -I nora_occ05.py A:1:1:time:occ05obs1
  SKYARC_OCC05=skip    python3 -I nora_occ05.py A:1:1:photo:occ05skip1
  SKYARC_OCC05=off     python3 -I nora_occ05.py A:1:1:photo:occ05off1

SKYARC_OCC05 must be given explicitly (off is a valid A/A arm). Main thread
only: this launches the instrumented build and must run under serial.py.
"""
import os
import sys
from pathlib import Path

K = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(K))
import nora  # noqa: E402

KEYS = ('SKYARC_OCC05', 'SKYARC_OCC05_TERRAIN')
VALUES = ('off', 'observe', 'skip')


def switches(environ):
    mode = environ.get('SKYARC_OCC05')
    if mode not in VALUES:
        raise SystemExit(f'set SKYARC_OCC05 to one of {VALUES}')
    terrain = environ.get('SKYARC_OCC05_TERRAIN', 'off')
    if terrain not in VALUES:
        raise SystemExit(f'SKYARC_OCC05_TERRAIN must be one of {VALUES}')
    return {'SKYARC_OCC05': mode, 'SKYARC_OCC05_TERRAIN': terrain}


def wrap(run, extra):
    def patched(*a, **kw):
        env = kw.get('env')
        if env is not None and 'NORA_OUT' in env:
            env = dict(env)
            env.update(extra)
            if extra['SKYARC_OCC05'] != 'off':
                env['SKYARC_OCC05_OUT'] = env['NORA_OUT']
            kw['env'] = env
        return run(*a, **kw)
    return patched


if __name__ == '__main__':
    extra = switches(os.environ)
    nora.subprocess.run = wrap(nora.subprocess.run, extra)
    for spec in sys.argv[1:]:
        nora.trial(spec)
