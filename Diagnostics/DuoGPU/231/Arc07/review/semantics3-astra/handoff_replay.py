"""Production-file integrity and output protection. All output targets and any modified scripts live in fresh reviewer directories."""
from pathlib import Path
import tempfile,subprocess,sys,os,hashlib,json,shutil,difflib
R=Path(__file__).resolve().parent;D=R.parents[1];A=R/'frozen/A3';C=R/'frozen/C1'
assert __debug__
root=Path(tempfile.mkdtemp(prefix='handoff-',dir=R/'tmp'))
info={}
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def trees(p):
    return {q.relative_to(p).as_posix():(q.stat().st_mtime_ns,digest(q)) for q in p.rglob('*') if q.is_file()}
def rec(s):
    return s.replace(str(root),'PRIVATE').replace(str(R),'REVIEW')
def run(cmd):
    p=subprocess.run(cmd,cwd=root,text=True,capture_output=True)
    return {'rc':p.returncode,'summary':rec((p.stderr or p.stdout).strip().splitlines()[-1][:240])}
def py(script,*args):return run([sys.executable,'-B',str(script),*map(str,args)])
# Compare all frozen v3 differences to the already-hashed replies.
info['delta']={}
for stem,ext in (('wall_counterexamples','py'),('material_semantics_checker','py'),('verify_readonly','sh')):
    f=stem+'.'+ext
    cmd=['/usr/bin/diff','-u',str(D/'jobs/A3/reply'/f),str(A/f)]
    diff=subprocess.run(cmd,capture_output=True,cwd=root)
    assert diff.returncode==1 and diff.stdout.splitlines()[2:]==(A/(stem+'.diff')).read_bytes().splitlines()[2:]
    info['delta']['A3/'+f]=True
chunks=[]
for f in ['n02_candidate.py','wall_audit.py','test_n02.py']:
    prior=D/'jobs/C1/reply'/f
    chunks.append(b''.join(difflib.diff_bytes(difflib.unified_diff,prior.read_bytes().splitlines(keepends=True),(C/f).read_bytes().splitlines(keepends=True),('reply/'+f).encode(),('v3/'+f).encode())))
assert b''.join(chunks)==(C/'code_changes.diff').read_bytes()
info['delta']['C1/combined']=True
# Mock only the shell's A3_ROOT constant. The duplicate v3 scripts are byte-identical.
am=root/'A3'; v3=am/'v3';shutil.copytree(A,v3)
script=root/'verify_local.sh';s=(A/'verify_readonly.sh').read_text()
assert s.count(str(D/'jobs/A3'))==1
script.write_text(s.replace(str(D/'jobs/A3'),str(am)))
def verify(out):return run(['/bin/bash',str(script),'--out-dir',str(out)])
before=trees(v3)
info['A3_normal']=verify(root/'out_A3')
assert info['A3_normal']['rc']==0 and trees(v3)==before
freshA=root/'out_A3'
assert len(trees(freshA))==4
def norm(p):
    obj=json.loads(p.read_bytes())
    obj['d1_and_a1_b2_first_draft_analysis'].pop('page_capabilities_csv')
    return obj
for f in trees(freshA):
    if f=='checker_selftest.json':assert norm(freshA/f)==norm(A/f)
    else: assert digest(freshA/f)==digest(A/f)
info['A3_count']=4
# AC-4 invalid paths. No production path is ever used as an output argument.
alias=root/'alias';alias.symlink_to(am,target_is_directory=True)
nonempty=root/'preexisting';nonempty.mkdir();(nonempty/'kept').write_text('previous evidence')
paths={'inside':am/'v3/tmp/new','inner_via_symlink':alias/'v3/tmp/newlink','nonempty':nonempty,'lowercase_alias':root/'a3/v3/tmp/newcase'}
info['A3_paths']={}
for name,out in paths.items():
    if name=='lowercase_alias' and (not (root/'a3').exists() or not (root/'a3').samefile(am)):continue
    pre=out.exists()
    v=verify(out);v.update(created=not pre and out.exists(),output_count=len(trees(out)) if out.is_dir() else 0)
    info['A3_paths'][name]=v
assert (nonempty/'kept').read_text()=='previous evidence'
for k in ('inside','inner_via_symlink','nonempty'):assert info['A3_paths'][k]['rc']==2 and not info['A3_paths'][k]['created']
# Default no-argument verification leaves the copied C1 corpus intact.
before=trees(C)
info['C1_normal']={}
for f in ['test_n02.py','wall_audit.py']:
    v=py(C/f);assert v['rc']==0,v
    info['C1_normal'][f]=v
assert trees(C)==before
# Byte-compare separate, independently empty output paths.
counts={}
for stem in ('test_n02','wall_audit'):
    out=root/('fresh_'+stem)
    r=py(C/(stem+'.py'),'--out-dir',out)
    assert r['rc']==0,r
    counts[stem]=len(trees(out))
    for name in trees(out):assert (out/name).read_bytes()==(C/name).read_bytes(),name
assert counts=={'test_n02':11,'wall_audit':4}
info['C1_counts']=counts
# Repeat the source-directory and collision probes with disposable sandbox copies; preserve all fixtures.
info['C1_paths']={}
for stem,rel in [('test_n02','wall_27_cases.csv'),('n02_candidate','tmp/n02-daylight.metal'),('wall_audit','wall_windows.csv')]:
    for mode in ['self','external_nonempty']:
        local=root/(stem+'_'+mode);shutil.copytree(C,local)
        out=local if mode=='self' else root/('external_'+stem)
        target=out/rel;target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(b'previous evidence\n')
        before=digest(target)
        res=py(local/(stem+'.py'),'--out-dir',out)
        res.update(original_overwritten=before!=digest(target),matches_frozen_output=digest(target)==digest(C/rel),file=rel)
        info['C1_paths'][stem+'/'+mode]=res
print(json.dumps(info,indent=2))
