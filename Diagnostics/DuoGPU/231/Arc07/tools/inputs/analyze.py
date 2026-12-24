"""Audit a frozen offscreen F-only experiment, no performance use."""
from pathlib import Path
from collections import defaultdict,Counter
import hashlib,numpy as np, csv,io,sys,re,json,itertools,decimal
if not __debug__ or not sys.dont_write_bytecode:raise RuntimeError("use python3 -B")
D=Path(__file__).resolve().parents[2];L=D/'maclab'
full=[211,*range(289,349),490,*range(520,580),610]
mini=[296,314,322,325,333,523,524,530,534,550,558,565]
planes={'main':(6144,1081),'post':(6144,1081),'planar':(3072,541),'mainZ':(6144,1081),'planarZ':(3072,541),
        'shadow':(2048,512),'leaves':(6144,1536),'cloud':(6144,541),'globals':(768,1),'rev':(768,1)}
historic=['stage1-'+k for k in 'abc']
root=Path('analysis')
pins={};prev_end=decimal.Decimal(0);index={};fields=[];matches=[];pts=[];samples={}
sha=lambda v:hashlib.sha256(v).hexdigest()
def take(p,expected=None):
 assert p.resolve(strict=True)==p and p.is_file()and p.stat().st_nlink==1,p
 b=p.read_bytes();h=sha(b)
 assert expected is None or h==expected,p
 assert pins.setdefault(str(p.relative_to(D)),h)==h
 return b
def getrows(p):
 f=csv.reader(io.StringIO(take(p).decode()),strict=True)
 hdr=next(f)
 assert len(hdr)==len(set(hdr))
 res=[]
 for v in f:
  assert len(v)==len(hdr)
  res.append(dict(zip(hdr,v)))
 return res
def put(name,items,keys=None):
 with (root/name).open('x')as f:
  w=csv.DictWriter(f,fieldnames=list(keys or items[0]));w.writeheader();w.writerows(items)
def pinlist(filename,key):
 docs=take(D/filename,key).decode().splitlines()
 assert len(docs)==len(set(docs))
 for line in docs:
  h,n=line.split('  ',1);assert not Path(n).is_absolute()and (D/n).resolve().is_relative_to(D)
  take(D/n,h)
def time_check(x,prev):
 dec=decimal.Decimal
 a,b,c,t=[dec(x[k]) for k in ['gpu_start','gpu_end','gpu_ms','cpu_ms']]
 assert all(u.is_finite()and u>0 for u in (a,b,c,t))and prev<a<b
 assert abs((b-a)*1000-c)<=dec('0.0000015'),(a,b,c)
 return b
def pairs(v):return [(int(x['serial']),int(x['rep']))for x in v]
def command(rows):
 out=defaultdict(list)
 for r in rows:
  assert r['alternate']=='0'
  out[int(r['serial']),int(r['rep'])].append(tuple(v for k,v in r.items() if k not in ('serial','rep')))
 return out
