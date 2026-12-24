from pathlib import Path
from collections import defaultdict,Counter
import csv,json,sys,hashlib,re,itertools
import numpy as np
if not __debug__:raise RuntimeError('verification disabled')
D=Path(__file__).resolve().parents[2]; L=D/'maclab'
def read(p):
 with p.open()as f:return list(csv.DictReader(f))
def write(p,rows):
 with p.open('x')as f:
  w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def link_check(log,expected):
 assert log.count('LAB_LINK,')==len(expected)
 assert [r[r.index('LAB_LINK,'):]for r in log.splitlines()if 'LAB_LINK,' in r]==expected
def check(group,basekey,lock,arms,exp,tag=None):
 pin={}
 def track(p):
  assert p.is_file()and not p.is_symlink()
  pin[str(p.relative_to(D))]=sha(p);return sha(p)
 assert track(lock)==basekey
 for ln in lock.read_text().splitlines():
  dig,f=ln.split('  ');assert track(D/f)==dig
 profiles=[k for k in arms];assert profiles[0]=='F'
 h={k:track(f)for k,f in arms.items()}
 assert h['F']=='d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378'
 ref=L/'r2p-f'; serials=[211,325,490,565,610]
 paths=[D/'jobs/A1/pages.csv',D/'jobs/D3/r2/expected_f.csv',ref/'platform.txt',ref/'observed.csv',D/'analysis/lab2a/signed.csv']
 for p in paths:track(p)
 pages={int(r['page']):r for r in read(paths[0])};assert len(pages)==22
 model=defaultdict(list);sig=lambda r:tuple(int(r[k])for k in ('page','first_index','end_index','index_bytes'))
 for r in read(paths[1]):model[int(r['serial'])].append(sig(r))
 old=read(paths[3]);assert len(old)==10
 discover={(int(x['serial']),int(x['x']),int(x['y'])):tuple(int(x['d'+c]) for c in 'RGBA')for x in read(paths[4]) if x['left']=='r2p-f'and x['right']=='r2p-p1b'}
 assert len(discover)==8
 geo={};imgs={};frames=[];pos=Counter()
 for ix,row in enumerate(exp):
  assert sorted(row)==sorted(profiles)
  for slot,arm in enumerate(row):
   pos[slot,arm]+=1
   grp=group+chr(97+ix);name=grp+'-'+arm.lower();ld=L/name;lg=D/'logs'/f'{name}.log'
   for p in [lg,ld/'draws.csv',ld/'routes.csv',ld/'platform.txt',ld/'observed.csv']:track(p)
   log=lg.read_text()
   assert log.count('test result: ok. 1 passed; 0 failed;')==1 and '5038538 triangles'in log
   assert (ld/'platform.txt').read_bytes()==paths[2].read_bytes()
   mode='F' if arm=='F'else ('GLASS' if tag is not None else 'P1B')
   const='231:bool:true' if arm=='FC'else 'none'
   namefn='n01_facade_fs' if tag is None else tag
   expected=[] if arm=='F' else [f'LAB_LINK,{mode},2,{h[arm]},{namefn},{arm},{const}']
   link_check(log,expected)
   routes=[list(map(int,l.split('LAB_ROUTE,')[1].split(',')))for l in log.splitlines() if 'LAB_ROUTE,'in l]
   assert len(routes)==110
   d=defaultdict(list)
   for r in read(ld/'draws.csv'):
    assert r['rep']=='1';d[int(r['serial'])].append(r)
   assert sorted(d)==serials
   a=read(ld/'observed.csv');b=read(ld/'routes.csv')
   assert len(a)==len(b)==10 and sorted(q.name for q in ld.glob('*.bgra'))==[f'{s}-0001.bgra' for s in serials]
   for j,s in enumerate(serials):
    eligible={}
    for i,(p,nv,n31,vc,ic,num,iw,sel) in enumerate(routes[j*22:(j+1)*22],1):
     assert p==i and nv>0 and vc and ic
     assert iw==int(pages[p]['width'])and num==3*int(pages[p]['triangles']) and (n31>0)==(int(pages[p]['n31'])>0)
     assert sel==int(arm!='F' and (tag is not None or n31==0))
     assert geo.setdefault(p,(nv,n31,vc,ic,num,iw))==(nv,n31,vc,ic,num,iw)
     eligible[p]=sel
    assert list(map(sig,d[s]))==model[s]
    assert all(int(r['alternate'])==eligible[int(r['page'])] for r in d[s])
    uses=sum(int(r['alternate'])for r in d[s])
    for rep in [0,1]:
     z=2*j+rep;ob=a[z];rt=b[z]
     assert all(ob[k]==u for k,u in old[z].items()if k not in ('cpu_ms','gpu_start','gpu_end','gpu_ms'))
     assert (int(ob['serial']),int(ob['rep']),ob['rt'],ob['planar'],ob['sha'])==(s,rep,'true','true',h['F'])
     assert all(rt[k]==ob[k] for k in ('serial','rep','role','library'))
     assert rt['mode']==mode and rt['shader']==h[arm] and int(rt['pages'])==22 and int(rt['switches'])==2*int(arm!='F' and tag is None)
     assert int(rt['active_draws'])==uses and (uses>0)==(arm!='F')
    p=ld/f'{s}-0001.bgra';digest=track(p)
    assert p.stat().st_size==1536*1081*4
    imgs[grp,arm,s]=(p,digest)
    frames.append(dict(run=name,arm=arm,serial=s,slot=slot+1,draws=len(d[s]),alternate=uses,sha256=digest))
 assert set(pos.values())=={len(exp)//len(profiles)}
 pairs=[];points=[]
 for k,s in enumerate(serials):
  names=[(group+chr(97+i),arm,s)for i in range(len(exp))for arm in profiles]
  pix={u:np.fromfile(imgs[u][0],'u1').reshape(1081,1536,4)for u in names}
  for lt,rt in itertools.combinations(names,2):
   if profiles.index(lt[1])>profiles.index(rt[1]):lt,rt=rt,lt
   va,vb=imgs[lt][1],imgs[rt][1]
   dl={}
   if va!=vb:
    diff=pix[rt].astype('i2')-pix[lt]
    y,x=np.nonzero(diff.any(2))
    dl={(s,int(j),int(i)):tuple(map(int,diff[i,j,[2,1,0,3]]))for i,j in zip(y,x)}
   left,right=['-'.join(a[:2])for a in (lt,rt)]
   for (_,x,y),v in dl.items():points.append(dict(left=left,right=right,serial=s,x=x,y=y,**dict(zip(['dR','dG','dB','dA'],v))))
   replay=dl=={a:v for a,v in discover.items() if a[0]==s}
   pairs.append(dict(left=left,right=right,a=lt[1],b=rt[1],same_block=int(lt[0]==rt[0]),serial=s,diff=len(dl),peak=max((abs(e)for v in dl.values()for e in v),default=0),r2p_same=int(replay)))
 total=[]
 for a,b in itertools.combinations_with_replacement(profiles,2):
  chosen=[r for r in pairs if (r['a'],r['b'])==(a,b)]
  total.append(dict(a=a,b=b,pairs=len(chosen),different=sum(bool(r['diff'])for r in chosen),pixels=sum(r['diff'] for r in chosen),peak=max(r['peak']for r in chosen),r2p_match=sum(r['r2p_same'] for r in chosen)))
 return pin,frames,pairs,points,total,geo
def emit(out,results):
 pin,frames,pairs,points,total,geo=results
 out.mkdir()
 write(out/'frames.csv',frames);write(out/'pairs.csv',pairs);write(out/'summary.csv',total)
 if points:write(out/'signed.csv',points)
 write(out/'geo.csv',[dict(page=i,vertices=v[0],v31=v[1],vcrc=v[2],icrc=v[3],indices=v[4],bytes=v[5])for i,v in geo.items()])
 (out/'SHA256SUMS').write_text(''.join(h+'  '+q+'\n'for q,h in sorted(pin.items())))
 print((out/'summary.csv').read_text())
if __name__=='__main__':
 arms={'F':D/'work/labfc/graphics/src/apple/bench219/F/daylight.metal',**{k:D/f'jobs/B2/constants/out/daylight-{k}.metal'for k in ['COPY','TRUE','FC']}}
 exp=[[list(arms)[ord(c)-65]for c in row]for row in ['ABCD','BDAC','CADB','DCBA']]
 emit(D/'analysis'/sys.argv[1],check('r3','7b97ff2ec170ec609e4d9e59378b3a837b638ccaf4e2bf2d214d029d6d152f57',L/'fc-lock.sha256',arms,exp))
