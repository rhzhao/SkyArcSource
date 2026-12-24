"""Re-read the two fixed arm matrices, with exact membership and signed reconstruction.
Historical uploads only. An override is used only in memory for rejection tests.
Requires the frozen lists in this file. Does not grant promotion even on success.
"""
from pathlib import Path
import csv, io, hashlib,sys,re,json,itertools,math,collections
import numpy as np
if not __debug__ or not sys.dont_write_bytecode: raise RuntimeError('use python3 -B; no -O')
D=Path(__file__).resolve().parents[2]
points=[211,325,490,565,610]
rect={'r3':(['F','COPY','TRUE','FC'],['ABCD','BDAC','CADB','DCBA']),'gl3':(['F','COPY','HLP'],['ABC','BCA','CAB','ACB','BAC','CBA'])}
lists={
 'analysis/fc1/SHA256SUMS':'84eeff2e854a7adf564cf86e0061ac42c11ba9f6ce6334d536984d6373dca818',
 'analysis/glass1/SHA256SUMS':'a0370b1a72633c195834bf04536e7d71e017251fb091df36541593d0559db2a9',
 'analysis/history1/inputs.sha256':'c5ac11bec97af568c2e8440f9736a147443eb8107414fdd717db98fc1ee20fc7',
 'analysis/review3.sha256':'746c8e678ea3c3967d74402d2db8e456db11c2e67a97ecd52c1c97ef6b9f42c9',
 'jobs/A2/final/handoff.sha256':'52d1df893a55cee8321a66bb627ec64449c4f2229f9de27422afb5c208e80660'
}
pins={}
def sha(x):return hashlib.sha256(x).hexdigest()
def raw(name,key=None):
 p=D/name
 assert not Path(name).is_absolute() and p.resolve(strict=True)==p and p.is_file() and p.stat().st_nlink==1,name
 buf=p.read_bytes();h=sha(buf)
 assert pins.setdefault(name,h)==h and (key is None or key==h),name
 return buf
def rows(b,header=None):
 f=csv.reader(io.StringIO(b.decode()),strict=True)
 keys=next(f);assert len(set(keys))==len(keys) and (header is None or ','.join(keys)==header)
 ret=[]
 for v in f:
  assert len(v)==len(keys)
  ret.append(dict(zip(keys,v)))
 return ret
def store(p,data):
 with p.open('x')as out:
  f=csv.DictWriter(out,fieldnames=list(data[0]));f.writeheader();f.writerows(data)
def inventory():
 counts={}
 for doc,key in lists.items():
  seen=set()
  for line in raw(doc,key).decode().splitlines():
   h,s=line.split('  ',1)
   assert s not in seen and re.fullmatch('[0-9a-f]{64}',h) and Path(s).as_posix()==s
   seen.add(s)
   raw(('jobs/A2/final/' if doc.startswith('jobs/A2/') else '')+s,h)
  counts[doc]=len(seen)
 assert list(counts.values())==[179,207,1111,38,11]
 fpath='analysis/fc1'
 assert {q.name for q in (D/fpath).iterdir()}=={q.name for q in (D/(fpath+'b')).iterdir()}=={'frames.csv','geo.csv','pairs.csv','signed.csv','summary.csv','SHA256SUMS'}
 for q in (D/fpath).iterdir():
  assert raw(fpath+'/'+q.name)==raw(fpath+'b/'+q.name)
 ht=rows(raw('analysis/lab2a/historical.csv','b2a26a9158037ac867a8e16e754258813dcddc0b919f179b4a4b62cc3308cb18'))
 assert [int(i['points'])for i in ht]==[28,109,442,1488,0] and all(r['rgba_disagreement']=='0'for r in ht)
 return counts
def image(b):
 assert len(b)==1536*1081*4
 return np.frombuffer(b,'u1').reshape(1081,1536,4)
def delta(a,b):
 if a is b or a==b:return {}
 diff=image(b).astype('int16')-image(a)
 y,x=np.nonzero(diff.any(2))
 return {(int(c),int(r)):tuple(map(int,diff[r,c,[2,1,0,3]]))for r,c in zip(y,x)}
