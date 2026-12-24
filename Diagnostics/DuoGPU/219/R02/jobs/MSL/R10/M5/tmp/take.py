import os,hashlib
from pathlib import Path
src=Path(os.environ['J'])
names=['grade.py','libtable3.py','intake.py','verify_intake.py','regrade.sh','msl219.py']
for root in [*src.glob('evidence/regrade-*'),src/'evidence/failed-run']:
 names.extend(p.relative_to(src).as_posix() for p in root.rglob('*') if p.is_file())
manifest=Path('evidence/peer/r10.sha256')
with manifest.open('x') as fp:
 for n in sorted(names):
  p=src/n
  assert p.resolve()==p
  data=p.read_bytes()
  if n.startswith('evidence/'):
   out=Path('evidence/peer/r10')/n
   out.parent.mkdir(parents=True,exist_ok=True)
   with out.open('xb') as target:target.write(data)
  print(hashlib.sha256(data).hexdigest(),n,sep='  ',file=fp)
print(len(names),hashlib.sha256(manifest.read_bytes()).hexdigest())
