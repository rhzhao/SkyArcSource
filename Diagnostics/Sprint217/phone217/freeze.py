import subprocess,os,hashlib,shutil,sys
from pathlib import Path
S=Path(os.environ['S']);D=Path(os.environ['D']); P=D/'phone217'
src=P/'src217'
assert not src.exists()
subprocess.run(['cp','-cR',D/'frozen',src],check=True)
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
paths={p.relative_to(src) for p in src.rglob('*') if p.is_file()}
for sub in ('graphics/src','graphics/tests','crates/sky-sim/tests','crates/sky-aero/src','apps/sky-replay/tests','crates/sky-view/src'):
 paths.update(p.relative_to(S) for p in (S/sub).rglob('*.rs'))
paths.update(map(Path,['platform/Apple/duo-nora.py','platform/Apple/duo-flight.py']))
with (P/'src.sha256').open('x') as f:
 for r in sorted(paths):
  a,b=S/r, src/r
  if not a.is_file():
   assert str(r).startswith(('bench/', 'reports-apple163/')), r
   print('test harness',r);a=b
  sha=digest(a)
  if not b.exists() or digest(b)!=sha:
   print('delta',r)
   b.parent.mkdir(exist_ok=True,parents=True)
   shutil.copy2(a,b)
  assert digest(b)==sha
  print(sha,' '+str(r),file=f)
print('frozen',len(paths))
