from pathlib import Path
import os,shutil,subprocess
d=Path(os.environ['D'])
p=d/'control210'
if not p.exists(): subprocess.run(['cp','-cR',str(d/'probe-frames'),str(p)],check=True)
for name in ('sources210.sha256','support209.sha256'):
 for row in (d/name).read_text().splitlines():
  path=Path(row[66:])
  dst=p/path
  dst.parent.mkdir(parents=True,exist_ok=True)
  if dst.is_symlink() or not path.suffix in ('.wgsl','.py','.sh','.rs','.toml','.metal','.lock'):continue
  assert p in dst.resolve().parents
  shutil.copy2(path,dst)
for name in ('sources210.sha256','support209.sha256'):
 subprocess.run(['shasum','-a','256','-c',str(d/name)],cwd=p,check=True,stdout=subprocess.DEVNULL)
q=p/'bench/render024/edges.rs'
s=q.read_text()
assert s.count('if j == 1 {')==1
q.write_text(s.replace('if j == 1 {','if true {'))
