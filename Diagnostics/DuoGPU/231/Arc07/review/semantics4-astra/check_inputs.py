"""Independent v4 archive check. Reads all inputs and old anchors. No original writes."""
from pathlib import Path
from collections import Counter
import sys, hashlib, json, subprocess, difflib, os
assert __debug__ and sys.dont_write_bytecode
R=Path(__file__).resolve().parent
D=R.parents[1]; J=D/'jobs'; REV=D/'review'
assert Path(os.environ['TMPDIR']).resolve().is_relative_to(R)
pins={}; counts={}; delta={}; original={}
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def remember(p,expected=None):
    p=p.absolute()
    if p not in pins:
        assert p.is_file() and not p.is_symlink(),p
        pins[p]=digest(p)
    if expected is not None: assert pins[p]==expected,(p,pins[p],expected)
def manifest(p):
    remember(p)
    seen=set()
    for line in p.read_text().splitlines():
        h,k=line.split('  ',1)
        path=p.parent/k
        assert path not in seen,path
        remember(path,h)
        seen.add(path)
    counts[p.relative_to(D).as_posix()]=len(seen)
    return seen
for rev in ('semantics2-astra','semantics3-astra'):
    for name in ('review.sha256','artifacts.sha256','input-lock.sha256'):
        p=REV/rev/name
        if p.is_file():manifest(p)
assert pins[REV/'semantics3-astra/input-lock.sha256']=='905990f648fdab5a188797b5f75e7a73996ceb3b5270c632f2ba77fe31d31860'
assert pins[REV/'semantics3-astra/report.md']=='be258e8dc10e0ee340650c8f49e969c16aeb2ecd2fdcc244784a9d0129e609e4'
for job,first in (('A3','sha256.txt'),('C1','SHA256SUMS')):
    manifest(J/job/first)
    for rev in ('reply','v3','v4'):
        src=J/job/rev
        listed=set()
        for key in ('inputs','code','outputs'):
            p=src/(key+'.sha256')
            declared=manifest(p);listed.add(p)
            if key!='inputs':
                assert all(x.is_relative_to(src) for x in declared)
                assert not declared&listed
                listed.update(declared)
        found={p for p in src.rglob('*') if p.is_file()}
        assert listed==found,(listed^found)
        original[f'{job}/{rev}']={'files':len(listed),'report_sha256':pins[src/'report.md']}
    for p in (J/job).rglob('*'):
        if p.is_file():remember(p)
for suffix in ('material_semantics_checker.py','wall_counterexamples.py','verify_readonly.sh'):
    before=J/'A3/v3'/suffix; after=J/'A3/v4'/suffix
    proc=subprocess.run(['/usr/bin/diff','-u',before,after],capture_output=True)
    assert proc.returncode==1 and proc.stdout.splitlines()[2:]==after.with_suffix('.diff').read_bytes().splitlines()[2:]
    delta[suffix]='all hunks exact'
chunks=[]
for suffix in ('n02_candidate.py','wall_audit.py','test_n02.py'):
    before=J/'C1/v3'/suffix; after=J/'C1/v4'/suffix
    chunks.append(b''.join(difflib.diff_bytes(difflib.unified_diff,before.read_bytes().splitlines(keepends=True),after.read_bytes().splitlines(keepends=True),('v3/'+suffix).encode(),('v4/'+suffix).encode())))
assert b''.join(chunks)==(J/'C1/v4/code_changes.diff').read_bytes()
delta['C1/code_changes.diff']='all files exact'
equiv={}
for pat in ('tmp/*.metal','n02*.diff'):
    ls=list((J/'C1/v4').glob(pat))
    assert len(ls)==4
    for file in ls:
        f=file.relative_to(J/'C1/v4')
        assert all(pins[J/'C1'/v/f]==pins[file] for v in ('','reply','v3'))
        equiv[str(f)]=pins[file]
for f in ['wall27_counterexamples.csv','page_capabilities.csv']:
    print('A3 v3 vs v4',f,'same' if pins[J/'A3/v3'/f]==pins[J/'A3/v4'/f] else 'different')
for p in [D/'BRIEF.md', D/'plan.md']:remember(p)
lines=''.join(f'{pins[p]}  {p}\n' for p in sorted(pins))
lock=R/'input-lock.sha256'
if sys.argv[1:]==['--initialize']:
    with lock.open('x') as f:f.write(lines)
assert lock.read_text()==lines
print(json.dumps({'total_locked_paths':len(pins),'lock_sha256':digest(lock),'manifest_counts':counts,'revisions':original,'delta':delta,'C1_v1_to_v4_identical':equiv},indent=2))
