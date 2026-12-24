from pathlib import Path
import os,difflib,shutil,hashlib,subprocess
r=Path(os.environ['R'])
out=Path('tmp/rebuilt')
out.mkdir()
def source(root):
 return {p.relative_to(root).as_posix():p for p in [*root.iterdir(),*(root/'sync').glob('*.md')] if p.is_file() and (p.suffix in ('.in','.py','.sh','.json','.csv') or p.name=='api.md' or p.parent.name=='sync')}
before,after=source(r),source(Path.cwd())
assert before.keys()<=after.keys()
patch=Path('r9-to-r10.patch')
with patch.open('x') as dst:
 for n,p in sorted(after.items()):
  if n in before:
   file=out/n
   file.parent.mkdir(exist_ok=True)
   shutil.copy(before[n],file)
   left=before[n].read_text().splitlines(True)
  else:left=[]
  right=p.read_text().splitlines(True)
  if left!=right:
   print('change',n)
   dst.writelines(difflib.unified_diff(left,right,fromfile='a/'+n if left else '/dev/null',tofile='b/'+n))
with patch.open() as f:
 subprocess.run(['patch','-s','-p1','-F','0'],cwd=out,stdin=f,check=True)
assert source(out).keys()==after.keys()
for n,p in sorted(after.items()):
 assert p.read_bytes()==(out/n).read_bytes(),n
 print('same',hashlib.sha256(p.read_bytes()).hexdigest(),n)
assert (out/'grade.py').read_bytes()==(r/'grade.py').read_bytes()
for k in ('grade.py','libtable.py','libtable2.py','libtable3.py'):
 assert (out/k).read_bytes()==(Path(os.environ["A"])/k).read_bytes()
print('identical',len(after),'files, grade and all three tables matched R9 M1')
for name in ('peer','R5'):
 shutil.copytree('evidence/'+name,out/'evidence'/name)
