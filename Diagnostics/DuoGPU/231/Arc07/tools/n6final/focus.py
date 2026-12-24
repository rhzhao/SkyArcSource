"""Supplementary table for the two rectangles in frame 558. CPU only. Each run maintains its own namespace."""
from pathlib import Path
import csv, hashlib, io, math, itertools,sys,struct
from collections import defaultdict,Counter
import numpy as np
if not sys.dont_write_bytecode or not __debug__:raise SystemExit('use python3 -B')
D=Path(__file__).resolve().parents[2]; A=D/'analysis'
assert D==Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07')
assert len(sys.argv)==2 and sys.argv[1]in('pilot','formal')
pilot=sys.argv[1]=='pilot'
O=A/('n6final-focus-'+sys.argv[1]); src=A/('n6final-'+sys.argv[1])
assert O.resolve()==O and not O.exists()
pinned={}
def digest(p,h=None):
 assert p.is_file()and p.resolve()==p and p.is_relative_to(D)and p.stat().st_nlink==1,p
 b=p.read_bytes(); code=hashlib.sha256(b).hexdigest()
 assert h in (code,None),(p,h,code)
 assert pinned.setdefault(str(p.relative_to(D)),code)==code
 return b
def table(p,h=None):return list(csv.DictReader(io.StringIO(digest(p,h).decode())))
def write(name,rs):
 assert rs
 with (O/(name+'.csv')).open('x',newline='')as f:
  wr=csv.DictWriter(f,fieldnames=list(rs[0]))
  wr.writeheader();wr.writerows(rs)
def load(file,sha):
 m={}
 for r in table(file,sha):
  if r['serial']=='558':
   t=(r['run'],int(r['rep']),r['tag']);assert t not in m
   m[t]=(r['path'],int(r['bytes']),r['sha'])
 return m
def get(m,run,i,tag):
 p,l,h=m[run,i,tag]
 stem='maclab/'+run+('/main/558-%04d.bgra'%i if tag=='main'else '/data/558-%04d-%s.bin'%(i,tag))
 assert p==stem and len(h)==64
 b=digest(D/p,h)
 w={'a':4,'b':4,'c':4,'d':2,'e':1,'main':1}[tag]
 assert len(b)==l==1081*1536*w*4
 return np.frombuffer(b,dtype='<u4').reshape(1081,1536,w)
def tri(k):
 return int(k&0x7ffff)
def receiver(k):return int(k)&0x7fffffff
def rect(k):
 k=int(k);t=tri(k)
 if ((k>>19)&31)!=7 or ((k>>24)&127)!=32 or t not in (79464,79465,79480,79481):return 0
 return t&~1
