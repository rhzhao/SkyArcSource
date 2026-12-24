from pathlib import Path
import hashlib,os,plistlib,subprocess
t=Path(os.environ['t'])
out=Path("reports/isolation172/checks")
a=Path.home()/'Applications/SkyArc-Apple'
with (out/'packaging.txt').open('w') as f:
 for kind in ['iPhoneOS','MacOSX']:
  entries=[]; data=[]
  for n in (172,173,174):
   path=(t if n==173 else a)/f'Build{n}'/kind/'SkyArc Apple.app'
   if kind=='MacOSX':
    subprocess.run(['codesign','--verify','--deep','--strict',path],check=True)
    path/='Contents'
   info=plistlib.loads((path/'Info.plist').read_bytes())
   exe=(path/('MacOS' if kind=='MacOSX' else '')/'SkyArcApple').read_bytes()
   markers=[b'ISO geometry',b'ISO ready',b'proxy materials',b'unknown diagnostic pipeline',b'reflectWater(',b'step,variant,block,slot,rep,pose,segment_s']
   assert all((x in exe)==(n==173) for x in markers)
   assert info['CFBundleVersion']==str(n)
   print(kind,n,info['CFBundleShortVersionString'],info['CFBundleIdentifier'],hashlib.sha256(exe).hexdigest(), 'signed macOS verified' if kind=='MacOSX' else 'before iOS signing','6 diagnostic markers' if n==173 else '0 diagnostic markers',file=f)
   if n!=173:
    entries.append(info)
    data.append({p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in path.rglob('*') if p.is_file() and p.name not in ('Info.plist','CodeResources')})
  diff=[x for x in entries[0].keys()|entries[1].keys() if entries[0].get(x)!=entries[1].get(x)]
  assert diff==['CFBundleVersion']
  print('Plist changes 172 vs 174',kind,diff,file=f)
  if kind=='iPhoneOS':assert data[0]==data[1]
  print('Other file differences excluding CodeResources', [x for x in data[0].keys()|data[1].keys() if data[0].get(x)!=data[1].get(x)],file=f)
