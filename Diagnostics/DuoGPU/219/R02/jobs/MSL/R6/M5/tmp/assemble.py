import difflib,hashlib,shutil,subprocess,os
from pathlib import Path
src=Path(os.environ['R'])
dst=Path.cwd()
out=dst/'tmp/rebuilt'
out.mkdir()
def files(root):
 return {f.relative_to(root).as_posix():f for f in [*root.iterdir(),*(root/'sync').glob('*.md')] if f.is_file() and (f.suffix in ('.py','.sh','.csv','.json','.in') or f.name=='api.md' or f.parent.name=='sync')}
old,new=files(src),files(dst)
assert old.keys()<=new.keys()
delta=dst/'r5-to-r6.patch'
with delta.open('x') as fp:
 for name in sorted(new):
  if name in old:
   path=out/name
   path.parent.mkdir(exist_ok=True)
   shutil.copyfile(old[name],path)
   left=old[name].read_text().splitlines(True)
  else:left=[]
  right=new[name].read_text().splitlines(True)
  if left!=right:
   print('change',name)
   fp.writelines(difflib.unified_diff(left,right,fromfile='a/'+name if left else '/dev/null',tofile='b/'+name))
with delta.open() as patch:
 subprocess.run(['patch','-s','-p1','-F','0'],cwd=out,stdin=patch,check=True)
assert files(out).keys()==new.keys()
for name,path in sorted(new.items()):
 assert (out/name).read_bytes()==path.read_bytes(),name
 print('same',name,hashlib.sha256(path.read_bytes()).hexdigest())
assert (out/'grade.py').read_bytes()==(Path(os.environ['A'])/'grade.py').read_bytes()
print('identical',len(new),'including M1 final')
shutil.copytree('evidence/peer',out/'evidence/peer')
