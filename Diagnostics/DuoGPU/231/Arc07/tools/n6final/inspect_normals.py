"""Sixth round derived reader from locked common code (watch2 051089ea). Never authorize a candidate from these observations."""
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
groups={'pilot':['n601-F','n602-N','n603-C'],'formal':['n61-F','n62-N','n63-C','n64-N']}
F='d9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378'
NORMAL_SOURCE='e7d52e52aae3c51d2998e56f353fec8865b87b0b3ecc95bad13e83dc6b1eb19d'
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
 lock=take(L/'normal6-lock.sha256','8047168795854c696db6945175d0a153c803b42215ee87c075ac419e7258e90d').decode().splitlines()
 assert len(lock)==len(set(lock))==17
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
  assert list(v.values())==[str(s),str(i),mode,str(num if aug else 0),NORMAL_SOURCE if aug else F,'w_facade_'+mode if aug else 'facade_fs']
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
  if aug: validate_normal(key)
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

labels=('key','localX','localY','localZ','dxX','dxY','dxZ','dyX','dyY','dyZ','nX','nY','nZ','footprint','paintW')
names=('receiver','derived','local','dx','dy','normal','footprint','paintW')
alu={'local':slice(1,4),'dx':slice(4,7),'dy':slice(7,10),'normal':slice(10,13),'footprint':slice(13,14),'paintW':slice(14,15)}
H,W=1081,1536
def code_diff(u,v,rel):
 # A separate bit mask preserves all simultaneous fields. No borrowing across modes.
 assert rel in ('NN','NC','CN','CC')
 flags=((u[...,0]^v[...,0])&0x7fffffff!=0).astype(np.uint8)
 if rel=='NN':
  flags|=(((u[...,0]^v[...,0])>>31)*2).astype(np.uint8)
  for k,s in alu.items():
   flags|=(np.any(u[...,s]!=v[...,s],axis=-1).astype(np.uint8)<<names.index(k))
 return flags
def label_code(m,rel,u,v):
 if not (int(u)&0x7fffffff or int(v)&0x7fffffff):
  assert not m
  return 'no-stamp-both'
 return '+'.join(l for i,l in enumerate(names)if (int(m)>>i)&1) or ('all-recorded-equal'if rel=='NN'else'receiver-equal-only')
def field_list(u,v,rel):
 vals=[k for i,k in enumerate(labels)if i and u[i]!=v[i]and rel=='NN']
 if (u[0]^v[0])&0x7fffffff:vals.insert(0,'receiver')
 if rel=='NN'and (u[0]^v[0])>>31:vals.insert(0,'derived')
 return '+'.join(vals)
