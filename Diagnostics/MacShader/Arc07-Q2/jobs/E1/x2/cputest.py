#!/usr/bin/env python3
"""FOR THE MAIN THREAD, in its compile slot: starts rustc. No cargo, no GPU. Under a minute.
Runs the real patched test function of work/x2 against mock.rs, beside the unpatched one."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import csv, json, os, re, shutil, subprocess, sys
HERE = Path(__file__).resolve().parent
M = HERE.parents[2]
sys.path.insert(0, str(HERE))
import apply as A, check as C
FROM = M/'work/x2/graphics/src/apple'
RUST = Path('./.local/rust')
RUSTC = RUST/'rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc'
GLAM = next((RUST/'cargo/registry/src').glob('*/glam-0.29.3/src/lib.rs'))
T = HERE/'tmp/cputest'
shutil.rmtree(T, ignore_errors=True)
(T/'runs').mkdir(parents=True)
clean = {k: v for k, v in os.environ.items() if not k.startswith(('SKYARC_', 'MAC_', 'MOCK_'))} | {'TMPDIR': str(HERE/'tmp')}


def run(*a, ok=True, env={}):
    r = subprocess.run([str(x) for x in a], capture_output=True, text=True, env={**clean, **env})
    if ok is not None: assert (r.returncode == 0) == ok, (a, r.returncode, r.stdout[-1500:], r.stderr[-3000:])
    return r


def note(s): print('PASS', s, flush=True)


old = (FROM/'review.rs').read_text()
assert A.sha(old.encode()) == A.X2[A.REVIEW] and A.LIBS == C.LIBS
new = A.patch(old)
unit = new[new.index('\nfn sequence_ok('):]
(T/'unit.rs').write_text(unit + '\nfn main(){}\n')
run(RUSTC, '--edition', '2021', '--test', T/'unit.rs', '-o', T/'unit')
assert '1 passed' in run(T/'unit').stdout
note('sequence_gate')

run(RUSTC, '--edition', '2021', '-O', '--crate-type', 'rlib', '--crate-name', 'glam', '--cfg', 'feature="std"', '--cap-lints', 'allow', GLAM, '-o', T/'libglam.rlib')
(T/'sky.rs').write_text('pub mod relief { pub fn floor(_: f64, _: f64) -> f64 { 0. } }')
run(RUSTC, '--edition', '2021', '--crate-type', 'rlib', '--crate-name', 'sky_world', T/'sky.rs', '-o', T/'libsky_world.rlib')
pipeline = (FROM/'pipeline.rs').read_text()
i = pipeline.index('pub(super) fn xresolve231(')
(T/'xresolve.rs').write_text(pipeline[i:pipeline.index('\n}\n', i) + 3])


def build(tag, text):
    a, b = A.body(text)
    i = text.index('fn thermal231()->isize {')
    part = text[a:b] + text[i:text.index('\n}\n', i) + 3] + (unit.split('#[test]')[0] if 'fn sequence_ok' in text else '')
    (T/f'{tag}.body').write_text(part)
    src = (HERE/'mock.rs').read_text()
    for k, v in {'ROUTE_RS': FROM/'route.rs', 'BODY_RS': T/f'{tag}.body', 'XRESOLVE_RS': T/'xresolve.rs', 'SHA_TABLE': json.dumps(C.LIBS)}.items():
        assert k in src
        src = src.replace(k, str(v))
    (T/f'{tag}.rs').write_text(src)
    run(RUSTC, '--edition', '2021', '-O', '--cfg', 'feature="apple-native"', '--check-cfg', 'cfg(feature,values(any()))',
        '--extern', f'glam={T}/libglam.rlib', '--extern', f'sky_world={T}/libsky_world.rlib', T/f'{tag}.rs', '-o', T/tag)


def swap(a, b):
    assert new.count(a) == 1, (new.count(a), a)
    return new.replace(a, b)


BAD = {
    'preheat left in applied': swap('let applied=applied-settled;', 'let applied=applied;'),
    'preheat not counted': swap('if kind!="F"{count+=1;} assert_eq!(proof.applied,count);\n                    settled', 'settled'),
    'sequence upload refused': swap('(sequence || uploads==0 && bytes==0)', '(uploads==0 && bytes==0)'),
    'empty sequence frame refused': swap('assert!(sequence || !state.trace.is_empty());', 'assert!(!state.trace.is_empty());'),
    'preheat proof of the day': swap('proof=targets.full_evidence(period,&kind,arm);\n                    if kind!="F"{count+=1;} assert_eq!(proof.applied', 'proof=targets.full_evidence(0,&kind,arm);\n                    if kind!="F"{count+=1;} assert_eq!(proof.applied'),
    'three preheats': swap('{4} else {0}', '{3} else {0}'),
}
tags = {'new': new, 'old': old, **{f'bad{i}': t for i, t in enumerate(BAD.values())}}
with ThreadPoolExecutor(3) as pool: list(pool.map(lambda x: build(*x), tags.items()))
N = [0]


def go(points, kind='D', arm='r1', read=0, tap='no', seq='1', warm=0, reps=1, period=0, ok=True, exe='new', empty=None, gate='F'):
    N[0] += 1
    name = f'r{N[0]:02}'
    env = dict(SKYARC_TEST_ID=name, SKYARC_TEST_ROOT=str(T/'runs'), SKYARC_POINTS=points, SKYARC_READ=str(read), SKYARC_WARM=str(warm), SKYARC_REPS=str(reps),
               SKYARC_LAB_GATE=gate, SKYARC_XFULL=kind, SKYARC_TAP=tap)
    if period is not None: env['SKYARC_PERIOD'] = str(period)
    if arm is not None: env['SKYARC_X_RESOLVE'] = arm
    if seq is not None: env['MAC_SEQUENCE'] = seq
    if empty: env['MOCK_EMPTY'] = str(empty)
    r = run(T/exe, ok=ok, env=env)
    if (T/'runs'/name).is_dir(): (T/'runs'/name/'log.txt').write_text(r.stderr)
    return T/'runs'/name, r


pts = lambda a, b: ','.join(map(str, range(a, b + 1)))
rows = lambda p, f: list(csv.DictReader(open(p/f)))
look = lambda *d, ok=True: run(sys.executable, '-B', HERE/'check.py', *[x for p in d for x in (p, p/'log.txt')], ok=ok).stdout
ARMS = [('F', 'base'), ('B', 'base'), ('C', 'base'), ('D', 'base'), ('D', 'r1'), ('D', 'r2'), ('N', 'base')]

full, r = go(pts(1, 690))
enc = [x.split(',') for x in r.stdout.splitlines() if x.startswith('ENCODE')]
assert len(enc) == 694 and len({x[2] for x in enc[:5]}) == 1 and [x[3] for x in enc] == ['false']*4 + ['true']*690
assert [int(x['applied']) for x in rows(full, 'switch.csv')] == list(range(1, 691))
ob = rows(full, 'observed.csv')
assert [int(x['serial']) for x in ob] == list(range(1, 691)) and any(int(x['uploads']) for x in ob)
look(full)
note('690-point timing: 4 proved preheats, 690 ordered rows, streaming allowed and reported')
real = {x['serial']: x for x in csv.DictReader(open(M/'runs/prep01/observed.csv')) if x['role'] == 'read'}
assert all(abs(float(ob[int(s) - 1][k]) - float(x[k])) < 5e-4 for s, x in real.items() for k in ('t', 'eye_x', 'eye_y', 'eye_z', 'px', 'py', 'pz'))
note(f'poses equal the GPU run prep01 at {",".join(real)}')
seq = lambda p: [l for l in (p/'log.txt').read_text().splitlines() if l.startswith('MAC_SEQ,')]
runs = {(a, p): go(pts(200, 240), *a, period=p)[0] for a in ARMS for p in (0, 1)}
for p in (0, 1):
    for a in ARMS[1:]: assert 'NOT' not in look(runs[ARMS[0], p], runs[a, p])
assert len({tuple(seq(d)) for d in runs.values()}) == 1
assert 'NOT a strict pair' in look(runs[ARMS[0], 0], runs[('D', 'r2'), 1], ok=False)
note('day and dusk: F pairs strictly with B, C, D-base, D-r1, D-r2 and N, MAC_SEQ lines are identical, mixed periods are refused')
one, _ = go(pts(211, 214), read=1)
three, _ = go(pts(211, 214), arm='r2', read=1, tap='yes', period=1)
look(one)
look(three)
assert not (one/'main').exists() and len(list(three.rglob('*.bgra'))) == 12
note('sequence reads, without and with taps')
gap, _ = go(pts(211, 220), empty=7)
assert 'no_facade_frames=1' in look(gap)
go('211,325', seq=None, warm=2, empty=3, ok=False)
note('a frame without facade passes in a sequence only')
WRONG = [dict(points='211,213'), dict(points='212,211'), dict(points='211'), dict(points='690,691'), dict(warm=1), dict(reps=2), dict(seq='yes'), dict(seq=''), dict(seq=None),
         dict(seq='0'), dict(tap='yes'), dict(arm=None), dict(arm='r3'), dict(kind='C'), dict(kind='N', arm='r2'), dict(kind='F', arm='r2'), dict(kind='X'),
         dict(period=None), dict(period=''), dict(period=2), dict(points='211,213', period=1), dict(gate='P1B')]
for kw in WRONG: go(ok=False, **{'points': '211,212', **kw})
note(f'{len(WRONG)} wrong requests refused')
pid = lambda r: re.sub(r'pid=\d+', '', r.stderr)
strip = lambda p, f: [{k: v for k, v in x.items() if k != 'cpu_ms'} for x in rows(p, f)]
for (kind, arm), period in ((a, p) for a in ARMS for p in (0, 1)):
    for kw in (dict(points='211,325,565', warm=2, reps=3), dict(points='211,325', read=1, warm=1), dict(points='325,565', read=1, warm=0, reps=2, tap='yes')):
        got = [go(kind=kind, arm=arm, period=period, seq=s, exe=e, **kw) for s, e in ((None, 'old'), (None, 'new'), ('0', 'new'))]
        for p, r in got[1:]:
            q, r0 = got[0]
            assert r.stdout == r0.stdout and pid(r) == pid(r0) and 'MAC_SEQ' not in r.stderr
            assert all(strip(p, f) == strip(q, f) for f in ('observed.csv', 'routes.csv', 'draws.csv', 'switch.csv'))
            assert sorted(str(x.relative_to(p)) for x in p.rglob('*')) == sorted(str(x.relative_to(q)) for x in q.rglob('*'))
note('fixed points: old and patched function agree in every arm and both periods, with timing, reads and taps')
# Each wrong version must fail in the host or in check.py.
for i, why in enumerate(BAD):
    hit = []
    for name, kw in (('timing', dict(points=pts(200, 240))), ('empty', dict(points=pts(211, 220), empty=7)), ('dusk', dict(points=pts(200, 240), period=1))):
        p, r = go(exe=f'bad{i}', ok=None, **kw)
        if r.returncode or run(sys.executable, '-B', HERE/'check.py', p, p/'log.txt', ok=None).returncode: hit.append(name)
    assert hit, f'NOT DETECTED: {why}'
    print(f'negative control "{why}": caught by {", ".join(hit)}')
print('cputest ok')
