"""Read-only cross-check of handoff inventories, loaded bytes, parent, and previously assembled full tree."""
import hashlib,os,stat,json,sys,re
from pathlib import Path
if not __debug__ or not sys.dont_write_bytecode or not sys.flags.isolated:raise RuntimeError('use -I -B')
D=Path(__file__).resolve().parents[1]
base=D.parents[1]/'228/F406/work/f230';dest=D/'work/f232v7'
E=D/'jobs/E1'
pin7='0ff7db081170d2c5fc169447995eb0c20ea05a5cfb5d300c1957b99ff2ae8065'
pin8='b63816be34209b85245ce4a66977aa79e499f832cb4900835804c0ca0545f21b'
pin9='6e05a21b4cf466f17edd8ca2d1966a57b83c4bc7633db11e0f4e889d4442dc3c'
def digest(b):return hashlib.sha256(b).hexdigest()
def raw(p,k=None):
 assert p.is_absolute() and p.resolve(strict=True)==p and p.is_file() and not p.is_symlink() and p.stat().st_nlink==1,p
 b=p.read_bytes()
 if k is not None:assert digest(b)==k,p
 return b
def inventory(p,release=False):
 out={}
 for f in sorted(p.rglob('*')):
  r=f.relative_to(p)
  if release and (r.parts[0]=='tmp'or str(r)=='handoff.sha256'):continue
  assert not f.is_symlink()and f.resolve()==f
  if f.is_dir():continue
  assert f.is_file()
  out[str(r)]=(digest(raw(f)),f.stat().st_mode&0o111)
 return out
def manifest(root,pin):
 lines=raw(root/'handoff.sha256',pin).decode().splitlines()
 data={}
 for line in lines:
  assert re.fullmatch(r'[a-f0-9]{64}  [^\n]+',line)
  k,name=line.split('  ',1)
  assert name not in data and '..' not in Path(name).parts and not Path(name).is_absolute()
  data[name]=k
 if root==E/'v7':
  # The legacy v7 handoff deliberately omits scratch, failures with planted symlinks
  # / hardlinks and rendered test files. Only read the pinned 105 + check top-level code inventory.
  assert {p.name for p in root.iterdir() if not p.is_dir() and p.name!='handoff.sha256'}=={k for k in data if '/' not in k}
  for name,h in data.items():raw(root/name,h)
  return data
 actual=inventory(root,True)
 assert {n:t[0]for n,t in actual.items()}==data,(actual.keys()-data.keys(),data.keys()-actual.keys())
 return data
def main():
 d7=manifest(E/'v7',pin7);d8=manifest(E/'v8',pin8)
 assert len(d7)==105 and len(d8)==206
 assert d8['module.sha256']=='5ee1c2518be2a094d5e0024a909b749fd917f9d8667baa562f321ba96ef53e02'
 ctrl=E/'v8'/'verify232.py'
 g={'__file__':str(ctrl),'__name__':'pinned'}
 exec(compile(raw(ctrl,d8['verify232.py']),str(ctrl),'exec'),g);g['verify'](pin8,'verify8')
 d9=manifest(E/'v9',pin9)
 assert len(d9)==567
 assert d9['module.sha256']=='fc03b925e5f0e3fa3b2233847208d7067c82c8d6f238e87030f267f25a807b38'
 assert d9['receipt.json']=='384659e088170275eca00b7ec7eaf64a01fac25638d589614c9854483e34f81e'
 ctrl=E/'v9'/'verify232.py'
 g={'__file__':str(ctrl),'__name__':'pinned'}
 exec(compile(raw(ctrl,d9['verify232.py']),str(ctrl),'exec'),g);g['main'](pin9)
 k='samples/v7/assembly.json' 
 contract=json.loads(raw(E/'v7'/k,d7[k]))
 assert set(contract)=={'graphics/src/apple/'+s+'.rs' for s in ('trial','scene','render')}|{'platform/Apple/duo-nora.py'}
 a,b=inventory(base),inventory(dest)
 assert a.keys()==b.keys(),(a.keys()-b.keys(),b.keys()-a.keys())
 changed=sorted(r for r in a if a[r]!=b[r])
 assert set(changed)==set(contract),changed
 for f,v in contract.items():assert a[f][0]==v['input'] and b[f][0]==v['output'] and a[f][1]==b[f][1]
 print(json.dumps(dict(same_inventory=len(a),changed=changed,parent=digest(json.dumps(a,sort_keys=True).encode()),assembled=digest(json.dumps(b,sort_keys=True).encode()),v7=pin7,v8=pin8,v9=pin9,install=False),sort_keys=True))
if __name__=='__main__':main()
