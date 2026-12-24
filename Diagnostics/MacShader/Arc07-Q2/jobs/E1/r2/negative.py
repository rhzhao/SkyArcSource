"""For the main thread: runs a built E1/r2 test binary with wrong settings.

python3 -B negative.py <binary> <its host folder>            options only, stops before any Metal device
python3 -B negative.py <binary> <its host folder> --device   also wrong libraries. Compiles F, needs the GPU slot
Every case must exit with an error, print its reason, and never link the refused library.
"""
from pathlib import Path
import fcntl, hashlib, os, shutil, subprocess, sys

HERE = Path(__file__).resolve().parent
M = HERE.parents[2]
T = HERE / 'tmp/negative'
LIST = HERE / 'lineage.tsv'
A = M / 'jobs/A/r1'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()


def single(path, **change):
    return {'SKYARC_LAB_GATE': 'P1B', 'SKYARC_CONTROL': 'ALT', 'MAC_SOURCE': str(path), 'MAC_DIGEST': sha(path), 'MAC_ENTRY': 'facade_fs',
            'MAC_FUNC': 'none', 'MAC_RULE': 'set', 'MAC_ALLOW': 'f' * 32, 'MAC_ANY': '0', 'MAC_LINEAGE': str(LIST), **change}


def main():
    a = sys.argv[1:]
    device = a[2:] == ['--device']
    if len(a) < 2 or len(a) > 2 and not device: sys.exit(__doc__)
    exe, cwd = Path(a[0]).resolve(), Path(a[1]).resolve()
    shutil.rmtree(T, ignore_errors=True)
    (T / 'runs').mkdir(parents=True)
    day, dusk = A / 'daylight.metal', A / 'clear_dusk.metal'
    rows = LIST.read_text().splitlines()
    base = {r.split('\t')[0]: r.split('\t')[1] for r in rows[1:]}

    def listed(name, body):
        p = T / f'{name}.tsv'
        p.write_text('\n'.join(body) + '\n')
        return str(p)

    # The digest is right, only the declared period is false.
    lie = lambda path, p: listed(f'lie-{path.stem}', [r if r.split('\t')[2] != sha(path) else '\t'.join([p, base[p], *r.split('\t')[2:]]) for r in rows])
    without = listed('without', [r for r in rows if r.split('\t')[2] != sha(day)])
    plan = T / 'plan.tsv'
    plan.write_text(''.join(f'{n}\t{m}\t0\t{sha(p)}\tfacade_fs\t{p}\n' for n, m, p in [('one', '1', day), ('two', '2', dusk)]))
    multi = {'SKYARC_LAB_GATE': 'P1B', 'SKYARC_CONTROL': 'ALT', 'MAC_MULTI': str(plan), 'MAC_LINEAGE': str(LIST)}
    period = 'SKYARC_PERIOD must be'
    cases = [
        ('period-missing', {'SKYARC_PERIOD': None}, period),
        ('period-empty', {'SKYARC_PERIOD': ''}, period),
        ('period-2', {'SKYARC_PERIOD': '2'}, period),
        ('warm-1', {'SKYARC_READ': '0', 'SKYARC_WARM': '1'}, 'SKYARC_WARM>=2'),
        ('defer-2', {'MAC_DEFER': '2'}, 'MAC_DEFER must be 0 or 1'),
        ('f-alt', {'SKYARC_CONTROL': 'ALT'}, 'valid_pair4'),
    ]
    if device: cases += [
        ('day-in-dusk', {'SKYARC_PERIOD': '1', **single(day)}, 'MAC_PERIOD single: lineage: registered for period 0'),
        ('dusk-in-day', single(dusk), 'MAC_PERIOD single: lineage: registered for period 1'),
        ('day-lie', {'SKYARC_PERIOD': '1', **single(day, MAC_LINEAGE=lie(day, '1'))}, 'MAC_PERIOD single: not clear dusk'),
        ('dusk-lie', single(dusk, MAC_LINEAGE=lie(dusk, '0')), 'MAC_PERIOD single: not daylight'),
        ('no-list', single(day, MAC_LINEAGE=None), 'MAC_PERIOD single: MAC_LINEAGE'),
        ('not-listed', single(day, MAC_LINEAGE=without), 'is not registered'),
        ('multi-second-row', multi, 'MAC_PERIOD two: lineage: registered for period 1'),
        ('rule-noglass', single(day, MAC_RULE='noglass'), 'MAC_RULE must be set or cleanfb'),
        ('rule-wall', single(day, MAC_RULE='wall'), 'MAC_RULE must be set or cleanfb'),
        ('rule-lowglass', single(day, MAC_RULE='lowglass'), 'MAC_RULE must be set or cleanfb'),
    ]
    clean = {k: v for k, v in os.environ.items() if not k.startswith(('SKYARC_', 'MAC_'))}
    failed = []
    for name, change, reason in cases:
        env = {**clean, 'TMPDIR': str(T), 'SKYARC_EXPERIMENT219': 'on', 'SKYARC_TEST_ROOT': str(T / 'runs'), 'SKYARC_TEST_ID': name,
               'SKYARC_POINTS': '325', 'SKYARC_PERIOD': '0', 'SKYARC_READ': '1', 'SKYARC_WARM': '1', 'SKYARC_REPS': '1',
               'SKYARC_LAB_GATE': 'F', 'SKYARC_CONTROL': 'F', **change}
        env = {k: v for k, v in env.items() if v is not None}
        p = subprocess.run([exe, 'apple::review::arc07_research231', '--ignored', '--exact', '--test-threads', '1', '--nocapture'],
                           cwd=cwd, env=env, capture_output=True, text=True)
        out = p.stdout + p.stderr
        (T / f'{name}.log').write_text(out)
        linked = 'MAC_LINK,' in out or 'MAC_MULTI_LINK,' in out
        ok = p.returncode != 0 and reason in out and not linked
        if not ok: failed.append(name)
        print('ok  ' if ok else 'BAD ', name, '|', next((l for l in out.splitlines() if reason in l), f'exit {p.returncode}')[:170])
    print(f'{len(cases) - len(failed)}/{len(cases)} refused as expected, logs in {T}')
    sys.exit(bool(failed))


if __name__ == '__main__':
    with open(M / 'tmp/gpu.lock', 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        main()
