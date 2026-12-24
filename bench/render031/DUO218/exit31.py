"""Inspect the actual transition. Mac only. Every comparison uses the same source poses.
Includes clearing skipped mirrors and a second group retaining their stale pixels.
Image processing is diagnostic, excluded from flight and presentation times."""
from pathlib import Path
import sys,os,subprocess,json,csv
sys.path.insert(0,os.environ['K'])
from data31 import D,R,digest,read,save
from pixel31 import compare
from itertools import combinations
K=Path(os.environ['K'])
def proof_on(frame,enabled,pulse):
 return enabled and not(pulse and (frame==565 or 589<=frame<=591 or 602<=frame<=606 or frame>=626))
def cases(period,q,mobile,clear,order,pulse=False):
 exe="switch31" if pulse else "skyLight3"
 first=list(range(549,630))
 indices=[0,186,258,429,488,489,504,534]+first
 if not clear:indices=list(range(548,569))+[580,601,619,629]
 if pulse:indices=list(range(549,630))
 env={**os.environ,'EXE':exe,'DIAG_SETTLE':'1','DIAG_FRAMES':','.join(map(str,indices))}
 for x in ('MAC_FULL','DIAG_SPATIAL','SKYARC_MOBILE_BUDGET','USE_SEA','SS07','SS07_AUDIT'):env.pop(x,None)
 env.pop('DIAG_RESTORE',None)
 if pulse:env['DIAG_RESTORE']='pulse'
 if not mobile:env['MAC_FULL']='1'
 if q==1:env['DIAG_SPATIAL']='1'
 group=f'exit31P{period}Q{q}R{int(mobile)}C{int(clear)}{order}'
 if pulse:group='restore'+group
 paths=[];frames=[];poses=[];members=[]
 mode='photo'if clear else 'time'
 for i,x in enumerate(order):
  arm='A'if x=='A'else'SEA'
  spec=f'{arm}:{period}:{q}:{mode}:{group}{i+1}'
  path=D/'nora'/spec.replace(':','-')
  if not (path/'ok').is_file():
   subprocess.run([sys.executable,'-B',K/'nora.py',spec],env=env,check=True,cwd=K)
  meta=json.loads((path/'run.json').read_text())
  raw=read(path/'raw.csv');resident=read(path/'resident.csv');scene=path/'log'
  assert meta['sea']==str(int(x=='B')) and meta['exe']==digest(D/'bin'/exe) and meta['spec']==spec
  assert meta['options']['DIAG_SETTLE']=='1' and meta['options']['DIAG_FRAMES']==env['DIAG_FRAMES']
  assert all(digest(D/'proof'/'AA'/k)==v for k,v in meta['libs'].items())and len(meta['libs'])==7
  assert ('5038538 triangles' if mobile else '8772752 triangles')in scene.read_text()
  assert 'Mac spatial active='+str(q==1).lower() in scene.read_text()
  assert len(raw)==len(resident)==690
  if pulse:
   assert meta['options']['DIAG_RESTORE']=='pulse'
   assert 'pulse_restore=true allow_proof='+str(x=='B').lower() in scene.read_text()
  use=[int(a['frame'])for a in raw if a['skip']=='1']
  assert use==[j for j in range(557,630) if proof_on(j,x=='B',pulse)],(spec,len(use),use[:6])
  assert all(int(r['proof'])==int(proof_on(int(r['frame']),x=='B',pulse)) and int(r['skip'])+int(r['planar'])==1 for r in raw)
  if pulse and x=='B':
   assert [j for j in range(558,630) if j-1 in use and j not in use]==[565,589,602,626]
  assert scene.read_text().count('211 clear elided mirror')==len(use)*int(clear)
  assert all((path/f'frame-{j:04d}.png').exists()for j in indices)
  pose=[tuple(r[z] for z in 'id frame t x y z cx cy cz speed agl bank throttle gear lib quality period'.split())for r in raw]
  if i:assert pose==poses[0]
  poses.append(pose);paths.append(path);frames.append(raw);members.append(resident)
 res=[];high=[]
 for n in indices:
  j=n+60
  settled=all(a[j]['pending']=='0'for a in frames)
  resident=len(set(k[j]['keys']for k in members))==1
  hashset={}
  same=[];cross=[]
  for l,r in combinations(range(len(paths)),2):
   lhs=paths[l]/f'frame-{n:04d}.png';rhs=paths[r]/lhs.name
   for h in (lhs,rhs):
    if h not in hashset:hashset[h]=digest(h)
   diff=compare(lhs,rhs) if hashset[lhs]!=hashset[rhs] else dict(changed=0,peak=0,gt2=0,gt8=0,gt32=0,alpha=0,shaA=hashset[lhs],shaB=hashset[rhs])
   a=dict(group=group,period=period,q=q,mobile=int(mobile),clear=int(clear),order=order,frame=n,second=n/30,settled=int(settled),resident=int(resident),same_arm=int(order[l]==order[r]),lhs=paths[l].name,rhs=paths[r].name,l_skip=frames[l][j]['skip'],r_skip=frames[r][j]['skip'])
   res.append(dict(a,**diff))
   (same if order[l]==order[r] else cross).append(diff['peak'])
  if max(cross)>max(same) and resident and settled:high.append((n,max(cross),max(same)))
 save('Duo218-Mac-'+group+'.csv',res)
 print(group,len(indices),'frames',sum(r['resident']*r['settled']for r in res)//6,'matched','cross-only',high[:9],'total',len(high),flush=True)
 if high:
  (D/'duo-now'/('review-'+group+'.json')).write_text(json.dumps(high))
if __name__=='__main__':
 assert os.environ['EXCLUSIVE217']=='1'
 p,q,m,c,o=sys.argv[1:]
 assert o in ('ABBA','BAAB')and p in '01' and q in '12'and m in '01'and c in '01'
 cases(int(p),int(q),int(m),int(c),o,pulse=os.getenv("RESTORE_MODE")=="pulse")