class Reference:
 def __init__(self):
  self.host=raw('maclab/r2p-f/platform.txt')
  self.f=rows(raw('maclab/r2p-f/observed.csv'))
  assert len(self.f)==10
  self.geo=rows(raw('analysis/fc1/geo.csv','869df348d6fe200e411d9c5efc29939cb41c82643bbe203c563b6a86bc54e8eb'))
  assert len(self.geo)==22
  pages=rows(raw('jobs/A1/pages.csv'))
  assert len(pages)==22
  for i,(p,q)in enumerate(zip(pages,self.geo),1):
   assert p['page']==q['page']==str(i) and p['width']==q['bytes'] and int(q['indices'])==3*int(p['triangles'])
   assert int(q['v31'])==(192 if i==19 else 0)and int(p['n31'])==(96 if i==19 else 0)
  self.draws=collections.defaultdict(list)
  for r in rows(raw('jobs/D3/r2/expected_f.csv')):
   self.draws[int(r['serial'])].append([r[k]for k in ('page','first_index','end_index','index_bytes')])
  self.shader={}
  for group,(arms,_)in rect.items():
   self.shader[group,'F']=sha(raw(f'work/{"labglass"if group=="gl3"else "labfc"}/graphics/src/apple/bench219/F/daylight.metal'))
   assert self.shader[group,'F']=='d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378'
   for a in arms[1:]:
    self.shader[group,a]=sha(raw(f'jobs/{"A2/fix"if group=="gl3"else "B2/constants"}/out/daylight-{a}.metal'))
  self.discovery={s:delta(raw(f'maclab/r2p-f/{s}-0001.bgra'),raw(f'maclab/r2p-p1b/{s}-0001.bgra'))for s in points}
  assert [len(p) for p in self.discovery.values()]==[6,1,0,1,0]
  disc=[q for q in rows(raw('analysis/lab2a/signed.csv')) if (q['left'],q['right'])==('r2p-f','r2p-p1b')]
  assert len(disc)==8
  for s in points:
   assert self.discovery[s]=={(int(q['x']),int(q['y'])):tuple(int(q['d'+c]) for c in 'RGBA')for q in disc if int(q['serial'])==s}
def getrun(name):
 p='maclab/'+name+'/'
 keys=['observed.csv','routes.csv','draws.csv','platform.txt']+[f'{x}-0001.bgra'for x in points]
 if name.startswith('gl3'):keys+=['EXPERIMENT.txt']
 assert set(keys)=={a.name for a in (D/p).iterdir()}
 run={k:raw(p+k)for k in keys};run['log']=raw('logs/'+name+'.log')
 return run
def parse(ref,group,name,arm,slot,files):
 glass=group=='gl3'
 assert arm in rect[group][0] and name.startswith(group) and name.endswith('-'+arm.lower())
 assert set(files)=={'log','observed.csv','platform.txt','draws.csv','routes.csv',*(f'{x}-0001.bgra'for x in points)}|({'EXPERIMENT.txt'}if glass else set())
 mode='F' if arm=='F'else('GLASS'if glass else 'P1B')
 if glass:
  assert files['EXPERIMENT.txt'].decode()==f'macOS only; daytime; host library F plus measured route {mode}/{arm}; requires routes.csv, LAB_LINK, LAB_ROUTE, draws.csv; never grade as F by platform.txt alone.'
 assert files['platform.txt']==ref.host
 src=ref.shader[group,arm]
 log=files['log'].decode()
 assert log.count('test result: ok. 1 passed; 0 failed;')==1 and '5038538 triangles'in log
 key='hlp_facade_fs'if glass else'n01_facade_fs';cv='231:bool:true'if arm=='FC'else'none'
 expect=[]if arm=='F'else [f'LAB_LINK,{mode},2,{src},{key},{arm},{cv}']
 assert log.count('LAB_LINK,')==len(expect) and [r[r.index('LAB_LINK,'):]for r in log.splitlines()if 'LAB_LINK,'in r]==expect
 routes=[r[r.index('LAB_ROUTE,'):]for r in log.splitlines()if 'LAB_ROUTE,'in r]
 assert len(routes)==110 and log.count('LAB_ROUTE,')==110
 plan=[str(int(arm!='F' and (glass or p['v31']=='0')))for p in ref.geo]
 assert routes==[','.join(['LAB_ROUTE',*r.values(),a])for r,a in zip(ref.geo,plan)]*5
 obs=rows(files['observed.csv'],','.join(ref.f[0]))
 meta=rows(files['routes.csv'],'serial,rep,role,mode,library,shader,pages,active_draws,switches')
 draws=rows(files['draws.csv'],'serial,rep,page,first_index,end_index,index_bytes,alternate')
 assert len(meta)==len(obs)==10 and len(draws)==sum(len(ref.draws[s])for s in points)
 assert [list(q.values())for q in draws]==[[str(s),'1',*r,plan[int(r[0])-1]]for s in points for r in ref.draws[s]]
 flips=lambda v:sum(a!=b for a,b in zip(v,v[1:]))
 out=[];images={}
 for i,s in enumerate(points):
  alt=[plan[int(q[0])-1]for q in ref.draws[s]]
  uses=alt.count('1')
  assert bool(uses)==(arm!='F')
  for rep in (0,1):
   idx=2*i+rep;r=obs[idx]
   assert all(r[k]==v for k,v in ref.f[idx].items() if k not in ('cpu_ms','gpu_ms','gpu_start','gpu_end'))
   assert all(math.isfinite(float(r[k]))and float(r[k])>0 for k in ('cpu_ms','gpu_ms','gpu_start','gpu_end'))
   assert float(r['gpu_end'])>float(r['gpu_start'])
   assert [r[k]for k in ('serial','rep','role','library','origin','rt','planar','sha')]==[str(s),str(rep),'read'if rep else'warm','2','F','true','true',ref.shader[group,'F']]
   assert list(meta[idx].values())==[str(s),str(rep),r['role'],mode,'2',src,'22',str(uses),str(flips(plan))]
  img=files[f'{s}-0001.bgra'];image(img);images[s]=img
  out.append(dict(run=name,serial=s,slot=slot,host='F',control=arm,mode=mode,acquisition='original-label'if glass else'derived-label',page_switches=flips(plan),drawn_switches=flips(alt),draws=len(alt),alternate=uses,src=src,image=sha(img)))
 return out,images
