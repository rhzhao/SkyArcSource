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
def clone(roots,name):
 # Keep quarantine byte for byte. macOS may add its own provenance tag. No xattr edits.
 # clonefile creates a new file with its own inode. Either capture can still be independently modified.
 api=ctypes.CDLL('/usr/lib/libSystem.B.dylib',use_errno=True)
 api.clonefile.argtypes=(ctypes.c_char_p,ctypes.c_char_p,ctypes.c_int)
 def attrs(p):
  name=os.fsencode(p)
  buf=ctypes.create_string_buffer(256)
  size=api.listxattr(name,buf,len(buf),0)
  if size==0:return b''
  if size>0 and set(buf.raw[:size].rstrip(b'\x00').split(b'\x00')) in ({b'com.apple.quarantine'},{b'com.apple.quarantine',b'com.apple.provenance'}):
   n=api.getxattr(name,b'com.apple.quarantine',buf,len(buf),0,0)
   if 0<n<len(buf):return bytes(buf.raw[:n])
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
    if p not in whitelist or sha!=whitelist[p] or not attrs(p):continue
    match=(sha,attrs(p))
    if match not in seen:
     seen[match]=p;continue
    src=seen[match]
    if p==src:continue
    st=p.stat()
    if (st.st_mode,st.st_uid,st.st_gid)!=(src.stat().st_mode,src.stat().st_uid,src.stat().st_gid) or attrs(p) is None or attrs(src)!=attrs(p):continue
    tmp=p.with_name('.clone020-'+p.name)
    assert not tmp.exists() and tree(p)==k
    if api.clonefile(os.fsencode(src),os.fsencode(tmp),0)!=0:raise OSError(ctypes.get_errno(),str(p))
    try:
     assert tree(tmp)[0]!=tree(src)[0] and digest(tmp)==sha and tree(p)==k
     if attrs(tmp)!=match[1] or attrs(p)!=match[1]:continue
     os.utime(tmp,ns=(st.st_atime_ns,st.st_mtime_ns))
     os.replace(tmp,p)
    finally:
     if tmp.exists(): tmp.unlink()
    total+=1;saved+=k[2]
    w.writerow([str(p),str(src),sha,k[2]])
   out.flush()
   print('scanned',root,n,'clones',total,'shared_bytes',saved,'volume_delta',free()-ds,flush=True)

with (H.parent/'results/verified/images.csv').open() as f:whitelist={Path(x['path']): x['sha256'] for x in csv.DictReader(f)}
assert len(whitelist)==1876 and all(p.suffix=='.png' and Y/'phone' in p.parents and p.resolve()==p for p in whitelist)
clone([Y/'phone'],'phone-verified')
