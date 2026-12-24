from pathlib import Path
from difflib import unified_diff
import os,subprocess,tempfile
from hashlib import sha256
import patch
r1=Path(os.environ['O'])
here=Path.cwd()
root=Path(tempfile.mkdtemp(dir=here/'tmp',prefix='diff-'))
def diff(old,new,src,dest):
    return ''.join(unified_diff(old.splitlines(keepends=True),new.splitlines(keepends=True),fromfile=src,tofile=dest,n=2))
def runcheck(path,files):
    subprocess.run(['/usr/bin/patch','-s','-p1','-i',str(here/path)],check=True,cwd=root,stdin=subprocess.DEVNULL)
    for name,expected in files.items():
        assert (root/name).read_bytes()==expected.encode(),name
    print(path,'normalized unified diff applied in private scratch; byte matches',len(files),'files',sha256((here/path).read_bytes()).hexdigest())
files={}; edits=[]
for name in 'patch.py gp219.rs decode.py host_hooks.py verify.py fingerprints.json pair.py check.sh interop.py assembled.py api.md impact.csv'.split():
    prev=r1/name
    old=prev.read_text() if prev.is_file() else ''
    if prev.is_file(): (root/name).write_text(old)
    new=(here/name).read_text()
    if new==old: continue
    files[name]=new
    edits.append(diff(old,new,'a/'+name if prev.is_file() else '/dev/null','b/'+name))
path='r1-to-r2.patch'
Path(path).write_text(''.join(edits))
runcheck(path,files)
print('JSON inputs are separate immutable sidecars. GI only requires gi.json and gi_deltas.json. Legacy G and self-checks additionally require g3.json and g3_deltas.json.')
name='hardware.metal'
a=(patch.D/'baseline/A1'/name).read_text(); b=patch.transform(a)
(root/name).write_text(a)
path='GP.hardware.diff';Path(path).write_text(diff(a,b,'a/'+name,'b/'+name))
runcheck(path,{name:b})
