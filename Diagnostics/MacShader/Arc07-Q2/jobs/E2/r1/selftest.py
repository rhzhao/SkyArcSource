#!/usr/bin/env python3
"""CPU self-test for apply.py. No cargo, no GPU, no project build. TMPDIR must be the job's own."""
from pathlib import Path
import csv, hashlib, os, re, shutil, subprocess, sys, tempfile
J = Path(__file__).resolve().parent; M = J.parents[2]; HOST = M/'work/host'; REL = 'graphics/src/apple/review.rs'
assert Path(os.environ['TMPDIR']).resolve() == J/'tmp'
RUST = Path('./.local/rust')
RUSTC = RUST/'rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc'
GLAM = next((RUST/'cargo/registry/src').glob('*/glam-0.29.3/src/lib.rs'))
T = Path(tempfile.mkdtemp(prefix='self-', dir=J/'tmp')); before = hashlib.sha256((HOST/REL).read_bytes()).hexdigest()
def run(*a, ok=True, env=None):
    r = subprocess.run([str(x) for x in a], capture_output=True, text=True, env={**os.environ, **(env or {})})
    assert (r.returncode == 0) == ok, (a, r.returncode, r.stdout[-1500:], r.stderr[-3000:]); return r
def copy(name, edit=lambda s: s):
    d = T/name; (d/REL).parent.mkdir(parents=True); (d/REL).write_text(edit((HOST/REL).read_text())); return d
def apply(d, ok=True): return run(sys.executable, '-B', J/'apply.py', d, ok=ok)
def note(s): print('PASS', s, flush=True)

# 1. text: only insertions plus the relaxed gate; refusals leave the file alone
a = copy('plain'); apply(a); new = (a/REL).read_text(); old = (HOST/REL).read_text()
import difflib
d = list(difflib.unified_diff(old.splitlines(True), new.splitlines(True), 'a/'+REL, 'b/'+REL))
gone = [x for x in d if x[0] == '-' and not x.startswith('---')]
assert gone == ['-    assert!(warm >= 1 || capture);\n'], gone
(J/'sequence.patch').write_text(''.join(d))
keep = (a/REL).read_bytes(); apply(a, ok=False); assert (a/REL).read_bytes() == keep
apply(HOST, ok=False)
for n, f in [('missing', lambda s: s.replace('for rep in 0..(warm+reps) {', 'for rep in 0..reps {')),
             ('double', lambda s: s.replace('    assert!(warm >= 1 || capture);\n', '    assert!(warm >= 1 || capture);\n'*2))]:
    c = copy(n, f); keep = (c/REL).read_bytes(); apply(c, ok=False); assert (c/REL).read_bytes() == keep
# E1's real diff is not available yet: only unrelated edits around the anchors are simulated
e1 = copy('e1', lambda s: s.replace('        let mut flight=Session::new(10,true);\n        assert!(!flight.is_quad()',
     '        setup_passes(&d);\n        let mut flight=Session::new(10,true);\n        assert!(!flight.is_quad()')); apply(e1)
r = copy('back'); apply(r); run('/usr/bin/patch', '-R', '-p1', '-d', r, '-i', J/'sequence.patch'); assert (r/REL).read_text() == old
note('text: one line replaced, refusals leave files untouched, simulated neighbouring edit ok, patch -R restores bytes')

# 2. the gate function's own unit test
unit = new[new.index('\nfn sequence_ok('):]; (T/'unit.rs').write_text(unit + '\nfn main(){}\n')
run(RUSTC, '--edition', '2021', '--test', T/'unit.rs', '-o', T/'unit'); out = run(T/'unit').stdout; assert '1 passed' in out
note('rustc unit test sequence_gate')

# 3. run the real test function against a CPU mock
run(RUSTC, '--edition', '2021', '-O', '--crate-type', 'rlib', '--crate-name', 'glam', '--cfg', 'feature="std"', '--cap-lints', 'allow', GLAM, '-o', T/'libglam.rlib')
(T/'sky.rs').write_text('pub mod relief { pub fn floor(_: f64, _: f64) -> f64 { 0. } }')
run(RUSTC, '--edition', '2021', '--crate-type', 'rlib', '--crate-name', 'sky_world', T/'sky.rs', '-o', T/'libsky_world.rlib')
def build(tag, text):
    b = text[text.index('fn arc07_research231() {'):text.index('#[test]\nfn strict_labels_5')]
    if 'fn sequence_ok' in text: b += unit.split('#[test]')[0]
    (T/f'{tag}.body').write_text(b)
    src = (J/'mock.rs').read_text().replace('ROUTE_RS', str(HOST/'graphics/src/apple/route.rs')).replace('BODY_RS', str(T/f'{tag}.body'))
    (T/f'{tag}.rs').write_text(src)
    run(RUSTC, '--edition', '2021', '-O', '--cfg', 'feature="apple-native"', '--check-cfg', 'cfg(feature,values(any()))', '--extern', f'glam={T}/libglam.rlib', '--extern', f'sky_world={T}/libsky_world.rlib', T/f'{tag}.rs', '-o', T/tag)
