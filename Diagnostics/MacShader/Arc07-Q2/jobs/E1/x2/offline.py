#!/usr/bin/env python3
"""Text and checker cases. Python only: no rustc, no cargo, no GPU. Takes seconds. Writes in tmp/ of this job."""
from pathlib import Path
import csv, difflib, hashlib, importlib.util, json, shutil, subprocess, sys
HERE = Path(__file__).resolve().parent
M = HERE.parents[2]
sys.path.insert(0, str(HERE))
import apply as A, check as C
assert A.LIBS == C.LIBS
T = HERE/'tmp/offline'
FROM = M/'work/x2'
FILES = tuple(A.X2)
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


def run(d, *more, ok=True, why=''):
    old = [sha(d/f) for f in FILES]
    p = subprocess.run([sys.executable, '-B', HERE/'apply.py', d, *more], capture_output=True, text=True)
    assert (p.returncode == 0) == ok, (d.name, p.stdout, p.stderr)
    if not ok:
        assert why in p.stderr, (d.name, p.stderr)
        assert old == [sha(d/f) for f in FILES], 'refused, but a file changed'
    return p


# 1. The real x2: only insertions, plus three changed lines.
d = copy('x2')
assert json.loads(run(d, '--check').stdout)['written'] is False and sha(d/A.REVIEW) == A.X2[A.REVIEW]
out = json.loads(run(d).stdout)
new, old = (d/A.REVIEW).read_text(), (FROM/A.REVIEW).read_text()
assert out == json.loads((HERE/'output.json').read_text()) | {'written': True}, 'output.json is stale'
assert hashlib.sha256((HERE/'x2.patch').read_bytes()).hexdigest() == out['diff_sha256'], 'x2.patch is stale'
delta = lambda a, b: [l for l in difflib.ndiff(a.splitlines(), b.splitlines()) if l[:2] in ('+ ', '- ')]
gone = [l for l in delta(old, new) if l.startswith('- ')]
assert [g[2:].strip() for g in gone] == [
    'assert!(capture || warm >= 2,"timing needs SKYARC_WARM of at least 2");', 'assert!(!state.trace.is_empty());',
    'assert!(uploads==0 && bytes==0 && blits==0,'], gone
assert all((d/f).read_bytes() == (FROM/f).read_bytes() for f in FILES[1:])
run(d, ok=False, why='expected ' + A.X2[A.REVIEW])
note('x2: three lines replaced, the rest inserted, all other files untouched, second run refused')

# 2. The same edit as the delivered x1fix patch, except for the period argument.
first = [l[0] + ' ' + l[1:] for l in (M/'jobs/E1/x/x1.patch').read_text().splitlines() if l[:1] in '+-' and l[:3] not in ('+++', '---')]
mine = [l[0] + ' ' + l[1:] for l in (HERE/'x2.patch').read_text().splitlines() if l[:1] in '+-' and l[:3] not in ('+++', '---')]
assert len(first) == len(mine)
assert [(a.strip(), b.strip()) for a, b in zip(first, mine) if a != b] == [
    ('+                     let proof=targets.full_evidence(&kind,arm);', '+                     let proof=targets.full_evidence(period,&kind,arm);')]
note('equal to jobs/E1/x/x1.patch apart from the period argument')

