#!/usr/bin/env python3
"""FOR THE MAIN THREAD: refuse.py <built binary> <its work folder>
Wrong requests. Each stops before a Metal device exists, so no GPU slot is needed. Logs stay in tmp/refuse-<binary>."""
from pathlib import Path
import os, subprocess, sys

HERE = Path(__file__).resolve().parent


def main(a):
    if len(a) != 2: raise SystemExit(__doc__)
    exe, cwd = (Path(x).resolve(strict=True) for x in a)
    out = HERE/f'tmp/refuse-{exe.name}'
    out.mkdir(parents=True)  # an older result is never overwritten
    seq, warm, arm = 'sequence: consecutive points', 'timing needs SKYARC_WARM of at least 2', 'SKYARC_X_RESOLVE refused'
    time = 'SKYARC_PERIOD refused'
    cases = [
        ('gap', dict(SKYARC_POINTS='211,213'), seq), ('single', dict(SKYARC_POINTS='211'), seq),
        ('warm-1', dict(SKYARC_WARM='1'), seq), ('reps-2', dict(SKYARC_REPS='2'), seq), ('read-gap', dict(SKYARC_POINTS='211,213', SKYARC_READ='1'), seq),
        ('reverse', dict(SKYARC_POINTS='212,211'), 'pts.windows(2)'), ('range', dict(SKYARC_POINTS='690,691'), 'pts.iter()'),
        ('flag-yes', dict(MAC_SEQUENCE='yes'), 'sequence flag'), ('flag-empty', dict(MAC_SEQUENCE=''), 'sequence flag'),
        ('off-no-warm', dict(MAC_SEQUENCE='0'), warm), ('unset-no-warm', dict(MAC_SEQUENCE=None), warm), ('unset-warm-1', dict(MAC_SEQUENCE=None, SKYARC_WARM='1'), warm),
        ('tap-in-timing', dict(SKYARC_TAP='yes'), '!taps || capture'), ('dusk-gap', dict(SKYARC_PERIOD='1', SKYARC_POINTS='211,213'), seq),
        ('period-missing', dict(SKYARC_PERIOD=None), time), ('period-empty', dict(SKYARC_PERIOD=''), time), ('period-2', dict(SKYARC_PERIOD='2'), time), ('period-name', dict(SKYARC_PERIOD='dusk'), time),
        ('arm-missing', dict(SKYARC_X_RESOLVE=None), arm), ('arm-none', dict(SKYARC_X_RESOLVE='none'), arm), ('arm-r3', dict(SKYARC_X_RESOLVE='r3'), arm),
        ('c-with-r1', dict(SKYARC_XFULL='C'), arm), ('n-with-r2', dict(SKYARC_XFULL='N', SKYARC_X_RESOLVE='r2'), arm), ('f-with-r2', dict(SKYARC_XFULL='F', SKYARC_X_RESOLVE='r2'), arm),
        ('kind-x', dict(SKYARC_XFULL='X'), 'matches!'),
    ]
    clean = {k: v for k, v in os.environ.items() if not k.startswith(('SKYARC_', 'MAC_'))}
    bad = 0
    for name, change, why in cases:
        env = {**clean, 'TMPDIR': str(HERE/'tmp'), 'SKYARC_EXPERIMENT219': 'on', 'SKYARC_TEST_ROOT': str(out), 'SKYARC_TEST_ID': name, 'SKYARC_POINTS': '211,212',
               'SKYARC_PERIOD': '0', 'SKYARC_READ': '0', 'SKYARC_WARM': '0', 'SKYARC_REPS': '1', 'SKYARC_TAP': 'no', 'SKYARC_LAB_GATE': 'F', 'SKYARC_CONTROL': 'F',
               'SKYARC_XFULL': 'D', 'SKYARC_X_RESOLVE': 'r1', 'MAC_SEQUENCE': '1', **change}
        p = subprocess.run([exe, 'apple::review::arc07_research231', '--ignored', '--exact', '--test-threads', '1', '--nocapture'],
                           cwd=cwd, env={k: v for k, v in env.items() if v is not None}, capture_output=True, text=True)
        text = p.stdout + p.stderr
        (out/f'{name}.log').write_text(text)
        ok = p.returncode != 0 and why in text and '1 failed' in text and 'SkyArc219 device' not in text and not (out/name/'switch.csv').exists()
        bad += not ok
        print('refused' if ok else 'WRONG  ', name)
    print(f'{len(cases) - bad}/{len(cases)} refused for the expected reason')
    return bool(bad)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