build('new', new); build('old', old)
N = [0]
def go(points, read='0', seq='1', warm='0', reps='1', period='0', ok=True, exe='new'):
    N[0] += 1; name = f'r{N[0]:02}'; env = dict(SKYARC_TEST_ID=name, SKYARC_TEST_ROOT=str(T/'runs'), SKYARC_POINTS=points, SKYARC_READ=read,
        SKYARC_WARM=warm, SKYARC_REPS=reps, SKYARC_PERIOD=period, SKYARC_LAB_GATE='F', SKYARC_CONTROL='F')
    if seq is not None: env['MAC_SEQUENCE'] = seq
    r = run(T/exe, ok=ok, env=env); (T/'runs'/name/'log.txt').write_text(r.stderr); return T/'runs'/name, r
(T/'runs').mkdir(); os.environ.pop('MAC_SEQUENCE', None)
pts = lambda a, b: ','.join(map(str, range(a, b+1)))
rows = lambda p, f='observed.csv': list(csv.DictReader(open(p/f)))
full, r = go(pts(1, 690)); o = rows(full); enc = [x.split(',') for x in r.stdout.splitlines() if x.startswith('ENCODE')]
assert len(enc) == 694 and len({x[2] for x in enc[:5]}) == 1 and all(x[3] == 'false' for x in enc)
assert [int(x['serial']) for x in o] == list(range(1, 691)) and {x['role'] for x in o} == {'time'} and {x['rep'] for x in o} == {'0'}
assert all(float(q['px']) > float(p['px']) for p, q in zip(o, o[1:]))
for i, x in enumerate(o): assert abs(float(x['t']) - (i/30-2)) < 1e-5
assert r.stderr.count('MAC_SEQ_WARM,1,') == 4 and r.stderr.count('MAC_SEQ,') == 690
for f in ('routes.csv', 'draws.csv'): assert [int(x['serial']) for x in rows(full, f)] == list(range(1, 691))
note('690-point timing sequence: 4 unlogged preheats at pose 1, then 690 strictly ordered rows')
real = {x['serial']: x for x in csv.DictReader(open(M/'runs/prep01/observed.csv')) if x['role'] == 'read'}
for s, x in real.items():
    m = o[int(s)-1]
    for k in ('t', 'eye_x', 'eye_y', 'eye_z', 'px', 'py', 'pz'): assert abs(float(m[k])-float(x[k])) < 5e-4, (s, k, m[k], x[k])
note(f'poses equal the recorded GPU host run prep01 at {",".join(real)} (tolerance 0.0005)')
A, _ = go(pts(200, 260)); B, _ = go(pts(200, 260)); C, _ = go(pts(225, 260)); K = ('serial', 't', 'eye_x', 'eye_y', 'eye_z', 'px', 'py', 'pz')
key = lambda p: {x['serial']: tuple(x[k] for k in K) for x in rows(p)}
seq = lambda p: {l.split(',')[1]: l for l in (p/'log.txt').read_text().splitlines() if l.startswith('MAC_SEQ,')}
assert key(A) == key(B) and seq(A) == seq(B); assert all(key(A)[s] == v for s, v in key(C).items())
assert any(seq(A)[s] != v for s, v in seq(C).items())
note('same start pairs fully; other start pairs in pose, while the (toy) residency key exposes start dependence')
R, _ = go(pts(211, 213), read='1', period='1'); assert sorted(p.name for p in R.glob('*.bgra')) == ['211-0000.bgra', '212-0000.bgra', '213-0000.bgra']
assert {x['role'] for x in rows(R)} == {'read'} and {x['library'] for x in rows(R)} == {'3'}
note('readback and dusk')
CK = [sys.executable, '-B', J/'check_sequence.py']
run(*CK, A, A/'log.txt', B, B/'log.txt'); run(*CK, R, R/'log.txt')
assert 'residency differs' in run(*CK, A, A/'log.txt', C, C/'log.txt', ok=False).stdout
bad = T/'runs/bad'
def broken(fn):
    shutil.rmtree(bad, ignore_errors=True); shutil.copytree(A, bad); fn(bad); run(*CK, bad, bad/'log.txt', ok=False)