# 3. Everything the insertion depends on.
fn = 'pub(super) fn full_evidence(&self,period:u8,kind:&str,arm:&str)->XEvidence231<\'_>{'
cases = {
    'evidence signature': (dict(scene=[(fn, fn.replace('period:u8,', ''))]), 'signature found 0'),
    'evidence call': (dict(review=[('targets.full_evidence(period,&kind,arm)', 'targets.full_evidence(0,&kind,arm)')]), 'relied-on line found 0'),
    'setup call': (dict(review=[('targets.setup_full(&d,&s,period,&kind,arm)', 'targets.setup_full(&d,&s,0,&kind,arm)')]), 'relied-on line found 0'),
    'implied period': (dict(review=[('v=>panic!("SKYARC_PERIOD refused: {v:?}")', '_=>0')]), 'relied-on line found 0'),
    'period not compared': (dict(scene=[('        assert_eq!(x.period,period);\n', '')]), 'signature found 0'),
    'dusk owner': (dict(scene=[('1=>self.clear_dusk.as_ref()', '1=>self.daylight.as_ref()')]), 'signature found 0'),
    'period not drawn': (dict(scene=[('&& v.period==x.period &&', '&&')]), 'signature found 0'),
    'log without period': (dict(pipeline=[('store={store_sha} period={}"', 'store={store_sha}"')]), 'signature found 0'),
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
    d = copy('bad-' + name.replace(' ', '-'), **edits)
    run(d, ok=False, why='sha256 is')
    # The digest alone refuses these. The anchors and signatures must refuse them too.
    try:
        A.signatures({n: (d/n).read_text() for n in A.SIGNATURES})
        A.patch((d/A.REVIEW).read_text())
    except SystemExit as e: assert why in str(e), (name, e)
    else: raise AssertionError(f'accepted: {name}')
note(f'{len(cases)} changed hosts refused by digest and again by anchor or signature, no byte written')
for name in FILES:
    d = copy('one-byte')
    (d/name).write_bytes((d/name).read_bytes() + b'\n')
    run(d, ok=False, why=f'{name}: sha256 is')
    shutil.rmtree(d)
note(f'one extra byte in any of the {len(FILES)} pinned files refused')
for p in ('host', 'host2', 'host3', 'x1', 'x1fix', 'x2', 'x3', 'xref'):
    assert not (M/'work'/p).exists() or subprocess.run([sys.executable, '-B', HERE/'apply.py', M/'work'/p], capture_output=True, text=True).stderr.startswith('refusing'), p
d = copy('linked')
(d/A.REVIEW).unlink()
(d/A.REVIEW).symlink_to(FROM/A.REVIEW)
p = subprocess.run([sys.executable, '-B', HERE/'apply.py', d], capture_output=True, text=True)
assert p.returncode and 'not a private regular file' in p.stderr
note('frozen trees and a linked file refused')

# 4. check.py on synthetic runs. Pictures are sparse files of the right size.
GOOD = {'F': 'none', 'B': 'none', 'C': 'none', 'D': 'r1', 'N': 'base'}
def make(name, kind='D', n=6, start=211, read=0, raw=False, arm=None, period=0):
    d = T/name
    d.mkdir()
    a = arm or GOOD[kind]
    src, dig = 'F'*64 if kind == 'F' else C.LIBS[period][0], C.digest_of(period, a)
    ids, role = range(start, start + n), 'read' if read else 'time'
    ob = [dict(serial=s, t=(s-1)/30-2, rep=0, role=role, library=2 + period, sha='F'*64, planar='true', uploads=3*(s % 4 == 0), charged=64*(s % 4 == 0), eye_x=s, eye_y=0, eye_z=0,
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
    log = [] if kind == 'F' else [f'xresolve kind={kind} resolve={a} sha={dig if a != "none" else src} store={src} period={C.PERIODS[period]}']
    for i in range(4):
        log += [f'MAC_SEQ_WARM,{start},{i},{5*(i == 0)},{9*(i == 0)}', f'MAC_SEQ_X,{start},{i},{kind},{0 if kind == "F" else i + 1},' + ('none,none,none' if kind == 'F' else f'{a},{src},{dig}')]
    log += [f'MAC_SEQ,{s},{2+4*(s-1)},9,00000000000000aa' for s in ids]
    (d/'log.txt').write_text('\n'.join(log) + '\n')
    return d


def look(*ds):
    p = subprocess.run([sys.executable, '-B', HERE/'check.py', *[x for d in ds for x in (d, d/'log.txt')]], capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


f = make('F', 'F')
dusk = make('F-dusk', 'F', period=1)
for period, ref in enumerate((f, dusk)):
    for k, arm in (('B', None), ('C', None), ('N', None), ('D', 'base'), ('D', 'r1'), ('D', 'r2')):
        c, o = look(ref, make(f'{k}-{arm}-{period}', k, arm=arm, period=period))
        assert c == 0 and o.count(' ok') == 4 and 'no_facade_frames=1' in o and C.PERIODS[period] in o, o
for n in (1, 3): assert look(make(f'read{n}', read=n))[0] == 0
def change(name, file, a, b, count=1, **k):
    d = make('fault-' + name, **k)
    t = (d/file).read_text()
    assert a in t, name
    (d/file).write_text(t.replace(a, b, count))
    return d
faults = {
    'preheat counted in the file': (make('raw', raw=True), 'applied'),
    'preheat proof missing': (change('px', 'log.txt', 'MAC_SEQ_X,211,3', 'gone'), 'preheat proof'),
    'preheat missing': (change('pw', 'log.txt', 'MAC_SEQ_WARM,211,3', 'gone'), 'preheat'),
    'preheat of another arm': (change('pa', 'log.txt', ',D,2,r1', ',D,2,base'), 'preheat proof'),
    'arm does not match digest': (change('ad', 'switch.csv', ',r1,', ',base,'), 'mixed arms'),
    'other library compiled': (change('lib', 'log.txt', 'sha=106c', 'sha=206c'), 'compiled library'),
    'day resolve in dusk': (change('dr', 'switch.csv', C.LIBS[1][1], C.LIBS[0][1], count=-1, period=1), 'resolve digest'),
    'day store in dusk': (change('ds', 'switch.csv', C.LIBS[1][0], C.LIBS[0][0], count=-1, period=1), 'store digest'),
    'dusk frames with a day arm': (change('dl', 'observed.csv', ',time,2,', ',time,3,', count=-1), 'resolve digest'),
    'period of the log': (change('pl', 'log.txt', 'period=clear_dusk', 'period=daylight', period=1), 'compiled library'),
    'log without a period': (change('pn', 'log.txt', ' period=daylight', ''), 'compiled library'),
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
c, o = look(f, make('other-period', period=1))
assert c == 1 and 'NOT a strict pair' in o and 'library differs' in o
note(f'check.py: in both periods F with B, C, N and three D arms, 1 and 3 reads accepted. {len(faults)} faults, a different start and a mixed period refused')
assert before == {f: sha(FROM/f) for f in FILES}
shutil.rmtree(T)
print('work/x2 unchanged, patched review.rs', out['output'][A.REVIEW])
