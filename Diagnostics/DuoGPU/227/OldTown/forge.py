from pathlib import Path
import os,mmap,runpy,json,hashlib,difflib,sys
P=Path(__file__).resolve().parent
H,W,T=(Path(os.environ[x]) for x in ('H','W','T'))
def sha(x):return hashlib.sha256(x).hexdigest()
def read(p):return json.loads(p.read_text())
def demand(b,why):
 if not b:raise ValueError(why)
def generate(arm):
 a=H/'packages/b225/audit.json'
 receipt=read(H/'device/b225/receipt.json')
 bundle=read(a)
 exe=Path(bundle['ios']['path'])/'SkyArcApple'
 demand(sha(a.read_bytes())==receipt['package'] and receipt['verified'] and sha(exe.read_bytes())==bundle['ios']['exe']==receipt['input_exe'],'binary')
 engines=T/'jobs/F1/R2/F1'
 original=engines/'patch.py'
 transform=runpy.run_path(str(original))['transform']
 target=P/('R1' if arm=='FS' else 'R2')
 mode={'FS':'split','F':'on'}[arm]
 manifest={'exe':receipt['input_exe'],'source':sha(original.read_bytes()),'arm':arm,'libs':{}}
 with exe.open('rb') as fp,mmap.mmap(fp.fileno(),0,access=mmap.ACCESS_READ) as mm:
  for lib in ['daylight','clear_dusk','hardware','nocturnal','night']:
   name=lib+'.metal'
   base=(H/'baseline/A1'/name).read_text()
   old=base if arm=='FS' else (P/'R1'/name).read_text()
   rebuilt=transform(base,mode)
   demand(rebuilt.encode()==(W/'graphics/src/apple/bench219'/arm/name).read_bytes()==(engines/mode/name).read_bytes(),name)
   demand(mm.find(base.encode())>=0 and mm.find(rebuilt.encode())>=0,'absent '+name)
   for bad in [base+' ',rebuilt]:
    try:transform(bad,mode)
    except ValueError:continue
    raise AssertionError('accepted altered input')
   (target/name).write_text(rebuilt)
   (target/(name+'.diff')).write_text(''.join(difflib.unified_diff(old.splitlines(True),rebuilt.splitlines(True),'A' if arm=='FS' else 'FS',arm)))
   manifest['libs'][lib]={'A':sha(base.encode()),arm:sha(rebuilt.encode())}
   print(arm,lib,sha(rebuilt.encode())[:12],'binary OK',flush=True)
 (target/'pins.json').write_text(json.dumps(manifest,indent=2))
if __name__=='__main__':generate(sys.argv[1])
