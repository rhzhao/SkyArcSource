"""Preserve exact reproducibility of four disposable working copies using the frozen inputs."""
from pathlib import Path
import hashlib,os,sys,shutil,subprocess,runpy,csv,stat
H=Path(os.environ['H'])
Y=Path(os.environ['Y'])
assert H==Path('/Volumes/SkyArcStorage/Diagnostics/7h-20261218')
assert Y==H.parent/'0.10.20/metal'
assert __debug__
ops=runpy.run_path(str(H/'ops/archive-clean.py'),run_name='helpers')
digest,free,tree,independent,callers=[ops[n] for n in ('digest','free','tree','independent','callers')]
def manifests(d):
 files=list(d.rglob('*'))
 assert not any(t.is_symlink() or t.name=='.git' for t in files)
 return {str(p.relative_to(d)):(digest(p),stat.S_IMODE(p.stat().st_mode)) for p in files if p.is_file()}
def restore(key,dest):
 root=H/'cleanup/replay'/key
 assert root.is_dir() and not dest.exists()
 dest.mkdir()
 with (root/'manifest.csv').open() as f:
  for r in csv.DictReader(f):
   p=Path(r['source'])
   t=dest/r['file']
   assert p.resolve().is_relative_to(H.parent) and t.resolve().is_relative_to(dest.resolve())
   assert digest(p)==r['sha256']
   t.parent.mkdir(parents=True,exist_ok=True)
   subprocess.run(['/bin/cp','-c',p,t],check=True)
   os.chmod(t,int(r['mode']))
def keep(d,ref,count):
 key=d.parent.name
 assert d.name=='src' and d.parent in [H/'msl',*(H/'conditions'/n for n in ('first-pass','prime-cost','fallback-proof'))]
 token=tree(d)
 assert independent(d,callers())
 frozen=ref/'frozen'
 original=manifests(d)
 baseline=manifests(frozen)
 assert set(original)==set(baseline) and len(original)>500
 copy=[f for f in original if original[f]!=baseline[f]]
 assert len(copy)==count and all(f.startswith('graphics/src/apple/') for f in copy)
 root=H/'cleanup/replay'/key
 root.mkdir(parents=True)
 with (root/'manifest.csv').open('x') as out:
  w=csv.writer(out);w.writerow(['file','source','sha256','mode'])
  for f in sorted(original):
   p=frozen/f
   if f in copy:
    p=root/f
    p.parent.mkdir(exist_ok=True,parents=True)
    shutil.copy2(d/f,p)
   w.writerow([f,p,*original[f]])
 # Rebuild directly from the two independent verified inputs, then compare every byte and mode.
 test=root/'test'
 restore(key,test)
 assert manifests(test)==original
 assert manifests(d)==original and tree(d)==token and independent(d,callers())
 shutil.rmtree(test)
 shutil.rmtree(d)
 print('delta verified',key,len(original),copy,flush=True)
if sys.argv[1]=='retain':
 a=free()
 for n,num in [('first-pass',2),('prime-cost',2),('fallback-proof',4)]:
  keep(H/'conditions'/n/'src',Y/'ship5',num)
 keep(H/'msl/src',Y/'ship',2)
 print('volume delta',free()-a)
elif sys.argv[1]=='restore':
 restore(sys.argv[2],Path(sys.argv[3]))
