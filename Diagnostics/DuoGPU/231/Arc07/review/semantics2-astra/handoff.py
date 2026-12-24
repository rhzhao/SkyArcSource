"""Verify reply deltas and test output guards only on isolated temporary copies."""
import hashlib, sys, tempfile, subprocess, shutil, json,re
from pathlib import Path
R=Path(__file__).resolve().parent
D=R.parents[1]
base=Path(tempfile.mkdtemp(prefix='handoff-',dir=R/'tmp'))
results={'scratch':str(base.relative_to(R)),'delta_exact':{}}
def norm(patch):
    return [s for s in patch.splitlines() if not s.startswith(('--- ','+++ '))]
def rawdiff(job,file):
    r=subprocess.run(['/usr/bin/diff','-u',str(D/'jobs'/job/file),str(R/'frozen'/job/file)],capture_output=True)
    assert r.returncode==1
    return norm(r.stdout.decode())
for s in ('material_semantics_checker','wall_counterexamples'):
    results['delta_exact']['A3/'+s]=norm((R/f'frozen/A3/{s}.diff').read_text())==rawdiff('A3',s+'.py')
results['delta_exact']['C1/combined']=norm((R/'frozen/C1/code_changes.diff').read_text())==sum([rawdiff('C1',p) for p in ('n02_candidate.py','wall_audit.py','test_n02.py')],[])
assert all(results['delta_exact'].values())
# The copy below only changes the two literal directory constants to avoid targeting an original.
mock=base/'A3'; mock.mkdir()
a3=(R/'frozen/A3/verify_readonly.sh').read_text()
mock_script=mock/'verify_mock.sh'
mock_script.write_text(a3.replace(str(D/'jobs/A3'),str(mock)))
bad_dir=mock/'reject_this'
test=subprocess.run(['/bin/bash',str(mock_script),'--out-dir',str(bad_dir)],capture_output=True,text=True,cwd=base)
results['invalid_directory_A3']={'rc':test.returncode,'directory_created_after_rejection':bad_dir.is_dir()}
c=base/'C1'
shutil.copytree(R/'frozen/C1',c)
p=c/'wall_27_cases.csv'
p.write_text('existing evidence placeholder\n')
t=subprocess.run([sys.executable,'-B',str(c/'test_n02.py'),'--out-dir',str(c)],capture_output=True,text=True,cwd=c)
results['C1_self_output_copy_only']={'rc':t.returncode,'old_content_overwritten':p.read_text()!='existing evidence placeholder\n'}
# Correct data catalog matched individually. CLI passes on an untampered copy with no writes.
subprocess.run([sys.executable,'-B',str(R/'frozen/C1/test_n02.py')],cwd=base,capture_output=True,check=True)
for job in ('A3','C1'):
    files=[x for x in (R/'frozen'/job).rglob('*') if x.is_file()]
    assert all(x.read_bytes()==(D/'jobs'/job/'reply'/x.relative_to(R/'frozen'/job)).read_bytes() for x in files)
    results['same_'+job]=len(files)
print(json.dumps(results,indent=2))
