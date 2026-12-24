"""Offline diagnostic. Never authorize a candidate from these observations."""
import sys,csv,hashlib,re,itertools,decimal,io,json,struct
from collections import defaultdict,Counter
from pathlib import Path
import numpy as np
if not __debug__ or not sys.dont_write_bytecode:raise RuntimeError('use python3 -B')
D=Path(__file__).resolve().parents[2]
L=D/'maclab'
A=D/'analysis'
pins={};index={};frames=[];fields=[];stats=[];comparisons=[];changes=[];locations=[];overlaps=[];negative=[]
nz=lambda a:int(np.count_nonzero(a))
def take(p,h=None):
 assert p.resolve(strict=True)==p and p.is_file()and p.stat().st_nlink==1,p
 b=p.read_bytes(); digest=hashlib.sha256(b).hexdigest()
 assert h is None or h==digest,(p,h,digest)
 assert pins.setdefault(p.relative_to(D).as_posix(),digest)==digest
 return b
def rows(p,h=None):
 stream=csv.reader(io.StringIO(take(p,h).decode()),strict=True); hdr=next(stream)
 assert all(hdr) and len(hdr)==len(set(hdr))
 seq=list(stream);assert all(len(row)==len(hdr)for row in seq);return [dict(zip(hdr,r))for r in seq]
def put(p,items,keys=None):
 with p.open('x')as f:
  writer=csv.DictWriter(f,fieldnames=keys or list(items[0]))
  writer.writeheader();writer.writerows(items)
take(D/'tools/lab5/history.py','db603f6009c8850fe256b171e0535766daf02be2951d21469e4b326fb48d404f')
sys.path.insert(0,str(D/'tools/lab5'))
from history import windows,logcheck
allserial=[211,296,314,317,318,322,325,333,490,523,524,530,534,545,550,558,565,575,610]
pilot=[322,558,610]
groups={'pilot':['obs01-F','obs02-W','obs03-C'],'main':['obs1-F','obs2-W','obs3-C'],'repeat':['obs1-F','obs2-W','obs3-C','obs4-W']}
F='d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378'
W='416d9094273ccb24aaeee73feb69a2784395daf49591ce83b0a522adc4239cd7'
ini=['globals','rev','tiles','traffic','fine','cloud','shadow','leaves']
colors=['main','post','planar','mainZ','planarZ']
sizes={'main':(6144,1081),'post':(6144,1081),'planar':(3072,541),'mainZ':(6144,1081),'planarZ':(3072,541),'shadow':(2048,512),'leaves':(6144,1536),'cloud':(6144,541),'globals':(768,1),'rev':(768,1),'d':(12288,1081),'e':(6144,1081),**dict.fromkeys('abc',(24576,1081))}
def draws(seq):
 out=defaultdict(list)
 for r in seq:
  assert r['alternate']=='0' and r['index_bytes']in ('2','4')
  out[int(r['serial']),int(r['rep'])].append(tuple(int(r[k])for k in ('page','first_index','end_index','index_bytes')))
 return out
def ids(seq):return [(int(r['serial']),int(r['rep']))for r in seq]
def start():
 global reference,command,expected
 lock=take(L/'watch2-lock.sha256','925866cf4d0b69d267e65b5ddc30cc0a4b1cb0d97e98ac9430b005eb6b52f359').decode().splitlines()
 assert len(lock)==len(set(lock))==19
 for line in lock:
  h,p=line.split('  ',1);take(D/p,h)
 reference={int(r['serial']):r for r in rows(L/'stage1-a/observed.csv','58542c39f0ea39c1373d508b3a8edee1627737b679d413ae52dfeb55630f3d9f')}
 command=draws(rows(L/'stage1-a/draws.csv','6e8f1c45c7bae9e1c08ce919bbbb5deca8206fbd5972b7ea85bef72ea760917c'))
 expected=defaultdict(list)
 for label,h in [('repeat','cae3c55f7bf002b44f16894c8c28a3ffbaef0000a0348dc3c76e58cace2481eb'),('prior','adcc757a055aac92bad5a13064c6351dffb8736f2a40f67146b80fb087d41819'),('x550','45dd3b69f172342b1a83a42213d4edcdacfc9e33eebde0d849a329f273a64f30')]:
  for r in rows(D/f'jobs/D1/r4/verified/{label}_main.csv',h):
   expected[int(r['serial'])].append((int(r['x']),int(r['y']),label,r['first']))