def block(k,x,y):
 b=rect(k[y,x]);assert b
 t=k[(y//2)*2:(y//2)*2+2,(x//2)*2:(x//2)*2+2].ravel()
 if len(t)!=4:return 'incomplete'
 q={tri(w)for w in t if rect(w)==b};n=sum(rect(w)==b for w in t)
 assert len(q)in(1,2)
 if len(q)==2:return 'diagonal'if n==4 else 'diagonal_plus_other'
 return 'inside' if n==4 else 'other_edge'
def find(key):
 w=key.astype(np.uint32)
 m=((w>>19&31)==7)&((w>>24&127)==32)&np.isin(w&0x7ffff,[79464,79465,79480,79481])
 return [(int(x),int(y))for y,x in zip(*np.nonzero(m))]
def rgba(a,b):
 return tuple(((int(b)>>i)&255)-((int(a)>>i)&255)for i in [16,8,0,24])
def mask(a,b):
 changes=[int(a[0])^int(b[0])]+[int(x!=y)for x,y in zip(a[1:],b[1:])]
 return tuple(f for f,v in zip(('receiver','derived','local','dx','dy','normal','footprint','paintW'),
   (changes[0]&0x7fffffff,changes[0]>>31,*[any(changes[i:i+3]) for i in (1,4,7,10)],changes[13],changes[14])) if v)
def changed_bucket(va,vb,g,t):
 if va!=vb:return 'changed_one_side'
 if not va:return 'changed_neither'
 if g!=t:return 'changed_class_shifted'
 return 'changed_'+g
def combined(prior,subsets):
 result=set(prior)
 for u in subsets:result.update(u)
 return result
def check():
 assert combined({1},[{2,3},{2,4}])=={1,2,3,4}
 assert changed_bucket(True,False,'inside','not_in_rect')==changed_bucket(False,True,'not_in_rect','inside')=='changed_one_side'
 assert changed_bucket(True,True,'diagonal','inside')==changed_bucket(True,True,'inside','diagonal')=='changed_class_shifted'
 assert changed_bucket(False,False,'','')=='changed_neither'
 assert changed_bucket(True,True,'inside','inside')=='changed_inside'
 base=(32<<24)|(7<<19)|79464
 k=np.array([[base,base],[base,base],[base,0]],dtype='<u4')
 assert block(k,0,0)=='inside'and block(k,0,2)=='incomplete'
 assert rect(base+1)==79464 and rect(base+16)==79480 and rect(base+17)==79480
 for v in [base+2,base-(1<<19),base+(1<<19),base+(1<<24),0]:assert not rect(v)
 k[1,1]=base|0x80000000;assert block(k,0,0)=='inside'
 k[1,1]=base+1;assert block(k,1,0)=='diagonal'
 k[1,0]=base+16;assert block(k,1,0)=='diagonal_plus_other'
 k[1,1]=0;assert block(k,1,0)=='other_edge' and len(find(k))==4
 assert rgba(0x0102ff00,0x00000001)==(-2,-255,1,-1)
 a=np.zeros(15,dtype='<u4')
 for i,f in enumerate(['receiver']+['local']*3+['dx']*3+['dy']*3+['normal']*3+['footprint','paintW']):
  b=a.copy();b[i]=1;assert mask(a,b)==(f,)
 b=a.copy();b[0]=0x80000000;assert mask(a,b)==('derived',)
 a[4]=0x80000000;b[13]=7;assert mask(a,b)==('derived','dx','footprint')
 assert not mask(b,b)
def signed_map(rs):
 tab={}
 for r in rs:
  key=(int(r['x']),int(r['y']));assert key not in tab
  tab[key]=tuple(int(r['d'+t])for t in 'RGBA')
 return tab
check();digest(Path(__file__).resolve())
root=digest(src/'results.sha256').decode().splitlines()
root2={p:h for h,p in [l.split('  ',1)for l in root]};assert len(root)==len(root2)
f=load(src/'fields.csv',root2['fields.csv'])
f5=load(A/'w5final-repeat/fields.csv','53254b4bd1706e7496b7bf8e125b43a043b4302af4e397b776860d545ea1bc70')
w5=table(D/'jobs/D1/r5/detail/quad_changes.csv','3438530fdea6f57dceb57dca1ef732562d395304bff94f35da7ce16cec4911b2')
w5signed=signed_map(w5);rays=set(w5signed);col={k for k,v in w5signed.items()if any(v)}
hist=signed_map([r for r in table(A/'inputs01/points.csv','3dedd1502dfff9babd1bf69ac8d2e1c289c4d0130d54c3a88d05d67586e640c6')if (r['serial'],r['left'],r['right'],r['tag'])==('558','i02_2','i02_3','main')])
assert len(hist)==6 and len(col)==8 and len(rays)==37 and hist.keys()<=col<=rays
assert all(hist[k]==w5signed[k]for k in hist)
wkeys=get(f5,'obs4-W',0,'a')[:,:,0]
wk={(x,y):receiver(wkeys[y,x])for x,y in find(wkeys)}
assert len(wk)==258 and rays<=wk.keys()
for i in range(1,4):
 w=get(f5,'obs4-W',i,'a')[:,:,0]
 assert wk=={(x,y):receiver(w[y,x])for x,y in find(w)}
d1={(int(r['x']),int(r['y'])):r['group']for r in table(D/'jobs/D1/r5/detail/quad_lanes.csv','bff8068a5458c2b998617fc0b76317c0360e18410f8a883ba66e2feb56ac83c5') if r['target']=='1'}
assert wk.keys()==d1.keys()and all(block(wkeys,x,y)==g for (x,y),g in d1.items())
events={}
for e in table(src/'events.csv',root2['events.csv']):
 if e['serial']=='558'and e['relation']=='NN':
  key=(e['left'],e['right'],int(e['x']),int(e['y']));assert key not in events;events[key]=e
signed={}
for z in table(src/'rgba.csv',root2['rgba.csv']):
 if z['serial']=='558'and z['channel']=='main':
  key=(z['left'],z['right'],int(z['x']),int(z['y']));assert key not in signed
  signed[key]=tuple(int(z['d'+t])for t in 'RGBA')
samples=[];single=[];compare=[];union=[];detail={}
runs=['n602-N']if pilot else ['n62-N','n64-N']
# Always extract the same footprint from all repetitions.
active=combined(wk.keys(),(find(get(f,r,i,'a')[:,:,0])for r in runs for i in range(1 if pilot else 4)))
assert len(active)<2048,'unexpected membership change; abort without dropping any point'
for r in runs:
 for i in range(1 if pilot else 4):
  tag=r+'_'+str(i);assert tag not in detail
  k=get(f,r,i,'a')[:,:,0];target=find(k);assert len(target)==len(set(target))
  assert set(target)<=active
  xs,ys=zip(*sorted(active,key=lambda t:(t[1],t[0])))
  coords=(np.array(ys,dtype=int),np.array(xs,dtype=int))
  aux=np.concatenate([get(f,r,i,t)[coords]for t in 'abcde'],axis=1)
  m=get(f,r,i,'main')[coords][:,0]
  comp={};detail[tag]=comp
  for l,p in enumerate(zip(xs,ys)):
   x,y=p;z=aux[l];assert int(z[0])==k[y,x]
   valid=bool(rect(z[0]));area=block(k,x,y)if valid else 'not_in_rect'
   same=int(wk.get(p)==receiver(z[0]))
   sm=dict(run=r,serial=558,rep=i,x=x,y=y,tri=tri(z[0]),rect=rect(z[0]),group=area,derived=int(z[0])>>31,
      main='%08x'%m[l],words=' '.join('%08x'%int(t)for t in z),W_ref_same_key=same,W_ref_group=d1.get(p,''),W_changed_ray=int(p in rays),W_changed_color=int(p in col),i02_changed_color=int(p in hist))
   samples.append(sm);comp[p]=z,int(m[l]),valid,area
  ng=Counter(c[3]for c in comp.values())
  single.append(dict(run=r,rep=i,total=len(target),stable_key_against_W=sum(receiver(a[0])==wk.get(p)for p,(a,*_)in comp.items()),derived=sum(int(x[0][0])>>31 for x in comp.values()if x[2]),**{t:ng[t]for t in 'inside diagonal diagonal_plus_other other_edge incomplete not_in_rect'.split()}))
groups={} if pilot else {r:[(r+'_'+str(i),r+'_'+str(j))for i,j in itertools.combinations(range(4),2)]for r in runs}
if not pilot:groups['n62-N__n64-N']=[('n62-N_'+str(i),'n64-N_'+str(i))for i in range(4)]
fourth=[]
for label,pairs in groups.items():
 sets=defaultdict(set)
 for l,r in pairs:
  counts=Counter()
  assert detail[l].keys()==detail[r].keys()==active
  for p in sorted(active):
   assert p in detail[l] and p in detail[r],'missing matching side'
   x,y=p;u,before,va,g=detail[l][p];v,after,vb,t=detail[r][p]
   diff=mask(u,v);cd=rgba(before,after);ct=any(cd);ed=bool(diff)
   key=(l,r,x,y)
   assert (key in events)==(ed or ct) and (key in signed)==ct
   if ed or ct:
    e=events[key]
    assert int(e['main'])==ct and int(e['aux'])==ed
    assert e['mask']==('+'.join(diff)or ('all-recorded-equal' if (u[0] or v[0]) else 'no-stamp-both'))
   if ct:assert signed[key]==cd
   sets['examined'].add(p)
   if va and vb:
    sets['both'].add(p)
    if g==t:sets[g].add(p)
   if ed:sets['fields'].add(p)
   for name in diff:sets[name].add(p)
   if ct:sets['main'].add(p)
   if ct and ed:sets['coincident'].add(p)
   if ed:sets[changed_bucket(va,vb,g,t)].add(p)
   counts.update(points=1,main=int(ct),fields=int(ed),coincident=int(ct and ed),membership_shift=int(va!=vb),class_shift=int(va and vb and g!=t))
   if ed or ct:
    compare.append(dict(group=label,left=l,right=r,x=x,y=y,left_class=g,right_class=t,changed='+'.join(diff),main=int(ct),dR=cd[0],dG=cd[1],dB=cd[2],dA=cd[3],W_ray=int(p in rays),W_color=int(p in col),i02_color=int(p in hist),same_sign_and_step_as_W=int(w5signed.get(p)==cd) if ct and p in col else''))
  fourth.append(dict(group=label,left=l,right=r,includes_fourth=int(l.endswith('_3')or r.endswith('_3')),**counts))
 assert combined(set(),(u for name,u in sets.items()if name.startswith('changed_')))==sets['fields']
 for t in ('examined both diagonal diagonal_plus_other inside other_edge incomplete fields receiver derived local dx dy normal footprint paintW main coincident changed_diagonal changed_diagonal_plus_other changed_inside changed_other_edge changed_incomplete changed_one_side changed_neither changed_class_shifted').split():
  q=sets[t]
  union.append(dict(group=label,metric=t,n=len(q),on_W_37=len(q&rays),on_W_8=len(q&col),on_i02_6=len(q&hist.keys())))
O.mkdir()
write('samples',samples);write('frames',single)
if union:write('summary',union)
if compare:write('changed',compare)
if fourth:write('repetitions',fourth)
(O/'inputs.sha256').write_text(''.join(f'{h}  {p}\n'for p,h in sorted(pinned.items())))
(O/'results.sha256').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.name+'\n'for p in sorted(O.iterdir())))
print('checked',len(samples),'records',len(pinned),'sources',len(compare),'changed pairs x locations')
for q in union:
 if q['metric']in('fields','coincident','main','normal','dx','dy'):print(q)
print(single[0])