def swap(p): l = (p/'observed.csv').read_text().splitlines(True); l[5], l[6] = l[6], l[5]; (p/'observed.csv').write_text(''.join(l))
def drop(p): l = (p/'observed.csv').read_text().splitlines(True); del l[9]; (p/'observed.csv').write_text(''.join(l))
def pose(p):
    l = (p/'observed.csv').read_text().splitlines(); c = l[7].split(','); q = l[6].split(','); c[11:17] = q[11:17]; l[7] = ','.join(c); (p/'observed.csv').write_text('\n'.join(l)+'\n')
def warm(p): (p/'log.txt').write_text((p/'log.txt').read_text().replace('MAC_SEQ_WARM,200,3', 'X'))
def draws(p): (p/'draws.csv').write_text(''.join(x for x in (p/'draws.csv').read_text().splitlines(True) if not x.startswith('230,')))
for f in (swap, drop, pose, warm): broken(f)
shutil.rmtree(bad); shutil.copytree(A, bad); draws(bad)
assert 'no_facade_frames=1' in run(*CK, bad, bad/'log.txt').stdout and 'draw ranges differs at 1' in run(*CK, A, A/'log.txt', bad, bad/'log.txt', ok=False).stdout
note('checker accepts good runs, rejects swapped/missing/frozen pose/missing preheat, reports missing draws when paired')
for kw in (dict(points='211,213'), dict(points='212,211'), dict(points='211'), dict(points='690,691'), dict(points='211,212', warm='1'),
           dict(points='211,212', reps='2'), dict(points='211,212', seq='yes'), dict(points='211,212', seq=None), dict(points='211,212', seq='0')):
    go(ok=False, **kw)
note('negative gates: gap, reverse, single, range, warm, reps, bad flag, timing without warm when mode is off')
strip = lambda p, f: [{k: v for k, v in x.items() if k not in ('cpu_ms',)} for x in rows(p, f)]
for kw in (dict(points='211,325,565', warm='1', reps='4'), dict(points='211,325', read='1', warm='1'), dict(points='325,565', read='1', warm='0', reps='2')):
    p, a1 = go(seq=None, **kw); q, b1 = go(seq=None, exe='old', **kw); z, c1 = go(seq='0', **kw)
    assert a1.stdout == b1.stdout == c1.stdout and 'MAC_SEQ' not in a1.stderr
    for f in ('observed.csv', 'routes.csv', 'draws.csv'): assert strip(p, f) == strip(q, f) == strip(z, f)
    assert sorted(x.name for x in p.iterdir()) == sorted(x.name for x in q.iterdir())
note('fixed-point mode unchanged: old and patched function give identical encodes, rows and files')
# 4. with E1's actual patch, when it is present: E1 first, then E2
E1 = M/'jobs/E1/r1/apply.py'
if E1.exists():
    c = T/'e1real'; run('/bin/cp', '-cR', HOST, c); run(sys.executable, '-B', E1, c); mid = (c/REL).read_text(); apply(c); both = (c/REL).read_text()
    build('combo', both); p, r1 = go(pts(211, 240), exe='combo'); m = rows(p, 'multi.csv')
    assert len(m) == 30*22 and [int(x['serial']) for x in m[::22]] == list(range(211, 241)) and {x['role'] for x in m} == {'time'}
    assert r1.stdout.count('ENCODE') == 34; run(*CK, p, p/'log.txt')
    run('/usr/bin/patch', '-R', '-p1', '-d', c, '-i', J/'sequence.patch'); assert (c/REL).read_text() == mid
    note(f'real E1 {hashlib.sha256(E1.read_bytes()).hexdigest()[:12]} then E2: patches, compiles and runs in the mock, preheat absent from multi.csv, patch -R restores E1; review.rs {hashlib.sha256(both.encode()).hexdigest()}')
assert hashlib.sha256((HOST/REL).read_bytes()).hexdigest() == before
note(f'host review.rs untouched {before}'); print('patched sha256', hashlib.sha256(new.encode()).hexdigest())
