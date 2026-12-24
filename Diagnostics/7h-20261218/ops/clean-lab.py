"""Purge only the obsolete derived directories of this isolated experiment."""
from pathlib import Path
import os,runpy,hashlib,csv,shutil,json,sys
b=runpy.run_path(os.environ['H']+'/ops/archive-clean.py', run_name='helpers')
globals().update({k:b[k] for k in ('S','Y','C','H','digest','callers','independent','tree','free')})
assert __debug__ and (S/'Applications/SkyArc-Apple/Build192/iPhoneOS/SkyArc Apple.app/SkyArcApple').is_file()
assert (H.parent/'release/selection.log').is_file()
targets=[]
for sub in ('m020','mirror020','confirm020','fallback020','cold020','prime020'):
 d=C/sub
 assert any('graphics/src/lib.rs' in f.read_text() for f in d.rglob('sky_arc-*.d'))
 targets.append(d)
for sub in ('frozen','phone191','ship/frozen'):
 src=Y/sub
 d=C/('native-'+hashlib.sha256((str(src)+'\n').encode()).hexdigest()[:20])
 assert (src/'graphics/Cargo.toml').is_file()
 assert any(str(src)+'/graphics/src/lib.rs' in f.read_text() for f in d.rglob('sky-apple.d'))
 targets.append(d)
print('target candidates',*[x.name for x in targets],flush=True)
assert len(set(targets))==9
assert not any(p.name in ('native-'+(Y/'ship5/source-id').read_text().strip(), 'native-b403e1005f9ae0164152') for p in targets)
ds=free()
with (H/'lab-caches.csv').open('x') as out:
 w=csv.writer(out);w.writerow(['path','files','logical_bytes','metal'])
 for root in targets:
  token=tree(root)
  assert root.parent==C and independent(root,callers())
  files=[p for p in root.rglob('*') if p.is_file() and not p.is_symlink()]
  assert len(files)>50 and not any(p.name in ('.git','.gitignore','Cargo.toml','credentials.toml') for p in files)
  metals={}
  for p in files:
   if p.suffix=='.metal':
    h=digest(p);target=H/'msl'/h
    if not target.exists():shutil.copy2(p,target)
    assert digest(target)==h
    metals[str(p.relative_to(root))]=h
  n=sum(p.stat().st_size for p in files)
  assert tree(root)==token and independent(root,callers())
  w.writerow([root,len(files),n,json.dumps(metals,sort_keys=True)]);out.flush()
  shutil.rmtree(root)
  print('retired',root.name,n,flush=True)
print('volume delta',free()-ds)