def group2(k):
 h,w=k.shape
 assert w%2==0
 # Each 2x2 group is defined by an even top-left pixel. Not a claim about GPU helper lanes.
 z=k[:h//2*2].reshape(h//2,2,w//2,2)&0x7fffffff
 changed=(z.min(axis=(1,3))!=z.max(axis=(1,3)))
 out=np.full(k.shape,2,dtype='u1');out[:h//2*2]=changed.repeat(2,0).repeat(2,1)
 # 3 = pixel is unstamped, regardless of the other three corners.
 out[(k & 0x7fffffff)==0]=3
 return out
def check_chunk(raw,mode):
 assert mode in ('C','N')and raw.dtype==np.dtype('<u4') and raw.ndim==2 and raw.shape[1]==15
 k=raw[:,0];valid=k!=0;tag=(k>>24)&127;page=(k>>19)&31
 assert np.all((~valid)|((tag<127)&(page>=1)&(page<=22)))
 if mode=='C':
  assert not ((k>>31).any() or raw[:,1:].any())
  return
 assert not raw[~valid,1:].any()
 z=raw[valid].view('<f4')
 assert np.isfinite(z[:,1:]).all()
 assert (z[:,13]>=np.float32(.01)).all()
 assert np.all(np.rint(z[:,14])==tag[valid])
 # Structural bounds. Preserve small numerical deviations in the full scan.
 a=z[:,4:7].astype('f8'); b=z[:,7:10].astype('f8')
 fp=np.maximum(.01,np.linalg.norm(np.abs(a)+np.abs(b),axis=1))
 assert np.all(np.abs(z[:,13]-fp)<=fp*.001)
 nl=np.linalg.norm(z[:,10:13].astype('f8'),axis=1)
 # The derived branch has an explicit cross-product floor, so zero length
 # is legitimate for exactly degenerate inputs. Keep those for inspection.
 ctor=(k[valid]>>31)==0
 assert np.all(np.abs(nl[ctor]-1)<=.001)
 assert np.all(nl[~ctor]<=1.001)
 suspect=(~ctor)&(nl<.999)
 if suspect.any():
  norm=np.linalg.norm(np.cross(b[suspect],a[suspect]),axis=1)
  assert np.all(norm<=1.001e-9)
def reconstruction(flat):
 # CPU replay in binary64 as an independent arithmetic check; not Metal's rounding, lane or instruction trace.
 assert flat.ndim==2 and flat.shape[1]==15
 z=flat.view('<f4')[:,1:].astype(np.float64)
 p,dx,dy,normal=z[:,:3],z[:,3:6],z[:,6:9],z[:,9:12]
 x=np.cross(dy,dx);l=np.linalg.norm(x,axis=1)
 q=x/np.maximum(l[:,None],1e-9)
 facing=np.sum(q*p,axis=1)
 q[facing>0]*=-1
 fp=np.maximum(.01,np.linalg.norm(np.abs(dx)+np.abs(dy),axis=1))
 return q,np.linalg.norm(q-normal,axis=1),np.abs(z[:,12]-fp),np.abs(z[:,12]-fp)/fp,l,facing
def targets(k):
 return (((k>>19)&31)==7)&(((k>>24)&127)==32)&np.isin(k&0x7ffff,[79480,79481,79464,79465])
def validate_normal(key):
 name,s,i=key;mode=name[-1];arr=aux(key)
 k=arr[0][:,:,0];page=(k>>19)&31;off=(k&0x7ffff)*3;valid=k!=0;tag=(k>>24)&127
 spans=defaultdict(list)
 for p,a,b,_ in command[s,0]:
  assert 1<=p<=22 and 0<=a<b<=3*0x80000 and a%3==b%3==0
  spans[p].append((a,b))
 for p in np.unique(page[valid]):
  v=off[page==p]
  assert spans[int(p)] and np.logical_or.reduce([(v>=a)&(v<b)for a,b in spans[int(p)]]).all()
 # Repeating an identical tuple of raw buffers is checked by SHA on every read. Numerical scan once per tuple.
 token=(mode,tuple(index[key][t][1]for t in 'abcde'))
 if token not in cache:
  derived=(k>>31)!=0;g=group2(k);mix=derived&(g==1);solo=derived&(g==0);remainder=derived&(g==2)
  assert nz(derived)==nz(mix)+nz(solo)+nz(remainder)
  metric=dict(facade=nz(valid),tag32=nz(valid&(tag==32)),target=nz(targets(k))if s==558 else 0)
  if mode=='N':metric.update(derived=nz(derived),crossing=nz(mix),inside=nz(solo),incomplete=nz(remainder))
  sums=Counter();maxima=Counter()
  for y in range(0,H,112):
   raw=np.concatenate([img[y:y+112]for img in arr],axis=-1).reshape(-1,15)
   check_chunk(raw,mode)
   if mode=='N':
    g0=raw[(raw[:,0]!=0)&((raw[:,0]>>31)==0)]
    if len(g0):
     f=g0.view('<f4')[:,1:].astype('f8')
     nraw=f[:,9:12];v=f[:,13]
     turn=(v>=float(np.float32(53.9)))&(v<float(np.float32(60.1)))&((f[:,:3]*nraw).sum(axis=1)>0)
     nr=abs(np.linalg.norm(nraw,axis=1)-1)
     fp0=np.maximum(.01,np.linalg.norm(np.abs(f[:,3:6])+np.abs(f[:,6:9]),axis=1))
     fr=abs(f[:,12]-fp0)/fp0
     sums.update(nonderived=len(f),nonderived_flip_model=nz(turn),nonderived_not60=nz(((g0[:,0]>>24)&127)!=60),nonderived_length_above_1e_minus_5=nz(nr>1e-5),nonderived_fp_above_1e_minus_5=nz(fr>1e-5))
     for t,b in [('nonderived_length_err_max',nr),('nonderived_fp_err_max',fr)]:
      maxima[t]=max(maxima[t],float(np.max(b)))
   m=raw[(raw[:,0]>>31)==1]
   if len(m):
    _,dn,fp_abs,fp_rel,area,face=reconstruction(m)
    sums.update(derived_scanned=len(m),normal_delta_above_1e_minus_5=nz(dn>1e-5),fp_relative_above_1e_minus_5=nz(fp_rel>1e-5),cross_norm_floor=nz(area<=1e-9),grazing=nz(abs(face)<1e-5))
    for t,v in [('normal_delta_max',dn),('footprint_delta_max',fp_abs),('footprint_relative_max',fp_rel)]:
     maxima[t]=max(maxima[t],float(v.max()))
  if mode=='N':
   assert sums['derived_scanned']==nz(derived)
   assert sums['nonderived']+sums['derived_scanned']==metric['facade']
   for t in ('nonderived','nonderived_not60','nonderived_flip_model','nonderived_length_above_1e_minus_5','nonderived_fp_above_1e_minus_5'):metric[t]=sums[t]
   for t in ('nonderived_length_err_max','nonderived_fp_err_max'):metric[t]=maxima[t]if sums['nonderived']else''
   for t in ('derived_scanned','normal_delta_above_1e_minus_5','fp_relative_above_1e_minus_5','cross_norm_floor','grazing'):metric[t]=sums[t]
   for t in ('normal_delta_max','footprint_delta_max','footprint_relative_max'):metric[t]=maxima[t]if sums['derived_scanned']else ''
  metric.pop('target')
  cache[token]=metric
 r=dict(run=name,serial=s,rep=i,**cache[token]);r['target']=nz(targets(k))if s==558 else ''
 stats.append(r)
 for x,y,label,proj in expected[s]:
  word=flatten(arr,y,x);b=word[0];q=((b>>19)&31,(b&0x7ffff)*3,(b>>24)&127)
  m=re.fullmatch(r'facade/(\d+)/(\d+)/(\d+)@(\d+)',proj)
  OK=q==(int(m[1]),int(m[3]),int(m[4])) if m else b==0
  locations.append(dict(run=name,serial=s,rep=i,x=x,y=y,origin=label,projected=proj,same=int(OK),page=q[0],offset=q[1],tag=q[2],derived=b>>31 if mode=='N'else'',words=hexlog(word)))
cache={}
def mask_at(left,right):
 out=np.zeros((H,W),dtype=np.uint8)
 rel=left[0][-1]+right[0][-1]
 a,b=aux(left),aux(right)
 if rel=='NN' and any(index[left][t][1]!=index[right][t][1]for t in 'abcde'):
  for y in range(0,H,96):
   u=np.concatenate([r[y:y+96]for r in a],axis=-1);v=np.concatenate([r[y:y+96]for r in b],axis=-1)
   out[y:y+96]=code_diff(u,v,rel)
 elif rel!='NN':out[:]=((a[0][:,:,0]^b[0][:,:,0])&0x7fffffff)!=0
 return out
def signed(u,v):
 x,y=int(u),int(v)
 return [((y>>i)&255)-((x>>i)&255)for i in (16,8,0,24)]
def fmt(key):return key[0]+'_'+str(key[2])
def add(total,t,grid):
 if grid.any():
  if t in total:total[t]|=grid
  else:total[t]=grid.copy()
zones=('inside_diffs','mix_diffs','incomplete_diffs','class_shift_diffs','stamp_shift_diffs')
def zone_ids(a,b):
 # Must be symmetric. Class 3 is reserved for no stamp in group2().
 # A difference with two missing records is invalid. Key loss/gain has precedence.
 z=np.where(a==b,a,3)
 z=np.where((a==3)^(b==3),4,z)
 return np.where((a==3)&(b==3),255,z)
def aggregate(seq,t):
 available={r[t]!='' for r in seq}
 assert len(available)==1
 return (sum(r[t]>0 for r in seq),sum(r[t]for r in seq)) if True in available else ('','')
def measure(i,j,group,total,writes,record):
 assert i[1]==j[1]and i!=j
 pre=[group,i[1],fmt(i),fmt(j)];rel=i[0][-1]+j[0][-1];common='F'not in rel
 res=dict(zip(('group','serial','left','right'),pre))
 equal=lambda t:index[i][t][1]==index[j][t][1]
 inputs='|'.join(t for t in ini if not equal(t))
 res['input_mismatch']=inputs
 m=np.zeros((H,W),bool)
 for t in colors:
  res[t]=res[t+'_peak']=0
  if equal(t):continue
  a,b=[plane(kk,t)[:,:,0]for kk in (i,j)]
  active=a!=b
  res[t]=nz(active);assert res[t]>0
  add(total,t,active)
  if t=='main':m=active
  for y in range(active.shape[0]):
   for x in np.flatnonzero(active[y]):
    l,r=int(a[y,x]),int(b[y,x])
    dv=signed(l,r)if not t.endswith('Z')else['']*4
    peak=max(map(abs,dv))if not t.endswith('Z')else abs(l-r)
    res[t+'_peak']=max(res[t+'_peak'],peak)
    writes['rgba'].writerow([*pre,t,x,y,'%08x'%l,'%08x'%r,*dv])
 for t in ('coincident','only_color','only_aux','difference',*zones,*names):res[t]=''
 if not common:return res
 delta=mask_at(i,j);changed=delta!=0
 for n,t in enumerate(names):
  if n and rel!='NN':continue
  z=((delta>>n)&1)!=0
  res[t]=nz(z);add(total,t,z)
 for t,z in [('coincident',changed&m),('only_color',m&~changed),('only_aux',changed&~m),('difference',changed)]:
  res[t]=nz(z);add(total,t,z)
 assert res['coincident']+res['only_color']==res['main']and res['coincident']+res['only_aux']==res['difference']
 if rel=='NN':res.update(dict.fromkeys(zones,0))
 if not (changed|m).any():return res
 a,b=aux(i),aux(j)
 quads=[group2(x[0][:,:,0])for x in (a,b)]
 if rel=='NN':
  zid=zone_ids(*quads)
  for n,t in enumerate(zones):
   z=(zid==n)&changed
   res[t]=nz(z);add(total,t,z)
  assert sum(res[t] for t in zones)==res['difference']
 for y,x in zip(*np.nonzero(changed|m)):
  u,v=flatten(a,y,x),flatten(b,y,x);f=field_list(u,v,rel)
  assert bool(f)==changed[y,x]
  value=label_code(delta[y,x],rel,u[0],v[0])
  writes['events'].writerow([*pre,rel,x,y,int(m[y,x]),int(changed[y,x]),int(quads[0][y,x]),int(quads[1][y,x]),value,f,hexlog(u),hexlog(v)])
  record[(value,int(m[y,x]))]+=1
 return res


def check():
 # Structural tests are separate from the locked observations.
 def passed(k,desc):
  assert k,desc
  negative.append(dict(result='checked',what=desc))
 x=np.zeros((1,15),'<u4');x[0,0]=0xa0080001
 x[0,1:]=np.array([0,0,10,1,0,0,0,1,0,0,0,-1,2**.5,32],dtype='<f4').view('<u4')
 check_chunk(x,'N')
 q,dist,dfp,*_=reconstruction(x)
 passed(np.all(q==[0,0,-1])and dist[0]==0 and dfp[0]<1e-6,'planar')
 w=x.copy();w[0,3]=np.float32(-10).view('u4');w[0,12]=np.float32(1).view('u4')
 passed(reconstruction(w)[1][0]==0,'flip')
 for idx in range(16):
  z=x.copy();z[0,idx%15]^=1 if idx<15 else 1<<31
  changed=code_diff(x,z,'NN')
  passed(int(changed[0])==1<<([0]+[2]*3+[3]*3+[4]*3+[5]*3+[6,7,1])[idx]and not (changed!=code_diff(z,x,'NN')).any(),str(idx))
  passed(field_list(x[0].tolist(),z[0].tolist(),'NN')==(['receiver']+list(labels[1:])+['derived'])[idx],'words_'+str(idx))
  for rel in ('CC','CN','NC'):assert bool(code_diff(x,z,rel)[0])==(idx==0)
 for idx,bad in [(0,0),(0,0x80000000),(0,0x7f080001),(0,(23<<19)),(0,0xa0000000),(13,0),(14,np.float32(34).view('u4'))]+[(j,0x7fc00000)for j in range(1,15)]:
  z=x.copy();z[0,idx]=bad
  try:check_chunk(z,'N')
  except AssertionError:passed(True,'rejected_'+str(idx)+'_'+hex(int(bad)));continue
  raise AssertionError(idx)
 for j in range(15):
  z=np.zeros_like(x);z[0,0]=0x20080001;check_chunk(z,'C')
  z[0,j]^=0x80000000
  try:check_chunk(z,'C')
  except AssertionError:passed(True,'C_rejected_'+str(j));continue
  raise AssertionError(j)
 mat=np.array([[1,1,0,0],[1,1,0,1],[9,9,9,9]],'u4')
 passed(np.all(group2(mat)==[[0,0,3,3],[0,0,3,1],[2,2,2,2]]),'group')
 passed(signed(0xfff80111,0xff100312)==[-232,2,1,0],'sign')
 for bit in (0,1):
  for idx,val in ((13,9999.),(12,100.),(12,0.)):
   z=x.copy()
   if not bit:z[0,0]&=0x7fffffff
   z[0,idx]=np.float32(val).view('u4')
   try:check_chunk(z,'N')
   except AssertionError:passed(True,'bad-length-or-fp-'+str((bit,idx,val)));continue
   raise AssertionError(idx)
 z=x.copy();z[0,1]=0x80000000
 passed(int(code_diff(x,z,'NN')[0])==4,'signed-zero-bytes')
 k0=np.array([0,1,2,1,0,3,1,3]);k1=np.array([0,1,2,0,2,0,3,3])
 passed((zone_ids(k0,k1)==[0,1,2,3,3,4,4,255]).all()and(zone_ids(k0,k1)==zone_ids(k1,k0)).all(),'symmetric-shift')
 for rel in ('NN','CC','CN','NC'):
  passed(label_code(0,rel,0,0)=='no-stamp-both'and label_code(0,rel,7,7)!='no-stamp-both','stamp-status-'+rel)
 # End-to-end comparison path with colour-only, normal-only, simultaneous, and no receiver.
 global plane
 before=plane;images=[{},{}]
 try:
  for idx,rel in enumerate(('NN','CC','CN','NC','FN')):
   keys=[('t-'+rel[i],0,i)for i in (0,1)]
   for j,key in enumerate(keys):
    index[key]={}
    for t in colors+list('abcde'):
     ch=sizes[t][0]//6144 if t in 'abcde'else 1
     z=np.zeros((H,W,ch),dtype='u4');images[j][t]=z
     if t=='main'and j:z[0,:2,0]=1
     if t=='a':z[0,1:3,0]=0x20080001;z[0,1,0]+=j
     if key[0][-1]=='N'and t=='c'and j:z[0,2,2]=1
    for t in colors+ini+list('abcde'):index[key][t]=(None,j if t in ('a','c','main')else 0)
   plane=lambda key,t:images[key[-1]][t]
   dest=io.StringIO();write=csv.writer(dest);acc=Counter()
   rr=measure(*keys,rel,{},dict(events=write,rgba=write),acc)
   passed(rr['main']==2 and rr['coincident']==(1 if rel[0]!='F'else'')and rr['only_aux']==(1 if rel=='NN'else ''if rel[0]=='F'else 0),rel+'-entry')
   if rel=='NN':assert acc=={('no-stamp-both',1):1,('receiver',1):1,('normal',0):1}
   elif rel[0]!='F':assert acc=={('no-stamp-both',1):1,('receiver',1):1}
   else:assert not acc
   if rel=='NN':
    # Use precisely the same inputs in both positions, including the colour and raw attachments.
    plane=lambda key,t:images[0][t]
    index[keys[1]]=index[keys[0]].copy()
    eq=measure(*keys,rel,{},dict(events=write,rgba=write),Counter())
    passed(all(eq[t]==0 and aggregate([eq,rr],t)==aggregate([rr,eq],t)==(int(rr[t]>0),rr[t])for t in zones),'both-orders-zero-zones')
    # A change of neighbour changes the class of a still-stamped point.
    for h in images:h['a'][:2,:2,0]=0x20080001
    images[1]['a'][1,1,0]+=1
    images[0]['c'][0,0,2]=7
    index[keys[1]]['a']=(None,1)
    index[keys[1]]['c']=(None,1)
    index[keys[1]]['main']=(None,1)
    plane=lambda key,t:images[key[-1]][t]
    rev=[measure(*order,rel,{},dict(events=write,rgba=write),Counter())for order in (keys,keys[::-1])]
    passed(all(r['class_shift_diffs']==2 for r in rev)and all(rev[0][t]==rev[1][t]for t in zones),'swap-full-flow')
   for key in keys:index.pop(key)
 finally:plane=before
def main():
 import contextlib
 assert len(sys.argv)==2 and sys.argv[1]in groups
 scenario=sys.argv[1];runs=groups[scenario];serials,n=(pilot,1)if scenario=='pilot'else (allserial,4)
 output=A/('n6final-'+scenario)
 assert output.resolve()==output and not output.exists()
 start();check();take(Path(__file__).resolve())
 seq=decimal.Decimal(0)
 for name in runs:seq=read(name,seq,serials,n)
 selectors={}
 for r in runs:
  if n>1:selectors[r]=[(r,r,i,j)for i,j in itertools.combinations(range(n),2)]
 for r,t in itertools.combinations(runs,2):selectors[r+'__'+t]=[(r,t,i,i)for i in range(n)]
 sums=[];pairs=[]
 output.mkdir()
 with contextlib.ExitStack() as stack:
  writes={}
  prefix=['group','serial','left','right']
  for name,columns in [('rgba',['channel','x','y','before','after','dR','dG','dB','dA']),('events',['relation','x','y','main','aux','blockL','blockR','mask','components','before','after'])]:
   writes[name]=csv.writer(stack.enter_context((output/(name+'.csv')).open('x',newline='')))
   writes[name].writerow(prefix+columns)
  for k,selections in selectors.items():
   total=Counter();Lk=[];record=Counter()
   for s in serials:
    cells={}
    for a,b,i,j in selections:
     val=measure((a,s,i),(b,s,j),k,cells,writes,record)
     Lk.append(val)
    total.update({m:nz(v)for m,v in cells.items()})
   pairs.extend(Lk)
   hint=Lk[0];summary=dict(group=k,pairs=len(Lk),input_mismatch=sum(bool(r['input_mismatch'])for r in Lk))
   for t in [*colors,'difference','coincident','only_color','only_aux',*zones,*names]:
    count,sm=aggregate(Lk,t)
    summary[t+'_pairs']=count
    summary[t+'_sum']=sm
    summary[t+'_union']=total[t]if count!='' else''
    if t in colors:summary[t+'_peak']=max(r[t+'_peak']for r in Lk)
   summary['main_frames']=' '.join(str(s) for s in serials if any(r['serial']==s and r['main']for r in Lk))
   summary['record_frames']=' '.join(str(s) for s in serials if any(r['serial']==s and r['difference']for r in Lk))
   for level,t in enumerate(('only_record','with_color')):
    summary[t]=json.dumps({a:v for (a,q),v in sorted(record.items())if q==level})if hint['coincident']!=''else''
   sums.append(summary)
   print(k,'pairs',len(Lk),'input',summary['input_mismatch'],'union',{u:num for u,num in sorted(total.items())if num},flush=True)
 assert len({(r['serial'],r['left'],r['right'])for r in pairs})==len(pairs)==(912 if scenario=='formal'else 9)
 for name,data in [('summary',sums),('frames',frames),('pairs',pairs),('fields',fields),('negative',negative),('scans',stats),('historical',locations)]:
  cols=list(dict.fromkeys(k for r in data for k in r))
  put(output/(name+'.csv'),data,cols)
 (output/'inputs.sha256').write_text(''.join(f'{h}  {p}\n'for p,h in sorted(pins.items())))
 (output/'results.sha256').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n'for p in sorted(output.iterdir())))
 print('frames/files/checked/controls',len(frames),len(fields),len(pins),len(negative))
if __name__=='__main__':main()

