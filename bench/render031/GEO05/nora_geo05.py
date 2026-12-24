"""Run bench/render031/nora.py trials with the GEO05 switches.

nora.py drops every SKYARC_* variable from the child environment. This wrapper
re-adds the SKYARC_GEO05* switches from its own environment and, unless off,
points SKYARC_GEO05_OUT at the trial's NORA_OUT directory. options.require()
then fails the trial if the log contains "MISJUDGE".

  SKYARC_GEO05=observe python3 -I -B nora_geo05.py A:1:1:time:geo05obs1
  SKYARC_GEO05=skip    python3 -I -B nora_geo05.py A:1:1:photo:geo05skip1
  SKYARC_GEO05=off     python3 -I -B nora_geo05.py A:1:1:photo:geo05off1
  SKYARC_GEO05=skip SKYARC_GEO05_SEG=512 SKYARC_GEO05_MINGAP=0 ...

SKYARC_GEO05 must be given explicitly (off is a valid A/A arm). Main thread
only: this launches the instrumented build and must run under serial.py with
EXE naming a binary built from a GEO05 copy.
"""
import os
import re
import sys
from pathlib import Path

K = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(K))
import nora  # noqa: E402

MODES = ('off', 'observe', 'skip')
NUMBERS = {'SKYARC_GEO05_SEG': (16, 1 << 20), 'SKYARC_GEO05_GROUP': (1, 4096),
           'SKYARC_GEO05_MINGAP': (0, 1 << 30), 'SKYARC_GEO05_QUERY': (0, 1),
           'SKYARC_GEO05_AUDIT': (0, 1 << 24)}


def switches(environ):
    mode = environ.get('SKYARC_GEO05')
    if mode not in MODES:
        raise SystemExit(f'set SKYARC_GEO05 to one of {MODES}')
    out = {'SKYARC_GEO05': mode}
    for key, (lo, hi) in NUMBERS.items():
        if key in environ:
            v = environ[key]
            if not re.fullmatch(r'\d+', v) or not lo <= int(v) <= hi:
                raise SystemExit(f'{key}={v!r} is not in {lo}..{hi}')
            out[key] = v
    return out


def wrap(run, extra):
    def patched(*a, **kw):
        env = kw.get('env')
        if env is not None and 'NORA_OUT' in env:
            env = dict(env)
            env.update(extra)
            if extra['SKYARC_GEO05'] != 'off':
                env['SKYARC_GEO05_OUT'] = env['NORA_OUT']
            kw['env'] = env
        return run(*a, **kw)
    return patched


if __name__ == '__main__':
    extra = switches(os.environ)
    nora.subprocess.run = wrap(nora.subprocess.run, extra)
    for spec in sys.argv[1:]:
        nora.trial(spec)
