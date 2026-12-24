from pathlib import Path
import hashlib,shutil,subprocess,os,sys,json,re
D=Path(__file__).resolve().parents[1]; W=D/'work'; B=D/'base'; E=Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine')
files=['Cargo.lock','graphics/Cargo.toml','graphics/Info.plist','graphics/src/world.rs','graphics/src/world/reflection.rs','graphics/src/world/street_shadows.rs','graphics/src/gpu.rs','graphics/src/gpu/crowns.rs','graphics/shaders/grove.wgsl','graphics/shaders/sun.wgsl','graphics/shaders/scene.wgsl','graphics/src/apple/lighting.wgsl','platform/Apple/build-native.sh']
def sha(x):
 return hashlib.sha256(x.read_bytes()).hexdigest() if x.is_file() else None
def snapshot(dest):
 r=D/dest
 assert not r.exists()
 subprocess.run(['cp','-cR',B,r],check=True)
 for f in files:
  s=W/f
  assert s.is_file()
  t=r/f
  shutil.copy2(s,t)
  if f=='graphics/Cargo.toml':
   txt=t.read_text()
   t.write_text(re.sub(r'# Diagnostic Dev [^\n]*\ntree-review=.*?\n','',txt))
  if f=='graphics/Info.plist':
   t.write_text(t.read_text().replace('0.10.11','0.10.39').replace('<string>161</string>','<string>233</string>'))
  if f=='graphics/src/gpu.rs':
   txt,n=re.subn(r'\s*?^ *#\[cfg\(feature = "tree-review"\)\]\n[^\n]+\n', '\n',t.read_text(),flags=re.M)
   assert n==4
   t.write_text(txt)
  assert 'tree-review' not in t.read_text() and 'tree_run' not in t.read_text()
  assert sha(t)!=sha(B/f),f
  if sha(E/f)!=sha(B/f):print('shared edit, leave intact',f)
 # Project-local developer patch. Never modify the user's existing index.
 for alias,a,b in [('main',B,r),('comparison',r,W)]:
  with (D/'checks'/f'{dest}-{alias}.patch').open('xb') as out:
   for f in (files if alias=='main' else [*files,'graphics/src/apple/mod.rs','graphics/src/apple/host.rs','graphics/src/apple/scene.rs','graphics/src/apple/tree_review.rs','graphics/src/apple/tree_run.rs','graphics/src/gpu/tree_run.rs','platform/Apple/build-tree-review.sh']):
    if sha(a/f)==sha(b/f):continue
    code=subprocess.run(['diff','-u','-L','a/'+f if (a/f).exists() else '/dev/null','-L','b/'+f if (b/f).exists() else '/dev/null',str(a/f) if (a/f).is_file() else '/dev/null',str(b/f) if (b/f).is_file() else '/dev/null'],stdout=out)
    assert code.returncode==1
 manifest={f:{'source':sha(B/f),'frozen':sha(r/f),'trial':sha(W/f)} for f in files}
 (D/'checks'/f'{dest}.json').write_text(json.dumps(manifest,indent=2))
 for f in files:print(f,sha(r/f)[:10],sha(W/f)==sha(r/f))
def publish(dest):
 check=json.loads((D/'checks'/f'{dest}.json').read_text())
 r=D/dest
 for f in files:
  assert sha(r/f)==check[f]['frozen']
  assert sha(E/f) in (check[f]['source'],check[f]['frozen']),f
 for f in files:
  if sha(E/f)==check[f]['frozen']:continue
  tmp=(E/f).with_name((E/f).name+'.stage-arc07-'+dest)
  assert not tmp.exists()
  shutil.copy2(r/f,tmp)
  assert sha(E/f)==check[f]['source']
  tmp.replace(E/f)
  assert sha(E/f)==check[f]['frozen']
 for f in files:print(f,sha(E/f))
if __name__=='__main__':
 {'freeze':snapshot,'publish':publish}[sys.argv[1]](sys.argv[2])
