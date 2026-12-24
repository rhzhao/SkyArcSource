"""For the main thread: native06 must refuse these. Logs stay in ../tmp.

python3 -B negative.py <binary> <its host folder>            cleanfb, stops before any Metal device
python3 -B negative.py <binary> <its host folder> --device   respaced, renamed and one of three frozen values. Compiles F, needs the GPU slot
"""
from pathlib import Path
import fcntl, hashlib, os, subprocess, sys, tempfile

HERE = Path(__file__).resolve().parent
M = HERE.parents[3]
F = (M / 'work/host3/graphics/src/apple/bench219/F/daylight.metal').read_text()
HEADER = 'period\tbase_sha256\tsha256\tdusk_sha256\tpath'
sha = lambda t: hashlib.sha256(t.encode()).hexdigest()


def dusk_of(t):
    for a, b in (('g.sun.w', '0.24f'), ('g.climate.x', '0.0f'), ('g.atmosphere.x', '0.0f')): t = t.replace(a, b)
    return t


def main():
    a = sys.argv[1:]
    if len(a) != 2 and a[2:] != ['--device']: sys.exit(__doc__)
    exe, cwd = (Path(x).resolve(strict=True) for x in a[:2])
    (HERE.parent / 'tmp').mkdir(exist_ok=True)
    T = Path(tempfile.mkdtemp(prefix='backup-', dir=HERE.parent / 'tmp'))
    (T / 'runs').mkdir()

    def single(name, text, rule='set'):
        lib, table = T / f'daylight-{name}.metal', T / f'{name}.tsv'
        lib.write_text(text)
        table.write_text(f'{HEADER}\n0\t{sha(F)}\t{sha(text)}\t{sha(dusk_of(text))}\t{lib}\n')
        return dict(SKYARC_LAB_GATE='P1B', SKYARC_CONTROL='ALT', MAC_SOURCE=str(lib), MAC_DIGEST=sha(text), MAC_ENTRY='facade_fs', MAC_FUNC='none',
                    MAC_RULE=rule, MAC_ALLOW='f' * 17, MAC_ANY='0', MAC_LINEAGE=str(table))

    cases = [('cleanfb', single('cleanfb', F, 'cleanfb'), 'MAC_RULE=cleanfb is sealed')]
    if len(a) == 3:
        why = 'not daylight: clear dusk'
        # F stays whole and a private function is added. native03 admits these three, native05 the two zeros.
        for name, line in [('respaced-sun', 'float x  =  0.24f;'), ('respaced-zero', 'float _e9  =  0.0f;'), ('inline-zero', 'float x = metal::max(0.0f, 1.0);')]:
            cases.append((name, single(name, f'{F}\nfloat qz_private() {{\n    {line}\n    return 1.0;\n}}\n'), why))
        cases.append(('one-of-three', single('one-of-three', F.replace('g.atmosphere.x', '0.0f')), 'not daylight: live globals'))
    clean = {k: v for k, v in os.environ.items() if not k.startswith(('SKYARC_', 'MAC_'))}
    bad = 0
    for name, change, reason in cases:
        env = {**clean, 'TMPDIR': str(T), 'SKYARC_EXPERIMENT219': 'on', 'SKYARC_TEST_ROOT': str(T / 'runs'), 'SKYARC_TEST_ID': name, 'SKYARC_POINTS': '325',
               'SKYARC_PERIOD': '0', 'SKYARC_READ': '1', 'SKYARC_WARM': '1', 'SKYARC_REPS': '1', **change}
        p = subprocess.run([exe, 'apple::review::arc07_research231', '--ignored', '--exact', '--test-threads', '1', '--nocapture'],
                           cwd=cwd, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
        out = p.stdout + p.stderr
        (T / f'{name}.log').write_text(out)
        ok = p.returncode != 0 and reason in out and 'MAC_LINK,' not in out
        bad += not ok
        print('ok  ' if ok else 'BAD ', name, '|', next((l for l in out.splitlines() if reason in l), f'exit {p.returncode}')[:160])
    print(f'{len(cases) - bad}/{len(cases)} refused, logs in {T}')
    return bool(bad)


if __name__ == '__main__':
    if sys.argv[3:] == ['--device']:
        with open(M / 'tmp/gpu.lock', 'a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            sys.exit(main())
    sys.exit(main())
