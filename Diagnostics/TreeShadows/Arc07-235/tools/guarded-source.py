"""Capture the exact changes vs a dirty base. Publish only verified, unchanged files."""
from pathlib import Path
import hashlib,os,subprocess,sys,shutil,json,difflib,platform
D=Path(__file__).resolve().parents[1]; E=Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
def files(p):return {str(f.relative_to(p)):sha(f) for f in sorted(p.rglob('*')) if f.is_file() and '.local' not in f.parts}
def manifest(d,n): (D/'checks'/f'{n}.sha256').write_text(''.join(f'{v}  {p}\n' for p,v in d.items()))
def df(a,b):return sorted(p for p in set(a)|set(b) if a.get(p)!=b.get(p))
def h(s):return {p:h for h,p in [t.split('  ',1) for t in s.read_text().splitlines()]}
def guardw(f,x):
 t=E/f
 assert not t.is_symlink() and (E in t.resolve().parents)
 assert sha(t) in x,(f,sha(t))
def main():
 op,s,dev=sys.argv[1:]; W=D/s; B=D/'base'; S=D/'checks'; path=S/f'{s}.json'
 original=h(S/'base.sha256')
 assert original==files(B)
 a,b=files(D/dev),files(W)
 change=df(original,b)
 native=df(a,b)
 assert all(i.startswith('graphics/src/apple/') or i=='graphics/native_shaders.rs' for i in native),native
 assert set(original)<=set(b)
 assert all(x.startswith(('graphics/src/','graphics/shaders/','crates/sky-sim/src/','crates/sky-host/src/')) or x in ('graphics/native_shaders.rs','Cargo.lock','graphics/Cargo.toml','graphics/Info.plist','graphics/build.rs','platform/Apple/build-native.sh') for x in change)
 for f in change:guardw(f,(original.get(f),b[f]))
 ext=[p for p in original if p not in change and sha(E/p)!=original[p]]
 diff={f:[original.get(f),b[f]] for f in change}
 print(f'{len(b)} source files. {len(change)} changed. {len(native)} Apple-only after dev verification. Others different in live checkout: {ext[:12]}',flush=True)
 if op=='freeze':
  assert not path.exists()
  path.write_text(json.dumps(diff,indent=2))
  manifest(a,dev);manifest(b,s)
  patch=[]
  for f in change:
   new=W/f
   old=B/f
   patch.extend(difflib.unified_diff(old.read_text().splitlines(keepends=True) if old.exists() else [],new.read_text().splitlines(keepends=True),'a/'+f if old.exists() else '/dev/null','b/'+f))
  (S/f'{s}.patch').write_text(''.join(patch))
  snap=D/f'{s}-replay'
  subprocess.run(['cp','-cR',B,snap],check=True)
  subprocess.run(['patch','-p1','-i',str(S/f'{s}.patch')],cwd=snap,stdout=subprocess.DEVNULL,check=True)
  assert files(snap)==b
  print('replay OK',sha(S/f'{s}.patch'))
  print('\n'.join(change))
 else:
  assert op in ('publish','verify')
  assert json.loads(path.read_text())==diff and b==h(S/f'{s}.sha256') and a==h(S/f'{dev}.sha256')
  if op=='publish':
   assert not ext
   assert files(D/'work')==b
   for f,(base,final) in diff.items():
    dest=E/f;temp=dest.with_name(dest.name+f'.stage-235-{s}')
    if sha(dest)==final:continue
    assert not temp.exists() and dest.parent.is_dir()
    shutil.copy2(W/f,temp)
    assert sha(temp)==final
    guardw(f,(base,))
    if base is None:
     os.link(temp,dest);temp.unlink()
    else: os.replace(temp,dest)
    print('published',f)
  for f in change:guardw(f,(b[f],))
  print('verified source',len(change))
if __name__=='__main__':main()
