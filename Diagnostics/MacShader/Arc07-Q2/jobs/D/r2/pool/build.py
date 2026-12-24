#!/usr/bin/env python3
"""CPU-only estimate: which visible facade pixels the r2 predicate covers, by material and by page.
Reuses the frozen 231/D1 projector verbatim (hash-locked) and replaces its main()."""
import hashlib,json,os,subprocess
from pathlib import Path
H=Path(__file__).resolve().parent; D1=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1')
os.environ['TMPDIR']=str(H.parent/'tmp')
def pull(n,h):
    b=(D1/n).read_bytes(); assert hashlib.sha256(b).hexdigest()==h,(n,hashlib.sha256(b).hexdigest()); return b.decode()
P=json.loads((H/'pins.json').read_text())
s=pull('project.rs',P['project.rs']); v=pull('validate.rs',P['validate.rs'])
i=s.index('\nfn main() {'); s=s[:i]
assert s.count('include!("validate.rs");')==1
s=s.replace('include!("validate.rs");',v)
T=H.parent/'tmp/pool'; T.mkdir(parents=True,exist_ok=True); (H.parent/'tmp').mkdir(exist_ok=True)
(T/'gen.rs').write_text(s+'\n'+(H/'pool.rs').read_text())
a=json.loads((D1/'data/build.json').read_text())
a[a.index(str(D1/'project.rs'))]=str(T/'gen.rs'); a[a.index('-o')+1]=str(T/'pool')
subprocess.run(a,check=True,cwd=T)
for n in ('draws.tmp','pool.csv','route.csv'): (T/n).unlink(missing_ok=True)   # this script's own previous output
subprocess.run([str(T/'pool')],check=True,cwd=T)
for n in ('pool.csv','route.csv'): (H/n).write_bytes((T/n).read_bytes())
