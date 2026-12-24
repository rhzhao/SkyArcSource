"""Integrate a reviewed payload, staging only the files its author owns."""
import subprocess as sp, os, sys, pathlib as pl, hashlib, fnmatch, tempfile
s=pl.Path('/Volumes/SkyArcStorage')
r=s/'Workspace/SkyArcBattle'; base=r/'base'; dest=r/'battle'; d=s/'Diagnostics/Battle'
tag=sys.argv[1]
root=r/tag
parent='base' if tag.startswith('1-') else 'wave1'
def git(*args,cwd=dest,env=None):
 return sp.check_output(['git',*args],cwd=cwd,env=env,text=True).strip()
def owned(name):
 src=root/name; old=base/name
 if tag.startswith('1-') and src.exists() and old.is_file() and src.read_bytes()==old.read_bytes(): return False
 if tag.startswith('2-') and src.exists() and (r/'wave1-donor'/name).is_file() and src.read_bytes()==(r/'wave1-donor'/name).read_bytes():return False
 return True
names=[]
for item in sys.argv[2:]:
 if '..' in item or item.startswith('/'): raise SystemExit(item)
 t=root/item
 assert t.exists(),str(t)
 for f in t.rglob('*') if t.is_dir() else [t]:
  if not f.is_file() or f.is_symlink() or any(p in f.parts for p in ['__pycache__','.DS_Store','.git','target']):continue
  name=str(f.relative_to(root))
  if owned(name):names.append(name)
assert names,'empty submission'
fn=d/tag/'accepted.tsv'
fn.write_text(''.join(hashlib.sha256((root/name).read_bytes()).hexdigest()+'\t'+name+'\n' for name in sorted(names)))
if os.getenv('LIST')=='1':
 print('\n'.join(names));sys.exit()
with tempfile.TemporaryDirectory(dir=os.environ['TMPDIR']) as tmp:
 env=dict(os.environ,GIT_INDEX_FILE=tmp+'/payload')
 branch='team-'+tag
 refs=git('branch','--list',branch)
 if refs: parent=branch
 parent=git('rev-parse',parent)
 git('read-tree',parent,cwd=base,env=env)
 git('--work-tree='+str(root),'add','-f','--',*names,cwd=base,env=env)
 tree=git('write-tree',cwd=base,env=env)
 if git('rev-parse',parent+'^{tree}')==tree: print('unchanged',tag); sys.exit()
 rev=git('commit-tree',tree,'-p',parent,'-m',tag+' · '+os.getenv('WORK','SkyArc Battle · reviewed module'),cwd=base)
 git('update-ref','refs/heads/'+branch,rev,cwd=base)
 print(branch,rev[:10],len(names))
 sp.run(['git','merge','-q','--no-ff','--no-edit',branch],cwd=dest,check=True)
