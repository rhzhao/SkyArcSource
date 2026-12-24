#!/usr/bin/env python3
"""Text and checker cases. Python only: no rustc, no cargo, no GPU. Takes seconds. Writes in tmp/ of this job."""
from pathlib import Path
import csv, hashlib, importlib.util, json, shutil, subprocess, sys
HERE = Path(__file__).resolve().parent
M = HERE.parents[2]
sys.path.insert(0, str(HERE))
import apply as A, check as C
T = HERE/'tmp/offline'
FROM = M/'work/x1fix'
FILES = (A.REVIEW, A.SCENE, A.SRC + 'session.rs')
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
before = {f: sha(FROM/f) for f in FILES}
shutil.rmtree(T, ignore_errors=True)
T.mkdir(parents=True)


def note(s): print('PASS', s)


def copy(name, **edits):
    d = T/name
    for f in FILES:
        (d/f).parent.mkdir(parents=True, exist_ok=True)
        t = (FROM/f).read_text()
        for a, b in edits.get(Path(f).stem, []):
            assert t.count(a) == 1, (name, t.count(a), a)
            t = t.replace(a, b)
        (d/f).write_text(t)
    return d


def run(d, x2=False, *more, ok=True, why=''):
    extra = ['--x2', sha(d/A.REVIEW), sha(d/A.SCENE)] if x2 is True else (x2 or [])
    old = [sha(d/f) for f in FILES] if (d/A.REVIEW).exists() else None
    p = subprocess.run([sys.executable, '-B', HERE/'apply.py', d, *extra, *more], capture_output=True, text=True)
    assert (p.returncode == 0) == ok, (d.name, p.stdout, p.stderr)
    if not ok:
        assert why in p.stderr, (d.name, p.stderr)
        assert old is None or old == [sha(d/f) for f in FILES], 'refused, but a file changed'
    return p


# 1. The frozen x1fix: only insertions, plus three changed lines.
d = copy('x1fix')
out = json.loads(run(d).stdout)
new, old = (d/A.REVIEW).read_text(), (FROM/A.REVIEW).read_text()
patch = (HERE/'x1.patch').read_text() if (HERE/'x1.patch').exists() else None
if patch: assert hashlib.sha256(patch.encode()).hexdigest() == out['diff_sha256'], 'x1.patch is stale'
gone = [l for l in __import__('difflib').ndiff(old.splitlines(), new.splitlines()) if l.startswith('- ')]
assert [g[2:].strip() for g in gone] == [
    'assert!(capture || warm >= 2,"timing needs SKYARC_WARM of at least 2");', 'assert!(!state.trace.is_empty());',
    'assert!(uploads==0 && bytes==0 && blits==0,'], gone
assert all((d/f).read_bytes() == (FROM/f).read_bytes() for f in FILES[1:])
run(d, ok=False, why='expected 1e6af628')
run(d, True, ok=False, why='applied before')
note('x1fix: three lines replaced, the rest inserted, scene.rs untouched, second run refused')

# 2. A later X host. These edits imitate a dual-period host with one more resolve arm. The real x2 does not exist yet.
later = dict(review=[('assert!(period==0 && (!taps || capture));', 'assert!(period<=1 && (!taps || capture));'),
                     ('        targets.setup_full(&d,&s,&kind,arm);\n', '        eprintln!("period {period}");\n        targets.setup_full(&d,&s,&kind,arm);\n')],
             scene=[('            "r1"=>(Some("x2_resolve60_r1"),X_R1_SHA231),\n', '            "r1"=>(Some("x2_resolve60_r1"),X_R1_SHA231),\n            "r2"=>(Some("x2_resolve60_r2"),X_R2_SHA231),\n')])
d = copy('later', **later)
run(d, ok=False, why='expected 1e6af628')
run(d, ['--x2', '0'*64, sha(d/A.SCENE)], ok=False, why='expected 0000')
run(d, True)
t = (d/A.REVIEW).read_text()
assert 'assert!(period<=1 && (!taps || capture));' in t
added = lambda a, b: [l for l in __import__('difflib').ndiff(a.splitlines(), b.splitlines()) if l[:2] in ('+ ', '- ')]
assert added(copy('later-base', **later).joinpath(A.REVIEW).read_text(), t) == added(old, new)
note('simulated x2: refused without its own digests, then receives exactly the same edit')