def parse(name):
 global prev_end
 run=L/name;old=name in historic;short=name in ['i01','i02'];store=name in ['i02','i04']
 serials=mini if short else full;n=4 if short else 1
 ids=[(s,i)for s in serials for i in range(n)]
 text=take(D/'logs'/f'{name}.log').decode()
 assert '5038538 triangles'in text and 'LAB_LINK,'not in text and text.count('test result: ok. 1 passed; 0 failed;')==1
 take(run/'platform.txt','bedb42229dccb10f4fcf08284701c19f4de54558d4aadbeec1fad721e608e741')
 observed=getrows(run/'observed.csv');routes=getrows(run/'routes.csv')
 assert ids==pairs(observed)==pairs(routes)
 ref={int(r['serial']):r for r in getrows(L/'stage1-a'/'observed.csv')}
 draws=command(getrows(run/'draws.csv'));base=command(getrows(L/'stage1-a'/'draws.csv'))
 assert set(draws)==set(ids)
 master=['serial','rep','stored','shadow_refresh','tag','rowbytes','rows','sha']
 expected={run/f for f in ['platform.txt','observed.csv','routes.csv','draws.csv']}
 seen=defaultdict(list)
 if not old:
  take(run/'fixed.txt','113e01038961b2fff6e1defb437ae6aa76cc1c5b3cd81d67c81a1987d1ad94c6')
  expected|={run/'fixed.txt',run/'inputs.csv'}
  for item in getrows(run/'inputs.csv'):
   assert list(item)==master
   s,i=int(item['serial']),int(item['rep'])
   assert item['stored']==str(int(store)) and item['shadow_refresh']in('0','1')and(s,i)in ids
   seen[s,i].append(item)
  assert list(seen)==ids
 for pos,((s,i),o,z) in enumerate(zip(ids,observed,routes)):
  if not old:prev_end=time_check(o,prev_end)
  assert all(o[k]==v for k,v in ref[s].items() if k not in {'gpu_start','gpu_end','gpu_ms','cpu_ms','rep','uploads','charged'}),o
  if not short:assert (o['uploads'],o['charged'])==(ref[s]['uploads'],ref[s]['charged'])
  if i:assert o['uploads']==o['charged']=='0'
  assert draws[s,i]==base[s,0] and list(z.values())==[str(s),str(i),'read','F','2',o['sha'],'22','0','0']
  assert o['sha']=='d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378' and o['rt']==o['planar']=='true'
  stamp=f'{s:02}-{i:04}'
  r={}
  def putin(tag,f,sz,rawsha=None):
   assert tag not in r and f not in expected
   b=take(f,rawsha)
   assert len(b)==sz[0]*sz[1] and sz==planes.get(tag,sz)
   expected.add(f);h=pins[str(f.relative_to(D))]
   r[tag]=(f,h)
   fields.append(dict(run=name,serial=s,rep=i,tag=tag,bytes=len(b),sha256=h,path=str(f.relative_to(D))))
   return b
  if not old:
   inp=seen[s,i];tags=[x['tag']for x in inp]
   assert tags==['globals','rev','tiles','traffic','fine','cloud','shadow','leaves']+(['mainZ','planarZ']if store else []),tags
   assert len({x['shadow_refresh']for x in inp})==1
   for x in inp:
    tag=x['tag']
    b=putin(tag,run/'data'/f'{stamp}-{tag}.bin',(int(x['rowbytes']),int(x['rows'])),x['sha'])
    if tag=='traffic':assert len(b)%44==0
    if tag=='tiles':
     lines=b.decode().splitlines()
     ids2=[int(l.split('=')[0])for l in lines];assert ids2==sorted(set(ids2)) and 0<len(ids2)<=168
     assert all(re.fullmatch(r'\d+=\d+:[a-f0-9]{64}:\d+:[a-f0-9]{64}:\d+:\d+:\d+:\d+:(?:true|false):[01]',l)for l in lines)
    if tag=='fine':
     fine=json.loads(b);assert len(fine)==len(set(fine))and set(fine)<=set(ids2)
    if tag.endswith('Z') or tag in ('leaves','shadow'):
     zimg=np.frombuffer(b,'<f4');assert np.isfinite(zimg).all() and zimg.min()>=0 and zimg.max()<=1
  for tag in ('main','post','planar'):
   putin(tag,run/(''if tag=='post'else tag)/f'{stamp}.bgra',planes[tag])
  key=(name,i,s);assert key not in index;index[key]=r
  samples[key]=dict(run=name,rep=i,serial=s,uploads=int(o['uploads']),bytes=int(o['charged']),draws=len(draws[s,i]),stored=int(store),leaf_rerender=''if old else int(inp[0]['shadow_refresh']))
 assert {f for f in run.rglob('*')if f.is_file()}==expected
