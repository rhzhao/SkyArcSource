"""For the main thread: runs native05 with settings that must be refused.

python3 -B negative.py <binary> <its host folder>            options only, stops before any Metal device
python3 -B negative.py <binary> <its host folder> --device   private chains with one frozen line. Compiles F, needs the GPU slot
Every case must exit with an error, print its reason, and never link the refused library.
"""
from pathlib import Path
import fcntl, os, subprocess, sys, tempfile
import chain

HERE = Path(__file__).resolve().parent
M = HERE.parents[2]


def main():
    a = sys.argv[1:]
    device = a[2:] == ['--device']
    if len(a) < 2 or len(a) > 2 and not device: sys.exit(__doc__)
    exe, cwd = Path(a[0]).resolve(), Path(a[1]).resolve()
    (HERE / 'tmp').mkdir(exist_ok=True)
    T = Path(tempfile.mkdtemp(prefix='negative-', dir=HERE / 'tmp'))
    (T / 'runs').mkdir()
    cases = [(f'math-{n}', {'MAC_MATH': v, 'SKYARC_READ': r, 'SKYARC_WARM': w}, why) for n, v, r, w, why in [
        ('timing', 'safe', '0', '2', 'MAC_MATH=safe needs SKYARC_READ=1'),
        ('empty', '', '1', '1', 'MAC_MATH must be unset or safe'),
        ('fast', 'fast', '1', '1', 'MAC_MATH must be unset or safe'),
        ('case', 'SAFE', '1', '1', 'MAC_MATH must be unset or safe')]]
    cases.append(('period-2', {'SKYARC_PERIOD': '2'}, 'SKYARC_PERIOD must be'))
    if device:
        base = chain.L.load()
        for name in 'HOG':
            day = (M / 'jobs' / chain.SETS[name] / 'daylight.metal').read_bytes().decode()
            # The last one is inside the private forward function. F keeps its own live copies.
            i, live, bad = [x for x in chain.frozen(day) if x[1] == chain.NAMED][-1]
            assert chain.owner(day.split('\n'), i).startswith('q') and chain.L.fault(bad, 0, base) is None
            lib, table = T / f'daylight-{name}.metal', T / f'{name}.tsv'
            lib.write_bytes(bad.encode())
            sha = chain.L.sha(bad.encode())
            # An honest row: right digest, right period, right base, right clear dusk digest.
            table.write_text(f'{chain.L.HEADER}\n0\t{chain.L.BASE[0][1]}\t{sha}\t{chain.L.sha(chain.L.dusk_of(bad).encode())}\t{lib}\n')
            v = {'SKYARC_LAB_GATE': 'P1B', 'SKYARC_CONTROL': 'ALT', 'MAC_LINEAGE': str(table)}
            single = {**v, 'MAC_SOURCE': str(lib), 'MAC_DIGEST': sha, 'MAC_ENTRY': 'facade_fs', 'MAC_FUNC': 'none', 'MAC_RULE': 'set', 'MAC_ALLOW': 'f' * 17, 'MAC_ANY': '0'}
            plan = T / f'{name}-plan.tsv'
            plan.write_text(f'one\t1\t0\t{sha}\tfacade_fs\t{lib}\n')
            cases.append((f'frozen-{name}-single', single, 'MAC_PERIOD single: not daylight: frozen line'))
            cases.append((f'frozen-{name}-multi', {**v, 'MAC_MULTI': str(plan)}, 'MAC_PERIOD one: not daylight: frozen line'))
    clean = {k: v for k, v in os.environ.items() if not k.startswith(('SKYARC_', 'MAC_'))}
    failed = []
    for name, change, reason in cases:
        env = {**clean, 'TMPDIR': str(T), 'SKYARC_EXPERIMENT219': 'on', 'SKYARC_TEST_ROOT': str(T / 'runs'), 'SKYARC_TEST_ID': name,
               'SKYARC_POINTS': '325', 'SKYARC_PERIOD': '0', 'SKYARC_READ': '1', 'SKYARC_WARM': '1', 'SKYARC_REPS': '1',
               'SKYARC_LAB_GATE': 'F', 'SKYARC_CONTROL': 'F', **change}
        p = subprocess.run([exe, 'apple::review::arc07_research231', '--ignored', '--exact', '--test-threads', '1', '--nocapture'],
                           cwd=cwd, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
        out = p.stdout + p.stderr
        (T / f'{name}.log').write_text(out)
        ok = p.returncode != 0 and reason in out and 'MAC_LINK,' not in out and 'MAC_MULTI_LINK,' not in out
        if not ok: failed.append(name)
        print('ok  ' if ok else 'BAD ', name, '|', next((l for l in out.splitlines() if reason in l), f'exit {p.returncode}')[:170])
    print(f'{len(cases) - len(failed)}/{len(cases)} refused as expected, logs in {T}')
    sys.exit(bool(failed))


if __name__ == '__main__':
    if sys.argv[3:] == ['--device']:
        with open(M / 'tmp/gpu.lock', 'a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            main()
    else: main()
