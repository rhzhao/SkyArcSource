"""Replay this round's CPU witnesses. All writes confined to LIGHT/replay."""
from pathlib import Path
from hashlib import sha256
import os, subprocess, sys
here=Path(__file__).resolve().parent
results='witness.txt out.txt witness.txt result.txt result.txt results.txt results.txt witness.txt summary.txt results.txt result.txt result.txt results.txt result.txt witness.log result.txt'.split()
for i,name in enumerate(results,1):
    job=f'L{i:02d}'
    src=here.parent/job
    dst=here/'replay'/job
    dst.mkdir(parents=True,exist_ok=True)
    script=src/'witness.py'
    if i==9: # __file__-relative CSV writer
        (dst/'witness.py').write_bytes(script.read_bytes())
        script=dst/'witness.py'
    p=subprocess.run([sys.executable,'-B',str(script)],cwd=dst,env={**os.environ,'TMPDIR':str(dst)},capture_output=True,timeout=10)
    (dst/name).write_bytes(p.stdout)
    assert not p.returncode,(job,p.stderr)
    for f in [src/name,*src.glob('*.csv')]:
        a,b=f.read_bytes(),(dst/f.name).read_bytes()
        print(job,f.name,len(a),'MATCH' if a==b else 'DIFF',sha256(a).hexdigest())