def check(a,b,cls):
 A=index[a];B=index[b];s=a[2];assert s==b[2] and a!=b
 val={k for k in A.keys()&B.keys() if A[k][1]!=B[k][1]}
 def caption(v):return f'{v[0]}_{v[1]}'
 left=caption(a);right=caption(b)
 row=dict(kind=cls,left=left,right=right,serial=s,uploads_equal=int(all(samples[a][k]==samples[b][k]for k in ['uploads','bytes'])),
        both_stored=int('mainZ'in A and 'mainZ'in B),
        readable_inputs=len(A.keys()&B.keys()-{'main','post','planar','mainZ','planarZ'}),
        different_inputs='|'.join(sorted(val-{'main','post','planar','mainZ','planarZ'})))
 for tag in ('main','planar','post','mainZ','planarZ'):
  if tag not in A or tag not in B:row[tag]='';continue
  if tag not in val:row[tag]=0;continue
  w,h=planes[tag]
  def load(q):
   f,d=q[tag];b=take(f,d)
   return np.frombuffer(b,'u1').reshape(h,w//4,4)
  before=load(A);after=load(B)
  yy,xx=np.nonzero(np.any(before!=after,axis=-1))
  row[tag]=len(xx)
  assert len(xx)<=100000,'broad drift, inspect first'
  for x,y in zip(xx,yy):
   bv=before[y,x];av=after[y,x]
   dd=av.astype(int)-bv.astype(int)
   pts.append(dict(kind=cls,left=left,right=right,serial=s,tag=tag,x=int(x),y=int(y),b0=bv.tobytes().hex(),b1=av.tobytes().hex(),**{c:''if tag.endswith('Z')else int(dd[j])for c,j in zip(['dR','dG','dB','dA'],[2,1,0,3])}))
 matches.append(row)
def main(dest):
 global root
 assert re.fullmatch('[a-z][a-z0-9_-]{2,34}',dest)
 root=D/'analysis'/dest
 assert root.parent.resolve()==root.parent
 pinlist('maclab/inputs-lock.sha256','5e5564aab8a7a26cba814382f1a9a2481ecfc539d075fe3eb86c330d513669d7')
 for a in ['i01','i02','i03','i04',*historic]:
  parse(a)
 for s in mini:
  for ar in ['i01','i02']:
   for i,j in itertools.combinations(range(4),2):
    check((ar,i,s),(ar,j,s),'same-scene')
   check((ar,0,s),('i03'if ar=='i01'else'i04',0,s),'history-change')
  for i in range(4):check(('i01',i,s),('i02',i,s),'stored-mini')
 for s in full:
  check(('i03',0,s),('i04',0,s),'stored-full')
  for hist in historic:
   for run in ['i03','i04']:check((hist,0,s),(run,0,s),'old-'+run)
 assert len(matches)==144+24+48+123+2*3*123 and len(samples)==342+369
 root.mkdir()
 put('frames.csv',list(samples.values()))
 put('fields.csv',fields);put('pairs.csv',matches);put('points.csv',pts,'kind left right serial tag x y b0 b1 dR dG dB dA'.split())
 report=[]
 for cls in dict.fromkeys(r['kind']for r in matches):
  group=[q for q in matches if q['kind']==cls]
  res=dict(kind=cls,n=len(group),uploads=sum(1-r['uploads_equal']for r in group),diff_inputs=sum(bool(r['different_inputs'])for r in group),n_depth=sum(r['both_stored']for r in group))
  for k in ['main','planar','post','mainZ','planarZ']:
   arr=[r for r in group if r[k]!=''];res[k]=sum(r[k]for r in arr)if arr else ''
   res[k+'_serials']='|'.join(map(str,sorted({r['serial']for r in arr if r[k]})))
  report.append(res);print(cls,res['n'],res['diff_inputs'],res['main'],res['planar'],res['post'],res['main_serials'])
 put('summary.csv',report)
 take(Path(__file__).resolve())
 (root/'inputs.sha256').write_text(''.join(f'{h}  {f}\n'for f,h in sorted(pins.items())))
if __name__=='__main__':main(sys.argv[1])

