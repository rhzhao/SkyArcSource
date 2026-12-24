"""Local, project-specific APFS cleanup. Only immutable project captures and enumerated derived objects."""
from pathlib import Path
import os, subprocess, time, sys, hashlib, shutil, stat, json, csv, ctypes
S=Path('/Volumes/SkyArcStorage')
assert Path.cwd().resolve()==S/'Workspace/SkyArcEngine' and S.is_mount() and __debug__
C=S/'Library/SkyArc/Rust/target'
D=S/'Diagnostics'
H=D/'7h-20261218/cleanup'
Y=Path(os.environ['Y'])
assert Y==D/'0.10.20/metal'
def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for data in iter(lambda:f.read(2**20),b''):h.update(data)
 return h.hexdigest()
def free():return shutil.disk_usage(S).free
def callers():
 r=subprocess.run(['/usr/sbin/lsof','-n','-P','-F','pn'],capture_output=True)
 assert r.returncode==0 and len(r.stdout)>100
 return [f[1:] for f in r.stdout.decode(errors='ignore').splitlines() if f.startswith('n/Volumes/SkyArcStorage/')]
def independent(p,active):
 return not any(f==str(p) or f.startswith(str(p)+'/') for f in active)
def tree(p):
 assert not p.is_symlink() and p.resolve()==p and p.stat().st_dev==S.stat().st_dev
 st=p.stat()
 return (st.st_ino,st.st_mtime_ns,st.st_size)
def caches():
 e=D/'0.10.17/endurance'
 x=D/'0.10.19/metal'
 roots=[]
 for source, app in ((e/'src186',e/'Build186'),(e/'src187',e/'Build187'),(x/'phone189',x/'Build189'),(x/'release190',S/'Applications/SkyArc-Apple/Build190')):
  key=hashlib.sha256((str(source)+'\n').encode()).hexdigest()[:20]
  root=C/('native-'+key)
  assert (source/'graphics/Cargo.toml').is_file()
  assert (app/'iPhoneOS/SkyArc Apple.app/SkyArcApple').is_file()
  assert any(str(source)+'/graphics/src/lib.rs' in f.read_text() for f in root.rglob('sky-apple.d'))
  roots.append(root)
 for label in ['cold188','endurance-second','endurance-185-mac','endurance-host','m019','release190']:
  root=C/label
  assert any('graphics/src/lib.rs' in q.read_text() for q in root.rglob('sky_arc-*.d'))
  roots.append(root)
 ds=free()
 with (H/'old-builds.csv').open('x') as out:
  w=csv.writer(out);w.writerow(['path','files','logical_bytes','derived_metal_checksums'])
  for root in roots:
   assert root.parent==C and independent(root,callers())
   token=tree(root)
   files=[p for p in root.rglob('*') if p.is_file() and not p.is_symlink()]
   assert not any(p.name in ('.git','.gitignore','Cargo.toml','credentials.toml') for p in files)
   metals={}
   for p in files:
    if p.suffix=='.metal' and 'sky-arc' in p.parts:
     h=digest(p);target=H/'msl'/h
     target.parent.mkdir(exist_ok=True)
     if not target.exists():shutil.copy2(p,target)
     assert digest(target)==h
     metals[str(p.relative_to(root))]=h
   n=sum(p.stat().st_size for p in files)
   assert tree(root)==token and independent(root,callers())
   w.writerow([root,len(files),n,json.dumps(metals,sort_keys=True)]);out.flush()
   shutil.rmtree(root)
   print('removed derived objects',root.name,n,flush=True)
 print('volume delta',free()-ds)
def clone(roots,name):
 # clonefile creates a new file with its own inode. Either capture can still be independently modified.
 api=ctypes.CDLL('/usr/lib/libSystem.B.dylib',use_errno=True)
 api.clonefile.argtypes=(ctypes.c_char_p,ctypes.c_char_p,ctypes.c_int)
 def attrs(p):
  name=os.fsencode(p)
  buf=ctypes.create_string_buffer(256)
  size=api.listxattr(name,buf,len(buf),0)
  if size==0:return b''
  if size==21 and buf.value==b'com.apple.provenance':
   n=api.getxattr(name,b'com.apple.provenance',buf,len(buf),0,0)
   if n>0:return bytes(buf.raw[:n])
  return None
 seen={}; n=total=saved=0; active=callers()
 ds=free()
 with (H/(name+'.csv')).open('x') as out:
  w=csv.writer(out);w.writerow(['path','source','sha256','bytes'])
  for root in roots:
   assert root.resolve()==root and D in root.parents and root.is_dir()
   files=sorted(p for p in root.rglob('*') if p.suffix in ('.bgra','.png') and not p.is_symlink() and p.stat().st_size>=65536 and p.is_file() and p.stat().st_nlink==1 and p.resolve()==p and not any(k in p.parts for k in ('src191','phone191','dev190','frozen','src186','src187','release190','phone189','rev2','graphics','maps','assets','platform','reports','vendor','Contents')))
   for p in files:
    if not independent(p,active):continue
    k=tree(p); n+=1; sha=digest(p)
    if sha not in seen:
     seen[sha]=p;continue
    src=seen[sha]
    if p==src:continue
    st=p.stat()
    if (st.st_mode,st.st_uid,st.st_gid)!=(src.stat().st_mode,src.stat().st_uid,src.stat().st_gid) or attrs(p) is None or attrs(src)!=attrs(p):continue
    tmp=p.with_name('.clone020-'+p.name)
    assert not tmp.exists() and tree(p)==k
    if api.clonefile(os.fsencode(src),os.fsencode(tmp),0)!=0:raise OSError(ctypes.get_errno(),str(p))
    try:
     assert tree(tmp)[0]!=tree(src)[0] and digest(tmp)==sha and tree(p)==k
     if attrs(tmp)!=attrs(p):continue
     os.utime(tmp,ns=(st.st_atime_ns,st.st_mtime_ns))
     os.replace(tmp,p)
    finally:
     if tmp.exists(): tmp.unlink()
    total+=1;saved+=k[2]
    w.writerow([str(p),str(src),sha,k[2]])
   out.flush()
   print('scanned',root,n,'clones',total,'shared_bytes',saved,'volume_delta',free()-ds,flush=True)
if __name__=='__main__':
 if sys.argv[1]=='cache':caches()
 if sys.argv[1]=='mac':
  paths=[D/'0.10.13/render013',D/'0.10.19/metal']+[Y/f for f in ['day','night','twilight','fold','flyDay','flyTwilight','flyNight','grove','pulse','rgpu']]
  clone(paths,'mac-lab3')
 if sys.argv[1]=='phone':
  clone([Y/'phone'],'phone-lab')
