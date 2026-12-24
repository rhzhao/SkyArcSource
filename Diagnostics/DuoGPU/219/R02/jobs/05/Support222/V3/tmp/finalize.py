from pathlib import Path
from hashlib import sha256
import difflib,json,os,subprocess,tempfile
B=Path(os.environ['B'])
P=Path(os.environ['P'])
C=Path(os.environ['C'])
K=Path(os.environ['K'])
I=Path(os.environ['I'])
D=Path(os.environ['D'])
def sha(path):return sha256(path.read_bytes()).hexdigest()
def writer(name,items):
    (B/name).write_text(''.join(f'{sha(item)}  {item}\n' for item in sorted(set(items))))
assert sha(P/'guard.py')=='5e4a1b5578f30946ba49ffcdd187eac47e54c33f740d65030152e27cff644614'
old=json.loads((P/'parent.json').read_text())
new=json.loads((B/'parent.json').read_text())
assert dict(old['proof'],c01=sha(C/'compare222.py'))==new['proof']
assert sha(I/'duo-dynamic.py')==new['readers']['i2']
assert sha(K/'dyn_take.py')==new['readers']['dyn_take']
assert sha(C/'frame222.py')==new['readers']['frame']
assert sha(D/'jobs/CORE/R4dyn/C01/dyn219_evidence.rs')==new['proof']['protocol222']['graphics/src/apple/dyn219_evidence.rs']
table={'prior_guard':sha(P/'guard.py'),'guard':sha(B/'guard.py'),'prior_index':old['parent'],'index':new['parent'],
       'changed_proof_keys':['c01'],'prior_comparator':old['proof']['c01'],'readers':new['readers'],
       'k_checkdyn_reference_only':sha(K/'checkdyn.py'),'producer':sha(D/'jobs/CORE/R4dyn/C01/dyn219_evidence.rs'),
       'glue':sha(D/'jobs/01/R4dynB/C03/src/dyn219.rs'),'parent_221c':new['proof']['lock'],
       'parent_source':new['proof']['source'],'parent_221_execution':{k:v['seal']for k,v in new['proof']['screen1'].items()},
       'parent_221_libs':new['proof']['libs'],'source_222_expected_only':new['proof']['protocol222']}
(B/'signatures.json').write_text(json.dumps(table,indent=2,sort_keys=True)+'\n')
sources=[K/'dyn_take.py',K/'checkdyn.py',K/'verify_run.py',K/'common.py',K/'CONTRACT.md',K/'../../AGENTS.md',
         K/'../../Architecture/DevelopmentCycle.md',K/'../../Architecture/DynamicWorldCache.md',Path(os.environ['M']),
         P/'guard.py',P/'check.py',P/'parent.json',C/'compare222.py',C/'frame222.py',C/'unsupported.md',C/'samples/manifest.json',
         I/'duo-dynamic.py',I/'tests_cpu.py',I/'expected222.sha256',D/'jobs/CORE/R4dyn/C01/dyn219_evidence.rs',
         D/'jobs/01/R4dynB/C03/src/dyn219.rs',D/'jobs/CORE/R4dyn/C05/evidence/real-test.log',D/'packages/dev221c/proof/valid.json',
         D/'frames/b221/images/nora02/02-A-d1q1/data/nora219.json',D/'reviews/measure/assist-221.csv',
         D/'reviews/R2/F1/input/F1/manifest.sha256',D/'rolls/screen1/verify.json',D/'rolls/screen1/runs.csv',
         D/'rolls/entry1/verify.json',D/'rolls/entry1/windows.csv',*list((C/'samples').glob('*.log'))]
writer('inputs.sha256',[x.absolute() for x in sources])
delta=difflib.unified_diff((P/'guard.py').read_text().splitlines(True),(B/'guard.py').read_text().splitlines(True),
                           fromfile='a/guard.py',tofile='b/guard.py')
(B/'minimal.patch').write_text(''.join(delta))
with tempfile.TemporaryDirectory(dir=B/'tmp')as temp:
    copy=Path(temp)/'guard.py'
    copy.write_bytes((P/'guard.py').read_bytes())
    subprocess.run(['patch','-s','-p1','-i',str(B/'minimal.patch')],check=True,cwd=temp,stdin=subprocess.DEVNULL)
    assert copy.read_bytes()==(B/'guard.py').read_bytes()
print('Patch replay identical',sha(B/'guard.py'))
print('Input pins',len(sources))
