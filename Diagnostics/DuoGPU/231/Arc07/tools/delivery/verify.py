"""Read-only closure check. Does not connect to any device."""
from prepare import *
import datetime,shlex
def check():
 def J(p):return json.loads(p.read_bytes())
 def sha(f):
  st=hashlib.sha256()
  with f.open('rb')as fd:
   for chunk in iter(lambda:fd.read(4194304),b''):st.update(chunk)
  return st.hexdigest()
 def chk(group,base,links,freeze=None):
  assert links
  n=len(links);size=0
  for key,sig in links.items():
   f=base/key
   if not f.is_file():bad.append((group,key,'missing'));continue
   if f.is_symlink():bad.append((group,key,'symlink'));continue
   size+=f.stat().st_size
   if sha(f)!=sig:bad.append((group,key,'changed'))
  return {'name':str(group),'files':n,'bytes':size,'origin':str(base),'pinned':sha(freeze) if freeze else None}
 def pin(f,base):
  ss=f.read_text().splitlines()
  assert ss and all('  'in q for q in ss),f
  pairs=[s.split('  ',1)for s in ss];lk={k:v for v,k in pairs}
  assert len(pairs)==len(lk),f
  return chk(str(f.relative_to(D))if D in f.parents else str(f.relative_to(P)),base,lk,f)
 bad=[];checks=[]
 s=D/'snapshots/b231';device=D/'device'
 source=s/'source.sha256';audit=J(s/'audit.json')
 assert audit['source']==sha(source) and audit['spec']==sha(s/'spec.json')
 installed=J(device/'installed-231.json');ok=J(device/'readback-231.json')
 assert installed['verified'] and installed['build']==ok['build']==231 and installed['old']==230 and installed['version']==ok['version']=='0.10.38'
 assert ok['matched']and ok['connection']=='wired'and ok['bundle']==installed['bundle']=='org.skyarc.flightlab'
 assert installed['input_exe']==audit['ios']['tree']['SkyArcApple']and installed['audit']==sha(s/'audit.json')
 assert len(list(device.glob('attempt-*')))==1
 checks.append(pin(source,D/'work/f231'))
 for plat in ('ios','mac'):
  v=audit[plat];p=Path(v['app'])
  assert D/'packages' in p.parents
  checks.append(chk('231 '+plat,p,v['tree'],s/'audit.json'))
 for f in sorted(s.glob('*.sha256')):
  if f!=source:checks.append(pin(f,D))
 ledger=rows(read(E/'ledger.csv'))
 assert len(ledger)==11==len(list(device.glob('start-*.json')))==len(list((D/'runs').iterdir()))
 assert {r['name']for r in ledger}=={p.name for p in (D/'runs').iterdir()}
 assert [n for n,r in enumerate(ledger,1) if r['status'].startswith('excluded')]==[1,8]
 assert sum(r['status']=='screen' for r in ledger)==7
 for i,r in enumerate(ledger,1):
  base=D/'runs'/r['name']
  rec=J(device/f'start-{i:02}.json')
  assert rec['name']==r['name']and rec['spec']==sha(base/'spec.json'),(i,r['name'])
  spec=J(base/'spec.json');assert spec['build']==231 and shlex.split(r['args'])==spec['args']
  if i>1:
   prev=J(D/'runs'/ledger[i-2]['name']/'ended.json')
   assert r['start']==rec['at'] and prev['at']==ledger[i-2]['end']
   elapsed=datetime.datetime.fromisoformat(rec['at']).timestamp()-prev['epoch']
   assert elapsed==float(r['cooldown_s']) and elapsed>=180,(i,elapsed,r['cooldown_s'])
  assert int(r['remaining'])==20-i
  if i<=9:
   if i in (1,8):
    src=base/'exception.json';files=J(src)['files'];assert 'thermal' in J(src)['reason']
   else:
    src=base/'record.json';zz=J(src);files=zz['hashes']
    assert zz['arm']=='F'and zz['connection']=='wired'and zz['period']==0 and zz['build']==231 and zz['battery']==[2]and zz['heat']==([1]if i in (2,9)else[0])
  else:
   src=device/(r['name']+'-seal.json');files=J(src)['files']
  checks.append(chk('launch '+r['name'],base,files,src))
 assert J(D/'runs/11-ordinary/park.json')['arguments']==[] and (D/'STOP').exists()
 sr=D/'analysis/screen11'
 checks.append(chk('screen11',sr,J(sr/'final-proof.json')['files'],sr/'final-proof.json'))
 agree=rows(read(E/'reconcile.csv'));assert len(agree)==788 and all(a['agree']=='True'for a in agree)
 v=J(E/'drift.json');assert not v['can_claim_gain']and v['ranked']==[]and list(v['eligible_status'].values())==['unmatched']*5
 for f in sorted((D/'maclab').glob('*.sha256')):checks.append(pin(f,D))
 for k in ('n6final-formal','n6final-pilot','n6final-focus-formal','n6final-focus-pilot','n6final-locate','loc6v2','w5final-repeat','w5final-main'):
  p=D/'analysis'/k
  checks.append(pin(p/'results.sha256',p))
 for k in ('D1/r6','X1/r6','E2/r6','E2/r3','E2/final','E2/r4','E2/r5','E2/r5b'):
  p=D/'jobs'/k
  if (p/'handoff.sha256').exists():checks.append(pin(p/'handoff.sha256',p))
 for name in ('core-source.sha256','offline-source.sha256'):checks.append(pin(E/name,D))
 for k in ('kept','open','retired'):
  assert all(Path(r['path']).is_file()for r in rows(read(P/(k+'.csv'))))
 print(json.dumps(dict(checks=checks,bad=bad,rows=sum(v['files']for v in checks),min_idle=min(float(r['cooldown_s'])for r in ledger[1:])),indent=2))
 if bad:sys.exit(2)
if __name__=='__main__':check()