def read(name,prior,serials,nrep):
 run=L/name; mode=name[-1]; aug=mode!='F'
 log=take(D/f'logs/{name}.log')
 host=take(run/'platform.txt','bedb42229dccb10f4fcf08284701c19f4de54558d4aadbeec1fad721e608e741')
 logcheck(host,log)
 assert b'5038538 triangles'in log and b'LAB_LINK,'not in log and log.count(b'test result: ok. 1 passed; 0 failed;')==1
 take(run/'fixed.txt','113e01038961b2fff6e1defb437ae6aa76cc1c5b3cd81d67c81a1987d1ad94c6')
 obs,routes,witness,cmd,inp=[rows(run/(tag+'.csv'))for tag in ('observed','routes','witness','draws','inputs')]
 finish=windows(obs,prior)
 seq=list(itertools.product(serials,range(nrep)))
 cmds=draws(cmd);inputs=defaultdict(list)
 for r in inp:inputs[int(r['serial']),int(r['rep'])].append(r)
 assert ids(obs)==ids(routes)==ids(witness)==list(cmds)==list(inputs)==seq
 found={run/p for p in ('platform.txt','fixed.txt','observed.csv','routes.csv','witness.csv','draws.csv','inputs.csv')}
 for num,((s,i),o,r,v) in enumerate(zip(seq,obs,routes,witness),1):
  assert all(o[k]==a for k,a in reference[s].items()if k not in {'gpu_start','gpu_end','gpu_ms','cpu_ms','rep','uploads','charged'}),o
  assert int(o['uploads'])>=0 and int(o['charged'])>=0 and (not i or o['uploads']==o['charged']=='0')
  assert cmds[s,i]==command[s,0] and list(r.values())==[str(s),str(i),'read','F','2',F,'22','0','0']
  assert o['sha']==F and o['rt']==o['planar']=='true'
  assert list(v.values())==[str(s),str(i),mode,str(num if aug else 0),W if aug else F,'w_facade_'+mode if aug else 'facade_fs']
  items=inputs[s,i];tags=[q['tag']for q in items]
  assert tags==ini+(list('abcde') if aug else [])+colors[-2:]
  assert len({q['shadow_refresh']for q in items})==1
  suffix=f'{s}-{i:04d}';key=(name,s,i)
  assert key not in index
  group=index[key]={}
  def keep(t,p,sz,h=None):
   assert p not in found and t not in group
   b=take(p,h);found.add(p)
   assert sz==sizes.get(t,sz) and len(b)==sz[0]*sz[1] and (sz[0]>0 or (t=='traffic'and s==333 and sz==(0,1)))and sz[1]>0
   pn=p.relative_to(D).as_posix()
   fields.append(dict(run=name,serial=s,rep=i,tag=t,path=pn,bytes=len(b),sha=pins[pn]))
   group[t]=(p,pins[pn])
   return b
  for q in items:
   assert q['stored']=='1'and q['shadow_refresh']in('0','1')
   t=q['tag']
   b=keep(t,run/f'data/{suffix}-{t}.bin',(int(q['rowbytes']),int(q['rows'])),q['sha'])
   if t=='traffic':assert len(b)%44==0
   if t=='tiles':
    lines=b.decode().splitlines();ii=[int(l.split('=')[0])for l in lines]
    assert ii==sorted(set(ii)) and 0<len(ii)<=168
    assert all(re.fullmatch(r'\d+=\d+:[a-f0-9]{64}:\d+:[a-f0-9]{64}:\d+:\d+:\d+:\d+:(?:true|false):[01]',l)for l in lines)
   if t=='fine':
    fine=json.loads(b);assert len(fine)==len(set(fine))and set(fine)<=set(ii)
   if t.endswith('Z')or t in ('leaves','shadow'):
    z=np.frombuffer(b,'<f4');assert np.isfinite(z).all()and z.min()>=0 and z.max()<=1
  for t in colors[:3]:keep(t,run/(''if t=='post'else t)/f'{suffix}.bgra',sizes[t])
  frames.append(dict(run=name,serial=s,rep=i,mode=mode,submitted=v['applied'],uploads=int(o['uploads']),charged=int(o['charged']),leaf=int(items[0]['shadow_refresh']),draws=len(cmds[s,i]),start=o['gpu_start'],end=o['gpu_end']))
  if aug: validate(key)
 assert {p for p in run.rglob('*') if p.is_file()}==found
 print(name,len(obs),'frames,',len(found),'files verified',flush=True)
 return finish
