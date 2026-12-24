from pathlib import Path
import os
from frozen_inputs import sha
src=Path(os.environ['J'])
dest=Path("evidence/peer/r9")
names=['grade.py','libtable3.py','evidence/libtable3.json','intake.py','regrade.sh','verify_intake.py','msl219.py']
for root in [*src.glob('evidence/regrade-*'),src/'evidence/failed-run']:
 names.extend(x.relative_to(src).as_posix() for x in root.rglob('*') if x.is_file())
with Path('evidence/peer/r9.sha256').open('x') as f:
 for n in sorted(names):
  p=src/n
  assert p.resolve()==p
  raw=p.read_bytes()
  if n in ('grade.py','libtable3.py','evidence/libtable3.json'):
   assert Path(n.replace('evidence/','evidence/peer/')).read_bytes()==raw
  elif n.startswith('evidence/'):
   d=dest/n
   d.parent.mkdir(parents=True,exist_ok=True)
   with d.open('xb') as out:out.write(raw)
  f.write(sha(raw)+'  '+n+'\n')
print(len(names),sha(Path('evidence/peer/r9.sha256').read_bytes()))
