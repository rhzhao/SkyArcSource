"""R3 CPU-only replay. New named child folders only. Never touch historical artifacts."""
from pathlib import Path
import os,re,sys,subprocess
root=Path(__file__).resolve().parent
assert __debug__ and sys.dont_write_bytecode and Path.cwd()==root
assert len(sys.argv)==2 and re.fullmatch('[A-Za-z][A-Za-z0-9_-]*',sys.argv[1])
q=root/sys.argv[1]
q.mkdir(exist_ok=False)
env=dict(os.environ,TMPDIR=str(root/'tmp'),OPENBLAS_NUM_THREADS='1',VECLIB_MAXIMUM_THREADS='1',OMP_NUM_THREADS='1')
for name in ['inputs','build','other','terrain','grove','registration','post','roi','independent','audit']:
    print('start',name,flush=True)
    subprocess.run(['nice','-n','15',sys.executable,'-B',str(root/(name+'.py'))],env=env,cwd=q,check=True)

if (root/'proof'/'roi_witness.csv').exists() and q!=root/'proof':
    import hashlib
    def manifest(folder):
        return {p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in folder.iterdir()if p.name.endswith(('.csv','.csv.z','.sha256','.rs'))}
    prior=manifest(root/'proof')
    rerun=manifest(q)
    changed=sorted(k for k in set(prior)|set(rerun)if prior.get(k)!=rerun.get(k))
    print('Rechecked records',len(prior),'different',len(changed),changed)
    assert not changed
