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
groups={'pilot':['watch01-W','watch02-C'],'main':['watch1-F','watch2-W','watch3-C'],'repeat':['watch1-F','watch2-W','watch3-C','watch4-W']}
F='d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378'
W='a9516a32ccb2c829be6f9498d74d8d2b861c4d506091702b9b53a67b375c081d'
ini=['globals','rev','tiles','traffic','fine','cloud','shadow','leaves']
colors=['main','post','planar','mainZ','planarZ']
sizes={'main':(6144,1081),'post':(6144,1081),'planar':(3072,541),'mainZ':(6144,1081),'planarZ':(3072,541),'shadow':(2048,512),'leaves':(6144,1536),'cloud':(6144,541),'globals':(768,1),'rev':(768,1),'d':(12288,1081),**dict.fromkeys('abc',(24576,1081))}
def draws(seq):
 out=defaultdict(list)
 for r in seq:
  assert r['alternate']=='0' and r['index_bytes']in ('2','4')
  out[int(r['serial']),int(r['rep'])].append(tuple(int(r[k])for k in ('page','first_index','end_index','index_bytes')))
 return out
def ids(seq):return [(int(r['serial']),int(r['rep']))for r in seq]
def start():
 global reference,command,expected
 lock=take(L/'witness-lock.sha256','a09ae407ac7528d3846256d99dcbe87779f097b6097bc505c42d473e86b13a0f').decode().splitlines()
 assert len(lock)==len(set(lock))==15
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
  assert tags==ini+(list('abcd') if aug else [])+colors[-2:]
  assert len({q['shadow_refresh']for q in items})==1
  suffix=f'{s}-{i:04d}';key=(name,s,i)
  assert key not in index
  group=index[key]={}
  def keep(t,p,sz,h=None):
   assert p not in found and t not in group
   b=take(p,h);found.add(p)
   assert sz==sizes.get(t,sz) and len(b)==sz[0]*sz[1] and sz[0]>0 and sz[1]>0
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
 w,h=sizes[t];return np.memmap(index[key][t][0],mode='r',dtype='<u4',shape=(h,w//4 if t not in 'abcd' else 1536,(w//6144 if t in 'abcd' else 1)))
def aux(key):
 return tuple(plane(key,t) for t in 'abcd')
def flatten(arrays,y,x):
 return tuple(int(k)for img in arrays for k in img[y,x])
def hexlog(v):return ' '.join('%08x'%k for k in v)
def view(k):return struct.unpack('<f',struct.pack('<I',k))[0]
def details(word):
 k=word[0];return dict(page=(k>>20)&31,offset=3*(k&0xfffff),tag=(k>>25)&63,glass=k>>31,first=word[8],ordered=word[9],relief=word[10],first_m=view(word[11]),ordered_m=view(word[12]),exposure=view(word[13]))
def condition(a,b,c,d,mode):
 # Filter only observed facade pixels before expensive arithmetic. Zeros are sentinel outside.
 k=a[:,0];vis=k!=0;g=(k>>31)!=0
 assert not ((~vis)&g).any()
 if mode=='C':
  assert not(g.any()or a[:,1:].any()or b.any()or c.any()or d.any())
  return
 assert mode=='W'
 nt=~g
 assert not (a[nt,1:].any()or b[nt].any()or c[nt].any()or d[nt].any())
 assert np.isin((k[g]>>25)&63,[32,37,63]).all()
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
def validate(key):
 name,s,i=key;mode=name[-1];arr=aux(key);a,b,c,d=arr
 k=a[:,:,0];page=(k>>20)&31;off=(k&0xfffff)*3
 valid=k!=0;tag=(k>>25)&63
 allow=defaultdict(list)
 for p,start,end,_size in command[s,0]:
  assert 1<=p<=22 and 0<=start<end<=3*0x100000 and start%3==end%3==0
  allow[p].append((start,end))
 for p in np.unique(page[valid]):
  spans=allow[int(p)];ix=off[valid&(page==p)]
  assert spans and np.logical_or.reduce([(ix>=start)&(ix<end)for start,end in spans]).all(),(key,p)
 g=(k>>31)!=0
 # Validate all nonzero words, including receivers with no ray.
 for y in range(0,1081,256):condition(*(v[y:y+256].reshape(-1,v.shape[2])for v in arr),mode)
 first,order,relief,dep=c.transpose(2,0,1)
 n=first!=0;hit=(first!=0)&(first!=0x80000000);accepted=(order&0x40000000)!=0;terrain=(relief>>30)==1
 stats.append(dict(run=name,serial=s,rep=i,facades=nz(valid),tag32=nz(valid&(tag==32)),glass=nz(g),rays=nz(n),first_hit=nz(hit),miss=nz(n&~hit),reordered_id=nz(hit&(first!=(order&0x3fffffff))),changed_distance=nz(dep!=d[:,:,0]),accepted=nz(accepted),terrain_queried=nz(relief),terrain_taken=nz(terrain),terrain_after_city=nz(terrain&accepted),city_retained=nz(accepted&~terrain)))
 for x,y,label,proj in expected[s]:
  word=flatten(arr,y,x);q=details(word)
  m=re.fullmatch(r'facade/(\d+)/(\d+)/(\d+)@(\d+)',proj)
  matches=(int(m[1]),int(m[3]),int(m[4]))==(q['page'],q['offset'],q['tag'])if m else word[0]==0
  locations.append(dict(run=name,serial=s,rep=i,x=x,y=y,cpu=label,projected=proj,agree=int(matches),**q,words=hexlog(word)))


steps=['surface','branch','ray','first','ordered','terrain','exposure']
def stage(a,b):
 if (a[0]&0x7fffffff)!=(b[0]&0x7fffffff):return 'surface'
 if a[0]!=b[0]:return 'branch'
 if a[1:8]!=b[1:8]:return 'ray'
 if (a[8],a[11])!=(b[8],b[11]):return 'first'
 if (a[9],a[12])!=(b[9],b[12]):return 'ordered'
 if a[10]!=b[10]:return 'terrain'
 if a[13]!=b[13]:return 'exposure'
 return 'unchanged'
def label(a):return f'{a[0]}_{a[2]}'
def keyrgba(t):
 return [(t>>s)&255 for s in (16,8,0,24)]
def diff(u,v):
 return tuple(b-a for a,b in zip(keyrgba(int(u)),keyrgba(int(v))))
def entry(i,j,kind):
 s=i[1];assert s==j[1]and i!=j
 a,b=index[i],index[j]
 assert set(a)&set(b)>=set(ini+colors)
 def same(k):return a[k][1]==b[k][1]
 assert all(same(k) for k in ini),(i,j,[k for k in ini if not same(k)])
 root=dict(kind=kind,serial=s,left=label(i),right=label(j))
 row=dict(**root,inputs=8)
 auxpair=i[0][-1]!='F' and j[0][-1]!='F'
 if auxpair:
  u,v=aux(i),aux(j)
  both=i[0][-1]==j[0][-1]
  for t in 'abcd':row[t]=int(not same(t)) if both else ''
  changed=set()
  if not same('a') or (both and any(not same(t)for t in 'bcd')):
   p,q=u[0][:,:,0],v[0][:,:,0]
   rx=(p&0x7fffffff)!=(q&0x7fffffff)
   row['receiver_difference']=nz(rx)
   if both:
    for t,x,y in zip('abcd',u,v):
     if not same(t):rx |= np.any(x!=y,axis=2)
   assert nz(rx)<=25000,(i,j,nz(rx))
   changed=set(zip(*np.nonzero(rx)))
  else:row['receiver_difference']=0
  row['trace_difference']=len(changed)if both else ''
 else:
  row.update({k:'' for k in ['a','b','c','d','receiver_difference','trace_difference']})
  changed=set();both=False
 main=set()
 for t in colors:
  row[t]=0;row[t+'_peak']=0
  if same(t):continue
  first,last=(plane(key,t)[:,:,0]for key in (i,j))
  ys,xs=np.nonzero(first!=last);count=len(xs)
  assert count>0
  row[t]=count
  if t.endswith('Z'):
   row[t+'_peak']=int(np.max(np.abs(first[ys,xs].astype('i8')-last[ys,xs].astype('i8'))))
  else:
   aa=first[ys,xs].copy().view('u1').astype('i2');bb=last[ys,xs].copy().view('u1').astype('i2')
   row[t+'_peak']=int(np.max(np.abs(aa-bb)))
   if t=='main':main=set(zip(ys,xs))
   if count<=5000:
    for x,y in zip(xs,ys):
     k1=first[y,x];k2=last[y,x];dr,dg,db,da=diff(k1,k2)
     changes.append(dict(**root,channel=t,x=int(x),y=int(y),before=f'{int(k1):08x}',after=f'{int(k2):08x}',dR=dr,dG=dg,dB=db,dA=da))
 row['main_overlap']=len(changed&main)if auxpair else ''
 if auxpair and len(main|changed)<=25000:
  for y,x in sorted(changed|main):
   l,r=flatten(u,y,x),flatten(v,y,x)
   why=stage(l,r)if both else 'different-instrumentation'
   if both:assert (why!='unchanged')==((y,x)in changed)
   overlaps.append(dict(**root,x=int(x),y=int(y),visible=int((y,x)in main),trace_changed=int((y,x)in changed),first_field=why,glass=l[0]>>31,ray=int(l[8]!=0),before=hexlog(l),after=hexlog(r)))
 comparisons.append(row)
def selftest():
 def check(word):
  raw=np.array([word],dtype='<u4');condition(raw[:,:4],raw[:,4:8],raw[:,8:12],raw[:,12:],'W')
 bits=lambda v:struct.unpack('<I',struct.pack('<f',v))[0]
 u=[(1<<31)|(32<<25)|(1<<20)|1,bits(1100.),0,0,0,0,0,bits(1.),23,0x40000000|22,0,bits(5.),bits(5.),bits(.5)]
 check(u)
 miss=u.copy();miss[8:14]=[0x80000000,0x80000000,0x40000000|100,0,0,0];check(miss)
 for idx,val in [(0,0),(0,1<<31),(1,0),(1,bits(float('nan'))),(5,bits(9.)),(8,3720159),(8,0x40000001),(9,0x80000000),(9,24),(9,0x40000000),(10,0xc0000002),(10,0x40000000|1318381),(11,bits(.1)),(12,bits(7.)),(13,bits(float('nan')))]:
  bad=u.copy();bad[idx]=val
  try:check(bad)
  except AssertionError:negative.append(dict(field=idx,value=val,result='rejected'));continue
  raise AssertionError((idx,val))
 for idx,why in enumerate(['surface']+['ray']*7+['first','ordered','terrain','first','ordered','exposure']):
  v=u.copy();v[idx]^=1
  assert stage(u,v)==stage(v,u)==why
  negative.append(dict(field=idx,value=v[idx],result=why))
 assert stage(u,u)=='unchanged' and stage(u,miss)=='first'
 assert diff(0xfff80111,0xff100312)==(-232,2,1,0)
 assert diff(0xff100312,0xfff80111)==(232,-2,-1,0)
def main():
 assert len(sys.argv)==2 and sys.argv[1]in groups
 case=sys.argv[1];runs=groups[case]
 serials,n=(pilot,1)if case=='pilot'else (allserial,4)
 out=A/('witness-'+case);assert out.resolve()==out and not out.exists()
 start();selftest();take(Path(__file__).resolve())
 prior=decimal.Decimal(0)
 for name in runs:
  prior=read(name,prior,serials,n)
  for s in serials:
   for a,b in itertools.combinations(range(n),2):
    entry((name,s,a),(name,s,b),name)
 for r1,r2 in itertools.combinations(runs,2):
  for s in serials:
   for i in range(n):entry((r1,s,i),(r2,s,i),r1+'__'+r2)
 assert len({(r['left'],r['right'],r['serial']) for r in comparisons})==len(comparisons)==len(serials)*(len(runs)*n*(n-1)//2+len(runs)*(len(runs)-1)*n//2)
 sums=[]
 for kind in dict.fromkeys(t['kind']for t in comparisons):
  gg=[t for t in comparisons if t['kind']==kind]
  rec=dict(kind=kind,pairs=len(gg))
  for t in colors+['receiver_difference','trace_difference','main_overlap']:
   v=[z[t]for z in gg if z[t]!='']
   rec[t+'_pairs']=nz(v)if v else '';rec[t+'_sum']=sum(v)if v else ''
   if t in colors:
    rec[t+'_peak']=max(z[t+'_peak']for z in gg)
    code={(z['serial'],z['x'],z['y'])for z in changes if z['channel']==t and z['kind']==kind}
    rec[t+'_union']=len(code)if not t.endswith('Z')and max(v)<=5000 else ''
  rec['main_serials']=' '.join(str(s)for s in serials if any(z['main']and z['serial']==s for z in gg))
  evid=[z for z in overlaps if z['kind']==kind]
  rec['where']=json.dumps(Counter(z['first_field']for z in evid),sort_keys=True)
  sums.append(rec);print(kind,[(t,rec[t+'_pairs'],rec[t+'_sum']) for t in colors+['receiver_difference','trace_difference','main_overlap']if rec[t+'_sum']],rec['where'],flush=True)
 assert not any(f['leaf']or f['uploads']for f in frames if f['rep']>0)
 out.mkdir()
 for fn,tab in [('frames',frames),('fields',fields),('counts',stats),('pairs',comparisons),('summary',sums),('historical',locations),('negative',negative),('changes',changes),('overlap',overlaps)]:
  if tab:put(out/(fn+'.csv'),tab)
 (out/'inputs.sha256').write_text(''.join(f'{h}  {p}\n'for p,h in sorted(pins.items())))
 (out/'results.sha256').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n'for p in sorted(out.iterdir())))
 print('unique files',len(pins),'frames',len(frames),'pairs',len(comparisons),'historical',len(locations),'agree',sum(r['agree']for r in locations))
if __name__=='__main__':main()