def plane(key,t):
 w,h=sizes[t];return np.memmap(index[key][t][0],mode='r',dtype='<u4',shape=(h,w//4 if t not in 'abcde' else 1536,(w//6144 if t in 'abcde' else 1)))
def aux(key):
 return tuple(plane(key,t) for t in 'abcde')
def flatten(arrays,y,x):
 return tuple(int(k)for img in arrays for k in img[y,x])
def hexlog(v):return ' '.join('%08x'%k for k in v)
def view(k):return struct.unpack('<f',struct.pack('<I',k))[0]
def details(word):
 k=word[0];return dict(page=(k>>19)&31,offset=3*(k&0x7ffff),tag=(k>>24)&127,glass=k>>31,first=word[8],ordered=word[9],relief=word[10],first_m=view(word[11]),ordered_m=view(word[12]),exposure=view(word[13]),relief_return=view(word[14]))
def condition(a,b,c,d,e,mode):
 # Filter only observed facade pixels before expensive arithmetic. Zeros are sentinel outside.
 k=a[:,0];vis=k!=0;g=(k>>31)!=0
 assert not ((~vis)&g).any()
 assert not (((k>>24)&127)==127).any()
 assert np.all((k[vis]>>19&31)>=1) and np.all((k[vis]>>19&31)<=22)
 if mode=='C':
  assert not(g.any()or a[:,1:].any()or b.any()or c.any()or d.any()or e.any())
  return
 assert mode=='W'
 nt=~g
 assert not (a[nt,1:].any()or b[nt].any()or c[nt].any()or d[nt].any()or e[nt].any())
 allowed=np.isin((k>>24)&127,[32,37,63])
 assert np.all(~g|allowed)
 assert np.isfinite(d[g,1].view('<f4')).all()
 first,order,relief,dep=c.T;reached=first!=0;success=(first!=0)&(first!=0x80000000)
 accepted=(order&0x40000000)!=0
 mask=0x3fffffff
 assert np.all((first<=3720158)|(first==0x80000000))
 assert np.all((order[~success]==first[~success]))
 assert np.all(((order[success]&mask)>0)&((order[success]&mask)<=3720158)&((order[success]>>31)==0))
 assert np.all((relief==0)|(relief==0x80000000)|(((relief>>30)==1)&((relief&mask)>0)&((relief&mask)<=1318380)))
 assert not (a[~reached,1:].any()or b[~reached].any()or dep[~success].any()or d[~success,0].any())
 assert not ((~g)&(reached|(relief!=0))).any()
 ray=a[reached,1:].view('<f4');vec=b[reached].view('<f4')
 assert np.isfinite(ray).all()and np.isfinite(vec).all()and np.all((ray[:,0]>.11)&(ray[:,0]<=1100.001))
 assert (abs((vec[:,1:]**2).sum(1)-1)<.0002).all()
 depth=dep.view('<f4');final=d[:,0].view('<f4');bound=a[:,1].view('<f4')
 assert np.all(depth[success]>=np.float32(.11))and np.all(depth[success]<=bound[success])
 assert np.all(final[success]>=np.float32(.11))and np.all(final[success]<=depth[success])
 assert np.all(final[accepted]<bound[accepted])
 tied=success&(final==depth)
 assert np.all((order[tied]&mask)<=first[tied])
 assert not ((relief!=0)&accepted&(final<=6.)).any()
 # City ray upper bound can be clipped by aircraft. Limit visible by construction, aircraft identity not observed.
 rd=e[:,0].view('<f4'); invoked=relief!=0; win=(relief>>30)==1
 assert np.isfinite(rd).all() and not e[~invoked].any()
 assert np.all(rd[invoked]>=np.float32(6.)) and np.all(rd[invoked]<=np.float32(12600.))
 assert np.all(rd[accepted&win]<=np.maximum(final[accepted&win],np.float32(6.001)))
 assert np.all(rd[accepted&(relief==0x80000000)]==final[accepted&(relief==0x80000000)])
def validate(key):
 name,s,i=key;mode=name[-1];arr=aux(key);a,b,c,d,e=arr
 k=a[:,:,0];page=(k>>19)&31;off=(k&0x7ffff)*3
 valid=k!=0;tag=(k>>24)&127
 allow=defaultdict(list)
 for p,start,end,_size in command[s,0]:
  assert 1<=p<=22 and 0<=start<end<=3*0x80000 and start%3==end%3==0
  allow[p].append((start,end))
 for p in np.unique(page[valid]):
  spans=allow[int(p)];ix=off[valid&(page==p)]
  assert spans and np.logical_or.reduce([(ix>=start)&(ix<end)for start,end in spans]).all(),(key,p)
 g=(k>>31)!=0
 # Validate all nonzero words, including receivers with no ray.
 for y in range(0,1081,256):condition(*(v[y:y+256].reshape(-1,v.shape[2])for v in arr),mode)
 first,order,relief,dep=c.transpose(2,0,1)
 n=first!=0;hit=(first!=0)&(first!=0x80000000);accepted=(order&0x40000000)!=0;terrain=(relief>>30)==1
 stats.append(dict(run=name,serial=s,rep=i,facades=nz(valid),tag32=nz(valid&(tag==32)),tag63=nz(valid&(tag==63)),tag64_67=nz(valid&(tag>=64)&(tag<=67)),glass=nz(g),rays=nz(n),first_hit=nz(hit),miss=nz(n&~hit),reordered_id=nz(hit&(first!=(order&0x3fffffff))),changed_distance=nz(dep!=d[:,:,0]),accepted=nz(accepted),terrain_queried=nz(relief),terrain_taken=nz(terrain),terrain_after_city=nz(terrain&accepted),city_retained=nz(accepted&~terrain)))
 for x,y,label,proj in expected[s]:
  word=flatten(arr,y,x);q=details(word)
  m=re.fullmatch(r'facade/(\d+)/(\d+)/(\d+)@(\d+)',proj)
  matches=(int(m[1]),int(m[3]),int(m[4]))==(q['page'],q['offset'],q['tag'])if m else word[0]==0
  locations.append(dict(run=name,serial=s,rep=i,x=x,y=y,cpu=label,projected=proj,agree=int(matches),**q,words=hexlog(word)))


# No privileged causal ordering within or across the observed fields.
parts={'illum':(13,),'ray':tuple(range(1,8)),'first':(8,11),'ordered':(9,12),'relief':(10,14)}
def mask(a,b):
 flags=[k for k,i in parts.items()if any(a[j]!=b[j]for j in i)]
 if a[0]>>31!=b[0]>>31:flags.insert(0,'branch')
 if (a[0]&0x7fffffff)!=(b[0]&0x7fffffff):flags.insert(0,'surface')
 return tuple(flags)
def event(a,b):
 fields=mask(a,b)
 if not fields:return 'unobserved'if a[0]>>31==0 else 'measured-words-equal'
 if fields==('first',):return 'first-only-ordered-equal'
 if 'ordered'in fields and 'ray'not in fields and 'surface'not in fields and 'branch'not in fields:return 'ordered-changed-same-ray'
 if 'relief'in fields and not set(fields)&{'surface','branch','ray','ordered'}:return 'terrain-change-same-city-words'
 return '+'.join(fields)
def keyrgba(t):return [(int(t)>>s)&255 for s in (16,8,0,24)]
def diff(u,v):return tuple(b-a for a,b in zip(keyrgba(u),keyrgba(v)))
def label(key):return f'{key[0]}_{key[2]}'
def details2(u,v,both):
 why=event(u,v)if both else 'different-instrumentation'
 return dict(fields='+'.join(mask(u,v))if both else 'surface-only-comparable',diagnostic=why,glassL=u[0]>>31,glassR=v[0]>>31,
             rayL=int(u[8]!=0),rayR=int(v[8]!=0),before=hexlog(u),after=hexlog(v))
def entry(i,j,kind,base,comm,counter,save=True):
 s=i[1];assert s==j[1]and i!=j
 a,b=index[i],index[j]
 assert set(a)&set(b)>=set(ini+colors)
 def same(k):return a[k][1]==b[k][1]
 different=[k for k in ini if not same(k)]
 root=dict(kind=kind,serial=s,left=label(i),right=label(j))
 row=dict(**root,inputs=8,input_diff='|'.join(different))
 auxpair=i[0][-1]!='F'and j[0][-1]!='F'
 both=auxpair and i[0][-1]==j[0][-1]
 branch=both and i[0][-1]=='W'
 for t in 'abcde':row[t]=int(not same(t))if both else ''
 row.update(dict(receiver_difference='',trace_difference='',main_overlap='',only_aux='',only_color=''))
 # Scan in rows. All quantities count physical screen coordinates once per pair.
 local={z:Counter()for z in ('visible','invisible')}
 screen=(1081,1536)
 delta_main=np.zeros(screen,bool);delta_trace=np.zeros(screen,bool)
 if auxpair:
  u,v=aux(i),aux(j)
  if not same('a'):
   rx=(u[0][:,:,0]&0x7fffffff)!=(v[0][:,:,0]&0x7fffffff)
   row['receiver_difference']=nz(rx)
   delta_trace|=rx
  else:row['receiver_difference']=0
  if both:
   for t,x,y in zip('abcde',u,v):
    if not same(t):delta_trace |= np.any(x!=y,axis=2)
   row['trace_difference']=nz(delta_trace)
 for t in colors:
  row[t]=0;row[t+'_peak']=0
  if same(t):continue
  first,last=(plane(key,t)[:,:,0]for key in (i,j))
  if t=='main':mainL,mainR=first,last
  active=first!=last
  if t=='main':delta_main[:]=active
  row[t]=nz(active)
  assert row[t]>0
  if t not in comm:comm[t]=active.copy()
  else:comm[t]|=active
  for y in range(first.shape[0]):
   xx=np.flatnonzero(active[y])
   if not len(xx):continue
   aa=first[y,xx].copy();bb=last[y,xx].copy()
   if t.endswith('Z'):peak=int(np.max(np.abs(aa.astype('i8')-bb.astype('i8'))))
   else:peak=int(np.max(np.abs(aa.view('u1').astype('i2')-bb.view('u1').astype('i2'))))
   row[t+'_peak']=max(row[t+'_peak'],peak)
   for x,l,r in zip(xx,aa,bb):
    change=diff(l,r)if not t.endswith('Z')else ('',)*4
    if save:base['changes'].writerow([kind,s,label(i),label(j),t,int(x),y,f'{int(l):08x}',f'{int(r):08x}',*change])
 if auxpair:
  row['main_overlap']=nz(delta_trace&delta_main)
  row['only_aux']=nz(delta_trace&~delta_main)
  row['only_color']=nz(delta_main&~delta_trace)
  for k,e in [('receiver-or-observed',delta_trace),('coincident',delta_trace&delta_main)]:
   if e.any():
    if k not in comm:comm[k]=e.copy()
    else:comm[k]|=e
  ys,xs=np.nonzero(delta_main|delta_trace)
  for y,x in zip(ys,xs):
   visible=bool(delta_main[y,x])
   l,r=flatten(u,y,x),flatten(v,y,x)
   if both:assert bool(mask(l,r))==delta_trace[y,x]
   rec=details2(l,r,branch)
   group='visible'if visible else 'invisible'
   local[group][rec['diagnostic']]+=1
   counter[group][rec['diagnostic']]+=1
   if save:base['overlap'].writerow([kind,s,label(i),label(j),int(x),int(y),int(visible),int(delta_trace[y,x]),*rec.values()])
  assert sum(local['visible'].values())==row['main']and sum(local['invisible'].values())==row['only_aux']
  assert row['main_overlap']+row['only_color']==row['main']
  if both:assert row['main_overlap']+row['only_aux']==row['trace_difference']
 row['color_changes']=json.dumps(local['visible'],sort_keys=True)if auxpair else ''
 row['without_color_change']=json.dumps(local['invisible'],sort_keys=True)if auxpair else ''
 return row
def selftest():
 def check(word,mode='W'):
  raw=np.array([word],dtype='<u4');condition(raw[:,:4],raw[:,4:8],raw[:,8:12],raw[:,12:14],raw[:,14:15],mode)
 bits=lambda v:struct.unpack('<I',struct.pack('<f',v))[0]
 u=[(1<<31)|(32<<24)|(1<<19)|1,bits(1100.),0,0,0,0,0,bits(1.),23,0x40000000|22,0,bits(5.),bits(5.),bits(.5),0]
 check(u)
 miss=u.copy();miss[8:]=[0x80000000,0x80000000,0x40000000|100,0,0,0,bits(7.)];check(miss)
 v=miss.copy();v[10]=0x80000000;v[14]=bits(12600);check(v)
 for k in range(63,68):
  v=[0]*15;v[0]=(k<<24)|(1<<19)|1;check(v,'C');assert details(v)['tag']==k
 for idx,val in [(0,0),(0,1<<31),(0,127<<24),(1,0),(1,bits(float('nan'))),(5,bits(9.)),(8,3720159),(8,0x40000001),(9,0x80000000),(9,24),(9,0x40000000),(10,0xc0000002),(10,0x40000000|1318381),(11,bits(.1)),(12,bits(7.)),(13,bits(float('nan'))),(14,bits(1.))]:
  bad=u.copy();bad[idx]=val
  try:check(bad)
  except AssertionError:negative.append(dict(field=idx,value=val,result='rejected'));continue
  raise AssertionError((idx,val))
 for idx in (0,1,4,8,11,13,14):
  v=[0]*15;v[idx]=0x80000000
  try:check(v,'C')
  except AssertionError:negative.append(dict(field=idx,value=v[idx],result='C-rejected'));continue
  raise AssertionError(idx)
 for idx,why in enumerate(['surface']+['ray']*7+['first','ordered','relief','first','ordered','illum','relief','branch']):
  v=u.copy();v[idx%15]^=1 if idx<15 else 1<<31
  assert mask(u,v)==mask(v,u)==(why,)
  negative.append(dict(field=idx%15,value=v[idx%15],result=why))
 v=u.copy();v[8]+=1;check(v);assert event(u,v)=='first-only-ordered-equal'
 v[13]=bits(.25);assert event(u,v)=='illum+first'
 v=miss.copy();v[14]=bits(8.);check(v);assert event(miss,v)=='terrain-change-same-city-words'
 v=u.copy();v[9]-=1;check(v);assert event(u,v)=='ordered-changed-same-ray'
 assert event(u,u)=='measured-words-equal'and event([0]*15,[0]*15)=='unobserved'
 assert diff(0xfff80111,0xff100312)==(-232,2,1,0)
 assert diff(0xff100312,0xfff80111)==(232,-2,-1,0)
 # Exercise real entry() on a sparse synthetic one-row twin, never mutating the measured input.
 unit(u)
def unit(u):
 global plane
 old=plane;keys=[('test-W',0,r)for r in (0,1)]
 images=[{},{}]
 try:
  for side,key in enumerate(keys):
   data={k:(None,0)for k in ini+colors+list('abcde')};index[key]=data
   for t in ['main',*'abcde']:
    images[side][t]=np.zeros((1081,1536,sizes[t][0]//6144),dtype=np.uint32)
    data[t]=(None,side)
   for x in (0,1,2,3):
    ix=0
    for t in 'abcde':
     dest=images[side][t];n=dest.shape[2];dest[0,x]=u[ix:ix+n];ix+=n
  images[1]['main'][0,:3,0]=1
  images[1]['c'][0,0,0]+=1
  images[1]['c'][0,3,0]+=1
  images[1]['d'][0,0,1]+=1
  images[0]['a'][0,2,0]^=0x80000000
  plane=lambda key,t:images[key[2]][t]
  groups={x:Counter()for x in ('visible','invisible')}
  r=entry(*keys,'synthetic',{}, {},groups,False)
  assert groups=={'visible':{'illum+first':1,'measured-words-equal':1,'branch':1},'invisible':{'first-only-ordered-equal':1}}
  assert (r['main'],r['trace_difference'],r['main_overlap'],r['only_color'],r['only_aux'])==(3,3,2,1,1)
 finally:
  plane=old
  for k in keys:index.pop(k,None)
def main():
 assert len(sys.argv)==2 and sys.argv[1]in groups
 case=sys.argv[1];runs=groups[case]
 serials,n=(pilot,1)if case=='pilot'else (allserial,4)
 out=A/('observe-'+case);assert out.resolve()==out and not out.exists()
 start();selftest();take(Path(__file__).resolve())
 prior=decimal.Decimal(0)
 for name in runs:prior=read(name,prior,serials,n)
 seq=defaultdict(list)
 for name in runs:
  for s in serials:
   for a,b in itertools.combinations(range(n),2):seq[name].append(((name,s,a),(name,s,b)))
 for r1,r2 in itertools.combinations(runs,2):
  for s in serials:
   for i in range(n):seq[r1+'__'+r2].append(((r1,s,i),(r2,s,i)))
 out.mkdir()
 sums=[]
 with (out/'changes.csv').open('x')as changed,(out/'overlap.csv').open('x')as observed:
  base={'changes':csv.writer(changed),'overlap':csv.writer(observed)}
  prefix=['kind','serial','left','right']
  base['changes'].writerow(prefix+['channel','x','y','before','after','dR','dG','dB','dA'])
  base['overlap'].writerow(prefix+['x','y','visible','trace_changed','fields','diagnostic','glassL','glassR','rayL','rayR','before','after'])
  for name,ii in seq.items():
   gg=[];counter={z:Counter()for z in ('visible','invisible')};unions=Counter()
   for s in serials:
    curr={}
    for p,q in ii:
     if p[1]==s:gg.append(entry(p,q,name,base,curr,counter))
    unions.update({k:nz(m)for k,m in curr.items()})
   comparisons.extend(gg)
   rec=dict(kind=name,pairs=len(gg),mismatched_inputs=sum(bool(q['input_diff'])for q in gg))
   for t in colors+['receiver_difference','trace_difference','main_overlap','only_color','only_aux']:
    v=[z[t]for z in gg if z[t]!='']
    rec[t+'_pairs']=nz(v)if v else '';rec[t+'_sum']=sum(v)if v else ''
    if t in colors:
     rec[t+'_peak']=max(z[t+'_peak']for z in gg)
     rec[t+'_union']=unions[t]
   for k in ('receiver-or-observed','coincident'):rec[k+'_union']=unions[k]if gg[0]['main_overlap']!=''else ''
   rec['main_serials']=' '.join(str(s)for s in serials if any(z['main']and z['serial']==s for z in gg))
   rec['where_visible']=json.dumps(counter['visible'],sort_keys=True)if gg[0]['main_overlap']!=''else ''
   rec['where_invisible']=json.dumps(counter['invisible'],sort_keys=True)if gg[0]['main_overlap']!=''else ''
   sums.append(rec);print(name,[(t,rec[t+'_pairs'],rec[t+'_sum']) for t in colors+['receiver_difference','trace_difference','main_overlap']if rec[t+'_sum']],rec['where_visible'],rec['where_invisible'],flush=True)
 assert len({(r['left'],r['right'],r['serial'])for r in comparisons})==len(comparisons)==len(serials)*(len(runs)*n*(n-1)//2+len(runs)*(len(runs)-1)*n//2)
 for fn,tab in [('frames',frames),('fields',fields),('counts',stats),('pairs',comparisons),('summary',sums),('historical',locations),('negative',negative)]:put(out/(fn+'.csv'),tab)
 (out/'inputs.sha256').write_text(''.join(f'{h}  {p}\n'for p,h in sorted(pins.items())))
 (out/'results.sha256').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n'for p in sorted(out.iterdir())))
 print('unique files',len(pins),'frames',len(frames),'pairs',len(comparisons),'historical',len(locations),'agree',sum(r['agree']for r in locations))
if __name__=='__main__':main()