# 3. Everything the insertion depends on.
fn = 'pub(super) fn full_evidence(&self,kind:&str,arm:&str)->XEvidence231<\'_>{'
cases = {
    'evidence signature': (dict(scene=[(fn, fn.replace('arm:&str', 'arm:&str,period:u8'))]), 'signature found 0'),
    'evidence call': (dict(review=[('targets.full_evidence(&kind,arm)', 'targets.full_evidence(&kind,arm,period)')]), 'relied-on line found 0'),
    'arm231 signature': (dict(scene=[('pub(super) fn arm231(mode:&str,capture:bool) {', 'pub(super) fn arm231(mode:&str,capture:bool,x:u8) {')]), 'signature found 0'),
    'counter moved': (dict(scene=[('x.count.set(x.count.get()+1);', 'x.count.set(x.count.get()+2);')]), 'signature found 0'),
    'uploaded type': (dict(scene=[('fn uploaded(&self) -> (u32, u64)', 'fn uploaded(&self) -> (u64, u64)')]), 'signature found 0'),
    'loop changed': (dict(review=[('for rep in 0..(warm+reps) {', 'for rep in 0..reps {')]), 'anchor found 0'),
    'loop twice': (dict(review=[('        let mut count=0u32;\n', '        let mut count=0u32;\n        let mut count=0u32;\n')]), 'anchor found 2'),
    'gate reworded': (dict(review=[('assert!(capture || warm >= 2,', 'assert!(capture || warm >= 3,')]), 'anchor found 0'),
    'order': (dict(review=[('                    let begin=Instant::now();\n                    let cmd=q.new_command_buffer();\n                    s.encode(&d,cmd,&targets,&v,Some(&flight),true);\n                    let elapsed=begin.elapsed().as_secs_f64()*1000.;\n                    let read=(capture && rep>=warm).then(',
                            '                    let cmd=q.new_command_buffer();\n                    s.encode(&d,cmd,&targets,&v,Some(&flight),true);\n                    let begin=Instant::now();\n                    let elapsed=begin.elapsed().as_secs_f64()*1000.;\n                    let read=(capture && rep>=warm).then(')]), 'out of order'),
    'name taken': (dict(review=[('        let mut count=0u32;\n', '        let mut count=0u32;\n        let settled=1;\n')]), 'shadow'),
    'other sequence': (dict(review=[('        let mut count=0u32;\n', '        let mut count=0u32; // MAC_SEQUENCE\n')]), 'applied before'),
}
for name, (edits, why) in cases.items():
    run(copy('bad-' + name.replace(' ', '-'), **edits), True, ok=False, why=why)
note(f'{len(cases)} changed hosts refused with their digests supplied, no byte written')
for p in ('host', 'host2', 'host3', 'x1', 'x1fix', 'xref'):
    assert not (M/'work'/p).exists() or subprocess.run([sys.executable, '-B', HERE/'apply.py', M/'work'/p], capture_output=True, text=True).stderr.startswith('refusing'), p
d = copy('linked')
(d/A.REVIEW).unlink()
(d/A.REVIEW).symlink_to(FROM/A.REVIEW)
p = subprocess.run([sys.executable, '-B', HERE/'apply.py', d], capture_output=True, text=True)
assert p.returncode and 'not a private regular file' in p.stderr
note('frozen trees and a linked file refused')