def verdict(ref,group,s,dl):
 return {}if group=='gl3' else {'discovery_hit':int(bool(dl)and dl==ref.discovery[s])}
def main(out):
 assert re.fullmatch('[a-z][a-z0-9_-]{2,34}',out)
 root=D/'analysis'/out;assert root.parent.resolve(strict=True)==root.parent
 root.mkdir(exist_ok=False)
 counts=inventory();ref=Reference()
 history=[]
 for group,(arms,perms)in rect.items():
  cells=[];imgs={};frames=[];pairs=[];pts=[];summary=[]
  sub=root/group;sub.mkdir()
  for i,block in enumerate(perms):
   assert sorted(block)==list('ABCD'[:len(arms)])
   for slot,key in enumerate(block,1):
    a=arms[ord(key)-65];name=group+chr(97+i)+'-'+a.lower()
    data,pix=parse(ref,group,name,a,slot,getrun(name))
    if group=='r3':
     (sub/name).mkdir()
     (sub/name/'EXPERIMENT.txt').write_text(f'DERIVED AFTER CAPTURE | {name} | host F | observed {data[0]["mode"]}/{a} | see frames.csv, LAB_LINK, LAB_ROUTE, draws.csv. Original arm flag was not compulsory. No retroactive certification.\n')
    frames+=data
    for s in points:
     pixkey=sha(pix[s]);filename=f'maclab/{name}/{s}-0001.bgra'
     assert pins[filename]==pixkey
     imgs.setdefault((s,pixkey),pix[s]);cells.append((s,arms.index(a),i,name,pixkey))
  for s0,rows0 in itertools.groupby(sorted(cells),key=lambda a:a[0]):
   for (s,l,i,x,h1),(_,r,j,y,h2)in itertools.combinations(rows0,2):
    dl=delta(imgs[s,h1],imgs[s,h2])
    pairs.append(dict(a=arms[l],b=arms[r],left=x,right=y,serial=s,same_block=int(i==j),px=len(dl),peak=max((abs(c)for v in dl.values()for c in v),default=0),**verdict(ref,group,s,dl)))
    pts.extend(dict(left=x,right=y,serial=s,x=u,y=v,dR=d[0],dG=d[1],dB=d[2],dA=d[3])for(u,v),d in dl.items())
  for a,b in itertools.combinations_with_replacement(arms,2):
   for scope in ['paired','cross_product']:
    q=[r for r in pairs if (r['a'],r['b'])==(a,b) and(scope=='cross_product'or r['same_block'])]
    if not q:continue
    summary.append(dict(a=a,b=b,scope=scope,n=len(q),different=sum(bool(t['px'])for t in q),px=sum(t['px']for t in q),peak=max(t['peak']for t in q),**({'discovery_hits':sum(t['discovery_hit']for t in q)}if group=='r3'else{})))
  assert len(pairs)==len(perms)*len(arms)*(len(perms)*len(arms)-1)*5//2
  store(sub/'frames.csv',frames);store(sub/'pairs.csv',pairs);store(sub/'signed.csv',pts);store(sub/'summary.csv',summary)
  print(group,len(frames),len(pairs),sum(a['drawn_switches']for a in frames))
  history+=summary
 raw('tools/lab4/read.py')
 (root/'inputs.sha256').write_text(''.join(h+'  '+s+'\n'for s,h in sorted(pins.items())))
 print(json.dumps(counts),'total',len(pins))
if __name__=='__main__': main(sys.argv[1])

