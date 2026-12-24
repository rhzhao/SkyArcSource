import sys,os,json,time
from pathlib import Path
d=Path(os.environ['D']);p=d/'duo-now'
n=max(p.glob('*priority.txt'),key=lambda f:f.stat().st_mtime)
j=json.loads((d/'timeline.jsonl').read_text().splitlines()[-1])
print(time.strftime('%T'),j['event'],j['pid'],str(' '.join(j['argv']))[-58:],n.stem)
if (p/'priority.json').exists():print('pending',json.loads((p/'priority.json').read_text())['tag'])
print(' '.join(f.stem for f in sorted(p.glob('mac-rc2*'))),'receipt',(p/'receipt.json').exists())
for log in [n,*p.glob('install-and-first*.txt')]:
 for r in log.read_text(errors='ignore').splitlines()[-int(sys.argv[1]if len(sys.argv)>1 else 3):]:
  if any(key in r for key in ('identifier','Identifier','/private/','--device','CoreDevice','appPID','token','UDID')):continue
  print(r[:160])
r=list((p/'runs').glob('*/run.json'))
if r:
 last=max(r,key=lambda f:f.stat().st_mtime).parent
 print('runs',len(list((p/'runs').glob('*/complete.json'))),'of',len(r),'last',last.name,'elapsed',round(time.time()-(last/'run.json').stat().st_mtime,2))
 for x in [last/'launch.log']:
  if x.exists():
   for line in x.read_text(errors='replace').splitlines()[-2:]:
    if line.startswith(('Duo','Nora','SkyArc','Metal','Scene','Error','A1','thread')):print(line[:130])