# 4. check.py on synthetic runs. Pictures are sparse files of the right size.
GOOD = {'F': ('none', 'F'*64, 'none'), 'B': ('none', C.X2, 'none'), 'C': ('none', C.X2, 'none'), 'D': ('r1', C.X2, C.KNOWN['r1']), 'N': ('base', C.X2, C.X2)}
def make(name, kind='D', n=6, start=211, read=0, raw=False, arm=None):
    d = T/name
    d.mkdir()
    a, src, dig = GOOD[kind]
    if arm: a, dig = arm, C.KNOWN[arm]
    ids, role = range(start, start + n), 'read' if read else 'time'
    ob = [dict(serial=s, t=(s-1)/30-2, rep=0, role=role, library=2, sha='F'*64, planar='true', uploads=3*(s % 4 == 0), charged=64*(s % 4 == 0), eye_x=s, eye_y=0, eye_z=0,
               px=7*s, py=0, pz=0, gpu_start=s, gpu_end=s+.5, heat=0, heat_before=0, read_blits=read) for s in ids]
    sw = [dict(serial=s, rep=0, role=role, variant=kind, aux=str(kind in 'CDN').lower(), resolve=str(kind in 'DN').lower(), mask=str(kind in 'CD').lower(),
               applied=0 if kind == 'F' else i + 1 + 4*raw, src=src, resolve_arm=a, resolve_sha=dig) for i, s in enumerate(ids)]
    ro = [dict(serial=s, rep=0, role=role, pages=22, active_draws=0, switches=0) for s in ids]
    dr = [dict(serial=s, rep=0, page=1, first_index=0, end_index=3, index_bytes=4, alternate=0) for s in ids if s != start + 2]
    for f, r in (('observed', ob), ('switch', sw), ('routes', ro), ('draws', dr)):
        with open(d/(f + '.csv'), 'w', newline='') as o:
            w = csv.DictWriter(o, r[0])
            w.writeheader()
            w.writerows(r)
    for sub, size in [('.', C.FULL)]*(read > 0) + [('main', C.FULL), ('planar', C.PLANAR)]*(read == 3):
        (d/sub).mkdir(exist_ok=True)
        for s in ids:
            with open(d/sub/f'{s:02d}-0000.bgra', 'wb') as o: o.truncate(size)
    log = [] if kind == 'F' else [f'xresolve kind={kind} resolve={a} sha={dig if a != "none" else src} store={src}']
    for i in range(4):
        log += [f'MAC_SEQ_WARM,{start},{i},{5*(i == 0)},{9*(i == 0)}', f'MAC_SEQ_X,{start},{i},{kind},{0 if kind == "F" else i + 1},' + ('none,none,none' if kind == 'F' else f'{a},{src},{dig}')]
    log += [f'MAC_SEQ,{s},{2+4*(s-1)},9,00000000000000aa' for s in ids]
    (d/'log.txt').write_text('\n'.join(log) + '\n')
    return d


def look(*ds):
    p = subprocess.run([sys.executable, '-B', HERE/'check.py', *[x for d in ds for x in (d, d/'log.txt')]], capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


f = make('F', 'F')
for k in 'BCDN':
    c, o = look(f, make(k, k))
    assert c == 0 and o.count(' ok') == 4 and 'no_facade_frames=1' in o, o
assert look(f, make('D-base', 'D', arm='base'))[0] == 0
for n in (1, 3): assert look(make(f'read{n}', read=n))[0] == 0
def change(name, file, a, b, **k):
    d = make('fault-' + name, **k)
    t = (d/file).read_text()
    assert a in t, name
    (d/file).write_text(t.replace(a, b, 1))
    return d
faults = {
    'preheat counted in the file': (make('raw', raw=True), 'applied'),
    'preheat proof missing': (change('px', 'log.txt', 'MAC_SEQ_X,211,3', 'gone'), 'preheat proof'),
    'preheat missing': (change('pw', 'log.txt', 'MAC_SEQ_WARM,211,3', 'gone'), 'preheat'),
    'preheat of another arm': (change('pa', 'log.txt', ',D,2,r1', ',D,2,base'), 'preheat proof'),
    'arm does not match digest': (change('ad', 'switch.csv', ',r1,', ',base,'), 'mixed arms'),
    'other library compiled': (change('lib', 'log.txt', 'sha=106c', 'sha=206c'), 'compiled library'),
    'arm for C': (change('c', 'switch.csv', ',C,', ',D,', kind='C'), 'mixed arms'),
    'picture missing': (make('pm', read=1), 'pictures in .'),
    'tap missing': (make('tm', read=3), 'pictures in planar'),
    'picture in timing': (make('pt'), 'pictures in .'),
}
(faults['picture missing'][0]/'213-0000.bgra').unlink()
(faults['tap missing'][0]/'planar/213-0000.bgra').unlink()
(faults['picture in timing'][0]/'213-0000.bgra').write_bytes(b'')
for name, (d, why) in faults.items():
    c, o = look(d)
    assert c == 1 and why in o, (name, c, o)
c, o = look(f, make('late', start=212))
assert c == 1 and 'NOT a strict pair' in o
note(f'check.py: F with B, C, D, N, both D arms, 1 and 3 reads accepted. {len(faults)} faults and a different start refused')
assert before == {f: sha(FROM/f) for f in FILES}
shutil.rmtree(T)
print('work/x1fix unchanged, patched review.rs', out['output'][A.REVIEW])
