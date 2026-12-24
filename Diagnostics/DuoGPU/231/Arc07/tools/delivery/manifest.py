"""Compare pinned 230 and 231 file contents. This is an archive tool and has no deployment behavior."""
from prepare import *
import difflib
O=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406')
before=O/'work/f230';after=D/'work/f231';s=D/'snapshots/b231'
spec=json.loads(read(s/'spec.json',json.loads(read(s/'audit.json'))['spec']))
def index(b):
 pairs=[v.split('  ',1)for v in b.decode().splitlines()]
 d={k:a for a,k in pairs}
 assert len(pairs)==len(d)
 return d
old=index(read(O/'snapshots/b230/source.sha256',spec['parent']))
new=index(read(s/'source.sha256',json.loads(read(s/'audit.json'))['source']))
assert not set(old)-set(new)
assert (len(old),len(new))==(834,837)
diffs=[];bundle=[];codes=[]
for path,b in sorted(new.items()):
 stage='new'if path not in old else 'unchanged'if old[path]==b else 'modified'
 if stage=='unchanged':continue
 x=read(before/path,old[path]) if path in old else b''
 y=read(after/path,b)
 assert (not x or x.endswith(b'\n')) and y.endswith(b'\n'),path
 delta=''.join(difflib.unified_diff(x.decode().splitlines(True),y.decode().splitlines(True),fromfile='a/'+path if x else '/dev/null',tofile='b/'+path))
 assert delta
 diffs.append(delta)
 if not path.endswith('.metal'):codes.append(delta)
 bundle.append(dict(path=path,change=stage,before=old.get(path,''),after=b,bytes_before=len(x),bytes_after=len(y)))
assert len(diffs)==11 and len(codes)==8
def check(text):
 import re
 hunks=re.split(r'(?m)^--- ',text)
 assert len(hunks)==12
 for s,r in zip(hunks[1:],bundle):
  hh,plus,body=s.split('\n',2)
  assert plus=='+++ b/'+r['path']
  before_text=read(before/r['path'],r['before']).decode().splitlines(True)if r['before']else[]
  acc=[];pos=0;seen_hunk=False
  for ln in body.splitlines(True):
   if ln.startswith('@@'):
    m=re.match(r'@@ -([0-9]+)(?:,\d+)? \+([0-9]+)(?:,\d+)? @@',ln)
    assert m
    n=max(0,int(m[1])-1)
    assert pos<=n
    acc.extend(before_text[pos:n]);pos=n
    assert len(acc)==int(m[2])-1;seen_hunk=True
   elif ln[:1]in (' ','-','+'):
    if ln[:1]in (' ','-'):
     assert before_text[pos]==ln[1:];pos+=1
    if ln[:1]in (' ','+'):acc.append(ln[1:])
   else:raise ValueError(ln[:40])
  acc.extend(before_text[pos:])
  assert seen_hunk and h(''.join(acc).encode())==r['after'],r['path']
check(''.join(diffs))
print('Pinned 230 to 231 source replayed in memory. Same 826, changed 8, added 3, deleted 0.')
csvout(E/'build-231.csv',bundle)
output(E/'build-231.diff',''.join(diffs).encode())
output(E/'host-231.diff',''.join(codes).encode())

