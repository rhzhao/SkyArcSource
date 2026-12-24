"""Remove exactly the retired SkyArc release scratch products after recovery."""
from pathlib import Path
import os,runpy,plistlib,csv,sys,shutil
ops=Path(os.environ['H'])/'ops'
b=runpy.run_path(str(ops/'archive-clean.py'),run_name='helpers')
globals().update({k:b[k] for k in ('S','Y','H','digest','callers','independent','tree','free')})
assert __debug__ and sys.argv[1] in ('audit','finish')
live=S/'Applications/SkyArc-Apple/Build192'
report=Y/'release-check.txt'
assert digest(report)==(ops/'approve-release.sha256').read_text().split()[0]
for line in report.read_text().splitlines():
 ver,platform,expected,name=line.split(' ',3)
 p=Path(name)
 assert p.resolve()==p and live in p.parents and ver=='192' and digest(p)==expected
old=[Y/'restore192',Y/'restore192v3',Y/'ship/orig192',ops.parent/'ui/app']
approved={'AppIcon60x60@2x.png','AppIcon76x76@2x~ipad.png','SkyArc.icns','Assets.car','Info.plist','SkyArcApple','CodeResources'}
def snapshot(d):
 paths=sorted([d,*d.rglob('*')])
 tokens={p:tree(p) for p in paths}
 files=[p for p in paths if p.is_file()]
 sim=d==old[-1]
 assert set(p.name for p in d.iterdir())==({'iPhoneSimulator'} if sim else {'iPhoneOS','MacOSX'})
 assert all(p.name in approved and p.stat().st_nlink==1 and 'SkyArc Apple.app' in p.parts for p in files)
 assert len(files)==(6 if sim else 9)
 for p in files:
  if p.name=='Info.plist':
   desc=plistlib.loads(p.read_bytes())
   assert [desc[k] for k in ['CFBundleIdentifier','CFBundleVersion','CFBundleExecutable','CFBundleShortVersionString']]==['org.skyarc.flightlab.apple','192','SkyArcApple','0.10.20']
 assert len([p for p in files if p.name=='Info.plist'])==(1 if sim else 2)
 return tokens,files
before=free()
stats={}
for d in old:
 assert d!=live and independent(d,callers())
 tok,files=snapshot(d)
 stats[d]=tok,[(p, tok[p][2],digest(p)) for p in files]
 print('checked',d,len(files),sum(tok[p][2] for p in files),flush=True)
if sys.argv[1]=='finish':
 assert (ops/'recovered192').read_text().startswith('org.skyarc.flightlab 192 ')
 assert all((ops.parent/'release'/f'{mode}.ok').is_file() for mode in ('city','photos','timing'))
 assert not any('recovery.py' in s for s in os.popen("ps -axo command").read().splitlines() if not 'clean-superseded' in s and 'recovery.py' in s and 'ops/' in s)
 with (H/'retired-packages.csv').open('x') as f:
  w=csv.writer(f);w.writerow(('path','bytes','sha256'))
  for d,(tok,files) in stats.items():
   w.writerows(files);f.flush()
   assert snapshot(d)[0]==tok and independent(d,callers())
   shutil.rmtree(d)
   print('retired',d,flush=True)
 print('volume delta',free()-before)
