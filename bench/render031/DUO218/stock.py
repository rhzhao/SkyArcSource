"""Record exactly which opt-in revision is installed. Only sync the reviewed 16-file opt-in change on an explicit sync invocation."""
import sys,os,subprocess
from checks import *
p=Path(os.environ['D'])/'duo-now';s=Path(os.environ['S']);f=Path(os.environ['D'])/'frozen'
m=json.loads((p/'receipt.json').read_text())
v=m['stamp'].split('-')[0]
assert sha(p/(v+'.sha256'))==m['manifest'] and m['verified'] and m['signed_build']=='218'
assert sha(p/('install-'+m['stamp']+'.txt'))==m['install']
assert sha(p/'installed.json')==m['after'] and sha(p/('pre-'+m['stamp']+'.json'))==m['before']
def manifest(path):
 return {k[66:]:k[:64] for k in path.read_text().splitlines()}
before=manifest(Path(os.environ['O'])/'phone217/src.sha256');after=manifest(p/(v+'.sha256'))
diff={k:(before.get(k),after.get(k)) for k in sorted(before.keys()|after.keys())if before.get(k)!=after.get(k)}
assert len(diff)==16 and all(sha(p/'src218'/k)==b for k,(a,b)in diff.items())
for k,(a,b) in diff.items():
 src=s/k
 assert not a and not src.is_file()or src.is_file()and sha(src) in (a,b),k
print('Provenance OK',len(after),len(diff),v)
if len(sys.argv)>1:
 assert sys.argv[1]=='sync'
 assert all((s/k).is_file() and sha(s/k)==val for k,val in before.items() if k not in diff and not k.startswith('reports-apple163/'))
 for k,(a,b) in diff.items():
  src=s/k
  if src.exists() and sha(src)==b:continue
  assert not a and not src.exists() or src.is_file()and sha(src)==a
  src.parent.mkdir(exist_ok=True,parents=True)
  import shutil
  shutil.copy2(p/'src218'/k,src)
 assert all(sha(s/k)==b for k,(a,b) in diff.items())
 dump(p/'workspace-sync.json',dict(tag=v,files=diff,installer=sha(s/'platform/Apple/install-duo.py')))
